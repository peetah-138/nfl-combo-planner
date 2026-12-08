# Release 176 review follow-ups (issue #220)

**Section:** Selling (per-game chooser), Settings, Tools

Six small follow-ups from the release 176 reviews. None changes a gate, a cap or a switch.

- **Double down runs after the sales.** In `auto_sell_now` the per-game double-down is no longer tried inside the chooser loop. The combos are
  collected (`dd_later`) and `chooser_dd_pick` / `chooser_dd_act` run in a pass AFTER the sale loop and the chooser cycle, so a double down can
  never use up the pass time budget (`AUTO_CASH_BUDGET`) before a protective sale has had its turn. Over budget the pass just stops; nothing is
  marked as asked, so the next check tries again. The pick, all its gates and caps, the 90 second throttle and the one-try marker
  (`doubled_claim`, written inside the act before the order) are unchanged. Test: `t_chooser_doubledown.py` (a sale is processed even when the
  double down would have eaten the budget; it fails against the old order).
- **Settings save: real booleans only.** `api_settings` in `watcher/combo_watcher.py` ignores a value for an on/off setting unless it is a real
  JSON `true` / `false` (a string such as "false" or "0", a number, null, a list are ignored, never coerced). `stop_loss` follows the same rule.
  The settings page already sends real booleans. Test: `test_post176_ui.py`.
- **Commodity backfill tool.** `tools/commodity15_backfill.py` percent-encodes the series and market ticker whole (`quote(..., safe="")`) in
  request paths, and `--max-requests` now counts real network requests (cache hits are free, retries count), not windows; once reached no
  further request is made and the run says so (a rerun resumes from the cache). Test: `t_commodity15_shadow.py` section J.
- **Review tests turned into scenarios.** N2 (a stale cash-out price is dropped before a per-game hedge order is sent) now runs
  `chooser_hedge_act` with every guard open and checks the price is gone when the order goes out; the double-down fee at the Kalshi quote
  now runs `chooser_dd_quote_gate` and checks the all-in price it hands the decision. N6 and the fallback paid price were already behaviour
  tests. Still source-order only: N3 (hedge and double down do not start past the pass budget) and N4's order marker, which need the whole
  `auto_sell_now` pass with a fake clock and every sale path stubbed. Test: `t_review_followups_176.py`.
- **Pages.** `test_post176_ui.py` covers the Live card's "may still sell early" wording (only when the per-game sale is on) and the Settings
  double-down line (`chddline`).
- **Double down and a later hedge.** The chooser no longer hedges a combo that was doubled down (`chooser_hedge_pick` and `chooser_hedge_act`
  both check `doubled_seen`; unreadable counts as doubled, so it fails closed). Test: `t_review_followups_176.py`.

**Known limitation (documented, not fixed): shared-market accounting after a double down.** A double down buys more contracts of the SAME
market, so the original bet and the extra contracts share one position. The per-bet records (the original bet and its `real#dd` item) cannot
split that position, so they fall back to held-to-the-end profit and loss rather than a per-order figure. Only the chooser hedge after a double
down is blocked (above); the older rule-based hedge and the chooser cut are not, and neither is affected by this note. A full fix needs the
position split by order, which is a larger change.

ROADMAP: adds "Split a doubled position's accounting by order: original and real#dd items still use held-to-end profit and loss"
