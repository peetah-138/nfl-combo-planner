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

## Review fixes (PR #847)

- **No stuck veto.** `CLV_VETO["fresh_days"]` = 21: a window whose newest settled bet is older than 21 days is not vetoed, so it
  trades again, re-samples and earns a new verdict. The 42-day span check is now per window (that window's own oldest bet), not the
  first full-auto bet overall.
- **No leak into step 8.** `timing_skips` has a `src` column (`'timing'` default, guarded `_add_column`); the CLV veto writes
  `src='clv'`. Step 8's evidence (`_timing_load`) and the skip-share alert read only `timing` (or null) rows. `timing_skip_ids`
  still reads both, so a vetoed bet stays blocked for the day. The insert now names its columns.
- **Fail closed everywhere.** The whole body of `fa_clv_veto` is in one try: any error returns the ids unchanged with a log line.
  Drops are decided first, then written in ONE transaction (`timing_skip_record_many`, all or none), and only then is the reduced list
  returned and the own sizes dropped.
- **Slot skips.** Bets the CLV veto removes are also taken out of the `skipped` list passed to `fa_slot_skips`.
- **Nits.** Unfreezing `clv` says "The CLV veto can skip bets again."; the once-per-window autopilot-log note resets each panel day
  (`CLV_RUN["day"]`).
- Tests (`t_clv_veto.py`, clock pinned like `t_review`): stale window, aging out, recovery, per-window span, hourly cache and
  noted reset, exception in the loop, failed and partial writes, no leak into step 8 or the skip share.

## Round 2 (PR #847)

- **Lifted windows really re-sample.** Stateless rule, nothing to lose on a restart: when a window's bets have a gap of more than
  `fresh_days` (21) between two of them (that is what a staleness lift looks like), the "new" slice of the 70/30 test is exactly the
  bets after the LAST such gap and the older bets are the "old" slice. The window can only be vetoed again once there are at least
  12 (0.3 x `min_n`) bets after the gap. Before, one new bet made the window "fresh" again and the newest 30% was still mostly old
  losing rows, so the veto came straight back. Windows with no such gap use the plain 70/30 split as before.
- `timing_skip_record_many` uses the file's `own = not db.in_transaction` pattern (no rollback when `begin` itself failed).
- The slot-skip filter in `fa_check` uses `CLV_RUN["used"]`, the windows `fa_clv_veto` actually vetoed that pass (empty after any failure).
- Tests: lift then good / bad / 11 / 12 / 1 new bets on the real path, migration of a pre-PR 10-column `timing_skips` table, and the alter-failure path.

## Round 3 (PR #847)

- **An early gap no longer widens the "newest" slice.** In round 2 the last 21+ day gap REPLACED the 70/30 cut, so with 5 old bets, a
  gap, then 55 bets, the "newest" closing-line check covered all 55 post-gap bets and a natural lull made the veto easier to trigger.
  Now the gap still gates the verdict (at least 12 bets after it, and those bets lost money), but the cut is the LATER of the gap and
  the plain 70/30 cut: the newest slice is both post-lift and within the newest 30%. Cases where the gap is late (the existing lifted
  tests) cut at the same place as before.
- Tests: early gap (a real 26-day gap, asserted in the test) with the newest 30% beating the close while the newest bets lose money = no veto (the old code vetoed this; the same rows with no gap = no veto too);
  several gaps (the last one counts): one or 11 bad bets after the second lift = no veto, 12 = the veto is back.
- Skipped on purpose: requiring the post-lift bets to span 2 panel days (not trivial to do safely with the per-window row shape).
