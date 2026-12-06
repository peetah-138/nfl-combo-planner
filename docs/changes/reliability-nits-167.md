# Reliability nits (issue #167)

**Section:** Reliability and rate limits

Four small hardening fixes. None of them touches sizing, selling, the veto or any gate.

- **Market page reads can now pause on a 429, opt-in only.** `fetch_series_raw(series, pause_429=False)`: with `pause_429=True` it
  pauses briefly on an HTTP 429 and retries that page at most `SERIES_429_TRIES` (2) more times. The pause honours Kalshi's
  `Retry-After`, is capped at `SERIES_429_CAP` (3 seconds), and defaults to 1 second, then 2. If Kalshi is still saying 429
  after the last try, the call fails exactly as before. Only the Polymarket shadow pass in the watcher, which holds no lock,
  turns it on. `fetch_series` and `fetch_markets` keep the default, so every caller that holds `odds.lock` (where waiting would
  delay buying an approved bet) still fails fast on a 429 with no sleep, exactly as before. Other errors are never retried here.
- **`RATE_STREAK` has a lock.** The rate-limit counter for the fallback combo market read is updated from several threads, so
  its count, "last told" time and both resets are guarded by `RATE_STREAK_LOCK`. Behaviour is unchanged.
- **pm_shadow's 200,000-row cap was checked and is fine.** After each write it drops rows older than the keep window, then
  every row whose id is more than `max_rows` behind the newest one. The id is the table's primary key, so this is a quick
  lookup, not a scan, and it keeps the newest rows. It had no direct test; now it does (cap holds, newest kept, under the cap
  nothing is dropped, and the query plan uses the key).
- **`carry_quote` test strengthened.** It now checks what the function really returns: the best (lowest) YES price among open
  quotes, ignoring closed quotes and empty or out-of-range prices, no quote when none are usable, and that its own request is
  withdrawn exactly once (and not touched at all when trading is held or someone else's request is open).

Tests: `t_reliability_nits_167.py`. The 429 tests cover the opt-in pause, the cap, the bounded retry, and that the default
(lock-holding) path never sleeps and still fails closed. The lock test swaps in a dict that counts any access made while the
lock is not held and drives `rate_limited_refused` and both resets in `combo_market_refused`; the pm_shadow plan check runs the
real cap statement. The carry_quote, 429, lock and row-cap checks were all mutation-tested (each mutation makes a check fail).
