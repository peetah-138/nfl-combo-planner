# Release 172 review nits (no behaviour change to money decisions)

**Section:** Research tools (measure only); Selling (Autopilot status); Combo Hub (best-day toast comment)

- `tools/cryptofair_report.py` and `tools/tempdead_report.py` now read each HTTP answer with a hard cap of 50 MB
  (`MAX_BODY_BYTES`), both the raw bytes and the unzipped result (a small gzip file that unpacks to something huge is refused too). An
  oversize answer stops with a plain error ("answer too big ... refused") and is not retried. A damaged or cut-off gzip answer is still
  retried like any other transport error.
- Answers of the wrong shape (a list where an object is expected, a non-JSON page, `markets` or `candlesticks` that is not a list, a
  candle entry that is not an object, and for Coinbase an object or non-list rows) now give a clear `RuntimeError` naming what was
  expected, instead of an `AttributeError`. The runs already treat that as "the data source would not answer" and report the run as
  incomplete. Empty answers still mean "nothing".
- `tools/parity_report.py` (open PR #1010) is untouched here.
- `watcher/spa/record.js`: the comment on `willToast` wrongly said `check()` runs before the question on a normal Live refresh. It
  does not: delight.js asks from `liveMoments`, which runs before render, and `check()` runs after `todayFx`. Comment only.
- Early-cut status line: when the "does not back acting early" verdict comes only from a stale older window with a losing recent run
  (no older window fails on its own), the line now leads with "The older record backs acting earlier, but in at least one league the
  few newer results since its last change are too few for a verdict but average a loss, so cutting early stays at 50% or later." When an
  older window also fails by itself, the plain sentence stays and the losing-run sentence is added, ending "so cutting early stays at
  50% or later" (was "so that holds it back"). Plain English, no dollar figures. Floors and the sell path are unchanged.
- Tests: `t_cryptofair_report.py`, `t_tempdead_report.py` (size cap, gzip bomb, wrong shapes), `t_cleanup172.py` (wording).
