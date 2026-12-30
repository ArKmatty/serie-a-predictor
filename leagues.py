"""The competitions the app covers, and each source's codes and team names."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True, eq=False)
class League:
    slug: str
    title: str
    code: str       # football-data
    fixtures: str   # openfootball file
    bsd: int        # BSD league id
    names: dict     # openfootball -> football-data
    bsd_names: dict  # BSD -> football-data, where they differ
    xg_share: float = 0.5         # how much xG counts against actual goals, where known
    value_strength: float = 0.15  # how much the market value of the two XIs moves expected goals

    def folder(self, data: Path) -> Path:
        return data if self.slug == "serie-a" else data / self.slug

    def team(self, bsd_name: str) -> str:
        return self.bsd_names.get(bsd_name, bsd_name)


I1 = {
    "AC Milan": "Milan", "AC Monza": "Monza", "ACF Fiorentina": "Fiorentina", "AS Roma": "Roma",
    "Atalanta BC": "Atalanta", "Bologna FC 1909": "Bologna", "Cagliari Calcio": "Cagliari",
    "Como 1907": "Como", "FC Internazionale Milano": "Inter", "Frosinone Calcio": "Frosinone",
    "Genoa CFC": "Genoa", "Juventus FC": "Juventus", "Parma Calcio 1913": "Parma", "SS Lazio": "Lazio",
    "SSC Napoli": "Napoli", "Torino FC": "Torino", "US Lecce": "Lecce", "US Sassuolo Calcio": "Sassuolo",
    "Udinese Calcio": "Udinese", "Venezia FC": "Venezia"}
E0 = {
    "AFC Bournemouth": "Bournemouth", "Arsenal FC": "Arsenal", "Aston Villa FC": "Aston Villa", "Brentford FC": "Brentford",
    "Brighton & Hove Albion FC": "Brighton", "Chelsea FC": "Chelsea", "Coventry City FC": "Coventry",
    "Crystal Palace FC": "Crystal Palace", "Everton FC": "Everton", "Fulham FC": "Fulham", "Hull City AFC": "Hull",
    "Ipswich Town FC": "Ipswich", "Leeds United FC": "Leeds", "Liverpool FC": "Liverpool", "Manchester City FC": "Man City",
    "Manchester United FC": "Man United", "Newcastle United FC": "Newcastle", "Nottingham Forest FC": "Nott'm Forest",
    "Sunderland AFC": "Sunderland", "Tottenham Hotspur FC": "Tottenham"}
SP1 = {
    "Athletic Club": "Ath Bilbao", "CA Osasuna": "Osasuna", "Club Atlético de Madrid": "Ath Madrid", "Deportivo Alavés": "Alaves",
    "Elche CF": "Elche", "FC Barcelona": "Barcelona", "Getafe CF": "Getafe", "Levante UD": "Levante", "Málaga CF": "Malaga",
    "RC Celta de Vigo": "Celta", "RC Deportivo La Coruña": "La Coruna", "RCD Espanyol de Barcelona": "Espanol",
    "Rayo Vallecano de Madrid": "Vallecano", "Real Betis Balompié": "Betis", "Real Madrid CF": "Real Madrid",
    "Real Racing Club de Santander": "Santander", "Real Sociedad de Fútbol": "Sociedad", "Sevilla FC": "Sevilla",
    "Valencia CF": "Valencia", "Villarreal CF": "Villarreal"}
D1 = {
    "1. FC Köln": "FC Koln", "1. FC Union Berlin": "Union Berlin", "1. FSV Mainz 05": "Mainz", "Bayer 04 Leverkusen": "Leverkusen",
    "Borussia Dortmund": "Dortmund", "Borussia Mönchengladbach": "M'gladbach", "Eintracht Frankfurt": "Ein Frankfurt",
    "FC Augsburg": "Augsburg", "FC Bayern München": "Bayern Munich", "FC Schalke 04": "Schalke 04", "Hamburger SV": "Hamburg",
    "RB Leipzig": "RB Leipzig", "SC Freiburg": "Freiburg", "SC Paderborn 07": "Paderborn", "SV 07 Elversberg": "Elversberg",
    "SV Werder Bremen": "Werder Bremen", "TSG 1899 Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart"}
F1 = {
    "AJ Auxerre": "Auxerre", "AS Monaco FC": "Monaco", "Angers SCO": "Angers", "ES Troyes AC": "Troyes", "FC Lorient": "Lorient",
    "Le Havre AC": "Le Havre", "Le Mans FC": "Le Mans", "Lille OSC": "Lille", "OGC Nice": "Nice", "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille", "Paris FC": "Paris FC", "Paris Saint-Germain FC": "Paris SG",
    "RC Strasbourg Alsace": "Strasbourg", "Racing Club de Lens": "Lens", "Stade Brestois 29": "Brest",
    "Stade Rennais FC 1901": "Rennes", "Toulouse FC": "Toulouse"}

# BSD names for seasons 2024-25 to 2026-27 (checked by matching dates and scores)
I1_BSD = {"Hellas Verona": "Verona", "AC Milan": "Milan", "AS Roma": "Roma", "SSC Napoli": "Napoli"}
E0_BSD = {
    "Brighton & Hove Albion": "Brighton", "Coventry City": "Coventry", "Hull City": "Hull", "Ipswich Town": "Ipswich",
    "Leeds United": "Leeds", "Leicester City": "Leicester", "Liverpool FC": "Liverpool", "Manchester City": "Man City",
    "Manchester United": "Man United", "Newcastle United": "Newcastle", "Nottingham Forest": "Nott'm Forest",
    "Tottenham Hotspur": "Tottenham", "West Ham United": "West Ham", "Wolverhampton": "Wolves"}
SP1_BSD = {
    "Athletic Club": "Ath Bilbao", "Atlético Madrid": "Ath Madrid", "Celta Vigo": "Celta", "Deportivo Alavés": "Alaves",
    "Deportivo de A Coruña": "La Coruna", "Espanyol": "Espanol", "FC Barcelona": "Barcelona", "Girona FC": "Girona",
    "Leganés": "Leganes", "Levante UD": "Levante", "Málaga CF": "Malaga", "Rayo Vallecano": "Vallecano", "Real Betis": "Betis",
    "Real Oviedo": "Oviedo", "Real Racing Club": "Santander", "Real Sociedad": "Sociedad", "Real Valladolid": "Valladolid",
    "UD Las Palmas": "Las Palmas"}
D1_BSD = {
    "1. FC Heidenheim": "Heidenheim", "1. FC Köln": "FC Koln", "1. FC Union Berlin": "Union Berlin", "1. FSV Mainz 05": "Mainz",
    "Bayer 04 Leverkusen": "Leverkusen", "Borussia Dortmund": "Dortmund", "Borussia M'gladbach": "M'gladbach",
    "Eintracht Frankfurt": "Ein Frankfurt", "FC Augsburg": "Augsburg", "FC Bayern München": "Bayern Munich",
    "FC Schalke 04": "Schalke 04", "FC St. Pauli": "St Pauli", "Hamburger SV": "Hamburg", "SC Freiburg": "Freiburg",
    "SC Paderborn 07": "Paderborn", "SV 07 Elversberg": "Elversberg", "SV Werder Bremen": "Werder Bremen",
    "TSG Hoffenheim": "Hoffenheim", "VfB Stuttgart": "Stuttgart", "VfL Bochum 1848": "Bochum", "VfL Wolfsburg": "Wolfsburg"}
F1_BSD = {
    "AJ Auxerre": "Auxerre", "AS Monaco": "Monaco", "LOSC Lille": "Lille", "OGC Nice": "Nice", "Olympique Lyonnais": "Lyon",
    "Olympique de Marseille": "Marseille", "Paris Saint-Germain": "Paris SG", "RC Lens": "Lens", "RC Strasbourg": "Strasbourg",
    "Saint-Étienne": "St Etienne", "Stade Brestois": "Brest", "Stade Rennais": "Rennes", "Stade de Reims": "Reims"}

# page order
LEAGUES = [
    League("serie-a", "Serie A", "I1", "it.1", 4, I1, I1_BSD, xg_share=0.25, value_strength=0.3),  # its own tested best
    League("premier-league", "Premier League", "E0", "en.1", 1, E0, E0_BSD),
    League("la-liga", "La Liga", "SP1", "es.1", 3, SP1, SP1_BSD),
    League("bundesliga", "Bundesliga", "D1", "de.1", 5, D1, D1_BSD),
    League("ligue-1", "Ligue 1", "F1", "fr.1", 6, F1, F1_BSD),
]
SERIE_A = LEAGUES[0]


def find(slug: str) -> League:
    return next(x for x in LEAGUES if x.slug == slug)


def learn(known, matches, results):
    """{their name: football-data name} for teams not in `known`, such as newly promoted ones.

    `matches` are (ISO date, home, away, home goals, away goals) from the other source. A name is accepted
    only when date and score point to one team, against a known opponent or twice over.
    """
    ours = {t for r in results for t in (r["HomeTeam"], r["AwayTeam"])}
    by_score = defaultdict(list)
    for r in results:
        by_score[r["date"], int(r["FTHG"]), int(r["FTAG"])].append((r["HomeTeam"], r["AwayTeam"]))
    taken = set(known.values()) | {t for m in matches for t in m[1:3] if t in ours}
    candidates, sure = defaultdict(list), set()
    for day, home, away, home_goals, away_goals in matches:
        same = by_score.get((date.fromisoformat(day[:10]), home_goals, away_goals), [])
        for side, (name, other) in enumerate(((home, away), (away, home))):
            if name in known or name in ours:
                continue
            opponent = known.get(other, other if other in ours else None)
            found = {pair[side] for pair in same if opponent in (None, pair[1 - side])} - taken
            if found:
                candidates[name].append(found)
                if opponent:
                    sure.add(name)
    out = {}
    for name, sets in candidates.items():
        both = set.intersection(*sets)
        if len(both) == 1 and (name in sure or len(sets) > 1):
            out[name] = both.pop()
    return out
