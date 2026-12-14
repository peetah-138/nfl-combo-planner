# Solana and XRP hourly ladder recorder, measure only (issue #1279)

**Section:** Fair prices and data (beside the crypto recorder, #1271)

A measure-only recorder and report for Kalshi's hourly "above strike" ladders on Solana (KXSOLD) and XRP (KXXRPD). It asks one question: after about 4-5c round-trip cost, is there a repeatable positive edge against a zero-drift fair price built from the real-time Coinbase spot? It never buys, sells or changes a limit, uses no account and no key, and makes public GETs only.

- Engine (`nfl_combo_planner.py`, block `CALT`): `calt_run` reads each series every 90 s (30 s when a close is within 10 minutes, 10 minutes when nothing is listed), keeps strikes within 3% of spot and closes within 80 minutes, and writes `alt_tob`. `calt_spot_tick` stores the Coinbase price every 30 s into `alt_spot` (through the shared `cryp_spot` cache) so the report's one-minute volatility has a price in most minutes. `calt_resolve` stores settled outcomes in `alt_result` through `_get_429_paused(..., False)`. Retention is 45 days (caps 1.2M and 300k rows) so the report's 30% test slice reaches at least 5 days; the crypto recorder's 14 days leaves it near 4.2, so its report will probably stay COLLECTING.
- Yields to the money path: the pass is skipped while `shadow_cooling()` is true (checked again after the random wait) and rests 60 s, doubling to 5 minutes, after a failed read.
- Kill switch `altcrypto_rec_off` (default off = recording on), registered in SHARED_KEYS, WATCHER_SYNCED, the watcher SYNCED and SET_KEYS, the settings page toggle and the CFG default. Unreadable settings or junk read as off.
- Watcher: `altcrypto_rec_loop` thread, logs `calt_status()` (rows, passes and problems) at most every 5 minutes.
- Report: `python3 tools/altcrypto_rec_report.py [--db PATH] [--vol-window N] [--quiet-unless-positive]`. Read-only. Reuses `crypto_rec_report` (zero-drift fair price, marks at 60/30/10/5 minutes, Eastern-day 70/30 train/test split, 12-cell grid, day-clustered bootstrap with Bonferroni). Verdicts COLLECTING / NO EDGE / INCONCLUSIVE / CANDIDATE need at least 5 test days and 100 entries, so about 17 recording days. Last line: `RESULT: altcryptorec verdict=...`.
- Honest odds: low, about 5%. Hourly crypto ladders are priced by market makers who hedge on the same spot feed, so a CANDIDATE is more likely a modelling artifact than money. A CANDIDATE only justifies a larger measurement, not trading.
- Rejected: KXINXU (no free real-time S&P reference; ladders hedged against SPX options), macro series (covered by flscan), KXDOGED (thin).
- Tests: `tests/suite/t_altcrypto_rec.py` (plan, run, resolve, account-free and registration, report on planted, efficient and informed data, mutants).
