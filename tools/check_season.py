"""Are the season percentages honest? Forecast past seasons from halfway and compare with the final tables.

`python tools/check_season.py` (needs the past_*.csv files that --backtest downloads)."""
import csv, io, math, sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app, leagues, players, season

SPREADS = (0.0, 0.1, 0.2, 0.3, 0.4)
BANDS = (0, 0.05, 0.2, 0.4, 0.6, 0.8, 0.95, 1.01)


def day_of(row):
    return datetime.strptime(row["Date"], "%d/%m/%Y" if len(row["Date"]) == 10 else "%d/%m/%y").date()


def run(slug):
    """{spread: [(chance, happened)]} for title, top 4 and down, over three seasons of one league."""
    league = leagues.find(slug)
    year = app.season(league)
    texts = [app.read(league, f"past_{app.code(y)}.csv") for y in range(year - 4, year)]
    seasons = [app.parse_results(t, xg=False) for t in texts]
    app.add_xg(league, seasons, year - 4)
    for rows in seasons:
        app.add_odds(rows)
    played = app.player_data(league)[0]
    out = {s: [] for s in SPREADS}
    for i in (1, 2, 3):
        history = [r for s in seasons[:i + 1] for r in s]
        previous = {r["HomeTeam"] for r in seasons[i - 1]}
        day = seasons[i][len(seasons[i]) // 2]["date"]  # half the matches played

        @lru_cache(maxsize=None)
        def plain(then):
            return app.Forecast(app.fit(history, then, previous, league.xg_share),
                                players.Model(played, then) if played else None, {}, league.value_strength)

        before = [r for r in seasons[i] if r["date"] < day]
        model = plain(day)._replace(bias=app.corrections(before, plain, {}))
        every = app.final_scores(texts[i])
        dated = [r for r in csv.DictReader(io.StringIO(texts[i].lstrip("\ufeff"))) if r.get("FTHG")]
        then = app.final_scores(texts[i].split("\n")[0] + "\n" + "".join(
            ",".join(r.values()) + "\n" for r in dated if day_of(r) < day))
        teams = sorted({t for s in every for t in s[:2]})
        done = {s[:2] for s in then}
        games = [(h, a, *model.goals(h, a)) for h, a, _, _ in every if (h, a) not in done]
        table = season.standings(teams, then)
        order = [r["team"] for r in season.standings(teams, every)]
        for spread in SPREADS:
            chances = season.simulate(table, games, spread)
            for team, c in chances.items():
                got = season.zones([int(order[p] == team) for p in range(len(order))])
                mine = season.zones(c["places"])
                out[spread] += [(mine[k], got[k]) for k in ("title", "top4", "down")]
    return out


def loss(rows):
    total = 0.0
    for p, happened in rows:
        p = min(max(p, 0.005), 0.995)
        total -= math.log(p if happened else 1 - p)
    return total / len(rows)


if __name__ == "__main__":
    with ProcessPoolExecutor() as pool:
        parts = list(pool.map(run, [x.slug for x in leagues.LEAGUES]))
    for spread in SPREADS:
        rows = [x for part in parts for x in part[spread]]
        print(f"\nspread {spread}: log loss {loss(rows):.4f} over {len(rows)} chances")
        print("  predicted      cases  mean said  happened")
        for low, high in zip(BANDS, BANDS[1:]):
            band = [x for x in rows if low <= x[0] < high]
            if band:
                print(f"  {low:4.0%} - {min(high, 1):4.0%}  {len(band):6}  {sum(p for p, _ in band) / len(band):9.1%}"
                      f"  {sum(h for _, h in band) / len(band):8.1%}")
