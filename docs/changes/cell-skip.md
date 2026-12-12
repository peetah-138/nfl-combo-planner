# Cell skip: Full auto stops buying from clearly losing league and bet-type cells (north-star PR 8, MONEY, skip-only)

**Section:** Full auto, Settings

Full auto now leaves out a new bet when its cell (bet type, league: for example NBA combos) has a clearly losing settled record. It can only leave bets out. It never adds a bet, resizes one, loosens anything, or touches your limits, the manual panel, or any sale.

- **Evidence:** the ledger (Kalshi's own fills and settlements), newest 150 settled bets from the last 90 days per cell. Net = `back - cost`. **Fee finding:** the ledger's `cost` already holds every fee (buy, sell and settlement) and `back` is the gross sale plus payout, so `fees` and `sell_fees` are NOT subtracted again; doing so double-counts them (it turned, for example, the NFL combo cell from about -32% into the -52% a quick query showed). The real returns on the Air at build time were about NFL combos -32%, NBA combos -44%, NHL combos -22%, college basketball combos -11%, mixed combos -17%, college basketball singles -28%, NFL singles -47%.
- **Rule:** a cell is skipped when it has 20 or more settled bets on 5 or more different days, a negative return, and the upper end of a day-clustered one-sided 95% range is still under -2%. Today that is only NBA combos (return -44%, upper end -20%); the other losing cells have too much spread (a 15% win rate swings a lot) to be "clear" yet, and they join automatically when the record firms up.
- **Recovery:** a stable 10% share of a skipped cell's bets (a hash of the bet id, not random per pass) still goes through so the cell keeps producing results, and rows age out of the 90-day window. The table is re-read every 10 minutes, so a cell leaves the list as soon as its range no longer clears.
- **Scope:** combos and singles/lines in the Full auto buy pass only. Early (resting) entries, killer deals, the manual panel, ideas and all sells are untouched.
- **Fail closed:** a bet whose own check fails is left out. An unreadable ledger keeps the last good table for up to 6 hours, then skips nothing (the old rule); it never skips on a guess.
- **Kill switch:** `cell_skip_off` (Settings, default False = on; True, junk or an unreadable settings file = off = exactly the old behaviour). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`), the phone `switch()` and `settings.js`.
- **Logging:** one console line with a count; no dollars or balances.
- **Tests:** `t_cell_skip.py` (switch and registration, the maths on the fee-semantics case, skip-only subset scan, recovery share, fail closed, mutants).

ROADMAP: none
