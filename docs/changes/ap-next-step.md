# Autopilot step 8: buy-timing suggestion, propose only (issues #8, #145)

**Section:** Autopilot (Full auto) / Buy-timing data (Release 147)

Audit of the plan's steps 5 to 8 on develop: step 5 (global buy-bar borrow, AP_REG `bar`), step 6 (league and bet-type mix, `game`/`share`) and step 7 (stake size and cap use, `stake`/`capuse`) are already registered in `AP_REG` with tests (`t_autopilot_borrow`, `t_autopilot_share`, `t_autopilot_stake`). Step 8 had only the record-only timing log (`timing_log`, `tools/timing_report.py`). This adds its first autopilot piece, as a suggestion only.

`ap_timing_proposal(st, now)` (beside `fal_view`) reads the real full-auto rows of `timing_log` (won/lost, net dollars after fees, `pl_real` else `pl`, last 120 days) and, per hours-before-start window (`lt1h`, `1-6h`, `6-24h`, `24h+`), applies the shared gate's pieces (not `ap_gate` itself, which is tied to an AP_REG record's bounds and `min_n`; this has no value to move): at least `FAL_TIMING["min_n"]` (40) bets, losing money, `knob_evidence` (older 70% picks, newest 30% must agree) and a bootstrap low end above zero (`_guard_bootstrap`). It also waits until the timing data spans `FAL_TIMING["min_days"]` (42 days; Pete's plan says 6 to 8 weeks). Result states: `collecting`, `none`, `proposal`, or `unreadable` (any error or bad number: no suggestion).

`fal_tick` saves the result in the autopilot's lessons status (`lessons.timing`); `fal_view` returns it as `timing`; the full-auto card (`watcher/spa/fullauto.js`) shows one plain line, for example "Buy timing suggestion (nothing was changed): full auto's buys made under 1 hour before the start lost $X net after fees on N bets, and the newer bets agree. Nothing changes on its own; ask if you want full auto to skip that window."

**It changes nothing.** It is not an `AP_REG` record, so nothing steps, clamps, undoes or freezes it; no buy, size, skip or cap path reads it (the test counts the callers); it can only ever say "skip a window", never loosen. Pause, the Pi, rule 8 and Pete's limits ($300 bankroll, $30 daily cap, 15 open, $20 daily loss) are untouched. Turning it into a real skip-only step is a later PR for Pete's decision.

Tests: `t_autopilot_timing.py` (proposal, collecting under 42 days, min sample, no losing window, 70/30 disagreement, Pete's own and paper bets ignored, unreadable data, tick saves it, view carries it, no new AP_REG record, unreadable log at the tick).

ROADMAP: autopilot step 8 (buy timing): suggestion shipped; a real skip-only step waits on Pete.


The save re-reads the raw full-auto file (`_ap_raw_fa`, #665) and writes nothing when it is unreadable or autopilot is off, so a damaged file is never repaired-and-saved by this note.
