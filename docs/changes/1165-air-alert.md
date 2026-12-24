# Air reliability: off-machine alert, runbook, account-read review (issue #1165, #757, #1190, #1191)

**Section:** Operations (the Air).

- `tools/check_air_reachable.py` gains `--state FILE`, `--fails N` (default 3), `--notify-macos`, `--ntfy-env NAME`. For a scheduled run on another machine it alerts once when the Air stops answering (after N misses in a row) and once when it is back. `step()` is the pure decision. The ntfy topic is read from an environment variable only (never an argument, the state file or the repo); no new account, key or endpoint, and `/api/logs` and hub auth are untouched.
- `heartbeat_loop(tell_phone)`: on a sleep-gap line the watcher also sends one low-priority push ("Mac was away") through the existing `push()` (no web push). After the fact only; the live warning is the checker. A failing push cannot stop the loop.
- `docs/AIR_RUNBOOK.md`: disable sleep, Tailscale checks, restart steps, how to schedule the checker.
- Tests: `t_air_alert.py`.

**Account-read review (#757, #1190, #1191): proposal only, no change to account reads (needs Opus review before any).** Already in place: in-line retry with backoff and Retry-After (`read_with_retry`, #760), a shared cooldown after a surviving 429 (5 s doubling to 60 s, with jitter), single-flight and 30 s reuse for display reads (#1190), failure and read-count logging. Sizing and buying fail closed when the balance cannot be read, which is why #757 showed "balance couldn't be read". Possible follow-ups, none implemented: (1) share one account cache across the watcher's two engine copies (the #1190 follow-up; biggest cut in 429s); (2) page fills incrementally instead of re-reading all pages; (3) a longer last-good balance reuse for display only, never for sizing. Each touches the money-path read or its cache, so none is tiny and safe enough to do without review.

ROADMAP: none
