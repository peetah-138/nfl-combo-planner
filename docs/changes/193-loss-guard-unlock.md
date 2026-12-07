# Loss guards loosen on evidence (issue #193)

**Section:** Selling (loss cut), the self-tuning knob stepper

Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it", and the half-game wait is a
hard limit that should not exist. Until now loosening the five loss guards (`sl_prog`, `sl_drop`, `sl_checks`, `sl_span`, `sl_gap`)
was locked unless Pete hand-set `lg265_loosen_ok`, and `MORE_PROG_MIN` was a second fixed 50% floor for singles.

**What changed.**
- A loss guard may loosen one small step on its own when the existing judge on NEW settled results clears the shared evidence bar
  (oldest 70% pick, newest 30% agree, net of fees, bootstrap low end above 0, min sample). Pacing is by fresh results, not calendar.
  Held by the brake, a Freeze or Pause, an Undo hold, an unreadable control or saved-numbers file, or Pete's force-off. Tightening is
  never gated. `lg265_loosen_ok` is now a force-off: `false` (or a damaged or non-boolean value) never loosens; missing or `true` lets the evidence decide.
- Hard outer floors, never crossed: `sl_prog` 35%, `sl_drop` 10 points, `sl_checks` 3, `sl_span` 180 to 600 seconds, `sl_gap` 120 seconds.
  `sl_feed_age` and the fresh-score, in-play, two-sided-book and halftime-break safety floors are never loosened.
- `sl_prog` under its 50% start also needs the `early_cut_shadow` verdict QUALIFIES (new `ecg_gate`, ported from
  `tools/early_cut_report.py`, held in line by a parity test). COLLECTING, FAILS, unreadable or no verdict fails closed at 50%.
- `MORE_PROG_MIN` follows the learned `sl_prog` through `more_prog_floor()`: 35% only while the early-cut verdict QUALIFIES (fresh, in
  memory), otherwise 50%. The sell path never reads the database.
- Plain log wording: "the loss cut can now act earlier: 45% of the game instead of 50%". Undo, Freeze, Back-to-start and Drift cover the steps.
  The "What full auto is doing" view and the Full auto tab show a Loss guards row: whether it may loosen, why not, the early-cut check, and the leagues that moved.

**Not changed.** The brake, `sl_feed_age`, the judge itself, Pause, caps, the other knobs. No new automatic money path beyond the existing
self-tuning stepper. Open PR #986 touches nearby loss-cut-shadow code; this change avoids its functions and should rebase cleanly.

Tests: new `t_lossguard_unlock193.py`; `t_lossguard265.py` section 6b updated. No version bump.

ROADMAP: none
