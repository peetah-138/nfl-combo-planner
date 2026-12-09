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

- Hard weekly budget on the EXPECTED GIVE-UP, not the sale value: for each explore act, the mid-implied value of holding minus the real net after fee (zero if the sale beats it). The week's give-up never exceeds 15% of the effective daily cap, and there are at most 10 explore acts (sales, cuts, hedges and vetoes) per week. Approvals not yet saved count and survive a restart (30 minute expiry). Re-read at act time with Pause, the daily cap, Full auto's brake and the loss limit (the existing per-act limits). Settings shows percent only.
- Overruling is safe by construction: the rule is silenced only when the chooser demonstrably acts. If the budget, the act cap, a per-act limit, or the recheck refuses, the old rule sells as before. A veto (HOLD instead of a rule's SELL/CUT) needs HOLD to beat that sale by more than the 5 cent edge, only in the explore share, and uses the same budget. Each veto writes an acted explore row (`would_do=HOLD`, `rules_did=<overruled rule>`) once per position per 6 hours (the stamp and the veto's pending charge survive a restart, and a sale's spend or release never drops a veto's charge), so it feeds the posterior and back-down honestly: a bad run of vetoes halves the share.
- Gate-passed leagues go to 100%, and the chooser also overrules smart-sell there.
- Back-down: acted exploration rows with P(beats HOLD) < 0.2 over 15+ episodes, or a fill gap (model value minus what fills got) over twice the 5 cent edge across 15+ pairs, halve the share (again at 30+ and 60+). Under 2% reads as 0: the only path to zero, and it recovers on its own as evidence does. No stored off switch.

## What stays untouched (outer limits)

Pete's stop-loss (`sl_ready`), plan cash-out, full slate, take-profit and lock-in settings, Pause, the daily cap, Full auto's limits, the fresh-score, in-play, two-sided-book and real-price floors.

## Recording

New `chooser_shadow` columns `source` and `contracts` (idempotent `_add_column`). Acted exploration sales and vetoes are rows with `acted=1`, `source='explore'`. A sale that agrees with an overruled rule is stamped with that rule's action in `rules_did`, so it is not scored as beating HOLD.

## Proof

`t_chooser_graduated_live.py` (hash stability, evidence, budget, outer limits, shrinking, fallback, back-down, HEDGE wait, overruling, and mutants). `chooser_gate_frozen_236.py` unchanged. Two existing tests updated for the new code text (`t_chooser_ask_nominate.py` mutant strings, `t_chooser_cuthedge.py` runs its old-rules scenario with the switch off).
