# Slate PR 4c: chance drift and fill slippage record (record only, no money movement)

**Section:** Weekly football slate

The roadmap's next slate step is "PR 4, live re-pricing and double down". Double down on slate pieces is already recorded by PR 4a and already held back by 4b; letting the slate itself re-price, resize or add to a held piece would be new money movement with no evidence behind it yet. Measure first: this PR only RECORDS how far each held slate piece has drifted from what the slate planned, so a later gated PR can judge whether slate-driven re-pricing would have helped.

- Each `slate_manage_shadow` row for a held slate piece now also carries `plan_q` (the win chance the slate planned the piece at), `plan_cost_c` (its planned fee-included price, cents), `drift_q` (live chance minus planned) and `slip_c` (FILL SLIPPAGE: the chooser row's `cost_c` is the entry cost basis of the holding, not a live quote, so this is entry price minus planned price in cents, the same for every row of one holding; a true live price drift is not recorded yet). Missing, junk or out-of-range numbers stay NULL, never a guess. Added to an older table with `_add_column`.
- Computed by the pure `slate_reprice_drift` inside the existing recorder (same kill switch `slate_manage`, same isolation: no database, network, sleep or new lock). No new setting.
- `tools/slate_manage_report.py` gains a "chance drift and fill slippage" section (averages and counts per league, plus the chooser's gain split by whether we paid above or below plan; exploratory, no verdict) and a `RESULT slate_reprice_counts` line. No dollars.
- Nothing that buys, sells, hedges, sizes, ranks or re-prices reads these columns (source-scan test).

Not done (deliberately): any slate-driven re-pricing, resizing or adding. That would need its own default-OFF switch, a gate on this record, and an Opus money review.

Tests: `t_slate_reprice_shadow.py`; `t_slate_manage_shadow.py` and `t_slate_manage_live.py` unchanged.
