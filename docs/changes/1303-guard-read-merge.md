# Simultaneous guard/sell account reads share one in-flight read (issue #1303)

**Section:** Account reads, Selling (money path)

Release 203 shared background full account reads between the watcher's two engine copies but deliberately left guard reads alone (max_age 0 take-profit and
sell reads, urgent reads): they never wait and never use a cache. They still account for about 350 full reads an hour, and Kalshi still answers some
balance requests with 429. This change merges guard reads that start at the same moment, without making any sell wait longer than its own read would
take and without ever using an answer older than the caller needs.

- **Single flight (`gf_enter` / `gf_finish` / `gf_take`, registry in the shared `ACCT_SHARE["gf"]`, lock `ACCT_SHARE["gf_lock"]`).** The first guard read
  of a kind ("fresh" = max_age 0, "urgent") becomes the leader and sends the request as before. A second guard read of the SAME kind, from either copy,
  that asks while the leader is still in flight joins it: it waits and uses the leader's answer instead of sending its own four requests.
- **Freshness.** It joins only if the leader BEGAN no more than `GF_SLACK` (0.5 s, monotonic clock) before the second caller asked, so the answer reflects
  the account as of the second caller's ask within half a second (a read that is older than that is never joined; the caller leads its own). A
  read that already finished is never reused. A "since" read and a background read never join (only guard/urgent callers do); fresh and urgent never
  share with each other. The leader's own cache stamp is the time its read began, unchanged, so nothing is ever re-stamped newer.
- **Money moves.** The record carries the in-process generation (`ACCT_SHARE["gen"]`, bumped wherever a cache is zeroed because money moved, in either
  copy) and the cross-process money stamp as they were when the read began. A caller joins only if both are unchanged; a joiner that wakes re-checks both
  and, if either moved, sends its own read instead. When the other copy's answer is adopted into this copy's cache and positions memory, a move during
  those writes takes every adopted piece back (the same rule `acct_share_borrow` uses).
- **Failure.** A leader whose read failed (no bets) gives the joiner the same failed answer (fail closed, no extra request). A leader that raises raises the
  same error for the joiner. A read the hub held back, or one whose copy could not be made, is never handed over: the joiner sends its own. The joiner's wait
  is bounded by `GF_WAIT` (3 s, counted from when the leader began, polled in 50 ms slices); it also gives up EARLY and sends its own read the moment the generation or money stamp moves. So a sell check never waits longer than about the time its own read would take. The leader always wakes its joiners (in a `finally`), so there is no hang.
- **Kill switch `guard_merge_off`** (default False = merging ON; True, junk or an unreadable settings file = every guard read goes out by itself, exactly as before).
  Registered in the defaults, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's `SYNCED` and `SET_KEYS`, `settings.js` and the engine's settings page.
- **Measure.** The hourly "full account reads this hour" line now ends with "guard reads merged into an in-flight read N" (counts only, no amounts).

**Honest expected reduction.** Only guard reads asked within half a second of a leader that is still reading merge. Of the roughly 350 guard reads an hour, that
is the share that collide in time (the live loop's tick and a sell or a second tick landing together, or the two copies); measure it on the Air from the new
counter. It is probably a modest fraction (a tenth to a quarter of guard reads is the plausible range), not a halving. `GF_SLACK` is the one knob: raising it merges more
and serves slightly older reads, so it was left conservative. Nothing about bet sizes, caps, prices, retries, the cooldown or the background read paths changed.

Tests: `tests/suite/t_guard_merge.py` (real `fetch_account` on two engine copies with a held-open fake read: sharing within and across copies, the slack, money
moves before the ask, while waiting and during adoption, since/background never join, finished reads never reused, failed/raising/hung/held-back leaders,
switch off, the hourly line, and 20 mutants including stale-serving, cross-money-move, deadlock and swallowed leader errors).
