# Resting sells on every in-play single (`resting_all_off`)

**Section:** "Resting take-profit sells on singles" (MONEY; Opus money-gate review).

Extends the `rts_*` module from a 5% slice to every held single whose game is in play. Kill switch `resting_all_off` (strict, tri-state via `kill_allows`;
default off = the feature is ON; unreadable = OFF = the old behaviour byte for byte). Registered in `DEFAULTS`, `SHARED_KEYS`, `WATCHER_SYNCED`, the watcher's
`SYNCED`/`SET_KEYS`, `switch()` and settings.js. Turning it off also takes down the orders it placed (`src` = "posterior").

- **Price** (`rts_target`): the cent that nets at least the live win chance + the loss-cut edge after fees (`rts_reserve`), never below the best ask, never below
  cost + buy fee + `RTS["floor_c"]` (1c). No live chance and outside the old share = no order. Only the YES side is asked about.
- **Re-price** (`rts_reprice`): only when the new price moves at least the minimum (`rts_hyst`, evaluated at scale 0 on purpose), the order has waited the minimum
  time, the position is under its cap, and fewer than `rp_per_pass` re-prices were done this pass. Count written BEFORE the cancel. The new ask goes out ONLY when
  Kalshi reports the old order `canceled` with no new fill; `executed`, a partial fill or an unknown fill count = nothing new goes out (the position may be gone and
  the positions read can lag, which would sell YES we no longer hold and open a NO bet). Logged as `repriced`, never `canceled`.
- **Stale positions after a fill:** any fill of ours starts `fill_grace` (120s) with no new ask on that market (all-on only), on the re-price and the scan alike.
  The ask cannot be `reduce_only` (Kalshi allows that only on fill-at-once orders), so this grace is the guard.
- **Confirm-read failures:** a 429 or network error on the confirm read after a good DELETE no longer trips the module (all-on). The order stays as it is, nothing
  new goes out, the reconcile settles it from Kalshi's list; the same order failing `cancel_fail_max` (3) passes in a row trips. Switch OFF keeps the old trip at once.
- **Request budget:** the whole tick is skipped while `acct_cooldown_left() > 0`; per-order state reads at most every 30s and 5 per pass; the reconcile still lists
  all waiting orders once per pass. About 1 request/s worst case at 30 waiting orders (was ~3/s).
- **Size:** always 1 contract when on. `rts_evidence` counts every fill as a win, but a resting ask fills most when the market runs through it (adverse selection:
  the fills it counts are partly the worst ones), so that evidence is NOT used to scale size or to loosen the churn limits when this is on (the old path keeps its
  scaling unchanged).
- **Still true:** one order per position, `rts_yield` hands off to the active seller, Pause / game over / position gone cancel, the daily cash-out limit counts
  waiting orders, combos stay on RFQ, `all_live_cap` 30 replaces `max_live`, no balances logged. Known gap: no guard yet against our ask being the best ask on a
  market a buy path wants to take.
- **Tests:** `t_resting_all.py` (scenarios and mutants); `t_resting_sells.py` pinned to switch OFF.
