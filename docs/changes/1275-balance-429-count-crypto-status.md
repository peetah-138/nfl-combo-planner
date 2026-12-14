# Balance 429 counts and the crypto recorder's status line (issue #1275)

**Section:** Money-path priority (#1253) and the crypto minute recorder (#1267)

Measure-only. No retry, cooldown, cache, cap, size or order changes. Reviewed as money-path because it adds one line to `account_get`, the signed read every account read uses.

Why: on release 201 the Air logged 13 HTTP 429s in an hour, all on `GET /portfolio/balance` (11 inside the four-request account read, each recovered on its first retry; 2 on the sizing read, one of which skipped a panel pass, which fails closed and recovered). The mechanisms (retry with Retry-After, shared 429 cooldown, single-flight, 60 s `ACCT_CACHE`, `BAL_TTL`, recorders yielding) already exist, and only the balance step ever 429ed, about every 5 minutes, beside the commodity15 recorder's bursts. The log cannot say which caller sent a throttled request, so no change is justified yet.

- `account_get` calls `bal_req_note(status)` for `/portfolio/balance` only. It counts requests and 429s by caller in `BAL_REQ` (`sizing` = `balance_for_sizing`, `full` = `_fetch_account_read`, `other`), found from the call stack's function names. Wrapped in try/except, counts only, no key, URL, header or amount.
- The existing hourly "account reads in the last N min" line (`acct_stats_note`) is followed by `balance requests this hour (sent/429): sizing a/b, full c/d, other e/f`, then the counts reset. Requests answered through the Mac hub are not counted by the copy that asked (the Mac counts them).
- Next step once an hour of data shows a pattern: slow the caller that gets throttled (for example fetch the balance first in the full read, or serve it from `BAL_CACHE`), keeping guard and sell reads unthrottled.

Crypto recorder (#1267) visibility: it logged a line only when a pass wrote rows, and `crypto_rec_loop` sleeps 260 s first, so a restart looked silent for about 5 minutes. Now `crypto_rec_loop` logs `crypto recorder: starting; first read in about 4 minutes...` at once, and `cryp_status()` (engine, called each loop pass, at most once per `CRYP["status_every"]` = 300 s while the switch is on) logs `crypto recorder: on; rows_last_5m=N problems=P backoff=none|resting Ns after a read problem|yielding to the money path`. Reads only its own counters (`rows_total`, `err_total`); no Kalshi call, no lock. Off (kill switch `crypto_rec_off`) = no line.

Tests: `t_balance_429_count.py`.
