# Post-release-214 hardening: one account read per pass, standing-order status fixes (issue #1413)

**Section:** Standing orders (maker) and the panel's overlap guard

All changes are stricter or equal: no new buys, no sizing change, no new switch.

- **One read per pass.** `killer_overlap` takes the pass's `memo` dict and now keeps the pass's one read of Kalshi's positions and combo record in it (`_pass_read`, `POS_MEMO_SECS` = 45), not only a failed read. `maker_pass` and `panel_exec` therefore read each once while the reads succeed, instead of once per resting order or per bet, so a single 429 or the 60 s `POS_COOL` cooldown no longer cancels every resting real order that then reposts. The memo is created inside each pass (never shared across passes) and `pass_reads_forget` drops it after the pass places an order (a standing order posted, or a panel bet claimed before `_buy_panel_bet`), so the next check reads again. An unreadable read still fails closed exactly as before (orders cancelled / bets wait).
- **`maker_pass` status branch** (`_maker_sync`): an `executed` order with a zero or missing count is recorded as filled in full (its size) with the fill alert, not as cancelled.
- **`maker_cancel`**: a DELETE that answers 404 with an unreadable status read stays `posted` and is retried; only the status read's own structured not-found (`KalshiRefused`, status 404, code `not_found` / `order_not_found`) counts as gone. Bare 404s and loose text never do.
- **Sweep**: a `posted` real order whose kick has passed is status-read (and cancelled if still resting) even when its ticker is no longer on screen, so a row whose cancel failed is not counted forever.
- **`panel_add`**: the saved Add anyway (`over_ok`) widening only covers games of the items added in that call.
- **Wording**: `BALANCE_UNREAD_MSG` no longer claims it retries on its own (nothing retries an Approve); it says to pull to refresh and tap Approve again. Text only.

Tests: `t_maker_resting_overlap.py` (scenarios and mutants for each standing-order change; the `or True` assert is gone) and `t_panel_overlap.py` (reads per pass, re-read after a buy, widening; mutants).

ROADMAP: none
