# Exit-knob stepper gets time to finish; autopilot scorecard (read only)

**Section:** Selling (self-tuning of smart sell's exit numbers) and "Autopilot" on the full-auto card

## A. The weekly knob check ran out of time

The console logged "knobs: self-tuning ran out of time; the rest waits a day" and the knob table was not written since 11-27.
The stepper (`knob_tune`) had a fixed 60 s clock for reading the settled bets and replaying every group (everyone, sport, league).
A group is only saved whole, and the replay cache lives for one run, so a group that needs more than 60 s was cut, its work thrown
away, and the daily retry hit the same wall for ever.

- A run cut short by the clock now earns its retry a doubled clock: 60, 120, 240, then 480 s (`KNOB_BUDGET_DOUBLINGS = 3`, level saved
  as `run.lvl`, `knob_level`, `knob_budget_for`). A run that finishes keeps its level, so the next week starts there instead of
  climbing again. Groups already done in a cycle are still skipped on a retry (the existing resume).
- Only the clock changed. Every evidence bar (10+ bets in the band, 2% of stake, 2 SE, 20 new results, newest 30% holdout), the brake,
  the one-step-either-way replay and every threshold are untouched. An explicit `budget=` (tests, forced runs) is never escalated.
- **Own thread (new).** The weekly stepper used to run inline on the watcher's shadow loop (after the panel, before the cover test), which
  also runs killer deals, the live panel re-collect and standing orders; a run of up to 8 minutes there would outlast `LIVE_POOL_AGE`
  (6 min). So the stepper now runs on its own daemon thread (`knob_tune_kick` in `watcher/combo_watcher.py`, `knob_tune_run` in the
  engine), one at a time (a run still going is never started twice) and never waited for. `knob_pass(tune=False)` still runs the brake
  and the rest on the shadow loop exactly as before. It reads history and writes only `combo_knobs.json` / `knob_shadow`, under the
  existing file lock, as before.
- Side effect, stated plainly: with enough time more groups finish, so more knob steps can happen, each still through the same gate.
- Not verified from the dev Mac: how long the largest group really takes in production. If the "everyone" group alone needs more than
  480 s the log will keep saying it ran out of time (read it with `tools/read_prod_logs.py --grep "self-tuning"`).

## B. Learner scorecard: did the autopilot's own steps make money?

`ap_scorecard(st)` (beside `fal_learned_notes`), carried on the full-auto card as `lessons.scorecard`, shown as a "Did its steps make
money?" fold under Drift (`faScore` in `watcher/spa/fullauto.js`).

- For each past autopilot step (the lessons log's `step` entries plus the exit-knob stepper's live steps; brake resets and reverts
  are not steps), it adds up what full auto's own settled bets made after fees (`panel_pl`, as `_ap_real_rows` reads them)
  in the 14 days before the step and the 14 days after it (never past a neighbouring step), bucketed by when each bet was bought.
- Plain English per step: "Before: 6 bets, -$4.00 after fees. After: 5 bets, +$8.00. Per bet that is $2.30 better, about $11 ahead over
  the bets since. Other things changed too, so this is a clue, not proof." Under `KNOB_HOLD_MIN` (3) settled bets on either side it says
  "Too early to tell". A one-line summary counts how many steps did better per bet.
- Read only: it writes no file or table (a 5-minute memory cache only), never raises (an unreadable bet list shows a one-line
  error), and no function but the card view reads it (`t_knob_budget_scorecard` scans for it). The revert logic, `AP_REG`, `ap_gate`
  and every buy, sell, size, cap, brake and threshold are untouched. It is a before/after comparison, not a controlled test.

Live money decisions touched: no gate, threshold, size, buy or sell rule changed. Only the knob stepper's time allowance grew (60 s up to 480 s) and it now runs on its own thread, so more groups can finish and more knob steps become possible, each through the same evidence gate. ROADMAP: none.

Tests: `tests/suite/t_knob_budget_scorecard.py` (clock levels and cap, a finished level kept, explicit budget not escalated, before/after
sums, too-early guard, worse/same wording, window edges, no-steps, unreadable bets, junk state, no decision reads it, no writes);
`t_knobstep` unchanged and passing.
