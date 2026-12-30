"""Serie A predictor. Run `python app.py`, open http://127.0.0.1:8765 (`--test`, `--backtest`, `--record`, `--score`, `--site`)."""
import csv, io, itertools, json, math, os, re, string, sys, tempfile, urllib.error, urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from typing import NamedTuple
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import leagues
import page
import players
import texts
from leagues import SERIE_A
from season import SPREAD, score_grid, simulate, standings, zones

def code(year):
    """2026 -> "2627", the way football-data.co.uk names a season."""
    return f"{year % 100:02}{(year + 1) % 100:02}"


def results_url(league, year):
    return f"https://football-data.co.uk/mmz4281/{code(year)}/{league.code}.csv"


def fixtures_url(league, year):
    return ("https://raw.githubusercontent.com/openfootball/football.json/master/"
            f"{year}-{(year + 1) % 100:02}/{league.fixtures}.json")


def files(year):
    """Names of a season's results and fixtures files."""
    return f"results_{code(year)}.csv", f"fixtures_{code(year)}.json"


def season_of(day):
    """The year the season around `day` started."""
    return day.year if day.month >= 7 else day.year - 1


def season(league, today=None):
    """The season shown: the new one once both its files are saved, until then the one before."""
    year = season_of(today or date.today())
    return year if all((league.folder(DATA) / name).exists() for name in files(year)) else year - 1


ODDS_URL = "https://football-data.co.uk/fixtures.csv"  # only lists matches a few days ahead
DATA = Path(__file__).parent / "data"
SITE = Path(__file__).parent / "site"
PORT = int(os.environ.get("PORT", 8765))

# label, home column, away column
STATS = [("Goals", "FTHG", "FTAG"), ("xG", "HxG", "AxG"), ("Shots", "HS", "AS"),
         ("On target", "HST", "AST"), ("Corners", "HC", "AC"), ("Yellows", "HY", "AY")]
# Chosen by testing on seasons 2018-19 to 2023-24 (2280 matches).
HALF_LIFE = 150          # days until a match counts half as much
PRIOR = 2                # matches' worth of "average team" mixed into every strength
SOT_SHARE = 0.25         # how much shots on target count against actual goals
# Chosen on 4,257 matches of the five leagues, 2024-25 to 30 December 2026.
ODDS_SHARE = 0.7         # how much a past match's odds count against what happened in it
FIT_HALF_LIFE = 75       # HALF_LIFE for team strengths; corners and cards keep the longer one
BIAS_SHARE = 0.5         # how much of a team's recent disagreement with the odds is corrected
BIAS_GAMES = 5
PROMOTED = (0.8, 1.3)    # starting attack and defence of a promoted team (1 = average)
TOTAL_PULL = 0.4         # how far expected total goals are pulled to the league average
COUNT_PRIOR = 4          # same as PRIOR, for corners and cards
FORECASTS = "forecasts.csv"


def parse_results(text, xg=True):
    """Played matches, oldest first. Raises if the file is not the expected CSV."""
    rows = [r for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))) if r.get("FTHG")]
    for r in rows:
        r["date"] = datetime.strptime(r["Date"], "%d/%m/%Y" if len(r["Date"]) == 10 else "%d/%m/%y").date()
    stats = [(h, a) for label, h, a in STATS if label != "xG"]
    rows = [r for r in rows if all(r[h] and r[a] for h, a in stats)]  # an awarded match has a score only
    for r in rows:
        for h, a in stats:
            r[h], r[a] = float(r[h]), float(r[a])
        if xg:
            r["HxG"], r["AxG"] = (float(r[c]) if r.get(c) else None for c in ("HxG", "AxG"))
    if not rows:
        raise ValueError("no matches in results file")
    return sorted(rows, key=lambda r: r["date"])


def implied(cells, names):
    """Bookmaker odds as probabilities with the margin removed, or None if missing."""
    try:
        inverse = [1 / float(cells[n]) for n in names]
    except (KeyError, ValueError, TypeError, ZeroDivisionError):
        return None
    return [x / sum(inverse) for x in inverse]


def market(cells):
    result, goals = implied(cells, ("AvgH", "AvgD", "AvgA")), implied(cells, ("Avg>2.5", "Avg<2.5"))
    return (result, goals[0]) if result and goals else None


def early_market(info):
    """BSD's odds for an upcoming match, shaped like market(), or None."""
    odds = (info or {}).get("odds") or {}
    result = implied(odds, ("home_win", "draw", "away_win"))
    goals = implied(odds, ("over_25_goals", "under_25_goals"))
    return (result, goals[0]) if result and goals else None


def parse_odds(text, league):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if "HomeTeam" not in (reader.fieldnames or []):
        raise ValueError("not an odds file")
    return {(r["HomeTeam"], r["AwayTeam"]): market(r) for r in reader if r["Div"] == league.code and market(r)}


def fixture_scores(fixtures):
    """(date, home, away, home goals, away goals) of the fixtures file's finished matches."""
    scored = []
    for m in fixtures["matches"]:
        score = m.get("score") or {}
        final = score if isinstance(score, list) else score.get("ft")  # a list is the short form
        if final:
            scored.append((m["date"], m["team1"], m["team2"], *final))
    return scored


def team_names(fixtures, results, league):
    """{fixtures name: results name} for every team that can be matched."""
    names = {r[side]: r[side] for r in results for side in ("HomeTeam", "AwayTeam")}
    names.update(league.names)
    names.update(leagues.learn(league.names, fixture_scores(fixtures), results))
    return names


def final_scores(text):
    """(home, away, home goals, away goals) of every row with a score, awarded matches included."""
    return [(r["HomeTeam"], r["AwayTeam"], int(r["FTHG"]), int(r["FTAG"]))
            for r in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))) if r.get("FTHG") and r.get("FTAG")]


def next_round(fixtures, results, today, league, skipped=None):
    """Upcoming matches up to the end of the next round, plus rearranged ones that fall before it.

    Matches of a team not yet matched to a results name are left out and the name added to `skipped`.
    """
    played = {(r["HomeTeam"], r["AwayTeam"]) for r in results}
    scored = fixture_scores(fixtures)
    names = team_names(fixtures, results, league)
    upcoming, rounds = [], defaultdict(list)
    for m in fixtures["matches"]:
        rounds[m["round"]].append(date.fromisoformat(m["date"]))
        if m["date"] < today.isoformat() or "score" in m:
            continue
        unknown = [t for t in (m["team1"], m["team2"]) if t not in names]
        for name in unknown:
            if sum(name in x[1:3] for x in scored) >= 3:  # it has played enough: something is wrong
                raise KeyError(name)
        if unknown:
            if skipped is not None:
                skipped.update(unknown)
            continue
        home, away = names[m["team1"]], names[m["team2"]]
        if (home, away) not in played:
            upcoming.append({**m, "home": home, "away": away})
    upcoming.sort(key=lambda m: m["date"])

    def near(m):
        """Dates of this round's fixtures within 6 days of `m`."""
        day = date.fromisoformat(m["date"])
        return [d for d in rounds[m["round"]] if abs((d - day).days) <= 6]

    main = next((m for m in upcoming if len(near(m)) >= 2), None)
    if not main:
        return [m for m in upcoming if m["round"] == upcoming[0]["round"]] if upcoming else []
    last = max(near(main)).isoformat()
    return [m for m in upcoming if m["date"] <= last]


def weighted(history, day, half_life=HALF_LIFE):
    """(weight, match) for matches before `day`, newer ones counting more."""
    return [(0.5 ** ((day - r["date"]).days / half_life), r) for r in history if 0 < (day - r["date"]).days < 800]


def fit(history, day, previous, xg_share=SERIE_A.xg_share, odds_share=ODDS_SHARE):
    """Opponent-adjusted attack and defence strength of every team. `previous` = last season's teams."""
    past = weighted(history, day, FIT_HALF_LIFE)
    conversion = sum(r["FTHG"] + r["FTAG"] for _, r in past) / sum(r["HST"] + r["AST"] for _, r in past)
    games = []
    for w, r in past:
        goals = r["FTHG"], r["FTAG"]
        if "xg" in r:
            goals = tuple((1 - xg_share) * g + xg_share * x for g, x in zip(goals, r["xg"]))
        vh, va = ((1 - SOT_SHARE) * g + SOT_SHARE * conversion * r[t] for g, t in zip(goals, ("HST", "AST")))
        if "odds_goals" in r:
            vh, va = ((1 - odds_share) * v + odds_share * o for v, o in zip((vh, va), r["odds_goals"]))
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


def model_goals(model, squads, home, away, info=None, strength=SERIE_A.value_strength):
    """Expected goals, tilted towards the side fielding the more valuable XI."""
    lh, la = expected_goals(model, home, away)
    if squads is None:
        return lh, la
    tilt = math.exp(strength * squads.value_edge(home, away, info) / 2)
    return lh * tilt, la / tilt


def team_bias(gaps):
    """Recent average gap of a team, shrunk towards none while there are few."""
    recent = gaps[-BIAS_GAMES:]
    return sum(recent) / (len(recent) + 2)


class Forecast(NamedTuple):
    model: tuple
    squads: object   # players.Model, or None without player data
    bias: dict       # team -> correction, in log terms of home/away goals
    strength: float

    def goals(self, home, away, info=None):
        lh, la = model_goals(self.model, self.squads, home, away, info, self.strength)
        tilt = math.exp(BIAS_SHARE * (self.bias.get(home, 0) - self.bias.get(away, 0)) / 2)
        return lh * tilt, la / tilt


def corrections(rows, plain, seen):
    """{team: correction} from its last matches with odds in `rows`.

    plain(day) is the uncorrected Forecast as it stood that day; `seen` keeps gaps already worked out.
    """
    games = defaultdict(list)
    for r in rows:
        if market(r):
            games[r["HomeTeam"]].append((1, r))
            games[r["AwayTeam"]].append((-1, r))

    def gap(r):
        """How much stronger the odds rated the home side than the model did."""
        key = r["date"], r["HomeTeam"], r["AwayTeam"]
        if key not in seen:
            result, over = market(r)
            theirs = market_goals(result[0], result[1], over)
            mine = plain(r["date"]).goals(r["HomeTeam"], r["AwayTeam"])
            seen[key] = math.log(theirs[0] / theirs[1]) - math.log(mine[0] / mine[1])
        return seen[key]

    return {t: team_bias([sign * gap(r) for sign, r in mine[-BIAS_GAMES:]]) for t, mine in games.items()}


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


@lru_cache(maxsize=None)
def market_goals(home_p, draw_p, over_p):
    """The expected goals whose probabilities are closest to these."""
    target = (home_p, draw_p, over_p)
    return min(market_table(), key=lambda row: sum((x - y) ** 2 for x, y in zip(row, target)))[3:]


def add_odds(rows):
    """Expected goals implied by each match's closing odds, else by the earlier ones."""
    for r in rows:
        result = implied(r, ("AvgCH", "AvgCD", "AvgCA"))
        goals = implied(r, ("AvgC>2.5", "AvgC<2.5"))
        quoted = (result, goals[0]) if result and goals else market(r)
        if quoted:
            r["odds_goals"] = market_goals(quoted[0][0], quoted[0][1], quoted[1])


def from_market(result, over):
    """Bookmaker probabilities, plus both-score and likely scores from the goals that reproduce them."""
    lh, la = market_goals(result[0], result[1], over)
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
    out = {}
    for s in STATS:
        have = [r for r in games if r.get(s[mine]) is not None and r.get(s[theirs]) is not None]
        if have:
            out[s[0]] = (sum(r[s[mine]] for r in have) / len(have), sum(r[s[theirs]] for r in have) / len(have))
    return out


def read(league, name):
    return (league.folder(DATA) / name).read_text(encoding="utf-8")


def load(league=SERIE_A):
    """(this season's matches, all matches with past seasons, last season's teams)."""
    year = season(league)
    results = parse_results(read(league, files(year)[0]))
    past = [parse_results(read(league, f"past_{code(y)}.csv"), xg=False) for y in (year - 2, year - 1)]
    previous = {r["HomeTeam"] for r in past[-1]}
    add_xg(league, past + [results], year - 2)
    for rows in past + [results]:
        add_odds(rows)
    return results, [r for s in past for r in s] + results, previous


def player_data(league=SERIE_A):
    """(played matches, upcoming by 'Home|Away'), empty without player data."""
    return players.load(league) if players.KEY_FILE.exists() else ([], {})


def add_xg(league, seasons, first_year):
    totals = players.xg_totals(player_data(league)[0])
    for year, rows in enumerate(seasons, first_year):
        for r in rows:
            xg = totals.get((year, r["HomeTeam"], r["AwayTeam"]))
            if xg and sum(xg):
                r["xg"] = xg


def stamp(league):
    """Changes whenever one of the league's data files does."""
    folder = league.folder(DATA)
    paths = [p for pattern in ("results_*.csv", "past_*.csv", "fixtures_*.json") for p in folder.glob(pattern)]
    paths += [*players.cache(league).glob("*.json"), *DATA.glob("odds.csv")]
    return tuple(sorted((str(p), p.stat().st_mtime_ns) for p in paths))


def forecast(league, today):
    """The match model as of `today`, worked out again only when the league's data files change."""
    return cached_forecast(league, today, stamp(league))


@lru_cache(maxsize=16)
def cached_forecast(league, today, stamp):
    results, history, previous = load(league)
    played, upcoming = player_data(league)

    @lru_cache(maxsize=None)
    def plain(day):
        return Forecast(fit(history, day, previous, league.xg_share),
                        players.Model(played, day) if played else None, {}, league.value_strength)

    squads = players.Model(played, today) if played or upcoming else None
    bias = corrections([r for r in results if r["date"] < today], plain, {})
    return Forecast(fit(history, today, previous, league.xg_share), squads, bias, league.value_strength)


def season_table(league, today):
    """Current table and, if every team can be named, the chances of each finishing place."""
    return cached_table(league, today, stamp(league))


@lru_cache(maxsize=16)
def cached_table(league, today, stamp):
    year = season(league)
    text = read(league, files(year)[0])
    results, fixtures = parse_results(text), json.loads(read(league, files(year)[1]))
    scores = final_scores(text)
    names = team_names(fixtures, results, league)
    pairs = [(m["team1"], m["team2"]) for m in fixtures["matches"]]
    unknown = sorted({t for pair in pairs for t in pair if t not in names})
    pairs = [(names.get(h, h), names.get(a, a)) for h, a in pairs]
    table = standings(sorted({t for pair in pairs for t in pair} | {t for s in scores for t in s[:2]}), scores)
    chances = None
    if not unknown:
        saved = DATA / "odds.csv"
        odds = parse_odds(saved.read_text(encoding="utf-8"), league) if saved.exists() else {}
        upcoming, model = player_data(league)[1], forecast(league, today)
        played = {s[:2] for s in scores}
        games = []
        for home, away in pairs:
            if (home, away) in played:
                continue
            info = upcoming.get(f"{home}|{away}")
            quoted = odds.get((home, away)) or early_market(info)
            goals = (market_goals(quoted[0][0], quoted[0][1], quoted[1]) if quoted
                     else model.goals(home, away, info))
            games.append((home, away, *goals))
        chances = simulate(table, games, SPREAD)
    return {"table": table, "chances": chances, "unknown": unknown, "updated": results[-1]["date"]}


def predictions(league, today):
    """Everything the page and the forecast log need about the next round."""
    results, history, _ = load(league)
    fixtures = json.loads(read(league, files(season(league))[1]))
    saved = DATA / "odds.csv"
    odds = parse_odds(saved.read_text(encoding="utf-8"), league) if saved.exists() else {}
    upcoming = player_data(league)[1]
    model = forecast(league, today)
    squads = model.squads
    matches = []
    skipped = set()
    for m in next_round(fixtures, results, today, league, skipped):
        home, away = m["home"], m["away"]
        info = upcoming.get(f"{home}|{away}")
        own = probabilities(*model.goals(home, away, info))
        quoted, early = odds.get((home, away)), early_market(info)
        used = quoted or early
        kickoff = datetime.fromisoformat(info["kickoff"]).astimezone() if info and info.get("kickoff") else None
        matches.append({
            "round": m["round"], "home": home, "away": away, "kickoff": kickoff,
            "date": kickoff.date() if kickoff else date.fromisoformat(m["date"]),
            "own": own, "odds": quoted, "early": early, "fetched": (info or {}).get("fetched"), "shown": from_market(*used) if used else own,
            "odds_source": "average" if quoted else "early" if early else None,
            "corners": expected_count(history, today, home, away, "HC", "AC"),
            "yellows": expected_count(history, today, home, away, "HY", "AY"),
            "averages": (averages(results, home, True), averages(results, away, False)),
            "squads": squad_table(squads, info, home, away) if squads else None,
        })
    matches.sort(key=lambda x: (x["date"], x["kickoff"].timestamp() if x["kickoff"] else 0))
    note = [("appear_later", {"teams": ", ".join(sorted(skipped))})] if skipped else []
    return matches, results[-1]["date"], note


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


LOG_FIELDS = ["league", "kickoff", "home", "away", "updated", "home_p", "draw_p", "away_p", "over_p",
              "odds_home", "odds_draw", "odds_away", "odds_over",  # football-data only
              "early_home", "early_draw", "early_away", "early_over",  # first BSD odds seen
              "last_home", "last_draw", "last_away", "last_over", "last_at"]  # latest before kick-off


def log_key(slug, kickoff, home, away):
    """One row per fixture and season, so next year's meeting doesn't overwrite this one."""
    return slug, season_of(date.fromisoformat(kickoff[:10])), home, away


def read_log():
    """{(league slug, season, home, away): row}. Rows saved before there were leagues are Serie A."""
    saved = DATA / FORECASTS
    if not saved.exists():
        return {}
    with saved.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["league"] = r.get("league") or SERIE_A.slug
    return {log_key(r["league"], r["kickoff"], r["home"], r["away"]): r for r in rows}


def record(league, matches, now=None):
    """Save each forecast until kick-off; after that the row is never touched again."""
    now = now or datetime.now(timezone.utc)
    log = read_log()

    def cells(quoted):
        return [f"{v:.4f}" for v in (*quoted[0], quoted[1])] if quoted else [""] * 4

    for m in matches:
        kickoff = m["kickoff"]
        if not kickoff or kickoff <= now:
            continue
        key = log_key(league.slug, kickoff.isoformat(), m["home"], m["away"])
        own = m["own"]
        old = log.get(key, {})
        first, last = ([old.get(f"{kind}_{c}") for c in ("home", "draw", "away", "over")] for kind in ("early", "last"))
        row = [league.slug, kickoff.isoformat(), m["home"], m["away"], now.isoformat(timespec="seconds")]
        row += [f"{own[k]:.4f}" for k in ("home", "draw", "away", "over")]
        quote = m.get("early")
        row += cells(m["odds"]) + (first if first[0] else cells(quote))
        row += [*cells(quote), m.get("fetched") or ""] if quote else [*(v or "" for v in last), old.get("last_at") or ""]
        log[key] = dict(zip(LOG_FIELDS, row))
    temporary = DATA / (FORECASTS + ".tmp")
    with temporary.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, LOG_FIELDS)
        writer.writeheader()
        writer.writerows(log.values())
    temporary.replace(DATA / FORECASTS)


def finished_rows(league, log, results):
    """(saved row, result) for this league's forecasts whose match has been played."""
    finished = {(season_of(r["date"]), r["HomeTeam"], r["AwayTeam"]): r for r in results}
    return [(row, finished[year, home, away]) for (slug, year, home, away), row in log.items()
            if slug == league.slug and (year, home, away) in finished]


def track_record(league, log, results):
    """Finished matches with a forecast saved before kick-off, newest first."""
    def probabilities_of(row, kind, names=("home", "draw", "away")):
        return [float(row[f"{kind}_{n}"]) for n in names] if row.get(f"{kind}_home") else None

    out = []
    for row, r in finished_rows(league, log, results):
        h, a = int(r["FTHG"]), int(r["FTAG"])
        model = [float(row[c]) for c in ("home_p", "draw_p", "away_p")]
        bookmakers = probabilities_of(row, "odds") or probabilities_of(row, "last")
        out.append({"date": r["date"], "home": r["HomeTeam"], "away": r["AwayTeam"], "score": f"{h}-{a}",
                    "shown": bookmakers or model, "model": model, "bookmakers": bookmakers,
                    "actual": 0 if h > a else 1 if h == a else 2})
    return sorted(out, key=lambda x: x["date"], reverse=True)


def rates(rows):
    """(hit rate, log loss) of the page, the model and the bookmakers, on the matches that have odds."""
    both = [r for r in rows if r["bookmakers"]]

    def of(key):
        if not both:
            return None
        hits = sum(max(range(3), key=r[key].__getitem__) == r["actual"] for r in both)
        return hits / len(both), -sum(math.log(max(r[key][r["actual"]], 1e-9)) for r in both) / len(both)

    return {"matches": len(both), "page": of("shown"), "model": of("model"), "bookmakers": of("bookmakers")}


def tally(name, columns, rows):
    """One line: how often the favourite of these probabilities won, and their log loss."""
    hits, loss = 0, 0.0
    for row, r in rows:
        actual = 0 if r["FTHG"] > r["FTAG"] else 1 if r["FTHG"] == r["FTAG"] else 2
        probs = [float(row[c]) for c in columns]
        hits += max(range(3), key=probs.__getitem__) == actual
        loss -= math.log(max(probs[actual], 1e-9))
    return f"{name:12}correct {hits / len(rows):.0%}  log loss {loss / len(rows):.3f}"


def score_log(results_by_slug):
    """How the saved forecasts did against what happened, per league."""
    log, blocks = read_log(), []
    for league in leagues.LEAGUES:
        rows = finished_rows(league, log, results_by_slug.get(league.slug, []))
        lines = []
        for column, name in (("odds", "bookmakers"), ("early", "early odds"), ("last", "last odds")):
            both = [x for x in rows if x[0].get(f"{column}_home")]
            if both:
                lines += [f"{len(both)} matches with a forecast and {name} saved before kick-off",
                          tally("model", ("home_p", "draw_p", "away_p"), both),
                          tally(name, (f"{column}_home", f"{column}_draw", f"{column}_away"), both)]
        if lines:
            blocks.append("\n".join([league.title, *lines]))
    return "\n\n".join(blocks) or "No finished match with a saved forecast and odds yet."


def draw(league, tab, today, warning=(), built=None, lang="en"):
    """One page, for the local server and the public site. Raises on a data problem."""
    if tab == "table":
        return page.table(league, season_table(league, today), warning, built, lang)
    if tab == "record":
        rows = track_record(league, read_log(), load(league)[1])  # past seasons too: the record carries over
        return page.record(league, rows, rates(rows), warning, built, lang)
    matches, updated, note = predictions(league, today)
    return page.page(league, matches, updated, [*warning, *note], built, lang)


def render(league, tab, lang, today, warning=()):
    try:
        return draw(league, tab, today, warning, lang=lang)
    except Exception as e:  # show any data problem on the page
        return page.error(league, repr(e), warning, tab=tab, lang=lang)


def download(url, path, check):
    """Save `url` to `path` only if `check` accepts the text."""
    with urllib.request.urlopen(url, timeout=30) as response:
        text = response.read().decode("utf-8-sig", errors="replace")
    check(text)
    path.write_text(text, encoding="utf-8")


def refresh():
    """Download the files. A bad or failed download keeps the saved copy.

    Returns {league slug: warnings}, each warning a (key in texts, values) pair.
    """
    DATA.mkdir(exist_ok=True)
    shared = []
    try:
        download(ODDS_URL, DATA / "odds.csv", lambda t: parse_odds(t, SERIE_A))
    except Exception as e:
        shared = [f"odds.csv: {e}"]
    out, history = {}, players.HISTORY_PER_REFRESH
    for league in leagues.LEAGUES:
        problems, warnings = list(shared), []
        try:
            folder = league.folder(DATA)
            folder.mkdir(exist_ok=True)
            def fetch(url, name, check, quiet=False):
                try:
                    download(url, folder / name, check)
                except Exception as e:
                    if not quiet:
                        problems.append(f"{name}: {e}")

            def fetch_season(year, quiet=False):
                results_file, fixtures_file = files(year)
                fetch(results_url(league, year), results_file, parse_results, quiet)
                fetch(fixtures_url(league, year), fixtures_file, lambda t: json.loads(t)["matches"][0], quiet)

            now = season_of(date.today())
            # in summer the new season's files may simply not be published yet
            fetch_season(now, quiet=date.today().month in (7, 8))
            year = season(league)
            if year != now and not all((folder / name).exists() for name in files(year)):
                fetch_season(year)
            for past in (year - 2, year - 1):
                if not (folder / f"past_{code(past)}.csv").exists():
                    fetch(results_url(league, past), f"past_{code(past)}.csv", lambda t: parse_results(t, xg=False))
            try:
                results = load(league)[0]
                fixtures = json.loads(read(league, files(year)[1]))
                pairs = {(m["home"], m["away"]) for m in next_round(fixtures, results, date.today(), league)}
                warning, downloaded = players.refresh(league, year, pairs, history, results)
                history -= downloaded
                warnings += warning
            except Exception as e:
                warnings.append(("players_not_refreshed", {"error": str(e)}))
            try:
                record(league, predictions(league, date.today())[0])
            except Exception as e:
                warnings.append(("forecasts_not_saved", {"error": str(e)}))
        except Exception as e:  # one league's trouble must not stop the others
            warnings.append(("refresh_failed", {"error": str(e)}))
        if problems:
            warnings.insert(0, ("refresh_files", {"details": "; ".join(problems)}))
        out[league.slug] = warnings
    return out


def summary(warnings):
    return " ".join(f"{leagues.find(slug).title}: {texts.sentences('en', w)}" for slug, w in warnings.items() if w)


def build_site(warnings):
    """Write the public pages. A page that fails keeps its last good copy. Returns the failed leagues' titles."""
    pages = DATA / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    failed, broken = [], 0
    for league, tab, lang in HOMES.values():
        name = "-".join([league.slug, *([lang] if lang != "en" else []), *([tab] if tab != "round" else [])])
        kept, warning = pages / f"{name}.html", warnings.get(league.slug, [])
        try:
            text = draw(league, tab, date.today(), warning, datetime.now(), lang)
            kept.write_text(text, encoding="utf-8")
        except Exception as e:
            broken += 1
            if league.title not in failed:
                failed.append(league.title)
            text = (kept.read_text(encoding="utf-8") if kept.exists()
                    else page.error(league, repr(e), warning, datetime.now(), tab, lang))
        folder = SITE / page.address(league, tab, lang)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "index.html").write_text(text, encoding="utf-8")
    if broken == len(HOMES):
        raise RuntimeError("every page failed, so the pages online stay")
    return failed


# path -> (league, tab, language)
HOMES = {"/" + page.address(league, tab, lang): (league, tab, lang)
         for lang in texts.LANGUAGES for league in leagues.LEAGUES for tab in page.TABS}


class Handler(BaseHTTPRequestHandler):
    warnings = {}

    def redirect(self, status, path):
        self.send_response(status)
        self.send_header("Location", path)
        self.end_headers()

    def do_GET(self):
        if self.path not in HOMES:
            return self.redirect(301, self.path + "/") if self.path + "/" in HOMES else self.send_error(404)
        league, tab, lang = HOMES[self.path]
        body = render(league, tab, lang, date.today(), Handler.warnings.get(league.slug, [])).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        home = self.path.removesuffix("refresh")
        if home == self.path or home not in HOMES:
            return self.send_error(404)
        Handler.warnings = refresh()
        self.redirect(303, home)


def backtest(league, results, history, previous, warmup=50, played=()):
    """Predict each match of `results` from earlier days only."""
    scores = {name: [0, 0.0, 0.0, 0] for name in ("model", "base rates", "bookmakers")}
    n, seen = 0, {}

    @lru_cache(maxsize=None)
    def plain(day):
        return Forecast(fit(history, day, previous, league.xg_share),
                        players.Model(played, day) if played else None, {}, league.value_strength)

    for i, r in enumerate(results):
        past = [x for x in history if x["date"] < r["date"]]
        quoted = market(r)
        if i < warmup or not past or not quoted:
            continue
        n += 1
        h, a = r["FTHG"], r["FTAG"]
        actual = 0 if h > a else 1 if h == a else 2
        bias = corrections([x for x in results if x["date"] < r["date"]], plain, seen)
        p = probabilities(*plain(r["date"])._replace(bias=bias).goals(r["HomeTeam"], r["AwayTeam"]))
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


# name -> (with xG, with squad value, share of past odds)
VERSIONS = {"neither": (False, False, ODDS_SHARE), "xG": (True, False, ODDS_SHARE), "value": (False, True, ODDS_SHARE),
            "both": (True, True, ODDS_SHARE), "no odds": (True, True, 0)}


def difference(losses, base):
    """(mean, 95% half-width) of the per-match differences in log loss."""
    gaps = [a - b for a, b in zip(losses, base)]
    mean = sum(gaps) / len(gaps)
    variance = sum((g - mean) ** 2 for g in gaps) / (len(gaps) - 1)
    return mean, 1.96 * math.sqrt(variance / len(gaps))


def compare(league):
    """Log loss with and without xG and squad value, on the same matches: two past seasons and this one."""
    current, played = season(league), player_data(league)[0]
    losses = {name: [] for name in VERSIONS}
    squads_at = lru_cache(maxsize=None)(lambda day: players.Model(played, day))
    seasons = [parse_results(read(league, f"past_{code(y)}.csv"), xg=False) for y in range(current - 4, current)]
    seasons.append(parse_results(read(league, files(current)[0])))
    add_xg(league, seasons, current - 4)
    for rows in seasons:
        add_odds(rows)
    for i in (2, 3, 4):
        history = [r for s in seasons[:i + 1] for r in s]
        previous = {r["HomeTeam"] for r in seasons[i - 1]}
        fits = lru_cache(maxsize=None)(
            lambda day, with_xg, share: fit(history, day, previous, league.xg_share if with_xg else 0, share))
        versions = {name: (lru_cache(maxsize=None)(
            lambda day, v=v: Forecast(fits(day, v[0], v[2]), squads_at(day) if v[1] else None, {}, league.value_strength)), {})
            for name, v in VERSIONS.items()}
        for r in seasons[i]:
            if not market(r):
                continue
            day, home, away = r["date"], r["HomeTeam"], r["AwayTeam"]
            earlier = [x for x in seasons[i] if x["date"] < day]
            actual = 0 if r["FTHG"] > r["FTAG"] else 1 if r["FTHG"] == r["FTAG"] else 2
            for name, (plain, seen) in versions.items():
                p = probabilities(*plain(day)._replace(bias=corrections(earlier, plain, seen)).goals(home, away))
                losses[name].append(-math.log(max((p["home"], p["draw"], p["away"])[actual], 1e-9)))
    n = len(losses["neither"])
    print(f"\n{league.title}: {n} matches, seasons {code(current - 2)} to {code(current)}")
    for name, values in losses.items():
        mean, half = difference(values, losses["neither"])
        gap = "" if name == "neither" else f"  vs neither {mean:+.4f} (95%: {mean - half:+.4f} to {mean + half:+.4f})"
        print(f"{name:8} log loss {sum(values) / n:.4f}{gap}")


def backtest_past(league):
    """The two seasons before this one, which were not used to choose the model settings."""
    seasons = []
    current = season(league)
    for year in range(current - 4, current):
        saved = league.folder(DATA) / f"past_{code(year)}.csv"
        if not saved.exists():
            download(results_url(league, year), saved, lambda t: parse_results(t, xg=False))
        seasons.append(parse_results(saved.read_text(encoding="utf-8"), xg=False))
    add_xg(league, seasons, current - 4)
    for rows in seasons:
        add_odds(rows)
    played = player_data(league)[0]
    for i in (2, 3):
        print(f"\nSeason {code(current - 4 + i)}")
        # warmup=0: history comes from the seasons before
        backtest(league, seasons[i], [r for s in seasons[:i + 1] for r in s], {r["HomeTeam"] for r in seasons[i - 1]}, warmup=0, played=played)


def check_cut_download():
    """BSD's allowance runs out half way: what arrived is kept and the next refresh continues."""
    matches = [{"id": i, "event_date": f"2026-09-01T{i % 24:02}:00:00+00:00", "home_team": "Inter", "away_team": "Monza",
                "home_team_id": 1, "away_team_id": 2} for i in range(40)]

    def source(limit):
        calls = itertools.count()

        def get(path):
            if path.startswith("leagues/"):
                return {"seasons": [{"year": y, "id": y} for y in (2024, 2025, 2026)]}
            if path.startswith("events/?"):
                wanted = "status=finished" in path and "season_id=2026&" in path
                return {"results": matches if wanted else [], "next": None}
            if path.endswith("player-stats/"):
                if next(calls) >= limit:
                    raise urllib.error.HTTPError(path, 429, "Too Many Requests", {}, None)
                return {"player_stats": []}
            return {"lineups": None} if path.endswith("lineups/") else {"incidents": []}
        return get

    real = players.get, players.ROOT, players.KEY_FILE
    with tempfile.TemporaryDirectory() as folder:
        try:
            players.ROOT, players.KEY_FILE = Path(folder), Path(folder)
            players.get = source(25)
            warning, downloaded = players.refresh(SERIE_A, 2026, set(), 300)
            assert "429" in texts.sentences("en", warning) and downloaded == 25 and len(players.load()[0]) == 25
            players.get = source(100)
            assert players.refresh(SERIE_A, 2026, set(), 300) == ([], 15)
        finally:
            players.get, players.ROOT, players.KEY_FILE = real


def check_site():
    """A league that fails keeps its last good page; only all of them failing stops the publish."""
    global DATA, SITE, predictions
    global season_table, load
    real = DATA, SITE, predictions, season_table, load
    broken, broken_table = set(), set()

    def stub(league, today):
        if league.slug in broken:
            raise KeyError("New Town FC")
        return [], today, []

    def table_stub(league, today):
        if league.slug in broken_table:
            raise KeyError("New Town FC")
        return {"table": [], "chances": None, "unknown": [], "updated": today}

    def load_stub(league=SERIE_A):
        if league.slug in broken:
            raise KeyError("New Town FC")
        return [], [], set()

    def built(slug, tab="round"):
        return (SITE / page.address(leagues.find(slug), tab) / "index.html").read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory() as folder:
        try:
            DATA, SITE, predictions, season_table = Path(folder) / "data", Path(folder) / "site", stub, table_stub
            load = load_stub
            DATA.mkdir()
            assert build_site({}) == [] and all(built(x.slug) for x in leagues.LEAGUES)
            drawn = list(SITE.rglob("index.html"))
            assert len(drawn) == 30
            for file in drawn:
                for href in re.findall("href='([^']*)'", file.read_text(encoding="utf-8")):
                    assert (file.parent / href / "index.html").exists(), (file, href)
            good = built("la-liga")
            broken = {"la-liga"}
            warned = [("refresh_failed", {"error": "A warning."})]
            assert build_site({"serie-a": warned}) == ["La Liga"]
            assert built("la-liga") == good and "A warning." in built("serie-a")
            # a broken Table tab keeps its old copy and does not hold back the Round tab
            broken, broken_table = set(), {"la-liga"}
            old_table = built("la-liga", "table")
            assert build_site({"la-liga": [("refresh_failed", {"error": "Fresh."})]}) == ["La Liga"]
            assert built("la-liga", "table") == old_table and "Fresh." in built("la-liga")
            broken = {"la-liga"}
            (DATA / "pages" / "la-liga.html").unlink()
            build_site({})
            error = built("la-liga")
            assert "New Town FC" in error and "href='../bundesliga/'" in error and "Refresh data" not in error
            broken = broken_table = {x.slug for x in leagues.LEAGUES}
            try:
                build_site({})
                raise AssertionError("published with every league failing")
            except RuntimeError:
                pass
        finally:
            DATA, SITE, predictions, season_table, load = real


def check_new_season():
    """No yearly edits: the season follows the files, and a new team's names are learned from scores."""
    global DATA
    assert season_of(date(2027, 6, 30)) == 2026 and season_of(date(2027, 7, 1)) == 2027
    real = DATA
    with tempfile.TemporaryDirectory() as folder:
        try:
            DATA = Path(folder)
            assert season(SERIE_A, date(2027, 7, 10)) == 2026  # new files not published yet
            for name in files(2027):
                (DATA / name).write_text("x", encoding="utf-8")
            assert season(SERIE_A, date(2027, 7, 10)) == 2027
        finally:
            DATA = real

    def row(day, home, away, hg, ag):
        return {"date": date(2027, 8, day), "HomeTeam": home, "AwayTeam": away, "FTHG": hg, "FTAG": ag}

    results = [row(20, "Bari", "Inter", 1, 2), row(20, "Roma", "Pisa", 0, 0)]
    known = {"Inter FC": "Inter", "AS Roma": "Roma"}
    theirs = [("2027-08-20", "SSC Bari", "Inter FC", 1, 2), ("2027-08-20", "AS Roma", "Pisa SC", 0, 0)]
    assert leagues.learn(known, theirs, results) == {"SSC Bari": "Bari", "Pisa SC": "Pisa"}
    # two unknown teams and one match: not enough to be sure
    assert leagues.learn({}, theirs[:1], results) == {}

    def fixture(day, home, away, **more):
        return {"round": "Matchday 2", "date": f"2027-08-{day}", "team1": home, "team2": away, **more}

    fixtures = {"matches": [fixture(20, "SSC Napoli", "AS Roma"), fixture(28, "AS Roma", "Nuova Squadra"),
                            fixture(28, "Como 1907", "US Lecce")]}
    fixtures["matches"].append(fixture(10, "Como 1907", "US Lecce", score=[0, 0]))  # the source's short form
    skipped = set()
    shown = next_round(fixtures, results, date(2027, 8, 25), SERIE_A, skipped)
    assert [m["home"] for m in shown] == ["Como"] and skipped == {"Nuova Squadra"}
    # a team that keeps playing and still can't be matched is a real failure
    fixtures["matches"] += [fixture(n, "Nuova Squadra", "AS Roma", score={"ft": [9, 9]}) for n in (10, 11, 12)]
    try:
        next_round(fixtures, results, date(2027, 8, 25), SERIE_A)
        raise AssertionError("a lost team went unnoticed")
    except KeyError:
        pass


def check_season_table():
    """Unplayed fixtures are simulated whatever their date; an awarded match counts and is not replayed."""
    global DATA, simulate
    real = DATA, simulate, players.KEY_FILE
    head = "Div,Date,HomeTeam,AwayTeam," + ",".join(f"{h},{a}" for _, h, a in STATS)
    results = "\n".join([head, "I1,01/09/2026,Inter,Monza,3,0,2,0,18,6,8,2,7,3,1,3",
                         "I1,08/09/2026,Monza,Inter,0,2,0,2,7,15,2,6,3,6,3,1", "I1,09/09/2026,Roma,Monza,0,2" + "," * 10])
    fixtures = [{"round": "Matchday 1", "date": "2026-09-01", "team1": home, "team2": away} for home, away in
                (("FC Internazionale Milano", "AC Monza"), ("AC Monza", "FC Internazionale Milano"),
                 ("AS Roma", "AC Monza"), ("FC Internazionale Milano", "AS Roma"))]  # the last one was postponed
    seen = []
    with tempfile.TemporaryDirectory() as folder:
        try:
            DATA, players.KEY_FILE = Path(folder), Path(folder) / "no-key"
            year = season_of(date.today())
            for name in (files(year)[0], f"past_{code(year - 1)}.csv", f"past_{code(year - 2)}.csv"):
                (DATA / name).write_text(results, encoding="utf-8")
            (DATA / files(year)[1]).write_text(json.dumps({"matches": fixtures}), encoding="utf-8")
            simulate = lambda table, games, spread=0.0: seen.extend(g[:2] for g in games) or {}
            data = season_table(SERIE_A, date(2026, 12, 28))
            assert seen == [("Inter", "Roma")] and data["chances"] == {} and data["unknown"] == []
            assert [(r["team"], r["points"]) for r in data["table"]] == [("Inter", 6), ("Monza", 3), ("Roma", 0)]
            fixtures.append({"round": "Matchday 2", "date": "2027-01-01", "team1": "Nuova Squadra", "team2": "AS Roma"})
            (DATA / files(year)[1]).write_text(json.dumps({"matches": fixtures}), encoding="utf-8")
            data = season_table(SERIE_A, date(2026, 12, 29))
            assert data["chances"] is None and data["unknown"] == ["Nuova Squadra"]
            assert any(r["team"] == "Nuova Squadra" and r["points"] == 0 for r in data["table"])
        finally:
            DATA, simulate, players.KEY_FILE = real


def check_table_page():
    def data(size, chances=True):
        names = ["Inter", "Roma"] + [f"Team{n}" for n in range(size - 2)]
        table = standings(names, [("Inter", "Roma", 2, 0)])
        places = {t: [0] * size for t in names}
        places["Inter"][0], places["Inter"][5] = 0.61, 0.39
        places["Roma"][0], places["Roma"][5] = 0.004, 0.996
        return {"table": table, "unknown": [] if chances else ["Nuova <b>"], "updated": date(2026, 9, 1),
                "chances": {t: {"places": p, "points": 50.0} for t, p in places.items()} if chances else None}

    shown = page.table(SERIE_A, data(20))
    assert "Inter" in shown and "61%" in shown and "&lt;1%" in shown and ">–<" in shown and "Play-off" not in shown
    assert "Play-off" in page.table(leagues.find("bundesliga"), data(18))
    without = page.table(SERIE_A, data(20, chances=False))
    assert "Inter" in without and "Nuova &lt;b&gt;" in without and "61%" not in without


def check_track_record():
    def saved(home, away, **odds):
        row = {"league": "serie-a", "home": home, "away": away, "home_p": "0.2", "draw_p": "0.3", "away_p": "0.5"}
        return log_key("serie-a", "2027-01-02T12:00:00+00:00", home, away), {**row, **odds}

    def played(day, home, away, hg, ag):
        return {"date": day, "HomeTeam": home, "AwayTeam": away, "FTHG": float(hg), "FTAG": float(ag)}

    football = {"odds_home": "0.6", "odds_draw": "0.25", "odds_away": "0.15"}
    last = {"last_home": "0.1", "last_draw": "0.2", "last_away": "0.7"}
    log = dict([saved("Inter", "Monza", **football, **last), saved("Roma", "Como", **last),
                saved("Lazio", "Genoa", **football), saved("Bari", "Pisa")])
    results = [played(date(2025, 9, 1), "Lazio", "Genoa", 1, 0),  # last season's meeting
               played(date(2027, 1, 2), "Inter", "Monza", 2, 0), played(date(2027, 1, 3), "Roma", "Como", 1, 1)]
    rows = track_record(SERIE_A, log, results)
    assert [r["home"] for r in rows] == ["Roma", "Inter"] and rows[0]["score"] == "1-1" and rows[0]["actual"] == 1
    assert rows[1]["shown"] == [0.6, 0.25, 0.15] and rows[0]["shown"] == [0.1, 0.2, 0.7]
    assert rows[1]["model"] == [0.2, 0.3, 0.5]
    bare = track_record(SERIE_A, log, results + [played(date(2027, 1, 4), "Bari", "Pisa", 0, 1)])
    assert bare[0]["bookmakers"] is None and bare[0]["shown"] == bare[0]["model"]
    stats = rates(bare)
    assert stats["matches"] == 2 and stats["page"] == stats["bookmakers"] and stats["model"] != stats["page"]
    assert stats["page"][0] == 0.5 and rates([bare[0]])["page"] is None

    assert "The first results arrive after the next round." in page.record(SERIE_A, [], rates([]))
    named = [{**rows[0], "home": "<b>"}]
    shown = page.record(SERIE_A, named * 49, rates(named * 49))
    assert "&lt;b&gt;" in shown and "<b> –" not in shown and "Too early to judge" in shown
    assert "Too early to judge" not in page.record(SERIE_A, named * 50, rates(named * 50))


def check_italian():
    fields = lambda t: {f for _, f, _, _ in string.Formatter().parse(t) if f}
    assert all(set(t) == {"en", "it"} and all(t.values()) and fields(t["en"]) == fields(t["it"]) for t in texts.TEXTS.values())
    assert texts.day("it", date(2027, 1, 2)) == "sabato 2 gennaio" and texts.day("en", date(2027, 1, 2)) == "Saturday 2 January"
    assert texts.number("it", 9.46, 1) == "9,5" and texts.number("en", 9.46, 1) == "9.5"
    assert texts.reason("it", "Muscle Injury") == "infortunio muscolare"
    assert texts.reason("en", "yellow_card_accumulation_suspension") == "suspended, yellow cards"
    assert texts.reason("it", "<New> thing") == "<New> thing"

    squad = players.Model([], date(2026, 12, 28))
    eleven = [{"id": n, "name": f"P{n}", "position": "G" if not n else "D", "number": n} for n in range(11)]
    info = {"status": "confirmed", "referee": None, "referee_name": None, "formations": {"home": "4-4-2", "away": "4-4-2"},
            "out": {"home": [{"name": "A", "reason": "<New> thing"}, {"name": "B", "reason": "Muscle Injury"}]},
            "lineups": {"home": eleven, "away": eleven}}
    lineup = squad_table(squad, info, "Inter", "Monza")
    stats = {label: (1.5, 0.5) for label, _, _ in STATS}
    match = {"round": "Matchday 3", "home": "Inter", "away": "Monza", "kickoff": None, "date": date(2027, 1, 2),
             "own": probabilities(2, 1), "shown": probabilities(2, 1), "corners": 9.46, "yellows": 4.0,
             "averages": (stats, stats), "squads": lineup, "odds": None, "odds_source": "early"}
    names = ["Inter"] + [f"Team{n}" for n in range(17)]
    data = {"table": standings(names, []), "unknown": [], "updated": date(2026, 9, 1),
            "chances": {t: {"places": [1 / 18] * 18, "points": 40.0} for t in names}}
    row = {"date": date(2027, 1, 2), "home": "Inter", "away": "Monza", "score": "2-0", "actual": 0,
           "shown": [0.6, 0.2, 0.2], "model": [0.5, 0.3, 0.2], "bookmakers": [0.6, 0.2, 0.2]}
    built = datetime(2027, 1, 2, 9, 5)

    def pages(lang):
        warned = [("history", {"have": 1, "total": 2})]
        return [page.page(SERIE_A, [match, {**match, "odds_source": None, "squads": None}], date(2027, 1, 2), warned, lang=lang),
                page.page(SERIE_A, [], date(2027, 1, 2), built=built, lang=lang),
                page.table(SERIE_A, data, lang=lang), page.table(SERIE_A, {**data, "chances": None, "unknown": ["X"]}, lang=lang),
                page.record(SERIE_A, [row], rates([row]), lang=lang), page.record(SERIE_A, [], rates([]), lang=lang),
                page.error(SERIE_A, "boom", tab="table", lang=lang)]

    italian, english = pages("it"), pages("en")
    left = [(n, t["en"]) for n, html in enumerate(italian) for t in texts.TEXTS.values()
            if not fields(t["en"]) and t["en"] != t["it"] and f">{t['en']}<" in html]
    assert not left, left
    assert all("<html lang=it>" in html for html in italian) and "Giornata 3" in italian[0]
    assert "Scudetto" in italian[2] and "Title" in english[2]
    assert "href='../../table/'" in italian[2] and "href='../it/table/'" in english[2]  # the same page, other language
    assert "infortunio muscolare" in italian[0] and "Muscle Injury" in english[0]
    assert all("&lt;New&gt; thing" in html and "<New>" not in html for html in (italian[0], english[0]))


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
    with_xg = [{**r, "xg": (0.0, 5.0)} for r in results]
    assert fit(with_xg, today, {"Inter", "Monza"}, 0)[2] == model[2] != fit(with_xg, today, {"Inter", "Monza"}, 0.5)[2]
    lh, la = market_goals(0.6, 0.25, 0.55)
    assert lh > la and abs(probabilities(lh, la)["home"] - 0.6) < 0.03
    priced = [{"AvgCH": "2", "AvgCD": "4", "AvgCA": "4", "AvgC>2.5": "2", "AvgC<2.5": "2", "AvgH": "9"}, {"AvgCH": "2"}]
    add_odds(priced)
    assert priced[0]["odds_goals"] == market_goals(0.5, 0.25, 0.5) and "odds_goals" not in priced[1]
    with_odds = [{**r, "odds_goals": (0.2, 3.0)} for r in results]
    teams = {"Inter", "Monza"}
    assert fit(with_odds, today, teams, odds_share=0)[2] == model[2] != fit(with_odds, today, teams)[2]
    # odds of a match on the day itself are never used
    same_day = {**results[-1], "date": today, "odds_goals": (9.0, 0.1)}
    assert fit(with_odds + [same_day], today, teams)[2:] == fit(with_odds, today, teams)[2:]
    assert weighted(results, today)[0][0] == 0.5 ** ((today - results[0]["date"]).days / 150)
    assert team_bias([]) == 0 and abs(team_bias([0.7]) - 0.7 / 3) < 1e-9
    assert abs(team_bias([9, 1, 1, 1, 1, 1]) - 5 / 7) < 1e-9
    plain, tilted = Forecast(model, None, {}, 0.15), Forecast(model, None, {"Inter": 0.4}, 0.15)
    assert plain.goals("Inter", "Monza") == expected_goals(model, "Inter", "Monza")
    assert abs(tilted.goals("Inter", "Monza")[0] / plain.goals("Inter", "Monza")[0] - math.exp(0.1)) < 1e-9
    strong, weak = expected_goals(model, "Inter", "Monza")
    assert strong > weak
    fixtures = {"matches": [
        {"round": "Matchday 3", "date": "2027-01-03", "team1": "AC Monza", "team2": "AS Roma"},
        {"round": "Matchday 4", "date": "2027-01-06", "team1": "AS Roma", "team2": "AC Monza"}]}
    upcoming = next_round(fixtures, results, today, leagues.SERIE_A)
    assert [m["home"] for m in upcoming] == ["Monza"]
    parsed = parse_odds("Div,HomeTeam,AwayTeam,AvgH,AvgD,AvgA,Avg>2.5,Avg<2.5\nI1,Monza,Roma,5,4,1.6,1.8,2\n", leagues.SERIE_A)
    assert ("Monza", "Roma") in parsed
    assert code(2026) == "2627" and code(2099) == "9900"
    england = leagues.find("premier-league")
    assert england.folder(Path("d")) == Path("d/premier-league") and leagues.SERIE_A.folder(Path("d")) == Path("d")
    assert england.team("Wolverhampton") == "Wolves" and england.team("Arsenal") == "Arsenal"
    assert results_url(england, 2026).endswith("/2627/E0.csv") and fixtures_url(england, 2027).endswith("/2027-28/en.1.json")
    check_new_season()
    assert [(x.xg_share, x.value_strength) for x in leagues.LEAGUES] == [(0.25, 0.3)] + [(0.5, 0.15)] * 4
    mean, half = difference([1.0, 0.8, 1.0, 0.8], [1.0] * 4)
    assert abs(mean + 0.1) < 1e-9 and 0 < half < 0.2

    # an awarded match has a score but no shots: skipped. A blank xG alone keeps the match.
    awarded = "I1,02/09/2026,Roma,Monza,0,2" + "," * 10
    no_xg = "I1,03/09/2026,Roma,Inter,1,1,,,9,9,3,3,5,5,2,2"
    kept = parse_results(f"{head}\n{win}\n{awarded}\n{no_xg}\n")
    assert [r["HomeTeam"] for r in kept] == ["Inter", "Roma"] and "xG" not in averages(kept, "Roma", True)

    # a rearranged match does not hide the round; the last match of a round still stands alone
    def fixture(n, day, home, away, **more):
        return {"round": f"Matchday {n}", "date": day, "team1": home, "team2": away, **more}
    moved = {"matches": [fixture(3, "2026-09-12", "AS Roma", "Torino FC"), fixture(3, "2026-12-30", "AC Monza", "AS Roma"),
                         fixture(18, "2027-01-02", "Como 1907", "US Lecce"), fixture(18, "2027-01-03", "SS Lazio", "Genoa CFC"),
                         fixture(18, "2027-03-10", "Udinese Calcio", "Parma Calcio 1913")]}
    assert [m["home"] for m in next_round(moved, [], today, leagues.SERIE_A)] == ["Monza", "Como", "Lazio"]
    monday = {"matches": [fixture(17, "2026-12-27", "SS Lazio", "Genoa CFC", score={}), fixture(17, "2026-12-28", "AS Roma", "AC Monza"),
                          fixture(18, "2027-01-02", "Como 1907", "US Lecce"), fixture(18, "2027-01-02", "Torino FC", "Venezia FC")]}
    assert [m["home"] for m in next_round(monday, [], today, leagues.SERIE_A)] == ["Roma"]

    played = [{"date": "2026-09-01", "home": "Inter", "away": "Monza", "referee": 1, "rows": [
        {"id": i, "team": "Inter", "start": True, "min": 90, "shots": i, "on": 0, "fouls": 3 * i, "yellow": i}
        for i in (0, 1)]}] * 3
    squad = players.Model(played, today)
    assert 0 < squad.card_chance(0, "Monza", 1) < squad.card_chance(1, "Monza", 1) < 1
    assert abs(squad.player(1)["shots"] - 1) < 1e-9 and squad.player(99) is None

    # a match BSD has without player figures is no lineup at all
    empty = players.Model([{"date": f"2026-09-0{d}", "home": "Inter", "away": "Monza", "referee": 1, "rows": []}
                           for d in range(1, 6)], today)
    assert empty.value_edge("Inter", "Monza") == 0

    # a dearer XI raises its side's expected goals; unknown teams change nothing
    lineups = [{"date": f"2026-09-0{d}", "home": "Inter", "away": "Monza", "referee": 1, "rows": [
        {"id": 1, "team": "Inter", "start": True, "min": 90, "shots": 0, "on": 0, "fouls": 0, "yellow": 0, "value": 9e7},
        {"id": 2, "team": "Monza", "start": True, "min": 90, "shots": 0, "on": 0, "fouls": 0, "yellow": 0, "value": 1e6}]}
        for d in range(1, 5)]
    dear = players.Model(lineups, today)
    assert dear.value_edge("Inter", "Monza") > 0 > dear.value_edge("Monza", "Inter")
    assert dear.value_edge("Inter", "Roma") == 0
    assert model_goals(model, dear, "Inter", "Monza")[0] > expected_goals(model, "Inter", "Monza")[0]

    assert players.allowance('"football";r=1706;t=27936') == 1706 and players.allowance(None) is None
    listed = [{"id": i, "event_date": f"2026-09-{i:02}T18:00:00+00:00"} for i in range(1, 6)]
    assert [e["id"] for e in players.to_download(listed, {"5": {}}, None, 2)] == [4, 3]  # newest first, saved ones skipped
    assert players.to_download(listed, {}, players.RESERVE, 300) == []
    assert len(players.to_download(listed, {}, players.RESERVE + 6, 300)) == 2  # 3 requests a match

    noon = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)

    def hours(n):
        return timedelta(hours=n)

    def seen(n):
        return {"fetched": (noon - hours(n)).isoformat()}

    assert players.due(None, noon + hours(90), noon)
    assert players.due(seen(0.4), noon + hours(2), noon)  # within 3 hours of kick-off: every time
    assert not players.due(seen(5), noon + hours(20), noon) and players.due(seen(7), noon + hours(20), noon)
    assert not players.due(seen(11), noon + hours(90), noon) and players.due(seen(13), noon + hours(90), noon)
    table = standings(["Inter", "Roma", "Como", "Bari"], [("Inter", "Roma", 2, 0), ("Como", "Inter", 1, 1)])
    assert [(r["team"], r["points"], r["gd"]) for r in table] == [("Inter", 4, 2), ("Como", 1, 0), ("Bari", 0, 0), ("Roma", 0, -2)]
    over = simulate(table, [])
    assert over["Inter"]["places"] == [1, 0, 0, 0] and over["Inter"]["points"] == 4
    games = [("Roma", "Como", 1.5, 1.0), ("Bari", "Inter", 0.8, 2.0)]
    chances = simulate(table, games)
    assert chances == simulate(table, games)
    assert all(abs(sum(c["places"][i] for c in chances.values()) - 1) < 1e-9 for i in range(4))
    assert abs(sum(chances["Roma"]["places"]) - 1) < 1e-9
    z = zones([0.1] * 4 + [0] * 11 + [0.2, 0.3, 0.1])
    assert abs(z["top4"] - 0.4) < 1e-9 and z["playoff"] == 0.2 and abs(z["down"] - 0.4) < 1e-9
    assert zones([0.05] * 20)["playoff"] is None and abs(zones([0.05] * 20)["down"] - 0.15) < 1e-9
    assert ("Roma", "Monza", 0, 2) in final_scores(f"{head}\n{win}\n{awarded}\n")
    check_season_table()
    check_cut_download()
    check_site()

    quote = {"home_win": 2.0, "draw": 4.0, "away_win": 4.0, "over_25_goals": 2.0, "under_25_goals": 2.0}
    assert early_market({"odds": quote}) == ([0.5, 0.25, 0.25], 0.5)
    assert early_market({"odds": {**quote, "draw": None}}) is None and early_market({}) is None and early_market(None) is None

    # forecasts change until kick-off, then freeze
    real, DATA = DATA, Path(tempfile.mkdtemp())
    kickoff = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
    match = {"home": "Inter", "away": "Monza", "kickoff": kickoff, "own": probabilities(2, 1), "odds": None}
    record(SERIE_A, [match], kickoff.replace(day=1))
    record(SERIE_A, [{**match, "own": probabilities(1, 2)}], kickoff.replace(day=3))
    assert float(read_log()["serie-a", 2026, "Inter", "Monza"]["home_p"]) > 0.5

    # a log saved before there were leagues is kept; the first early odds seen are never overwritten
    old = "kickoff,home,away,updated,home_p,draw_p,away_p,over_p,odds_home,odds_draw,odds_away,odds_over\n"
    (DATA / FORECASTS).write_text(old + "2027-01-02T12:00:00+00:00,Inter,Monza,x,0.7000,0.2,0.1,0.5,,,,\n", encoding="utf-8")
    arsenal = {**match, "home": "Arsenal", "away": "Everton"}
    record(england, [{**arsenal, "early": ([0.5, 0.25, 0.25], 0.5)}], kickoff.replace(day=1))
    record(england, [{**arsenal, "early": ([0.6, 0.2, 0.2], 0.5)}], kickoff.replace(day=1))
    assert read_log()["serie-a", 2026, "Inter", "Monza"]["home_p"] == "0.7000"
    assert read_log()["premier-league", 2026, "Arsenal", "Everton"]["early_home"] == "0.5000"
    # the latest odds before kick-off follow along, with the time they were fetched
    row = read_log()["premier-league", 2026, "Arsenal", "Everton"]
    assert row["last_home"] == "0.6000" and row["last_at"] == ""
    record(england, [{**arsenal, "early": ([0.7, 0.2, 0.1], 0.5), "fetched": "T1"}], kickoff.replace(day=1))
    record(england, [{**arsenal, "early": None}], kickoff.replace(day=1))  # odds gone: keep what we had
    row = read_log()["premier-league", 2026, "Arsenal", "Everton"]
    assert (row["early_home"], row["last_home"], row["last_at"]) == ("0.5000", "0.7000", "T1")
    DATA = real

    table = squad_table(squad, {"status": "predicted", "referee": 1, "referee_name": None, "out": {},
                                "lineups": {"home": [{"id": 1, "name": "<b>x"}], "away": []}}, "Inter", "Monza")
    shown = page.page(leagues.SERIE_A, [{"round": "Matchday 3", "home": "Inter", "away": "Monza", "kickoff": kickoff,
                        "date": kickoff.date(), "own": probabilities(2, 1), "odds": None, "odds_source": None,
                        "shown": probabilities(2, 1), "corners": 9, "yellows": 4,
                        "averages": (None, None), "squads": table}], today)
    assert "&lt;b&gt;x" in shown and "<b>x" not in shown and "Round 3" in shown
    assert "class=pitch" not in shown  # no formation: only the table
    public = page.page(leagues.SERIE_A, [], today, built=datetime(2027, 1, 2, 9, 5))
    assert "Updated 2 January, 09:05" in public and "Refresh data" not in public and "Refresh data" in shown
    assert "href='./' aria-current=page>Serie A" in page.nav(leagues.SERIE_A)
    assert "href='premier-league/'>Premier League" in page.nav(leagues.SERIE_A)
    assert "href='../'>Serie A" in page.nav(england) and "href='../la-liga/'>La Liga" in page.nav(england)
    assert "<title>Premier League predictor" in page.page(england, [], today)
    one = {"round": "Matchday 3", "home": "Inter", "away": "Monza", "kickoff": None, "date": kickoff.date(),
           "own": probabilities(2, 1), "shown": probabilities(2, 1), "corners": 9, "yellows": 4,
           "averages": (None, None), "squads": None, "odds": None}
    assert "Figures from early bookmaker odds, which can still move." in page.match({**one, "odds_source": "early"})
    assert "Figures from bookmaker odds (average)." in page.match({**one, "odds_source": "average"})

    assert page.address(leagues.SERIE_A) == "" and page.address(england, "table", "it") == "it/premier-league/table/"
    assert page.link("", "") == "./" and page.link("premier-league/table/", "") == "../../"
    assert page.link("premier-league/table/", "la-liga/table/") == "../../la-liga/table/"
    check_table_page()
    check_track_record()
    check_italian()

    # before any history is downloaded, lineups still show, without figures
    bare = squad_table(players.Model([], today), {"status": "predicted", "referee": None, "referee_name": None, "out": {},
                       "lineups": {"home": [{"id": 1, "name": "Kane"}], "away": []}}, "Inter", "Monza")
    drawn = page.lineups({"home": "Inter", "away": "Monza", "squads": bare})
    assert "Kane" in drawn and "<td>–</td></tr>" in drawn and "%" not in drawn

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
        outcome = f"{datetime.now():%Y-%m-%d %H:%M} {summary(refresh()) or 'Forecasts saved.'}"
        with (DATA / "record.log").open("a", encoding="utf-8") as log:
            log.write(outcome + "\n")
        print(outcome)
    elif "--site" in sys.argv:  # used by .github/workflows/page.yml
        warnings = refresh()
        print(summary(warnings) or "Data refreshed.")
        failed = build_site(warnings)
        if failed:
            print(f"Kept the last good page for: {', '.join(failed)}.")
            if "GITHUB_OUTPUT" in os.environ:  # the workflow then fails the run, so GitHub sends an email
                with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
                    out.write(f"failed={', '.join(failed)}\n")
    elif "--score" in sys.argv:
        print(score_log({l.slug: load(l)[0] for l in leagues.LEAGUES if (l.folder(DATA) / files(season(l))[0]).exists()}))
    elif "--backtest" in sys.argv:
        slug = next((a for a in sys.argv[1:] if not a.startswith("-")), SERIE_A.slug)
        league = leagues.find(slug)
        print(summary({slug: refresh()[slug]}) or "Data refreshed.")
        results, history, previous = load(league)
        backtest(league, results, history, previous, played=player_data(league)[0])
        backtest_past(league)
        compare(league)
    else:
        Handler.warnings = refresh()
        print(f"Open http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
