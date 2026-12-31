# How professional bettors would do this differently (round 2, 2026-12-31): fees and being paid to quote

Research only; nothing in the app changed. Kalshi's own pages are blocked from the cloud session, so everything below is
from search summaries of third-party pages and filings: **unconfirmed**, a prior to check.

A professional knows the exact fee on every market before pricing it. The app assumes 7% x price x (1 - price) for every
series (`FEE_RATE`), and a quarter of that for resting orders (`maker_fee`).

- **Fees differ by series.** Third-party pages report a per-series multiplier (MLB named as 0.5 by one, disputed by
  another) and maker fees on many sports series. If a series charges less than assumed, the app skips bets that were
  good; if more, it buys bets that weren't. Check: `python3 tools/fee_mult_report.py` (read only, public endpoint).
- **Combos.** One filing is reported as saying the person accepting a quote pays the taker fee and the quoter a maker fee.
  The app's longshot code already assumes the taker fee. #328 (real combo fee) is the in-house way to settle it.
- **Liquidity incentives.** Kalshi pays for resting orders (help page: $1 to $1,000 per market per day; a filing gives an
  end date of 2027-01-01). It needs two-sided resting size, which is market making, not betting. Already covered in
  `profit-sweep-2026-12-06-r2.md`; nothing to do unless Kalshi renews it.

**Next:** run the report on the dev Mac. If a sports series differs, propose using its own multiplier (changes which bets
clear the bar, so it needs Pete).

Sources: <https://kalshi.com/fee-schedule>, <https://help.kalshi.com/en/articles/13823851-liquidity-incentive-program>,
<https://www.botforkalshi.com/blog/kalshi-fees-explained>, <https://arbledger.com/kalshi-fees/>
