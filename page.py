"""The page: one round as a pools slip. All downloaded text is escaped."""
from collections import Counter
from html import escape

from leagues import LEAGUES, SERIE_A
from season import zones

TABS = ("round", "table", "record")
FOLDERS = {"round": "", "table": "table/", "record": "record/"}
TAB_NAMES = {"round": "Round", "table": "Table", "record": "Track record"}

STYLE = """
:root{color-scheme:light dark;font-family:system-ui,sans-serif;line-height:1.45;
  --line:light-dark(#0000001a,#ffffff1f);--soft:light-dark(#00000008,#ffffff0a);
  --dim:light-dark(#5c5c5c,#a3a3a3);--pick:light-dark(#dcefd9,#1f4426);--warn:light-dark(#8a4b00,#f0b04a)}
body{max-width:46rem;margin:auto;padding:1rem;font-variant-numeric:tabular-nums}
nav{display:flex;flex-wrap:wrap;gap:.25rem;margin-bottom:.8rem}
nav a{display:flex;align-items:center;min-height:2.75rem;padding:0 .7rem;border-radius:.5rem;color:inherit;text-decoration:none}
nav a:hover{background:var(--soft)}nav a[aria-current]{background:var(--pick);font-weight:600}
header{display:flex;justify-content:space-between;align-items:center;gap:1rem}
h1{margin:0;font-size:1.5rem}h2{margin:1.2rem 0 .3rem;font-size:.9rem}
.dim,small{color:var(--dim)}
button{font:inherit;padding:.5rem .9rem;border-radius:.5rem;border:1px solid var(--line);background:var(--soft);color:inherit;cursor:pointer}
.row{display:grid;grid-template-columns:3rem minmax(0,1fr) repeat(3,2.8rem) repeat(2,3.2rem);gap:.25rem;align-items:center}
.row>span:nth-child(n+3){text-align:center}
.labels{font-size:.75rem;color:var(--dim);padding:.2rem 0}
details.match{border-top:1px solid var(--line)}
details.match>summary{list-style:none;cursor:pointer;min-height:2.75rem;font-size:.95rem}
details.match>summary::-webkit-details-marker{display:none}
details.match>summary:hover,details.match[open]>summary{background:var(--soft)}
.sign{padding:.3rem 0;border-radius:.35rem;color:var(--dim)}
.sign.pick{background:var(--pick);color:inherit;font-weight:600}
.open{padding:.6rem .8rem 1rem;background:var(--soft);border-radius:.6rem;margin-bottom:.6rem;font-size:.9rem}
.facts{display:flex;flex-wrap:wrap;gap:.3rem 1.4rem;margin:0 0 .6rem}
table{width:100%;border-collapse:collapse}
td,th{padding:.2rem .3rem;text-align:right}
th{font-weight:600}
.left{text-align:left}
.tabs{border-bottom:1px solid var(--line);padding-bottom:.4rem}
.standings{font-size:.9rem}.standings td{border-top:1px solid var(--line);padding-block:.4rem}
.pitch{--chalk:light-dark(#2f6b3a59,#ffffff2e);background:light-dark(#e3f0df,#15291a);border:2px solid var(--chalk);border-radius:.4rem;overflow:hidden}
.half{position:relative;display:flex;flex-direction:column;gap:.7rem;padding:.6rem .3rem 1rem}
.half.away{border-top:2px solid var(--chalk);padding:1rem .3rem .6rem}
.half::before,.half::after{content:"";position:absolute;left:50%;translate:-50%;border:2px solid var(--chalk);pointer-events:none}
.half::before{width:52%;height:4rem}
.half::after{width:10.6rem;height:5.3rem}
.home::before{top:-2px}.away::before{bottom:-2px}
.home::after{bottom:0;border-bottom:0;border-radius:11rem 11rem 0 0}
.away::after{top:0;border-top:0;border-radius:0 0 11rem 11rem}
.team{position:absolute;left:.6rem;font-size:.8rem;z-index:1}
.home .team{top:.5rem}.away .team{bottom:.5rem}
.line{display:flex;justify-content:space-around;position:relative}
.man{flex:1 1 0;min-width:0;max-width:8.5rem;display:flex;flex-direction:column;align-items:center;text-align:center;line-height:1.25}
.shirt{width:1.7rem;height:1.7rem;border-radius:50%;display:grid;place-items:center;font-size:.75rem;font-weight:600}
.home .shirt{background:light-dark(#1d3b24,#e9f3e6);color:light-dark(#fff,#15291a)}
.away .shirt{background:light-dark(#fff,#15291a);box-shadow:inset 0 0 0 2px light-dark(#1d3b24,#e9f3e6)}
.name{font-size:.8rem;font-weight:600;margin-top:.15rem;overflow-wrap:anywhere}
.figures{font-size:.75rem;white-space:nowrap}
.card::before{content:"";display:inline-block;width:.5em;height:.7em;margin-right:.25em;border-radius:1px;background:#e8b600}
.risk{color:var(--warn);font-weight:600}
details details{margin-top:.6rem}
details details>summary{cursor:pointer;padding:.3rem 0}
[role=alert]{border:1px solid var(--warn);border-radius:.5rem;padding:.6rem .8rem}
@media (max-width:34rem){
  .row{grid-template-columns:2.6rem minmax(0,1fr) repeat(3,2.3rem)}
  .row>span:nth-child(n+6){display:none}
  .open{padding:.6rem .4rem}td,th{padding:.2rem .15rem}
  .wide{display:none}.standings{font-size:.8rem}
  .half{padding-inline:0}.name{font-size:.7rem}.figures{font-size:.68rem}.team{max-width:22%}.team b{display:block}}
"""


REFRESH = "<form method=post action=refresh><button>Refresh data</button></form>"  # relative: stays on the league


def address(league, tab="round", lang="en"):
    """A page's folder from the site root, such as it/premier-league/table/."""
    return ("it/" if lang == "it" else "") + ("" if league is SERIE_A else f"{league.slug}/") + FOLDERS[tab]


def link(here, there):
    """Relative link between two addresses, so it works locally and on the public site."""
    a, b = here.split("/")[:-1], there.split("/")[:-1]
    same = 0
    while same < min(len(a), len(b)) and a[same] == b[same]:
        same += 1
    return "../" * (len(a) - same) + "".join(f"{part}/" for part in b[same:]) or "./"


def nav(league, tab="round", lang="en"):
    """Links to every league on the same tab, then to this league's tabs."""
    here = address(league, tab, lang)

    def anchor(there, label, current):
        return f"<a href='{link(here, there)}'{' aria-current=page' if current else ''}>{escape(label)}</a>"

    others = "".join(anchor(address(x, tab, lang), x.title, x is league) for x in LEAGUES)
    tabs = "".join(anchor(address(league, t, lang), TAB_NAMES[t], t == tab) for t in TABS)
    return f"<nav aria-label=Leagues>{others}</nav><nav class=tabs aria-label=Sections>{tabs}</nav>"


def shell(league, title, body, warning="", built=None, tab="round", lang="en"):
    """`built` = when the public copy was made; it has no refresh button and asks search engines to stay out."""
    footer = (f"<p><small>Updated {built.day} {built:%B, %H:%M} (Italian time). Estimates for personal interest, not "
              f"betting advice. Data: football-data.co.uk, openfootball, BSD.</small></p>") if built else ""
    note = f"<p role=alert>{escape(warning)}</p>" if warning else ""
    return (f"<!doctype html><html lang=en><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"{'<meta name=robots content=noindex>' if built else ''}<title>{escape(league.title)} predictor</title>"
            f"<style>{STYLE}</style>{nav(league, tab, lang)}<header><div><h1>{escape(title)}</h1>{body[0]}</div>"
            f"{'' if built else REFRESH}</header>{note}{body[1]}{footer}")


def error(league, message, warning="", built=None, tab="round", lang="en"):
    return shell(league, "Cannot show predictions", ("", f"<p>{escape(message)}</p>"), warning, built, tab, lang)


def percent(value):
    return f"{value * 100:.0f}"


def lineups(m):
    squads, home, away = m["squads"], escape(m["home"]), escape(m["away"])
    if not squads:
        return "<p class=dim>No lineup or player data for this match.</p>"
    everyone = squads["home"]["players"] + squads["away"]["players"]
    risks = {id(p) for p in sorted((p for p in everyone if p["card"] is not None), key=lambda p: -p["card"])[:3]}

    def card(p):
        return "–" if p["card"] is None else f"{p['card']:.0%}"

    def man(p):
        shots = f"{p['stats']['shots']:.1f}" if p["stats"] else "–"
        return (f"<div class=man><span class=shirt>{escape(str(p['number'] or ''))}</span>"
                f"<span class=name>{escape(p['name'])}</span><span class=figures>{shots} shots</span>"
                f"<span class='figures card{' risk' if id(p) in risks else ''}'>{card(p)}</span></div>")

    pitch = ""
    if squads["home"]["lines"] and squads["away"]["lines"]:
        halves = ""
        for side, team in (("home", home), ("away", away)):
            # home attacks down the page, away up, so home's left is on our right
            lines = squads[side]["lines"]
            lines = [line[::-1] for line in lines] if side == "home" else lines[::-1]
            tag = f"<div class=team><b>{team}</b> {escape(squads[side]['formation'])}</div>"
            drawn = "".join(f"<div class=line>{''.join(map(man, line))}</div>" for line in lines)
            halves += f"<div class='half {side}'>{tag}{drawn}</div>"
        pitch = f"<div class=pitch>{halves}</div>"
    out = []
    for side, team in (("home", home), ("away", away)):
        missing = ", ".join(f"{escape(p['name'])} ({escape(p.get('reason') or p.get('status') or '?')})"
                            for p in squads[side]["out"])
        if missing:
            out.append(f"<p><small>{team} without: {missing}</small></p>")
    detail = ""
    for side, team in (("home", home), ("away", away)):
        body = "".join(
            f"<tr><td class=left>{escape(p['name'])}</td>"
            + ("".join(f"<td>{p['stats'][k]:.1f}</td>" for k in ("shots", "on", "fouls")) if p["stats"] else "<td>–</td>" * 3)
            + f"<td>{card(p)}</td></tr>" for p in squads[side]["players"])
        detail += (f"<table><tr><th class=left>{team}</th><th>Shots</th><th>On target</th><th>Fouls</th>"
                   f"<th>Card</th></tr>{body}</table>")
    referee = escape(squads["referee"]) if squads["referee"] else "not named yet"
    status = "Confirmed lineups." if squads["confirmed"] else "Predicted lineups" + (
        ", positions approximate." if pitch else ".")
    legend = ("Under each name: shots per 90 minutes, and <span class=card>chance of a yellow</span> if he starts "
              "(three highest in <span class=risk>colour</span>). " if pitch else
              "Shots per 90 minutes. Card: chance of a yellow if he starts. ")
    return (f"{pitch}<p><small>{status} {legend}Referee: {referee}.</small></p>{''.join(out)}"
            f"<details{'' if pitch else ' open'}><summary>All player figures</summary>{detail}</details>")


def averages(m):
    home, away = m["averages"]
    shared = [k for k in home if k in away] if home and away else []
    if not shared:
        return ""
    rows = "".join(f"<tr><td class=left>{k}</td><td>{home[k][0]:.1f}</td><td>{home[k][1]:.1f}</td>"
                   f"<td>{away[k][0]:.1f}</td><td>{away[k][1]:.1f}</td></tr>" for k in shared)
    return (f"<details><summary>Team averages this season</summary><table><tr><td></td>"
            f"<th colspan=2>{escape(m['home'])} at home</th><th colspan=2>{escape(m['away'])} away</th></tr>"
            f"<tr><td></td>{'<th>for</th><th>against</th>' * 2}</tr>{rows}</table></details>")


def match(m):
    p, own = m["shown"], m["own"]
    best = max(("home", "draw", "away"), key=p.get)
    signs = "".join(f"<span class='sign{' pick' if k == best else ''}'>{percent(p[k])}</span>"
                    for k in ("home", "draw", "away"))
    time = f"{m['kickoff']:%H:%M}" if m["kickoff"] else "–"
    scores = ", ".join(f"{h}-{a}" for (h, a), _ in p["scores"])
    if m["odds_source"]:
        quoted = "bookmaker odds (average)." if m["odds_source"] == "average" else (
            "early bookmaker odds, which can still move.")
        source = (f"Figures from {quoted} My model alone: 1 {percent(own['home'])}, X {percent(own['draw'])}, "
                  f"2 {percent(own['away'])}, over 2.5 {percent(own['over'])}.")
    else:
        source = "Figures from my model. Bookmaker odds are not published yet."
    home, away = escape(m["home"]), escape(m["away"])
    return (f"<details class=match><summary class=row><span class=dim>{time}</span><span>{home} – {away}</span>"
            f"{signs}<span class=dim>{percent(p['over'])}</span><span class=dim>{percent(p['btts'])}</span></summary>"
            f"<div class=open><p class=facts><span><span class=dim>Likely scores</span> {scores}</span>"
            f"<span><span class=dim>Over 2.5</span> {p['over']:.0%}</span>"
            f"<span><span class=dim>Both score</span> {p['btts']:.0%}</span>"
            f"<span><span class=dim>Corners</span> {m['corners']:.1f}</span>"
            f"<span><span class=dim>Yellow cards</span> {m['yellows']:.1f}</span></p>"
            f"<p><small>{source}</small></p>{lineups(m)}{averages(m)}</div></details>")


def chance(value):
    return "–" if not value else "&lt;1%" if value < 0.01 else f"{value:.0%}"


def table(league, data, warning="", built=None, lang="en"):
    """Standings and, when known, the chances of the title, the top four and relegation."""
    chances, rows = data["chances"], data["table"]
    eighteen = len(rows) == 18
    columns = [("title", "Title"), ("top4", "Top 4"), *([("playoff", "Play-off")] if eighteen else []), ("down", "Down")]
    head = ("<th>#</th><th class=left>Team</th><th class=wide>Played</th><th class=wide>Goal diff.</th><th>Points</th>")
    if chances:
        head += "<th>Exp. pts</th>" + "".join(f"<th>{label}</th>" for _, label in columns)
    body = ""
    for place, row in enumerate(rows, 1):
        cells = (f"<td>{place}</td><td class=left>{escape(row['team'])}</td><td class=wide>{row['played']}</td>"
                 f"<td class=wide>{row['gd']:+d}</td><td><b>{row['points']}</b></td>")
        if chances:
            mine = zones(chances[row["team"]]["places"])
            cells += f"<td>{chances[row['team']]['points']:.0f}</td>" + "".join(
                f"<td>{chance(mine[key])}</td>" for key, _ in columns)
        body += f"<tr>{cells}</tr>"
    note = "" if chances else (f"<p>No season forecast yet: {escape(', '.join(data['unknown']))} "
                               f"cannot be matched to a result until it has played.</p>")
    updated = data["updated"]
    subtitle = (f"<span class=dim>Results to {updated.day} {updated:%B}."
                f"{' Chances from 10,000 simulated seasons.' if chances else ''}</span>")
    content = (f"{note}<table class=standings><tr>{head}</tr>{body}</table><p><small>Teams level on points are split "
               f"by goal difference and goals, not head-to-head. Points deductions are not counted.</small></p>")
    return shell(league, "Table", (subtitle, content), warning, built, "table", lang)


def record(league, rows, rates, warning="", built=None, lang="en"):
    """How the forecasts saved before kick-off turned out."""
    subtitle = f"<span class=dim>Finished matches with a forecast saved before kick-off: {len(rows)}.</span>"
    content = "<p>The first results arrive after the next round.</p>"
    if rows:
        content = ""
        if rates["matches"]:
            lines = "".join(f"<tr><td class=left>{label}</td><td>{rates[key][0]:.0%}</td><td>{rates[key][1]:.3f}</td></tr>"
                            for key, label in (("page", "This page"), ("model", "My model"), ("bookmakers", "Bookmakers")))
            content = (f"<table class=standings><tr><th class=left>{rates['matches']} matches with odds</th>"
                       f"<th>Correct</th><th>Log loss</th></tr>{lines}</table>"
                       f"<p><small>Lower log loss is better. Where odds exist this page shows the bookmakers' figures, "
                       f"so those two lines match.</small></p>")
        if rates["matches"] < 50:
            content += "<p>Too early to judge: fewer than 50 matches with odds.</p>"
        body = ""
        for r in rows:
            pick = max(range(3), key=r["shown"].__getitem__)
            verdict = "right" if pick == r["actual"] else "wrong"
            body += (f"<tr><td class=left>{r['date'].day} {r['date']:%b}</td>"
                     f"<td class=left>{escape(r['home'])} – {escape(r['away'])}</td><td>{r['score']}</td>"
                     f"<td>{'1X2'[pick]} ({r['shown'][pick]:.0%})</td><td>{verdict}</td></tr>")
        content += (f"<table class=standings><tr><th class=left>Date</th><th class=left>Match</th><th>Score</th>"
                    f"<th>Predicted</th><th>Outcome</th></tr>{body}</table>")
    return shell(league, "Track record", (subtitle, content), warning, built, "record", lang)


def page(league, matches, updated, warning="", built=None, lang="en"):
    title = "No upcoming matches"
    if matches:  # a rearranged match may sit among them: name the round most of them belong to
        title = Counter(m["round"] for m in matches).most_common(1)[0][0].replace("Matchday", "Round")
    body, day = "", None
    labels = ("<div class='row labels'><span></span><span></span><span>1</span><span>X</span><span>2</span>"
              "<span>Over 2.5</span><span>Both</span></div>")
    for m in matches:
        if m["date"] != day:
            day = m["date"]
            body += f"<h2>{day:%A} {day.day} {day:%B}</h2>{labels}"
        body += match(m)
    subtitle = (f"<span class=dim>Percentages. Results to {updated.day} {updated:%B}. "
                f"Open a match for lineups and players.</span>")
    return shell(league, title, (subtitle, body), warning, built, "round", lang)
