#!/usr/bin/env python3
"""Solana / XRP ladder recorder report: out of sample, after fees, does a plain fair price beat Kalshi's thinner crypto quotes? MEASURE ONLY.

    python3 tools/altcrypto_rec_report.py --db <history.db>
    python3 tools/altcrypto_rec_report.py --db <history.db> --quiet-unless-positive    # prints nothing unless the verdict is CANDIDATE

Reads what the engine's altcrypto recorder wrote (tables alt_tob, alt_spot, alt_result: public Kalshi top of book for the KXSOLD and KXXRPD
hourly "above X" ladders beside the public Coinbase spot price, then Kalshi's settled answer). Read-only (sqlite mode=ro), no network, no
account, never starts the app, never imports trading code. The method is exactly tools/crypto_rec_report.py's, imported rather than copied
so the two cannot drift apart: zero-drift Black-Scholes N(d2) with the vol taken from the recorded spot's 1-minute returns, entries 60, 30, 10
and 5 minutes before the close, YES bought at the ask and NO at 1 - the yes bid (the larger edge, only with size), the taker fee
0.07 x P x (1 - P), whole Eastern days split 70/30 (train picks ONE cell from a 12-cell grid, the test days judge it once), a whole-day
bootstrap with a Bonferroni-corrected interval. Verdicts: COLLECTING (under 5 test days or 100 test entries), NO EDGE, INCONCLUSIVE,
CANDIDATE (corrected lower bound above zero after fees and a positive train mean). A CANDIDATE is a question for a human, never an action.
The cost it charges is the whole round trip to settlement: crossing the spread (the ask, or 1 - the bid) plus the fee. Exiting early would
cost a second spread, so the settle-it figure is the kinder one: a method that cannot win here cannot win by trading out either.
Output is cents per contract, fractions and counts only. No dollar amounts, balances, keys or tickers.
"""
import argparse
import math
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crypto_rec_report as CR  # noqa: E402  (pure functions only: entries, trade, analyse, bootstrap; its own loader is not used)

MIN_TEST_DAYS = CR.MIN_TEST_DAYS
MIN_TEST_N = CR.MIN_TEST_N
KEEP_DAYS = 45                    # the recorder's retention: the report needs MIN_TEST_DAYS test days out of the 30% test slice
TOB_COLS = ("ts", "series", "ticker", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz", "spot", "tleft")


def load(path):
    """({ticker: [row dicts by ts]}, {product: [(ts, price)]}, {ticker: result 0/1}) from the alt_* tables. Missing tables = empty."""
    db = CR.connect_ro(path)
    try:
        tob, spot, res = defaultdict(list), defaultdict(list), {}
        if CR.has_table(db, "alt_tob"):
            keep = CR.mark_rows_sql("alt_tob", "alt_result") if CR.has_table(db, "alt_result") else "0"       # (#1285) only the mark rows of settled markets
            for r in db.execute("select " + ", ".join(TOB_COLS) + " from alt_tob where " + keep + " order by ts"):
                tob[r[2]].append(dict(zip(TOB_COLS, r)))
        if CR.has_table(db, "alt_spot"):
            for ts, prod, px in db.execute("select ts, product, price from alt_spot order by ts"):
                spot[prod].append((ts, px))
        if CR.has_table(db, "alt_result"):
            res = {t: r for t, r in db.execute("select ticker, result from alt_result where result in (0, 1)")}
        return tob, spot, res
    finally:
        db.close()


def need_days():
    """Whole days of recording before the test slice can hold MIN_TEST_DAYS days."""
    return math.ceil(MIN_TEST_DAYS / (1 - CR.TRAIN_FRAC))


def analyse(tob, spot, res, vol_window=CR.VOL_WINDOW):
    return CR.analyse(CR.entries(tob, spot, res, vol_window))


def render(res):
    c = CR._c
    L = ["Altcrypto recorder (Solana, XRP hourly ladders): does a plain fair price beat the market, out of sample, after fees?",
         f"  settled entries {res['entries']} on {res['days']} Eastern days (train {res['train_days']} / test {res['test_days']})"]
    if res["cell"]:
        sc, ec, m, n = res["cell"]
        L.append(f"  cell chosen on TRAIN only: vol x{sc}, edge >= {ec:g}c; train mean {c(m)}c over {n} entries")
    if "mean" in res:
        L.append(f"  TEST (judged once): {res['test_n']} entries on {res['test_days_with_trades']} days, mean net {c(res['mean'])}c per contract, "
                 f"corrected 95% interval [{c(res['lo'])}, {c(res['hi'])}] (grid of {CR.CELLS}, Bonferroni)")
        for k, cut in res.get("cuts", {}).items():
            L.append("    by " + k + ": " + "; ".join(f"{a}: n={n} mean {c(m)}c" for a, (n, m) in cut.items()))
    elif res.get("note"):
        L.append("  " + res["note"])
    br = res.get("brier")
    if br:
        L.append(f"  information only, model vs market mid as a probability forecast on the test days: {br[0]} entries, Brier gain {c(br[1])} thousandths "
                 f"(positive = model better), 90% interval [{c(br[2])}, {c(br[3])}]; this is not a trading result")
    v = res["verdict"]
    L.append({"CANDIDATE": "  CANDIDATE: a positive after-fee edge survived the test days. Not proven and not live: a decision for Pete only, "
                           "with more days and his go-ahead.",
              "NO EDGE": "  NO EDGE: out of sample the model does not beat the market after fees. Nothing to act on.",
              "COLLECTING": f"  COLLECTING: not enough yet (need >= {MIN_TEST_DAYS} test days and >= {MIN_TEST_N} test entries; the test slice is the newest 30% of "
                            f"days, so at least {need_days()} days of recording are needed; the recorder keeps {KEEP_DAYS}). Let the recorder run.",
              "INCONCLUSIVE": "  INCONCLUSIVE: the test mean is positive but the corrected interval includes zero. Keep recording."}[v])
    L.append(f"RESULT: altcryptorec verdict={v} entries={res['entries']} days={res['days']} test_n={res.get('test_n', 0)} "
             f"mean_net_c={c(res.get('mean'))} lo_c={c(res.get('lo'))} hi_c={c(res.get('hi'))}")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="the history sqlite file the recorder writes (opened read-only)")
    ap.add_argument("--vol-window", type=int, default=CR.VOL_WINDOW, help="minutes of recorded spot behind the vol estimate (default 60)")
    ap.add_argument("--quiet-unless-positive", action="store_true", help="print nothing unless the verdict is CANDIDATE")
    a = ap.parse_args(argv)
    if not Path(a.db).exists():
        print(f"no such file: {a.db}", file=sys.stderr)
        return 2
    r = analyse(*load(a.db), vol_window=a.vol_window)
    if a.quiet_unless_positive and r["verdict"] != "CANDIDATE":
        return 0
    print(render(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
