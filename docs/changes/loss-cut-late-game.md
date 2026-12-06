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
- The weekly evidence check scores "holding" the way the live rule would have played it, for cuts the app really made (not held):
  - **Singles** are re-scored from the single's own recorded price path, which keeps recording after the sale. From the row's
    time, the first moment the game is 90% played with the pick still under the cut line, "held" is the after-fee sale value there
    (the latest recorded bid within the sell-age window, less the fee). A later dip after the late mark counts too. If the pick
    stayed above the line when the game was late, or was already decided before the late stretch, "held" is how it ended. A
    single with no recorded prices after the row, no readable clock, no recorded bid at the late moment, or a no-side pick is
    left out of the evidence, never scored on how it ended.
  - **Combos** that were cut are not counted at all. A combo's prices and offers are recorded only while it is held, so after the
    sale there is nothing to judge the late stretch by, and scoring it on the final result would favour switching the veto on. So
    the veto will not switch on for combos from this evidence for now (the status quo, which is the safe side). To keep that true in the live code, a combo cut is never held by the veto even when the league's switch is on from singles' evidence; only singles are held.
- Limits: the shadow log records one leg per row (the weakest leg; for a single, the pick itself) and its clock, for every row, not
  only older ones. The live rule stands down when ANY trouble leg is late, but a combo is not rescored at all, so this does not
  matter for the evidence. The shadow rows themselves age out after 120 days, but a single's price history is kept only about 30 days (the price record's own limit and row cap), so the singles evidence window is about 30 days, not 120.

## Safety

This can only remove a hold. It never adds a sell, an order or a buy, never changes when the normal loss cut decides, and never
touches any guard. At worst a cut that would have been held goes ahead as it would have without the veto.

## Tests

`tests/suite/t_loss_cut_late_game.py`: before the cutoff holds, after it does not, the exact boundary, missing and unreadable clocks,
each sport's clock (including overtime), the setting being the real knob, and the whole review path end to end. The replay and
evidence tests are in `t_auto_ride_replay_veto.py` (late moments stay cuts, every trouble leg is checked, a missing leg or clock) and
`t_loss_cut_state.py` (single late-sale rescoring and its fee and sell-age window, recovered and later-dip bets, combos and no-side
singles excluded, rows with no prices or no clock excluded).
