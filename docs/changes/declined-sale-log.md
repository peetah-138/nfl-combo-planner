# Declined-sale log: report tool (the log itself already shipped)

**Section:** Smart Sell (record-only)

Declined sales are already recorded. Smart Sell's holds and every "skipped" decision that carried an offer go through
`sell_declined_note` into the `sell_decline` table (and `combo_sell_declined.json`): ticker, side, kind, league, reason tag, whether
it was a real "no" or a pause, offer, cost, pays, chance, minutes of game left, lead, why, and later the settled outcome and what
holding paid. It is deduped to one row per bet and reason per 5 minutes, batched, bounded, and every failure is swallowed (see
`t_selldecline.py`). Nothing that sells, hedges or buys reads it. This change adds no engine code, no Kalshi call and no order.

What was missing was a way to judge sell timing from it. New read-only tool `tools/declined_sales_report.py`:

    python3 tools/declined_sales_report.py --db <copy of combo_history.db> [--days N] [--json]

It opens the file with `mode=ro` and prints counts and ratios only (no amount of any kind): holds, pauses (never scored as a
"no"), still open, void, unscored (a win with no recorded contracts), and for the scored ones how many times holding paid more than
the declined offer, less, or the same, with the right-rate. Cut by league, reason, minutes left, offer as a share of cost, and win
chance. Groups under 20 scored holds are flagged "too few". It also prints held payout per unit of declined offer as one ratio.

Tests: `tests/suite/t_declined_sales_report.py` (exact counts and buckets on a fixture file, no money figure in the output, the
file is byte-identical after a run, a missing file or table is a message, and the existing hold-logging still swallows write errors
without changing a sale).

ROADMAP: none
