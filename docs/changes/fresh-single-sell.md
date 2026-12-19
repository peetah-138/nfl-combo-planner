### Fresh-book automatic single sale (MONEY PATH)

**Section:** Smart Sell for singles (`smart_sell_singles`, `sell_single_now`). Kill switch `fresh_sell_off` (default False = on; True, junk or an unreadable settings file = exactly the old behaviour).

**Why:** On Dec 18 an automatic single-market sale failed 5 times with "0 sold" over 11 minutes. It priced the fill-now order off the saved single-market bid (`SINGLES["mk"]`, up to `SINGLES_SELL_AGE` = 180 s old) while the real book had moved below the limit. The manual `single_sell` path already re-reads the book first; the automatic path did not.

**What changes (only the automatic single sale, right before `sell_single_now`):**
1. After every existing gate (decision, thin-market check, backoff, caps, sale bar), ONE `book_depth(ticker, max_age=0)` read (the same helper the live entry exit ladder uses; its own 10 s timeout) prices the order from the fresh bid on the side held. One read per attempt, no loop.
2. `fresh_single_sale` returns nothing to send (the pass just looks again later) when the fresh book has no bid, is wider than `LIVE_SPREAD`, or the limit's value after fees is under the sale's own floor (the threshold `single_sell_reason` returned, so take profit / smart / lock-in / cut-loss lines are never undercut), or, for a bars-spring sale, under what was paid.
3. A refused or "0 sold" try steps the NEXT limit down 1c per earlier refusal of the same sale (`SELL_FAILS[...]["n"]`), so 0, 1 or 2c in practice (the 3-failure wait resets the count; `FRESH_SELL["max_c"]` = 4c is only the outer bound), and only while the floor above still holds.
4. If the book cannot be read (or an account 429 cooldown is running: no extra read), the saved price is used exactly as before.
5. Pause, a hands-off marker and a manual sale are re-read AFTER the book read; any one of them sends nothing.

**Kept as is:** reduce-only, IOC, the `check:` outcome is never resent, the existing 3-failure backoff (`sell_backoff_note`), the daily cap, Pause. Combo sales and the live entry ladder are untouched.

**429 pressure:** at most one extra book read per actual sale attempt (not per pass), none during a cooldown, none while a sale is backed off or no sale rule fires.

**Switch** in all six places: engine `SHARED_KEYS`, `WATCHER_SYNCED`, `CFG` default and the engine's `switch()` row; watcher `SYNCED` and `SET_KEYS`; `watcher/spa/settings.js` `tgl()` row.

**Tests:** `tests/suite/t_fresh_sell.py` (end to end with Kalshi faked, plus 16 source mutants).
