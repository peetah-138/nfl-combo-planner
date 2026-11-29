#### Full-auto badge on bets

**Section:** Full auto (display only)

A small "Auto" chip (robot glyph, tooltip and screen-reader label "Bought by full auto") marks bets full auto bought: Live
rows (singles and combos), the combo page, and Results history rows (and the by-bar list's rows). It reuses the bet-wording
files (`betlabel.js` `faChip`, `betlabel.css` `.fa`), has a fixed pill size like the "You, on Kalshi" chip, and follows the
design tokens in dark and light.

**How a bet is known to be full auto's (nothing new is recorded, no purchase code touched).** Full auto already writes the ids
it chose into `combo_fullauto.json`'s ledger (`bets`, keyed `day|id`) before approving. `fa_bought_tickers()` (engine, just
above `_fa_stamp`) walks the real panel rows, follows `swap_of` chains (a bet swapped in for a full-auto bet is full auto's),
and returns the market tickers of bets that were actually bought (`state == "bought"`). A market that also has a bought bet
that is not full auto's is left unmarked, so a hand-bought bet is never labelled. Bets bought before the ledger existed, or
with an unreadable ledger, get no chip (never guessed). Kept 30 s; never raises; writes nothing.

The watcher puts the list in the Live payload and in `/app/api/results` as `fa` (`fa_tickers()` in `combo_watcher.py`); the
page marks a row when its ticker is in it. Not done: push notifications (the "Panel bought" text is built in the buy path,
which this change does not touch) and the closed-bet detail page (no header chip there yet; its Results row has one).

Never touches: buying, sizing, timing, selling, Pause, caps, rule 8, any order.

Tests: `t_fa_badge.py` (ledger, swap chain, never-bought, hand-bought twin, no ledger, unreadable, cache, nothing sent),
`test_fa_badge_ui.py` (390x844, dark and light, Live rows, combo page, Results, no chip without proof, no sideways scroll).
