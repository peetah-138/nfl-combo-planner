# Release 167 nits: loss-cut evidence slots, single-world gate test, streak chip (issue #168)

**Section:** Selling (learned loss cut), Live page (Today strip streak chip)

- `_lcs_rows` (loss-cut state replay) now skips every row whose kind is not "single" BEFORE the one-per-game evidence
  dedupe, so a combo row (acted=0, a shadow cut) can never use up a game's evidence slot ahead of a single. Evidence
  bookkeeping only: no price, cap, veto or sell decision changed. Test: `t_loss_cut_state.py`.
- `t_auto_ride_replay_veto.py`: a single-only `run_gate` test (every bet filed as a single, veto rows recorded or not); the
  saved ride value is empty or one 0.05 step inside Balanced's fence.
- Streak chip (`watcher/spa/streak.js`, `today.css`): the chip now shrinks first and truncates with an ellipsis, then the
  profit figure, while "Today" and the arrow never shrink, so a 4-digit profit on a 360px phone stays on one line with no
  layout shift below. `plan` flags a streak that runs past the 60-day look-back as `capped` (its start day slides forward
  daily); `milestonePlan` then yields no keys, so a milestone key no longer re-fires every day past 60 days (every step
  up to 30 already fired on the way). Test: `t_streak.py`.
