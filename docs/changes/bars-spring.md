# Bars spring: retire more fixed in-game bars (issue #1254)

Pete: in-game decisions are per-game and state-aware, not global fixed bars. Kill switch `bars_spring_off` (default False = ON; True, unreadable or junk = old bars; the backup copy never runs it).

## Retired to fail-closed fallback
- **EXIT_Q_MIN (live singles only).** `harvest_spring` lets `single_sell_reason` mark `q_spring`; `exit_policy` then allows the smart sell below the 50% bar. Requires: game-winner single, live, not a paper-cap / "sell more" caller, fresh in-play score not at a break, pregame chance, a model (mid alone never sells), a fresh two-sided narrow book, live posterior on, net after fee >= cost, and the live-cut margin rule mirrored to the profit side (`harvest_cond`). The profit line (floor2) still applies. Sales carry `spring: true`.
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
