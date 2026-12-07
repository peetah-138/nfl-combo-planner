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
  The force-off survives `_knob_save` rewriting a damaged file: the damaged copy is kept as `.damaged.<timestamp>` (a second damage never overwrites the first; the status view says so) and the marker is written `false`,
  so loosening stays off until Pete turns it back on (the save itself is not refused, because the brake and Undo use it too).
- A loosening is a trial. It is marked kept only after 10 fresh settled bets the looser setting actually CHANGED (`LGU_KEEP_N`; bets it never touched are no evidence, so with none it stays pending and blocks further loosening), and goes back to the old value on its own if
  going back would have gained on those bets. Only one loosening is being watched per league at a time, across all five guards.
- The older smart-table fallback in `stoploss_params` takes the same per-league `more_prog_floor` (a saved clock under 50% counts only with the league's early-cut record).
- Hard outer floors, never crossed: `sl_prog` 35%, `sl_drop` 10 points, `sl_checks` 3, `sl_span` 180 to 600 seconds, `sl_gap` 120 seconds.
  `sl_feed_age` and the fresh-score, in-play, two-sided-book and halftime-break safety floors are never loosened.
  `sl_checks`, `sl_span` and `sl_gap` start AT their bound (3, 180 s, 300 s), so they cannot loosen past their start; the only loosening
  they ever make is back toward the start from a tightened value (4 to 3, 210 to 180 s, 270 to 300 s). The tests pin that.
- `sl_prog` under its 50% start is decided per league. `ecg_gate` (ported from `tools/early_cut_report.py`, held in line by a parity test
  that also pins the constants) replays each league's own `early_cut_shadow` rows inside the played window [proposed clock, 50%), one result per real
  game and side (the date-and-teams part of the ticker, so a winner, spread and total market of one game count once), compares the cut with the
  LATER cut at 50% (the latest later row of that pick where the rule still says cut), else holding to the end. The floor steps down 45, 40, 35 only
  while each wider window also qualifies. A loosening step additionally needs the STRICT per-group gate (`ecg_unlock_gate`: 30 would-cut
  results since that league's last step, t of 3, bootstrap 2.5th percentile). COLLECTING, FAILS, unreadable or no verdict fails closed at 50%.
- The sell path trusts a saved `sl_prog` under 50% only while the league's fresh in-memory verdict backs it: `stoploss_params` uses
  `max(saved, more_prog_floor(now, league))` (memory only, no database read; a verdict older than 6 hours counts for nothing). Below 50%
  BOTH `stop_loss_leg` and singles B also need the live model condition (`early_cut_live`: a modelled win pick with a fresh two-sided book
  where the shared `early_cut_cond` rule says cut). Singles B keeps `max(learned, 0.50)` unless that league's fixed gate AND the live
  condition hold, and it clamps `sl_drop` to the 20-point start like the cut does. `MORE_PROG_MIN` is gone (it was dead code).
- Plain log wording: "the loss cut can now act earlier: 45% of the game instead of 50%". Undo, Freeze, Back-to-start and Drift cover the steps.
  The "What full auto is doing" view and the Full auto tab show a Loss guards row: whether it may loosen, why not, the early-cut check (only
  from a fresh verdict, never one older than 6 hours), and the leagues that moved.

**Known limits.** The later-cut comparison uses the latest recorded later row of the same pick (no row exists at exactly 50%); no later row means
holding to the end. The combo (smart-table) branch of `stoploss_params` is not model-gated, as before. The `tools/early_cut_report.py` per-league
section mirrors the engine's gate but not the strict one.

**Not changed.** The brake, `sl_feed_age`, the judge itself, Pause, caps, the other knobs. No new automatic money path beyond the existing
self-tuning stepper. Open PR #986 touches nearby loss-cut-shadow code; this change avoids its functions and should rebase cleanly.

Tests: new `t_lossguard_unlock193.py` (real tests for the per-league gate, parity and pinned constants, the memory-only clamp, the save-time
recheck, the `_knob_save` marker, the trial and revert, the non-vacuous bounds, the live rule in `stop_loss_leg` and singles B at 45% played);
`t_lossguard265.py` and `t_knobpr567.py` updated. No version bump.

ROADMAP: none
