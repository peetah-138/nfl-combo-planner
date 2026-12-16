# Live recorders and the live win-chance model

_Moved verbatim from `CLAUDE.md` (the product section). Live state recorder, websocket source, data quality, live_q_stack, calibration backtest. Index: `CLAUDE.md`._

### Live state recorder (#1082, #251; measure only)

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
`PRICE_SEEN` when that is under 15 s old (no call). An optional websocket source now sits in front of it (`live_recorder_ws`, default OFF; see "Recorder websocket source" below), and falls back to this REST read on any trouble.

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

### Recorder websocket source (optional, default OFF; measure only)

**Why it is off.** Pete asked for a data point every second. Kalshi's websocket needs API-key headers on the handshake even for the channels that carry only public market data (docs.kalshi.com/websockets/websocket-connection). Rule: no key is ever put in the recorder, so it never connects to Kalshi's websocket. The whole stack (books, reconnect, bounds, fallback) is built and tested against a fake feed; the default transport (`_lr_ws_default_connect`) refuses with `LrWsAuth` and the recorder stays on REST. To use it later a transport must be plugged into `LR["ws_connect"]` by an explicit decision (it needs a signed handshake).

**How it works.** `lr_poll` asks `lr_ws_poll` first (websocket books for the tickers a live feed covers, src `ws`), then the unchanged REST poll for the rest. Switch `live_recorder_ws` (strict, default OFF; `DEFAULTS`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`; no Settings row because it cannot connect). Read-only: only `subscribe` / `update_subscription` on `orderbook_delta` are ever sent. Bounds: at most 200 subscribed markets, 60 price levels a side, frames over 256 KB dropped, 20 commands a minute; bad frames are counted and skipped (25 in a row drops the feed); a sequence gap or 45 s of silence drops the feed and reconnects; failures back off 5 s doubling to 300 s. A dropped feed forgets every book, so a stale book is never served. Rows go through `lr_quote_rows` (change-only plus the 10 s heartbeat, at most one row per ticker per second), so the 400 MB cap and 30-day retention hold. Reader thread `live-rec-ws` starts only when a transport is plugged in and the switch is on. No money lock, no engine cache, no order or key name (source scan). The Pi never runs it.

**Status line.** `live_recorder_view()["ws"]` is `off` / `needs_key` / `fallback` / `live`; the sentence "Book source: ..." is added to the line only when the switch is on and the reader has reported a state. Test: `t_live_recorder_ws.py`.

### Live recorder data quality (#1083, #252; measure only)

Follow-up to 251. The recorder is still measure-only: it takes no money lock, writes nothing into the price caches (PRICE_SEEN, BOOK_DEPTH,
PRICE_WATCH), never starts the shared cooldown, and changes no decision or threshold.

#### What changed

1. **Team matching.** ESPN scores are now found through the engine's own matcher (`leg_score`: team code, league tables and aliases, the ESPN
   `@ABBR` key, the pick's own day), not a substring test on the ticker. GS/GSW, NY/NYK, NO/NOP, SA/SAS, UTAH/UTA, WSH/WAS (basketball), LA/LAK,
   NJ/NJD, TB/TBL (hockey), WSH/WAS, JAX, LAR (football) and college picks now get state rows; NO inside NOV or LA inside LAL no longer
   matches the wrong game. A total or spread market (no team in its name) uses the two team codes written in the event name.
2. **Possession.** Read from both team entries of the game. `poss` is the team that has the ball, `none` (football, nobody has it) or `unknown`
   (no possession data, e.g. basketball). New column `poss_side` (`home` / `away` / `none` / `unknown`). Existing files get the column added on
   open.
3. **Market count.** Up to 200 markets are tracked; Kalshi takes 100 per call, so they are read in rotating chunks of at most 100, one chunk per
   poll. The call rate is unchanged (one call per 2 s, 30 a minute at most), so every market is reached every other poll or so.
4. **Held combos.** The legs of a held combo are recorded (each leg's own quote); the combo's own market is not. Legs come from the legs file the
   engine already keeps, read-only and at most once a minute; a combo whose legs are not cached yet is skipped until they are. The recorder never
   calls the engine's leg reader (it can fetch and mark combos for review).
5. **Switch off writes nothing.** No rows and no status numbers; queued rows are thrown away. The hourly 30-day retention still runs when off, and
   never creates a file that does not exist.
6. **Error replies.** Any reply that is not OK (400, 401, 403, 404 as well as 429 and 5xx) backs off 5 s doubling to 120 s and adds to an error
   counter, now shown in the status line ("N errors").
7. **Settings page.** New switch "Record live games so the Mac can learn from them" next to the other automatic features.
8. **Tests.** The real threads are started and stopped (`lr_stop`, the recorder can be started again); the real HTTP function is run against a
   local stub server for 200, 400, 401, 403, 404, 429 and 5xx on the batch and single reads.

#### Coverage: watcher engine vs hub engine

The watcher process holds two engine copies, E (the live loop that trades and fills ACCT_POS, PRICE_WATCH and SCORES_BY) and H (the shadow /
standing-orders copy), and the web app (Combo Hub) is a separate process with its own engine whose account reads go through the hub into E. The
recorder is started only in E (`E.lr_start()`, not on the Pi). H and the hub's engine do not run it and their caches are not recorded. All
copies read the same legs file next to the engine, so held combos are covered only through legs already in that file (the combo's own market is
never recorded; a combo whose legs are not cached yet is skipped until they are).

#### Data

`lt_game` gains `poss_side text`. `tools/live_ticks_report.py` is unaffected. No dollar amounts are recorded or shown.

### live_q_stack: per-game-state win-chance model (#1084, #253; shadow only)

Nothing here drives a buy, sale, size or veto. The model's number is written next to Kalshi's mid in the chooser's shadow rows and read only by an offline report.

#### What it is

A small regularised logistic model per league family (basketball, football, hockey, other), fitted on game state:

- z = lead / (sd * sqrt(time left)), capped at +-8, with the lead taken from the pick's team's side.
- possession (+1 pick's team has the ball, -1 the opponent, 0 neither or unknown).
- the Kalshi mid, as a log-odds input, for the stacked variant.

`state` is the model from the game state alone. `stack` is the model with the mid as an input, ridge-pulled toward "weight 1 on the mid, everything else 0", so with no evidence it equals the mid. League intercept and z-weight offsets are shrunk toward the pooled fit, so a thin league cannot swing it. The pure functions (`lqs_*`) live in the engine file because the updater ships specific files; the report loads a throwaway engine copy, so there is one copy of the maths.

#### The gate (per league)

PASS only if all hold on out-of-sample rows: 1,000+ game-states from 100+ games; Brier below the mid's, with the 95% range (whole games resampled) entirely below 0; every decile with 20+ states within 2 points of observed. Anything else is FAIL, with the reasons printed.

#### The report: `tools/live_q_stack_report.py`

Offline and read-only. `--ticks` (live_ticks.db) is the only source with the mid next to the state, so it is the only one the gate reads. Games are placed by the day of their first state row and cut into forward-chaining folds: each fold is fitted on earlier days only and scored on the next block, so no game is in both and the future never trains the past. `--history-db` supplies who won (wp_outcome); without it a winner is read from a game's last state only if that state is final, otherwise the game is dropped and counted. `--cache` runs the state model against the base rate on hist_bootstrap data (latest season held out); that data has no mid and no date, so it is never a test against the mid. Output is probabilities, counts and verdicts only.

#### In-game trading S0: `tools/live_entry_report.py` (measure only)

Design in `docs/design/in_game_trading.md`. Offline and read-only (`?mode=ro` on `live_ticks.db` and `combo_history.db`; no network, no writes); prints `RESULT` lines in cents, percents and counts only (no tickers, dates or dollars). It changes no engine code, setting, order, size or cap. It computes the lead/lag audit (does the book move before our score feed), E1 and E2 event studies with a latency grid, E3 calibration by price bucket and the E3 buy-and-hold strategy, the round-trip cost table (gap + both fees + 1 cent), E5 counts, and a per-league, per-strategy verdict. The verdict is `COLLECTING` until the holdout has 40+ games on 5+ days and 150+ signals. `PASS` needs, on the holdout at 10 s latency and 1 cent slippage: the game-bootstrap lower end above zero and above a shifted-trigger null, positive on train and holdout (holdout at least half of train), positive log-growth, positive across the latency grid, and still positive without the best game or best day. The cell is chosen on the earlier days only. A PASS only earns a shadow recorder (S1); it never switches anything on. Test: `tests/suite/t_live_entry_report.py` (synthetic DB with a planted edge that passes and a fair league that fails).

#### The shadow hook

`lqs_hook(ticker, side, inp)` is called once from `_chooser_row` (inside a try/except that ignores any error), for a live single win pick with a fresh score and a two-sided book. It reads the in-memory score cache and the cached book only, takes no lock, does no I/O, and returns seven values: `lqs_mid`, `lqs_state`, `lqs_stack`, `lqs_d` (lead), `lqs_t` (time left), `lqs_poss`, `lqs_v` (version). Defaults (state weights, stack mix 0.2) are untuned placeholders.

New nullable columns on `chooser_shadow` are added by the existing `_add_column` loop in `_chooser_table`; if they cannot be added the chooser keeps writing its old row (`chooser_flush` only includes them when they exist). Old rows stay NULL.

#### Honest expectation

The market mid currently beats our models, so the expected verdict is FAIL for every league until the recorder has gathered enough games. A FAIL is a result, not a bug. Nothing should consume these columns until a league passes and an isolation review says so.

#### Tests

`tests/suite/t_live_q_stack.py`: model maths, calibration, no leakage across the time split, the gate verdict (size, tie, worse, miscalibrated), the report on a synthetic live_ticks.db (read-only, no tickers or dates printed), hook exception-safety and decision parity (on, off, raising), and old-database migration including a failed column add.
