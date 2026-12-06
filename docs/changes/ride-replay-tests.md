# Let it ride: real replay tests and the review nits (issue #927)

**Section:** Selling / Smart Sell / Let it ride (full auto adjusts Let it ride, `ride_auto`)

Follow-up to the Release 165 review of the full-auto Let it ride work. No selling behavior changes: the one code change is a read
cache, and it returns the same numbers as before.

- **N1, real replay test.** `tests/suite/t_auto_ride_replay.py` (engine group) seeds settled combos, their recorded prices and the
  real Kalshi offers into the history database and runs the real `_ride_load` -> `_RidePasses` -> `_replay_real` -> shared gate.
  `t_auto_ride.py` keeps its fakes for the plumbing. It proves: the loader reads the seeded bets; one notch that sells sooner
  helps the bets it moves and hurts none, and one that sells later gives up sales; the gate takes exactly one 0.05 notch, nothing
  more on a second look the same week, then one notch every other look (the look between judges the last step) and stops AT the
  one-detent fence even though the evidence still wants more (checked with a positive control); a Cautious slider never saves a
  value above 1.0 and a Bold one never below 1.0; a win world loosens a Balanced slider by one notch; the kill switch, Smart sell
  off and Ride it out make the real loader read nothing, take no step and leave the slider alone as the live setting. The step log
  carries no dollars.
- **Not modeled (now modeled, see `ride-replay-veto.md`):** the state-aware loss-cut veto was not part of this replay. The issue does not ask for it, and it can only hold a
  cut back, so leaving it out cannot make a step look better than it is.
- **N2, cache key.** `_ride_stored` is still cached for 30 seconds on the slider, Smart sell and the kill switch. A save made in
  this process drops it at once; a brake tripped or a step saved by another process (the Pi watcher, a second window) reaches
  this one after at most 30 seconds. This is documented in the docstring and accepted: a brake only makes a value tighter or
  parks it, never opens the fence, and 30 seconds is tiny next to a one-notch-a-week cadence.
- **N3, Pi without the full-auto file.** A Pi watcher that has no full-auto file sells at the plain slider while the Mac applies
  the multiplier, so the two can sit one notch apart at most, always inside the fence. Benign and documented in `ride_lam`.
- **N4, hot-path cost.** When a league's multiplier is not 1.0, `ride_mult` used to call `smart_params` and two knob reads on
  every bet evaluation. The league's risk weight is now cached per (league, single) next to the stored values and dropped with
  them (a fresh read, a save here, or `ride_cache_clear`). The fence is still applied on every read. Tests count the calls over
  hundreds of evaluations and check that a value saved past the fence still reads the fence.
- **N5, kill-switch wording.** The Let it ride full-auto toggle text in the phone settings now says turning it off only sets the
  saved adjustments aside, and turning it on again brings them back (still inside one step of the slider) unless Undo was pressed
  first.
