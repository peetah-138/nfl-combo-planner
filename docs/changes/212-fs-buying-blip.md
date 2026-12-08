# Full-slate buy no longer pauses automatic sales for a moment

**Section:** Behind the scenes (safety). No change to what is bought, and no new automatic money movement. No dollar amounts anywhere in
this note.

**What was wrong.** Each full-slate buy attempt first marks its claim as "buying", then saves the combo's Kalshi market, then sends the
order. In the seconds between the first step and the second, the claim had no market, and `fs_identity` read that as "a held ticket's market
is unknown". Automatic sales of long-shot and many-leg combos paused briefly on every attempt (every 30 minutes while the price was under
the cut-off), and the log line told the person so.

**Fix.** A market-less claim in state "buying" that is under 120 seconds old (`FS["buy_grace"]`) no longer counts as unknown. This is safe
because the market is saved strictly before any order can be accepted (`fs_record_identity`; if it can't be saved nothing is bought), so a
claim with no market cannot have an order yet. `_fullslate_pass` still turns a "buying" claim older than 300 seconds into "check" (fail
closed, unchanged); between 120 and 300 seconds it counts as unknown. An age that is missing or in the future is also unknown.

**Not changed.** "check" and "bought" claims, claims that have a market, and the no-history-file and database-error paths freeze exactly as
before.

**The line printed twice.** The once-an-hour throttle lived in `MINE`, which is per process, and the watcher and the browser-app process
each have their own, so each printed once. The throttle (`_fs_told_hourly`) now takes a lock and also keeps a small stamp file next to the
engine, so both processes share the hour. It covers both the "market is unknown" line and the "can't tell which held tickets" line.
