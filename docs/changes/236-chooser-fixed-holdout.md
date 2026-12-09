# Chooser gate: a fixed holdout

**Section:** The chooser (money gate)

The chooser's per-league evidence gate (`chooser_gate_rows`, read by `chooser_live_refresh` into `chooser_live_gate`, and by `slate_manage_gate_rows`) split its episodes into oldest 70% train and newest 30% holdout on a growing record that is re-read every 10 minutes. So today's holdout became tomorrow's train, and repeated looks could pass a league by chance. This change adds a FIXED holdout. It can only make the gate stricter.

- Assignment: `chooser_fixed_bucket(ticker)` = sha256 of a fixed salt plus the bet's id, mod 100. Buckets 0-29 are the holdout, 30-99 the train. It depends on the id alone, so it is the same on every run, process and machine and never moves when rows are added, pruned or re-ordered. A bet with no usable id (missing, empty, blank, not text) has no bucket: it is neither train nor holdout (counted as `fx_none`) and cannot pad either side.
- Verdict: the old rolling-window rule is kept exactly as it was and is still required (it can still return COLLECTING or FAILS exactly as before). Only when it would QUALIFY does the fixed rule run: 10+ fixed-train bets and 3+ fixed-holdout bets, fixed-train mean > 0, fixed-train t >= the action's bar (2; 3 for HEDGE and DOUBLE_DOWN), fixed-holdout mean > 0. Fixed holdout too small = COLLECTING (fail closed); fixed rule fails = FAILS. Everything else (20+ / 30+ episodes, 3+ days, bootstrap low end > 0, one episode per bet, action and skip filters) is unchanged. QUALIFIES under the new rule therefore implies QUALIFIES under the old.
- Live behaviour: unchanged in any league that does not qualify (it did not before and still does not). A league that qualified only because of how the rolling split fell, or whose bets in the fixed holdout lose or are too few, stops qualifying (SELL, CUT, HEDGE, DOUBLE_DOWN, and the slate shadow gate). No league can newly qualify.
- Visibility: `chooser_live_refresh` keeps `fx_train_n`, `fx_hold_n` and `fx_hold_mean` beside each verdict; `chooser_tick` writes an hourly `chooser_gate:` console line (per league and action: verdict, episodes, fixed train and holdout counts, holdout mean cents per contract; counts and cents only). `tools/chooser_report.py` has the twin gate and prints a "fixed holdout" line (counts and cents, no balances).
- Tests: `t_chooser_fixed_holdout.py` (stable assignment across reruns, order, new and pruned rows; no leakage; never looser over 300 random records and the report twin; fail closed; rows missing an id; refresh and console line; mutants).

ROADMAP: none
