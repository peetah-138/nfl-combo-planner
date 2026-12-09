# Weekly slate PR 3: the evidence gate for the live feed (issue #172)

**Section:** Behind the scenes (measurement)

Measure only. No order, size, price, rank or filter changes, and no new automatic money movement.

The roadmap's slate PR 3 is "live feeding of `choose_panel` and the `FaShareGuard` money gate with the allocated slate, only after the
shadow slate beats the actual buys with at least 40 clusters". That feed itself would move money, so it is NOT in this PR. This PR ships
only its precondition: the gate that says, in the app and in the report, whether that evidence exists yet.

- **`salloc_gate_rows(rows, league)`** (pure, in the `slate_alloc` block): QUALIFIES only when the shadow slate has at least 40 settled
  game-clusters, its older 70% and newest 30% are both above zero, the bootstrap low end (5th percentile over whole clusters) is above
  zero, the actual buys also have at least 40 clusters, and the shadow slate's cents per contract beat the actual buys. Enough clusters
  and not passing is FAILS; anything fewer, missing or unreadable is COLLECTING (fails closed: junk input never qualifies).
  Same clusters, same deterministic bootstrap and same numbers as `tools/slate_shadow_report.py`.
- **`salloc_gate(league)`**: reads the saved settled `slate_alloc` rows (history file only, cached an hour, a missing table or any
  error is COLLECTING; writes nothing). **`salloc_gate_note`**: one plain console line per league every 6 hours from `salloc_flush`
  (watcher process only, counts only).
- **Report:** `tools/slate_shadow_report.py` prints `RESULT slate_alloc_feed league=... verdict=COLLECTING|QUALIFIES|FAILS
  shadow_clusters=... actual_clusters=... need=40` per league (same rule, counts only, no dollars).
- **No new setting.** Nothing reads the verdict to buy, size, rank or filter; `choose_panel`, `FaShareGuard`, `panel_collect` and the
  full-slate buy and exit code never mention it (source scans). The `Slate allocation practice run` entry in `FAL_NOT_WIRED` now says
  its pass mark is measured but nothing reads it.
- Live prices already reach the slate: `slate_build` runs every panel pass on the live candidates, and `salloc_pick` re-runs on every
  flush, so the shadow allocation is re-evaluated on current prices; a game under way is frozen as before.

**Follow-up (not in this PR, money-moving, needs its own Opus money review):** the live feed itself, behind a new default-off switch
(`slate_feed`), a QUALIFIES verdict for that league (strict read, fails closed), Pause, the master switch, the daily cap, the bankroll
and max-open-bet limits, undo/freeze, Mac only, full auto only; it may only reorder or resize bets `choose_panel` already approves, never
add a bet that the existing guards refuse. Then PR 4 (live re-pricing and double down) and the plain-English slate view.

Tests: `t_slate_feed_gate.py` (gate bars, app/report agreement, database read, live decisions byte-identical with the gate forced to
QUALIFIES / FAILS / broken, source scans, mutants). `t_slate_alloc.py`, `t_slate_plan.py`, `t_slate_report.py` pass unchanged.
