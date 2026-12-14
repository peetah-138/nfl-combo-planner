# Money-path priority on Kalshi's rate limit (issue #1253)

**Section:** Kalshi account reads and rate limits (next to the shared cooldown)

**Problem.** On the Air (2026-12-13 evening) the log showed 21 `account read retry (balance ...): HTTP 429`, 2 `account read failed (panel sizing)`
and 4 `panel sizing: your Kalshi balance couldn't be read`, with no buys for two hours. Panel sizing read the balance through the full account
read: fills over 200 days (paged), settlements, positions, and the balance LAST. The balance was the 4th or later request of a burst, so it was
the one Kalshi refused. Recorders (commodity 15-minute at up to about 60 public reads a minute after #1251, the nonsports ladder, live ticks)
share Kalshi's limit but only stood down for the account cooldown, never for a sizing read in progress.

**What changed (kill switch `balance_prio_off`, default False = on; True, junk or an unreadable settings file = exactly the old behaviour).**
- `balance_for_sizing()`: ONE request for the balance (not the four of the account read), retried up to 5 times inside one call (20 s budget) with
  jittered waits (0.5 s doubling, +25%) that never go under Retry-After; a Retry-After over 8 s is not slept through (it gives up and the quick
  follow-up pass looks again). A 429 still starts the shared account cooldown.
- The balance is reused with NO request for 60 s at most (`BAL_TTL`), and is dropped the moment money moves (the account cache zeroed by a buy or
  a sale). If the fresh read fails, only a balance no older than `BAL_STALE_MAX` (600 s, the old `fetch_account(max_age=600)` limit) is used; older
  = no balance = nothing sized or bought (fail closed, as before). A missing, NaN or negative balance is never taken for $0.
- Priority: a sizing balance read, an order write (`kalshi_send` non-GET) and a guard/sell read call `money_prio_note`; `shadow_cooling()` (which the
  commodity 15-minute, nonsports and `c15_resolve` recorders already check) is also True for the hold time (10 s, 8 s, 3 s), so recorders skip that
  tick. A 429 on a recorder's own public read (`_get_429_paused`) backs all recorders off together (5 s doubling to 60 s, Retry-After honoured,
  jitter) and never touches the account cooldown, so the money path is not slowed by a recorder.
- The watcher's quick rounds look again at the panel about 20 s after a failed sizing read (at most 4 times) instead of waiting out the 2.5-minute
  round (`balance_retry_round`): the same `panel_pass`, same gates, same fail-closed read.

**#1251 (commodity loop 15 s to 5 s).** The per-series gate (gold 5 s, others 10 s) is unchanged, so request volume only rises to the intended
rate, and every tick now yields to the money path and to any 429. Nothing here removes recorder rows except ticks skipped while money is moving.

**Unchanged.** No cap, size formula, daily limit, gate or loss limit changed. Nothing is logged about a balance (only the read's name and status).
Tests: `tests/suite/t_balance_priority.py` (with mutants); `t_kalshi_ratelimit*.py` still pin the shared cooldown.
