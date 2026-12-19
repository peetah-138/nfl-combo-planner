# Hedge scan review notes (test and doc only)

**Section:** Hedge budget (`docs/claude/in-game-trading.md`, the hedge spend read), follow-up to `hedge-followups-1217` (#1366), whose change file was folded into the release notes.

Non-blocking notes from the money review of #1366. No engine or watcher code changes.

- Known gap, added to the list from #1366: each fail-closed scan episode makes old, already-aged-out damaged rows count one extra day (it only ever over-counts, and only matters if fail-closed scans happen daily).
- Tests added to `t_hedge_followups_1217.py`: the forced save at the "no unstamped row left in the log" branch of `_fa_hedge_scan_body` (leftover `_FA_UNSAVED` marks plus a memory file: the file is rewritten and the marks clear; a failed write keeps them), and `share_account_cooldown` leaving the watcher's engine copies holding the same `_FA_UNSAVED` set object (repeated calls keep it shared, a mark made via one copy is seen by the other).

ROADMAP: none
