"""Serie A predictor. Run `python app.py`, open http://127.0.0.1:8765 (`--test`, `--backtest`, `--record`, `--score`, `--site`)."""
import csv, io, json, math, os, sys, tempfile, urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import page
import players

# Each August: change SEASON. `--test` then names any team missing from NAMES.
SEASON = 2026  # year the season starts


def code(year):
    """2026 -> "2627", the way football-data.co.uk names a season."""
    return f"{year % 100:02}{(year + 1) % 100:02}"


RESULTS_URL = f"https://football-data.co.uk/mmz4281/{code(SEASON)}/I1.csv"
FIXTURES_URL = f"https://raw.githubusercontent.com/openfootball/football.json/master/{SEASON}-{(SEASON + 1) % 100:02}/it.1.json"
RESULTS_FILE, FIXTURES_FILE = f"results_{code(SEASON)}.csv", f"fixtures_{code(SEASON)}.json"
PAST_SEASONS = [code(SEASON - 2), code(SEASON - 1)]  # oldest first; the last one tells who was just promoted
PAST_URL = "https://football-data.co.uk/mmz4281/{}/I1.csv"
ODDS_URL = "https://football-data.co.uk/fixtures.csv"  # only lists matches a few days ahead
DATA = Path(__file__).parent / "data"
PORT = int(os.environ.get("PORT", 8765))

# fixtures name -> results name
NAMES = {
    "AC Milan": "Milan", "AC Monza": "Monza", "ACF Fiorentina": "Fiorentina", "AS Roma": "Roma",
    "Atalanta BC": "Atalanta", "Bologna FC 1909": "Bologna", "Cagliari Calcio": "Cagliari",
    "Como 1907": "Como", "FC Internazionale Milano": "Inter", "Frosinone Calcio": "Frosinone",
    "Genoa CFC": "Genoa", "Juventus FC": "Juventus", "Parma Calcio 1913": "Parma", "SS Lazio": "Lazio",
    "SSC Napoli": "Napoli", "Torino FC": "Torino", "US Lecce": "Lecce", "US Sassuolo Calcio": "Sassuolo",
    "Udinese Calcio": "Udinese", "Venezia FC": "Venezia",
}
# label, home column, away column
STATS = [("Goals", "FTHG", "FTAG"), ("xG", "HxG", "AxG"), ("Shots", "HS", "AS"),
         ("On target", "HST", "AST"), ("Corners", "HC", "AC"), ("Yellows", "HY", "AY")]
# Chosen by testing on seasons 2018-19 to 2023-24 (2280 matches).
HALF_LIFE = 150          # days until a match counts half as much
PRIOR = 2                # matches' worth of "average team" mixed into every strength
SOT_SHARE = 0.25         # how much shots on target count against actual goals
PROMOTED = (0.8, 1.3)    # starting attack and defence of a promoted team (1 = average)
LOW_SCORE = -0.12        # Dixon-Coles correction for 0-0, 1-0, 0-1, 1-1
TOTAL_PULL = 0.4         # how far expected total goals are pulled to the league average
COUNT_PRIOR = 4          # same as PRIOR, for corners and cards
# tested on 865 matches, Oct 2024 to Dec 2026 (tools/test_value.py)
XG_SHARE = 0.25          # how much xG counts against actual goals, where known
VALUE_STRENGTH = 0.3     # how much the market value of the two XIs moves expected goals
FORECASTS = "forecasts.csv"


def odds_warning(odds):
    unknown = sorted({team for pair in odds for team in pair} - set(NAMES.values()))
    return f"Odds ignored for unrecognised team names: {', '.join(unknown)}." if unknown else ""


def parse_results(text, xg=True):
    """Played matches, oldest first. Raises if the file is not the expected CSV."""
    rows = [r for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))) if r.get("FTHG")]
    for r in rows:
        r["date"] = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y").date()
        for label, h, a in STATS:
            if xg or label != "xG":
                r[h], r[a] = float(r[h]), float(r[a])
    if not rows:
        raise ValueError("no matches in results file")
    return sorted(rows, key=lambda r: r["date"])


def implied(cells, names):
    """Bookmaker odds as probabilities with the margin removed, or None if missing."""
    try:
        inverse = [1 / float(cells[n]) for n in names]
    except (KeyError, ValueError, ZeroDivisionError):
        return None
    return [x / sum(inverse) for x in inverse]


def market(cells):
    result, goals = implied(cells, ("AvgH", "AvgD", "AvgA")), implied(cells, ("Avg>2.5", "Avg<2.5"))
    return (result, goals[0]) if result and goals else None


def parse_odds(text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if "HomeTeam" not in (reader.fieldnames or []):
        raise ValueError("not an odds file")
    return {(r["HomeTeam"], r["AwayTeam"]): market(r) for r in reader if r["Div"] == "I1" and market(r)}


def next_round(fixtures, results, today):
    played = {(r["HomeTeam"], r["AwayTeam"]) for r in results}
    upcoming = []
    for m in fixtures["matches"]:
        home, away = NAMES[m["team1"]], NAMES[m["team2"]]  # unknown name must fail loudly
        if m["date"] >= today.isoformat() and "score" not in m and (home, away) not in played:
            upcoming.append({**m, "home": home, "away": away})
    upcoming.sort(key=lambda m: m["date"])
    return [m for m in upcoming if m["round"] == upcoming[0]["round"]] if upcoming else []


def weighted(history, day):
    """(weight, match) for matches before `day`, newer ones counting more."""
    return [(0.5 ** ((day - r["date"]).days / HALF_LIFE), r) for r in history if 0 < (day - r["date"]).days < 800]


def fit(history, day, previous):
    """Opponent-adjusted attack and defence strength of every team. `previous` = last season's teams."""
    past = weighted(history, day)
    conversion = sum(r["FTHG"] + r["FTAG"] for _, r in past) / sum(r["HST"] + r["AST"] for _, r in past)
    games = []
    for w, r in past:
        goals = r["FTHG"], r["FTAG"]
        if "xg" in r:
            goals = tuple((1 - XG_SHARE) * g + XG_SHARE * x for g, x in zip(goals, r["xg"]))
        vh, va = ((1 - SOT_SHARE) * g + SOT_SHARE * conversion * r[t] for g, t in zip(goals, ("HST", "AST")))
        games.append((w, r["HomeTeam"], r["AwayTeam"], vh, va))
    total = sum(g[0] for g in games)
    avg_home = sum(w * vh for w, _, _, vh, _ in games) / total
    avg_away = sum(w * va for w, _, _, _, va in games) / total
    teams = {t for g in games for t in g[1:3]}
    attack, defence = defaultdict(lambda: PROMOTED[0]), defaultdict(lambda: PROMOTED[1])
    for t in teams:
        attack[t], defence[t] = (1.0, 1.0) if t in previous else PROMOTED
    base = (avg_home + avg_away) / 2
    for _ in range(6):
        for target, other, attacking, start in ((attack, defence, True, PROMOTED[0]), (defence, attack, False, PROMOTED[1])):
            num, den = defaultdict(float), defaultdict(float)
            for w, h, a, vh, va in games:
                # (team, what it scored or conceded, league average for that, opponent)
                for team, value, average, opponent in (
                        (h, vh if attacking else va, avg_home if attacking else avg_away, a),
                        (a, va if attacking else vh, avg_away if attacking else avg_home, h)):
                    num[team] += w * value
                    den[team] += w * average * other[opponent]
            for t in teams:
                prior = 1.0 if t in previous else start
                target[t] = (num[t] + PRIOR * base * prior) / (den[t] + PRIOR * base)
    return attack, defence, avg_home, avg_away


def expected_goals(model, home, away):
    attack, defence, avg_home, avg_away = model
    lh, la = avg_home * attack[home] * defence[away], avg_away * attack[away] * defence[home]
    f = (TOTAL_PULL * (avg_home + avg_away) + (1 - TOTAL_PULL) * (lh + la)) / (lh + la)
    return lh * f, la * f


def model_goals(model, squads, home, away, info=None):
    """Expected goals, tilted towards the side fielding the more valuable XI."""
    lh, la = expected_goals(model, home, away)
    if squads is None:
        return lh, la
    tilt = math.exp(VALUE_STRENGTH * squads.value_edge(home, away, info) / 2)
    return lh * tilt, la / tilt


def score_grid(lh, la):
    def poisson(lam):
        return [math.exp(-lam) * lam ** k / math.factorial(k) for k in range(11)]

    grid = {(h, a): p * q for h, p in enumerate(poisson(lh)) for a, q in enumerate(poisson(la))}
    for (h, a), factor in (((0, 0), 1 - lh * la * LOW_SCORE), ((0, 1), 1 + lh * LOW_SCORE),
                           ((1, 0), 1 + la * LOW_SCORE), ((1, 1), 1 - LOW_SCORE)):
        grid[h, a] *= factor
    total = sum(grid.values())
    return {score: p / total for score, p in grid.items()}


def probabilities(lh, la):
    grid = score_grid(lh, la)

    def chance(test):
        return sum(p for (h, a), p in grid.items() if test(h, a))

    return {
        "home": chance(lambda h, a: h > a), "draw": chance(lambda h, a: h == a),
        "away": chance(lambda h, a: h < a), "over": chance(lambda h, a: h + a > 2),
        "btts": chance(lambda h, a: h > 0 and a > 0),
        "scores": sorted(grid.items(), key=lambda x: -x[1])[:3],
    }


@lru_cache
def market_table():
    steps = [0.15 + 0.05 * i for i in range(70)]
    table = []
    for lh in steps:
        for la in steps:
            p = probabilities(lh, la)
            table.append((p["home"], p["draw"], p["over"], lh, la))
    return table


def from_market(result, over):
    """Bookmaker probabilities, plus both-score and likely scores from the goals that reproduce them."""
    target = (result[0], result[1], over)
    lh, la = min(market_table(), key=lambda row: sum((x - y) ** 2 for x, y in zip(row, target)))[3:]
    return {**probabilities(lh, la), "home": result[0], "draw": result[1], "away": result[2], "over": over}


def expected_count(history, day, home, away, h_col, a_col):
    """Expected match total of corners or cards."""
    past = weighted(history, day)
    mean = sum(w * (r[h_col] + r[a_col]) for w, r in past) / sum(w for w, _ in past)

    def team(name):
        games = [(w, r[h_col] + r[a_col]) for w, r in past if name in (r["HomeTeam"], r["AwayTeam"])]
        return (sum(w * v for w, v in games) + COUNT_PRIOR * mean) / (sum(w for w, _ in games) + COUNT_PRIOR)

    return (team(home) + team(away)) / 2


def averages(results, team, at_home):
    """{label: (for, against)} per game at this venue, or None before the first such game."""
    games = [r for r in results if r["HomeTeam" if at_home else "AwayTeam"] == team]
    if not games:
        return None
    mine, theirs = (1, 2) if at_home else (2, 1)
    return {s[0]: (sum(r[s[mine]] for r in games) / len(games),
                   sum(r[s[theirs]] for r in games) / len(games)) for s in STATS}


def load():
    """(this season's matches, all matches with past seasons, last season's teams)."""
    results = parse_results((DATA / RESULTS_FILE).read_text(encoding="utf-8"))
    past = [parse_results((DATA / f"past_{y}.csv").read_text(encoding="utf-8"), xg=False) for y in PAST_SEASONS]
    previous = {r["HomeTeam"] for r in past[-1]}
    add_xg(past + [results], SEASON - 2)
    return results, [r for season in past for r in season] + results, previous


def player_data():
    """(played matches, upcoming by 'Home|Away'), empty without player data."""
    return players.load() if players.KEY_FILE.exists() else ([], {})


def add_xg(seasons, first_year):
    totals = players.xg_totals(player_data()[0])
    for year, rows in enumerate(seasons, first_year):
        for r in rows:
            xg = totals.get((year, r["HomeTeam"], r["AwayTeam"]))
            if xg and sum(xg):
                r["xg"] = xg


def predictions(today):
    """Everything the page and the forecast log need about the next round."""
    results, history, previous = load()
    fixtures = json.loads((DATA / FIXTURES_FILE).read_text(encoding="utf-8"))
    saved = DATA / "odds.csv"
    odds = parse_odds(saved.read_text(encoding="utf-8")) if saved.exists() else {}
    played, upcoming = player_data()
    squads = players.Model(played, today) if played else None
    model = fit(history, today, previous)
    matches = []
    for m in next_round(fixtures, results, today):
        home, away = m["home"], m["away"]
        info = upcoming.get(f"{home}|{away}")
        own = probabilities(*model_goals(model, squads, home, away, info))
        quoted = odds.get((home, away))
        kickoff = datetime.fromisoformat(info["kickoff"]).astimezone() if info and info.get("kickoff") else None
        matches.append({
            "round": m["round"], "home": home, "away": away, "kickoff": kickoff,
            "date": kickoff.date() if kickoff else date.fromisoformat(m["date"]),
            "own": own, "odds": quoted, "shown": from_market(*quoted) if quoted else own,
            "corners": expected_count(history, today, home, away, "HC", "AC"),
            "yellows": expected_count(history, today, home, away, "HY", "AY"),
            "averages": (averages(results, home, True), averages(results, away, False)),
            "squads": squad_table(squads, info, home, away) if squads else None,
        })
    matches.sort(key=lambda x: (x["date"], x["kickoff"].timestamp() if x["kickoff"] else 0))
    return matches, results[-1]["date"], odds


def squad_table(model, info, home, away):
    """Likely starters of both sides with their figures, or None without a lineup."""
    if not info or not info["lineups"]:
        return None
    sides = {}
    for side, opponent in (("home", away), ("away", home)):
        xi = info["lineups"].get(side, [])
        formation = info.get("formations", {}).get(side)
        rows = [{"id": p["id"], "name": p["name"], "number": p.get("number"), "stats": model.player(p["id"]),
                 "card": model.card_chance(p["id"], opponent, info["referee"])}
                for p in xi]
        lines = players.on_pitch(xi, formation, info["status"] == "confirmed")
        by_id = {r["id"]: r for r in rows}
        rows.sort(key=lambda r: -(r["stats"]["shots"] if r["stats"] else -1))
        sides[side] = {"players": rows, "formation": formation,
                       "lines": lines and [[by_id[p["id"]] for p in line] for line in lines], "out": info["out"].get(side, [])}
    return {**sides, "confirmed": info["status"] == "confirmed", "referee": info["referee_name"]}


LOG_FIELDS = ["kickoff", "home", "away", "updated", "home_p", "draw_p", "away_p", "over_p",
              "odds_home", "odds_draw", "odds_away", "odds_over"]


def read_log():
    saved = DATA / FORECASTS
    if not saved.exists():
        return {}
    with saved.open(newline="", encoding="utf-8") as f:
        return {(r["home"], r["away"]): r for r in csv.DictReader(f)}


def record(matches, now=None):
    """Save each forecast until kick-off; after that the row is never touched again."""
    now = now or datetime.now(timezone.utc)
    log = read_log()
    for m in matches:
        kickoff = m["kickoff"]
        if not kickoff or kickoff <= now:
            continue
        own, quoted = m["own"], m["odds"]
        values = [own["home"], own["draw"], own["away"], own["over"]]
        values += [*quoted[0], quoted[1]] if quoted else [""] * 4
        row = [kickoff.isoformat(), m["home"], m["away"], now.isoformat(timespec="seconds")]
        row += [v if v == "" else f"{v:.4f}" for v in values]
        log[m["home"], m["away"]] = dict(zip(LOG_FIELDS, row))
    temporary = DATA / (FORECASTS + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, LOG_FIELDS)
        writer.writeheader()
        writer.writerows(log.values())
    temporary.replace(DATA / FORECASTS)


def score_log(results):
    """How the saved forecasts did against what happened."""
    finished = {(r["HomeTeam"], r["AwayTeam"]): r for r in results}
    totals, n = {"model": [0, 0.0], "bookmakers": [0, 0.0]}, 0
    for key, row in read_log().items():
        if key not in finished or not row["odds_home"]:
            continue
        r, n = finished[key], n + 1
        actual = 0 if r["FTHG"] > r["FTAG"] else 1 if r["FTHG"] == r["FTAG"] else 2
        for name, columns in (("model", ("home_p", "draw_p", "away_p")),
                              ("bookmakers", ("odds_home", "odds_draw", "odds_away"))):
            probs = [float(row[c]) for c in columns]
            totals[name][0] += max(range(3), key=probs.__getitem__) == actual
            totals[name][1] -= math.log(max(probs[actual], 1e-9))
    if not n:
        return "No finished match with a saved forecast and odds yet."
    return "\n".join([f"{n} matches with a forecast saved before kick-off"] + [
        f"{name:12}correct {hits / n:.0%}  log loss {loss / n:.3f}" for name, (hits, loss) in totals.items()])


def render(today, warning=""):
    try:
        matches, updated, odds = predictions(today)
        warning = " ".join(filter(None, (warning, odds_warning(odds))))
        return page.page(matches, updated, warning)
    except Exception as e:  # show any data problem on the page
        return page.error(repr(e), warning)


def refresh():
    """Download the files. A bad or failed download keeps the saved copy. Returns a warning or ''."""
    DATA.mkdir(exist_ok=True)
    wanted = [(RESULTS_URL, RESULTS_FILE, parse_results),
              (FIXTURES_URL, FIXTURES_FILE, lambda t: json.loads(t)["matches"][0]),
              (ODDS_URL, "odds.csv", parse_odds)]
    wanted += [(PAST_URL.format(y), f"past_{y}.csv", lambda t: parse_results(t, xg=False))
               for y in PAST_SEASONS if not (DATA / f"past_{y}.csv").exists()]
    problems = []
    for url, name, check in wanted:
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                text = response.read().decode("utf-8-sig", errors="replace")
            check(text)
            (DATA / name).write_text(text, encoding="utf-8")
        except Exception as e:
            problems.append(f"{name}: {e}")
    warnings = ["Refresh failed for some files, showing saved data. " + "; ".join(problems)] if problems else []
    try:
        results, _, _ = load()
        fixtures = json.loads((DATA / FIXTURES_FILE).read_text(encoding="utf-8"))
        wanted = {(m["home"], m["away"]) for m in next_round(fixtures, results, date.today())}
        warnings.append(players.refresh(SEASON, wanted))
    except Exception as e:
        warnings.append(f"Player data not refreshed: {e}")
    try:
        record(predictions(date.today())[0])
    except Exception as e:
        warnings.append(f"Forecasts not saved: {e}")
    return " ".join(filter(None, warnings))


def build_site(warning):
    """Write the public page. Any data problem raises, so the page already online stays."""
    matches, updated, odds = predictions(date.today())
    warning = " ".join(filter(None, (warning, odds_warning(odds))))
    site = Path(__file__).parent / "site"
    site.mkdir(exist_ok=True)
    (site / "index.html").write_text(page.page(matches, updated, warning, datetime.now()), encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    warning = ""

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        body = render(date.today(), Handler.warning).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/refresh":
            return self.send_error(404)
        Handler.warning = refresh()
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()


def backtest(results, history, previous, warmup=50, played=()):
    """Predict each match of `results` from earlier days only."""
    scores = {name: [0, 0.0, 0.0, 0] for name in ("model", "base rates", "bookmakers")}
    n = 0
    for i, r in enumerate(results):
        past = [x for x in history if x["date"] < r["date"]]
        quoted = market(r)
        if i < warmup or not past or not quoted:
            continue
        n += 1
        h, a = r["FTHG"], r["FTAG"]
        actual = 0 if h > a else 1 if h == a else 2
        squads = players.Model(played, r["date"]) if played else None
        p = probabilities(*model_goals(fit(history, r["date"], previous), squads, r["HomeTeam"], r["AwayTeam"]))
        base = [sum(test(x["FTHG"], x["FTAG"]) for x in past) / len(past)
                for test in (lambda h, a: h > a, lambda h, a: h == a, lambda h, a: h < a, lambda h, a: h + a > 2)]
        for name, probs, over in (("model", [p["home"], p["draw"], p["away"]], p["over"]),
                                  ("base rates", base[:3], base[3]), ("bookmakers", *quoted)):
            s = scores[name]
            s[0] += max(range(3), key=probs.__getitem__) == actual
            s[1] += sum((q - (k == actual)) ** 2 for k, q in enumerate(probs))
            s[2] -= math.log(max(probs[actual], 1e-9))
            s[3] += (over > 0.5) == (h + a > 2)
    print(f"{n} matches (first {warmup} skipped)")
    print(f"{'':12}{'result':>8}{'Brier':>8}{'log loss':>10}{'over 2.5':>10}   (lower Brier / log loss is better)")
    for name, (hits, brier, loss, over) in scores.items():
        print(f"{name:12}{hits / n:8.0%}{brier / n:8.3f}{loss / n:10.3f}{over / n:10.0%}")


def backtest_past():
    """The two seasons before this one, which were not used to choose the model settings."""
    seasons = []
    for year in range(SEASON - 4, SEASON):
        saved = DATA / f"past_{code(year)}.csv"
        if not saved.exists():
            with urllib.request.urlopen(PAST_URL.format(code(year)), timeout=30) as response:
                text = response.read().decode("utf-8-sig", errors="replace")
            parse_results(text, xg=False)
            saved.write_text(text, encoding="utf-8")
        seasons.append(parse_results(saved.read_text(encoding="utf-8"), xg=False))
    add_xg(seasons, SEASON - 4)
    played = player_data()[0]
    for i in (2, 3):
        print(f"\nSeason {code(SEASON - 4 + i)}")
        # warmup=0: history comes from the seasons before
        backtest(seasons[i], [r for s in seasons[:i + 1] for r in s], {r["HomeTeam"] for r in seasons[i - 1]}, warmup=0, played=played)


def self_test():
    global DATA
    p = probabilities(2.0, 0.8)
    assert abs(p["home"] + p["draw"] + p["away"] - 1) < 1e-9
    assert p["home"] > p["away"]
    q = from_market([0.6, 0.25, 0.15], 0.55)
    assert q["home"] == 0.6 and q["scores"][0][0][0] >= q["scores"][0][0][1]
    head = "Div,Date,HomeTeam,AwayTeam," + ",".join(f"{h},{a}" for _, h, a in STATS)
    win = "I1,01/09/2026,Inter,Monza,3,0,2.5,0.5,18,6,8,2,7,3,1,3"
    lose = "I1,08/09/2026,Monza,Inter,0,2,0.6,2.0,7,15,2,6,3,6,3,1"
    results = parse_results(f"{head}\n{win}\n{lose}\n")
    today = date(2026, 12, 28)
    model = fit(results, today, {"Inter", "Monza"})
    strong, weak = expected_goals(model, "Inter", "Monza")
    assert strong > weak
    fixtures = {"matches": [
        {"round": "Matchday 3", "date": "2027-01-03", "team1": "AC Monza", "team2": "AS Roma"},
        {"round": "Matchday 4", "date": "2027-01-06", "team1": "AS Roma", "team2": "AC Monza"}]}
    upcoming = next_round(fixtures, results, today)
    assert [m["home"] for m in upcoming] == ["Monza"]
    parsed = parse_odds("Div,HomeTeam,AwayTeam,AvgH,AvgD,AvgA,Avg>2.5,Avg<2.5\nI1,Monza,Roma,5,4,1.6,1.8,2\n")
    assert ("Monza", "Roma") in parsed
    saved = DATA / FIXTURES_FILE
    if saved.exists():
        for m in json.loads(saved.read_text(encoding="utf-8"))["matches"]:
            assert m["team1"] in NAMES and m["team2"] in NAMES
    assert code(2026) == "2627" and code(2099) == "9900"
    assert "Romaa" in odds_warning({("Monza", "Romaa"): None}) and not odds_warning({("Monza", "Roma"): None})
    played = [{"date": "2026-09-01", "home": "Inter", "away": "Monza", "referee": 1, "rows": [
        {"id": i, "team": "Inter", "start": True, "min": 90, "shots": i, "on": 0, "fouls": 3 * i, "yellow": i}
        for i in (0, 1)]}] * 3
    squad = players.Model(played, today)
    assert 0 < squad.card_chance(0, "Monza", 1) < squad.card_chance(1, "Monza", 1) < 1
    assert abs(squad.player(1)["shots"] - 1) < 1e-9 and squad.player(99) is None

    # a dearer XI raises its side's expected goals; unknown teams change nothing
    lineups = [{"date": f"2026-09-0{d}", "home": "Inter", "away": "Monza", "referee": 1, "rows": [
        {"id": 1, "team": "Inter", "start": True, "min": 90, "shots": 0, "on": 0, "fouls": 0, "yellow": 0, "value": 9e7},
        {"id": 2, "team": "Monza", "start": True, "min": 90, "shots": 0, "on": 0, "fouls": 0, "yellow": 0, "value": 1e6}]}
        for d in range(1, 5)]
    dear = players.Model(lineups, today)
    assert dear.value_edge("Inter", "Monza") > 0 > dear.value_edge("Monza", "Inter")
    assert dear.value_edge("Inter", "Roma") == 0
    assert model_goals(model, dear, "Inter", "Monza")[0] > expected_goals(model, "Inter", "Monza")[0]

    # forecasts change until kick-off, then freeze
    real, DATA = DATA, Path(tempfile.mkdtemp())
    kickoff = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
    match = {"home": "Inter", "away": "Monza", "kickoff": kickoff, "own": probabilities(2, 1), "odds": None}
    record([match], kickoff.replace(day=1))
    record([{**match, "own": probabilities(1, 2)}], kickoff.replace(day=3))
    assert float(read_log()["Inter", "Monza"]["home_p"]) > 0.5
    DATA = real

    table = squad_table(squad, {"status": "predicted", "referee": 1, "referee_name": None, "out": {},
                                "lineups": {"home": [{"id": 1, "name": "<b>x"}], "away": []}}, "Inter", "Monza")
    shown = page.page([{"round": "Matchday 3", "home": "Inter", "away": "Monza", "kickoff": kickoff,
                        "date": kickoff.date(), "own": probabilities(2, 1), "odds": None,
                        "shown": probabilities(2, 1), "corners": 9, "yellows": 4,
                        "averages": (None, None), "squads": table}], today)
    assert "&lt;b&gt;x" in shown and "<b>x" not in shown and "Round 3" in shown
    assert "class=pitch" not in shown  # no formation: only the table
    public = page.page([], today, built=datetime(2027, 1, 2, 9, 5))
    assert "Updated 2 January, 09:05" in public and "/refresh" not in public and "/refresh" in shown

    # lines run from the team's left to its right, whatever order the source lists them in
    def eleven(names, roles):
        return [{"id": n, "name": f"<i>{n}", "position": r, "number": 1} for n, r in zip(names.split(), roles)]

    def spots(*args):
        return [" ".join(p["id"] for p in line) for line in players.on_pitch(*args)]

    guess = eleven("gk lwb lcb cb rcb rwb lcm rcm lam st ram", "GMDDDMMMMFF")
    assert spots(guess, "3-4-2-1", False) == ["gk", "lcb cb rcb", "lwb lcm rcm rwb", "lam ram", "st"]
    sure = eleven("gk rb rcb lcb lb rcm cm lcm rw st lw", "GDDDDMMMFFF")
    assert spots(sure, "4-3-3", True) == ["gk", "lb lcb rcb rb", "lcm cm rcm", "lw st rw"]
    assert not players.on_pitch(sure, "4-4-3", True) and not players.on_pitch(sure, None, True)
    table = squad_table(squad, {"status": "confirmed", "referee": 1, "referee_name": None, "out": {},
                                "lineups": {"home": sure, "away": guess},
                                "formations": {"home": "4-3-3", "away": "3-4-2-1"}}, "Inter", "Monza")
    drawn = page.lineups({"home": "Inter", "away": "Monza", "squads": table})
    assert drawn.count("class=man>") == 22 and "&lt;i&gt;st" in drawn and "<i>st" not in drawn
    assert drawn.index("&lt;i&gt;rb") < drawn.index("&lt;i&gt;lb")  # home attacks down the page: its right is our left
    print("ok")


if __name__ == "__main__":
    if "--test" in sys.argv:
        self_test()
    elif "--record" in sys.argv:  # refresh and save forecasts without opening the page
        outcome = f"{datetime.now():%Y-%m-%d %H:%M} {refresh() or 'Forecasts saved.'}"
        with (DATA / "record.log").open("a", encoding="utf-8") as log:
            log.write(outcome + "\n")
        print(outcome)
    elif "--site" in sys.argv:  # used by .github/workflows/page.yml
        problem = refresh()
        print(problem or "Data refreshed.")
        build_site(problem)
    elif "--score" in sys.argv:
        print(score_log(load()[0]))
    elif "--backtest" in sys.argv:
        print(refresh())
        backtest(*load())
        backtest_past()
    else:
        Handler.warning = refresh()
        print(f"Open http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
