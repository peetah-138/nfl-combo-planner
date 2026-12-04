#!/usr/bin/env python3
"""Read-only report on the Kalshi vs Polymarket price log (`pm_shadow`, written by the record-only shadow).

    python3 tools/polymarket_gap_report.py --db ~/combowatch/combo_history.db [--fee-at-50 0.0174] [--kalshi-fee-at-50 0]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Prices are fractions of 1;
there are no account amounts and no dollar figures anywhere.

The gap is |Kalshi - Polymarket| for the same side of the same game. "Beyond the fee" = the gap is larger than the taker
fee a buyer would pay for the trade: Polymarket's documented API taker fee is about 1.74 cents at a 50 cent price and
falls with p*(1-p) (fee = 4 * fee_at_50 * p * (1-p)); `--fee-at-50` is that parameter. The 70% rebate promotion running to
Dec 31 2026 is NOT assumed. `--kalshi-fee-at-50` (default 0) adds Kalshi's side, same shape.
Settled scoring (Brier, lower is better) uses rows whose game has finished and been marked won/lost.
"""
import argparse
import os
import sqlite3
import sys


def fee(p, at50):
    return 4.0 * at50 * p * (1.0 - p)


def load(db_path):
    con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(db_path)) + "?mode=ro", uri=True)
    try:
        cur = con.execute("select league, event, team, kalshi, poly, sharp, mins, result from pm_shadow "
                          "where kalshi is not null and poly is not null")
        return cur.fetchall()
    finally:
        con.close()


def analyse(rows, fee50=0.0174, kfee50=0.0):
    """Pure: summary numbers from log rows (league, event, team, kalshi, poly, sharp, mins, result)."""
    out = {"rows": len(rows), "games": len({r[1] for r in rows}), "leagues": {}}
    if not rows:
        return out

    def block(rs):
        gaps = [abs(r[3] - r[4]) for r in rs]
        signed = [r[3] - r[4] for r in rs]
        over = 0
        for r in rs:
            mid = (r[3] + r[4]) / 2.0
            thr = fee(mid, fee50) + fee(mid, kfee50)
            if abs(r[3] - r[4]) > thr:
                over += 1
        b = {"n": len(rs), "avg_gap": sum(gaps) / len(gaps), "avg_signed": sum(signed) / len(signed),
             "max_gap": max(gaps), "beyond_fee": over, "share_beyond_fee": over / len(rs)}
        done = [r for r in rs if r[7] in (0, 1)]
        if done:
            def brier(i):
                v = [(r[i] - r[7]) ** 2 for r in done if r[i] is not None]
                return sum(v) / len(v) if v else None
            b["settled"] = len(done)
            b["brier"] = {"kalshi": brier(3), "polymarket": brier(4), "sharp": brier(5)}
        return b

    out["all"] = block(rows)
    for lg in sorted({r[0] for r in rows}):
        out["leagues"][lg] = block([r for r in rows if r[0] == lg])
    return out


def _f(x, d=4):
    return "n/a" if x is None else f"{x:.{d}f}"


def render(res, fee50, kfee50):
    L = ["Kalshi vs Polymarket price log (record only). Prices are fractions of 1.",
         f"Polymarket taker fee at a 50c price: {fee50:.4f} (rebate promotion not assumed); Kalshi side: {kfee50:.4f}.",
         f"Rows: {res['rows']}   games: {res['games']}"]
    if not res["rows"]:
        L.append("No rows yet.")
        return "\n".join(L)
    for name, b in [("ALL", res["all"])] + sorted(res["leagues"].items()):
        L.append(f"{name}: n={b['n']}  average gap {b['avg_gap']:.4f}  (Kalshi minus Polymarket {b['avg_signed']:+.4f})  "
                 f"max {b['max_gap']:.4f}  beyond the fee {b['beyond_fee']} of {b['n']} ({b['share_beyond_fee']:.1%})")
        if "brier" in b:
            br = b["brier"]
            L.append(f"    settled {b['settled']}: Brier Kalshi {_f(br['kalshi'])}  Polymarket {_f(br['polymarket'])}  "
                     f"sharp {_f(br['sharp'])}  (lower is better)")
        else:
            L.append("    no settled results yet")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--fee-at-50", type=float, default=0.0174, help="Polymarket taker fee at a 50c price (fraction)")
    ap.add_argument("--kalshi-fee-at-50", type=float, default=0.0, help="Kalshi fee at a 50c price (fraction), default 0")
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as err:
        print(f"cannot read the log: {type(err).__name__}")
        return 1
    print(render(analyse(rows, a.fee_at_50, a.kalshi_fee_at_50), a.fee_at_50, a.kalshi_fee_at_50))
    return 0


if __name__ == "__main__":
    sys.exit(main())
