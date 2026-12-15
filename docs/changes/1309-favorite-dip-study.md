# Favorite-dip study: does a heavy favorite that falls behind early get priced too low? (issue #1309)

**Section:** Research tools (measure only)

New offline tool `tools/dip_study.py` tests one hypothesis: a heavy pregame favorite (60/65/70/80%+) that falls behind early (the
opponent scores first, or the favorite trails by N) is priced too low at the dip, so buying there and selling the recovery with a
resting sell (no wait for resolution) nets a profit after fees. Findings and the honest per-sport verdict are in
`docs/design/favorite_dip_study.md`.

How it works: `fetch` copies the recorder's settled win markets and their ~1-minute bid/ask/lead paths through the existing
read-only, credential-scrubbed log window (`tools/read_prod_logs.py` style; only `bp_mkt` and `bp_path`, one SELECT at a time,
paced under the rate limit, resumable). `espn` pulls public ESPN score timelines (1 request a second, two allowed URL shapes) to put
a score lead on Kalshi's public 1-minute candles (the cache `tools/kalshi_history_replay.py` fills), which gives years of NBA and
NFL games instead of three weeks. `report` runs the sweep: favorite threshold x trigger x dip size x entry mode (ask now, next
ask, resting bid) x sell target x horizon x unfilled policy, with the standard taker fee on entry and on the sell, controls
(favorites that never trailed, a random in-play moment, a price dip while not behind), game-clustered bootstrap ranges, a
time-based 70/30 split (best cell chosen on the first 70%, scored on the last 30%), a pre-registered headline cell, and a verdict
that needs 30 test games, a range above zero and a win over both controls.

Nothing here trades: no keys, no orders, no balances, no engine or watcher change. Local copies live outside the repo
(`~/dev/research/dip-study`). Tests: `t_dip_study.py` (hand-worked fee, trigger, entry, sell-fill, hold, cut and control cases; the SQL
allowlist; a fetch with a path longer than one answer, a 429 retry and a rerun; the ESPN team-code split, timeline and URL
allowlist; an end-to-end world with a built-in edge that must be found and one with none that must not; 16 mutants).
