# Shadow weekly slate allocation (slate PR 2, measure only)

**Section:** Behind the scenes (measurement). Nothing is bought, sized, ranked or filtered from it, and no automatic money movement
changes. No dollar amounts anywhere in this note, the table or the report.

**What it does.** Each time the plan flush runs (`_slate_flush`, the follow-up pass, never under `odds.lock`, no network, no database
read on the buy path), `salloc_flush` takes the weekly slate plan rows that `slate_build` already holds in memory and works out which of
them it WOULD buy for the week, per league and week (`salloc_pick`, pure, never changes its input):

- Price every row on our own settled results (`own_hit_rate` and `rs_bucket`, the rank shadow's cache): EV in cents per contract after
  fees = (own hit rate - cost) x 100, where cost already has the fee in. Only bets with EV above zero can be picked. Nothing is padded:
  a game with no positive bet stays a stated skip (the week summary says "covered 5 of 6").
- Coverage first: games in kickoff order, each gets its best positive bet. Then the remaining open-bet slots are filled best EV first.
  The full-slate combo goes last, only into a spare slot.
- Diversification: no bet type past half the slots (never fewer than 2), no game in more than 2 picked bets.
- Limits: the number of picks is at most Pete's open-bet limit (`fa_state` max_open); each bet's size is a plain share (percent) of its
  kickoff day's spend cap, a Kelly-style weight inside the day, at most 25% for one bet (3% for the full slate), the day's total at most
  the confidence level's cap factor (`_fa_knob`). Shares are percents only, never dollars. The learned FaShareGuard shares are not
  applied (the real guard still decides real buys).

**What it records.** A new table `slate_alloc` (one row per week, league and plan key; picked or not with the reason, rank, games
covered, EV, own settled count, share, plus a `sum:<week>` summary row with games / covered / picks / types). It is created on demand
(`create table if not exists`), rows are upserts, and a row whose game has kicked off is frozen in memory and in the database
(`where kick > now`). `bought` goes 0 to 1 only (from the same held-ticket sets the plan flush uses) and `won` is copied once from the
plan, so the browser-app process and the watcher can both write without duplicates or overwrites. The summary row's kick is the first
kickoff of the week, so its coverage counts are as of the first game.

**Fail closed.** Switch `slate_alloc` (default on; registered in CFG / DEFAULTS, `SHARED_KEYS`, `WATCHER_SYNCED`, both watcher synced
lists and `FAL_NOT_WIRED` as "paper only, no pass mark yet"); it also needs `slate_plan` on. Off writes nothing and creates no table.
Every error is swallowed with a console note; a broken allocator never stops the plan flush's own rows. Row and age caps (8000 rows,
45 days) keep the table small; memory is capped too.

**The report.** `tools/slate_shadow_report.py` is read-only (sqlite `mode=ro`, no network). It compares the shadow slate with what was
actually bought, per league and clustered by game, in cents per contract after fees, with coverage and picks per bet type, and uses
`slate_report.py`'s gate (at least 40 clusters, oldest 70% above zero, newest 30% agree, bootstrap low end above zero; fewer is
COLLECTING). Output is RESULT lines (`RESULT slate_alloc league=... covered=A/B shadow_c=... actual_c=... diff_c=... verdict=...`).

**Proof it cannot move a real bet.** `choose_panel` and `FaShareGuard` outputs are byte-identical with the shadow on, off and broken, and
the candidates are untouched (`t_slate_alloc.py` D). Source scans show nothing outside the block, except the one call in the plan flush
and the settings lists, mentions the allocator, and the block has no network, sleep, order or sizing call (E). Mutants (no EV filter, no
type cap, no slot limit, no freeze, no share cap, no coverage pass, mutated input, switch ignored, own results ignored, bought flips
back, result overwritten) are caught (G).

**Tests.** `tests/suite/t_slate_alloc.py`, plus the existing `t_slate_plan.py` and `t_slate_report.py` still pass unchanged.

ROADMAP: adds "Weekly football slate, allocation PR 3: go live (buy the allocated slate) only after `tools/slate_shadow_report.py` shows the shadow slate beating actual buys with at least 40 clusters"
