# Weekly football slate plan (shadow, measure only)

**Section:** Research and shadow recorders (next to the paper shadows; report in `tools/slate_report.py`)

Pete's ask: for football, one full slate each week that full auto does its absolute best to put together, then watches in real time
for hold, sell and double down. Singles (including spreads and totals) and the smaller combos still count. This first piece only
measures. It changes nothing that is bought, ranked or sized.

**What it records.** Each panel pass, `slate_build` (NFL Thursday to Monday, college football Thursday to Saturday, each its own
week) lines up every bet the live panel already priced: singles, spreads, totals, small 2-3 pick combos and bigger combos. Every
game gets a stated decision, either the planned bet(s) or "skip: no edge". A game with nothing worth betting is never padded. Bets
that share a game or a pick sit in one cluster. Two rankings are stored: price against price, and calibrated chance of a profit.
The calibrated chance is used (not an open PR's hit rate). Rows go to a new `slate_plan` table through an in-memory buffer; any
error is swallowed, nothing touches the network or the database on the buy or sell path, and nothing sleeps under the odds lock.
Switch: `slate_plan` in settings (default on); off writes nothing. Row and age caps keep the table small.

**The full-slate combo (NFL only).** One combo, one leg per game of the week, the best side of each ranked on calibrated chance.
Its own bet type, `full` (label "Full-slate combo"), recorded and scored separately. It fails closed: a week with a game already
under way is frozen, and a game that is stale, unpriced or without a quote means the row is "skip: N of M games not priced, so no
full slate", never padded or forced. Leg cap: Kalshi states no leg limit on the standard multi-game collections (stated size 0),
so the plan uses a conservative cap of 16 legs, lowered if a collection states a smaller size. A full NFL week is about 16 games, so
it normally fits; over the cap it keeps the best games by calibrated chance and says "partial: best 16 of 20 games". The 3-8 leg
"1MISS" collection is skipped as unsafe. When it later goes live it should have the smallest stake share and the strictest bar.

**The report.** `tools/slate_report.py` is read-only (sqlite `mode=ro`, no network) and prints counts and percents only, no dollars.
At settlement it compares the shadow slate to the real buys, net of fees, clustered by game, per league and per bet type, with
"covered N of M games", which mix did best, and a paste-able RESULT line. Gate: oldest 70% of clusters must be above zero, newest
30% must agree, the bootstrap low end above zero, at least 40 clusters; otherwise COLLECTING or INCONCLUSIVE (KILL when the high
end is below zero). Only whole-league lines and the full-slate line get a verdict; per-type lines are exploratory. The full-slate
combo uses a stricter 1st-percentile low end, at least 40 weeks, and a hit rate at least equal to the model's own chance. It prints
the leg cap and the model chance to win as a percent.

**Limits.** College football covers only the games the panel pass reads. No screen was added: `slate_plan_lines` exists for a
later plain-English view. Tests: `tests/suite/t_slate_plan.py`, `tests/suite/t_slate_report.py`.
