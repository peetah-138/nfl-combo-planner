# Heartbeat and calmer wording when the Mac is unreachable (#1165)

**Section:** Watcher / web app

The watcher logs a heartbeat: one "watcher running" line per 10 minutes, and a line naming the gap when the Mac slept or was paused. When the phone is online but cannot reach the Mac, the banner now says "Last heard from your Mac Xs ago" (an offline phone keeps "Updated ..."). `tools/check_air_reachable.py <address> [--watch]` checks from another machine whether the Mac answers.

ROADMAP: none
