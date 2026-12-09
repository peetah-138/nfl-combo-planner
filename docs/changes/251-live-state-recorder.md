# Live state recorder (H3, issue #251)

**Section:** "Fair prices and data" (next to the price recorder and the signal-events recorder); status line in the full-auto card's health rows.

**What it is.** A second-by-second, MEASURE-ONLY recorder so the live model (the `live_q_stack`, H4) can learn from per-game-state history
instead of waiting on a few bets a day. For every game in play that we hold a position in or that the engine already watches, it writes
Kalshi's best bid / ask / mid for the relevant markets about once a second, and ESPN's game state (both scores, period, clock, possession)
only when something changed. It writes its OWN file, `live_ticks.db` (WAL, `.gitignore`d by `*.db*` and an explicit line), tables
`lt_quote`, `lt_game` and `lt_meta`. Nothing reads these tables to decide a buy, sale, size, cap or brake.

**Where it lives.** One block in `nfl_combo_planner.py` (functions `lr_*`, state `LR` / `LR_ST`, status `live_recorder_view`), started once by
the watcher (`E.lr_start()`, not on the Pi) on two daemon threads: a collector (`lr_tick`, once a second) and a writer (`lr_flush`, every 2 s).
`tools/live_ticks_report.py` reads the file read-only: rows per league and game, gaps in each market's record, drop rate.

**Never on the sell or buy path (the review checklist).**
- Own threads, own bounded queue (20 000 rows, drop-oldest, a drop counter), own SQLite connection. It never opens or writes the history
  file, and takes none of the money locks (`_SQ`, `_SLOCK`, `SELL_LOG_LOCK`, ...). `t_live_recorder.py` holds all of them and shows the
  recorder still finishes, and checks the block's source names none of them and none of the order, hedge or price-cache functions.
- Every exception is swallowed and counted (`errors`); a database that cannot be opened means the recorder is silently off (retried every
  5 minutes); a failed batch is dropped and counted, never retried forever.
- It does no ESPN call (it reads the `SCORES_BY` cache the live loop already fills) and writes nothing into `PRICE_SEEN`, `BOOK_DEPTH` or any
  other engine cache, so a sale's price checks cannot be touched by it.

**Targets.** `lr_targets`: markets in `PRICE_WATCH` (what the engine already watches: held singles, the panel and the shadows) plus held singles
in the cached account read (`ACCT_POS`, peeked, never fetched), only where the game is in play (cached ESPN state, or the kickoff window when none is
cached). Capped at 30 games and 200 markets (see 252), nearest to now first. Held combos are covered through their legs when the legs are watched.

**Kalshi rate rules.** There is no websocket client in the engine (signed websocket plus a new dependency was out of scope), so the source is
Kalshi's public batch order-book read (`GET /markets/orderbooks`, up to 100 markets a call), at most one call every 2 s and 30 a minute (about 5%
of a basic read allowance), skipped entirely while the shared account cooldown (`acct_cooldown_left`) is on, with its own back-off on any reply that is not OK (5 s doubling
to 120 s; see 252). It never starts the shared cooldown, so it can never slow anything else. Between polls it reads the engine's own
`PRICE_SEEN` when that is under 15 s old (no call). A websocket source can replace `LR["fetch"]` later without touching the rest.

**What is written.** A quote row when bid or ask changed, plus a heartbeat every 10 s so a quiet market still shows no gap (the report counts a
gap as over 20 s). A state row only when a score, the period or clock, or possession changed (teams ordered by abbreviation so a game reads
the same from either side). Prices are 0..1 probabilities; no dollar amounts are stored or shown anywhere.

**Retention.** `keep_days` = 30 and a `max_mb` = 400 size cap on used pages (oldest fifth of each table goes until under), checked hourly, with
a passive WAL checkpoint.

**Setting.** `live_recorder`, default ON, strict read (a malformed value reads OFF): `CFG` defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher's `SYNCED` and `SET_KEYS`. The Settings page row was added in 252. Off writes nothing: rows already queued are discarded.
The Pi (alerts-only backup) never runs it.

**Status line.** `live_recorder_view()` (read from the recorder's own `lt_meta`, so the web app's process sees the watcher's recorder) adds
`recorder` to `full_auto_view`, shown by `faRecorder` in `fullauto.js` under the Learning health row: "Live recorder: N rows/min, N dropped,
last write N s ago." (or "off" / "waiting"). No dollars.

**Tests.** `t_live_recorder.py`: queue overflow drops the oldest and counts, exceptions never propagate, retention and size cap, WAL and
`executemany` batches, change-only ESPN rows, switch off writes nothing, the Pi never starts it, cooldown skip, 429 back-off, per-minute
budget, no write into the engine's caches, the sell-path source and lock checks, the status line, the report tool, and registration in every
key list.
