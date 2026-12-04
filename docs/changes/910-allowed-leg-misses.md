#### Fail closed on combos that allow missed picks (#910, Kalshi changes #899 / #903; stricter only)

Section: Fair prices and data / The daily panel (money paths). Nothing here adds a buy, enlarges one, or moves money; it only refuses.

Kalshi's multivariate collections, combo markets, RFQs and quotes now carry `allowed_leg_misses` (0 today). The engine prices, buys,
values and settles a combo as "every pick must hit" (the product of the legs' chances, "lost" on any 'no' pick), so a combo that
allows a miss would be mis-priced, mis-bought, mis-sold and mis-settled. We only create RFQs and read quotes (never POST a quote).

- **Reading the field** (`leg_misses`, `allows_misses`): absent or null = 0 (what Kalshi sends today), logged once ("read as 0").
  Chosen because every combo today is all-picks-must-hit and a field Kalshi has not rolled out cannot be told apart from 0;
  refusing on absence would stop all combo buying today. An explicit non-zero or unreadable value (text, negative, a fraction,
  true/false) is refused. Nested `market` / `rfq` / `quote` / `collection` objects are read too; the highest value wins.
- **Buying and price probes:** `find_collection` and `combo_rules` skip a collection with misses (logged once), and PROBE does too.
  `get_offer`, `check_combo` and `carry_quote` refuse a market, RFQ or any quote with misses with a plain reason; an RFQ already
  created is withdrawn (DELETE), never left open. `accept_offer` refuses a combo known to allow misses right after the Pause check.
- **Held combos:** `combo_legs` remembers a combo that allows misses (`LEG_MISSES`, and in the saved legs cache under `_misses`,
  so it stays flagged after a restart; cached tickers are never refetched). The account's bet carries `allowed_leg_misses`.
  `combo_status`, `games_say` (both copies) and `combo_chance_now` then never call it lost, won or valued, `autosell_pass`
  skips it (no chance = no sale), and the Mine page shows "Needs review" with no hold or sell entry. Kalshi's own settlement of the
  position (cash back) is never overridden.
- Paper / learning records keyed by leg tickers only (shadow bets, killer, carry, fa_slots) are not changed: no flagged combo can
  reach them because pricing is refused first.
- 0 or absent behaves byte for byte as before. No new switch, no new automatic money movement, Pause, rule 8 and caps unchanged.

Tests: `t_leg_misses.py` (collection skipped, unparseable values refused, get_offer / carry_quote refused at market, RFQ and quote
with the RFQ withdrawn, accept refused, a flagged held combo never 'lost' on one 'no' pick and never valued, zero/absent unchanged;
10 checks fail on the old code).
