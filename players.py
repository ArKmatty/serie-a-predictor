"""Player shots, fouls and yellow card chance, from BSD (sports.bzzoiro.com).

Needs a free key in bsd_key.txt. The key is sent only to BSD and never shown.
"""
import json, math, re, time, urllib.error, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from leagues import SERIE_A, learn

ROOT = Path(__file__).parent
KEY_FILE = ROOT / "bsd_key.txt"
API = "https://sports.bzzoiro.com/api/v2/"
RESERVE = 2500  # of BSD's 7,500 requests a day, kept for upcoming matches (PC and GitHub share them)
HISTORY_PER_REFRESH = 300  # played matches downloaded per refresh, over all leagues
left = None  # requests left today, as BSD last said


def cache(league):
    return league.folder(ROOT / "data") / "bsd"


CACHE = cache(SERIE_A)  # used by tools/

# card model settings, chosen on Aug 2025 - mid Jan 2026 (tools/tune_cards.py)
SETTINGS = {"half_life": 800, "prior_90s": 35, "foul_prior_90s": 2, "foul_share": 0.6,
            "referee_power": 1, "opponent_power": 1, "scale": 1.0}


def allowance(header):
    """Requests left, from BSD's `ratelimit` header."""
    found = re.search(r";r=(\d+)", header or "")
    return int(found[1]) if found else None


def get(path):
    global left
    request = urllib.request.Request(API + path, headers={
        "Authorization": "Token " + KEY_FILE.read_text(encoding="utf-8-sig").strip(),
        "User-Agent": "python-client"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                seen = allowance(response.headers.get("ratelimit"))
                left = left if seen is None else seen
                return json.load(response)
        except urllib.error.HTTPError:  # an answer, 429 included: asking again won't help
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2)


def events(league, season_id, **filters):
    query = "".join(f"&{k}={v}" for k, v in filters.items())
    found, page = [], {"next": True}
    while page["next"]:
        page = get(f"events/?league_id={league.bsd}&season_id={season_id}&limit=200&offset={len(found)}{query}")
        found += page["results"]
    return found


def match_record(league, event):
    """One played match: who started and what each player did."""
    stats = get(f"events/{event['id']}/player-stats/")["player_stats"]
    lineups = get(f"events/{event['id']}/lineups/")["lineups"] or {}
    starters = {p["id"] for side in lineups.values() for p in side["players"]}
    sides = {event["home_team_id"]: league.team(event["home_team"]),
             event["away_team_id"]: league.team(event["away_team"])}
    rows = [{"id": s["player_id"], "team": sides[s["team_id"]],
             "start": s["player_id"] in starters, "min": s["minutes_played"],
             "shots": s.get("total_shots") or 0, "on": s.get("shots_on_target") or 0,
             "fouls": s.get("fouls") or 0, "yellow": min(1, s.get("yellow_card") or 0),
             "xg": s.get("expected_goals") or 0, "value": s.get("market_value_eur")}
            for s in stats if s.get("minutes_played") and s["team_id"] in sides]
    mark_starters(rows)
    fill_cards(event["id"], rows)
    return {"date": event["event_date"][:10], "home": sides[event["home_team_id"]], "away": sides[event["away_team_id"]],
            "referee": event.get("referee_id"), "rows": rows}


def mark_starters(rows):
    """Some lineups carry no player ids; then the 11 with most minutes count as starters."""
    for side in {r["team"] for r in rows}:
        mine = sorted((r for r in rows if r["team"] == side), key=lambda r: -r["min"])
        if sum(r["start"] for r in mine) != 11:
            for i, r in enumerate(mine):
                r["start"] = i < 11


def fill_cards(event_id, rows):
    """BSD's player figures lack yellow cards for Aug-Nov 2025; the match timeline has them."""
    if any(r["yellow"] for r in rows):
        return
    booked = {i.get("player_id") for i in get(f"events/{event_id}/incidents/")["incidents"]
              if i.get("type") == "card" and i.get("card_type") != "red"}
    for r in rows:
        r["yellow"] = int(r["id"] in booked)


def to_download(events, saved, left, cap):
    """The unsaved matches the allowance has room for, newest first."""
    if left is not None:
        cap = min(cap, max(0, left - RESERVE) // 3)  # 3 requests a match
    new = sorted((e for e in events if str(e["id"]) not in saved), key=lambda e: e["event_date"], reverse=True)
    return new[:max(0, cap)]


def read_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def update_history(league, season, seasons, cap):
    """Download unsaved matches of this season and the two before. Returns (saved, listed)."""
    folder = cache(league)
    complete = read_json(folder / "complete.json", [])
    have = total = 0
    for year in (season, season - 1, season - 2):
        saved = folder / f"matches_{year}.json"
        matches = read_json(saved, {})
        if year in complete:
            have, total = have + len(matches), total + len(matches)
            continue
        listing = folder / f"events_{year}.json"  # a past season's list never changes: ask once
        listed = read_json(listing, [])
        if not listed:
            listed = [{k: e[k] for k in ("id", "event_date", "home_team", "away_team", "home_team_id",
                                         "away_team_id", "referee_id") if k in e}
                      for e in events(league, seasons[year], status="finished")]
            if listed and year < season:
                write_json(listing, listed)
        new = to_download(listed, matches, left, cap)
        cap -= len(new)
        for i in range(0, len(new), 20):
            batch, stop = new[i:i + 20], None
            with ThreadPoolExecutor(4) as pool:
                jobs = [pool.submit(match_record, league, e) for e in batch]
            for e, job in zip(batch, jobs):
                try:
                    matches[str(e["id"])] = job.result()
                except urllib.error.HTTPError as error:
                    if error.code == 429:
                        stop = error
                except Exception:  # one broken match: tried again next time
                    pass
            write_json(saved, matches)
            if stop:
                raise stop
        missing = sum(str(e["id"]) not in matches for e in listed)
        have, total = have + len(listed) - missing, total + len(listed)
        if listed and not missing and year < season:
            complete.append(year)
            write_json(folder / "complete.json", complete)
    return have, total


def due(entry, kickoff, now):
    """Whether an upcoming match should be asked about again."""
    if not entry or "fetched" not in entry:
        return True
    ahead = kickoff - now
    if ahead <= timedelta(hours=3):
        return True
    return now - datetime.fromisoformat(entry["fetched"]) > timedelta(hours=6 if ahead <= timedelta(hours=24) else 12)


def update_upcoming(league, season_id, wanted, results):
    """Lineups, absences, referee and odds for the (home, away) pairs in `wanted`. Returns the pairs not found."""
    saved = cache(league) / "upcoming.json"
    out = {k: v for k, v in read_json(saved, {}).items() if tuple(k.split("|")) in wanted}
    now = datetime.now(timezone.utc)
    try:
        listed = events(league, season_id, status="notstarted") if wanted else []
        learned = read_json(cache(league) / "names.json", {})
        names = {**league.bsd_names, **learned}
        offered = {names.get(t, t) for e in listed for t in (e["home_team"], e["away_team"])}
        if any(t not in offered for pair in wanted for t in pair):  # a team BSD spells its own way
            finished = [(e["event_date"], e["home_team"], e["away_team"], e["home_score"], e["away_score"])
                        for e in events(league, season_id, status="finished")]
            learned.update(learn(names, finished, results))
            names.update(learned)
            write_json(cache(league) / "names.json", learned)
        for e in listed:
            pair = tuple(names.get(t, t) for t in (e["home_team"], e["away_team"]))
            if pair not in wanted:
                continue
            key = "|".join(pair)
            if due(out.get(key), datetime.fromisoformat(e["event_date"]), now):
                data = get(f"events/{e['id']}/lineups/")
                referee = get(f"events/{e['id']}/").get("referee_id")
                out[key] = {
                    "fetched": now.isoformat(timespec="seconds"),
                    "status": data.get("lineup_status"), "referee": referee,
                    "referee_name": get(f"referees/{referee}/")["name"] if referee else None,
                    "lineups": {side: [{"id": p["id"], "name": p["short_name"] or p["name"], "position": p.get("position"),
                                        "number": p.get("jersey_number")} for p in info["players"]]
                                for side, info in (data.get("lineups") or {}).items()},
                    "formations": {side: info.get("formation") for side, info in (data.get("lineups") or {}).items()},
                    "out": data.get("unavailable_players") or {},
                    "odds": get(f"events/{e['id']}/odds/").get("odds") or {}}
            if key in out:
                out[key]["kickoff"] = e["event_date"]
    finally:  # keep what arrived before a failure
        write_json(saved, out)
    return [pair for pair in sorted(wanted) if "|".join(pair) not in out]


def on_pitch(xi, formation, confirmed):
    """Lines from goalkeeper to attack, each from the team's left to its right. None if players and formation don't fit.

    BSD gives no exact spots, only an order: confirmed lineups run right to left (24 checked, Dec 2026),
    predicted ones left to right, except that a back three puts wing-backs before central midfielders.
    """
    try:
        sizes = [int(n) for n in (formation or "").split("-")]
    except ValueError:
        return None
    keeper = [p for p in xi if p.get("position") == "G"]
    rest = [p for p in xi if p.get("position") != "G"]
    if len(keeper) != 1 or len(rest) != 10 or sum(sizes) != 10 or min(sizes) < 1:
        return None
    if not confirmed and sizes[0] == 3:
        backs = [p for p in rest if p.get("position") == "D"][:3]
        if len(backs) == 3:
            rest = backs + [p for p in rest if p not in backs]
        if sizes[1] >= 4:
            rest.insert(2 + sizes[1], rest.pop(4))  # right wing-back, listed second
        if sizes[-2:] == [2, 1]:
            rest.append(rest.pop(-2))  # striker, listed between the two behind him
    lines = [keeper]
    for n in sizes:
        lines.append(rest[:n][::-1] if confirmed else rest[:n])
        rest = rest[n:]
    return lines


def refresh(league, season, wanted, cap, results=()):
    """Returns (warning or '', matches downloaded). Saved data survives a failure."""
    if not KEY_FILE.exists():
        return "", 0
    before = len(load(league)[0])
    try:
        cache(league).mkdir(parents=True, exist_ok=True)
        seasons = {s["year"]: s["id"] for s in get(f"leagues/{league.bsd}/seasons/")["seasons"]}
        unknown = update_upcoming(league, seasons[season], wanted, results)  # first: it matters more than history
        have, total = update_history(league, season, seasons, cap)
        warnings = [f"No player data found for {home} - {away}." for home, away in unknown]
        if have < total:
            warnings.append(f"Player history still downloading: {have} of {total} matches.")
        warning = " ".join(warnings)
    except Exception as e:
        warning = f"Player data refresh failed, showing saved data: {e}"
    return warning, len(load(league)[0]) - before


def load(league=SERIE_A):
    """(played matches oldest first, upcoming by 'Home|Away')."""
    matches = [m for f in sorted(cache(league).glob("matches_*.json")) for m in read_json(f, {}).values()]
    names = read_json(cache(league) / "names.json", {})
    for m in matches if names else []:  # saved before the name was learned
        m["home"], m["away"] = names.get(m["home"], m["home"]), names.get(m["away"], m["away"])
        for r in m["rows"]:
            r["team"] = names.get(r["team"], r["team"])
    return sorted(matches, key=lambda m: m["date"]), read_json(cache(league) / "upcoming.json", {})


def xg_totals(matches):
    """{(season start year, home, away): (home xG, away xG)}."""
    totals = {}
    for m in matches:
        day = date.fromisoformat(m["date"])
        year = day.year if day.month >= 7 else day.year - 1
        totals[year, m["home"], m["away"]] = tuple(
            sum(r.get("xg", 0) for r in m["rows"] if r["team"] == m[side]) for side in ("home", "away"))
    return totals


class Model:
    """Everything known before `day`."""

    def __init__(self, matches, day, settings=SETTINGS):
        self.s = settings
        self.players = defaultdict(lambda: defaultdict(float))
        referees, against = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0.0])
        total = defaultdict(float)
        self.values, self.lineups = {}, defaultdict(list)
        for m in matches:
            age = (day - date.fromisoformat(m["date"])).days
            if age <= 0:
                continue
            for r in m["rows"]:
                if r.get("value"):
                    self.values[r["id"]] = r["value"]  # matches come oldest first
            for side in (m["home"], m["away"]):
                xi = [r["id"] for r in m["rows"] if r["team"] == side and r["start"]]
                if xi:  # BSD has a few matches without player figures
                    self.lineups[side].append(xi)
            w = 0.5 ** (age / settings["half_life"])
            cards = sum(r["yellow"] for r in m["rows"])
            total["matches"] += w
            total["match_cards"] += w * cards
            if m["referee"]:
                referees[m["referee"]][0] += cards
                referees[m["referee"]][1] += 1
            for side, opponent in ((m["home"], m["away"]), (m["away"], m["home"])):
                against[opponent][0] += w * sum(r["yellow"] for r in m["rows"] if r["team"] == side)
                against[opponent][1] += w
            for r in m["rows"]:
                p = self.players[r["id"]]
                for key in ("min", "shots", "on", "fouls", "yellow"):
                    p[key] += w * r[key]
                    total[key] += w * r[key]
                p["apps"] += w
                if r["start"]:
                    p["starts"] += w
                    p["start_min"] += w * r["min"]
        self.card_rate = total["yellow"] / max(total["min"] / 90, 1e-9)
        self.foul_rate = total["fouls"] / max(total["min"] / 90, 1e-9)
        mean = max(total["match_cards"] / max(total["matches"], 1e-9), 1e-9)
        # a referee or opponent starts as average, worth 10 matches
        self.referee = {k: (c + 10 * mean) / (n + 10) / mean for k, (c, n) in referees.items()}
        self.opponent = {k: (c + 10 * mean / 2) / (n + 10) / (mean / 2) for k, (c, n) in against.items()}

    def player(self, pid):
        """Per-90 averages, or None with less than two full matches."""
        p = self.players.get(pid)
        if not p or p["min"] < 180:
            return None
        nineties = p["min"] / 90
        return {k: p[k] / nineties for k in ("shots", "on", "fouls")}

    def card_chance(self, pid, opponent, referee=None):
        """Chance of a yellow card if he starts, or None before any history."""
        if not self.card_rate:
            return None
        s, p = self.s, self.players.get(pid, {})
        nineties = p.get("min", 0) / 90
        fouls = (p.get("fouls", 0) + s["foul_prior_90s"] * self.foul_rate) / (nineties + s["foul_prior_90s"])
        prior = self.card_rate * (1 - s["foul_share"] + s["foul_share"] * fouls / self.foul_rate)
        rate = (p.get("yellow", 0) + s["prior_90s"] * prior) / (nineties + s["prior_90s"])
        minutes = (p.get("start_min", 0) + 2 * 80) / (p.get("starts", 0) + 2)
        expected = (rate * minutes / 90 * s["scale"]
                    * self.referee.get(referee, 1) ** s["referee_power"]
                    * self.opponent.get(opponent, 1) ** s["opponent_power"])
        return 1 - math.exp(-expected)

    def squad_value(self, team, confirmed=None):
        """Log market value of the XI: the confirmed one, else the average of the last five. None if unknown."""
        recent = self.lineups.get(team, [])
        if len(recent) < 4:
            return None
        elevens = [confirmed] if confirmed else recent[-5:]
        return sum(math.log(sum(self.values.get(p, 3e6) for p in xi)) for xi in elevens) / len(elevens)

    def value_edge(self, home, away, info=None):
        """How much dearer the home XI is than the away XI, in log terms. 0 if either is unknown."""
        xi = {}
        if info and info.get("status") == "confirmed":
            xi = {side: [p["id"] for p in players] for side, players in info["lineups"].items()}
        h, a = self.squad_value(home, xi.get("home")), self.squad_value(away, xi.get("away"))
        return 0.0 if h is None or a is None else h - a
