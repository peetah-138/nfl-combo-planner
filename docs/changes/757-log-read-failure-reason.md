# Log why the Kalshi account read failed (issue #757; diagnostic only)

**Section:** Watcher log

- When the Kalshi account read fails, the real reason is now written to the watcher log: "slow down" (429), "Kalshi said 5xx", or the error type, plus which of the four reads failed (fills, settlements, positions, balance). Before, only the generic fail-closed lines appeared.
- Written once per 10 minutes per place (spending-cap check, which also covers standing orders and killer deals; panel sizing) and reason. Only the reason and the read's name are logged, never a key or header.
- Nothing else changed: no retries, same caches and cap read age, same messages, and a failed read still stops buying and sizing exactly as before. The logging can never raise.

Tests: `tests/suite/t_read_fail_log.py`.
