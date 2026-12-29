# Serie A predictor

Local app for personal use. It shows probabilities for the next round of Serie A, the Premier League, La Liga, the Bundesliga and Ligue 1, one page each. Status as of 28 December 2026.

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
- `python app.py --record`: refresh and save forecasts without opening the page
- `python app.py --score`: how saved forecasts did against the odds

## Daily task
The Windows task **SerieA forecasts** runs `app.py --record` every day at 11:00 (or when the PC is next on) and writes the outcome to `data/record.log`. If you move the folder, the task stops working. To remove it, in PowerShell: `Unregister-ScheduledTask -TaskName 'SerieA forecasts'`

## Public page
GitHub Actions (`.github/workflows/page.yml`) rebuilds a copy of the page on a schedule and publishes it with GitHub Pages. The BSD key is the repository secret `BSD_KEY`. A league that fails keeps its last good page; if all fail, nothing new is published. GitHub pauses the schedule after 60 days without a commit: turn it back on in the Actions tab.

- `python app.py --site`: build the same page into `site/`

## What it shows
The next round as a pools slip: one row per match, by day and kick-off time, with 1 / X / 2, over 2.5 and both teams score in percent. Open a match for likely scores, corners, yellow cards, both lineups on a pitch in formation (shots and card chance under each name, three biggest card risks marked; sides are approximate until lineups are confirmed), absences, and team averages.

## Where the numbers come from
- **Bookmaker odds** (football-data average), when published.
- **Before that, early odds from BSD,** which can still move. The first ones seen are saved, to compare with the model later. Their accuracy is not measured.
- **Otherwise my model:** goals, shots on target and xG since 2024-25, adjusted for opponent strength, recent matches counting more, then tilted by the market value of each side's likely XI. Which of xG and the value tilt a league uses is shown under Accuracy; each league learns from its own matches.
- **Corners and cards:** weighted team totals, pulled towards the league average.

| Source | Used for |
|---|---|
| football-data.co.uk | results, team stats, odds |
| openfootball/football.json (GitHub) | upcoming fixtures |
| BSD, sports.bzzoiro.com | players, lineups, injuries, referees |

## Accuracy
Serie A: `python app.py --backtest`, run 28 December 2026. Each match is predicted from earlier days only.

| | Matches | Model | Bookmakers |
|---|---|---|---|
| Correct result, 2026-27 | 110 | 57% | 60% |
| Correct result, 2025-26 | 380 | 54% | 54% |
| Correct result, 2024-25 | 380 | 54% | 53% |
| Log loss, 2026-27 (lower is better) | 110 | 0.961 | 0.937 |
| Log loss, 2025-26 | 380 | 0.988 | 0.980 |
| Log loss, 2024-25 | 380 | 0.949 | 0.952 |

**Read with care:** the strength of the lineup-value tilt was chosen on these same seasons, so they flatter the model. The fair test is `--score`: forecasts saved before kick-off. Each run or refresh saves them to `data/forecasts.csv`; matches you never open the app before are not recorded.

Other leagues, without xG and value, seasons 2024-25 and 2025-26 together: the model's log loss is above the bookmakers' by 0.005 (Premier League), 0.021 (La Liga), 0.027 (Bundesliga) and 0.023 (Ligue 1). Serie A's own gap without them is 0.021.

**xG and squad value per league** (`--backtest <league>`, run 29 December 2026, seasons 2024-25, 2025-26 and 2026-27 so far). Log loss, lower is better; the number in brackets is the 95% range of the change against using neither.

| | Matches | Neither | xG | Value | Both | Used |
|---|---|---|---|---|---|---|
| Serie A | 920 | 0.9795 | 0.9795 | 0.9656 (-0.026 to -0.002) | **0.9635** (-0.028 to -0.004) | both |
| Premier League | 930 | 1.0032 | **1.0014** (-0.004 to +0.000) | 1.0083 (-0.004 to +0.014) | 1.0062 (-0.006 to +0.012) | xG |
| La Liga | 932 | 0.9745 | 0.9732 (-0.003 to +0.001) | 0.9716 (-0.020 to +0.014) | **0.9684** (-0.023 to +0.011) | both |
| Bundesliga | 737 | 0.9967 | **0.9928** (-0.006 to -0.002) | 1.0099 (-0.006 to +0.033) | 1.0026 (-0.012 to +0.024) | xG |

Ligue 1 is not tested yet and uses neither. The choice was made on these same matches, so it flatters the model a little. Only Serie A (both) and the Bundesliga (xG) have gains clearly above chance.

**Mixing the model into the odds** (`python tools/test_mix.py`, 29 December 2026, 3,519 matches, four leagues): the best mix, about 20% model, lowered log loss by 0.0006 against average odds, with a 95% range of -0.0017 to +0.0005, and was worse in the Bundesliga. Not proven, so the page shows the odds unmixed.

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
