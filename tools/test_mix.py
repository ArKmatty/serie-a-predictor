"""Does mixing the model into the bookmaker odds beat the odds alone? `python tools/test_mix.py`."""
import math, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import app, players

LEAGUES = ["serie-a", "premier-league", "la-liga", "bundesliga"]  # add ligue-1 once its history is in
WEIGHTS = (0.1, 0.2, 0.3, 0.4, 0.5)


def rows(slug):
    """(model, average odds, closing odds, result) for two past seasons and this one."""
    league = app.leagues.find(slug)
    current, played = app.season(league), app.player_data(league)[0]
    seasons = [app.parse_results(app.read(league, f"past_{app.code(y)}.csv"), xg=False)
               for y in range(current - 4, current)]
    seasons.append(app.parse_results(app.read(league, app.files(current)[0])))
    app.add_xg(league, seasons, current - 4)
    out = []
    for i in (2, 3, 4):
        history = [r for s in seasons[:i + 1] for r in s]
        previous, days = {r["HomeTeam"] for r in seasons[i - 1]}, {}
        for r in seasons[i]:
            quoted, closing = app.market(r), app.implied(r, ("AvgCH", "AvgCD", "AvgCA"))
            if not (quoted and closing):
                continue
            day = r["date"]
            if day not in days:
                days[day] = app.fit(history, day, previous, league.xg_share), players.Model(played, day)
            model, squads = days[day]
            p = app.probabilities(*app.model_goals(model, squads, r["HomeTeam"], r["AwayTeam"],
                                                   strength=league.value_strength))
            actual = 0 if r["FTHG"] > r["FTAG"] else 1 if r["FTHG"] == r["FTAG"] else 2
            out.append(([p["home"], p["draw"], p["away"]], quoted[0], closing, actual))
    return out


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        data = dict(zip(LEAGUES, pool.map(rows, LEAGUES)))
    everything = [row for matches in data.values() for row in matches]
    for column, name in ((1, "average odds"), (2, "closing odds")):
        base = [-math.log(row[column][row[3]]) for row in everything]
        print(f"\n{len(everything)} matches against {name}: log loss {sum(base) / len(base):.4f}")
        for w in WEIGHTS:
            losses = [-math.log(w * row[0][row[3]] + (1 - w) * row[column][row[3]]) for row in everything]
            mean, half = app.difference(losses, base)
            by_league = []
            for slug, matches in data.items():
                gain = [math.log(r[column][r[3]]) - math.log(w * r[0][r[3]] + (1 - w) * r[column][r[3]])
                        for r in matches]
                by_league.append(f"{slug} {sum(gain) / len(gain):+.4f}")
            print(f"model {w:.0%}: {mean:+.4f} (95%: {mean - half:+.4f} to {mean + half:+.4f})  " + ", ".join(by_league))
