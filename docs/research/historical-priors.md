# Historical priors: free sources and what we can already compute (issue #484)

Research and offline tooling only. Nothing here is read by the app, the watcher or any money path, makes a network call, or
moves money. Source facts below come from the checks recorded in issue #484 (public endpoints fetched 2026-11-24/25); they were
not re-fetched for this write-up, and terms must be re-read before any use beyond private research.

## 1. Free sources, per league

"Closing line" = the last sportsbook price before the start; it is the best free stand-in for a fair price. "Maps to our
pricing" says how it would feed the same thing our `fair` and `calib_fair` already do: a chance per leg, multiplied across the
legs of a combo, compared with Kalshi's price plus fee.

| Source | Leagues | What it gives | Size | Terms (as noted in #484) | Maps to combo pricing |
|---|---|---|---|---|---|
| Kalshi public history (`/historical/markets`, `/candlesticks`, `/trades`) | NFL (from Aug 2025, ~414 games), NBA (from Feb 2026), others | 1-minute bid/ask/price, volume, open interest, settled result | small (GBs at most); 5000 candles a call, unpublished rate limit | No key. Developer agreement could not be read (HTTP 429): private research only, never redistribute | The only source with the real Kalshi price. Gives hit rate vs the actual price paid, per league, per leg. Combo markets are listed but have no per-leg path, so combo prices are rebuilt as the product of leg prices (an approximation: it ignores Kalshi's combo pricing margin) |
| nflverse (`play_by_play_1999..`, `games.csv`) | NFL | Play-by-play with win probability; per-game closing spread, total, moneyline, rest, roof, weather | ~21 MB a season, ~530 MB all | CC-BY-4.0, no key, credit nflverse | Closing moneyline de-vigged = per-leg fair chance; calibrate "line says X, result says Y" per chance band, the same job as `calib_fair` |
| hoopR-nba-data / hoopR-mbb-data (sportsdataverse) | NBA, men's college basketball | ESPN-derived play-by-play 2002 to now, `betting_lines` closing lines, box scores | a few GB | CC-BY-4.0 on the repos; ESPN provenance, so data-terms caveat | Same as nflverse for two more leagues; closing lines to calibrate; already used in `tools/research/basketball_*` |
| NHL `api-web.nhle.com` | NHL | Play-by-play back to 2010, results | GBs | No key; terms unclear | Results and scores; no closing odds, so only outcome base rates and state-to-result models |
| Retrosheet | MLB | Game results and logs back decades | ~1 GB | Free incl. commercial, attribution | Base rates and run-line/total shape; no odds |
| football-data.co.uk | Soccer (EPL, La Liga, Serie A, Bundesliga, Ligue 1 and more) | Results plus closing odds incl. Pinnacle | small CSVs | Free, check site notes | Best free soccer closing line; draw handled as its own outcome |
| StatsBomb open data | Soccer (limited competitions) | Event data | moderate | User agreement | Research on state models only |
| CFBD | College football | Results, lines | moderate | Free key, tiered | Needs a key, so skipped under the no-keys rule |

Not usable: MLB Stats API / Statcast (individual, non-commercial, non-bulk only), FBref / Sports-Reference (scraping limits),
Sackmann tennis repos (404, old non-commercial licence), stats.nba.com / cdn.nba.com (blocked), tennis-data.co.uk
(Cloudflare), The Odds API historical (paid). UFC (ufcstats) terms unverified.

### Three most promising

1. **Kalshi's own public history.** It is the real price we trade at, so it tests the question we care about (does a league
   beat price plus fee) rather than a proxy. Weakness: short history (NFL since Aug 2025) and no combo path.
2. **nflverse.** Deep, clean, properly licensed, with closing lines. Gives NFL a long calibration of "sportsbook chance vs how
   often it happened" so a thin NFL leg band starts with evidence.
3. **hoopR (NBA and college basketball).** Two leagues in one package with closing lines and play-by-play.

## 2. How a prior would map onto our pricing

A prior is a starting guess for a league's chance-calibration and its cut-off before it has its own results. Today a thin
league borrows from its sport, then from everyone (`calib_fair`, `_cut_level`, the league shadow blend `lgsh_blend`). External
history would be one more, earlier level in that same chain: neutral start -> external history (weight capped, e.g. as
pseudo-games) -> all leagues -> sport -> league. The mapping work, per source:

- Closing line to leg chance: de-vig the two (or three) sides, as the engine does for sharp books.
- Combo: multiply leg chances, then compare with the price implied by Kalshi's quote (pays / stake) plus the fee
  (`0.07 * p * (1 - p)`); legs in one game are not independent, so only cross-game combos map cleanly.
- Calibration: bucket by chance band, compare predicted with realised, shrink with n/(n+300) like `calib_fair`.
- Caveats: the sportsbook line is not Kalshi's price, so external priors can calibrate the chance but not the price gap; a
  closing-line prior for a season is not the same as Kalshi's current behaviour; same-game outcomes cluster.

Any live use needs its own PR, a switch, stricter-only behaviour and Pete's opt-in. This PR does none of that.

## 3. What we already hold: `tools/historical_priors.py`

Offline, read-only (SQLite `mode=ro`), no network, no keys. Run on a copy of the history file (or any file with a `quotes`
table):

    python3 tools/historical_priors.py --db FILE --out priors.json

Inputs: settled rows of `quotes` (price = stake / pays; outcome won/lost) and, when present, `timing_log` (bets actually made,
net after fees). The league is the quote's `sport`; mixed-sport quotes are left out. (`league_shadow_q` and the ESPN
win-chance tables `wp_shadow`/`wp_outcome` are related stores; the script does not read them yet, `quotes` already carries the
same settled outcomes and price.)

Per league it writes: n, hits, hit rate with a 95% Wilson interval, mean price, mean fee, break-even (price + fee), edge (hit
rate minus break-even), ROI held to settle after fees with a 95% bootstrap interval, the same by price-as-share-of-fair
bucket, a `shrunk_roi` pulled toward the all-league figure by 50 pseudo-quotes (a starting guess for a thin league), and
`timing_n` / `timing_roi` from real bets. Leagues under 30 settled quotes are flagged `thin`.

Limits: quotes are not bets (we did not buy them all), so this is "what buying every quote would have done", the same basis as
the cut-off learner; quotes in one league share games, so the intervals are too narrow; ROI is hold-to-settle with no early
exit; Pete's data is not on the dev Mac (hard rule 9), so the script runs where the data lives or on rows exported through the
approved read-only path. Output is a research file; nothing reads it.
