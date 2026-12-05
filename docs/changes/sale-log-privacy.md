# Sale log privacy: the watcher's "real offer" line prints cents a contract (log text only)

**Section:** Log privacy / Smart sell

Rule (CLAUDE.md, "Log privacy"): balances, account amounts and position sizes never appear in logs; per-contract prices and
percentages are fine. A held combo's dollar offer or sell line is price times contracts held, so it shows the position size.
Audit of every log/print/console call plus sale-record and push paths; no money logic changed.

## Fixed (clear leak)

- `watcher/combo_watcher.py:957` (`estimate_offers`): "real offer for <combo>: $<offer> (sells at $<line>+)" printed the held
  bet's whole-bet offer and sell line. Now "real offer for <combo>: Nc a contract (sells at Mc+)" (offer and line divided by the
  contracts held, times 100). With no contract count it says "received (amounts not logged)". The offer, the line, the cash
  record and the sell decision are untouched. The allowlist entry for this line in `t_log_no_dollars.py` is removed.

## Reviewed and left, with the reason

- `nfl_combo_planner.py:20081` "manual single sold: N of <ticker> at P+": contracts and a per-contract price. Not private.
- `nfl_combo_planner.py:7011`, `:7045` (`log_decision` skip rows, "loss-cut clock retry"): carry a whole-bet `offer` dollar field into
  the autosell JSONL and `sell_log`. Left: these are data records the smart-sell scorecard and learning read (changing them would
  change data, not just text), they are not console log lines, and CLAUDE.md already records numeric `offer`/`bar`/`est` fields
  in decision rows as left on purpose. The REAL OFFER rows (`:7026`, `:7037`) already carry ratios only. Flag for Pete: if he wants
  these private too, the fix is a per-contract or ratio field plus a scorecard migration, a separate decision.
- `sell_log` columns `offer, cost, pays, frac` and the autosell record: stored learning data, never printed by the engine.
  `read_prod_logs` field-allowlists autosell records (`LOG_FIELDS`); that is where any exposure is controlled.
- `nfl_combo_planner.py:7959` momentum "would sell" note: already says above/below, "amounts not logged".
- `nfl_combo_planner.py:15293` buy-combo refusal: prints legs, not amounts.
- `watcher/combo_watcher.py:6817` start-up line: says whether the balance was read, not its value.
- Push notifications (`diff_alerts`, auto cash-out messages, ntfy/web push): deliberately tell Pete what a bet pays or sold for on
  his own phone. A product feature, not a log; unchanged.

Tests: `t_log_no_dollars.py` (the allowlist entry is gone, so the static scan covers the line; new checks that the line has no
dollar sign or `:.2f` total and says cents a contract).
