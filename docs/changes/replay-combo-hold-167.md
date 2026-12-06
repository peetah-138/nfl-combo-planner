# Replay never holds a combo cut; review-finding fixes (issue #167)

**Section:** Selling (loss-cut veto and Let it ride replay); Live page (Today strip streak); Reliability

ROADMAP: none. Release 167 fold: add this to the Release 167 block in CLAUDE.md (this file is deleted when folded).

- **Combo cuts are never held in the Let it ride replay.** Live `lcs_review` blocks only `kind == "single"`, so a combo cut is
  never held live, but `_RidePasses._hold` still looked up `("combo", market)` shadow rows and removed combo cut moments, which
  skewed the evidence behind the automatic 0.05 ride step. `_hold` now returns `cut_at` untouched for a combo, so replay and live
  agree. Old combo shadow rows are simply ignored by the replay.
- **Old held-combo rows are no evidence for the veto gate.** `_lcs_rows` skips an `acted=1` row whose kind is not `single`.
- **Streak:** `Streak.now()` reads Results' day rows only when `S.res.day_today` equals today's date, so an app left open past
  midnight cannot carry yesterday's snapshot through a losing day. The Today button's spoken label now includes the streak
  words (`Streak.words`), and a `Streak.chip` error can no longer break the Today strip.
- **incentive_scan:** the API-supplied ticker is percent-escaped (`urllib.parse.quote(ticker, safe='')`) in the order book path.

Tests: `t_auto_ride_replay_veto.py` (a combo is never held; the held-cut cases run on singles), `t_loss_cut_state.py`
(held-combo row not counted), `t_streak.py` (stale snapshot), `t_incentive_scan.py` (ticker escaped), `test_streak_ui.py`.
