# In-game trading (S0 to S2) and post-181 to 191 follow-ups

_Moved verbatim from `CLAUDE.md` (the product section). Calibration follow-ups, graduated knobs, in-game entry reports, shadow logs, live entry trading, resting take-profit sells, hedge budget, recap polish. Index: `CLAUDE.md`._

### Calibration backtest: live posterior vs the Kalshi mid (#1175, measure only)

`tools/calibration_backtest.py` (offline, read-only, no engine change, no money path) asks whether our live win chance beats the Kalshi mid out of sample by more than a 4-5c round trip in ANY league x time-left x lead bucket. It reuses `live_q_stack_report`'s recorder join and forward-chaining split, scores Brier and log-loss of (a) the mid, (b) the state model, (c) the #1168 blend `w*model + (1-w)*mid` at w 0.50, 0.85 and a pooled walk-forward weight (fitted on strictly earlier days of every league, shrunk toward 0.50 by n/(n+100) games), then a hold-to-settlement entry policy (first state per game with |posterior - mid| >= 3c, one trade per game per bucket, cost 4c and 5c) with 90% intervals resampled by whole game. Buckets under 30 games or 200 states are THIN and never a finding; the report prints how many buckets would "win" by luck alone (5% one-sided). `--md-out FILE` writes the short markdown. Data: `live_ticks.db` exists on the production Air only (not reachable through `read_prod_logs.py`), so until a copy is run through it there is no verdict. Test: `tests/suite/t_calibration_backtest.py` (planted edge, fair mid, no look-ahead in the pooled weight, bootstrap, read-only, no tickers or dates printed).

### Copy and nits after release 181 (#1088, #255)


Wording and small safety fixes from the release 181 reviews. No behaviour or threshold change to anything that buys or sells, and no version bump.

- **Recorder status line in plain English.** "Live recorder: recording live games (last saved a few seconds ago).", "Live recorder: on; no game is being recorded right now (last saved 2 days ago).",
  and "Live recorder: having trouble saving; it will keep retrying." Times use seconds, minutes, hours or days. Trouble is judged on the last 10 minutes of errors and drops
  (the recorder saves a running count), not the lifetime total, and Kalshi's slow-down (429) replies never count.
- **"Waiting" split three ways.** Nothing ever saved: "Live recorder: no game recorded yet." Stopped while a game was in play: "Live recorder: stopped saving; check the Mac." The Pi: "Live recorder: runs on the main Mac only."
- **Hidden when off.** The full-auto card no longer shows "Live recorder: off."
- **Settings text** says it asks Kalshi for public prices about every 2 seconds, with a hard limit of 30 a minute, records games you hold a bet in or the app is watching, and slows down or stops when Kalshi asks.
- **Spend line** reads like "Daily cap at 30% of yours (cut back after recent losses, and trimmed by autopilot)", no "x" arithmetic.
- **Trial actions** wording is left as is: the count mixes sales, cuts and hedges and is not split by kind, so "trial sales" would not be accurate.
- **Nits.** `live_ticks.db` (and its WAL files) set to owner-only after opening, best effort. The status view and `tools/live_ticks_report.py` open the file through `Path.as_uri()` plus `?mode=ro`.
  The single-market order-book URL quotes the ticker. The size cap thins only the larger table. On a 429 the recorder stands down on its own back-off even if the account cooldown is not running,
  counted as a slow-down, not an error. Errors are counted by place and shown by the report tool. A restart no longer overwrites the saved last-save time with zero.
- **Tests.** `t_live_recorder.py` (every state, recent-window trouble, 429 not an error, chmod, URI, URL quoting, large-table prune, errors by place), `t_autopilot_stake.py`, `t_post180_cleanups.py`.

### Graduated knobs: one-step-tighter share for the four per-bet bars (#1089, #256)


The autopilot's per-bet bars used to move only when the strict evidence gate cleared (older 70% picks the step, newest 30% must agree, bootstrap low end above zero). Until then every bet was judged at the saved value. They now also use the graduated scheme the chooser already uses: a live share of bets that starts small, rises on evidence, is capped, and falls back to the old rule when anything is missing.

### Which knobs, how far

Tightening only, one step, on a share of bets. Each is a skip-only filter that already existed; nothing is added, enlarged or loosened.

| Knob | Saved-value range (step) | Graduated test |
|---|---|---|
| Combo bar (`bar`) | 0 to 5 points (0.5) | the next 0.5 points tighter |
| Smart Buy bar (`sbev`) | levels 0 to 4 (1) | one level tighter |
| Skip filter (`skipfilter`) | levels 0 to 4 (1) | one level tighter |
| Hold win-chance bar (`sbwin`) | levels 0 to 4 (1), only when that bar is on | one level tighter |

- **Share:** nothing below 4 look days, 6 changed bets and 55% chance the step helps. Then 5% rising to a 25% cap with the evidence. Halved when the newest 30% of days lost. Under 2% reads as 0.
- **Evidence:** a normal-normal posterior on return per stake per day, pooled with the same bar in the other leagues (prior mean shrunk by 10 days), over the bets the step would change.
- **Budget:** at most 12 bets per setting and 40 in total per week decided differently (a count, no dollars). A bet is counted once. The week's count comes from the saved act rows, and a look always runs before the first buy pass after a restart, so a restart cannot reset the budget.
- **Membership:** a stable hash of the bet id, nested as the share rises, so a bet's answer does not flip from pass to pass.
- **Fail closed:** any doubt (stale entry over 12 hours, saved value moved, frozen, held for the 2 weeks after Pete's undo or the 28 days after an evidence revert, step still being watched, unreadable evidence or budget, an error) means the old rule decides. A look that fails clears the saved shares at once.

### What does not change

- The strict gate, the saved values and the weekly steps. A full step or revert drops that key's graduated entry.
- Pete's limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch), undo and freeze, the fresh-score, in-play and two-sided-book floors.
- The global records (game, open, share, stake, capuse, pbudget, ride, timing, excl) and `knob_tune` (the exit-knob stepper) are out of scope.
- No new automatic money movement. Previews do not use budget.

### Kill switch and records

- `knob_grad` in the full-auto file; only an explicit False turns it off (Learning switches card, "Graduated tightening"). Off: shadow rows keep being written with live 0.
- Tables `knob_grad` (one row per day, setting and key: counts, probabilities, share) and `knob_grad_act` (one row per bet decided differently). Pruned at 60 days and 20,000 rows.
- `tools/knob_graduated_report.py --db` reads them read-only; counts and percents only.
- Tests: `t_knob_graduated.py` (pure maths, look, real plan to apply to filter path, budget, switch, scope scans, three mutants); `t_learning_switches.py` updated for the fifth switch.

### Post-181 follow-ups (#1091, #258)


Small non-blocking follow-ups from the release-181 reviews. No decision, gate or threshold changes; no dollar amounts shown or stored.

### Sell and approval path (one line)

- `chooser_grad_act_ok` reads Full auto's on / brake state fresh for every act-time check (the hold-veto's check and the trial approval both go through it). Release 183 (#1094) removed the per-pass cache this note first worked around: `FA_PASS`, `_fa_pass_begin`, `_fa_pass_end` and `_fa_check_pass` are gone, and `chooser_grad_act_ok` calls `fa_check(paused=trading_paused())` directly. The call sits inside the function's existing try, so a failure still returns "refuse" (fail closed). Behaviour is the same; the cost is one Full auto read per candidate, as outside a loop.

### Display counts

- The console line (`chooser_grad_line`) and the "trial actions" words in the chooser's explanation now read `chooser_grad_count()`, the same locked count the budget uses, instead of adding `acts` and `pend` by hand.

### Live recorder (measure only; same rules: no money lock, never starts the shared cooldown, never writes PRICE_SEEN / BOOK_DEPTH, drop-oldest bounded queue, at most 30 calls a minute)

- **Doubleheader names.** `_LR_EVENT` accepts an optional game number after the two teams (`...NYYBOSG2`, `...NYYBOS2`); the teams are still the letters before it.
- **Aliases per league.** New `lr_alias(code, abbr)`: NFL aliases (WSH/WAS, JAX/JAC, LAR/LA) apply only to the NFL, AHL's only to the AHL, in `lr_game_of`. (`tools/live_q_stack_report.py` still applies both everywhere; it is an offline report and was left alone.)
- **Rotating coverage.** `lr_poll` keeps a cursor into the sorted ticker list (`LR_ST["cur"]`), reads up to 100 from it, wraps at the end, and moves it only after a good read. With a steady list every market is reached within ceil(n / 100) good polls; when the list grows or shrinks, a ticker inserted ahead of the cursor is picked up on the next wrap; a failed chunk is tried again. Call rate unchanged.
- **One connection.** The batch and single reads use a recorder-only `requests.Session` (`_lr_http`, public reads, no keys), so a read every 2 seconds reuses one TLS connection. Any failure closes the session and the next read builds a new one.
- **Starts on its own.** In `combo_watcher.py`, `E.lr_start()` is now outside the "history off" try, in its own try (logs "live recorder off" if it fails), still only when not the Pi backup.
- **File size.** `lr_vacuum` runs at the end of the hourly prune (writer thread only; the collector and the sell path never see it), at most once per 6 hours (`vacuum_every`), only when the free pages are at least 64 MB (`vacuum_min_mb`) and a quarter of the file. New files are made with incremental auto-vacuum (`lr_db` sets it before turning on WAL; afterwards the pragma does nothing) and are trimmed in about 20 MB slices; an older file is converted once with a full VACUUM (skipped unless the free disk is at least twice the file). The recorder file also gets `journal_size_limit` (64 MB) so a failed checkpoint cannot leave a live-size WAL, and `lr_stop` closes the recorder's session. The queue keeps dropping oldest while the writer is busy.

### Tests

`tests/suite/t_post181_followups.py` (new): the fresh read inside a loop (brake seen at once, unreadable refuses), display counts, doubleheader names, aliases per league, cursor coverage over 250 markets (also with a changing list, after a failure, wrapping), session reuse and reset against a stub server, watcher start placement, vacuum on old and new files, interval and size guards, and a source scan that the new code touches no money lock or price cache. `t_post180_cleanups` (the loop no longer caches the act-time read) and `t_live_recorder` (session seam, watcher text) updated.

### Dead Full auto per-pass cache removed (#1094; cleanup, no behaviour change)

Since release 181 (docs/changes/258) `chooser_grad_act_ok` cleared the sell pass's remembered Full auto answer before every act-time check, so the per-pass cache was never used. Removed: `FA_PASS`, `_fa_pass_begin`, `_fa_pass_end`, `_fa_check_pass`, the `try` / `finally` that opened and closed it around `auto_sell_now`'s candidate loop, and the line that cleared it after a hedge. `chooser_grad_act_ok` now calls `fa_check(paused=trading_paused())` directly and uses the answer from that call (no shared state to re-read).

Behaviour is identical: every act-time check (the hold-veto's and the trial approval's) does a fresh full `fa_check`; Pause and the daily cap are still checked first; any error (including an unreadable Full auto state) still refuses ("the trial limits could not be read"). No dollar amounts, thresholds or settings change.

Tests: `t_post180_cleanups.py` (section 5 now asserts a fresh read per candidate and that the cache is gone), `t_post181_followups.py` (two consecutive checks each call `fa_check`; an exception refuses). The stale `FA_PASS` paragraph in the Post-181 follow-ups above was rewritten at release 183.

### Post-182 follow-ups (#1096)

Follow-ups from the Opus review of release 182. Nothing here touches the sell path (`fa_check`, `_fa_check_pass`, `chooser_grad_act_ok`, `FA_PASS`).

- **Graduated tightening statistics (buy-path gate area, needs an Opus review).** The per-day spread floor in `_kg_post` was a flat 0.20 of the stake, too low for longshot combos
  where a run of losing days is normal. `_kg_floor(wmax)` now scales it with the biggest win a skipped bet really showed (1 + win share is about 1 / price): `max(0.20, 0.10 * (1 + wmax))`,
  never above `KG["sd_floor_max"]` (0.60). `kg_compute` also needs at least one skipped bet that WON and one that LOST in the sample before the share rises above `KG["start"]` (5%);
  until then it stays at the 5% start (note on the shadow row: "start share only"). Skip-only, fail-closed, caps and budgets unchanged. Four straight losing longshot days no longer drive the share toward 25%.
- **Honest wording.** ROADMAP now says graduated tightening "stays at 0% until existing history qualifies", with an Honest expectation line (small effect at best, may be slightly negative early).
- **Plain-English copy.** The live recorder description and status lines all start "Live recorder: ..."; the graduated tightening switch text is plain ("... may skip a small share of bets (at most 1 in 4) that a slightly stricter bar would skip"), its off text leads with "This makes full auto less cautious:"; the spend line reads "(cut back after recent losses, and trimmed by autopilot)".
  The "What full auto is doing" card gets one count line ("Graduated tightening left out N bets this week."), `ap_status_view["gradskip"]`, hidden when 0 or the switch is off. No dollars.
- **Distinct skip reason (buy-path gate area).** `fal_filter(..., hits=set)` collects the ids that only the graduated share left out; `_fa_candidates` records them in `skip_learn` as "graduated tightening" instead of "autopilot filter". Record only; the skip itself is unchanged.
- **Recorder.** `lr_vacuum` needs twice the file size PLUS a fixed 1 GB (`LR["vacuum_margin"]`) free before a full VACUUM. The recorder file is created owner-only (`own_file_create`, no process-wide umask) so there is no permission gap, and `lr_chmod()` sets 0600 on the file, `-wal` and `-shm` again after the first write. `_kg_tables` only marks the tables ready when both creates worked.
- Tests: `t_knob_graduated.py` (payoff-scaled floor, longshot losing days stay at the start share, win-and-loss requirement, graduated skip reason, tables flag), `t_live_recorder.py`, `t_post181_followups.py`, `t_autopilot_stake.py`, `t_post180_cleanups.py`.

### In-game trading S0: live entry report (#1095; measure only)

New read-only `tools/live_entry_report.py` answers one question before any code trades in play: does any live-entry idea clear its costs out of sample? It reads `live_ticks.db` and `combo_history.db` through `Path.as_uri()` plus `?mode=ro`, makes no network call and writes nothing. Output is `RESULT` lines in cents, percents and counts (no tickers, dates or dollars).

It prints the data audit and round-trip cost table (gap + both fees from the engine's `FEE_RATE` + 1 cent), the lead/lag audit (mid move toward the scorer in the 30 s before versus after our score row; `BOOK_LEADS` kills E1 "follow"), E1 and E2 event studies with latency 2/5/10/20 s and exit horizons 15 s to 5 min or settlement, E3 calibration by ask bucket and E3 buy-and-hold, E5 ladder counts, and a verdict per league and strategy: `COLLECTING`, `PASS`, `FAIL` or `REFUTED`. Games are the bootstrap unit; the earlier ~60% of days train (the cell is chosen there) and the rest are the holdout; the null moves each trigger to a random time in the same game. PASS needs 40+ holdout games on 5+ days and 150+ signals, bootstrap lower end above zero and above the null's 95th percentile, positive train and holdout, positive log-growth, positive across the latency grid, and not driven by one game or day.

No engine, setting, order, size, cap or Pause change. A PASS only earns a shadow recorder (S1, a separate PR). Test: `tests/suite/t_live_entry_report.py`. Design: `docs/design/in_game_trading.md`.

### Live recorder: top-of-book depth and unheld in-play games (#1098; recorder only)

Two additions to the live recorder so the in-game-trading research has data it could not have before. Nothing reads these rows to decide a buy,
sale, size, cap or brake; no money path, lock or price cache is touched.

- **Depth.** `lt_quote` gets nullable `bid_sz` and `ask_sz` (contracts at the best bid and best ask). `_lr_sizes` reads them from the same
  order-book answer the recorder already fetches, with the engine's own pure parsers (`book_info`, `book_levels`; both book formats). The fetch
  seam may return `(bid, ask)` (older, depth NULL) or `(bid, ask, bid_sz, ask_sz)`. A quote taken from the engine's already-seen price carries
  its ask size and no bid size. A one-sided book has NULL, never zero, for the missing side. Rows are still written on a price change or the
  10-second heartbeat only (a size change alone writes nothing, to keep the row rate).
- **Held flag.** `lt_quote.held` (1 = a market we hold or watch, 0 = an unheld sample, NULL = a row from before the flag). Held / watched
  markets are a biased sample (we are in them because we liked them); the unheld ones are the unbiased comparison.
- **Safe migration.** `lr_db` adds the three columns to an existing `live_ticks.db` with `alter table ... add column` (nullable, instant, only
  when missing, a racing duplicate-column error is tolerated); old rows stay NULL; the schema for a new file has them from the start. An older
  8-field queued quote row is padded with NULLs on write.
- **Wider targets.** `lr_targets` still builds the held / watched / combo-leg list first, then `lr_unheld_targets` adds, for games IN PLAY
  (ESPN state `in`, no kickoff guess) that none of those markets is on, ONE main market per game: the moneyline, else the spread, else the total,
  the smallest ticker within that series. The market list is the engine's own `PRICE_SEEN` (read only, no call), rebuilt at most every 30 s
  (`unheld_every`), limited to `unheld_leagues` (nfl, nba, nhl, ncaaf, ncaamb, ncaawb), games dated within a day of now, prices seen within the
  last hour (`catalog_age`). At most `unheld_games` (10) unheld games, inside the existing `max_games` (30) and `max_tickers` (200) caps (held
  count first). The order is by league and game name, so a game keeps its slot until it ends and the choice does not depend on the order the
  engine happened to see markets in. Their ESPN state rows (`lt_game`) are recorded like any target's.
- **Budget unchanged.** Still one call per 2 s, at most 30 a minute, 100 tickers per call, nothing while `acct_cooldown_left()` is positive,
  the recorder's own back-off, drop-oldest queue, 400 MB cap and 30-day retention. `lr_poll` now puts every held / watched market first in every
  call and rotates the unheld ones through the leftover room (cursor `LR_ST["curu"]`, moved only after a good read); with more held markets than
  one call holds, the held ones rotate and no unheld market is read. With no held list (as before) everything rotates as it did.
- **Report.** `tools/live_ticks_report.py` prints quote rows and games for held / watched, unheld and unknown (old rows), and the count of rows
  with depth.
- **Tests.** `t_live_recorder.py`: migration of an old-schema file (old rows NULL, repeatable, 8-field row still writes), depth parsing in both
  book formats and one-sided books, unheld selection (one main market, not-in-play / stale / far-dated / other league / combo excluded, stable
  under input order, game and ticker caps, a watched market is held), the held flag in written rows, budget (30 per minute, 2 s gap, 100 per call
  with 490 targets, cooldown, switch off), held-first priority and rotation, report counts, and a full tick and flush with every sale lock held
  and every money / price-cache function replaced by one that raises.

### In-game trading S1: live entry shadow log (#1099; shadow only)

A new low-priority daemon thread (`live-entry-shadow`, started beside the recorder, never on the Pi) writes down the moments three candidate live strategies WOULD have entered, with what each would have cost and how it turned out. It buys, sells, quotes and hedges nothing, takes none of the money locks, writes no engine cache (not PRICE_SEEN, PRICE_WATCH or BOOK_DEPTH) and makes no Kalshi or ESPN call of its own: it only reads the file the recorder already writes. No order, size, cap, brake or other setting reads these rows (S2 will, through a gate).

**Strategies logged** (name in the `strategy` column): `E3_ask_LO_HI` (in-play ask in a price bucket, hold to settlement), `E2_jJ_wW` (a jump of J cents in W seconds with no score change in the previous max(20, W) seconds, fade it), and `E4_model` (the untuned `lqs_*` state-plus-mid chance differs from the price by at least 2 cents after the fee and 1 cent slippage). E1 (follow the score) is not shadowed: S0 expects the book to lead our score feed. Entries are spaced (E3 and E4 120 s, E2 60 s) and capped per market.

**Table `live_entry_shadow`:** ts, league, game, market, strategy, side, entry ask, bid, spread, fee, cost estimate (to settlement and for a round trip), the exit plan written at entry (thesis, time limit, invalidation, reference price), lead, time left, possession, edge, score age, whether the guards (spread at most 6 cents, score at most 60 s old) held, then filled later: the price 10 s after the signal, the bid at +30 s / +2 min / +10 min, net cents for each, settlement result, settlement net cents and where the result came from. Everything is cents per contract; there are no dollar columns. Net = exit minus exit fee minus entry minus entry fee minus 1 cent slippage.

**Storage choice:** its own file `live_entry_shadow.db` beside `live_ticks.db` (WAL, owner-only, git-ignored), not a table inside the recorder's file. Reason: lowest risk. A second writer in `live_ticks.db` would share the recorder's write lock and could stall its flushes; the recorder's 30-day retention and `max_mb` prune/vacuum would also touch these rows; and a failure here would sit in the recorder's file. With its own file, the recorder is untouched (its block and tests are unchanged), the shadow reads the recorder's file through a short-lived `?mode=ro` connection per pass, and a file that cannot be opened simply means the feature is off.

**Safety:** switch `live_entry_shadow` (default ON, strict read so a malformed value is OFF, read every 5 s; Settings page row; registered in the engine defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's SYNCED and SET_KEYS). Off writes nothing and starts no reads (only the hourly retention). Every exception is swallowed and counted; E4 fails alone so a model error never costs the other two their rows. Bounded: 60 days and a 200,000-row cap (oldest first), hourly, plus per-market spacing and caps. Rows younger than 5 s are not read, so a half-flushed recorder batch is never seen.

**Outcomes:** `lte_fill` (every 30 s pass) fills the entry price and marks from the recorder's ticks (a mark is the last bid at or before the target, at most 30 s stale; missing stays NULL, nothing is invented). `lte_settle` (every 10 min) infers the result, 30 minutes after the signal, from the market's final recorded book (bid at 99 cents or more = yes, ask at 1 cent or less = no) and labels the row `settle_src=book`. After 3 days unresolved, the row is closed with a NULL result.

**Report:** `tools/live_entry_report.py` now also reads the table (path via `--shadow`, default beside `--ticks`) and prints, per league and strategy, counts, games, days, entered share, guards-held share, share settled from the book, average costs and mean net cents at +30 s / +2 min / +10 min and at settlement with a game-clustered 95% range. It says COLLECTING until 30 games, 150 signals and 5 days; after that NOT_YET or CANDIDATE (the low end above zero at 2 min, 10 min or settlement). CANDIDATE is in-sample only: S0's holdout and null still decide.

**Honest limits:** E1 and E2's event time is our score row, not the real event time (the book leads our feed), so E2 can fire on a move the book already explained; the "no score change" test uses a single score source. Settlement is inferred only from the recorder's final book (the history file's `wp_outcome` is deliberately not read: the ESPN win-chance recorder's test forbids any other reader of its tables, and a later PR can add it behind a reviewed exception) (a market that stops quoting before settling stays unresolved). Entry is priced 10 s after the signal from the recorded book, not simulated depth. The recorder only watches targeted markets, so games where we hold nothing are mostly missing (S0 5.4). Possession in E4 depends on how the recorder wrote the possession text (team abbreviation); an unmatched value counts as no possession tilt. E4's model is the untuned starting point and the design expects it to fail.

Test: `tests/suite/t_live_entry_shadow.py` (synthetic signals, marks, settlement, retention, switch off, fail-closed, Pi, registration, source scan, report). Design: `docs/design/in_game_trading.md`.

### Resting take-profit sells on singles (`resting_take_profit`; MONEY, needs Opus review)
Kalshi fills a resting ask by itself, so a sell can be left waiting instead of watched. V2 allows reduce-only only on fill-at-once orders, so a
resting sell is a plain ASK on the YES book and a bug could OPEN a NO bet. The module `rts_*` (daemon thread `rts_loop`, started only off the Pi, beside
`ltt_start`) ships ENABLED behind a strict kill switch `resting_take_profit` (default on; in `DEFAULTS`, `SHARED_KEYS`, `WATCHER_SYNCED`, the
watcher's `SYNCED`/`SET_KEYS`, settings.js; an unreadable switch means off) at a tiny exploration share (`RTS["share"]` = 5% of held singles, picked by a stable hash of the ticker; `max_live` 3, size 1 contract).
- **Rules.** Singles only (combos, full-slate tickets, bets placed on Kalshi directly, anything Pete or another seller is working on, and
  live-entry trades are skipped). ONE good-till-canceled ask per position; size = min(1, whole contracts held); at most `max_live` (3) waiting at once.
  Price = the lowest cent where the sale, net of fee, beats cost + buy fee + a margin, never below the best ask (post_only, so it never takes).
  Body: `post_only`, `expiration_time` (15 min), `cancel_order_on_pause`, a `rts-` order id, `no_legacy` (the old "buy NO" fallback in
  `order_legacy_body` returns nothing), never `reduce_only`.
- **Opposite-bet controls.** Before EVERY placement, under one lock: a fresh paged waiting-orders read (any order on the market stops us, Pete's too) and a
  fresh strict positions read; either unreadable = nothing sent. The marker is written to `combo_resting_sells.json` BEFORE the order; an unclear outcome is
  "check", never resent, and blocks that market for a day. A 5-second loop cancels on Pause, switch off, tripped, expiry, stale score or game over,
  position gone or smaller (or positions unreadable for 30s), or the daily cap used up by other sellers while ours waited. `rts_yield` (called from `sell_single_now`, so Smart Sell, stop-loss and the live-entry
  exit all pass through it) always asks Kalshi which `rts-`/`rtp-` orders wait on that market (the state file may be on another device or lost), adopts and cancels them first, and refuses the sale if the read or the cancel is unconfirmed; the place/yield lock is `file_lock(rts_path())`, so it holds across processes. An unclear ("check") order triggers the reconcile at once; an adopted order's fill is recorded at Kalshi's real price (unknown = flagged `price_unknown`, still counted by the cap). A NO position on a market we rested on trips the
  module off until Pete clears the state file. The Pi never runs it.
- **Restart.** `rts_reconcile` runs first thing: adopts our `rts-`/`rtp-` orders the state lost, cancels orphans, settles state entries Kalshi no longer lists
  (a fill is found and counted; otherwise "check"). `resting_single_sells` ignores our own orders so Smart Sell is unaffected.
- **Counting.** Waiting orders count against the daily cash-out cap; a fill (partial too, once each) logs a "sold" decision with `by: resting`, which feeds
  `sold_today` (the daily cap) and the sale history; realized P/L and the loss and outer limits are read from Kalshi's own fills and settlements, so a
  resting fill counts there by itself (they never read the decision file). An unclear order logs "check", which the cap also counts.
- **Combo probe.** ONE tiny test ask ever on a held combo (1 contract at 99c, cancelled at once). Kalshi's exact status, code and message go in
  `resting_sell_probe`; any refusal or unclear answer ends it (no retry). Combos stay on RFQ whatever it says.
- **Records and tool.** `resting_sell_log` and `resting_sell_probe` (record-only). `python3 tools/resting_sell_report.py --db <copy of combo_history.db>`
  prints counts and ratios only. Tests: `t_resting_sells.py` (floors, body, double-sell guard, size cap, Pause/switch/expiry/stale/position cancels, yield,
  restart reconcile, NO-position trip, unclear outcome, fill counting, probe once, 15 source mutants), `t_resting_sell_report.py`.

### In-game trading S2: small graduated live entries (`live_entry_trade`, #1105; MONEY, Opus money-reviewed)
S2 is the live slice of in-game entries. It ships ENABLED behind its own kill switch `live_entry_trade` (default on; strict read, so a malformed value reads OFF; registered in `DEFAULTS`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher `SYNCED` and `SET_KEYS`, and a plain-English row in `settings.js`). It needs `live_entry_shadow` on, because it only acts on strategies whose settled S1 record earned it.

**What it does.** One daemon thread (`ltt_start`, started by the watcher, never on the Pi) looks at recent YES-side S1 rows every 5 s. A signal must hold on two fresh book reads at least 3.5 s apart. The strategy must clear an early exploration bar, which is NOT proof of an edge (the settled S1 rows with `guards=1`: at least 20 signals from 3 games, mean net of costs at least 3c, never refuted). A stable hash bucket (`ltt_bucket`) then picks the market into the live slice: starts at 10% of signals, rises toward 50% on the posterior (`chooser_grad_calc`), halves per 30 closed live trades while the live tally is negative, and reaches 100% only on the strict gate (200+ signals, 30+ games, P at least 0.95, mean at least 6c, and 30+ non-negative live trades). Practically it should almost never reach 100%. An entry fires only when edge exceeds cost after fees. Each entry stores its thesis, horizon and invalidation, and plans its exit at entry (S1's exit plan: a stop at entry minus 15c, E2's horizon, retrace to the pre-jump price or a score change; E3 holds to settlement unless the bid beats the hold value by the margin).

**Resting entries.** Pete's direction is to prefer resting limit buys at or near the bid, with cancel-on-stale and a fill timeout. That is the separate decision section 2.3 of `docs/design/in_game_trading.md` said was needed ("taker only; resting needs a separate decision"). So entries are a GTC limit buy at the bid (bid+1 if the spread is 3c or more), with a 45 s timeout and an exchange-side expiry as a backstop. The edge is judged on taker costs, so a cheaper fill is a bonus. The order is cancelled when it times out, the switch goes off, Pause is on, the score or book goes stale or one-sided, or the price moves away. Whatever filled (including a partial fill) is the position. Exits are one-try IOC sells through `sell_single_now`; V2 refuses resting reduce-only orders.

**Safety floors (all re-read at order time, each fails closed with zero orders):** the kill switch; Pause; `can_trade`; account cooldown; today's automatic cash-out limit (`auto_cap_reached`, a count of automatic cash-outs, not the spending cap); a Kalshi buy restriction; another path working on the market (unknown-outcome block, hands off, manual sale, resting sell); Full auto on; Full auto's own blockers (`fa_check`); room under the cap; never the last open slot; a live share of the open-bet limit (20%); a live share of the daily cap (10%); a weekly exploration budget (10% of the daily cap, at most 25 entries); at most 2 entries per market and 3 per game per day; the stake against the loss room, the open-bet limit and the daily loss limit; our own bankroll floor (free minus open live stakes minus today's live losses, because Full auto's `free` ignores non-ledger items); a fresh score, game in play, not at a break, a two-sided book inside `LIVE_SPREAD`; not already holding the market or its opposite side. No money lock is held across a network call: `LTT_LOCK` guards only the small state file read-modify-write.

**Accounting.** Live trades are `real#lt` panel items outside the Full auto ledger. They count toward the cap, max open bets and the daily loss limit (through `_fa_extra_loss`), but NOT the global loss-streak brake, which they must not trip. Their own tally per league and strategy lives in `combo_live_trade.json` and backs the live fraction down. A marker is written before every order; an unclear outcome (post, cancel or sale) becomes `check` and is never resent; a `posting` marker found after a restart becomes `check`. Switch off: no new orders, resting entries taken down, an open position keeps its exit. Pause blocks every order, exits included.

**Scope and limits (be honest).** YES side only (the panel, `buy_single` and settle assume YES singles); NO-side signals are skipped. The day-one evidence floor is lower than the design doc's (20 signals from 3 games instead of 100 from 10; an exploration bar, not evidence of an edge) because Pete asked for a small capped exploration budget from day one; the weekly budget is the hard cap on that. Smart sell and the stop loss may also act on a live-trade position (the exit manager defers to `hands_off`, `manual_selling` and the in-flight markers). The realistic odds are that most days nothing qualifies and nothing is bought, and nothing here claims a return; the point is to find out whether any strategy truly beats its costs. No dollar amounts are shown or logged. S1 is untouched and the S2 code sits outside S1's scanned block.

**Tests:** `t_live_entry_trade.py` (floors, caps, separate tally, resting lifecycle with a fake broker, one-try exits, mutation tests, registration, source scans); `t_live_entry_shadow.py` still covers S1.


Positions are read with the strict singles read (`_held_all`, `_positions_strict`): an unreadable account means no entry, and an exit leaves the trade held and looks again next pass. `ltt_reconcile` closes trades graded by the settle pass (including ones closed by smart sell or the stop loss) and resolves `check` trades from the strict read, so the live tally and bankroll floor see real P/L.

### Post-184 review follow-ups for live entry trading (S2) (#1108; MONEY, Opus money-reviewed over 3 rounds)
Fixes from the release 184 reviews. Money-path items first. No dollar amounts are logged or shown.

- **State file wipe.** If `combo_live_trade.json` exists but cannot be read, the pass falls back to its last good copy (`.bak`). If both are unreadable, the pass does nothing (no entries, no sales, no save) and says so once. A missing file is still a fresh start.
- **Owner-only file.** The state file and its backup are written 0600.
- **Partial sales.** After a partial sale the panel item shrinks to the contracts left, so settle grades only those; the profit already made is carried into the tally; the panel stake stays at the original and the sold part's result rides on the item (`pl_acc`, added by `panel_pl`), so Full auto's cap and daily loss room get nothing back and a partial sale's loss counts at once (also in S2's `loss_today`).
- **Doubtful sale that later shows nothing held.** Not graded as held to the end. Kalshi's own fill record is used if it matches; otherwise the trade is marked unclear and left out of the tally.
- **Unclear trades** count as a full stake lost in `loss_today` (still out of the tally). A check whose order is over with no fill count for 10 minutes becomes unclear and frees its slot (never sold). A failing backup write is logged once.
- **Nothing filled and gone.** The panel item becomes skipped, not check.
- **Unknown buy with no order id.** Looked up by our client order id; a filled order is adopted at its real fill count (capped by the trade and by what is held), an unfilled one is closed as skipped. An unreadable list stays check.
- **Executed order with no fill count.** Treated as unknown (stays check), also at entry finish.
- **Write after the order is sent.** If it fails, the order id is kept in memory and on the panel item and the trade falls back to check with the id.
- **Cap floor label.** The floor tests the automatic cash-out count, and is now named that. Trades being sold count as open. A candidate that keeps failing no longer uses up the pass; the next one is tried.
- **Exit sell size.** Capped at the contracts this trade owns, not other live trades on the same market.
- **Wording.** Plain-English settings text, the switch can be turned off while Practice is off, plain panel reasons, no "+0% expected".
- **Docs.** ROADMAP now names the lines the code really writes.

Tests: `t_live_entry_trade.py` section 12 (each money-path item fails without its fix).

### Post-185 follow-ups for live entry trading (S2) (#1111; MONEY, Opus money-reviewed)
Small fixes from the release 185 review. No new automatic money movement: nothing here sends, sells or adopts anything.

- **Order not found.** A buy whose order could not be found after the wait is only marked skipped when nothing is held on that market. If a position is there, it stays in "check" (never adopted from the position alone, never resent).
- **Unclear trades free the slot, keep the loss.** When a doubtful buy becomes "unclear" (the order is over and Kalshi gave no fill count), its panel item leaves the open states, so it no longer holds one of Full auto's open slots for days. Its stake still counts toward today's loss: Full auto's `fa_check` adds today's unclear, unfilled live entries (`ltt_unclear_loss`) to its `extra_loss`, so the loss room keeps the whole stake, and `ltt_unclear_spend` adds the same stake to Full auto's daily `spent` so the spend cap keeps counting it (an unreadable S2 file leaves no loss room and no spending room). A `check` trade whose order is never found while a position sits on the market becomes unclear after 5 read passes and 15 minutes (never sold, never adopted). `ltt_migrate_unclear` once sets a leftover `check` panel item of an old unclear trade to skipped. A partial sale still never frees budget: the whole original stake stays counted. `ltt_save` creates its temp file with O_EXCL and O_NOFOLLOW. The S2 floors also subtract it through their own counts, so that one check counts it twice, which only tightens. It is still left out of the tally.
- **Scan stops on error.** The scan stops after an "error" result, since an order may have gone out; it no longer tries a second candidate in the same pass. Ordinary skips still let the next candidate look.
- **Pruning.** Unclear trades are dropped from the small state file after 30 days (other finished trades keep going after the usual keep time).
- **Wording.** "could not be recorded, so nothing was bought" when the marker could not be written.
- Tests: `tests/suite/t_live_entry_trade.py`, section 15 (each money-path check fails on the old code).

### Post-186 display fixes: unclear S2 tag and the Yesterday recap card (#1114, #1115; display only)
No new automatic money movement: nothing here buys, sells or changes a setting.

- **Unclear S2 trade tag.** A live-entry trade that goes `unclear` (order over, no fill count after 10 minutes) used to show a red "Skipped" tag. It now shows an amber "Not sure, check Kalshi" tag, the popup title says the same, and the note reads "Not sure this bought. Check Kalshi; its cost still counts toward today's loss limit." The panel state is still `skipped` (Full auto's slot logic and all accounting unchanged). `watcher/spa/build.js` keys the label off the note text (`/^Not sure this bought/`); the item is not offered the "reprice" tap. Wording fix: the unclear stake stays in the loss room, but the Full auto daily spend cap no longer counts it.
- **Yesterday recap counts real cash only.** The card sums what each bet really made (`panel_pl`: Kalshi's ledger, early sales, fees, part fills), not the game result held to the end. A break-even bet is neither up nor down. A combo bought a day or more earlier that settles yesterday is counted once, on its own panel day. A combo win whose payout was only modeled (no recorded payout and no ledger match) is not cash: it is left out of the total, the up/down counts, best and worst, and the card says "N still settling".
- Tests: `tests/suite/t_live_entry_trade.py` (state stays `skipped`, new note, page label), `tests/suite/t_recap_real_pl.py`.

### Yesterday card: a combo counts on the day it settled (display only; no money movement)

Before, a day's card covered bets placed on that panel day (4am to 4am) plus unlisted combos settled inside that calendar day, so a Full auto combo bought on an earlier panel day (for example 11:30pm, or 12am to 4am) that settled on the card's day appeared on no card, and the streak missed it too. One rule now for the card, the 8am push and the streak: a combo with a recorded settle time counts on the Pacific calendar day it settled, wherever it was bought (the same day Results' profit bars use, `realized_buckets`). A bet with no settle time (a single, or a combo not yet recorded as settled) stays on the panel day it was bought. Each bet counts once. `_recap_days()` builds each day's bets (looking back 10 days); `recap()` and its streak both read it; the "already counted on its panel day" skip now means only "a panel combo, counted above on the day it settled". Behavior change: a panel combo bought late that settles after midnight moves to the next day's card. Wording and "still settling" unchanged; no balances. Tests: `t_recap_real_pl.py` extended (earlier-day combo lands once on its settle day; 1am settles; late-night combo moves; singles stay; each bet once across three cards; streak agrees; unsettled stays put).

### Post-187 recap polish (display only)

- The amber "Not sure, check Kalshi" tag (`.tag.warn`) now has its own rule in `watcher/spa/app.css` using `--livebg` / `--live`; light mode uses `#92400e` text for contrast (about 6:1). Before, only the old server page had the rule (the SPA base `.tag` was amber by luck, but low contrast in light mode). CLAUDE.md already says amber, which is now true.
- Yesterday card: when every bet is still settling it shows "N bets still settling" with no P/L number. The 8am push says "N still settling" in that case instead of staying silent, and adds the settling count when some bets did settle.
- Summary pieces ("6 up ·", "1 down ·", "1 still settling") are each nowrap, so a separator cannot dangle alone on a phone.
- Yesterday P/L is plain text, no count-up tween (standing rule: dollar amounts never count up).
- The streak in `recap()` now skips modeled combo wins (no recorded payout, no ledger match), matching the total.
- Not changed: a combo bought on an earlier panel day that settles yesterday is counted on its panel day (known gap).
- Other dollar figures that still carry `data-num` (the shared roller already skips the count for dollar text via `Motion.isMoney`, only a flash plays; not changed here): moments.js sold sheet amount, results.js P/L and best, scoreboard.js P/L, sell_single.js "You'd get", build.js (`ps:`, `pn:ev/lo/hi`, `bf:`), stake.js, combo.js (`do:` offer), live.js (`h:dl`, change `$` pieces).

### Post-187 S2 follow-ups (#1119; MONEY-GATE: tightening only, no new buying)

All five changes only make S2 (in-game live entry trading) more conservative or safer. Nothing new is bought or sold, no switch turns on, and no dollar balances are shown or logged.

1. **Stuck 'check' with a position held.** A check trade whose order was never found, while a position sits on the market, no longer holds an S2 slot until the game settles. Each pass whose order list was actually read (a failed read, or another path working the market, never counts) and still shows no order adds one to `chk_n`. After `chk_reads` (5) such reads AND `chk_wait` (15 minutes) since the order was sent, the trade becomes `unclear`: panel item `skipped` with the "Not sure" note, stake kept in the loss and spend counts, never sold, never resent, never adopted from the position alone, left out of the tally. If the order turns up first it is resolved from its own fill count as before. Not changed: a check trade for a sale in doubt (`sell_at`) still waits as before.
2. **Unclear stake and the spend cap.** `fa_check` now adds `ltt_unclear_spend` (the same sum as `ltt_unclear_loss`: today's unclear entries that filled nothing) to `spent`, so the daily spend cap keeps counting it. An unreadable S2 file counts as the whole cap (no spending room).
3. **Partial sale and the cap.** Decision: keep the conservative rule. A partial sale never frees budget; the whole original stake stays in `spent` (the panel item keeps its original stake). There is no evidence yet that returning part of it is safe, so it is pinned by a test through `fa_check` instead of changed.
4. **`ltt_save` temp file.** Created with `O_EXCL | O_NOFOLLOW` at 0600. A stale or planted temp name is unlinked (the name only, never its target) and created fresh.
5. **Release 185 leftovers.** `ltt_migrate_unclear` runs once per process (and again if a read failed): an `unclear` trade that filled nothing whose panel item is still `check` gets the item set to `skipped` with the "Not sure" note. It touches nothing else, so it is idempotent and can only free a slot and stop a double count.

Tests: `tests/suite/t_live_entry_trade.py` section 16, through the real `ltt_pass`, `ltt_save` and `fa_check`.

### Hedge budget: hedge spend counts against Full auto's daily cap, plus a hedge reserve (MONEY-GATE)

A hedge the app buys automatically now counts against Full auto's spent-today exactly like a new bet, and a fixed slice of the daily cap is kept back from NEW entries so a hedge is never blocked because earlier entries used the whole cap.

- **Hedge spend counts.** `fa_hedge_spend(day, fallback)` reads today's (panel day) `hedged` and `hedge check` rows in the sale log (`combo_autosell_log.jsonl`) and adds their `hedge_cost` to `fa_check`'s `spent` (new field `hedge_spent`). That covers the chooser's per-game hedge and the old auto-hedge. A `hedge check` (fill unknown) counts at its whole cost; a row with no cost counts as the hedge cap; a combo's rows count once (the larger one). An unreadable log, or a corrupt hedge line that could be from today, returns the whole cap as spent (no room), never zero; a corrupt line clearly from an earlier day (its own stamp, or the next stamped row is from an earlier day) is ignored so one old half-written line cannot freeze Full auto (a line is judged by the latest complete stamp on it, so a row glued onto a cut-off line still counts; a stamp cut off mid-number counts as unknown; a stray non-UTF8 byte is treated as one bad line, not a frozen cap); a missing log is no hedges. A hedge only ever raises `spent`, so `room` and every sizing that reads it can only shrink. The chooser's `hedge check` rows now carry `hedge_cost` (also after an error past the order, `_chooser_hedge_unknown(..., cost=)`).
- **Invariant (never undercount):** `fa_hedge_spend` never returns less than today's real hedge spend. Any log line that is not clean JSON, and is not PROVABLY from an earlier day, counts as today's whole cap spent. A bad line is cut at every `{"` (each is a possible row start, since a crash leaves a half row and the next append glues on); it is provably old only if EVERY piece has a COMPLETE `"at"` stamp from an earlier day. A piece with no stamp, a stamp cut off mid-number, a stamp only a nested object carried, or a stamp from today makes the line unknown or today's. An unknown line fails closed unless the next stamped row is from an earlier day (so one old half-written line cannot freeze Full auto past the day change, and a provably old line never does). Lines are judged whether or not they contain "hedged", since a cut can remove that word. A non-UTF8 byte is just a bad line. An unreadable file or I/O error counts the whole cap. `t_hedge_budget.py` checks this with named cases and a seeded fuzz (cut, glue, drop a quote, insert a brace in real writer-format rows; the result is never below the true spend, and an old row cut after its stamp costs nothing).
- **The reserve.** `FA_HEDGE_RESERVE = 0.10` of the day's effective cap (after the brake's and autopilot's cuts) is kept for hedges. `fa_check` now returns `room` (the whole cap left, what a hedge reads) and `room_entry` (the cap less the reserve less spent, what every NEW entry reads) plus `hedge_reserve`. All new-entry paths read `_fa_entry_room(v)`: the panel's approve/size pass, the open-slot evidence rows, the full-slate smallest share, the double down, the slate feed dry run and the live entry floors. A stub without `room_entry` falls back to `room`; a bad number raises and the caller buys nothing. The "cap is used up" blocker now fires on `room_entry`, with "The last part is kept for a hedge." when only the reserve is left.
- **The hedge itself.** `chooser_hedge_act` already required `fa_check`'s `room` (now with hedge spend in it) and `free` to cover the hedge's cost, plus every earlier guard (Pause, the master switch, brake, open slot, the strict league gate, 0% exploration fraction until 10 real fills, hedge cap, one IOC order). Nothing about when or how big a hedge is bought changed; the hedge just draws from the same daily cap and may use the reserve, and cannot pass the cap.
- **Not changed (release 189; see the hardening note below for the later change):** the old auto-hedge (Pete's own `auto_hedge` setting) was counted but not newly blocked by Full auto's room; the reserve is a fixed safety floor with no learning on it; no new automatic money movement. Entries get 10% less room per day; that is the only buying change.
- **Reserve fix:** `room_entry = cap - max(reserve, hedge_spent) - (spent excluding hedges)`: a hedge uses the reserve first and squeezes entries only beyond it; never above `room`. `_fa_hedge_spend_read` is cached on `(day, mtime_ns, size, hedge_cap_now(), fallback)` (fail-closed answers too; I/O errors never) and stats and reads under `SELL_LOG_LOCK` (a leaf lock: nothing under it calls `fa_check`).
- **Reserve fix details.** Entries = everything spent that is not a hedge (unclear entries included); entry room is never more than `room = cap - entries - hedges`; hedges still read the whole `room`, exits are never blocked, an unreadable log counts the whole cap as hedge spend (both rooms 0), and entries plus hedges cannot pass the cap. The cached key also drops on a change of the hedge cap or the day's cap; a missing file or I/O error is never cached. The "cap is used up" line names `room - room_entry` as still kept for hedges. Not changed: hedge sizing and guards, the 10% reserve, the old auto-hedge being counted but not blocked, the non-numeric `at` row follow-up. Tests: `t_hedge_budget.py` (hedge below/at/above the reserve, zero cap, unreadable log, a swept grid, cache invalidation, no cache on a transient failure, concurrent read/write).
- **Screens say it calmly (post-189, display only; money behaviour unchanged).** `_fa_hedge_spend_read(day, fallback)` returns `(dollars, unreadable)`; `fa_hedge_spend` still returns just the dollars. `fa_check` also returns `hedge_unreadable`, `spent_shown` (real spend without the stand-in) and `hedge_reserve_pct`; `fa_today_view` sends `spent_shown` as `spent` plus `hedge_unreadable`. The Full auto card and the Live Today strip show the real figure, never "X of cap" with a stand-in; an unreadable record reads "Full auto couldn't read today's hedge record, so it's holding off for now."; the cap-used-up blocker says "The last $X is kept for hedges." (X from the daily cap, never a balance); the card has one line explaining the 10% hedge reserve. Tests: `t_hedge_budget.py`, `t_fa_today.py`, `t_fullauto.py`.
- Tests: `t_hedge_budget.py` (real `fa_check`, `fa_hedge_spend`, `_fa_entry_room`; fail-closed on a corrupt or unreadable log; every entry path reads the entry room); `t_fullauto.py`, `t_live_entry_trade.py`, `t_review_followups_176.py` updated for the reserve and the cost argument.

**Hedge budget hardening (post-190, MONEY-GATE, needs Opus money review).** Four fail-safe follow-ups, test `t_hedge_hardening.py` (each guard has a mutant that must fail the matching case):
- *Old auto-hedge vs the room.* `old_hedge_room_ok(cost)` (called in `auto_sell_now` before the hedge guards): while Full auto is ON the old auto-hedge may only buy what fits `fa_check`'s whole `room` (the room the chooser's hedge reads); it is checked twice, on the board price and again on the FRESH order-book price that will really be bought (that can be higher); over the room, an unreadable limit or a room that is not a number holds the hedge back and the existing no-hedge path decides (never a sale below cost; the row says it was held back). Full auto OFF: no cap exists, behaviour unchanged. While Full auto is ON, hedges on hand-placed combos are now limited by Full auto's room too (their spend was already counted). It still acts on any held combo, a hand-placed one too: that is the existing, Pete-approved behaviour (it is Pete's own `auto_hedge` switch on his own cash-outs) and it is deliberately NOT narrowed here; Full auto's own bets are not distinguishable by ticker at that point, and narrowing would be a behaviour change for Pete to decide.
- *A bad "at" stamp.* A hedge row whose `at` is missing, null, text, NaN, infinite, huge or a boolean no longer sends the whole read to the fallback: `_fa_at_day` returns None and the row is counted as TODAY's (conservative). A non-hedge row with such a stamp is skipped.
- *The trim.* `_trim_sell_log` keeps (via `_trim_protects`) any line that is not clean JSON and not provably from an earlier panel day (a hedge row cut off before its "result"), plus a hedge row with an unreadable stamp, so 3,000 later skip rows can never trim away today's hedge spend and undercount it. An unknown-day line is kept only while the next stamped line after it is today's (or none follows), the scan's own rule; a cut line provably old, or followed by an earlier day's row, is still trimmed, so an old half-written line cannot freeze Full auto. Known limit: a hedge row with an unreadable stamp is never trimmed and counts as today's every day (at its cost, or the hedge cap if none was recorded); a later follow-up could clear it once a later stamped row from an earlier day follows it.
- *One cap read.* `_fa_hedge_spend_read3` passes the hedge cap it already read into `_fa_hedge_scan(day, fallback, cap_now)`, so the cache key and the stand-in use the same number.

### Post-190 follow-ups: calmer Full auto wording, honest "spent", Yesterday double count (display only)

Display only. The money behavior (rooms, `spent`, `room_entry`, fail-closed reads) is unchanged.

1. The Full auto card said the unreadable-hedge-record sentence twice (blocker list and under "Spent today"). The duplicate under "Spent today" is gone.
2. The 10% reserve explainer now shows only while Full auto is on, like its neighbors.
3. The Today strip says "Full auto can't read today's hedge record, so it's holding off." (short enough for 375px). A matching line covers the live-entry record.
4. The shown spend no longer includes stand-ins. `fa_check` returns `spent_shown` without (a) the whole cap that `ltt_unclear_spend` returns when the S2 live-entry file can't be read, and (b) the hedge cap a hedge row with no recorded cost counts at. New fields: `live_unreadable`, `hedge_standin`. With an unreadable S2 file the card says "Full auto couldn't read its live-entry record, so it's holding off for now." and the "cap is used up" line uses the shown spend. `ltt_unclear_spend` still returns the stand-in for the money; `_fa_hedge_spend_read` keeps its two-value answer (`_fa_hedge_spend_read3` adds the stand-in).
5. `recap()` built its "already counted" set of panel combos from day-10 while `_recap_days` reads panel rows back to day-40, so a combo bought 11-40 days before it settled was counted twice on the settle-day card. Both now start from the same date.

Tests: `t_post190_display.py` (new: stand-ins not shown, money unchanged, page strings, 11- and 35-day-old combos counted once); `t_hedge_budget`, `t_fullauto`, `t_fa_today`, `t_recap_real_pl`, `t_live_entry_trade` unchanged and green.

### Post-191 wording nits (display and docs only; money behaviour unchanged)

1. The Full auto card and the Today strip now say the same thing when a record can't be read: "Full auto can't read today's hedge record, so it's holding off for now." and "Full auto can't read its record of in-game bets, so it's holding off for now." ("live-entry record" was jargon.)
2. The Today strip keeps the "N bought today" count when a record is unreadable (appended after the reason).
3. "A hedge with no recorded cost is counted at its limit" now names the amount: "counted at $X, the most one hedge may spend" (X is `hedge_cap_now()`), so it no longer looks contradictory beside "cap is used up".
4. `CLAUDE.md` Stage 2 section corrected: the share refreshes every 10 minutes (`HVL['gap']` = 600; only the console note is hourly); the `t_hold_veto_shadow` allowlist also permits `hvl_note`; the scan allowlists in `t_chooser_graduated` and `t_learnedguards` were narrowly widened, not unchanged. Stray double blank lines after the Stage 2 and Post-190 headings removed.

Tests: `t_post190_display.py`, `t_hedge_budget.py` (strings).

### Live screen updates with the alert (display only)

Owner report: pop-up alerts arrive but the Live screen is often several seconds behind. Cause: an alert (or idea,
advice, settled, score event) is published on the event stream the moment it fires, and the open screen refetches
`/app/api/live` at once, but `api_live` serves its on-hand snapshot until it is `LIVE_FAST_SECS` (5s, game on) or
`LIVE_SLOW_SECS` (30s, nothing live by the ESPN scores: tennis, EuroLeague, UFC, quiet hours) old. So the refetch
returned numbers from before the alert: 0-5s behind in a game, up to 30s otherwise (about 2.5s on average in a game),
until the next `tick` after the following rebuild. The 5s client poll and the 30s SSE-connected poll skip never helped:
the lag was the server snapshot, not the client.

Fix (display and transport only): `Bus.hooks` run before an event is queued; the web app registers `mark_live_dirty`,
which stamps `LIVE["dirty"]` for kinds in `LIVE_DIRTY_KINDS` (alert, idea, advice, settled, score). `live_moved()` now
also returns true when `live_dirty()` (the stamp is newer than the build start and the snapshot is at least
`LIVE_DIRTY_MIN_GAP_SECS` = 1s old), so the next read rebuilds from this app's existing caches and the screen shows
the alert's numbers when the alert appears. At most one extra rebuild per second in a burst.

Never touches: the Kalshi/ESPN call budget (no cache is cleared, no read is forced, the recorder's 30 calls/min and the
36/min score ceiling are unchanged), any order, sale, stop-loss or money path, or Pi (ROLE_BACKUP) behaviour. Client
files are unchanged.

Tests: `t_live_sync.py` (real `Bus` hook ordering and failure isolation, constants, wiring).

### Post-183 review follow-ups (#1104; shadow, recorder and label code only)
No new automatic money movement. Everything here is in the live recorder, the in-game entry shadow and the skip-learning labels.

- **No process-wide umask.** `lr_db` and `lte_db` no longer call `os.umask` (it changed the permissions of any file another thread created at the same moment). Both now call `own_file_create(path)`, which makes the file with `os.open(path, O_CREAT | O_WRONLY, 0o600)` before SQLite opens it; SQLite gives the `-wal` and `-shm` the main file's mode. The in-game shadow also gets the recorder's after-first-write `chmod 0600` of the `-wal` and `-shm` (`lte_chmod`, flag `LTE_ST["perm"]`).
- **`lte_insert` reports rows really added** (change count before and after), not `len(rows)`, so duplicates ignored by the unique key are not counted as signals.
- **`lte_scan` never splits a tick.** When the quote read hits `batch_rows`, the last (possibly unfinished) timestamp is left whole for the next pass instead of being skipped. A single tick bigger than the limit is read as before and counted as `tick_split`.
- **`LTE_ST["last"]` / `["count"]` stay small and the cap is per calendar day.** The count key is now `(strategy, market, local day)`; the restart loader counts rows since local midnight (it used to count a rolling 24 hours). `lte_trim` (hourly, from `lte_prune`) drops markets idle for a day and caps older than yesterday.
- **`fal_filter` `hits`** ignores a bet with no id (None or empty).
- **One skip record a day** when both the graduated share and the regular filter leave the same bet out: `_skipl_bet` uses one key for both filter reasons, first reason stands.

Tests: `t_live_recorder.py`, `t_live_entry_shadow.py`, `t_knob_graduated.py`.

### Live recorder: status line in the engine log (#1100; visibility only)

Pete could not tell from the Air's logs whether the live recorder (`live_ticks.db`) was writing. The engine now logs one plain line about it.

- **Every 5 minutes, only while the recorder is on:** `live recorder: <status text> rows_last_5m=N drops=N errors=N held_games=N unheld_games=N db_mb=N`.
  The status text is the same sentence the full-auto card already shows (without the lead and the final period). `rows_last_5m` is the rows written
  since the previous line; `drops` and `errors` are totals since the engine started; `held_games` / `unheld_games` are the games the last target pass
  recorded through held / watched markets and through unheld samples; `db_mb` is the file with its `-wal` and `-shm`. No dollar amounts.
- **Start and stop:** one line when the recorder starts (`live recorder: started`), one when it stops, and one when the master switch turns it off
  (`switched off; nothing is being recorded`); nothing more is logged while it is off, and a switch back on logs a line straight away.
- **Where it runs:** at the end of the recorder's existing writer-thread loop (`lr_log_status`); no new thread. It reads the recorder's own counters
  and its own status read only: no Kalshi call, no lock, no price cache, no money path. It never raises.
- **Full-auto card:** unchanged. The card's recorder line (`faRecorder`) already shows the same status sentence from the recorder's own file, so it is
  not blank.
- **Tests:** `tests/suite/t_live_recorder.py` section 22 (line format, 5-minute throttle on a fake clock, off / on transitions, bad state never raises,
  runs with every sale lock held and calls no money function).

### Test date-dependence audit, second pass (#1090, #257; test only)


Audit of `tests/suite` for tests that depend on the real date, time, weekday or season, and could fail on a future date. No engine, watcher or web-app change; one test changed.

**How it was checked.** All 372 engine tests (`t_*.py`) were run in the normal harness (`CHECK_GROUPS=engine`) with a faked clock (`time.time`, `time.localtime`/`gmtime`/`strftime`, `datetime.now`/`utcnow`/`today`, `date.today`, and file modification times shifted to match), `TZ=America/Los_Angeles`, started at: 2027-01-01 00:00:10 Pacific (year rollover), 2027-03-14 01:59:50 Pacific (DST starts 10 seconds later), and 2027-09-09 16:30 Pacific (NFL season start). A second sweep ran the 218 tests that read the real clock or the panel day, each started 8 seconds before: the winter and summer panel-day rollovers (12:00 / 11:00 UTC), Pacific midnight, the DST jump, the Monday-night to Tuesday NFL week end, and 2028-02-29. Ten date-sensitive page tests (`test_realdate`, `test_today_results`, `test_settled`, `test_oddscredits`, `test_moneyrefresh`, `test_toast_coord_201`, `test_ux_polish_194`, `test_gamedetail_api`, ...) were run the same way with the browser's clock set too, at 2027-01-01 and 2027-09-09.

**Result.** Hard-coded dates in tests (about 120 files carry 2026 dates) are fixtures: nothing aged out at those instants. One real date-dependence found and fixed:

- `t_sbgate.py`: `build_panel` reads the real clock, so a run that straddled the 04:00 Pacific panel-day rollover (11:59:52 UTC in winter, 10:59:52 UTC in summer) built the ungated and gated panels on two panel days and "a subset of the ungated panel" and "the bets under the bar are gone" failed (same class as #938). The test now waits out a rollover that is under 90 seconds away before taking `now` (at most 90 seconds, a few times a year). Passes at all the instants above.

**Not date bugs (harness artifacts of faking time, left alone).** Faking `time.time` without moving file times made five file-age tests fail until file times were shifted too; `t_moneyflag`'s `os.utime(.., (1, 1))` is incompatible with a shifted clock; `test_record_ui` fails with the browser clock installed even at the real current time. `t_auto_ride_replay` failed in 4 of 6 boundary runs started together (6 runs at once) but passed in 12 serial or 4-at-once reruns at the same instants, so it looks load-sensitive (it floors `NOW` to the hour); not changed, worth a watch if it flakes on CI.

### Clean-ups 2 after release 180 (#1085, #254)

**Section:** the per-game chooser's trial budget, the H4 live_q_stack shadow columns and report

Small, behaviour-preserving fixes from review. No decision, gate or threshold changes, and no version bump.

- **Trial budget count under the lock.** `chooser_grad_budget_ok` read the saved act count and the unsaved approvals outside `GRAD_LOCK`, so a refresh landing
  between the two reads could pair an old count with already-flushed approvals. A new helper, `chooser_grad_count`, returns both together under the lock.
- **Failed read fails closed.** `chooser_grad_refresh` read the week's rows with `store_rows`, which returns an empty list on a failed read, so a database hiccup
  published zero spend and zero acts and opened the budget. It now uses `store_rows_strict`; on a read error the refresh keeps the previous spend, act count
  and limit (the slice is still switched off for that pass, as before) and the next good read recovers.
- **H4 spread by family.** EuroLeague is in the basketball family. The shadow hook returns nothing for the `other` family (soccer, tennis, UFC) instead of
  using a spread of 1.0 that was never fitted.
- **Failed shadow-column add is told once.** `_lqs_add_columns` adds quietly; it now prints one console note per pass when an add fails.
- **Report join.** `tools/live_q_stack_report.py` opens its files with `Path.as_uri()` plus `?mode=ro`, joins a market to its game by the event's two team codes
  read exactly (engine event reader and aliases) instead of a substring test, and `events_not_joined` now counts events with no market that found a game.
- **Guard.** `t_review_followups_176.py` also checks that `_lqs_add_columns` adds every column through `_add_column`.
- **Tests.** `t_post180_cleanups.py` (count helper, failed read keeps totals), `t_live_q_stack.py` (families, hook for the other family, one note, flush after a failed add lands
  the old insert, exact join, the vacuous flush check replaced), `t_review_followups_176.py`.

### Post-178 cleanups (issue #232)


Small cleanup after release 178. Wording and one housekeeping change only; no order, price, cap or switch is touched.

- `smartCheckLine` (`watcher/spa/live.js`): the cut/hedge line now ends "but per-game cut and hedge decisions are turned off", matching the
  Settings switch name (`chooser_cuthedge`, "Per-game cut and hedge decisions"). Display only. `test_card_verdict_line.py` updated.
- `FAL_NOT_WIRED` (`nfl_combo_planner.py`): the slate allocation practice run reason is plain English (no `slate_feed` key, no "slate gate
  says QUALIFIES"). Text only.
- `chooser_ask_gate`: now saves the account-wide ask list with entries older than an hour dropped, exactly as the old gate does. It never
  touches the combo's old-rule list (`by[t]`, `low[t]`). No decision changes; the list just stops carrying expired entries until the next ask.
- Known, unchanged: nominated asks are counted in the account-wide hourly total and in their own per-combo list (`ch_asks`), not in the old
  rules' per-combo list, so one combo can see up to 15 nominated plus 20 old-rule asks an hour. Left as designed.
