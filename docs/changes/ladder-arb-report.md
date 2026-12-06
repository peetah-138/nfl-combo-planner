# Ladder consistency report (profit research, shadow only)

**Section:** Profit research tools (next to `maker_drift_report.py`, `resting_bid_replay.py`, `incentive_scan.py`)

The earlier profit research listed "structural" checks as a cheap idea that needs no forecast: inside one game, the chance
of "over the higher number" can never be bigger than "over the lower number". If the prices we recorded ever broke that
order, buying the lower strike's YES and the higher strike's NO would pay at least one dollar whatever happens. This tool
asks, using only prices the watcher already stored: did that ever show up, how big was it after fees, and how long did it
last? It is read-only and offline: no Kalshi call, no login, no order, it never imports the engine and changes nothing
live. Nothing in the app reads it. It has no on/off switch because it has no live path to switch off.

**How Pete runs it on the Air** (from the repo folder; use a copy of the history file):

    python3 tools/ladder_arb_report.py --db ~/combowatch/combo_history.db

Paste the two `RESULT` lines at the bottom back to Claude:

- `RESULT ladder_counts` : strike pairs compared, how many looked locked after fees, in how many games, longest streak in minutes.
- `RESULT ladder_verdict` : `NONE_SEEN`, `LOCKS_SEEN` or `INCONCLUSIVE` (under 200 pairs compared).

Reading it: a lock count is a ceiling on what was available, not a profit estimate. Prices are recorded about a minute
apart, the size at the touch is unknown (it may be one contract), the two legs can move between orders, and Kalshi's fee
schedule per series is unconfirmed. Even `LOCKS_SEEN` only means a live, order-level check is worth designing, and any
trading on it would need Pete's decision first. Output is cents and counts only.

Tests: `tests/suite/t_ladder_arb_report.py` (crossed ladder found net of fees, ordered ladder not, sample-size gate,
streaks, untouched source file, degraded file, no engine import, no network).

ROADMAP: none
