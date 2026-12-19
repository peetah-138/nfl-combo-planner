# CLV scorecard (measure only)

**Section:** Full auto and autopilot > "Release 147: Buy-timing data" (same `timing_log` data; `tools/timing_report.py` is its sibling).

`tools/clv_scorecard.py` is a read-only report (`--db FILE` opens the history file with `mode=ro`; `--prod` goes through
`tools/read_prod_logs.py`; `--json` for the numbers). It makes closing-line value the main scorecard: the market's closing
price minus the price we actually paid, in cents per contract (positive = the market moved our way after we bought). CLV needs
no result, so it fills in far faster than profit.

Checked first, not duplicated: `tools/timing_report.py` already cuts net dollars, ROI and CLV (against the BUILD price) by
hours-before bucket and league, flagged under 20 bets. `tools/model_vs_closing_line.py`, `audit_trail_report.py` and the
calibration tools do not cover entry-price CLV. So the new tool reuses timing_report's league names and read-only plumbing and
adds what was missing: CLV against the price paid (`timing_log.p_buy` and `close`), the cut by bet type (single / 2-3 legs /
4+ legs, leg count from the saved panel bets), cheap longshots (paid under 30 cents), live entry vs pregame, entry-age
buckets, and a plain-English top-5 "what loses and what does not".

Rules: output is counts, rates and cents per contract only (never dollars, balances or identity). Under 30 bets with a
readable close a group is flagged TOO FEW BETS TO TELL and never ranked; the summary calls a group "loses" or "does not lose"
only when the 95% band around its average CLV clears zero, otherwise it is "unclear" (counted, not named). Live buys have no
closing price (it came before them), so they show a count and realised cents per contract only. Real and paper are reported
apart. Nothing is written, no new table, no engine change, nothing the app calls.

Tests: `tests/suite/t_clv_scorecard.py` (synthetic history file: exact cents, rates, buckets, longshot and net cents per
contract, too-few flag, verdicts, no dollar sign, bad numbers stay None, read-only).

ROADMAP: none
