# The daily panel's auto-buy respects the overlap line (issue #374)

**Section:** Build page / daily panel (docs/claude/daily-panel-and-pots.md)

In real mode `panel_exec` asks `killer_overlap` (same switch and numbers as killer deals and standing orders) before it
claims a bet. It can only skip or wait.

- A game at the line: the bet is skipped, marked `overlap`, and stays out until the panel is stopped and rebuilt (not offered as an extra,
  not added again, a fresh price says it still wouldn't buy), even if the other bets close later.
- Pete's **Add anyway** on a panel extra is honoured: `panel_add` saves `over_ok` with that bet (what was open on the
  game when the bet is added, plus the panel bets then waiting on it), and the buy goes through unless more has landed
  since. The page's Add anyway list is per game and lasts until reload, so a tap on the Build board covers that game's
  extra too. Full auto never gets it.
- Other panel bets still only `scheduled` don't count, so of two on one game the first in line is bought first.
- Open bets or balance unreadable: the bet waits (`hold: bets`). After 10 minutes one message a day says so
  (`PANEL_UNREAD_AFTER`); if the game starts first, the skip gives that reason.

Tests: `t_panel_overlap.py`.

ROADMAP: none
