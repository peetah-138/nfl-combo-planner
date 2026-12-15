# Cross-venue price recorder and report (issue #1308)

**Section:** Cross-venue price recorder (measure only)

Question: does another venue's price lead or beat Kalshi's mid, after fees? This PR only measures. Nothing places an order,
changes a price, a size, a gate, Pause or a page.

**Recorder (engine `xv_*`, watcher `xvenue_pass` / `xvenue_loop`).** For each NFL, NBA, NHL, college football and college
basketball game from 6 hours before kickoff to 4 hours after the start (in play), every ~3 minutes per ticker, one row per team
per venue in the new `xvenue` table: Kalshi's real bid, ask and mid (rows with no two-sided Kalshi price are skipped, unlike
`pm_shadow`, whose Kalshi column is a no-vig price) beside one other venue's implied chance:
`polymarket` (a fresh public Gamma read per pass: bid, ask, mid; mid is the bid/ask middle when the spread is 6c or less, else the
listed price; books under $2,000 liquidity are dropped; before and during the game), `sportsbook` (ESPN/DraftKings, de-vigged) and
`sharp` (Pinnacle or the odds service), both read from the watcher's CACHED snapshot (pre-game only, no credit, no refresh, age
unknown). Columns: ts, league, event, ticker, team, market (`winner`; room for spreads and totals later), venue, k_bid, k_ask, k_mid,
o_bid, o_ask, o_mid, live, mins (negative after the start), result (1 / 0 from Kalshi's own result, -1 never settled after 3 days).

**Safety.** Account-free public GETs only (one Polymarket Gamma GET per league per pass, 10 s apart, client name
`combo-planner-shadow/1.0 (read-only price research)`, no key, no login, no POST). Kill switch `xvenue_rec_off` (default False =
recording ON; True, junk or an unreadable settings file = off) registered in all the usual places (CFG, `SHARED_KEYS`,
`WATCHER_SYNCED`, the settings-page `switch()`, the watcher's two lists, `settings.js`). Retention: at most 120 plans and 360 rows per
pass, 60 days, 150,000 rows, one short transaction. Yields to `shadow_cooling()`, uses `shadow_jitter()` and `pm_backoff_secs`; the
Kalshi series read and the Polymarket read both happen with the odds lock released; every failure is swallowed.

**Report (`tools/xvenue_report.py --db ~/combowatch/combo_history.db`).** Read-only (`mode=ro`), no network, no engine import. Per
venue and for before-game vs in-play: lead/lag (does the gap now predict Kalshi's next move, and the reverse; both read positive on
noisy mean-reverting prices, so only a clear difference is a lead), Brier score and a 5-bucket calibration table of Kalshi's mid vs
the other venue's mid against the result with a game-resampled 95% range, and an after-fee out-of-sample trade test (buy YES at the
ask or NO at 1 - bid when the gap beats fee + 1c slippage + a threshold picked on the oldest 70% of games, applied unchanged to the
newest 30%, game-resampled range). Final line is one of `COLLECTING`, `NO_EDGE`, `CANDIDATE`; the text says plainly that Kalshi's own
mid currently beats our models and that `NO_EDGE` is the expected answer (the earlier Polymarket gap study found no gap beyond
fees). A `CANDIDATE` is a reason to look harder, never a setting change.

**Not done (follow-ups).** The Polymarket US gateway (`gateway.polymarket.us`) answers without a key but its game markets cannot be
found reliably (most filters are ignored; games sit deep among thousands of futures), so it is not used. Novig and ProphetX need an
account. Spread and total markets, and a finer than 3 minute cadence for second-level lead/lag, are not recorded.

Tests: `t_xvenue.py` (exact row values, kill switch, budget and prune, isolation and six-place registration, resolver, reader and
watcher checks, report numbers, and mutants of the engine and the report).
