#### Fail closed on combos that allow missed picks (#910, Kalshi changes #899 / #903; stricter only)

Section: Fair prices and data / The daily panel (money paths). Nothing here adds a buy, enlarges one, or moves money; it only refuses.

Kalshi's multivariate collections, combo markets, RFQs and quotes carry `allowed_leg_misses`. Real markets already carry 0, and
Kalshi's docs say an ABSENT field means unknown, not "standard". The engine prices, buys, values and settles a combo as "every pick
must hit" (the product of the legs' chances, "lost" on any 'no' pick), so a combo that allows a miss would be mis-priced, mis-bought,
mis-sold and mis-settled. We only create RFQs and read quotes (never POST a quote).

- **Collections** (`leg_misses`, `allows_misses`): absent or null = 0, logged once, until Kalshi's Dec 10 rollout (collections can't be
  told apart from 0 before it). An explicit non-zero or unreadable value (text, negative, a fraction, true/false) is refused.
  `find_collection`, `combo_rules` and PROBE skip a collection with misses.
- **Combo markets** (anything with `mve_collection_ticker`; `market_misses`): a missing, null or unreadable field is UNKNOWN, and an
  unknown combo is refused (not bought, not priced), never assumed 0. Unknown is NOT remembered (`UNKNOWN_MISSES` is process-only and
  re-read each time; only a good value is cached), and one clear log line is written once per ticker.
- **Where the field is read from** (Kalshi's real answers): the create-market call asks for the market payload
  (`with_market_payload` True) and `combo_market_refused` reads it there, else from `GET /markets/{market}`. The create-RFQ answer
  is just `{id}` and `GET /communications/quotes` has no field, so those are only checked when they do carry it. A failed or
  unreadable market read refuses.
- **Buying and price probes:** `get_offer`, `check_combo` and `carry_quote` refuse a flagged or unknown market, a flagged RFQ or any
  flagged quote with a plain reason. Our own RFQ is withdrawn by `withdraw_rfq`: a failed DELETE is logged, retried once, and if it
  still fails the combo is marked unsure (`mark_rfq_unsure`, no new request or quote on it). `get_offer` also withdraws its RFQ in a
  `finally` if the quote read raises mid-loop. `accept_offer` refuses a flagged or unknown combo right after the Pause check.
- **Held combos:** `combo_legs` remembers a flagged combo (`LEG_MISSES`, also in the saved legs cache under `_misses`, so it stays
  flagged after a restart). An unknown one is returned uncached and flagged for this process only. The account's bet carries
  `allowed_leg_misses`. `combo_status`, `games_say` (both copies) and `combo_chance_now` then never call it lost, won or valued,
  `autosell_pass` skips it, `edge_stats` leaves it out of closing-line and calibration, and the Mine page shows "Needs review" with
  no hold or sell entry, no fair value, no "a pick lost" notice. Kalshi's own settlement of the position is never overridden.
- Paper / learning records keyed by leg tickers only are not changed: no flagged combo can reach them because pricing is refused first.
- A combo market that says 0 behaves byte for byte as before. No new switch, no new automatic money movement, Pause, rule 8 and caps unchanged.

Tests: `t_leg_misses.py` (Kalshi's real answer shapes: only the market GET, only the market payload, only a quote carries the field;
unknown / null / bad / failed read refused and re-read; RFQ withdrawal retry, unsure and `finally`; held combos) and
`t_leg_misses_views.py` (`edge_stats` exclusion, the `_fetch_account` flag copy, the Needs review card).

Follow-up (review round 2): `carry_quote` no longer pins a combo as allowing misses when the field was only unreadable (a 429 or a missing field): it is refused now and re-read next time (`_flag_known`). New `t_leg_misses_guards.py` plus more cases in `t_leg_misses.py` and `t_leg_misses_views.py` cover the games_say, combo_chance_now, check_combo, lost-mark and preview guards. The card fair-value guard has no output test: a review card is always in the pending group, whose value block is the cash-out box.
