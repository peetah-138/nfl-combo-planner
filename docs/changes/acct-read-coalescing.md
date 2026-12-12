# Fewer Kalshi account reads (429 slow-downs)

**Section:** Engine / Kalshi reads

The web app's "money moved" reads now queue on the shared read lock and reuse an answer a read finished after the money stamp, instead of each sending four requests. Display polls reuse the cached read for 30 s (was 15 s) while nothing has moved. Guard reads (max_age 0), urgent sell reads, and any read after a buy or sale (cache zeroed) are unchanged and always go to Kalshi. An hourly counts line (sent, cache, waited, guard) is logged so the cause of the next burst can be measured. Not done: sharing one cache across the two engine copies (separate follow-up).

ROADMAP: none

Follow-up: only the sell decision (autosell_pass) asks for an uncached read (max_age=0). The Live rebuild's urgent read still uses the 60s cache and the hub cache, so rebuilds every 5s do not multiply Kalshi requests. A test counts requests over twelve rebuilds and fails on the blanket "urgent skips the cache" mutant.
