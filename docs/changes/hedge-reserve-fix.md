# Hedge reserve fix: hedges use the reserve first, and the hedge record is read once

**Section:** Full auto (spending cap and hedge budget)

Three of the open follow-ups in `post-189-followups.md`, all in the hedge budget code (MONEY GATE).

1. **Reserve double-squeeze fixed.** Entry room was `cap - reserve - (entries + hedges)`, so a hedge of size H took H from new bets on top of the full 10% reserve. It is now `cap - max(reserve, hedge_spend) - entries` (entries = everything spent that is not a hedge, including unclear entries). A hedge uses the reserve first and squeezes new bets only by what it spends beyond it. Entry room is never more than the hedge room (`room = cap - entries - hedges`). Hedges still read the whole `room`; exits are never blocked; an unreadable log still counts as the whole cap spent on hedges, so both rooms are 0. Total spend (entries plus hedges) cannot pass the cap: an entry filling its room leaves at least `hedge_spend` of cap, and a hedge needs `room` to cover its cost. The "cap is used up" line now names the part actually still kept for hedges (`room - room_entry`).
2. **`fa_hedge_spend` is cached, including the fail-closed answer.** The key is `(day, mtime_ns, size, hedge_cap_now(), the fail-closed stand-in)`. An append, trim or repair changes the file's mtime/size; a change of the hedge cap (rows with no cost count at it) or of the day's cap drops the entry. A missing file or an I/O error is never cached. `fa_check`'s call sites no longer re-read a damaged log every call.
3. **The read takes `SELL_LOG_LOCK`.** Checked every use: it is held only by `log_decision` (append, then `_trim_sell_log`) and `retry_below_agreed` (a read). Nothing under it calls `fa_check` or takes another lock, so it is a leaf and cannot deadlock. The stat and the read now happen under it, so the cache key always matches the content read.

Tests: `t_hedge_budget.py` (hedge below, at and above the reserve; zero cap; unreadable log; a swept grid proving entry room never exceeds `cap - max(reserve, hedge) - entries` and entries plus hedges never pass the cap; cache hit, repair, append and cap-change invalidation; no cache on a transient failure; threads reading and writing together). `t_fullauto`, `t_live_entry_trade`, `t_slate_feed_live`, `t_review_followups_176` unchanged and green.

Not changed: the hedge's own sizing and guards, the 10% reserve, the old auto-hedge being counted but not blocked, the non-numeric `at` row follow-up.
