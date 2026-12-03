# Release 160 Kalshi back-off follow-up

Reads and fail-closed only. Kalshi gets fewer calls, never more, during a back-off. Buys and sells stay gated exactly as
before; Pause, caps and rule 8 untouched; nothing here logs a balance.

- **The urgent live read slows down as the back-off deepens.** The live loop's cooldown-bypassing read (`live_read_urgent`)
  used to be allowed every 5 s whatever the back-off. It is now throttled to the current back-off step (5 s after the first
  slow-down notice, then 10, 20, 40 and 60 s), so it cannot hammer Kalshi while it is throttling us harder.
- **A read sent through a cooldown no longer ends it for everyone else.** A sell, a guard read or an urgent live read that goes
  out during a cooldown and succeeds used to clear the shared cooldown for every other caller. Now it leaves the cooldown and
  the step alone (`acct_cooldown_good(bypass=True)` does nothing); the cooldown ends on its own clock, or on a genuine good
  read made when no cooldown is on. A 429 on such a read still restarts and lengthens it.
- **The watcher's two engine copies share the bypass clock.** `share_account_cooldown` now also shares `ACCT_LIVE_BYPASS`, so
  one copy's bypassing read counts against the other's throttle (before, each copy had its own and could send two).

Tests: `t_kalshi_ratelimit_paths.py` (f1 to f4); the older checks that said a good urgent read ends the cooldown now say it does not.
