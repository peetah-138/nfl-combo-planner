# Bars spring: retire more fixed in-game bars (issue #1254)

Pete: in-game decisions are per-game and state-aware, not global fixed bars. Kill switch `bars_spring_off` (default False = ON; True, unreadable or junk = old bars; the backup copy never runs it).

## Retired to fail-closed fallback
- **EXIT_Q_MIN (live singles only; it sidesteps the self-tuned q_min too, up to 0.65, not just the fixed 50%).** `harvest_spring` lets the LIVE SELLER (`single_sell_reason` with `track=True`; never the display, the manual-Sell warning or a paper pass) mark `q_spring`; `exit_policy` then allows the smart sell below the bar. Requires: game-winner single, live, not a "sell more" or paper-cap call, fresh in-play score not at a break, pregame chance, a model (mid alone never sells), a fresh two-sided narrow book, live posterior on, net after the order's rounded fee at or above cost, the live-cut margin rule mirrored to the profit side (`harvest_cond`), and membership in the chooser's graduated SELL share for the league (a stable per-ticker slice that grows only on evidence, same helper as the live cut). The profit line (floor2) still applies. Soccer (goals3 model) NO-side bets are excluded: that model ignores the draw on a NO bet. A sale the spring allowed is tagged `spring: true` in the live seller's decision record (`log_decision`) so harvest vs hold can be measured.
- **Soccer NO live cut (#1168 sibling).** `live_cut_leg` refuses goals3 NO-side bets (the 3-way model ignores the draw, so it could cut them early at a loss); the old clock decides. This protection is NOT behind `bars_spring_off`: it stays on with the switch off too, so with the switch off the soccer NO live cut is NOT literally the old behaviour: the refusal is unconditional. It only removes an early cut; the spring's own switch-off behaviour is exactly the old one.
- **History tag.** A spring sale is recorded with `spring` = 1 in the SELL_LOG and in the never-trimmed history table (`sell_log.spring`, added by the `_ledger_table` migration; a failed add only loses the tag, never the sale), so it can be told from an ordinary `why='smart'` sale and measured against holding.
- **Act-time checks, and no self-brake of its own.** `harvest_spring` asks `chooser_grad_act_ok` (Pause, the daily cap, Full auto on and not braked) like the live cut, on top of the graduated share. It has NO evidence-driven back-down of its own: its only limits are net >= cost (rounded fee), the profit line, the posterior margin, the graduated SELL share and the kill switch, the same design as `live_cut_leg`. It writes no chooser acted/explore row, so the share's back-down does not count spring outcomes: the sale is a plain rules SELL row via `chooser_did_note`, and only when the chooser is on and this is not the backup (the combo-only chooser rows do not cover singles). The `sell_log.spring` tag exists so spring outcomes can be measured and a self-brake added later.
- **No spring by omission.** The spring runs only when `single_sell_reason` is called with `track=True`; `smart_sell_singles` now says so explicitly, and a static test (J1) requires every caller to spell `track=` out. The rounded per-order fee decides the cost floor (checked in both `harvest_cond` and the seller).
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
