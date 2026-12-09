# Chooser: count a priceless leg once per gap (diagnostics only)

**Section:** Chooser diagnostics (next to the #221 skip counters)

- A leg with no board price never wrote an edge row, so it stayed "due" and `price_missing` was counted on EVERY auto cash-out pass (the
  hourly console line showed thousands instead of a handful). `_chooser_edge_rows` now stamps the leg as seen (`_chooser_skip_seen`, same
  4000-entry pruning as `_chooser_put`) when it counts a skip, so each skip is counted once per `CHOOSER["gap"]`. The single-bet path goes
  through the same function, so it is fixed too.
- The hourly line adds `(first leg with no board price: <ticker>)` when `price_missing` was counted (ticker only, never an amount).
- Observation only: no edge row is written for these legs, no decision, sale, hedge or cap reads any of it.

Tests: `t_chooser_price_missing_once.py` (count per gap equals the number of priceless legs over hundreds of passes; q_missing and
out-of-range too; no row written; hourly ticker line once an hour; pruning). Removing the seen-stamp makes the count explode.
