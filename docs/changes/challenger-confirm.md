# Autopilot: forward confirmation of challenger steps (veto-only)

**Section:** Autopilot (self-tuning limits), paper challengers (`ap_chal`)

A step the evidence gate (`ap_gate`) has already passed is now taken only when the saved paper challenger also backed
that same change going forward. This can only turn a step into "no step". It never adds a step, never moves money and
never touches Pause, the caps, rule 8 or the Pi. It is a money-gate change (stricter only) and needs an Opus review.

## What it does

`ap_chal_confirm(rec, key, dirn, frm, to, now, st)` (next to `ap_chal_view`) reads `ap_chal` for the exact setting, the
exact current value and the exact proposed value, over the last 30 days (`CHAL["window"]`). It says yes only when:

- the step would have decided at least 7 days' bets differently (`CHAL["min_days"]`),
- the total across those days, after fees, is above zero,
- at least half of those days were up (`CHAL["min_share"]`),
- the newest 30% of those days (`CHAL["new_share"]`) is also above zero.

Thin data, a disagreeing newest slice, a missing row, a store that cannot be read, or any exception is a veto (fail
closed). `_chal_check` in `_fal_plan` runs it right after `ap_gate` for the generic loop and for the looser step on the
risky records.

## What is not vetoed (protective paths, unchanged)

The brake week and both-negative tighten, the closing-line (clv) early tighten, the tighten-fast rule on the risky
records, and the stale ease-back never go through the confirm. Only a step that the gate itself approved is checked.

## Switches

- Kill switch: `chal_confirm` in the saved full-auto file (`combo_fullauto.json`). Only an explicit `false` turns the
  confirm off (the old gate-only behaviour). Missing or unreadable means on.
- The per-setting freeze (`ap_freeze`), the brake, the weekly limit and every other guard are unchanged.

## What Pete will see

- Steps will be visibly rarer after this ships, and again after each setting changes: a new change needs 7 or more
  days of paper results before it can be confirmed. Until then the log says, once a day per setting, that a change was
  held back and why ("the paper check has only N of the 7 days it needs ..."). The status note for the setting reads
  "waiting for the paper check to back it".
- A step that goes through says "The paper check agreed" and gives the days, the bets it decided differently and the
  paper dollars after fees. Its evidence is tagged `via: gate+chal`.

## Not done

- Part B (a separate win-chance candidate) is not in this change.
- The newest three days of paper rows (still being rewritten as bets settle) are not excluded from the window. Including
  them only makes the check noisier, never looser. A later change could drop them.
- The thresholds are starting guesses; tune them from the veto log.

## Tests

`t_ap_chal_confirm.py`: thin data vetoes, a confirmed step goes through, a disagreeing newest slice vetoes, a negative
total vetoes, a mostly-down record with one big day vetoes, rows for a different value or outside the window do not
count, an exception and an unreadable store fail closed, the kill switch restores the old behaviour, a frozen setting
gets no step, a confirming record never adds a step the gate refused, and a veto is logged once a day. The other
autopilot tests turn the confirm off in their setup so they keep testing the gate and the step wiring. `t_ap_chal.py`
allows the one new reader.

ROADMAP: none.
