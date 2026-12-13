# Mechanical cleanup after #1213, #1194, #1197, #1196, #1168 (issue #1225)

**Problem.** A batch of small follow-ups: the trade ticker made extra history reads outside the history lock and dropped read
errors silently; the lock-free fallback write of the unsure-order ledger could lose its own entry to another process; resting
sell evidence skipped canceled rows with an empty or NULL order id (`NULL NOT IN (...)` is never true), so quiet expiries were
undercounted; the evidence-pacing `seen`/`cum` counters were updated with no lock; some pooled-gate tests only scanned source text.

**Fix.** `trade_ticker`: all history reads under one `_SLOCK` hold, failures go to `klive_log_once`. `mark_unsure_key`: the
lock-free fallback writes, reads back, retries up to 3 times, and raises (entry kept in memory, as for any failed write) if it
keeps being overwritten. `rts_evidence`: a canceled row with no order id is its own quiet expiry. `EPC_LOCK` (re-entrant) around
`sb_epc_counts`, `sb_epc_cum` and `epc_gate`. `live_confirm`: docstring only.

**Money paths.** No gate loosened. The `rts_evidence` change can only ADD losses, so resting-sell sizing gets tighter, never
looser. The ledger change is fail-closed (an entry that cannot be confirmed stays blocking in memory). The EPC lock only
serialises existing reads and writes; lock order is `EPC_LOCK` then `_SLOCK`. Not shipped: stake in the sell log line (ambiguous).

**Tests.** `t_ticker_escape.py` (node, real `esc`/`tkrRow`), `t_trade_ticker.py` (lock held, failures logged),
`t_ltt_sizing.py` (ledger read-back and retry, NULL/empty coid evidence), `t_evidence_pacing.py` (threads), `t_pooled_gate.py`
(section H: floor_from=0.5, dd_min edge, explore row). G8 (`chooser_dd_act`) stays a source scan.
