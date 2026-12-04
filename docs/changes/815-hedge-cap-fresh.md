# Hedge cap: lowering it now takes effect right away, even while a raise is active

**Issue:** #815

The system can raise Pete's hedge cap a step at a time when the evidence is good. That raise used to be saved as a flat
number, and the cap in force was the larger of Pete's own setting and that number. So if Pete lowered his cap while a raise
was in place, the lower setting did nothing: the old, higher raise kept the cap where it was.

**What changed.**
- A raise is now remembered as "Pete's setting when it was made, plus a step". The cap in force is worked out each time a
  hedge is considered, from Pete's setting as it is right now. Lower the setting and the raise comes down with it.
- If Pete changes his own hedge cap while the weekly run is still judging, the run drops that raise instead of saving it,
  because it was sized from the old setting. The move log shows it as blocked, and the next run tries again.
- A raise with no record of what it was raised from (one saved before this change) is ignored, so the cap falls back to
  Pete's own setting. That is the cautious direction; a fresh raise can be earned again.

- A hedge cap of zero (or less) means hedging is off: no raise applies and the cap stays zero.

**Known, bounded quirk.** If Pete changes his own cap while a run is judging, that week's raise is simply dropped and judged again next run; it never raises the cap above what his setting plus one step allows.

**What did not change.** The evidence bar, the step size, the ceiling, the honest-hedge check, the brake giving a raise
back, Pause and the other save-time checks. Pete's own value is still never clamped or raised by this.

**Tests.** `t_knob_cap_wiring.py` (cases 815a to 815o: lowering takes effect at once, an unchanged cap still gets its raise,
a cap lowered to zero, no raise active, unreadable records, the brake, the ceiling, and a change made mid-run); the older cap
tests now record what each raise was made from.
