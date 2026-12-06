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
- History matches: shadow rows recorded with 10% or less of the game left are no longer read by the replay or by the weekly evidence
  check. New rows for late spots are recorded as "would not hold".

**Known approximation:** a shadow row is written once per bet at the first cut candidate. For a cut the app really made
(not held), the weekly evidence check scores "holding" as holding all the way to the final result. Live would now cut once the game
turns late, so for a bet that was held through the late stretch this slightly overstates what holding would have paid. The evidence
check is therefore a little generous to the veto for such bets; it is not exactly in step with the late-game rule.

## Safety

This can only remove a hold. It never adds a sell, an order or a buy, never changes when the normal loss cut decides, and never
touches any guard. At worst a cut that would have been held goes ahead as it would have without the veto.

## Tests

`tests/suite/t_loss_cut_late_game.py`: before the cutoff holds, after it does not, the exact boundary, missing and unreadable clocks,
each sport's clock (including overtime), the setting being the real knob, and the whole review path end to end.
