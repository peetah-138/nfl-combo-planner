# Release 160 Kalshi back-off nits

Reads and fail-closed only. No new automatic money movement; Pause, caps and rule 8 untouched; nothing here logs a balance.

- **The cooldown no longer bounces.** One good account read used to reset the back-off to its 5 s start. Now a good read
  ends the cooldown but only steps the escalation down by one (`acct_cooldown_good`), so a throttling Kalshi keeps a longer
  wait until several reads in a row succeed.
- **Won/lost alerts survive a cooldown with auto sell off.** The live loop's read is exempt from the cooldown
  (`live_read_urgent`), throttled to one bypassing read per 5 s. It is a read only.
- **`urgent` goes through the hub.** `hub_call("account")` carries `urgent` (only when true), and the hub's account op
  passes it on. A non-urgent hub read waits at most `HUB_FLIGHT_WAIT` (20 s) for the shared lock, under the web app's 30 s
  timeout, so the app no longer times out and then reads Kalshi directly on top of the hub's read.
- **Standing-order retries do not hold `odds.lock` while waiting.** `maker_retry_round` reads the account first, outside the
  lock; the spending check then finds it cached (or fails closed fast in a cooldown).
- **A raising standing-order pass backs off.** If `maker_pass` raises before its spend check, the due retry is rescheduled
  (still capped at 5 tries) instead of running every quick round. Nothing is bought on the exception.
- **Take-profit reads are urgent.** `autosell_pass` passes `urgent` while `sell_read_urgent()` is true, so a cooldown does
  not skip its orders.
- **Web-app polls no longer defeat the cooldown.** A failed read does not refresh the cache time, so after money moved every
  poll became a max_age=0 read ignoring the cooldown. `acct_moved` now treats a plain poll during a cooldown as not moved;
  buy-safety (fresh) and sell (urgent) reads always still go out.

- **Wording fix.** The Release 160 note said the web app "shares" the cooldown. It is covered through the hub's live-loop
  copy, not a copy of its own; a direct fallback read is outside it. CLAUDE.md's Release 160 Kalshi back-off paragraph now says so.

Tests: `t_kalshi_ratelimit_paths.py` (n1 to n7).
