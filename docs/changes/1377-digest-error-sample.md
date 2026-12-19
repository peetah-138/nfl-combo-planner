# Health digest keeps a tiny error sample per hour (issue #1377)

**Section:** Hourly health digest (`docs/claude/release-notes.md`, #1345 entry).

The hourly `health_digest` row kept only an error COUNT, and the console tail rolls over by morning, so overnight errors could not be diagnosed. The hour row now also carries `samples`: up to 3 DISTINCT labels of the form `ExceptionType@function`, only when that hour had errors. `HD["samp"]`, `hd_sample()` (labels cut to plain identifier characters, never message text, amounts, keys, balances or identity), `HD_SAMP_MAX = 3`.

Sources: a console line that names an exception (`hd_note_error`: the matched type name plus the name of the function that logged it) and the uncaught main/thread exception hooks (`_hd_sink`: exception class name plus the innermost traceback function). The sample resets after each hour row. `tools/read_prod_logs.py --digest` prints an `error sample:` line under an hour that has one; `--json` shows it in `data`.

Record and display only: no decision path reads it (guard test), best-effort (never raises), covered by the existing `health_digest_off` kill switch (no row is written when it is on; no new switch). Nothing touches buying, selling, sizing or any limit.

Tests: `tests/suite/t_health_digest.py` section I (labels, cap, distinct, hooks, sanitising, hour reset, kill switch, record-only guard) and section F (reader line).
