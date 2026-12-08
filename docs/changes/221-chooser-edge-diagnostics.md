# Chooser edge diagnostics (issue #221)

**Section:** Selling (per-game chooser), Tools

Measure only. On the Air, `chooser_shadow` had rows (all not live: no real offer or hedge to compare with, or no score for a pick still to
play) while `chooser_edge` had none, and nothing said why. `_chooser_edge_rows` and `chooser_cycle_singles` skipped silently.

- **Skip counters.** `CH_SKIP` (memory only, never stored, never read by a decision) counts each skipped edge note by reason: `q_missing`,
  `price_missing`, `price_out_of_range`, `singles_stale` (the whole singles pass, once per pass), `self_sell_list`, `single_not_live_or_pre`.
  A leg still inside its ten-minute gap is normal and not counted. For combos the board price helper returns None for both missing and
  out-of-range, so those land under `price_missing`. `chooser_skip_stats()` returns a copy.
- **One console line an hour at most:** `chooser: edge notes skipped in the last hour: ...`, only when something was skipped.
- **`tools/chooser_report.py`:** a "why no edge rows" line when `chooser_edge` is empty, and a "shadow rows by reason x live" table.
- No change to any order, price, gate or setting. No new network call, table, or money movement.

Test: `t_chooser_edge_diag.py`.
