# Single games vs combos: a return tracker and a graduated single-game nudge

**Section:** Panel (building the day's bets)

The tracker. Over the first 512 settled bets singles returned about -15% and combos about -25% after fees. That gap is noise-level (about an 80% chance singles are really better), and when a bet is sold early matters more than whether it is a single or a combo. So the planner now measures both from its own ledger and lets the evidence decide how much to lean on singles. `svc_post` reads the settled `ledger` rows (kinds win/spread/total = single, combo = combo; status won, lost or sold) and keeps, per bet type and per path (held to the end, or sold early), the count, the stake-weighted return after all fees (the selling fee is already in `cost`) and a shrunk spread (same-day bets are partly one outcome, so they count as less than independent). Leagues are pooled with a normal-normal shrink, so a league with a few bets leans on the pool. No time window and no dollar fields: counts, percents and chances only. A combo that spans leagues ("nfl+nba") is its own pooled unit. The evidence number is the pooled chance that singles return more than 0 after the 4-5c round trip, which is a stricter bar than beating the Kalshi mid.

The nudge. `choose_panel_nudged` (the only caller of `choose_panel`, in the panel builder) builds the old panel first. Then a share of eligible singles (spreads and totals included; never combos, never bets in play or already started) gets `prio` +0.05 and the panel is chosen again with a budget capped at the old panel's own stake. The new panel is used only if it is a pure reorder: no more bets than the panel size, no more total stake than the old panel, every bet one that already passed `_qualifies`, every stake exactly its own `_size`. Anything else, any error, an unreadable ledger or no eligible single in the share returns the old panel unchanged. The panel is built twice when the nudge is live (extra compute only). `choose_panel`, `_qualifies` and `_size` are untouched.

The share (`svc_frac_calc`, `chooser_grad_calc`): 10% of eligible singles from day one (a small exploration allowance), growing to at most 50% as the pooled chance rises and the settled count grows to 40, halved at 15, 30 and 60 bets when the chance is under 0.2. It never falls under a 5% floor (exploration stays alive and recovers on its own) and never exceeds 50%. A stable sha256 bucket (own salt `single-nudge-v1`, nested as the share grows) picks which singles are in the share. A failed ledger read (`store_rows_strict`) is no nudge at all; a readable empty ledger is the day-one share. Hourly cache.

Never touches: total stake, the bankroll, the daily cap, the loss limit, streak, max open, Pause, the master switch, fresh score, the two-sided book, the cost floor or any sell logic. It does not buy, sell, size or edit a limit.

Kill switch: `single_nudge_off` (Settings, default False = follows its evidence; True, junk or unreadable = off). Registered in the CFG defaults, `SHARED_KEYS`, `WATCHER_SYNCED` (engine and `combo_watcher.py`) and the phone and settings pages (`settings.js`). Every nudged change is recorded in `single_nudge_log` (record only) and noted on the console every 6 hours.

Report: `python tools/single_vs_combo_report.py [--db FILE]` (read-only) prints counts, type-by-path cells, the singles-minus-combos gap, per-league cells, the sold-early mix and the current share.

Tests: `t_single_nudge.py` (kill switch and its registration, the tracker maths, the share's day-one, floor and cap, fail-closed reads, the never-more-stake and pure-reorder guards, source scans, the report tool, and mutants for each guard).

ROADMAP: none
