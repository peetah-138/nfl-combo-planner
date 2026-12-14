# Bars spring: retire more fixed in-game bars (issue #1254)

Pete: in-game decisions are per-game and state-aware, not global fixed bars. Kill switch `bars_spring_off` (default False = ON; True, unreadable or junk = old bars; the backup copy never runs it).

## Retired to fail-closed fallback
- **EXIT_Q_MIN (live singles only; it sidesteps the self-tuned q_min too, up to 0.65, not just the fixed 50%).** `harvest_spring` lets the LIVE SELLER (`single_sell_reason` with `track=True`; never the display, the manual-Sell warning or a paper pass) mark `q_spring`; `exit_policy` then allows the smart sell below the bar. Requires: game-winner single, live, not a "sell more" or paper-cap call, fresh in-play score not at a break, pregame chance, a model (mid alone never sells), a fresh two-sided narrow book, live posterior on, net after the order's rounded fee at or above cost, the live-cut margin rule mirrored to the profit side (`harvest_cond`), and membership in the chooser's graduated SELL share for the league (a stable per-ticker slice that grows only on evidence, same helper as the live cut). The profit line (floor2) still applies. Soccer (goals3 model) NO-side bets are excluded: that model ignores the draw on a NO bet. A sale the spring allowed is tagged `spring: true` in the live seller's decision record (`log_decision`) so harvest vs hold can be measured.
- **Soccer NO live cut (#1168 sibling).** `live_cut_leg` now also refuses goals3 NO-side bets while `bars_spring_off` is clean (same draw-blind valuation could cut them early at a loss); the old clock decides. Switch off restores the old path.
- **REAL_ASK_BACKOFF_MAX (live combos only).** Cap 600 s becomes 240 s (`BARS`). Per-hour caps and the plain gap are unchanged; exempt asks unchanged.

## Deliberately kept
- LOSSCUT_CLOCK_SECS / CLOCK_MAX: already retired by `sell_retry_spring_off`; fallback stays.
- COMBO_RETRY_MOVE: noise filter; retry spring already gives clock retries.
- TP_MIN_GAIN: Pete's own take-profit outer rule (default off).
- TRAIL_FLOOR: cost-floor family; lock-in is already peak-drop based and self-tuned.
- LOSS_CUT_DEFAULT: `live_cut_leg` already supersedes it for the graduated share; loss side is more risk.
- CUT_START, PUSH_MIN_LEAD: pregame, not in the in-game path.
- SELL_FAIL_MAX: fail-closed failure / 429 breaker.
- Watcher cash_every: user-set cadence, not a bar.
- PANEL_AHEAD_FLOOR: left alone as instructed.
- Combos keep the fixed EXIT_Q_MIN (no combo-level posterior).

## Tests
`tests/suite/t_bars_spring.py`: switch semantics, pure rule, state guards, old-vs-new `exit_policy` identical on 4000 states with no spring, end-to-end, back-off, mutants, and a replay of synthetic ticks (`fixtures/bars_spring_ticks.json`, no balances).
