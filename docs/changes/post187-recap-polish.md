# Post-187 recap polish (display only)

- The amber "Not sure, check Kalshi" tag (`.tag.warn`) now has its own rule in `watcher/spa/app.css` using `--livebg` / `--live`; light mode uses `#92400e` text for contrast (about 6:1). Before, only the old server page had the rule (the SPA base `.tag` was amber by luck, but low contrast in light mode). CLAUDE.md already says amber, which is now true.
- Yesterday card: when every bet is still settling it shows "N bets still settling" with no P/L number. The 8am push says "N still settling" in that case instead of staying silent, and adds the settling count when some bets did settle.
- Summary pieces ("6 up ·", "1 down ·", "1 still settling") are each nowrap, so a separator cannot dangle alone on a phone.
- Yesterday P/L is plain text, no count-up tween (standing rule: dollar amounts never count up).
- The streak in `recap()` now skips modeled combo wins (no recorded payout, no ledger match), matching the total.
- Not changed: a combo bought on an earlier panel day that settles yesterday is counted on its panel day (known gap).
- Other dollar figures that still carry `data-num` (the shared roller already skips the count for dollar text via `Motion.isMoney`, only a flash plays; not changed here): moments.js sold sheet amount, results.js P/L and best, scoreboard.js P/L, sell_single.js "You'd get", build.js (`ps:`, `pn:ev/lo/hi`, `bf:`), stake.js, combo.js (`do:` offer), live.js (`h:dl`, change `$` pieces).
