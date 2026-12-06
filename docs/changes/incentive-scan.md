# Kalshi incentive scan (profit research, shadow only)

**Section:** Profit research tools (next to `maker_drift_report.py` and `resting_bid_replay.py`)

`tools/incentive_scan.py` answers one question in plain terms: Kalshi's liquidity incentive program pays members for
resting orders even when they never fill, so what would resting orders earn per dollar, compared with what a fill costs us
(maker fee plus the price drift we measured on our own resting fills)? It is read-only: public GET requests only (no
login, no key, no order, no cancel, no money movement), it never imports the engine, and it changes nothing live. The
program is reported to end on Jan 1 2027 unless renewed, so the tool also counts programs that already run past that date.

**How Pete runs it on the Air** (from the repo folder, nothing else needs to be running):

    python3 tools/incentive_scan.py
    python3 tools/incentive_scan.py --db ~/combowatch/combo_history.db     # adds our real fee ratio and adverse drift

Use a COPY of the history file for `--db` (the tool opens it read-only and works on its own private copy anyway).
Options: `--size 100` (contracts we would rest per side), `--top 15` (order books to read), `--out file.txt`, `--json`.
Paste the three `RESULT` lines at the bottom back to Claude:

- `RESULT incentive_api` : whether Kalshi's public `GET /incentive_programs` answered, how many active liquidity programs,
  how many run past 2027-01-01, how many markets were scanned.
- `RESULT incentive_scored` : how many were scored, how many have "fill room" of 100% or more (the reward covers the cost
  even if the whole resting size filled each day), how many have thin competition, and how many replayed fills backed the drift.
- `RESULT incentive_verdict` : `WORTH_A_LOOK`, `NOT_WORTH_IT_AS_MODELLED`, `PROXY_ONLY_NO_REWARD_DATA` or `INCONCLUSIVE`.

What it does: reads the active liquidity programs (market, target size, reward per period), reads each top market's public
order book, finds the reference price (walk down from the best bid until one fifth of the target size is covered), assumes
we rest `--size` contracts at that price on both sides with the pool split half per side, and works out our share, the
reward in cents per dollar resting per day, the cost per fill, and the fill room. If the public endpoint is not usable
(error, empty, needs a login) it SAYS SO and falls back to a proxy: open markets ranked by 24h volume per cent of spread,
which shows where a quote would be busy but not what it would pay. Pool sizes also appear on each market page on kalshi.com.

Assumptions printed in every report: `period_reward` is read as 1/100 of a cent (check against a market page before
believing a number); per-tick discount for orders worse than the reference is ignored; the maker fee is the observed
ratio from our real resting fills when there are at least 3, else the taker formula (cautious: most series charge makers
nothing); adverse drift is used only with at least 20 replayed fills. Output is cents, ratios and counts only: no account
amount, no dollar balance. Any live resting orders for incentive capture need Pete's decision and tax paperwork first;
this tool never places one.

Tests: `tests/suite/t_incentive_scan.py` (fake API responses, no network): the reference-price rule, both book shapes,
share and reward math, the proxy fallback, unreachable Kalshi, the read-only history file, no engine import, GET only.

ROADMAP: none
