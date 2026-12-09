# 253 - live_q_stack (H4): a per-game-state win-chance model, shadow only

Nothing here drives a buy, sale, size or veto. The model's number is written next to Kalshi's mid in the chooser's shadow rows and read only by an offline report.

## What it is

A small regularised logistic model per league family (basketball, football, hockey, other), fitted on game state:

- z = lead / (sd * sqrt(time left)), capped at +-8, with the lead taken from the pick's team's side.
- possession (+1 pick's team has the ball, -1 the opponent, 0 neither or unknown).
- the Kalshi mid, as a log-odds input, for the stacked variant.

`state` is the model from the game state alone. `stack` is the model with the mid as an input, ridge-pulled toward "weight 1 on the mid, everything else 0", so with no evidence it equals the mid. League intercept and z-weight offsets are shrunk toward the pooled fit, so a thin league cannot swing it. The pure functions (`lqs_*`) live in the engine file because the updater ships specific files; the report loads a throwaway engine copy, so there is one copy of the maths.

## The gate (per league)

PASS only if all hold on out-of-sample rows: 1,000+ game-states from 100+ games; Brier below the mid's, with the 95% range (whole games resampled) entirely below 0; every decile with 20+ states within 2 points of observed. Anything else is FAIL, with the reasons printed.

## The report: `tools/live_q_stack_report.py`

Offline and read-only. `--ticks` (live_ticks.db) is the only source with the mid next to the state, so it is the only one the gate reads. Games are placed by the day of their first state row and cut into forward-chaining folds: each fold is fitted on earlier days only and scored on the next block, so no game is in both and the future never trains the past. `--history-db` supplies who won (wp_outcome); without it a winner is read from a game's last state only if that state is final, otherwise the game is dropped and counted. `--cache` runs the state model against the base rate on hist_bootstrap data (latest season held out); that data has no mid and no date, so it is never a test against the mid. Output is probabilities, counts and verdicts only.

## The shadow hook

`lqs_hook(ticker, side, inp)` is called once from `_chooser_row` (inside a try/except that ignores any error), for a live single win pick with a fresh score and a two-sided book. It reads the in-memory score cache and the cached book only, takes no lock, does no I/O, and returns seven values: `lqs_mid`, `lqs_state`, `lqs_stack`, `lqs_d` (lead), `lqs_t` (time left), `lqs_poss`, `lqs_v` (version). Defaults (state weights, stack mix 0.2) are untuned placeholders.

New nullable columns on `chooser_shadow` are added by the existing `_add_column` loop in `_chooser_table`; if they cannot be added the chooser keeps writing its old row (`chooser_flush` only includes them when they exist). Old rows stay NULL.

## Honest expectation

The market mid currently beats our models, so the expected verdict is FAIL for every league until the recorder has gathered enough games. A FAIL is a result, not a bug. Nothing should consume these columns until a league passes and an isolation review says so.

## Tests

`tests/suite/t_live_q_stack.py`: model maths, calibration, no leakage across the time split, the gate verdict (size, tie, worse, miscalibrated), the report on a synthetic live_ticks.db (read-only, no tickers or dates printed), hook exception-safety and decision parity (on, off, raising), and old-database migration including a failed column add.
