# Refused-offer tolerance, Stage 1 follow-ups (issue #179, after #1063)

**Section:** Selling (next to `237-refused-tol-shadow.md`)

Record and report only; nothing reads it live and no sale changes. Fixes from the Opus review of #1063.

- **Loosening-grade gate (`refused_tol_gate_rows`)**: a tolerance is a loosening step, so it is held to ECG's and the knob loss guards'
  bar, not the plain one: at least `RFO["tol_min_n"]` = 30 scored rows (= `ECG["strict_min_n"]`) AND the seeded bootstrap lower bound
  (`_guard_bootstrap`) above 0, on top of the strict se 3.0 gate. Three tolerances are looked at per league, so the bootstrap is read at
  `GUARD_BOOT["pct"] / 3`. Each row carries `boot_low` (None when unreadable, never QUALIFIES). Fail closed.
- **`refused_tol_pick` (pure)**: per group, the SMALLEST tolerance whose own gate QUALIFIES, never a larger one because it scores better;
  None when none does. The report prints it as `RESULT refused_tol_pick group=.. tol=..`. The report's `tol_gate_rows` / `tol_pick` mirror
  the engine's (parity test).
- **Honest `restricted=`**: new `shadow_ok` column on `refused_offer` (added by `_rfo_table` migration): 1 only when the shadow step
  completed, 0 when it failed. The report counts a row as restricted only when `shadow_ok = 1` and the answer is null; rows from before
  the marker (null) are `unmarked=`, failed ones `shadow_failed=`.
- **Migration failure**: a failed column add is no longer re-tried and re-noted every pass. `_rfo_table` notes ONCE per open file
  (`_add_column(.., quiet=True)`), stays unusable (fail closed: nothing written), and retries after `RFO["mig_retry"]` (6 hours).
- `rfo_note` docstring: it does one small read of Kalshi's restriction file (not "no I/O").

Tests: `t_refused_tol.py` (30-row floor, bootstrap-includes-zero data that passes the shared gate yet fails, the 3-tolerance correction,
pick battery, shadow marker on ok / restricted / failed, report counts with older and failed rows, migration note-once and retry, parity;
mutants for each).
