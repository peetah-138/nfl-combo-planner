# Safer, steadier Kalshi account reads (issue #760)

**Section:** Watcher / spending cap

- Reading your Kalshi account (fills, settlements, positions, balance) now tries again, up to 2 extra times, when the failure looks temporary: Kalshi saying "slow down" (429), a Kalshi server error (5xx), a timeout, or a dropped connection. The wait before each retry is short (0.4 s, then 0.8 s; if Kalshi sends a Retry-After we honour it, but never more than 2 s). All the waiting in one account read together is capped at 2.5 seconds, so callers see almost the same timing as before.
- Login and permission problems (401, 403) and any other 4xx are never retried. A read that fails for any other reason is also not retried.
- If the Mac hub answers a read with an error, that is now treated like any other failed read (a note, no result) instead of an unexpected crash. The hub's own message is not repeated.
- Each retry is written to the watcher log (once per 10 minutes per read and reason): the read's name (fills, settlements, positions, balance) and the status or error type only, never a key, header or URL.

**What did not change:** a read that still fails after the retries behaves exactly as today: no balance, no bets, the spending-cap check stops (buying and standing orders pause), and nothing is ever treated as $0. No last-good balance is reused. The caches, the cap read age (120 s), the sizing math, the messages and every buy or sell decision are untouched. No new automatic money movement. These reads only ever look at your account.

Tests: `tests/suite/t_read_retry.py`.
