"""Every visible text, in English and Italian. Error details stay in English."""

LANGUAGES = {"en": "English", "it": "Italiano"}
DAYS = {"en": "Monday Tuesday Wednesday Thursday Friday Saturday Sunday".split(),
        "it": "lunedì martedì mercoledì giovedì venerdì sabato domenica".split()}
MONTHS = {"en": ("January February March April May June July August September October November December").split(),
          "it": ("gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre").split()}

# key: (English, Italian)
_PAIRS = {
    "leagues": ("Leagues", "Campionati"),
    "sections": ("Sections", "Sezioni"),
    "language": ("Language", "Lingua"),
    "tab_round": ("Round", "Giornata"),
    "tab_table": ("Table", "Classifica"),
    "tab_record": ("Track record", "Storico"),
    "page_title": ("{league} predictor", "{league}: pronostici"),
    "refresh": ("Refresh data", "Aggiorna i dati"),
    "footer": ("Updated {date}, {time} (Italian time). Estimates for personal interest, not betting advice. "
               "Data: football-data.co.uk, openfootball, BSD.",
               "Aggiornato il {date} alle {time} (ora italiana). Stime per interesse personale, non consigli per "
               "scommettere. Dati: football-data.co.uk, openfootball, BSD."),
    "cannot_show": ("Cannot show predictions", "Impossibile mostrare i pronostici"),

    # round
    "no_upcoming": ("No upcoming matches", "Nessuna partita in programma"),
    "round_n": ("Round {n}", "Giornata {n}"),
    "round_subtitle": ("Percentages. Results to {date}. Open a match for lineups and players.",
                       "Percentuali. Risultati fino al {date}. Apri una partita per formazioni e giocatori."),
    "over25": ("Over 2.5", "Over 2,5"),
    "both": ("Both", "Entrambe"),
    "both_score": ("Both score", "Entrambe segnano"),
    "likely_scores": ("Likely scores", "Risultati probabili"),
    "corners": ("Corners", "Calci d'angolo"),
    "yellow_cards": ("Yellow cards", "Ammonizioni"),
    "from_average": ("Figures from bookmaker odds (average).", "Cifre dalle quote dei bookmaker (media)."),
    "from_early": ("Figures from early bookmaker odds, which can still move.",
                   "Cifre dalle prime quote dei bookmaker, che possono ancora cambiare."),
    "model_alone": ("My model alone: 1 {home}, X {draw}, 2 {away}, over 2.5 {over}.",
                    "Solo il mio modello: 1 {home}, X {draw}, 2 {away}, over 2,5 {over}."),
    "from_model": ("Figures from my model. Bookmaker odds are not published yet.",
                   "Cifre dal mio modello. Le quote dei bookmaker non sono ancora pubblicate."),

    # lineups
    "no_lineup": ("No lineup or player data for this match.",
                  "Nessun dato su formazione o giocatori per questa partita."),
    "shots_under": ("{n} shots", "{n} tiri"),
    "without": ("{team} without: {players}", "{team} senza: {players}"),
    "shots": ("Shots", "Tiri"),
    "on_target": ("On target", "In porta"),
    "fouls": ("Fouls", "Falli"),
    "card": ("Card", "Cartellino"),
    "referee_unknown": ("not named yet", "non ancora designato"),
    "referee": ("Referee: {name}.", "Arbitro: {name}."),
    "confirmed": ("Confirmed lineups.", "Formazioni ufficiali."),
    "predicted": ("Predicted lineups.", "Probabili formazioni."),
    "predicted_pitch": ("Predicted lineups, positions approximate.", "Probabili formazioni, posizioni approssimative."),
    "legend_pitch": ("Under each name: shots per 90 minutes, and <span class=card>chance of a yellow</span> if he starts "
                     "(three highest in <span class=risk>colour</span>).",
                     "Sotto ogni nome: tiri ogni 90 minuti e <span class=card>probabilità di ammonizione</span> se gioca "
                     "titolare (le tre più alte <span class=risk>colorate</span>)."),
    "legend_table": ("Shots per 90 minutes. Card: chance of a yellow if he starts.",
                     "Tiri ogni 90 minuti. Cartellino: probabilità di ammonizione se gioca titolare."),
    "all_players": ("All player figures", "Tutti i dati dei giocatori"),
    "season_averages": ("Team averages this season", "Medie stagionali delle squadre"),
    "at_home": ("{team} at home", "{team} in casa"),
    "away": ("{team} away", "{team} in trasferta"),
    "for": ("for", "fatti"),
    "against": ("against", "subiti"),
    "stat_Goals": ("Goals", "Gol"),
    "stat_xG": ("xG", "xG"),
    "stat_Shots": ("Shots", "Tiri"),
    "stat_On target": ("On target", "In porta"),
    "stat_Corners": ("Corners", "Calci d'angolo"),
    "stat_Yellows": ("Yellows", "Ammonizioni"),

    # table
    "team": ("Team", "Squadra"),
    "played": ("Played", "Giocate"),
    "goal_diff": ("Goal diff.", "Diff. reti"),
    "points": ("Points", "Punti"),
    "expected_points": ("Exp. pts", "Punti attesi"),
    "title": ("Title", "Titolo"),
    "scudetto": ("Title", "Scudetto"),
    "top4": ("Top 4", "Prime 4"),
    "playoff": ("Play-off", "Spareggio"),
    "down": ("Down", "Retrocessione"),
    "results_to": ("Results to {date}.", "Risultati fino al {date}."),
    "simulated": ("Chances from 10,000 simulated seasons.", "Probabilità da 10.000 stagioni simulate."),
    "no_forecast": ("No season forecast yet: {teams} cannot be matched to a result until it has played.",
                    "Ancora nessuna previsione sulla stagione: {teams} non si può abbinare a un risultato finché non gioca."),
    "table_note": ("Teams level on points are split by goal difference and goals, not head-to-head. "
                   "Points deductions are not counted.",
                   "A parità di punti contano differenza reti e gol segnati, non gli scontri diretti. "
                   "Le penalizzazioni non sono conteggiate."),

    # track record
    "record_subtitle": ("Finished matches with a forecast saved before kick-off: {n}.",
                        "Partite concluse con un pronostico salvato prima del fischio d'inizio: {n}."),
    "record_empty": ("The first results arrive after the next round.",
                     "I primi risultati arrivano dopo la prossima giornata."),
    "with_odds": ("{n} matches with odds", "{n} partite con quote"),
    "correct": ("Correct", "Indovinate"),
    "log_loss": ("Log loss", "Log loss"),
    "this_page": ("This page", "Questa pagina"),
    "my_model": ("My model", "Il mio modello"),
    "bookmakers": ("Bookmakers", "Bookmaker"),
    "record_note": ("Lower log loss is better. Where odds exist this page shows the bookmakers' figures, "
                    "so those two lines match.",
                    "Un log loss più basso è meglio. Quando ci sono le quote questa pagina mostra le cifre dei "
                    "bookmaker, quindi le due righe coincidono."),
    "too_early": ("Too early to judge: fewer than 50 matches with odds.",
                  "Troppo presto per giudicare: meno di 50 partite con quote."),
    "date": ("Date", "Data"),
    "match": ("Match", "Partita"),
    "score": ("Score", "Risultato"),
    "predicted_column": ("Predicted", "Previsto"),
    "outcome": ("Outcome", "Esito"),
    "right": ("right", "giusto"),
    "wrong": ("wrong", "sbagliato"),

    # warnings
    "refresh_files": ("Refresh failed for some files, showing saved data. {details}",
                      "Alcuni file non si sono aggiornati, mostro i dati salvati. {details}"),
    "refresh_failed": ("Refresh failed: {error}", "Aggiornamento non riuscito: {error}"),
    "players_not_refreshed": ("Player data not refreshed: {error}", "Dati dei giocatori non aggiornati: {error}"),
    "players_failed": ("Player data refresh failed, showing saved data: {error}",
                       "Aggiornamento dei giocatori non riuscito, mostro i dati salvati: {error}"),
    "forecasts_not_saved": ("Forecasts not saved: {error}", "Pronostici non salvati: {error}"),
    "no_player_data": ("No player data found for {home} - {away}.",
                       "Nessun dato sui giocatori per {home} - {away}."),
    "history": ("Player history still downloading: {have} of {total} matches.",
                "Storico dei giocatori ancora in scaricamento: {have} partite su {total}."),
    "appear_later": ("Matches of {teams} appear once the team has a result.",
                     "Le partite di {teams} compaiono quando la squadra ha un risultato."),
}

# absence reasons as BSD sends them; injuries are already readable English
_INJURIES = {
    "Achilles Tendon Injury": "infortunio al tendine d'Achille", "Ankle Injury": "infortunio alla caviglia",
    "Appendicitis": "appendicite", "Back Injury": "infortunio alla schiena", "Broken Ankle": "frattura della caviglia",
    "Broken Collarbone": "frattura della clavicola", "Broken Foot": "frattura del piede", "Broken Leg": "frattura della gamba",
    "Broken Nose": "frattura del naso", "Calf Injury": "infortunio al polpaccio",
    "Collarbone Injury": "infortunio alla clavicola", "Cruciate Ligament Injury": "lesione del legamento crociato",
    "Eye Injury": "infortunio a un occhio", "Finger Injury": "infortunio a un dito", "Foot Injury": "infortunio al piede",
    "Groin Injury": "infortunio all'inguine", "Hamstring Injury": "infortunio ai flessori",
    "Head Injury": "infortunio alla testa", "Heel Injury": "infortunio al tallone", "Hip Injury": "infortunio all'anca",
    "Illness": "malattia", "Knee Injury": "infortunio al ginocchio", "Knee Surgery": "operazione al ginocchio",
    "Knock Injury": "botta", "Lack of Fitness": "condizione fisica insufficiente", "Leg Injury": "infortunio alla gamba",
    "Ligament Injury": "lesione ai legamenti",
    "Medial Collateral Ligament Injury": "lesione del legamento collaterale mediale",
    "Meniscus Injury": "lesione al menisco", "Muscle Injury": "infortunio muscolare",
    "Physical Discomfort": "fastidio fisico", "Shoulder Injury": "infortunio alla spalla",
    "Sprained Knee Injury": "distorsione al ginocchio", "Tendon Injury": "infortunio a un tendine",
    "Thigh Injury": "infortunio alla coscia", "Toe Injury": "infortunio a un dito del piede",
    "Tooth Injury": "infortunio a un dente", "Unknown": "motivo sconosciuto"}
_CODES = {
    "club_decision": ("club decision", "scelta della società"),
    "coach_decision": ("coach's decision", "scelta dell'allenatore"),
    "personal_reason": ("personal reasons", "motivi personali"),
    "red_card_suspension": ("suspended, red card", "squalificato per espulsione"),
    "yellow_card_accumulation_suspension": ("suspended, yellow cards", "squalificato per ammonizioni"),
    "yellow_or_red_card_suspension": ("suspended, cards", "squalificato per cartellini")}
_REASONS = {**{raw: (raw, italian) for raw, italian in _INJURIES.items()}, **_CODES}

TEXTS = {key: {"en": en, "it": it} for key, (en, it) in _PAIRS.items()}
TEXTS.update({f"reason {raw}": {"en": en, "it": it} for raw, (en, it) in _REASONS.items()})


def say(lang, key, **values):
    return TEXTS[key][lang].format(**values)


def sentences(lang, warnings):
    """(key, values) pairs as one line."""
    return " ".join(say(lang, key, **values) for key, values in warnings)


def date(lang, day):
    return f"{day.day} {MONTHS[lang][day.month - 1]}"


def short_date(lang, day):
    return f"{day.day} {MONTHS[lang][day.month - 1][:3]}"


def day(lang, when):
    return f"{DAYS[lang][when.weekday()]} {date(lang, when)}"


def number(lang, value, digits):
    text = f"{value:.{digits}f}"
    return text.replace(".", ",") if lang == "it" else text


def reason(lang, raw):
    """An absence reason; one that is not listed is shown as it came."""
    return TEXTS.get(f"reason {raw}", {}).get(lang, raw)
