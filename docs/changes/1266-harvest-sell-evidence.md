# Harvest and profit-line ramp read the SELL record (#1266 remainder, #1319 follow-up)

The self-brake of #1266 already exists (`spring_brake_*`: it tightens the harvest margin and shrinks the profit-line move when spring sales gave up money; #1270/#1272).
What was left: both the harvest margin (`harvest_cond`) and the profit-line ramp (`profit_line_floor`) scaled their trust by the LOSS-CUT record (`lv_evidence`).

Now `harvest_post` replaces the posterior's `evid` with `sell_evidence(league)`: the league's SELL share (`chooser_live_fraction(league, "SELL")`, the rows scoring SELL against HOLD)
mapped like `lv_evidence` (0 at the day-one share, 1 on a strict gate, bounded 0..1). Used only when the league's own SELL record has `HV["min_n"]` (20) episodes, the
read is fresh (`GRAD["ttl"]`) and the share is above 0; otherwise (thin, stale, missing, error, switch off) `lv_evidence` stands, exactly as before.
`live_posterior`, the live cut and everything else still read `lv_evidence`. The returned post is a copy; the cached posterior is not changed.

Kill switch `harvest_evidence_off` (Settings, default False = on; True, junk, unreadable settings, the backup copy or the bars spring off = the old evidence), in the six places
(defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, watcher `SYNCED`, `SET_KEYS`, settings.js toggle and the engine's settings switch).

Unchanged: the cost floor (net after the order's rounded fee), fresh score, in play, two-sided narrow book, Pause, daily cap, outer limits, the graduated SELL share, the spring
brake, `exit_policy`. No buy-side change. The evidence can move either way (SELL evidence below the loss-cut evidence makes the ramp slower; above, faster).

Tests: `tests/suite/t_harvest_evidence.py` (switch semantics, mapping, thin/stale/junk fallbacks, end to end through `single_sell_reason`, 400 random states, 12 mutants).
