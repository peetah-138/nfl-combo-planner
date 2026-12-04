# Full auto's overlap check: two more gaps closed (#883, follow-up to #880)

**Section:** The daily panel / Full auto. Skip-only: it can only leave an extra out. It never adds a buy and never
touches sells, hedges or the guard exits. Pause, the caps and rule 8 are unchanged.

Full auto checks each extra bet against the game limit (how many open bets, or how much money, may sit on one game).
#880 made that check refuse to guess when a source could not be read. Two sources could still look like "nothing
there" when they were really unreadable:

1. **Today's panel.** The check read the panel through a database helper that swallows database errors, so a real
   error looked like "no panel bets today". Full auto already holds the panel it is working on, so it now hands that
   panel to the check (`panel_items`) and the database is not asked at all.
2. **Open singles.** The check read them from memory, which never fails, so singles that had never been loaded from
   the account looked like "no open singles". In the strict path, memory that was never filled from an account read is
   now treated as unreadable: every extra is skipped for that pass with one plain log line. An account that was read
   and truly has no singles still reads as empty, exactly as before.

The display lists, the watcher and killer deals' own overlap check use the lenient path and behave exactly as before.

Tests: `t_acct_failclosed.py` (a database error with the panel handed in no longer skips; a panel bet on the game still
counts; unloaded singles skip with one log line; loaded-and-empty gives the same answers as before; the display path
never raises).

Depends on #882 (the strict read from #880). This branch is based on it.

Follow-up from review: a new check (t_seen_flag) covers the real steps that mark the account and singles as "read at least once", and confirms a failed positions read leaves the mark unset. The hub shortcut in the account read was checked: only the web-app copy takes it, the watcher's own engine copies read the account directly and set the mark, so nothing changes there (a short comment records this).
