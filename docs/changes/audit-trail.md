# Per-bet audit trail (record only)

Issue: #1371.

## What it is

Every bet the app makes now gets one row in a new history table, `audit_trail`, so a later look can answer "why did we make this bet, what did the books and Kalshi think at the time, which checks did it pass, and how did it end" by kind of bet and by exploration share. A small read-only report, `tools/audit_trail_report.py`, prints counts, win rates and cents per contract by kind and by exploration versus normal.

Nothing decides from it. No buy, sale, size, gate or learner reads the table, and `tests/suite/t_audit_trail.py` scans the engine to keep it that way.

## What a row holds

- Kind: combo, single, full slate, double down, live entry (from the panel mode and the bet's own marks), the league, the number of legs, the origin and the engine's reason text.
- Price paid in cents per contract, and the order book at the buy (best bid, best ask, gap) from the cached book, kept only when it was read within five minutes of the buy; the column `book_lag` says how far. A combo keeps the widest leg gap and the product of the legs' mid prices.
- Three chances side by side: our model's, the books' devigged consensus (the legs' `fair_book`, now kept on each leg of a candidate) and Kalshi's (the legs' prices and mids). A leg the books do not list leaves the consensus empty.
- Which checks it passed: combo edge (`pass`, `through-bar`, `through-longshot`, `held-*` for a bet the check would have left out, `exempt`, `off`), the skipped-cell check, the closing-price veto (read from its cache, never recomputed) and, for live entries, the brake state (halvings and closed trades). `explore` is 1 when the bet is in the small share that a skipping check lets through so evidence keeps coming.
- The exit: `settle` (held to the end), `sold`, `stop` (a loss cut), `hedged` or `open`, with the exit price, what holding would have paid and, for sales, the regret (held minus sold, in cents per contract). Net is before fees.

The checks are re-judged with the same pure functions when a bet is first seen (a few minutes after the buy), not stored from the buy path, so the buy path is untouched. The chooser's own exploration source is about sales, not buys, and is not part of `explore`.

## Safety

- Kill switch `audit_trail_off`, default False = on. True, junk or an unreadable settings file = off (nothing is written and no table is created). Registered in all six places: `SHARED_KEYS`, the engine's `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, the settings page toggle, and the settings defaults (`CFG` and the engine's `switch()` rows).
- Written by the watcher after the panel pass and outside the odds lock, wrapped in its own try. Every failure is swallowed; it makes no network request and never blocks.
- Bounded: at most 150 new rows a pass, rows older than 180 days or beyond 20,000 are trimmed hourly.
- No dollar balance, stake, key or identity is stored; prices are cents per contract.

## Files

`nfl_combo_planner.py` (recorder block "audit trail", the `fair_book` leg key and the six switch places), `watcher/combo_watcher.py`, `watcher/spa/settings.js`, `tools/audit_trail_report.py`, `tests/suite/t_audit_trail.py`, `tests/suite/t_audit_trail_report.py`.
