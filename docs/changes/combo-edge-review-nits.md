# Combo edge review nits (follow-up to #1370 and the 210 pool panel reviews)

**Section:** Full auto and autopilot (docs/claude/full-auto-and-autopilot.md), the combo edge evidence reader.

- **One money-path tweak:** `rs_cal_rows` now counts a game's candidates AFTER the longshot-floor filter when it weights each row (1 / candidates of that game). Before, a game's cheap longshots under the floor still diluted the weight of its kept candidates. The bar still never asks for more than 1.12 of fair (`pct_cap`); the tests that prove it are unchanged and pass.
- Tests (`t_combo_edge.py`): `ce_read` calibration ignores sub-floor and repeated candidates and down-weights a game's crowd (mutants M34, M35, M37); with no evidence the allowance is `a_prior` (I18b).
- Docs: `docs/claude/hedge-and-measurement.md` and the `rank_shadow` setting comment now say `rs_cal_rows` feeds the combo edge, and that turning `rank_shadow` off lets calibration and the allowance decay to their priors.
- Tiny: `PP_REMOTE_REPO` is ASCII-only (`re.ASCII`); the pool panel uses `...` everywhere (one `…` removed); Settings says "this Mac".
- Known, not changed: the allowance's shadow rows pass `(ts, w, net * w)` but `ce_allowance` divides the weight back out, so the game weight has no effect on the allowance (only on calibration). Changing that is a money decision, left for a design pass.

ROADMAP: none
