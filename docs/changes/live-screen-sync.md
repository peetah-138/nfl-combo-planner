# Live screen updates with the alert (live-screen-sync)

**Section:** Live page

Owner report: pop-up alerts arrive but the Live screen is often several seconds behind. Cause: an alert (or idea,
advice, settled, score event) is published on the event stream the moment it fires, and the open screen refetches
`/app/api/live` at once, but `api_live` serves its on-hand snapshot until it is `LIVE_FAST_SECS` (5s, game on) or
`LIVE_SLOW_SECS` (30s, nothing live by the ESPN scores: tennis, EuroLeague, UFC, quiet hours) old. So the refetch
returned numbers from before the alert: 0-5s behind in a game, up to 30s otherwise (about 2.5s on average in a game),
until the next `tick` after the following rebuild. The 5s client poll and the 30s SSE-connected poll skip never helped:
the lag was the server snapshot, not the client.

Fix (display and transport only): `Bus.hooks` run before an event is queued; the web app registers `mark_live_dirty`,
which stamps `LIVE["dirty"]` for kinds in `LIVE_DIRTY_KINDS` (alert, idea, advice, settled, score). `live_moved()` now
also returns true when `live_dirty()` (the stamp is newer than the build start and the snapshot is at least
`LIVE_DIRTY_MIN_GAP_SECS` = 1s old), so the next read rebuilds from this app's existing caches and the screen shows
the alert's numbers when the alert appears. At most one extra rebuild per second in a burst.

Never touches: the Kalshi/ESPN call budget (no cache is cleared, no read is forced, the recorder's 30 calls/min and the
36/min score ceiling are unchanged), any order, sale, stop-loss or money path, or Pi (ROLE_BACKUP) behaviour. Client
files are unchanged.

Tests: `t_live_sync.py` (real `Bus` hook ordering and failure isolation, constants, wiring).

ROADMAP: none
