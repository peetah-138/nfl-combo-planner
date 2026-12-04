# Full auto's overlap check now fails closed (#880)

Full auto can add extra bets to an approved panel, and before it does it checks that the game does not already carry too many open bets or too much money at risk. Until now that check answered "all clear" whenever it could not read something, apart from the account itself (which #818 already covered). Unreadable settings, unreadable open singles, an unreadable panel, or a missing balance (which silently dropped the money-at-risk rule) all let an extra through.

Now full auto reads all of those strictly. This is stricter than before, but not fully as strict as the killer-deal check. If any settings, panel or balance source it can detect as unreadable fails, or the balance needed for the money-at-risk rule is missing, every extra is skipped for that pass and one plain line says so in the log.

Two known gaps remain: the panel is read through a database helper that swallows database errors, so a real database error still counts as "no panel bets"; and the open singles are read from memory and never raise, so singles that are not loaded look like "none".

- It only ever leaves an extra out. It never adds a buy, and sells and guard exits are untouched.
- When everything reads fine, the answers are identical to before, for both clear extras and extras on a game over the line.
- The lists and screens that show greyed-out games keep the old forgiving behaviour; only full auto's money gate is strict.
- Tests cover each unreadable source, the balance being unknown, the one log line, and the unchanged readable case.
