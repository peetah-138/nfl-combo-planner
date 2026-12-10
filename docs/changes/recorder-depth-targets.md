# Live recorder: top-of-book depth and unheld in-play games (recorder only)

**Section:** Live recorder (measure only; `CLAUDE.md` "Live recorder", doc `docs/design/in_game_trading.md` sections 5.4 and S0b)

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
