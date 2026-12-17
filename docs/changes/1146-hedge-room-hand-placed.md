# Hand-placed combos are exempt from Full auto's hedge room (follow-up to #1146)

**Section:** Selling / hedge budget (old auto-hedge `auto_hedge`, Full auto's daily room). Money path: it only STOPS a cap from blocking a hedge, never buys anything new.

PR #1146 made the old auto-hedge fit Full auto's whole daily `room` while Full auto is ON, and noted the side effect: hedges on Pete's own hand-placed combos were
limited too. Now `old_hedge_room_ok(cost, fresh=None, ticker=None)` skips the room check for a combo that is PROVABLY hand-placed (`_hedge_hand_placed`): it has a
real panel bet, Full auto's ledger (`bets`) is readable and not empty, and no Full auto bet or swapped-in bet (`_ap_fa_tickers`) shares its market. Both checks in
`auto_sell_now` (board price and fresh order-book price) pass the combo's ticker.

**Fails closed.** No ticker, an unknown ticker, a market bought both ways, a swap of a Full auto bet, an empty, missing or damaged ledger, or any unreadable read all
mean the room still applies, exactly as in #1146. Full auto OFF is unchanged.

**Not changed.** The hedge cap (`hedge_cap_now`, still checked first), the hedge guards, the hedge spend count (a hand-placed hedge still counts in Full auto's
spent-today and so still uses up room for Full auto's own bets), Pete's outer limits, Pause and the daily cap. No new automatic buying, so no kill switch.

**Tests.** `t_hedge_hand_placed.py` (engine group): 13 cases plus 7 mutants (each guard removed, the matching case must fail). `t_hedge_hardening.py` is unchanged and passes.
