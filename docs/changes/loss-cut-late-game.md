# Loss-cut veto stands down late in the game

**Section:** Selling / the state-aware loss cut (`loss_cut_state`)

## Why

The state-aware loss-cut veto can hold back a loss cut when the engine's live model says a comeback is still realistic. It had no
time limit, so in principle it could keep holding a losing bet right up to the final whistle, when a comeback is no longer a
reasonable expectation and the model's estimate is least trustworthy.

## What changed

Once about 90% of the game has been played, the veto stops holding cuts back and the normal loss cut proceeds. The share is a
named setting, `late_elapsed`, in the loss-cut state config (`LCS`), set to 0.90. The cutoff is inclusive: exactly 90% played counts
as late.

- It uses the game clock the veto already collects (the share of the game left, from the same live score the veto already reads).
  Every sport shares that one number, including soccer's counting-up clock. Overtime counts as late.
- Any trouble leg being late is enough: a combo with one leg in the final stretch is no longer held back.
- If the clock is missing or unreadable, the veto does not hold (it already failed open when the clock was missing; this keeps it
  that way for odd values too).
- The Let it ride replay follows the same rule: a replayed cut moment that is late (by the recorded score line; an unreadable clock
  counts as late) is never held, so it stays a cut, as it does live.
- History matches: shadow rows recorded with 10% or less of the game left, or with no clock recorded (an unknown clock counts as
  late), are not read by the replay or by the weekly evidence check. New rows for late spots are recorded as "would not hold".
- The weekly evidence check scores "holding" the way the live rule would have played it. Each row where the bet was really cut is
  re-scored from the bet's own recorded prices after the row: the first moment the weak leg reaches 90% played with the bet still
  under the cut line, "held" is the after-fee sale value at that moment (a combo's real recorded offer, a single's recorded bid less
  its fee), not the final result. If the bet recovered, or the game ended, before that point, "held" is how it ended. A row with no
  recorded prices after it, no readable clock, or no recorded sale value at the late moment is left out of the evidence, never
  scored on how the bet ended. So a bet still trailing at 90% that went on to win no longer counts as a win for holding.
- Limit: older combo rows store only the weakest leg's clock, so the late check on history reads that one leg. Those rows age out
  of the shadow log after 120 days.

## Safety

This can only remove a hold. It never adds a sell, an order or a buy, never changes when the normal loss cut decides, and never
touches any guard. At worst a cut that would have been held goes ahead as it would have without the veto.

## Tests

`tests/suite/t_loss_cut_late_game.py`: before the cutoff holds, after it does not, the exact boundary, missing and unreadable clocks,
each sport's clock (including overtime), the setting being the real knob, and the whole review path end to end. The replay and
evidence tests are in `t_auto_ride_replay_veto.py` (late moments stay cuts, every trouble leg is checked, a missing leg or clock) and
`t_loss_cut_state.py` (late-sale rescoring, recovered bets, rows with no prices excluded, unknown clock excluded).
