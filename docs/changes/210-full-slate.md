# Full-slate combo and its exit policy (issue #210)

**Section:** Buying (panel combos) and Selling

Pete asked for "a single bet on a full slate of the week's games on NFL" that goes live now, with careful thought about selling early to
lock in profit. This ships as its own bet type, "Full-slate combo", behind the kill switch `CFG["fullslate"]` (default ON, Mac only; the Pi
never trades). Settings shows one read-only line: "Full-slate combo: covers N of M games, still alive / sold or settled / lost" (no money).

**The bet (`fullslate_make`, `fullslate_pass`, `fs_fit`, `fs_quote_gate`).** One combo per NFL week, one leg per game, the likelier side
by calibrated chance (`calib_fair`), ranked best first. A game is skipped (and why is kept) when it has started, a side is unpriced or has no
sportsbook line (stale), a side has no bid or an ask of 100c (one-sided), or its kickoff time is unknown. Fewer than `FS["min_legs"]` (6)
usable games means no bet. Leg cap: Kalshi declares no cap on the NFL combo collections, so the engine ceiling `FS["max_legs"]` = 16
applies, trimmed further by any cap `combo_rules` reports (`fs_fit`). When games are dropped it is labelled "covers N of M games". It reuses
the real RFQ quote and the existing claim-before-buy path (`_buy_panel_bet`; an unknown outcome becomes "check", never retried, rule 8). It
never buys unless model chance x payout after fees is positive, and the real quote must be at least 1% over fair (`fs_quote_gate`).
Full auto must be on.
- **Week key from the games.** The one-per-week claim key is the Monday ending the week of the EARLIEST open game's kickoff, never the
  clock's week; any game kicking off after that week ends is dropped. A Monday-night slate can never be claimed under the wrong week.
- **Kickoffs checked twice.** `fs_kick_why` runs right before the claim and again right before the order is accepted: every game must be
  ahead by `FS["kick_margin"]` and its kickoff time must be known, or nothing is bought. The plan is only trusted for `FS["pool_age"]`
  (2 minutes); the watcher refreshes it (`fs_refresh_due`) from fresh prices.
- **Stake.** `min(PANEL_OWN_MIN, normal size)`: the panel's own smallest bet, the smallest share of all. It books as panel mode `real#fs`,
  so the daily cap, max open bets, bankroll, loss limit, streak brake, Pause and FaShareGuard count it. Full auto's share book is updated
  only after the claim held.
- **Identity first.** Before the order is accepted, the Kalshi market is written to the claim row (`fs_record_identity`); no market, no
  order. `fs_tickers` / `fs_identity` read the claims whether or not the switch is on; a held ticket whose identity cannot be read is
  frozen out of automatic sales when it is a long shot (fail closed), so a database error never sells it as a normal combo.
- **Order path.** The sale and any accept for this ticket use zero retries and no Flexible price (`_CASH_CTX.fs`), and the line is the net
  line grossed up by the fee (`fs_gross_line`), so a retry can never accept a price the policy did not clear. No hedging: no new buys
  other than the one stake.

**The exit policy (`fs_exit_decision`, pure; `fs_cand`, `fs_probe`, `fs_recheck` in `auto_sell_now`).** One rule, evaluated per ticket (no
global let-it-ride): sell the whole position only when the net-of-fee REAL bid beats holding by an error margin, otherwise hold.
- Value of holding `v` = chance of winning the rest (live leg chances) x payout. Margin = `err_leg` (1% per leg, bounded 0.5%-5%) x legs
  left x (1 + 0.25 x games in play), clamped to 3%-15%; never under the buy gate's own edge.
- Sell iff the bid is fresh, two-sided, above zero, the state is not ALIVE_EARLY (under half won and more than 3 legs left), and
  bid >= max(v x (1 + margin), cost x 1.02). Below the line: hold, with a plain reason. No tranches, no bank-the-stake, no
  certainty-equivalent haircut: a sale only happens when it is worth more than riding on the numbers.
- Only a REAL offer sells (the estimate only decides whether to ask, `fs_probe`, throttled at `FSX["ask_gap"]`), rechecked on that real
  offer (`fs_recheck`); subject to Pause, can_trade, the salebar and auto cash-out. Every reason has no dollars. A sale gap is stored in
  the database (`fullslate_exit`), so a restart cannot repeat it.
- Evidence: every decision is logged in `fullslate_exit` (ratios only) and `fs_exit_settle` later fills what holding would have done.

**Simulation (`tools/fullslate_exit_sim.py`, 20,000 weeks of 14 games at 55-78% each, buying edge 1%).** The whole ticket wins in 0.33% of
weeks, so it is a lottery ticket: holding loses the whole stake in 99.7% of weeks. Per 100 cents staked, bids at 88% of fair before kickoff
and 82% live:
- Before (old tranche/bank/CE rules): -18.4 c (policy) against hold +2.7 c: the old rules gave up about 21 c per 100 c of staked value.
- After (this net-of-fee margined rule): +2.7 c, equal to hold, because it almost never sells at realistic bids. Same at 95/92 and 82/76.
- At 100%/100% bids (a market paying full fair): -0.2 c, sells in 0.1% of weeks, and the sales it makes beat holding that part.
- At 104%/104% (a premium bid): -0.3 c versus hold +2.7 c; the policy sold in 0.6% of weeks, risk-adjusted -57 c versus -69 c for hold.
- "Sell at the first profit" costs -18.4 c / -12.0 c / -23.9 c at the three discounts: any early sale at a real-world discount loses.
Expect the real bet to lose most weeks; the policy's job is to sell only when the market overpays.

**Caveats.** The ticket is a long shot (about 0.33% to win all 14 legs; ceiling 16 legs). The EV gate often skips (Kalshi usually quotes
under fair); real bids run at roughly 82-88% of fair, so the exit policy will usually hold to the end; full auto must be on; the stake
counts against the panel budget; the salebar can block a sale.

**Tests.** `t_fullslate_buy.py` (leg cap, skips, one-sided books, Monday cross-week, kickoff refusal, identity before order, stake,
caps, Pause, Pi, one per week, fail-closed, kill switch) and `t_fullslate_exit.py` (scenario tables, random-state invariants, mutants,
the real `auto_sell_now` path, retries 0 and the grossed-up line, identity failures, no hedging, no dollars in any text).
