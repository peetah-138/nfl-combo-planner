# Push errors no longer log the topic; "Mac was away" push is rate-limited

**Section:** Watcher notifications and tools. No trading path.

- `push()` (and the web-push and report skips) now log only the error type. A requests error text includes the ntfy URL, which holds the private topic. The "last push" record shown in Settings keeps only the error type too.
- The heartbeat "Mac was away" phone push is sent at most once per 30 minutes (in memory; any failure is ignored). The log line is unchanged.
- `tools/check_air_reachable.py`: `notify()` now catches any exception, matching its never-raises promise. Giving both `--state` and `--watch` prints a notice on stderr that `--watch` is ignored.
- Tests: `tests/suite/t_heartbeat_push_safety.py` (heartbeat loop on a fake clock, 30-minute gap, raising notifier, no URL or topic in the log).
