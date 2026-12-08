# Full-slate combo and its exit policy (issue #204)

**Section:** Buying (panel combos) and Selling

Pete asked for "a single bet on a full slate of the week's games on NFL" that goes live now, with careful thought about selling early to
lock in profit. This ships as its own bet type, "Full-slate combo", behind the kill switch `CFG["fullslate"]` (default ON, Mac only; the Pi
never trades). Settings shows one read-only line: "Full-slate combo: covers N of M games, still alive / sold or settled / lost" (no money).

**The bet (`fullslate_build`, `fullslate_pass`, `fs_fit`, `fs_quote_gate`).** One combo per NFL week, one leg per game, the likelier side
by calibrated chance (`calib_fair`), ranked best first. A game is skipped (and why is kept) when it has started, a side is unpriced or has no
sportsbook line (stale), or the book is one-sided. Fewer than `FS["min_legs"]` (6) usable games means no bet. Leg cap: Kalshi declares no
cap on the NFL combo collections (`size_max` is 0/undeclared), so the engine ceiling `FS["max_legs"]` = 16 applies, trimmed further by any cap
`combo_rules` reports (`fs_fit`). When games are dropped it is labelled "covers N of M games". It reuses `slate_combos`/`value_combos`, the
real RFQ quote, and the existing claim-before-buy path (`_buy_panel_bet`; an unknown outcome becomes "check", never retried, rule 8). It
never buys unless model chance x payout after fees is positive, and the real quote must be at least 1% over fair (`fs_quote_gate`); otherwise
it skips and says why. Full auto must be on. Stake: `FS["share"]` (0.35) of the normal base share, so smaller than any normal combo, at
most ONE per week per league (`fullslate_claim`, claimed before buying). It books as panel mode `real#fs`, so the daily cap, max open
bets, bankroll, loss limit, streak brake, Pause and FaShareGuard count it as one unit; `game_exposure` reads only the "real" row so the
ticket (which touches every game) does not starve other bets. Shadow rows go to `fullslate_plan` (plan versus bought, write-only).

**The exit policy (`fs_exit_decision`, pure; `fs_cand`, `fs_probe`, `fs_recheck` in `auto_sell_now`).** Decided per evaluation, per ticket (no
global let-it-ride). It sells only to LOCK PROFIT (never below cost; the loss-cut, stop-loss and plan rules skip this ticket). Inputs: legs
left and their live win chances, the net-of-fee REAL bid (`combo_sale_net_info`), games in play, fresh scores, two-sided books, an optional
hedge. V = chance of winning the rest x payout; certainty-equivalent CE = V x (1 - tol), tol = min(floor_margin 8%, lam x (1 + 0.25 x
games in play) x kappa 0.06 x (1 - chance)). `lam` is the one risk-aversion number, clamped to [0.25, 3.0]; a long shot gets the bigger haircut.
- ALIVE_EARLY (under half won, more than 3 legs left): hold.
- MIDWAY (half or more won): hold under 2x cost; bid over V sells 50%; bid between CE and V sells 25%; below CE only the "bank the stake"
  rule (bid at least 3x cost and giving up at most 25% of V) sells a tranche that returns the stake plus 10% (rounded up to a 5% step).
- LATE (3 or fewer left): bid over V sells all; between CE and V sells 75%; a hedge that beats selling (`hedge_for`/`hedge_beats`) is chosen
  over a low bid; else ride.
- FINAL (last game live): no hedge, no bank rule; over V sells all, at V less 2% sells half, below that rides.
- Never a sale on a stale score for a game in play, a one-sided book, no bid, or a bid not at least 2% over cost. Tranches are 5% steps,
  at least 20%, keeping a remainder to ride; a second tranche waits `FSX["gap"]` (5 min). Sales go through `auto_sell_now` unchanged: only a
  REAL offer sells (the estimate only decides whether to ask, `fs_probe`), rechecked on that real offer (`fs_recheck`), subject to Pause, can_trade,
  the salebar and auto cash-out being on. Every plain-English reason ("Selling 25%: 11 of 14 games won, lock in profit now") has no dollars.
- Evidence: every decision is logged in `fullslate_exit` (ratios only: bid versus cost, bid versus value) and `fs_exit_settle` later fills
  `out` (won/lost: what holding would have done), so `FSX` numbers can be tuned through the existing evidence gate. No calendar gates.

**Simulation (`tools/fullslate_exit_sim.py`, 100,000 weeks of 14 games at 55-78% each, bid 88% of fair before kickoff / 82% live).** The
whole ticket wins in 0.33% of weeks (about 0.65^14), so it is a lottery ticket: holding loses the whole stake in 99.7% of weeks. Per 100
cents staked: hold -2.5 c (noise; true value near +1 c, SD 1,800 c), sell-at-first-profit -18.9 c (SD 59 c, profit in 66% of weeks), the
policy -18.4 c (SD 480 c, profit in 5.7% of weeks, sold something in 5.7%). Risk-adjusted (log utility, stake 2% of bankroll): hold -69 c,
policy -34 c, first-profit -19 c. So: the policy beats holding to the end on risk-adjusted terms, equals first-profit on average, and keeps the
long-shot upside, but first-profit is smoother, and ANY early sale costs the 12-18% market discount plus the fee on what it sells. At
bids of 95% / 92% of fair the policy is -12.3 c versus -12.5 c; at 82% / 76% it is -17.1 c versus -24.1 c. Expect the real bet to lose most weeks.

**Caveats.** The EV gate skips often (Kalshi usually quotes under fair); real offers run at roughly 82-88% of fair, so most sales happen
via the bank-the-stake rule or when the bid nears fair; the salebar can block a sale.

**Tests.** `t_fullslate_buy.py` (leg cap, skips, negative EV, caps, Pause, Pi, one per week, fail-closed, kill switch) and
`t_fullslate_exit.py` (scenario tables for every state, 6,000 random states of invariants, mutants, the real `auto_sell_now` path, kill-switch
identity for a plain combo, no dollars in any text).
