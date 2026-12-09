# 248: graduated live chooser, a small capped exploration share from day one (ENABLED)

This ships ENABLED (`chooser_graduated`, default on). It uses the merged pooled posterior (#1075, already on develop).

## What turns on

- `chooser_live_fraction(league, action)`: the share of positions the chooser decides. 10% to start, plus an evidence term from the pooled posterior (P(beats HOLD) and n), at most 50% without the old gate. It reaches 100% only where the old strict `chooser_live_gate` passes. Assignment is per position by a stable hash (salt `chooser-explore-v1`), so a position in at 10% stays in at 20%.
- SELL and CUT first. HEDGE stays at 0% until at least 10 real SELL/CUT fills exist. Double-down is untouched.
- Inside the share the chooser's EV (5 cent edge) decides in `auto_sell_now` and the pickers. The fixed smart-sell (`EXIT_Q_MIN`) and the learned/default loss cut are only the fail-closed fallback: positions outside the share, a stale or unreadable share, any exception, or a HOLD with no real offer.
- Where the old gate has passed the share is 100%, so the chooser also overrules smart-sell there.

## Honest about the models

Today the Kalshi mid beats our win-chance models. An exploration decision never runs on the unshrunk model number: the chance is pulled halfway to what the real offer implies, and no real offer means no decision. Any edge has to come from price, state, fees and variance.

## Budget and back-down

- Hard weekly budget: exploration spend (contracts times price of acted `source='explore'` rows, plus approvals not yet saved) never exceeds 15% of the effective daily cap. At the default $30 cap that is about $4.50 per week, which allows very few explore sales. It is re-read at act time with Pause, the daily cap, Full auto's brake and loss limit.
- Back-down: acted exploration rows with P(beats HOLD) < 0.2 over 15+ episodes, or a fill gap (model value minus what fills got) over twice the 5 cent edge across 15+ pairs, halve the share (again at 30+ and 60+). Under 2% reads as 0: the only path to zero, and it recovers on its own as evidence does. No stored off switch.

## What stays untouched (outer limits)

Pete's stop-loss (`sl_ready`), plan cash-out, full slate, take-profit and lock-in settings, Pause, the daily cap, Full auto's limits, the fresh-score, in-play, two-sided-book and real-price floors.

## Recording

New `chooser_shadow` columns `source` and `contracts` (idempotent `_add_column`). Acted exploration sales are rows with `acted=1`, `source='explore'`. A sale that agrees with an overruled rule is stamped with that rule's action in `rules_did`, so it is not scored as beating HOLD.

## Proof

`t_chooser_graduated_live.py` (hash stability, evidence, budget, outer limits, shrinking, fallback, back-down, HEDGE wait, overruling, and mutants). `chooser_gate_frozen_236.py` unchanged. Two existing tests updated for the new code text (`t_chooser_ask_nominate.py` mutant strings, `t_chooser_cuthedge.py` runs its old-rules scenario with the switch off).
