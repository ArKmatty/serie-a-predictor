# Serie A predictor

Local app for personal use. It shows probabilities for the next round of Serie A, the Premier League, La Liga, the Bundesliga and Ligue 1. Status as of 30 December 2026.

## Use
Needs Python 3, nothing to install. For player stats, put a free API key from sports.bzzoiro.com in `bsd_key.txt` in this folder (don't share that file). Without it the app works, minus players. The first download takes a few minutes.

**Player history arrives over about 3 days.** BSD allows 7,500 requests a day, shared by this PC and the public page. Each refresh downloads at most 300 past matches, and none once 2,500 or fewer requests are left, so upcoming matches always get through. Until a league's history is in, its page shows lineups with "–" instead of player figures and says how many matches are still missing.

```powershell
python app.py
```
Open http://127.0.0.1:8765. **Refresh data** downloads the latest files (also done at startup).

- `python app.py --test`: self-check
- `python app.py --backtest [league]`: match prediction accuracy on this season and the two before (`serie-a` by default, or `premier-league`, `la-liga`, `bundesliga`, `ligue-1`)
- `python tools/tune_cards.py`: card model tuning and test
- `python tools/check_season.py`: test the season forecast on past seasons
- `python app.py --record`: refresh and save forecasts without opening the page
- `python app.py --score`: how saved forecasts did against the odds

## Hourly task
The Windows task **SerieA forecasts** runs `app.py --record` every hour while the PC is on and writes the outcome to `data/record.log`. If you move the folder, the task stops working. To remove it, in PowerShell: `Unregister-ScheduledTask -TaskName 'SerieA forecasts'`

## Public page
GitHub Actions (`.github/workflows/page.yml`) rebuilds a copy of the page on a schedule and publishes it with GitHub Pages. The BSD key is the repository secret `BSD_KEY`. A league that fails keeps its last good page; if all fail, nothing new is published. GitHub pauses the schedule after 60 days without a commit: turn it back on in the Actions tab.

- `python app.py --site`: build the same page into `site/`

## What it shows
Three tabs for each league, in English and Italian (`texts.py` holds every visible text; team, player and league names and error details are not translated).

- **Table:** standings, expected points and the chances of the title, top four, play-off and relegation.
- **Track record:** finished matches with a forecast saved before kick-off. The PC and the public page keep separate logs, so theirs can differ slightly.

**Round:** The next round as a pools slip: one row per match, by day and kick-off time, with 1 / X / 2, over 2.5 and both teams score in percent. Open a match for likely scores, corners, yellow cards, both lineups on a pitch in formation (shots and card chance under each name, three biggest card risks marked; sides are approximate until lineups are confirmed), absences, and team averages.

## Where the numbers come from
- **Bookmaker odds** (football-data average), when published.
- **Before that, early odds from BSD,** which can still move. The first ones seen are saved, to compare with the model later. Their accuracy is not measured.
- **Otherwise my model:** goals, shots on target and xG since 2024-25, mixed with the goals that each past match's closing odds implied (odds count 0.7), adjusted for opponent strength, a match counting half as much after 75 days, then tilted by the market value of each side's likely XI, and by half of how much the odds of its last 5 matches rated a team above or below the model. A match's own odds are never used to predict it.
- **Corners and cards:** weighted team totals, pulled towards the league average.

| Source | Used for |
|---|---|
| football-data.co.uk | results, team stats, odds |
| openfootball/football.json (GitHub) | upcoming fixtures |
| BSD, sports.bzzoiro.com | players, lineups, injuries, referees |

## Accuracy
Serie A: `python app.py --backtest`, run 30 December 2026. Each match is predicted from earlier days only.

| | Matches | Model | Bookmakers |
|---|---|---|---|
| Correct result, 2026-27 | 110 | 58% | 60% |
| Correct result, 2025-26 | 380 | 55% | 54% |
| Correct result, 2024-25 | 380 | 54% | 53% |
| Log loss, 2026-27 (lower is better) | 110 | 0.950 | 0.937 |
| Log loss, 2025-26 | 380 | 0.977 | 0.980 |
| Log loss, 2024-25 | 380 | 0.946 | 0.952 |

**Read with care:** the strength of the lineup-value tilt was chosen on these same seasons, so they flatter the model. The fair test is `--score`: forecasts saved before kick-off. Each run or refresh saves them to `data/forecasts.csv`; matches you never open the app before are not recorded.

**Per league** (`--backtest <league>`, 30 December 2026, seasons 2024-25, 2025-26 and 2026-27 so far). Every league uses xG and squad value: Serie A counts xG for 0.25 and value at 0.3, the other four 0.5 and 0.15 (`leagues.py`). Log loss, lower is better. "Before" is the same model without past odds.

| | Matches | Before | With past odds | And the correction | Bookmakers |
|---|---|---|---|---|---|
| Serie A | 920 | 0.9635 | 0.9587 | 0.9577 | 0.9599 |
| Premier League | 930 | 1.0001 | 1.0035 | 1.0019 | 1.0002 |
| La Liga | 932 | 0.9617 | 0.9581 | 0.9560 | 0.9515 |
| Bundesliga | 737 | 0.9855 | 0.9779 | 0.9780 | 0.9701 |
| Ligue 1 | 738 | 0.9824 | 0.9749 | 0.9725 | 0.9687 |
| All | 4,257 | | | 0.9731 | 0.9702 |

"The correction" shifts each team by half its recent average disagreement with the odds (share picked among four on these matches). The Premier League ends slightly worse than before both changes. All leagues keep one setting, since choosing per league on the same matches would mostly fit chance. The settings were chosen partly on these matches, so they flatter the model a little.

**Mixing the model into the odds** (`python tools/test_mix.py`, 29 December 2026, 3,519 matches, four leagues): the best mix, about 20% model, lowered log loss by 0.0006 against average odds, with a 95% range of -0.0017 to +0.0005, and was worse in the Bundesliga. Not proven, so the page shows the odds unmixed.

### Season forecast
The rest of the season is played 10,000 times from the match model, or from the odds where a match already has them. Teams are ranked on points, goal difference and goals (not head-to-head), and points deductions are not counted. Each simulated season also varies every team's strength a little (`SPREAD` in `season.py`).

`python tools/check_season.py` (30 December 2026) stood halfway through 2023-24, 2024-25 and 2025-26 in all five leagues and compared title, top 4 and relegation chances with the final tables:

| Said | Cases | Mean said | Happened |
|---|---|---|---|
| under 5% | 638 | 0.3% | 0.2% |
| 5-20% | 66 | 11% | 12% |
| 20-40% | 43 | 28% | 26% |
| 40-60% | 24 | 49% | 46% |
| 60-80% | 30 | 72% | 77% |
| 80-95% | 25 | 88% | 88% |
| over 95% | 38 | 99% | 100% |

**This is only 15 seasons,** and chances within one season move together, so the middle bands can be well off. The spread was chosen on these same seasons.

### Yellow card chance
Based on the player's cards and fouls since 2024-25, the referee and the opponent. Settings chosen on Aug 2025 to mid Jan 2026, then tested on 7,524 later starts:

| | Log loss (lower is better) |
|---|---|
| Same chance for everyone | 0.373 |
| Player's own card rate | 0.366 |
| This model | 0.361 |

The five groups from lowest to highest predicted chance (7%, 11%, 13%, 16%, 21%) were booked 6%, 10%, 12%, 14% and 20% of the time. Of the three biggest risks per match, 18% were booked: **most "card risks" still don't get a card.**

## Open points
- **football-data odds have not been seen working on real Serie A data.** The source listed no Serie A matches on 28 December; only a made-up example was tested. Check around 31 December.
- **Card settings were chosen on Serie A** and are not tested on the other leagues.
- **BSD is a small provider** that doesn't name its sources. Its figures matched ours closely, but player yellow cards were missing for Aug-Nov 2025 (filled from its match timelines).
- **Card chances were never compared with bookmaker odds** for that market.
- **Nothing to edit each August.** The season switches once the new one's files are published. Promoted teams are matched across sources by date and score, so their matches appear after their first result or two.
- **A broken league sends an email:** the public run publishes the others, then fails.
- The script that chose the match model settings is not in this folder, so that tuning can't be rerun as is.

## Doubts
- **Over 2.5 from the model is close to a coin flip** (52-59%). Don't rely on it without odds.
- **Expect about 54%** of results to be right over a full season; 57% on 110 matches is probably flattering (margin about 9 points).
- **Calibration measured 28 December 2026** on 920 matches, 2024-25 to now: roughly right (50-60% predictions came true 51% of the time, 60-70% came true 62%, 70-80% came true 77%). A correction did not help on held-out seasons. These seasons also set the lineup-value tilt, so this flatters the model.
- **Nothing here is proven to beat the bookmakers,** so it is no basis for betting against them.
- **Corners and cards** improved only slightly on past seasons (average error about 2.7 corners and 1.5 yellow cards per match).
- **Unknown to the match model:** cup fatigue, and injuries until a confirmed lineup is out (before that it uses recent lineups).
- **Strong favourites look very strong:** higher than odds tend to say, though in testing 80% favourites did win 80% of the time.
- **Predicted lineups** can be wrong until the confirmed ones arrive, about an hour before kick-off.
- **Shots per 90** for players with little game time are rough; under 180 minutes none are shown.
- **Kick-off times** come from BSD; without a key, dates come from a volunteer-maintained file that can be wrong.
- **Data terms**, read 28 December 2026: BSD allows showing its data on a website but not passing on the raw data; openfootball is public domain; football-data.co.uk is for private individuals, not commercial use, and doesn't mention public pages.
