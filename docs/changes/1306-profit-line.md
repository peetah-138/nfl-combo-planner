# Per-game profit line: the profit multiple moves with the game (issue #1306)

**Section:** Selling (bars spring, `harvest_spring` / `harvest_post`, the spring self-brake)

Smart sell's profit multiple (`floor` x cost: 1.5x to start, a league's own 1.2-2.0 once tuned) was the one global number still standing on top of the
live harvest. A live single the posterior already said to sell could still be refused for not being 1.5x what was paid, and above about 66 cents a
single could never sell at a profit at all. Now, for a LIVE single that `harvest_post` approves (graduated SELL share, fresh score in play, two-sided
narrow book, net after the order's rounded fee at least cost, posterior margin), the multiple moves from the league's own number toward the cost floor
(1.0x cost, `PL["lo"]`) by a share `w = PL["w0"] + (1 - PL["w0"]) * evid` (`w0` 0.5 on day one, 1.0 on full pooled evidence; `evid` is `lv_evidence`, the
same pooled evidence the live cut and harvest use). `profit_line_floor` is pure and bounded: the result is always in [1.0, the league's own multiple].

The spring self-brake (#1266) shrinks the move: `spring_brake_extra` > 0 scales `w` down to a floor of `PL["brake_keep"]` (25%) of itself at the brake's full
tightening. The brake adjusts the line; it never switches it off. The sale is tagged in `SPRING_HIT` (so `sell_log.spring` and the brake see it) only when
the old multiple would NOT have sold it (a pure re-run of `exit_policy` with the old floor).

Never touched: `exit_policy` itself (pure, shared with Smart Buy's simulator and paper passes), the cost floor, Pause, the daily cap, the outer limits, fresh
score, in play, two-sided book, fail-closed reads. Display (`track=False`), the manual-Sell warning, paper cap passes and "sell more" never see it; only
the live seller asks. Any error or doubt = the league's own multiple. `harvest_spring` is now a one-line wrapper over the new `harvest_post` (returns the
posterior dict or None) so the existing q-path is unchanged.

**Kill switch `profit_line_off`** (Settings, default False = on; True, junk, unreadable settings, the backup copy, or the bars spring switched off = the
league's own multiple), wired in all six places (CFG default, `SHARED_KEYS`, the engine's `WATCHER_SYNCED`, the Settings switch, the watcher's two lists,
`settings.js`). The proof board's spring card (`spring_brake_view`) carries one plain line about it (`profit_line_words`).

Honest expected effect: the multiple is lowered only where the harvest already approves, and it binds on a large share of the price range, but real profit
is unmeasured until spring-tagged sales settle. Singles have returned about -15% so far, so nothing on the buy side was loosened.

Tests: `t_profit_line.py` (switch semantics incl. the real settings reader, pure multiple bounds and monotonicity, end-to-end through
`single_sell_reason`, 600 random states, 13 mutants). `t_bars_spring.py` fakes now keep the profit line off so it still pins the older harvest alone.

ROADMAP: none
