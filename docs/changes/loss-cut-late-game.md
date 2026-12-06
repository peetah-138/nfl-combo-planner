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
- The recorded shadow rows now show a late spot as "would not hold", so the Let it ride replay and the weekly evidence check stay in
  step with what the live veto does.

## Safety

This can only remove a hold. It never adds a sell, an order or a buy, never changes when the normal loss cut decides, and never
touches any guard. At worst a cut that would have been held goes ahead as it would have without the veto.

## Tests

`tests/suite/t_loss_cut_late_game.py`: before the cutoff holds, after it does not, the exact boundary, missing and unreadable clocks,
each sport's clock (including overtime), the setting being the real knob, and the whole review path end to end.
