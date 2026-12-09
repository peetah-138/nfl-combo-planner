# Live win-chance: game-data report and history bootstrap (offline tools only)

**Section:** Research tools (next to `espn_wp_scorecard` and `hold_veto_report`)

Two read-only, offline tools. No engine, watcher, settings or live behavior changes; nothing in the app reads their output. Purpose: judge the
in-game win-chance model on GAME data (thousands of game states) instead of 5-10 bets a day.

- **`tools/live_q_report.py`** scores the Kalshi mid, the model, ESPN, the engine's blend and a stacked blend (logistic on the logits of mid,
  model and ESPN, fitted leave-one-game-day-out with a ridge pull toward equal weights) from `wp_shadow` + `wp_outcome`, ESPN alone from
  `wp_hist` (~237k plays), and the mid from the local Kalshi candle cache (`~/dev/research/kalshi-history`, if present). Per sport and
  time-left bucket: Brier, log loss, a 10-bin calibration table, and the Brier difference vs the mid with a bootstrap 95% range that resamples
  whole games (`diff = source - mid`, negative = the source beat the mid). Also the in-game exit cost (half-spread + fee) in cents. Groups under
  20 games are hidden. Output is `RESULT` lines of cents, probabilities and counts only: no tickers, dates, balances or dollar amounts.
  Sources: `--db FILE` (opened read-only), `--source db` (the Air DB reader pattern of `tools/read_prod_logs.py`: SELECT-only, rowid paging,
  1000 rows a request, 2.1 s pause = 30 requests a minute, loaded into an in-memory sqlite so the code path equals `--db`), `--candles [DIR]`.
  Candle time-left is measured to market close (hindsight), so it is a report bucket only.
- **`tools/hist_bootstrap.py`** downloads public play-by-play once (`fetch`), then fits a per-sport logistic win chance on margin x time left
  (a hinge spline) plus the sport's extras (football possession and field position, NHL power play and shots, basketball scoring pace) with a
  leave-one-season-out test (`fit`), and writes `live_q_coef.json` plus a calibration table. Pure python, no numpy. Sources: nflverse CSV
  releases (NFL), api-web.nhle.com (NHL), ESPN's public site API (NBA, men's college basketball), CollegeFootballData (NCAAF; key from the
  `CFBD_API_KEY` environment variable only, skipped with a message if absent). A host and path allowlist, one request a second, a generic
  user agent, a disk cache in `~/dev/research/game-history/` (outside the repo, never redistributed; credit nflverse, CC-BY 4.0). A source
  that is unreachable or refused prints a `SKIPPED` line and the rest still runs. Nothing is fetched at import or by `fit`.
- Foul counts are not in the free feeds, so the basketball extra is scoring pace only.

**Tests:** `tests/suite/t_live_q_report.py` and `tests/suite/t_hist_bootstrap.py` (tiny fixtures, injected fake network and clock, no real
requests). Mutants checked by hand, all killed: the stack trains on the held-out day, the stack drops the mid (weight fixed at 0), the Brier
difference sign flipped, the fit trains on the held-out season, the throttle removed, the allowlist bypassed.
