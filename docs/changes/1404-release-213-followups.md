# Release 213 review follow-ups (issue #1404)

**Section:** Standing orders and the overlap guard (docs/claude/daily-panel-and-pots.md); report tools.

Money path (needs Opus review): the first three bullets.

- **A resting standing order is re-checked.** `maker_pass` asks `killer_overlap` (same Settings switch and numbers as before, no new
  kill switch) for every real order still resting. A game at the overlap line, counting the game WITHOUT that order
  (`killer_exposure(exclude_maker=ticker)`), cancels it; open bets or balance unreadable cancels it too (fails closed). Only ever
  cancels: no buys, no sizing change. Switch off, watch (paper) orders and a clear game behave as before. Tests: `t_maker_resting_overlap.py`.
- **A failed cancel keeps the order counted (security review).** `maker_cancel` marks a real order cancelled only when the DELETE worked, or
  a status read confirms it is gone (canceled, executed, expired, or a STRUCTURED 404: `.status == 404`, or a relayed error ending "(404)"; text that merely contains "404" does not count). A confirmed-gone order keeps any fill it got first (status `filled`; `executed` counts as filled even with no count). Otherwise it stays `posted` (still counted by `maker_open`,
  `killer_exposure` and the committed total) and the cancel is retried next pass, so nothing replaces it. Applies to every cancel reason.
  Test: `failed_delete_stays_posted`, `gone_confirmed_clears` + mutant.
- **`maker_pass` stops for the pass on an unreadable overlap read** (`break`, no per-candidate asking); the resting-order check and the
  posting check share one `ov_memo`. The log lines name the game.
- **Panel Add anyway (review of #1396).** (A) the loop that adds waiting panel bets to an `over_ok` list only touches games covered by
  THIS call's tap, so a later add without a tap never widens an earlier allowance. (B) the saved baseline is clamped to the page's
  tap-time figures (`KEY~n~risk`) when it sent them. Tests: `t_panel_overlap_widen.py`.
- `tools/combo_suspect_report.py`: the standard error counts each distinct combo once (repeated quotes are not independent).
- `tools/clv_scorecard.py`, `tools/exit_cap_report.py`: read-only DB URI via `pathlib.Path.as_uri()` + `?mode=ro`.
- Wording: fresh-sale spring skip says "under what was paid"; the #1396 panel skip line names the game.

Already done by #1396 (not repeated): the per-pass `memo` in `killer_overlap`, distinct-combo counts in the report.

ROADMAP: none
