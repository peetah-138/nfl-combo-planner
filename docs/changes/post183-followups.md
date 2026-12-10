# Post-183 review follow-ups (shadow, recorder and label code only)

No new automatic money movement. Everything here is in the live recorder, the in-game entry shadow and the skip-learning labels.

- **No process-wide umask.** `lr_db` and `lte_db` no longer call `os.umask` (it changed the permissions of any file another thread created at the same moment). Both now call `own_file_create(path)`, which makes the file with `os.open(path, O_CREAT | O_WRONLY, 0o600)` before SQLite opens it; SQLite gives the `-wal` and `-shm` the main file's mode. The in-game shadow also gets the recorder's after-first-write `chmod 0600` of the `-wal` and `-shm` (`lte_chmod`, flag `LTE_ST["perm"]`).
- **`lte_insert` reports rows really added** (change count before and after), not `len(rows)`, so duplicates ignored by the unique key are not counted as signals.
- **`lte_scan` never splits a tick.** When the quote read hits `batch_rows`, the last (possibly unfinished) timestamp is left whole for the next pass instead of being skipped. A single tick bigger than the limit is read as before and counted as `tick_split`.
- **`LTE_ST["last"]` / `["count"]` stay small and the cap is per calendar day.** The count key is now `(strategy, market, local day)`; the restart loader counts rows since local midnight (it used to count a rolling 24 hours). `lte_trim` (hourly, from `lte_prune`) drops markets idle for a day and caps older than yesterday.
- **`fal_filter` `hits`** ignores a bet with no id (None or empty).
- **One skip record a day** when both the graduated share and the regular filter leave the same bet out: `_skipl_bet` uses one key for both filter reasons, first reason stands.

Tests: `t_live_recorder.py`, `t_live_entry_shadow.py`, `t_knob_graduated.py`.
