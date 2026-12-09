# Slate manage shadow (slate PR 4a, record only)

**Section:** Weekly slate / The chooser

Measure first: before any slate-aware selling, the planner now records how the per-combo chooser (`combo_decide`) would manage each held slate piece, and scores that against simply holding. Nothing here buys, sells, hedges or changes any number.

- Recorder: `slate_manage_note`, called from `_chooser_put` after the chooser's own lock is released and inside its own try/except. For a normal (not forced) chooser row on a ticker that is a bought piece in the slate allocator's buffer (`SALLOC["buf"]`), it queues a copy with the slate's view (week, league, key, bet type, rank, share, games, covered, picks) in `SM_BUF`. The allocator lock is taken non-blocking (busy means skip). No database, network or sleep in that path, and no new Kalshi requests.
- Table `slate_manage_shadow` (created on demand, nullable columns, older tables get later columns through `_add_column`). Written by `slate_manage_flush` (called from `chooser_flush`, isolated), pruned by age and a row cap.
- Scoring: `slate_manage_resolve` (from `chooser_tick`, isolated) joins to the already-scored `chooser_shadow` row: gain = the chooser's action value minus holding; double down uses its own gain. No market results are fetched.
- Gate: `slate_manage_gate_rows` wraps the existing `chooser_gate_rows` with the same bars (one episode per ticker, 70/30 split, bootstrap; hedge and double down use the strict t bar and 30 episodes; 3+ days; full-slate/frozen skip set required, in-play rows only). No looser path; a missing skip set means COLLECTING.
- Console: an hourly counts-only `slate_manage_gate:` line (no dollars or balances).
- Report: `tools/slate_manage_report.py [--db FILE]` (read-only) prints by league and action, per game, and `RESULT slate_manage_counts / slate_manage_gain / slate_manage_verdict` lines.
- Switch: `slate_manage` (default on, shared key, needs `chooser_shadow`). Off writes nothing.
- Isolation: no money code reads the table (source-scan test); a failing recorder never changes `_chooser_put`, `chooser_flush` or a chooser row.
- Tests: `t_slate_manage_shadow.py` (with mutants for the recorder's exception isolation and for a money path reading the table); `t_knobs.py` allowlists `KNOB_EVIDENCE_STRICT` for the gate.

ROADMAP: adds "Slate-aware managing (PR 4b): waits on slate_manage_gate qualifying for a league and action"
