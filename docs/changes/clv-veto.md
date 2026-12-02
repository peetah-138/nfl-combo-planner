# Full auto: CLV veto (veto-only, evidence gated)

**Section:** The daily panel / Autopilot (first item of the learning plan)

Full auto may now skip a chosen buy in an hours-before-start window (under 1h, 1-6h, 6-24h, 24h+) when full auto's own
real settled bets in that window lost to the closing price (closing-line value, `timing_log.clv_buy`) **and** lost money
after fees. Evidence bar (the shared autopilot one): 42 days of data, 40+ bets in the window, the older 70% must show the
loss and the newest 30% must agree (both on CLV and, via `knob_evidence`, on dollars), and the bootstrap low end of what
skipping would have gained must be above zero. At most 2 windows at once; "live" is never vetoed.

**Veto only.** `fa_clv_veto` runs right after `fa_timing_skip` in `fa_check` and only removes chosen bets: it never adds a
buy, never changes a stake, frees no cap or slot, and Pause, the daily cap, loss limit and bankroll are untouched. A vetoed bet is
written to `timing_skips` so it is not bought later that day (a veto is not a delay).

**Fail closed.** No data, too little data, unreadable rows (a damaged table), a database error or a failed skip write all mean
no veto: today's behaviour. Evidence is recomputed at most hourly.

**ON by default** (Pete's rule: learning features ship on). Off switch: state key `clv_veto` = false in the full-auto file; Freeze
works with `ap_freeze("clv", True)`. Every veto is logged in plain English (no balances) and a line goes on the autopilot log.
Not an `AP_REG` record (nothing to step or undo; turning it off or freezing it is the undo).

Test: `tests/suite/t_clv_veto.py`.
