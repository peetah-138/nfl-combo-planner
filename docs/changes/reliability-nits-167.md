# Reliability nits (issue #167)

**Section:** Reliability and rate limits

Four small hardening fixes. None of them touches sizing, selling, the veto or any gate.

- **Market page reads now pause on a 429.** `fetch_series_raw` used to raise at once when Kalshi said "slow down" (HTTP 429).
  It now pauses briefly and tries that page again, at most `SERIES_429_TRIES` (2) more times. The pause honours Kalshi's
  `Retry-After` but is capped at `SERIES_429_CAP` (3 seconds), and defaults to 1 second, then 2. If Kalshi is still saying 429
  after the last try, the call fails exactly as before (nothing is guessed, no partial list is returned). Other errors (500s,
  timeouts) are not retried here and behave as before.
- **`RATE_STREAK` has a lock.** The rate-limit counter for the fallback combo market read is updated from several threads, so
  its count and "last told" time are now guarded by `RATE_STREAK_LOCK`. Behaviour is unchanged.
- **pm_shadow's 200,000-row cap was checked and is fine.** After each write it drops rows older than the keep window, then
  every row whose id is more than `max_rows` behind the newest one. The id is the table's primary key, so this is a quick
  lookup, not a scan, and it keeps the newest rows. It had no direct test; now it does (cap holds, newest kept, under the cap
  nothing is dropped, and the query plan uses the key).
- **`carry_quote` test strengthened.** It now checks what the function really returns: the best (lowest) YES price among open
  quotes, ignoring closed quotes and empty or out-of-range prices, no quote when none are usable, and that its own request is
  withdrawn exactly once (and not touched at all when trading is held or someone else's request is open).

Tests: `t_reliability_nits_167.py`. The carry_quote checks were mutation-tested (taking the highest price instead of the lowest,
dropping the open-status filter, dropping the range filter, skipping the withdrawal each make a check fail), as were the 429
retry (no retry, unbounded retry) and the row cap (no prune, wrong end pruned). The lock test is a smoke test: it counts exactly
under 8 busy threads, but Python's scheduling means removing the lock is not reliably caught by a test.
