# Hedge outcomes: measure only (issue #172, PR 1)

**Section:** Selling (auto-hedge; Autopilot status)

Nothing here changes a sale or a hedge. It starts collecting the evidence a later change would need to judge whether hedging a
combo's last pick beats cashing it out.

- `hedge_seen` (one row per combo per 10 minutes, as before) gets extra columns, added in place to an older table and safe to
  repeat: the last pick's ticker and side, the hedge's contracts, the combo's payout, the hedge's ask, the hedge book's spread, a
  `blocked_by` tag and `leg_out`. Hedges that were weighed and then held back are recorded too. `blocked_by` is `none` (went
  through), `worse` (did not beat the cash-out), `guard`, `cap`, `stale`, `break` or `confirm`.
- `hedge_tick` (run with the other record-only settle passes) fills `leg_out` (1 the pick won, 0 it lost, -1 void or never settled in
  5 days) from Kalshi's public market results, the same way the early-cut shadow does.
- `hedge_gate_rows(rows, group, since, strict)` is a pure, read-only gate like `ecg_gate_rows`: on settled rows it compares what the
  hedge would have paid with selling at the whole cash-out offer, both net of fees (the sale's fee is the single-market fee, the same
  unconfirmed assumption as `combo_sale_net_info`). Verdict COLLECTING, QUALIFIES or FAILS: older 70% picks, the newest 30% must
  agree, positive mean, t of 2 (3 strict), bootstrap low end above 0. One row per combo (its earliest). Anything unreadable,
  unsettled or junk keeps it COLLECTING.
- "What full auto is doing" (Settings, More detail) gets one plain "Hedge check" line with the verdict, in counts only (no dollars).
- Switch `hedge_shadow` (default on) turns all of it off: the thin old row is then written exactly as before. Every failure is
  swallowed; nothing sleeps, and no sale or hedge waits on it.
- Check: `tests/suite/t_hedge_outcomes.py`.
