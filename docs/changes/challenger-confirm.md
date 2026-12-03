# Autopilot: forward confirmation of challenger steps (veto-only)

**Section:** Autopilot (self-tuning limits), paper challengers (`ap_chal`)

A step the evidence gate (`ap_gate`) has already passed is now taken only when the saved paper challenger also backed
that same change. The paper rows replay the same settled bets `ap_gate` used, so this is a consistency check, NOT an
out-of-sample or forward test; that holds on first ship and after a revert too. This can only turn a step into "no step". It never adds a step, never moves money and
never touches Pause, the caps, rule 8 or the Pi. It is a money-gate change (stricter only) and needs an Opus review.

## What it does

`ap_chal_confirm(rec, key, dirn, frm, to, now, st)` (next to `ap_chal_view`) reads `ap_chal` for the exact setting, the
exact current value and the exact proposed value, over the last 30 days (`CHAL["window"]`). It says yes only when:

- the step would have decided at least 7 days' bets differently (`CHAL["min_days"]`),
- the total across those days, after fees, is above zero,
- at least half of those days were up (`CHAL["min_share"]`),
- the newest 30% of those days (`CHAL["new_share"]`) is also above zero.

Thin data, a disagreeing newest slice, a missing row, a store that cannot be read, or any exception is a veto (fail
closed). For a share the rows match on (key, variant, base) only, because a share's step value is re-picked every day;
every other setting also matches the proposed value.

**Veto-only by construction.** In the generic loop the candidate list is built from the gate alone, the existing
"both ways = no clear lesson" and stale filters run, and only then is `_chal_check` called, on the single surviving
non-stale step. A veto means no step; it never falls back to the stale ease-back entry or to the other direction, so it
can only turn a step into no step. (Before, a veto inside the per-direction loop could leave exactly one direction and
so create a step out of an ambiguous "both ways" case.) The looser step on the risky records is checked the same way.

**A measured way out for a thin record.** If a setting's gated step is vetoed only as 'thin' (too few paper days, and
the days it has do not lose money) for 4 weeks running (`CHAL["relax_weeks"]`) while the gate keeps passing, AND the
challenger is demonstrably alive, the gated step goes through and is logged plainly (`via: gate+thin`, "The paper check
had been too thin to judge this for N weeks running ... so the evidence alone decided it"). Alive means: at least one
day where the step changed a bet, and the challenger recorded a row for this setting and direction on at least 14
distinct days in the 30-day window (`CHAL["rec_days"]`). A missing or empty row, or a recorder that is not writing
(`ap_chal_pass` swallows its errors), is still a veto. The recorder must also be writing NOW: the newest row's write time
(`newest_at`, the `at` column) has to be within 2 days (`CHAL["live_age"]`); a live recorder rewrites the newest 3 days every
6 hours (`APC["every"]`, `APC["settle_days"]`), so a recorder that died 10 days ago after 20 recorded days no longer relaxes.
A missing or zero write time vetoes. `rec_days` counts days that have settled bets, so on a thin NFL-only stretch 14 days
in 30 may not be reached (or the newest rows may be over 2 days old) and the relax simply does not fire: it fails closed.
Still a veto: it fails closed and never relaxes. "N weeks running" is elapsed
time since the first thin veto of that run (a silence of more than 9 days, `CHAL["gap"]`, restarts it); it is not a count
of gate passes. The count is per setting AND direction (`lessons["chalthin"]["<key>:<tighter|looser>"]`): a thin veto of
the other direction drops the opposite entry, so a newly gated looser step starts its own count from zero. A 'disagrees',
'mixed', 'unreadable' or error veto is never relaxed and resets the count.

## What is not vetoed (protective paths, unchanged)

The brake week and both-negative tighten, the closing-line (clv) early tighten, the tighten-fast rule on the risky
records, and the stale ease-back never go through the confirm. Only a step that the gate itself approved is checked.

## Switches

- Kill switch: `chal_confirm` in the saved full-auto file (`combo_fullauto.json`). Only an explicit `false` turns the
  confirm off (the old gate-only behaviour). Missing or unreadable means on. There is no Settings button yet (a UI
  toggle was left out on purpose: turning a protective check off should be rare). To add one, copy the lessons toggle:
  an engine `chal_confirm_set(on)` modelled on `fa_lessons_set`, an act `full_auto_chal` in `watcher/combo_watcher.py`
  next to `full_auto_lessons` (~L5017), and a button in `watcher/spa/fullauto.js` modelled on `faLessonsSet` (~L91).
- The per-setting freeze (`ap_freeze`), the brake, the weekly limit and every other guard are unchanged.

## What Pete will see

- Steps will be visibly rarer after this ships, and again after each setting changes: a new change needs 7 or more
  days of paper results before it can be confirmed. Until then the log says, once a day per setting, that a change was
  held back and why ("the paper check has only N of the 7 days it needs ..."). The status note for the setting reads
  "waiting for the paper check to back it".
- A veto frees that setting's weekly and partner slot (`_ap_week_full`, `AP_EXCL`), so another setting's gate-approved
  step may now go earlier in the week than it would have. Each vetoed direction is logged once a day on its own, and a
  thin veto adds "(held back N weeks now)".
- A step that goes through says "The paper check agreed" and gives the days, the bets it decided differently and the
  paper dollars after fees. Its evidence is tagged `via: gate+chal`.

## Not done

- Part B (a separate win-chance candidate) is not in this change.
- The newest three days of paper rows (still being rewritten as bets settle) are not excluded from the window. Including
  them only makes the check noisier, never looser. A later change could drop them.
- The thresholds are starting guesses; tune them from the veto log.

## Tests

`t_ap_chal_veto_only.py` (real fal_tick path): both directions gated and only one confirmed gives no step; a gated
tighter step that is vetoed beside a stale looser ease-back gives no step and no loosen; with `chal_confirm` off the
old behaviour is unchanged; thin for 3 weeks is still vetoed, thin for 4 weeks with a live challenger (14 recorded days) goes through and is logged; a dead or near-empty recorder (none, or 13 days) is never relaxed; the counter is per direction (4 thin weeks on tighter do not pass a newly gated looser step); a losing thin
record, a disagreeing record, a disagreement in the middle and vetoes weeks apart are never relaxed; a share's rows match
despite a drifting value.

`t_ap_chal_confirm.py`: thin data vetoes, a confirmed step goes through, a disagreeing newest slice vetoes, a negative
total vetoes, a mostly-down record with one big day vetoes, rows for a different value or outside the window do not
count, an exception and an unreadable store fail closed, the kill switch restores the old behaviour, a frozen setting
gets no step, a confirming record never adds a step the gate refused, and a veto is logged once a day. The other
autopilot tests turn the confirm off in their setup so they keep testing the gate and the step wiring. `t_ap_chal.py`
allows the one new reader.

ROADMAP: none.
