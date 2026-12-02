# Blocked hedge cap raises are logged; wiring tests for the put closure (issues #816, #817)

**Section:** Selling (self-tuning limits, the hedge cap raise)

Logging and tests only. `_knob_cap_put_blocked` and every gate are unchanged: a raise blocked at save time (#796) is still
not saved and still gets the plain-English "hedge cap was left as it was" note. New (#816): the raise's `knob_shadow` row is
no longer dropped; it is kept with status `blocked` and a why starting "not saved: a setting or the brake changed mid-run",
so the knob move log shows that a raise was attempted and blocked. The `stepped` row and the "changed everyone" note are
still removed. Nothing reads `blocked` rows to decide anything.

Tests (`t_knob_cap_wiring.py`, #817): through `knob_tune` itself, a raise blocked by the brake going cautious mid-run leaves
the system cap unwritten, gives no "changed" note and no `stepped` row, and writes one `blocked` row; an all-clear run saves
and logs `stepped`; an expired league brake does not block a raise; a live brake means no raise is judged.
