# Release 200 review follow-ups

**Section:** "Money-path priority on Kalshi's rate limit (#1253, #1257)" and "Friend setup / sharing" (caching, UX and tests only; no buy, sell, size or cap rule changes)

- **Friend rows after a Settings start.** Starting Full auto from Settings closes an unfinished friend setup on the Mac. The Settings page now asks
  `/app/api/friend` again right after a successful `full_auto_set` (`fwRefresh()` in `friend_wizard.js`, called from `faSet` in `fullauto.js`) and
  redraws the "Finish setup" and sharing rows with `fwShareSync()`, so they no longer stay stale until a reload. The sharing row now says in plain
  words "Sharing is OFF right now: nothing is sent until you switch this on." (or "Sharing is ON."), and updates when the switch is tapped. A friend
  whose setup was closed from Settings has never chosen sharing, so it is OFF until they switch it on.
- **Short cache on two hot gates.** `balance_prio_on()` and `sp_on()` / `fw_pool_blocked()` (the rule itself is now `_fw_pool_blocked_raw`) go through
  `_gate_cached`: an answer is reused for at most `GATE_TTL` = 5 s AND only while a signature of the files and in-memory settings it reads is
  unchanged (stat of the settings file, the friend file, the invite file, `CW_FRIEND_SETUP`, the key's `CFG` value). Flipping a kill switch or a
  friend's sharing choice is therefore honoured on the very next call, not after the TTL. Any error building the signature or the answer caches
  nothing and returns the shut answer (`balance_prio_on` False = off, `fw_pool_blocked` True = blocked, `sp_on` False). No money rule moves.
- **#1257 survivors.** A follow-up pass taken by `bal_retry_take` is now due no sooner than the shared cooldown ends (`max(BAL_RETRY_GAP,
  _bal_cool_left())`, as `_bal_failed` already did); this only delays a retry look during a Kalshi cooldown, it never sizes or buys anything itself.
  New tests pin `BAL_FAIL_TTL` = 15 s and its behaviour, the stale limit (`BAL_STALE_MAX`) on the recent-failure answer, the retry wait, and the
  watcher's `w > 0.5` rule in `balance_retry_round` (reviewed: the loop sleeps at least 1 s, so a wait of 0.5 s or less goes now and a longer one
  waits, with no spinning; unchanged).
- **Tests:** `t_balance_priority.py` (section I and its mutants), `t_friend_wizard.py` (L35, L36, P6b, P6c; mutants now target `_fw_pool_blocked_raw`
  and clear the gate cache).
