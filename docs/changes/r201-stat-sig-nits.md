# Release 200 review nits: stronger gate-cache fingerprint, more mutant tests

**Section:** "Money-path priority on Kalshi's rate limit (#1253, #1257)" (caching and tests only; no buy, sell, size or cap rule changes)

- **`_stat_sig` also reads the inode and change time.** The short gate cache (`_gate_cached`, `GATE_TTL` 5 s) keys on a fingerprint of each file its
  answer reads. That fingerprint was (modified time, size), so a settings change of the same size inside one clock tick, or with the modified time set
  back, could be served from the cache until the TTL ended. It is now (modified time, size, inode, change time), all in nanoseconds: a same-size
  rewrite, a file replaced by a same-size one (new inode) and a set-back mtime (the change time still moves) each end the reuse on the next call.
  A missing or unreadable file is still `None`; any error still caches nothing and returns the shut answer (fail closed, unchanged).
  This corrects the earlier note that said the key was "the stat of the settings file": it is this four-part fingerprint.
- **Tests (`t_balance_priority.py`, `t_resting_all.py`):** the same-size probe (`false` rewritten as `"yes"` with the mtime forced back) is honoured on
  the next ask; each of the four fingerprint parts changes it alone; `_kill_sig`'s in-memory `CFG` value is a backstop (CFG changed with the file
  untouched); `sp_on`'s key includes the invite file. `rts_down_rank`'s time-is-up branches are pinned (position gone, smaller, exactly enough, per-pass
  cap hit, tripped, and the plain 1). Mutants: each fingerprint part dropped, `_kill_sig` without `CFG`, `sp_on` without the invite file, and the
  `rts_down_rank` position and `cap_hit` guards removed.
