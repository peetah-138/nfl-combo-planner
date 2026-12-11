# Double-down split accounting (record only, no money movement)

**Section:** Per-combo action chooser

A double down buys more contracts of the SAME market, so Kalshi's ledger holds one row for the original order and the add-on. The per-bet records could not split it and fell back to held-to-the-end profit and loss. This PR RECORDS each order's own result so a later gated PR can judge the add-on on its own. It changes what gets reported, not what gets bought or sold.

- `_panel_split_pl` (called from `panel_settle`, real mode only, once per item) writes `pl_split`, `split_role` (`original` or `addon`) and `split_src` (`ledger_pro_rata`) on a doubled position's two panel items. The finished ledger row's payout is shared by each order's contracts (`pays`) and its cost by each order's stake, so the two figures add up to the row's real profit. A whole-position sale is split the same way (one average price assumed).
- Fails closed: not exactly one original and one add-on, an unfinished or non-matching ledger row (another buy shares it), junk or non-finite numbers, or any error all write nothing and the item keeps its old numbers.
- `pl`, `pl_real`, `pl_src`, `panel_pl`, `panel_record`, Full auto's limits and brake, the paper gate, the chooser's double-down gate and every evidence report are untouched (source-scan test). No new setting, order, size or price.
- `tools/dd_split_report.py` (read-only history, no network): orders, wins and return on stake in percent per role, plus a `RESULT dd_split_counts` line. No dollars.

Not done (deliberately): making `panel_pl`, the loss limit, or the chooser's double-down gate read the split. That would change live behaviour and needs its own default-OFF switch, the evidence from this record and an Opus money review.

Tests: `t_dd_split_accounting.py`.
