# Follow-ups to the auto-size / league-exclusion money-gate work (issue #197)

**Section:** Full auto learning (autopilot)

Small follow-ups from the reviews of #994. Every change here only makes things MORE careful, faster or clearer. Nothing new moves money
by itself. Bankroll, daily cap, loss limit, streak limit, max open bets, Pause and the master switch still bind, and anything unreadable
fails closed.

**What changed.**
- **A loss-guard trial with a start time far in the future reads as unreadable.** `_lgu_trial_state` used to treat a start more than a
  day ahead as "open", so a corrupt value blocked autopilot's loosening with no end and no explanation. It now returns `'bad'`: it still
  blocks (fails closed) but the card shows the "loss guards' saved numbers can't be read" note. A start up to a day ahead (a small clock
  difference) is still an ordinary open trial.
- **The Kelly re-measure is done about once a minute, not on every ask.** `ap_stake_mult` is asked several times a minute and, above Pete's
  size, the re-measure scans the panel table under the odds lock and `_FA_LOCK`. `_stake_kelly_cap_cached` keeps the answer for
  `STAKE_CAP_TTL` (60 seconds) on the live clock only, keyed on the saved Kelly numbers, the multiple, Pete's saved bankroll and how many
  bet sizes are recorded, so a change of any of those is never served stale. The memory is also emptied on every panel write (`panel_tx`,
  the one place a bet is bought, changed or settled), so a bet settling is seen by the very next ask, not a minute later. A call given a time
  always measures. The only difference from measuring every time is the minute passing by itself.
- **The re-measure looks at the recent bets too.** It is now taken on the whole window and again on only the bets after the saved
  numbers' time (the last 14 days when that time can't be read), and the LOWER of the two counts. A strong old record can't hide a bad
  recent one. Still between Pete's size and the multiple the gate wrote; it can only come down, never go up.
  The recent measure needs at least 10 recent bets with a win and a loss among them; with fewer (for example a quiet off-season fortnight
  with an unreadable saved time), or an all-win run, it can't be made and the answer is Pete's start size, the cautious side.
- **A fading-edge mark can't turn a loosening into a week-long watch.** In `_fal_plan` the old week-long watch for a "decay" step now
  applies only when the step is a tightening, and a decay mark is only ever written on a tightening.

**Already covered, skipped.** The brake-after-put-back check for `excl` and `pbudget` (`AP_NEEDS_QUIET`) already has end-to-end tests of the
put-back reverting on the brake (`t_auto_mix_followups.py`, section 27, look and write).

**Tests.** `tests/suite/t_followups_197.py` (new) and one changed line in `t_auto_mix_followups.py` (a far-future trial start is now
unreadable; its Kelly helper clears the one-minute memory between checks).
