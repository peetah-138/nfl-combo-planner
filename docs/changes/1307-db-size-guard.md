# History size guard: watch the history file and the free disk, prune harder or pause the price recorders (issue #1307)

**Section:** Fair prices and data (hygiene)

The history file can grow to about 1.3 GB at the price recorders' own retention caps and needs about 1.5 GB of headroom. There was no
watch on its size or on the free disk, and no way to hand freed space back.

What it does (`nfl_combo_planner.py` "History size guard", `watcher/combo_watcher.py` `db_guard_loop`):
- Every 10 minutes it reads the live size of the history (pages in use, not the file size, so a file that cannot shrink does not stay
  tripped forever), the file and its write-ahead file, and the free disk. Hourly it logs one plain line: sizes in MB and approximate row
  counts only, never a balance or an amount.
- Levels (a level clears only at 90 percent of its line): level 1 "tight" at 1500 MB of history or 2500 MB free or less; level 2 "paused" at
  2000 MB of history or 1200 MB free or less.
- Level 1 prunes the recorders' tables to half their own age and row limits, level 2 to a quarter (never below 2 days or 10,000 rows),
  oldest rows first, in batches of 5000 rows with the history lock released and a short sleep between batches, at most 240 s a pass.
  Level 2 also pauses new recording in the crypto, alt-crypto, scalp 15-minute and thin-edge recorders (no request and no row).
  Pruning continues while paused (the guard owns it).
- Reclaim: a NEW history file is created with incremental space return, and the guard hands freed pages back with sliced
  `incremental_vacuum` (1000 pages a slice, each its own short write, a sleep between, 120 s budget, skipped when under 500 MB free), then a
  passive checkpoint. An existing file is not converted (that needs a full VACUUM, which would hold the history lock for minutes, the
  kind of stall fixed in #1286): it stops growing and reuses freed pages but does not shrink.
- Settings shows a plain line when the recorders are throttled ("Buying, selling, your limits and your account are not affected"), and a
  switch "Turn off the disk-space guard for price recorders" (`dbguard_off`, default off = guard on; the six places: CFG, SHARED_KEYS, the
  engine's synced tuple, the engine switch, the watcher's SYNCED and SET_KEYS, and the Settings toggle).

Trading paths: none touched. The guard deletes only from the ten measure-only recorder tables, pauses only the recorders' own run / write
functions (the resolvers and the `*_on()` kill-switch functions are unchanged), makes no network call and reads no account. The only
shared line is in `store_open`: on a brand-new empty history file it sets `pragma auto_vacuum=incremental`; an existing file is unaffected.

Tests: `t_db_guard.py` (levels and hysteresis at exact boundaries, measure, trim scaling / floors / batch size / table whitelist, pause at
level 2 on every gated recorder, kill switch, tick, reclaim on new and old files, view wording, six-place registration, watcher loop
survives errors, isolation scans, and 25 mutants).
