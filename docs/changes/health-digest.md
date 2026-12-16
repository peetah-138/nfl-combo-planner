# Hourly health digest and autosell double-entry finding (issue #1340)

**Section:** Operations / reading production logs (`docs/claude/` logs and history size guard topics).

**What shipped.** The console tail the dev Mac can read holds only about the last 500 lines, so an overnight trend (the hourly
"balance requests (sent/429)" lines, the size guard, errors) was gone by morning. The engine now keeps ONE small row an hour in the
history file, table `health_digest(id, ts, kind, boot, span, data)`: kind `start` (written on the first guard tick after a launch, so a
restart is visible even if the process lived under an hour) or `hour`. `data` is JSON, counts only, never a balance, amount, price,
ticker, name or key: balance requests sent/429 per caller (`bal_sizing_*`, `bal_full_*`, `bal_other_*`), shared-read counts
(`share_*`), account-read counts (`acct_*`), `sizing_blocked` (panel sizing could not be done because the balance was unreadable),
`errors` (console lines naming a Traceback or an exception type, plus uncaught exceptions in the main thread and other threads, via
chained `sys.excepthook` / `threading.excepthook` that still call the old hooks), `sells` (sale-log rows with result `sold`) and
`cuts` (the ones whose why starts with "cut"), `guard_level` (the history size guard) and `disk` (a coarse free-disk label such as
`5-20GB`, never an exact number). Each hour row holds the change since the last row. Rows older than 14 days are deleted
(`HD["keep_days"]`, 600 rows max) and the table is listed in `_dbg_specs`, so the history size guard also prunes it (half the days at
level 1, a quarter at level 2, never under 2 days). It keeps writing while recorders are paused, since it is tiny and is what shows the pause.

**Where it hooks in** (all read-only on the money side): `acct_stats_note` calls `hd_bank()` just before its hourly reset so the counts
are not lost; `sizing_base` calls `hd_count("sizing_blocked")` where it already returned None; `console_note` calls
`hd_note_error`; the watcher's `db_guard_loop` calls `H.hd_tick()` after `dbg_tick()`, inside the same try. Nothing that decides
reads the digest. No order, balance, key or account call is made by it (checked by `t_health_digest.py`).

**Kill switch** `health_digest_off` (default off = digest on; True, junk or unreadable settings = no row), registered in all six places
(CFG default, `SHARED_KEYS`, engine `WATCHER_SYNCED`, the Settings page `switch()`, watcher `SYNCED` and `SET_KEYS`,
`watcher/spa/settings.js`).

**Reading it.** `python3 tools/read_prod_logs.py --digest 24h` (up to 14 days: `3d`, `14d`; `--json` for raw rows) prints one line per
hour and totals (balance requests sent and answered 429, sizing blocks, errors, restarts, sales, cuts, highest size guard level, free
disk). It sends one fixed SELECT through the existing read-only `source=db` window, so it is token protected, capped and scrubbed
like the rest. Before the production Mac runs a version that writes digests it says so.

**Tests.** `tests/suite/t_health_digest.py` (switch, counters survive the hourly reset, rows and deltas, retention, size-guard
pruning, six places, no money-path code, the reader and the watcher's scrubber, and four mutants); `t_db_guard.py` updated for the
extra pruned table.

**Finding on the "two sold entries per take-profit sale" in the autosell log: not a bug, no change.** Checked against real production
rows (`tools/read_prod_logs.py`, autosell log and the `sell_log` table). The first entry is the resting take-profit ask on Kalshi
filling (`rts_finish`, "a waiting take-profit sell filled on Kalshi"). About 10 seconds later the autosell loop's own "lock in" entry
is the sale of the REMAINDER of that position (the resting ask only covered part of it). They are two real fills of different
contracts: the contract counts and per-contract costs on the two rows add up to the position, so fills and P&L are counted once.
It is not duplicate logging and not a display bug, so nothing was changed. (If a future case ever shows the same contracts sold twice,
that would be a money-path issue to report, not to patch here.)

ROADMAP: none
