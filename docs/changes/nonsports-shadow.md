# Bitcoin daily and weekly gas paper shadow

**Section:** Fair prices and data (record-only shadows, next to the Polymarket price log)

Paper-only measurement of two Kalshi non-sports price ladders. It places no order, holds no stake, needs no account or
key, and nothing decides from it. It only answers one question over time: if we had bought the YES side, or the NO side,
at the ask on each strike a little before the market closed, what would that have returned after Kalshi's taker fee?

- **What it watches.** `KXBTCD` (Bitcoin daily ladder) in the four hours before each close, one pass every 10 minutes.
  `KXAAAGASW` (weekly gas) in the three days before each close, one pass an hour. It reads Kalshi's public open-markets
  list (the same reader the sports code uses) and keeps a strike only if its YES ask or its NO ask is between 2 and 98
  cents. Each row: the public bid and ask, the strike, minutes to close, the strike kind. Table `ns_shadow`, created
  on first use. The settled result is filled in later from Kalshi's own results (`nss_resolve`, every 30 minutes; a
  market that never settles within 3 days is marked -1 and ignored).
- **Safety.** Kill switch `nonsports_shadow`, default ON (learning and measurement ship enabled), read from the shared
  settings file as well so a saved false stops every engine. Rows older than 120 days are pruned and the table is
  capped at 200,000 rows. Every failure (outage, junk answer, no history file, broken table) is swallowed: it costs
  rows, never anything else. A crossed book or an unreadable price writes no row (fail closed). It takes no lock the
  money paths use and writes nothing outside its own table. It is listed in `FAL_NOT_WIRED` ("Bitcoin daily ladder
  practice run", "Weekly gas practice run"), the existing place for measurements that have no pass mark and that no
  full-auto number depends on. It is deliberately NOT added to `AP_REG`, because that registry holds settings that step
  automatically and nothing here steps.
- **The return maths.** Buying YES at the ask `a` pays `result - a - 0.07*a*(1-a)` per contract. Buying NO at the ask
  (which is `1 - yes bid`) pays `(1 - result) - no_ask - 0.07*no_ask*(1-no_ask)`. The fee is the smooth per-contract
  figure, not rounded up per order.
- **Entry rule (fixed in advance).** Per strike the report uses the last snapshot at least 30 minutes (Bitcoin) or one
  day (gas) before the close, so a later look at a nearly decided market can never leak in.
- **Pre-registered hypothesis H1.** NO at the ask on upside ("greater") Bitcoin strikes whose YES ask is 2 to 35 cents.
  A third party measured this at +1.4 cents (not significant) and YES at -4.5 cents; those numbers are the prior, not our
  result. The strikes of one expiry are one correlated bet, so the report resamples WHOLE EVENTS (one day's or one week's
  ladder), never single strikes.
- **The report.** `python3 tools/nonsports_shadow_report.py --db ~/combowatch/combo_history.db` (read-only, no network).
  It prints `COUNT` lines (rows, strikes, settled, void, events) and one `RESULT` line per series, side and price band
  (`all`, `yes_2_35c`, `upside_yes_2_35c`): contracts, events, mean cents per contract after fee, and the 5th and 95th
  percentile of the event-level bootstrap, with a verdict: COLLECTING (under 60 settled events), PROVE (low end above 0),
  KILL (high end below 0), INCONCLUSIVE. Counts and cents only; no account figures. A verdict changes nothing by itself:
  any money use would need a separate decision.
- **Not built, on purpose.** Public AAA/EIA gas data and a Bitcoin spot feed. They would add outside services that can
  change or break, and the market-only log already answers the net-of-fee question. They can be added later as a
  separate comparison.

Tests: `t_nonsports_shadow.py` (mocked data, no network): exact rows and fee-net returns, window and dead-strike rules,
swallowed failures, kill switch (setting and shared file), row cap and prune, resolver, isolation from the rest of the
engine, the event-level bootstrap, the report's RESULT lines, read-only behaviour, and that the tool and engine agree on
every constant.
