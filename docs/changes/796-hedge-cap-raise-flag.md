# Hedge cap raise: re-check the controls when the run saves (issue #796)

**Section:** Selling (self-tuning, `HEDGE_RAISE_LIVE`)

The weekly self-tuning run decided whether to judge a hedge-cap raise from a flag read once at the start of the run
(`cautious`). Smart sell's numbers were already re-checked when the run saved; the hedge cap was not, so a brake or a pause
that landed while the run was judging could still let a raise through. That was the unintended part. The start-of-run flag
itself is intended (a raise loosens, so it waits while the brake is cautious) and is unchanged.

- New `_knob_cap_put_blocked`: at save time a live ("stepped") raise is dropped if the brake is now cautious, any league is
  braked, Autopilot is off, the cap's setting (or all of smart sell's numbers) is paused, or the controls cannot be read.
  Fails closed. A watch-only "would step" note is never blocked.
- When a raise is dropped nothing is saved, and it is left out of the run's report and the move log; the run says the cap was
  left as it was and judges again next time.
- Unchanged: the shared evidence gate, the $10 step, the $150 ceiling, never lowering Pete's own value, the honest-hedge
  check, the brake, Pause. No new automatic money movement; this only adds ways for a raise to be refused.

Tests: `t_salebar_hedge_live.py` (checks 13 to 13k).
