# 244: graduated chooser, lower-variance scoring and a pooled posterior (RECORD / MEASURE ONLY)

Nothing live changes. No sell, cut, hedge, buy or size decision reads anything added here, and `chooser_live_gate` is untouched.

## What was added

1. Lower-variance scoring, recorded only. `chooser_resolve` now also saves `late_c` (the combo's late-game value, from `_lcs_held_late_combo`) and `gain_late_c` (the chooser-minus-rules gain with HOLD valued at that late value) beside the old 0/1 settlement gain. `gain_late_c` also removes the acted-row bias: for a bet the chooser really sold, the rules side is a later rule sale of the same bet when there was one, not "held". `gain_c` is deliberately unchanged because the live gates read it. Two new columns, added with the idempotent `_add_column` guard.
2. `chooser_posterior(rows, action)`: a pure function next to the gate. Normal-normal model in cents per contract after fees, prior 0 +/- 10c (the old rule as baseline, never centred on the edge), pooled mean plus league offsets shrunk with tau 5c, a league's own data used only when its offset is more than 2 sd from the pool, same-day bets of a league clustered (`chooser_day_key`) with a variance inflation, unacted rows lowered by the fill gap measured on acted rows. Returns P(action beats HOLD), mean, sd and n.
3. An hourly console line (`chooser_post: ...`) from `chooser_tick`: counts, cents and probabilities only.
4. `tools/chooser_pooled_report.py` (read-only): pooled vs per-league counts and shrunk estimates, and a per-action outcome breakdown for acted and counterfactual rows: locked a profit, shrank a loss, sold into a win (upside given up), cut a position that then won, held into a loss a sale would have reduced; each with counts and cents, plus log growth (mean of log(1 + return on the stake)) and the worst loss beside the mean. Counts and cents only.

## Proof

`t_chooser_graduated.py` and additions to `t_chooser_shadow.py`: posterior maths, source scan that the live gate and every sale path never mention the posterior, console line, report, and mutants (late value omitted, no clustering, prior centred on the edge, fill gap ignored, acted-row bias, classifier mutants).
