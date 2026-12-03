# Hold-route win-chance bar (sbwin), self-adjusting

**Section:** Smart Buy / Autopilot (full auto). Skip-only: it can only leave a buy out, never add, resize or sell anything.

## What it does
Smart Buy lets a bet through on its "hold route" when its win chance is at least `SB_WIN_MIN` (40%). Autopilot now keeps
one extra bar per league on top of that, in five levels: level 0 is today's rule (40%), then 45%, 50%, 55% and 60%.
At level 1 and up, `fal_filter` leaves out any bet whose simulated route is "hold" and whose win chance is under the bar.
Sell-route bets, a bet with no readable win chance at a raised level (left out), and every other check are unchanged.

## When it moves
Same machinery as the other autopilot bars: the shared evidence gate (`ap_gate`: 70/30 split, bootstrap, minimum sample)
plus the forward paper confirmation from #850 (veto-only). One level a week, tightens fast and loosens slow, only back
toward level 0 when loosening (never below today's rule), waits its week next to the other two Smart Buy bars (`sbev`,
`skipfilter`), gives way to the brake (nothing loosens while it is cautious), and supports Pete's freeze, Undo and Reset.
Evidence is settled hold-route bets only, one row per bet (the last check before the game), what a $5 hold made after fees.
Which route counts: the evidence uses the route at the bet's last check before the game; the filter uses the route at buy time, so a
bet can be judged on a different route in each place.

## Safety
- Kill switch: `sbwin: false` in the saved full-auto file. Off means no step, no revert, and any saved level is ignored.
- Fails closed: thin, unreadable or error data means no step; a malformed saved value stops everything as for other records.
- `SB_WIN_MIN` is never changed, and the simulator and `exit_shadow` keep logging today's rule, so the evidence is not
  filtered by the bar it is judging.
- Bankroll, daily cap, loss limit and Pause are not touched.

## Also in this change
- The evidence reads one `exit_shadow` row per bet through the existing `_sb_results` logic (its last check before the game), so a bet
  checked many times is not counted many times. No new de-duplication was added.
- Small cleanups after review: the kill-switch note, the `wide=False` loader and the shared per-item simulation read in `fal_filter` are
  now pinned by tests, and a malformed saved sbwin value ignored while the switch is off is logged once. No behaviour change.
- Comment fix in `_chal_check`: "a settled-bet day rewritten in the last 2 days".

Tests: `tests/suite/t_autopilot_sbwin.py` (real fal_tick path, filter property test, kill switch, brake, freeze, undo).
