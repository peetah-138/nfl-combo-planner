# combo_post: settle before the table exists (release 209 startup log burst)

After the 209 restart the console showed 12 identical `history: OperationalError: no such table: combo_post` lines in one second.
Cause: `cps_settle` (the shadow's outcome labeler, called from `live_view` for each already-finished combo) queued
`update combo_post ...` on the background writer, but only `cps_write` ever queued the create-table statements, and only when
the first live combo row was written. On the first run after the release (and on a fresh install / friend first run) the settle
calls for 12 old finished combos ran before any row, so each update hit a missing table. `store_x` swallows errors by design.

Impact: log noise only. The recorder is measure-only; no trade, sell, or money path touches it, and no trading data was lost
(only the outcome label for combos that had no shadow rows yet, which have nothing to label). Self-healed once the first row wrote.

Fix: new `cps_ensure()` queues the create-if-missing statements once per open history file; `cps_write` and `cps_settle` both call it,
so the create always precedes any statement that names `combo_post` in the writer queue. Test: `t_combo_post_shadow.py` section H.
