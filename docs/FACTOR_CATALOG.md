# Factor catalog (issue #1313)

Every outside factor we could test, per sport. **Now** = the data is already in our research folder or fetched by `tools/factor_backfill.py`. **New** = needs a source we do not have yet. Join keys are always home/away team code plus game date (kickoff time for weather). Effort is for a one-person offline script: S under a day, M a few days, L a week or more. Terms are summarised, not legal advice: read the site's terms before any use beyond private research.

## NFL

| Factor | Status | Source | Years | Terms | Join | Effort |
|---|---|---|---|---|---|---|
| Temperature, wind | Now (blanks backfilled) | nflverse `games.csv`; blanks from Open-Meteo archive at stadium coordinates and kickoff hour | 1999-2026 | nflverse open (CC-BY 4.0); Open-Meteo free for non-commercial, CC-BY 4.0, 10k calls/day | home team + kickoff UTC hour | Done |
| Rain / snow | New | Open-Meteo `precipitation` (already fetched, not yet a cell); NOAA ISD / Meteostat as cross-check | 1999- | as above; NOAA public domain | home team + hour | S |
| Dome / outdoor, surface | Now | nflverse `roof`, `surface` | 1999-2026 | open | game id | Done |
| Altitude | Now | stadium table in the tool (Denver) | all | own table | home team | Done |
| Travel distance, time zones | Now | great-circle from team table | all | own table | both teams | Done |
| Rest, byes, short week | Now | nflverse `home_rest`, `away_rest` | 1999-2026 | open | game id | Done |
| Holiday / primetime / window | Now | nflverse `gameday`, `gametime`, `weekday` | 1999-2026 | open | game id | Done |
| Referee | Now (nflverse `referee`), leak-free tendency | nflverse | 1999-2026 | open | game id | Done |
| Toss winner and choice (deferral) | New. nflverse has NO toss; only a proxy for who receives the second-half kickoff | pro-football-reference game info page (scrape, terms restrict bulk use) or ESPN `gameInfo` | ~1999- | PFR terms limit scraping; ESPN unofficial | game id | M |
| Injuries / starting QB | New (QB starter is derivable) | nflverse `injuries` and `depth_charts` releases | 2009-2025 | open | team + week | M |
| Line movement | New | none free for history; Kalshi candles cover ~375 games | 2025- | own | game | needs paid feed |
| Score state, time left, pace (in-game) | New | `live_ticks.db` and history DB are production-only (hard rule 9); run the tool on the production Mac with `--db` | production only | own | tick | M, needs Mac |

## NBA

| Factor | Status | Source | Years | Terms | Join | Effort |
|---|---|---|---|---|---|---|
| Back-to-backs, rest | Now | `nba_games.parquet` (research folder) | multi-season | as loaded | team + date | Done |
| Referee crew tendency | Now | same file (crew fouls/deviation) | same | same | game | Done |
| Pace, total | Now | same file | same | same | game | Done |
| Travel, altitude (Denver, Utah) | New | arena table + nba_api schedule | 1996- | nba_api is an unofficial wrapper of NBA.com; personal use | team + date | S |
| Injuries / rest-days for stars | New | free: Basketball-Reference, nba_api inactives (scrape); clean: paid feeds | ~2000- | scrape-limited | team + date | L |
| Kalshi NBA mid | New (not joined) | our Kalshi candle store | 2025- | own | game | M |

## MLB

| Factor | Status | Source | Years | Terms | Join | Effort |
|---|---|---|---|---|---|---|
| Starting pitcher | Now (probable pitcher, early-starts proxy only) | MLB Stats API schedule `hydrate=probablePitcher` | 2022-2025 fetched; API goes back to 1876 | MLB public stats API, personal/non-commercial | game pk | Done |
| Weather (open-air parks) | Now | Open-Meteo at venue coordinates | 1940- | as above | venue + hour | Done |
| Roof, venue, day/night, doubleheader | Now | MLB Stats API `fieldInfo`, `dayNight` | same | same | game pk | Done |
| Pitcher quality (ERA/FIP, rolling) | New | MLB Stats API `people/stats`; Retrosheet game logs (free, credit required) | 1871- | Retrosheet: free with attribution | pitcher id + date | M |
| Umpire | New | Retrosheet (home plate umpire in game logs); Baseball Savant | 1871-; 2008- | as above | game | M |
| Lineup, injuries | New | MLB Stats API `game/feed/live` boxscore (post-hoc), transactions | 2008- | same | game | M |
| Market odds | New | none free for history | | | | paid list |

## NHL

Cataloged only. We have no NHL price store and Kalshi NHL candle history is too thin to power a test, so no study was run.

| Factor | Status | Source | Years | Terms | Effort |
|---|---|---|---|---|---|
| Schedule, rest, back-to-backs, travel | New | NHL stats API `api-web.nhle.com` (unofficial, no key) | 2010- | personal use | S |
| Starting goalie | New | same (boxscore) | 2010- | same | M |
| Referees | New | NHL API game summary | 2010- | same | M |
| Odds | New | none free | | | paid list |

## Soccer

| Factor | Status | Source | Years | Terms | Join | Effort |
|---|---|---|---|---|---|---|
| Results, referee, closing odds (the market) | Now | football-data.co.uk CSVs: England 1-2, Germany 1, Italy 1, Spain 1, France 1 | fetched 2015-2024 (site has 1993-) | free for research, credit the site | league + date + team names | Done |
| Rest days, midweek, evening, month | Now | same (derived from dates and times) | same | same | same | Done |
| Weather | New | Open-Meteo at stadium coordinates (needs a stadium table) | 1940- | as above | stadium + hour | M |
| Travel, injuries, lineups | New | FBref (scrape-limited), Transfermarkt (terms forbid scraping) | 2017- | restrictive | team + date | L |
| Expected goals, shots | New | football-data.co.uk has shots; Understat / FBref for xG | 2014- | scrape-limited | game | M |

## Paid or account-needed sources (for Pete's decision, nothing bought)

| Need | Option | Why it matters |
|---|---|---|
| MLB, NHL, NBA historical odds | The Odds API historical plan (account, paid), SportsBookReview archives (scrape), Sportsdata.io | The only way to say "beyond the market" for MLB and NHL; today MLB is measured against Elo only |
| NFL toss / deferral at scale | Sportradar or Sportsdata.io play feeds (paid) | Free scraping of pro-football-reference may breach its terms |
| Injuries and lineups, all sports | Sportradar, Sportsdata.io, Rotowire feeds (paid) | Free history is patchy or scrape-only |
| Line movement | The Odds API historical snapshots (paid) | No free history of opening-to-closing moves |
| In-game ticks | Our own recorder on the production Mac | Free but must be run there, not on this machine |
