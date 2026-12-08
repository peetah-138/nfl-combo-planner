# Per-combo action chooser, record only (issue #172, PR A)

**Section:** Selling (shadow / evidence). Replaces nothing yet.

The Let-it-ride setting is a global dial. Full auto should instead pick, bet by bet, the best of HOLD / SELL / HEDGE / CUT. This PR only
RECORDS what that chooser would do, next to what the current rules actually did, and scores both at settlement. Nothing that sells,
hedges or buys reads any of it: with the switch on or off the live decisions are byte-identical (`t_chooser_shadow.py` runs the real
`auto_sell_now` three ways, on / off / every chooser call raising, with every trading call faked, and compares the calls, the sell log and
the whole `MINE` state).

- **`combo_decide(combo, ctx)`** (pure): returns the action, the value of each action in cents per contract of payout after fees (`None` when
  that action is not available, never 0), a plain-English reason and the inputs used. HOLD = `100*(q - lam*sqrt(q(1-q))) - cost` with the
  existing `ride_lam` x `smart_params` x `swing_lambda` scale. SELL / CUT = the net bid (`combo_sale_net_info`; singles net of `single_fee`) x
  the learned slip (`knob_auto_slip`, never above 1) minus cost; labelled CUT when the bid is under cost. HEDGE = `hedge_for` locked per
  contract x `KNOB_HAIRCUT["hedge"]`, only when the same eligibility the live hedge uses holds (`hedge_lock_cost`, `hedge_cap_now`,
  `hedge_beats` against a real sale offer). A non-HOLD action must beat HOLD by more than `CHOOSER["edge_c"]` (5 cents per contract); a tie
  goes to HOLD. Doubling down is never decided.
- **Fails closed to HOLD** on: a missing score, a stale feed for a live game (`SL_FEED_AGE`), an unknown league (`LCS_NOLG`), any spread / total
  / other leg, no chance, no cost, smart sell off or "Ride it out" (no scale). Unknown inputs are never read as zero.
- **Context builders** (`_chooser_inputs`, `_chooser_inputs_single`) read memory only: `fresh_offer`, the cached book, `hedge_for`, scores
  already fetched. They never call anything that mutates, fetches or logs (`stop_loss_check`, `hedge_guard`, `fresh_live_score`, ...).
- **Rows** go to `chooser_shadow` (one per bet per `CHOOSER["gap"]` = 10 minutes), queued in `CH_BUF` in memory (no database or network call on
  the sell path, nothing sleeps under `odds.lock`) and written by `chooser_flush` from the sale follow-up pass (`sale_outcomes`) AND the
  watcher copy's `shadow_flush` (that copy runs `auto_sell_now`; the other copy resolves). Queue cap 400, table cap 20000 rows / 90 days.
  Own try/except at every hook. Kill switch Settings key `chooser_shadow` (default on; in `SHARED_KEYS`, the watcher's synced keys and
  `WATCHER_SYNCED`). Off = no rows at all.
- **What the rules did** (`rules_did`): `log_decision` calls `chooser_did_note(rec)`; a sale writes a forced row (SELL, or CUT for a loss cut)
  and a hedge writes HEDGE, valued from the record when it is sane (else unknown); every other held bet's periodic row says HOLD. The
  periodic hook (`chooser_cycle`, `chooser_cycle_singles`) runs after the candidate loop and `smart_sell_singles` in `auto_sell_now`, in its own
  try/except, so it never eats the pass's cash-out budget. Deviation from "beside the `lcs_review` calls": singles use their own function over
  `SINGLES["items"]` because `smart_sell_singles` has many early exits.
- **Settlement** (`chooser_resolve`, from `sale_outcomes`, the only part that uses the network): fills `out` from Kalshi's public results and
  scores what the rules did and what the chooser would have done, both in cents per contract of payout after fees; `gain_c` = chooser minus
  rules. HOLD uses the settled result, or the late-game value from `_lcs_held_late_combo` when a combo's post-sale record has one. A value
  that is not known leaves the row unscored (never 0); void is unscored.
- **Also recorded:** `chooser_edge` (model chance minus board price minus buying fee per open leg, cents per contract, with the realized
  result; the board price is the Build page's price for that side, a proxy for the ask) and `chooser_exposure` (one snapshot per 10 minutes:
  open and live counts, top leg and top game as a percent of the open stake, combos sharing a leg, at-risk as a percent of bankroll).
  Counts and percents only; no table has a dollar column.
- **`chooser_gate_rows`** (pure; `tools/chooser_report.py` is its read-only twin, held equal by a parity test): only rows where the chooser and
  the rules disagree, only the FIRST such row of each bet (an episode, so near-copy rows cannot inflate t), oldest 70% train / newest 30% hold
  out, 20+ episodes (10+ train, 3+ holdout), both slices gaining, t >= 2, bootstrap low end > 0. Verdict COLLECTING / QUALIFIES / FAILS; anything
  unreadable is COLLECTING. Nothing consumes the verdict yet. The "Chooser check" status line is skipped (no such pattern on develop).
- Report: `python3 tools/chooser_report.py [--db ...]` ends with `RESULT chooser_counts`, `RESULT chooser_gain`, `RESULT chooser_verdict`.

Tests: `t_chooser_shadow.py` (decisions per scenario, ties to HOLD, fail-closed inputs, no dollars, byte-identical live behaviour, failures
swallowed, flush/prune/caps, settlement scoring, gate, and mutants: margin removed, None as 0, spread check dropped, tie to action, kill switch
ignored, gate dedupe removed), `t_chooser_report.py`.

ROADMAP: adds "Per-combo action chooser: PR A records it; PR B lets full auto act on it only once chooser_gate_rows QUALIFIES"
