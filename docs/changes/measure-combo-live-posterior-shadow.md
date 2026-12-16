# Measure: combo live-posterior shadow (would a per-game chance beat the fixed exit bar?)

**Section:** Fair prices and data (shadow evidence), Selling

MEASURE ONLY. No order is placed, no sell path changes, and nothing in the app reads the new numbers. It is the evidence step for retiring the fixed combo
exit bar `EXIT_Q_MIN` in favor of a per-game, state-aware call.

## Why

A single bet already has a live posterior (`live_posterior`: the pregame chance moved by the live score and clock). A combo has none: the release notes say
"Combos keep the fixed EXIT_Q_MIN (no combo-level posterior)". Its chance is built from each game's market price, and the smart-sell bar sells a profit
only while that chance is at least `EXIT_Q_MIN` (50%). Nothing measured whether a posterior-based chance would have called those holds and sells better.

## What it does

- **Shadow chance.** `cps_combine(q_fix, legs)` (pure) takes the combo's current chance and, for each open leg that has a model posterior, swaps that leg's
  market price for its posterior: `q_post = q_fix x prod(posterior / market)`. Each ratio is held to 0.25x..4x, a leg priced outside 2%..98% is left
  alone, and the result stays inside 0.001..0.999. This is the same independence treatment the combo's own chance already uses (no new correlation model).
- **Which legs.** `cps_legs` adjusts only a win pick that is in play, on a fresh score feed, not at a break, with a posterior that has a model in it, and
  that is the only open pick in its game (two open picks in one game are correlated, so both keep their market price). Spread and total picks, a soccer NO
  pick, and a leg with no pregame chance are left at market price. Read from memory only, no fetch.
- **Counterfactual.** `cps_record`, called from `take_profit_reason` after the decision is made, re-runs the same pure `exit_policy` with the shadow chance
  and the exact same parameters and records both answers: hold or sell, and the reason.
- **Which combos.** Only combos with a game in play. A rough combo or one with no leg posterior is recorded as a skip (`rough`, `no_post`).
- **Table `combo_post`** (counts and cents only): time, ticker, day, legs left, legs adjusted, both chances in basis points, sale and cost in cents of a $1
  payout, both answers and reasons, skip, outcome, whether it was cashed, process. A row is written when the pair of answers changes, else at most every
  2 minutes per combo (a skip every 30 minutes). Settle labels (`cps_settle`, from `live_view`'s finished-combo branch) fill `outcome` once; a cashed
  combo is labeled only once its own picks have finished.
- **Bounded.** 90 days and 60,000 rows (pruned at most every 6 hours), plus an entry in the history size guard's spec list; the writer pauses when the
  guard pauses the recorders. Writes go through the momentum shadow's background queue.
- **Kill switch** `combo_post_rec_off`, default OFF = recording ON. True, a junk value or an unreadable settings file stops recording. Registered in all
  six places (CFG, SHARED_KEYS, WATCHER_SYNCED, the settings-page switch, the watcher's SYNCED and set-keys, settings.js).

## Report

`python3 tools/combo_post_report.py --db <history db>` (read-only copy, no network, no balances, no tickers in the output):

- agreement rate over rows that have a posterior (skips counted apart);
- for disagreements, the first row per combo and direction: A (posterior would sell, bar held) edge = sale - hold-to-settlement value, B (posterior would
  hold, bar sold) edge = hold value - sale; settled combos only;
- mean edge per direction and overall, with a one-sided 95% lower bound from a day-resampling bootstrap (not computed under 3 days);
- a `RESULT combo_post ...` line and `READY` (at least 30 observations over 5 days and a lower bound above zero) or `KEEP MEASURING`.

READY would justify a forward trial behind its own gate, never a trade by itself.

## Caveats

The outcome is the hold-to-settlement counterfactual and is gross of the sale fee. The bar's decision is recorded, not whether a sale executed. A combo
cashed out is labeled only after its own picks finish. Legs the shadow cannot judge keep market price, so the shadow understates the posterior's effect.

## Tests

`tests/suite/t_combo_post_shadow.py` (combine, legs, rows and throttle, kill switch and size-guard pause, retention and settle, sell-path isolation and
six-place registration, report numbers) and an extended `tests/suite/t_db_guard.py`.
