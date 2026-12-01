# Full auto learns faster: closing-line value, thin-league borrowing, tighten fast

**Section:** "Autopilot" (Full auto's learned settings, `ap_gate`, `_fal_plan`)

Three small changes so Autopilot learns to be MORE careful sooner. None of them makes full auto spend more, bet bigger, hold more
open bets or bar less than today, and none of them moves loosening. Coordinator/Pete update: closing-line value counts as real
evidence for TIGHTENING steps and ships enabled.

Unchanged for all three: outer bounds, one step per setting at a time, undo and freeze, the "no loosening while cautious" brake,
the max-2-moves-a-week rule for loosening, the 14-day slow loosening of the risky settings, fail closed on unreadable data, Pause,
the Pi, rule 8, every cap. Every step is still written to the log in plain words and can be undone from the card.

## Every live decision that changes

1. **A tightening step can pass the gate early on closing-line value (CLV).** `ap_gate(..., clv=...)`. When Kalshi's price clearly
   moves against full auto's real buys in a league (30+ fresh buys, average at or under minus 2%, at least 2 standard errors
   below zero, and the newest 30% also negative), a step that SKIPS more bets passes without the full 2%-of-stake gain bar, but
   only if the bootstrap low end is still above zero, the older bets are enough, and the newest 30% do not contradict it. The log
   line says so. Loosening, and any step that does not tighten, is judged exactly as before whatever CLV says. CLV is never used on
   borrowed evidence. Unreadable timing data means no CLV evidence at all.
2. **Thin leagues borrow evidence for tightening (combo bar, Smart Buy bar).** A league under its own sample minimum used to borrow
   only for the combo bar, by pooling every other league. Now it judges a tightening on its own bets at weight n/(n+30) plus the other
   leagues at the rest (with no bets of its own it is the group exactly, as before), for the combo bar and for the Smart Buy bar. A
   borrowed tightening never goes past +1.5 for a combo bar (as before) or 2 levels for a Smart Buy bar. It goes through the same gate,
   so the group's evidence must clear the bootstrap and holdout. LOOSENING never borrows: the only borrowed loosening that exists is the
   old timed ease-back of a combo bar this logic itself borrowed, unchanged. Unreadable group data means no step.
3. **A tightening may step again after a day instead of a week.** For a setting whose last step was already judged, a candidate that
   TIGHTENS and passes the full gate (bootstrap low end above zero, the newest 30% agreeing, and the stepper's own evidence, which
   needs 20+ new results since the last step) may apply once the last step is a day old. Loosening still waits the week (14 days for the
   slow settings). A step whose last step is still being judged is never stacked on. The partner-setting rule, the loosening cap and
   all bounds are unchanged. A step that passed only on the closing-line early path (item 1) never gets the one-day cadence; it waits the usual week.
   Share: a share tightening was at most 15 points in a week; it is now at most 15 points per step and steps can come a day apart,
   so it can fall faster (it can only lower a league's share, never raise it).

## Not changed / tests

New and changed live code: `ap_gate`, `_fal_plan`, `_fal_apply`, new `_fal_shrunk`, CLV helpers, the Autopilot card's CLV line and a
weekly CLV log entry. Tests: `t_autopilot_clv`, `t_autopilot_thin`, `t_autopilot_fast`, `t_autopilot_loosen_pin` (loosening paths
identical with and without the new evidence), and `t_autopilot_share` (updated: a share tightening may now repeat after a day).

ROADMAP: none.
