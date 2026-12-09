# Copy and nits after release 181

**Section:** the live recorder status line and settings text, the full-auto spend line

Wording and small safety fixes from the release 181 reviews. No behaviour or threshold change to anything that buys or sells, and no version bump.

- **Recorder status line in plain English.** "Recording live games (last saved a few seconds ago).", "Recorder is on; no game is being recorded right now (last saved 2 days ago).",
  and "Recorder is having trouble saving; it will keep retrying." Times use seconds, minutes, hours or days. Trouble is judged on the last 10 minutes of errors and drops
  (the recorder saves a running count), not the lifetime total, and Kalshi's slow-down (429) replies never count.
- **"Waiting" split three ways.** Nothing ever saved: "No game recorded yet." Stopped while a game was in play: "Recorder stopped saving; check the Mac." The Pi: "Recorder runs on the main Mac only."
- **Hidden when off.** The full-auto card no longer shows "Live recorder: off."
- **Settings text** says it asks Kalshi for public prices about every 2 seconds, with a hard limit of 30 a minute, records games you hold a bet in or the app is watching, and slows down or stops when Kalshi asks.
- **Spend line** reads like "Daily cap at 30% of yours (cut back after recent losses and autopilot is trimming it)", no "x" arithmetic.
- **Trial actions** wording is left as is: the count mixes sales, cuts and hedges and is not split by kind, so "trial sales" would not be accurate.
- **Nits.** `live_ticks.db` (and its WAL files) set to owner-only after opening, best effort. The status view and `tools/live_ticks_report.py` open the file through `Path.as_uri()` plus `?mode=ro`.
  The single-market order-book URL quotes the ticker. The size cap thins only the larger table. On a 429 the recorder stands down on its own back-off even if the account cooldown is not running,
  counted as a slow-down, not an error. Errors are counted by place and shown by the report tool. A restart no longer overwrites the saved last-save time with zero.
- **Tests.** `t_live_recorder.py` (every state, recent-window trouble, 429 not an error, chmod, URI, URL quoting, large-table prune, errors by place), `t_autopilot_stake.py`, `t_post180_cleanups.py`.
