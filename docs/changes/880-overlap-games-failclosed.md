# Full auto's overlap check now fails closed (#880)

Full auto can add extra bets to an approved panel, and before it does it checks that the game does not already carry too many open bets or too much money at risk. Until now that check answered "all clear" whenever it could not read something, apart from the account itself (which #818 already covered). Unreadable settings, unreadable open singles, an unreadable panel, or a missing balance (which silently dropped the money-at-risk rule) all let an extra through.

Now full auto reads all of those strictly, the same way the killer-deal check does. If any of them can't be read, or the balance needed for the money-at-risk rule is unknown, every extra is skipped for that pass and one plain line says so in the log.

- It only ever leaves an extra out. It never adds a buy, and sells and guard exits are untouched.
- When everything reads fine, the answers are identical to before, for both clear extras and extras on a game over the line.
- The lists and screens that show greyed-out games keep the old forgiving behaviour; only full auto's money gate is strict.
- Tests cover each unreadable source, the balance being unknown, the one log line, and the unchanged readable case.
