# Money-path priority on Kalshi's rate limit (issue #1253)

**Section:** Kalshi account reads and rate limits (next to the shared cooldown)

**Problem.** On the Air (2026-12-13 evening) the log showed 21 `account read retry (balance ...): HTTP 429`, 2 `account read failed (panel sizing)`
and 4 `panel sizing: your Kalshi balance couldn't be read`, with no buys for two hours. Panel sizing read the balance through the full account
read: fills over 200 days (paged), settlements, positions, and the balance LAST. The balance was the 4th or later request of a burst, so it was
the one Kalshi refused. Recorders (commodity 15-minute at up to about 60 public reads a minute after #1251, the nonsports ladder, live ticks)
share Kalshi's limit but only stood down for the account cooldown, never for a sizing read in progress.

**What changed (kill switch `balance_prio_off`, default False = on; True, junk or an unreadable settings file = exactly the old behaviour).**
- `balance_for_sizing()`: ONE request for the balance (not the four of the account read), at most 3 tries inside one call with at most 5 s of
  waiting in all (0.5 s doubling, jittered up to 25%, never under Retry-After, each wait capped at 2 s). A Retry-After over 2 s is not slept
  through. Each request keeps the existing 20 s timeout, so the worst case is about one slow request past the 5 s budget (about 25 s, only when
  Kalshi hangs; a plain 429 is a few seconds). When it gives up it starts the shared account cooldown ONCE (not once per try) and sets a
  balance-only hold to the FULL Retry-After (at most 600 s).
- A sustained 429 no longer hammers Kalshi: while the shared account cooldown or that Retry-After hold is running, `balance_for_sizing` sends NO
  request and answers from the cached balance (at most 600 s old) or none. A failed read is also remembered for 15 s, so the N+1 `sizing_base`
  calls of one panel pass share one round of requests instead of each retrying. Measured with always-429: 6 sizing calls make at most 3
  requests in all (before this fix round: 13 to 30).
- A read begun before a buy or sale and answered after it is never stored (a drop-generation counter is checked before the store); it is asked again.
- The balance is reused with NO request for 60 s at most (`BAL_TTL`), and is dropped the moment money moves (the account cache zeroed by a buy or
  a sale). If the fresh read fails, only a balance no older than `BAL_STALE_MAX` (600 s, the old `fetch_account(max_age=600)` limit) is used; older
  = no balance = nothing sized or bought (fail closed, as before). A missing, NaN or negative balance is never taken for $0.
- Priority: a sizing balance read, an order write (`kalshi_send` non-GET) and a guard/sell read call `money_prio_note`; `shadow_cooling()` (which the
  commodity 15-minute, nonsports and `c15_resolve` recorders already check) is also True for the hold time (10 s, 8 s, 3 s), so recorders skip that
  tick. A 429 on a recorder's own public read (`_get_429_paused`) backs all recorders off together (5 s doubling to 60 s, Retry-After honoured,
  jitter) and never touches the account cooldown, so the money path is not slowed by a recorder.
- Which recorders yield (honestly): `nss_run`, `c15_run`, `c15_resolve` and the watcher's Polymarket and thin-edge shadows check
  `shadow_cooling()` and skip a tick. The pause_429 shadows (`fetch_series_raw` via `_get_429_paused`) do not retry their 429 while a money-path
  call is going out, but once only their own backoff (`REC_COOL`) is over they retry as before. The roughly 1 s live recorder (`_lr_poll_rest`)
  does NOT yield: it is not gated by any of this and still shares Kalshi's limit with the money path.
- The watcher's quick rounds look again at the panel about 20 s after a failed sizing read (at most 4 times) instead of waiting out the 2.5-minute
  round (`balance_retry_round`): the same `panel_pass`, same gates, same fail-closed read.

**Limits of the 60 s balance reuse (honest).** Invalidation happens only inside the engine process that made the buy or sale. It does not cross
engine copies (the watcher's and the web app's), other machines, the phone, or kalshi.com, and deposits and settlements are not triggers. Only
the 60 s TTL bounds those cases. This reuse is for non-binding reads only; sizing never uses a balance older than a fresh read except as the
600 s fail-closed fallback that `fetch_account(max_age=600)` already allowed.

**#1251 (commodity loop 15 s to 5 s).** The per-series gate (gold 5 s, others 10 s) is unchanged, so request volume only rises to the intended
rate, and every tick now yields to the money path and to any 429. Nothing here removes recorder rows except ticks skipped while money is moving.

**Unchanged.** No cap, size formula, daily limit, gate or loss limit changed. Nothing is logged about a balance (only the read's name and status).
Tests: `tests/suite/t_balance_priority.py` (with mutants); `t_kalshi_ratelimit*.py` still pin the shared cooldown.
