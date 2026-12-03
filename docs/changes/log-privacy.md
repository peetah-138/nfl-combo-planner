# Log privacy: no dollar figures in server logs

Rule: real account balances and amounts never appear in logs, issues, tests, docs or commits. The server logs are readable through
`tools/read_prod_logs.py`, so every log, print and console call was audited.

## Audited

`nfl_combo_planner.py`, `watcher/combo_watcher.py`, `tools/*.py` (and subfolders) by a scan of every call named log, print,
console_note or similar, looking at string literals and money formatters. `watcher/spa/*.js` has no console output of amounts.

## Changed (now say "amount not logged", or use counts and percentages)

- Paper exposure line: no more biggest-game amount, day total or settled net and staked money. It now shows percent of the
  bankroll for the biggest game and the day, and "made money / lost money" plus a percent return for the settled bets the rules
  would have stopped.
- Full auto timing skip: no longer prints the stake of the skipped buy.
- Combo build note: no longer prints the total staked.
- Auto cash-out retry note: no longer prints the sale and agreed amounts.
- Momentum "would sell" note: no longer prints the offer and cost; says above or below.
- Web buy line in the watcher: no longer prints the stake.
- Real-offer decision notes: no longer print the estimate, offer or bar in the note text.

## Left as is, on purpose

- Per-bet profit and loss in learning sentences shown in the app screen.
- The watcher's "real offer for ..." line (an exit price of one held bet, not a balance). Worth a second look if Pete wants
  exit prices treated as private too.
- The numeric `offer`, `bar` and `est` fields stored in the decision-log rows (data fields for the app screen, not log text).
- Research tools that print cents per dollar staked on public market data.

## Guard

`tests/suite/t_log_no_dollars.py` runs the exposure line with a bankroll and checks no dollar sign appears, and scans every audited
call site for a dollar literal or money formatter, with a short reviewed allowlist.

## Release 160 nits (same change)

- The CLV veto "stays open" log line is now once per window per panel day.
- `pushFired` in `watcher/spa/cheer.js` drops duplicate keys.
- A fading-edge step on a frozen or never-expiring-held setting is still skipped (regression test in `t_edge_decay.py`).
