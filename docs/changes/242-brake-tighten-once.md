# Full auto's soft brake tightens once per episode, not once per look

**Section:** Autopilot (bet size and cap use) and the Full auto card

Pete's complaint: full auto "pumps the brakes really quickly" (the spend dial fell from 95% to 65% in days, three steps in 6.5 hours).

- **Cause.** While the soft brake sat at any level, the quiet record stamped "the brake was up just now" on every pass, and a bet-size or
  cap-use look read any stamp newer than the setting's last step as "the brake stepped in this week". So every look after a step saw a newer
  stamp and stepped 5 points again, with no new settled bets, and a tightening is exempt from the pace and the daily step cap.
- **Fix (tightening only; spends more than before, never less than the brake's own cuts).** A separate episode stamp (`lessons.cq.ep`) is written
  only when a cautious episode begins or the level gets deeper (the hard brake counts as the deepest), never on every pass. The brake tightens a
  setting at most once per episode stamp, and a setting that stepped less than 24 hours ago, or (inside the brake week) has fewer than a pace
  of new settled bets since (`ap_pace_n`), waits, unless the level went deeper (new evidence). New losses still tighten through the existing
  losing-month rule. An older save with no stamp yet behaves as before until the next pass writes one; an episode already running is adopted at
  its own start, not as fresh evidence.
- **Unchanged.** Loosening rules, the soft brake's own trigger and recovery, the `quiet` record (still uses the every-pass stamp), the floors
  (50% cap use, 25% brake), Pete's outer limits, Pause, the daily cap, fail-closed reads. Full auto is never switched off.
- **Card.** The Full auto card shows one line when spending is cut, from the same three numbers the effective cap multiplies: for example
  "Spending at 26% of your cap because: loss streak brake (50%) x autopilot (65%) x bet size (81%)". Percentages only.
- **Tests.** `t_autopilot_stake.py` section 12 and 13: the repro (8 looks under a held brake: one step each, was a staircase to the floors),
  stamp rules, the 24 hour and new-bets gates with mutants, deeper level and new losses still tighten, the spend line.
