# Let it ride replay: account for the state-aware loss-cut veto

**Section:** Selling / Smart Sell / Let it ride (full auto adjusts Let it ride, `ride_auto`) and the state-aware loss cut (`loss_cut_state`)

Closes the gap noted in `ride-replay-tests.md` ("Not modeled"). The live veto (`lcs_review`, hooked in `auto_sell_now` and `smart_sell_singles`)
can turn a learned loss cut into a hold, but the replay that judges Let it ride (`_RidePasses` -> `_replay_real`) still cut at every moment
the loss-cut guards allowed. Where the veto would have held, the replayed outcome differed from what live would have done, so the ride
evidence could be mis-measured (a notch that "sells sooner" looked like it beat a cut that live would never have made).

## What changed

Only `_RidePasses._res` (the Let it ride gate's replay) changed. After `_cut_guard_ts` works out the moments the cut's guards held, a new
`_RidePasses._hold` removes the moments the veto would have held. `_replay_real`, `_knob_replay_at` (Smart Sell and every other knob's replay),
the shared gate (`ap_gate`, `knob_evidence`, the bootstrap, the weekly limit, how rows are counted) and `_ride_load` are untouched.

A cut moment is removed ONLY when all of these hold:

1. The kill switch `loss_cut_state` is on and this is not the Pi.
2. `lcs_acts(league)` is true right now: the league's own record has turned the veto on, it is not frozen, the full-auto brake is not
   cautious, the state file is readable. This is the same test the live hook uses, so the replay models the world live is in today.
3. A recorded shadow row (`loss_cut_state`, `guard='ok'`, `would_veto=1`) for this very bet (combo: its market; single: its pick) sits within
   `LCS["replay_win"]` (150 s) of that cut moment. The rows are the only record of the game state at the time (score margin, time left, the
   model's chance); the replay does not re-derive them.

Anything else leaves the cut moments exactly as they were: no table, no row, a row where the model would not veto or a guard held the cut
anyway, a row for another bet or too far in time, a league the veto is not on for, the kill switch off, a damaged file, the Pi, or any error
(`lcs_replay_rows` and `_hold` catch everything and return the original set). The result is always a subset of the original cut moments, so
the veto can only delay or avoid a sale in the replay, never add, move or hasten one. The shadow table is read-only here (never created).

## Known limits

- The shadow log writes one row per bet and reason per 6 hours, at the first cut candidate. That one row stands for the whole episode, so the
  replay holds every cut moment from 150 s before the row (`LCS["replay_win"]`) through the following moments of the same run (no break over
  `SL_GAP` between cut moments), up to 6 h (`LCS["gap"]`) after the row. A run that breaks starts a new, unrecorded dip: no veto for it.
  Holding only the first moments would have shown a short dip's benefit and hidden a long dip's cost (30 short-dip winners plus 30
  long-dip losers read +1.5 with the window only, against -24.7 with the whole episode and -181.0 with no veto, in the review's mixed world; the test reproduces the direction).
  The result is therefore not a lower bound in either direction: it is the veto as the shadow log recorded it.
- A bet the live veto held only partly (it let a later cut through) is still replayed as held for the whole run; the log has one row per
  episode, so that is the closest reading it allows.
- Rows exist only from when the shadow log started and only inside `LCS["days"]`; older bets replay exactly as before.
- The replay uses the veto's state now (switch, league on, freeze, brake), read on every replayed bet, so a flip takes effect at once even
  on the cached 25-minute look.
- A shadow row with an unusable time is skipped on its own; the rest still count.

## What can change live

Nothing is sold, bought or sized differently by this code. The only live effect is indirect: for leagues where the veto is on and shadow
rows exist, the Let it ride evidence (the replayed results the weekly gate reads) can differ, so the existing gate may take, or decline, one
0.05 step it would otherwise have judged differently. Every other limit is as before: one step a week per league, the slider's one-detent fence
(Cautious never above 1.0, Bold never below 1.0), brake and freeze rules, the paper check, Undo. With no shadow rows (or the kill switch
off) the replay is byte-identical to before.

## Tests

`tests/suite/t_auto_ride_replay_veto.py` (engine group, seeded worlds): a held cut changes the replayed outcome and flips the ride evidence;
identical results with the kill switch off, the league off, frozen, a cautious brake, a damaged file, the Pi, errors, would-not-veto rows,
guard-held rows, stale or distant rows, other bets or kinds, no table, and rows past the keep window; the held set is always a subset of the
original; `t_auto_ride_replay.py` (unchanged) still passes; the gate still takes 0.05 steps inside the Cautious and Bold fences with and
without the veto recorded; no dollars in the step log.
