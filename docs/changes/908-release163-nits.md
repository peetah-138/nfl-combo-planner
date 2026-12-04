#### Release 163 review nits (#908; record-only shadow, no money path)

Section: Fair prices and data (Polymarket price shadow). Nothing here touches an order, sale, hedge, cap, Pause or rule 8.

- **Doc fix:** the REAL OFFER log line is described by its ratios (`est_vs_bar`, `offer_vs_bar`, "amounts not logged"), as the code logs.
- **`pm_shadow` retention:** `pm_shadow_plan` now plans only games kicking off within `PMS["near"]` (4 h, same as the
  watcher's `PMS_NEAR` gate) instead of every upcoming game of the week. Per game that is about 48 rows (4 h at one pass per
  5 min) instead of up to about 2,000 (a week), so on a big slate the 200,000-row cap is no longer hit in days and
  `keep_days` (120) applies again. Fewer rows only: no extra Kalshi or Polymarket request, kill switch unchanged.
- **Back-off:** `pm_shadow_loop` rests `PMS_BACKOFF` (30 s) after a Kalshi/Polymarket HTTP or network error (a 429 included)
  before the next league (`pm_backoff_secs`).
- **Lock comment:** the pass's first `odds.get` is now `cached=True` (`HubOdds.get`): a free snapshot already held is used,
  so the gate look never refreshes free lines under the lock. The second `odds.get` can still refresh them once per TTL, as
  every loop does; the comment says so.
- `tools/weather_edge_backtest.py` `load_events` reads candles through `cache_file` (cleaned names).

Tests: `t_polymarket_shadow.py` section L (fail on revert for the near window and the back-off).
