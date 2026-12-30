"""League table and season simulation. No file access."""
import itertools, math, random

LOW_SCORE = -0.12        # Dixon-Coles correction for 0-0, 1-0, 0-1, 1-1
SPREAD = 0.1             # how much a team's strength varies per simulated season (tools/check_season.py)
RUNS, BATCH = 10_000, 100  # simulated seasons, and how many share one draw of team strengths


def score_grid(lh, la):
    def poisson(lam):
        return [math.exp(-lam) * lam ** k / math.factorial(k) for k in range(11)]

    grid = {(h, a): p * q for h, p in enumerate(poisson(lh)) for a, q in enumerate(poisson(la))}
    for (h, a), factor in (((0, 0), 1 - lh * la * LOW_SCORE), ((0, 1), 1 + lh * LOW_SCORE),
                           ((1, 0), 1 + la * LOW_SCORE), ((1, 1), 1 - LOW_SCORE)):
        grid[h, a] *= factor
    total = sum(grid.values())
    return {score: p / total for score, p in grid.items()}


def standings(teams, scores):
    """Rows sorted by points, goal difference, goals. `scores` are (home, away, home goals, away goals)."""
    rows = {t: {"team": t, "played": 0, "gd": 0, "goals": 0, "points": 0} for t in teams}
    for home, away, hg, ag in scores:
        for team, mine, theirs in ((home, hg, ag), (away, ag, hg)):
            row = rows[team]
            row["played"] += 1
            row["gd"] += mine - theirs
            row["goals"] += mine
            row["points"] += 3 if mine > theirs else 1 if mine == theirs else 0
    return sorted(rows.values(), key=lambda r: (-r["points"], -r["gd"], -r["goals"]))


def key(points, gd, goals):
    """One number that sorts like (points, goal difference, goals) and can be added to."""
    return points * 10 ** 8 + gd * 10 ** 4 + goals


# what each score of score_grid adds to (home, away), in the grid's order
ADDS = [(key(3 if h > a else 1 if h == a else 0, h - a, h), key(3 if a > h else 1 if h == a else 0, a - h, a))
        for h in range(11) for a in range(11)]


def simulate(table, games, spread=0.0, seed=1):
    """{team: {"places": [chance of 1st, 2nd, ...], "points": expected points}}. `games` are (home, away, lh, la)."""
    rng = random.Random(seed)
    teams = [r["team"] for r in table]
    index = {t: i for i, t in enumerate(teams)}
    start = [key(r["points"], r["gd"], r["goals"]) for r in table]
    places, points = [[0] * len(teams) for _ in teams], [0] * len(teams)
    weights = {}
    for _ in range(RUNS // BATCH):
        shift = {t: rng.gauss(0, spread) if spread else 0.0 for t in teams}
        seasons = [start[:] for _ in range(BATCH)]
        for home, away, lh, la in games:
            tilt = math.exp((shift[home] - shift[away]) / 2)
            goals = lh * tilt, la / tilt
            if goals not in weights:
                weights[goals] = list(itertools.accumulate(score_grid(*goals).values()))
            h, a = index[home], index[away]
            for keys, (x, y) in zip(seasons, rng.choices(ADDS, cum_weights=weights[goals], k=BATCH)):
                keys[h] += x
                keys[a] += y
        for keys in seasons:
            order = sorted(range(len(teams)), key=lambda i: (keys[i], rng.random()), reverse=True)
            for place, i in enumerate(order):
                places[i][place] += 1
                points[i] += round(keys[i] / 10 ** 8)
    return {t: {"places": [n / RUNS for n in places[i]], "points": points[i] / RUNS} for i, t in enumerate(teams)}


def zones(places):
    """Chances of the title, the top four and relegation. 18 teams: the 16th plays off."""
    down = 2 if len(places) == 18 else 3
    return {"title": places[0], "top4": sum(places[:4]), "down": sum(places[-down:]),
            "playoff": places[-3] if len(places) == 18 else None}
