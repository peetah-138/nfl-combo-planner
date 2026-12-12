# Live entries and resting sells sized from evidence, not fixed shares

**Section:** Live trading (live entry trade and resting take-profit sells)

The problem. Live entry trade (LTT) and resting take-profit sells (RTS) used fixed sizes: a 1% stake, a flat 10% spend share, 20% open share, 25 entries a week, and for RTS 3 waiting sells, a 5% share and 1 contract. Those numbers never moved whatever the record said.

What changed. One number, the scale (between 0.05 and 1), is worked out from the pooled posterior win chance and its sample size (`sz_scale`). The observed win rate is shrunk toward 0.5 by 10 pseudo-trades, so a short lucky run does not look like a record. From 0.5 up the scale rises smoothly from the day-one size (0.25) to 1 as the chance and the count (full weight at 40) grow; under 0.5 it falls smoothly from 0.25 toward the 0.05 floor. It is never zero and never a switch: bad evidence shrinks every size, good evidence lifts them again, with no hard stop and no calendar pacing.

LTT (`ltt_scale`, `ltt_slice`, `ltt_limits`, `ltt_stake`, `ltt_floors`): the shadow record's wins and the live tally's wins (each live trade counts 3 times, real fills outrank the shadow) feed the scale. A mean net under the margin shrinks it, and a negative live average halves it once per 30 closed trades (at most 3 times). The scale sets the stake (2x the old 1% at full scale, never under the smallest $2 bet), the entries per market and game, the daily spend share (2% to 20%, never over the old 25% hard cap), the open-bet share (5% to 30%), the share of nominations taken (5% to 50%, 100% only on the old strict gate), and the number of unsettled tries allowed on the strategy (1 to 6). That last one is the evidence pacing: it replaces the week_max count and the weekly budget, so entries are paced by what has settled, not by the calendar.

RTS (`rts_evidence`, `rts_limits`): the scale comes from the resting-sell log (a fill is a win; an order that ended unfilled is a loss; an unclear, orphaned, opposite-bet or tripped event counts as 3 losses). Waiting sells run 3 to 8, the share 5% to 50%, the size 1 to 5 contracts, never zero. Cached 60 seconds.

Day one: small but nonzero (about a quarter scale). Thin evidence (under 20 signals or 3 games) and refuted evidence (30 or more signals with a negative mean) stay a hard no for LTT: that is no evidence, not a small amount.

True safety floors, untouched: Pete's outer limits (bankroll, daily cap, loss limit, streak limit, max open bets, Pause, master switch), the in-game-loss tally counting toward the daily loss limit, fresh score, in play, a two-sided book, the cost floor, duplicate-order guards, fail closed, undo and freeze, and never taking the last open slot.

Locking nits fixed. `file_lock` waited forever; it now polls and raises `FileLockTimeout` after 60 seconds (placement then counts as "not now" and sends nothing). `rts_mut` and `ltt_mut` now take a cross-process lock on their own state-lock file (`.state.lock`, distinct from the placement lock so a state write never waits on a placement's network call), and `_rts_place` re-checks the floors under the place lock.

Kill switch: `ltt_sizing_off` (Settings, default False = sizing follows the evidence; True, junk or an unreadable settings file = the old fixed shares, exactly as before). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`) and the settings page (`settings.js`).

Tests: `t_ltt_sizing.py` (kill switch and registration, the scale maths, limits and stakes, the resting-sell limits, lock timeout, mutants); `t_live_entry_trade.py` section 6b (sized entries inside every true floor); existing LTT and RTS tests run with sizing off to keep pinning the old shares.


Review fixes (round 2). The cost floor is back: with sizing on, a mean net under the margin (3c) is a hard no at every sample size (a 20 to 29 signal record is not "refuted" yet, so this floor is the only cost check). RTS day one is now no bigger than the old fixed values (3 waiting, 5% share, 1 contract; growing to 8, 14%, 5 on good evidence), and `rts_limits` reads the kill switch before its 60 second cache so switching sizing off applies at once. `rts_evidence` counts distinct orders (partial-fill rows of one order are one win). `mark_unsure_key` now still writes the ledger entry (without the lock) when the lock stays busy past its wait, so a second process always sees the block. Tests: sizing-ON behavioural mutants (pending gate, pending count, 99x spend share, cost margin, thin evidence, every true floor) each run on the unchanged engine first (must place nothing) and then weakened (must place); the resting-sell floors re-check under the placement lock has its own sizing-on scenario and mutant.

ROADMAP: none
