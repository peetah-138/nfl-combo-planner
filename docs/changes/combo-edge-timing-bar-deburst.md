# Combo edge: longshot floor, after-fee bar, de-burst (issue #1368)

**Section:** Full auto and autopilot (docs/claude/full-auto-and-autopilot.md), the combo buy path.

Why: in the audit of 12-11..12-18 Full auto bought 25 of 46 pregame combos in the 04:00 PT hour (6-24h before the start, in bursts 10-15s apart), and for all 45 settled combos the fee-inclusive price (cost / pays) was above the model chance `p_first` by 1.1-2.3c. `p_first` is the sharp books' devigged chance (Monte Carlo over `s["fair"]`), NOT Kalshi's price, and `cost` includes fees, so this is a real after-fee deficit. Root cause: `combo_cutoff` accepts 95% of fair, about -5% before fees, and nothing looked at buy time. Realized ROI was -4% (2 legs) and -18% (3+ legs). Average closing-line value by window: 6-24h NHL -3.3 pts (n=14), NCAAMB -4.3 (n=12), NBA -8.1 (n=5); 1-6h was better.

Skip-only parts behind ONE kill switch `combo_edge_off` (default False; True, junk or an unreadable settings file = off = the old rules). Registered in CFG/DEFAULTS, `SHARED_KEYS`, `WATCHER_SYNCED`, both watcher lists, settings.js and the engine `switch()`. The per-league buy-window wait of the first draft is dropped (the skip record only receives CLV, never wins or losses, so it cannot judge a wait on money).
- **Longshot floor** (`ce_longshot_floor`): a combo priced under the floor (dollars paid per dollar it pays) is held, a spring between 0.15 and 0.30 moved by the decayed return of cheap settled combos; a hashed 10% share still goes through.
- **Bar** (`ce_required_pct`, `ce_allowance`, `ce_cal_factor`): the share of fair a combo must be offered at is `(1 - allowance) * (1 + fee on the price) / calibration`, never more than 1.12 (`pct_cap`), well inside the 1.30 COMBO_SUSPECT ceiling, so thin or prior-only evidence is a spring and never a wall. A hashed 20% share of bar-held combos is still bought (`ce_through`, sha256 of the combo-edge-v1 salt, kind and `cell_bet_key`, like cell_through) so the evidence keeps growing.
- **Evidence**: real settled auto combos from the timing log plus settled rank_shadow combo candidates (held or not, so held kinds can recover). Calibration counts only candidates at or above the floor, one row per candidate per day, weighted by 1 / candidates of that game, clamped to 0.5-1.10, half-life 21 days. The read is `rs_cal_rows`, the one named exception to the rank_shadow read ban (t_rank_shadow F whitelists it, and checks only `ce_read` calls it).
- **De-burst** (`combo_deburst`, `combo_deburst_commit`): at most 3 pregame combos per pass and 90 seconds between approving passes. The rest stay on the panel, unwritten, and are seen again on fresh prices.

Never touches: Pete's limits, Pause, the daily cap, the manual panel, full-slate and double-down combos, in-game buys, any sale. Skip-only: never adds, resizes or loosens. Held combos are written as record-only `skip_note` rows under their own source `combo_edge` (not the autopilot filter's). The skip record only learns CLV, so nothing here claims it measures profit.

Also: `CLV_VETO["min_days"]` and `FAL_TIMING["min_days"]` go from 42 to 28 days so the existing bucket-wide timing skip and CLV veto can act on the data we have.

Known limits: the bar is checked at pass time only; it relies on the maker-ratio-estimated `pct` and the standard fee formula; the evidence is cached 5 minutes.

Tests: `t_combo_edge.py` (switch in all six places, allowance, filter with the cap and exploration shares, evidence reader, calibration, de-burst, wiring, mutants that must pass on real code and fail on the mutant).

ROADMAP: none
