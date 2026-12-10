# Post-release-184 follow-ups for live entry trading (S2)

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
