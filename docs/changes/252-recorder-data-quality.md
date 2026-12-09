# 252 - Live recorder data quality

Follow-up to 251. The recorder is still measure-only: it takes no money lock, writes nothing into the price caches (PRICE_SEEN, BOOK_DEPTH,
PRICE_WATCH), never starts the shared cooldown, and changes no decision or threshold.

## What changed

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

## Coverage: watcher engine vs hub engine

The watcher process holds two engine copies, E (the live loop that trades and fills ACCT_POS, PRICE_WATCH and SCORES_BY) and H (the shadow /
standing-orders copy), and the web app (Combo Hub) is a separate process with its own engine whose account reads go through the hub into E. The
recorder is started only in E (`E.lr_start()`, not on the Pi). H and the hub's engine do not run it and their caches are not recorded. All
copies read the same legs file next to the engine, so held combos are covered only through legs already in that file (the combo's own market is
never recorded; a combo whose legs are not cached yet is skipped until they are).

## Data

`lt_game` gains `poss_side text`. `tools/live_ticks_report.py` is unaffected. No dollar amounts are recorded or shown.
