# Fixed bars in the sell paths: census and retirement order

Measure only. This note and `tools/knob_census.py` change no setting, size or order. They list where the engine still
decides a sale with a fixed number, so each one can be retired into the live posterior (the chooser) one at a time, on
evidence, with the smallest blast radius first. The scanner reads `nfl_combo_planner.py` as text; it never runs it.

Run it: `python3 tools/knob_census.py` (add `--json` for the full rows, `--max-depth` and `--decision-depth` to widen).

## What it counts

1. **Sell sinks**: the functions that build a `{"action": "sell"}` order for `/portfolio/orders`. Today: `post_sell` and
   `sell_single_now`. A third sink appearing is itself a finding (a new place money can leave a position).
2. **Sell paths**: functions that reach a sink within 3 calls (`d1`..`d3`), plus the decision functions below them whose
   names say they decide a sale (`via`), to 2 calls down. Exit, take-profit, cut, hedge, trail, floor, chooser, policy.
3. **Bars**, in three kinds:
   - `literal`: a comparison against a bare number other than 0, 1, -1.
   - `fixed`: a module-level constant used as is (`MORE_FLOOR`, `HEDGE_LOCK_SHARE`, ...).
   - `default`: a constant used only as the fallback of a `.get(key, CONST)` / `g(key, CONST)` read. Self-tuning or a
     setting may override it, so it is a tunable's resting value and is not on the retirement list.
   Comparisons that are plumbing (ages and clocks, cache sizes, retry counts, rounding tolerances, the fee fact) are
   counted as `plumbing` and left out of the order. A bar that is also a registered knob key is marked.

## Snapshot (develop at the time of writing)

| item | count |
|---|---|
| sell sinks | 2 (`post_sell`, `sell_single_now`) |
| sell-path functions (within 3 calls of a sink) | 25 |
| decision functions below them | 116 |
| functions with at least one hard bar | 19 |
| of those, shadowed by the chooser | 4 |
| bars: literal / fixed / default / plumbing | 5 / 24 / 10 / 70 |

Numbers drift as the engine changes; the tool is the source of truth and a test pins that it still finds the known
decision functions.

## Reading the results honestly

- `take_profit_reason` and `exit_policy` show zero hard bars and 1 and 7 defaults: their bars (`TP_MIN_GAIN` 1.25x,
  `TRAIL_FLOOR` 1.1x, `EXIT_Q_MIN` 0.5, the trail arm and drop, `CUT_ACCEPT`) already sit behind `g(...)` reads, so a
  self-tuning value can replace them without a code change. They are the best-placed bars to retire because the plumbing
  exists; what is missing is the evidence that a learned value beats the resting one (see the proof board).
- The `fixed` bars in the chooser-shadowed functions are the real fixed numbers: `MORE_FLOOR` (1.35x profit floor) and
  `MORE_LOSS` (0.15 cut stand-in) in `single_sell_reason`; `HEDGE_LOCK_SHARE` and `HEDGE_LOCK_EXTRA` in `hedge_beats`;
  `LIVE_SPREAD` and `SELL_MIN_CONTRACTS` in `smart_sell_singles`; `AUTO_CASH_SLIP` and `HEDGE_LOCK_EXTRA` in `auto_sell_now`.
- A static scan cannot see a bar that is computed (a number built from other numbers) or read from a dict at run time,
  and a shared constant used in two functions is listed in both. Treat the census as a floor, not a ceiling.

## Recommended retirement order

Rule: functions the chooser already shadows first (it has counterfactual rows, so a bar can move onto the live posterior
with a graduated 10% share and be judged), then fewest callers (smallest blast radius), then most hard bars.

1. `auto_sell_now` (1 caller, shadowed): `AUTO_CASH_SLIP`, `HEDGE_LOCK_EXTRA`.
2. `smart_sell_singles` (1 caller, shadowed): `LIVE_SPREAD`, `SELL_MIN_CONTRACTS`.
3. `hedge_beats` (3 callers, shadowed): `HEDGE_LOCK_SHARE`, `HEDGE_LOCK_EXTRA`.
4. `single_sell_reason` (5 callers, shadowed): `MORE_FLOOR`, `MORE_LOSS`.
5. `chooser_ask_gate`, `chooser_recheck`, `first_offer_floor`, `hedge_fresh`, `salebar_blocks` (offer and quote hygiene, not
   value bars: retire last, and only if a measured miss shows up).

The first candidate for a live retirement PR is the pair in `single_sell_reason` (`MORE_FLOOR`, `MORE_LOSS`) or the
single-game take-profit ceiling, because both have the largest effect on a sale and already have a shadowed twin. The order
above is by risk, not by size of the prize; choose between 1 and 4 by what the proof board shows for `chooser`,
`hold_veto` and `early_cut`. Do not retire any bar while its feature reads COLLECTING with no number.

## Retired so far

- `HEDGE_LOCK_SHARE` as the chooser's hedge prefilter (kill switch `hedge_share_off`, see `docs/changes/retire-hedge-share.md`). The constant stays as the
  fail-closed fallback and for the rules' own auto-hedge. Graduated, not proven: read the proof board on the Air before growing the slice.
- The profit multiple (`floor` x cost, 1.5x start) for a live single the harvest already approves (kill switch `profit_line_off`, see
  `docs/changes/1306-profit-line.md`). Moves toward the cost floor by pooled evidence, shrunk by the spring self-brake. Graduated, not proven.

## Gate for each retirement

A bar is retired only when the proof board (`tools/proof_board.py`) shows the replacing rule PROVE with a net-cents range
above zero after cost, and `tools/ece_all.py` shows the probability it reads is calibrated on the frozen holdout. KILL means
keep the fixed bar. COLLECTING means keep measuring.
