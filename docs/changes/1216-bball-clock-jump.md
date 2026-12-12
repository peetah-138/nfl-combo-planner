# Game clock no longer jumps back up (issue #1216; display only)

**Problem.** On a basketball (and hockey, AHL, EuroLeague, college) game sheet the clock counted down on its own between
polls, then suddenly jumped back up. `clkNote` in `watcher/spa/game.js` kept the local countdown running for up to 25 s
after the server showed the SAME time twice (timeout, free throws, dead ball), then reset to the polled value.

**Fix (`watcher/spa/game.js`, `scenes.js` `curClock`).** One helper, `clkVal`, gives the shown time for both the clock and
the power-play timer. Inside a period the shown value never goes up. It ticks only after two polls showed the clock moving,
at most `CLK_TICK_MAX` (10 s) past the last poll; a poll that is behind our tick holds the shown value; a new period label or
a source that rewound by more than `CLK_REWIND` (5 s) resets it.

**Money paths.** None changed. The ticking clock lives only in the page (`S.clk`); no engine or watcher code reads it (a
test checks this). Time-left inputs for decisions still come from the polled score text on the server.

**Tests.** `tests/suite/t_game_clock_monotone.py` (node): running, stopped, free throws, late poll, behind-tick, new period,
rewind, wobble, hockey, with mutants.
