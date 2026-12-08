# Test date-dependence audit (follows #1038)

**Section:** Tests

Test-only. `t_slate_plan` started failing on 2026-12-08 because a fixed `NOW` was mixed with the real clock (fixed in #1038). This
audits the rest of `tests/suite` for the same class: a hard-coded date or timestamp compared, inside the engine, against
`time.time()` / `date.today()` or a real-clock window (void days, retention caps, lookbacks).

**How it was audited.** The engine tests were run with the Python clock moved forward by 0, 10, 40, 100, 250 and 400 days (a
start-up shim patching `time.time`, `datetime.now/today/utcnow`, `time.localtime/strftime` and file mtimes, so child processes move
too). A test that passes today and fails at +N days is date-fragile. Failures that only came from the shim (a test back-dating a file
with `os.utime`, or comparing a real file mtime with a shifted clock) were not counted. The page tests were run at 0, +40 and +250
days the same way; the browser clock is not shifted, so only server-side failures were read.

**Found date-fragile and fixed (test-only):**
- `t_leg_misses_guards.py`: the cashed combo's `week` was the fixed `2026-11-22`, but `edge_stats` only reads weeks inside its 150-day
  lookback of the real clock, so the check failed from about 2027-04-21. The week now comes from the real clock.
- `t_post_sale_evidence.py` (B): "held-combo rows after it do count" seeded rows at `LCS_COMBO_HELD_FROM + 3600` (a fixed
  2026-12-07), which falls out of the loss-cut lookback (`LCS["days"]`) once real time passes it (failed at +250 days). The rows are
  now placed just after the deploy date but never older than a day before the real clock.

**Looked at and fine:** `t_oddscredits.py` (a fixed `T0`, but every engine call is handed `now=` explicitly), `t_slate_alloc.py`
and `t_slate_plan.py` (fixed `NOW` and `2026-12-*` kickoffs, but resolved with the real clock only where #1038 fixed it), and the
`flscan` / `macro` / `polygap` / `tempdead` / `wxtail` report tests (fixed `now=` is passed in; the disk-cache ttl compares real file
times with the real clock).

No engine code, version number, setting or money path changed.
