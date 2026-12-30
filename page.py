"""The page: one round as a pools slip. All downloaded text is escaped."""
from collections import Counter
from html import escape

import texts
from leagues import LEAGUES, SERIE_A
from season import zones
from texts import say

TABS = ("round", "table", "record")
FOLDERS = {"round": "", "table": "table/", "record": "record/"}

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
.lang{justify-content:flex-end;margin:0}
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
  .wide{display:none}.standings{font-size:.8rem}.standings th{font-size:.65rem;padding-inline:.1rem}
  .half{padding-inline:0}.name{font-size:.7rem}.figures{font-size:.68rem}.team{max-width:22%}.team b{display:block}}
"""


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
    """The language switch, links to every league on the same tab, then to this league's tabs."""
    here = address(league, tab, lang)

    def anchor(there, label, current, more=""):
        return f"<a href='{link(here, there)}'{more}{' aria-current=page' if current else ''}>{escape(label)}</a>"

    switch = "".join(anchor(address(league, tab, x), name, x == lang, f" lang={x}") for x, name in texts.LANGUAGES.items())
    others = "".join(anchor(address(x, tab, lang), x.title, x is league) for x in LEAGUES)
    tabs = "".join(anchor(address(league, t, lang), say(lang, f"tab_{t}"), t == tab) for t in TABS)
    return (f"<nav class=lang aria-label='{say(lang, 'language')}'>{switch}</nav>"
            f"<nav aria-label='{say(lang, 'leagues')}'>{others}</nav>"
            f"<nav class=tabs aria-label='{say(lang, 'sections')}'>{tabs}</nav>")


def shell(league, title, body, warning=(), built=None, tab="round", lang="en"):
    """`built` = when the public copy was made; it has no refresh button and asks search engines to stay out."""
    footer = ""
    if built:
        footer = f"<p><small>{say(lang, 'footer', date=texts.date(lang, built), time=f'{built:%H:%M}')}</small></p>"
    note = f"<p role=alert>{escape(texts.sentences(lang, warning))}</p>" if warning else ""
    # relative action: stays on the same page
    refresh = f"<form method=post action=refresh><button>{say(lang, 'refresh')}</button></form>"
    return (f"<!doctype html><html lang={lang}><meta charset=utf-8>"
            f"<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"{'<meta name=robots content=noindex>' if built else ''}"
            f"<title>{escape(say(lang, 'page_title', league=league.title))}</title>"
            f"<style>{STYLE}</style>{nav(league, tab, lang)}<header><div><h1>{escape(title)}</h1>{body[0]}</div>"
            f"{'' if built else refresh}</header>{note}{body[1]}{footer}")


def error(league, message, warning=(), built=None, tab="round", lang="en"):
    return shell(league, say(lang, "cannot_show"), ("", f"<p>{escape(message)}</p>"), warning, built, tab, lang)


def percent(value):
    return f"{value * 100:.0f}"


def lineups(m, lang="en"):
    squads, home, away = m["squads"], escape(m["home"]), escape(m["away"])
    if not squads:
        return f"<p class=dim>{say(lang, 'no_lineup')}</p>"
    everyone = squads["home"]["players"] + squads["away"]["players"]
    risks = {id(p) for p in sorted((p for p in everyone if p["card"] is not None), key=lambda p: -p["card"])[:3]}

    def card(p):
        return "–" if p["card"] is None else f"{p['card']:.0%}"

    def figure(p, key):
        return texts.number(lang, p["stats"][key], 1) if p["stats"] else "–"

    def man(p):
        return (f"<div class=man><span class=shirt>{escape(str(p['number'] or ''))}</span>"
                f"<span class=name>{escape(p['name'])}</span>"
                f"<span class=figures>{say(lang, 'shots_under', n=figure(p, 'shots'))}</span>"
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
        missing = ", ".join(f"{escape(p['name'])} "
                            f"({escape(texts.reason(lang, p.get('reason') or p.get('status') or '?'))})"
                            for p in squads[side]["out"])
        if missing:
            out.append(f"<p><small>{say(lang, 'without', team=team, players=missing)}</small></p>")
    detail = ""
    heads = "".join(f"<th>{say(lang, key)}</th>" for key in ("shots", "on_target", "fouls", "card"))
    for side, team in (("home", home), ("away", away)):
        body = "".join(
            f"<tr><td class=left>{escape(p['name'])}</td>"
            + "".join(f"<td>{figure(p, k)}</td>" for k in ("shots", "on", "fouls"))
            + f"<td>{card(p)}</td></tr>" for p in squads[side]["players"])
        detail += f"<table><tr><th class=left>{team}</th>{heads}</tr>{body}</table>"
    referee = escape(squads["referee"]) if squads["referee"] else say(lang, "referee_unknown")
    status = say(lang, "confirmed" if squads["confirmed"] else "predicted_pitch" if pitch else "predicted")
    legend = say(lang, "legend_pitch" if pitch else "legend_table")
    return (f"{pitch}<p><small>{status} {legend} {say(lang, 'referee', name=referee)}</small></p>{''.join(out)}"
            f"<details{'' if pitch else ' open'}><summary>{say(lang, 'all_players')}</summary>{detail}</details>")


def averages(m, lang="en"):
    home, away = m["averages"]
    shared = [k for k in home if k in away] if home and away else []
    if not shared:
        return ""
    rows = "".join(f"<tr><td class=left>{say(lang, f'stat_{k}')}</td>"
                   + "".join(f"<td>{texts.number(lang, v, 1)}</td>" for v in (*home[k], *away[k])) + "</tr>"
                   for k in shared)
    pair = f"<th>{say(lang, 'for')}</th><th>{say(lang, 'against')}</th>"
    return (f"<details><summary>{say(lang, 'season_averages')}</summary><table><tr><td></td>"
            f"<th colspan=2>{say(lang, 'at_home', team=escape(m['home']))}</th>"
            f"<th colspan=2>{say(lang, 'away', team=escape(m['away']))}</th></tr>"
            f"<tr><td></td>{pair * 2}</tr>{rows}</table></details>")


def match(m, lang="en"):
    p, own = m["shown"], m["own"]
    best = max(("home", "draw", "away"), key=p.get)
    signs = "".join(f"<span class='sign{' pick' if k == best else ''}'>{percent(p[k])}</span>"
                    for k in ("home", "draw", "away"))
    time = f"{m['kickoff']:%H:%M}" if m["kickoff"] else "–"
    scores = ", ".join(f"{h}-{a}" for (h, a), _ in p["scores"])
    if m["odds_source"]:
        source = say(lang, "from_average" if m["odds_source"] == "average" else "from_early") + " " + say(
            lang, "model_alone", **{k: percent(own[k]) for k in ("home", "draw", "away", "over")})
    else:
        source = say(lang, "from_model")
    facts = (("likely_scores", scores), ("over25", f"{p['over']:.0%}"), ("both_score", f"{p['btts']:.0%}"),
             ("corners", texts.number(lang, m["corners"], 1)), ("yellow_cards", texts.number(lang, m["yellows"], 1)))
    facts = "".join(f"<span><span class=dim>{say(lang, key)}</span> {value}</span>" for key, value in facts)
    home, away = escape(m["home"]), escape(m["away"])
    return (f"<details class=match><summary class=row><span class=dim>{time}</span><span>{home} – {away}</span>"
            f"{signs}<span class=dim>{percent(p['over'])}</span><span class=dim>{percent(p['btts'])}</span></summary>"
            f"<div class=open><p class=facts>{facts}</p>"
            f"<p><small>{source}</small></p>{lineups(m, lang)}{averages(m, lang)}</div></details>")


def chance(value):
    return "–" if not value else "&lt;1%" if value < 0.01 else f"{value:.0%}"


def table(league, data, warning=(), built=None, lang="en"):
    """Standings and, when known, the chances of the title, the top four and relegation."""
    chances, rows = data["chances"], data["table"]
    eighteen = len(rows) == 18
    columns = [("title", "scudetto" if league is SERIE_A else "title"), ("top4", "top4"),
               *([("playoff", "playoff")] if eighteen else []), ("down", "down")]
    head = (f"<th>#</th><th class=left>{say(lang, 'team')}</th><th class=wide>{say(lang, 'played')}</th>"
            f"<th class=wide>{say(lang, 'goal_diff')}</th><th>{say(lang, 'points')}</th>")
    if chances:
        head += f"<th>{say(lang, 'expected_points')}</th>" + "".join(f"<th>{say(lang, x)}</th>" for _, x in columns)
    body = ""
    for place, row in enumerate(rows, 1):
        cells = (f"<td>{place}</td><td class=left>{escape(row['team'])}</td><td class=wide>{row['played']}</td>"
                 f"<td class=wide>{row['gd']:+d}</td><td><b>{row['points']}</b></td>")
        if chances:
            mine = zones(chances[row["team"]]["places"])
            cells += f"<td>{chances[row['team']]['points']:.0f}</td>" + "".join(
                f"<td>{chance(mine[key])}</td>" for key, _ in columns)
        body += f"<tr>{cells}</tr>"
    note = "" if chances else f"<p>{say(lang, 'no_forecast', teams=escape(', '.join(data['unknown'])))}</p>"
    subtitle = (f"<span class=dim>{say(lang, 'results_to', date=texts.date(lang, data['updated']))}"
                f"{' ' + say(lang, 'simulated') if chances else ''}</span>")
    content = (f"{note}<table class=standings><tr>{head}</tr>{body}</table>"
               f"<p><small>{say(lang, 'table_note')}</small></p>")
    return shell(league, say(lang, "tab_table"), (subtitle, content), warning, built, "table", lang)


def record(league, rows, rates, warning=(), built=None, lang="en"):
    """How the forecasts saved before kick-off turned out."""
    subtitle = f"<span class=dim>{say(lang, 'record_subtitle', n=len(rows))}</span>"
    content = f"<p>{say(lang, 'record_empty')}</p>"
    if rows:
        content = ""
        if rates["matches"]:
            lines = "".join(
                f"<tr><td class=left>{say(lang, name)}</td><td>{rates[key][0]:.0%}</td>"
                f"<td>{texts.number(lang, rates[key][1], 3)}</td></tr>"
                for key, name in (("page", "this_page"), ("model", "my_model"), ("bookmakers", "bookmakers")))
            content = (f"<table class=standings><tr><th class=left>{say(lang, 'with_odds', n=rates['matches'])}</th>"
                       f"<th>{say(lang, 'correct')}</th><th>{say(lang, 'log_loss')}</th></tr>{lines}</table>"
                       f"<p><small>{say(lang, 'record_note')}</small></p>")
        if rates["matches"] < 50:
            content += f"<p>{say(lang, 'too_early')}</p>"
        body = ""
        for r in rows:
            pick = max(range(3), key=r["shown"].__getitem__)
            verdict = say(lang, "right" if pick == r["actual"] else "wrong")
            body += (f"<tr><td class=left>{texts.short_date(lang, r['date'])}</td>"
                     f"<td class=left>{escape(r['home'])} – {escape(r['away'])}</td><td>{r['score']}</td>"
                     f"<td>{'1X2'[pick]} ({r['shown'][pick]:.0%})</td><td>{verdict}</td></tr>")
        heads = (f"<th class=left>{say(lang, 'date')}</th><th class=left>{say(lang, 'match')}</th>"
                 + "".join(f"<th>{say(lang, x)}</th>" for x in ("score", "predicted_column", "outcome")))
        content += f"<table class=standings><tr>{heads}</tr>{body}</table>"
    return shell(league, say(lang, "tab_record"), (subtitle, content), warning, built, "record", lang)


def page(league, matches, updated, warning=(), built=None, lang="en"):
    title = say(lang, "no_upcoming")
    if matches:  # a rearranged match may sit among them: name the round most of them belong to
        title = Counter(m["round"] for m in matches).most_common(1)[0][0]
        if title.startswith("Matchday "):
            title = say(lang, "round_n", n=title.removeprefix("Matchday "))
    body, day = "", None
    labels = (f"<div class='row labels'><span></span><span></span><span>1</span><span>X</span><span>2</span>"
              f"<span>{say(lang, 'over25')}</span><span>{say(lang, 'both')}</span></div>")
    for m in matches:
        if m["date"] != day:
            day = m["date"]
            heading = texts.day(lang, day)
            body += f"<h2>{heading[0].upper()}{heading[1:]}</h2>{labels}"
        body += match(m, lang)
    subtitle = f"<span class=dim>{say(lang, 'round_subtitle', date=texts.date(lang, updated))}</span>"
    return shell(league, title, (subtitle, body), warning, built, "round", lang)
