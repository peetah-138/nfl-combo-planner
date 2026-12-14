#!/usr/bin/env python3
"""Read-only report on the thin-league edge log (`thin_edge`, written by the record-only recorder).

    python3 tools/thin_league_edge_report.py --db ~/combowatch/combo_history.db [--sharp-err 0.01] [--min-rows 30]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Prices are fractions of 1; there are
no account amounts and no dollar figures anywhere.

Per league (tennis, soccer, UFC, EuroLeague; MLB and esports have no Kalshi winner book in the app yet, so they are absent):
  gap        = sharp-book fair chance minus Kalshi mid (signed), same side of the same game. Distribution: mean, median,
               10th and 90th percentile, and the median and 90th percentile of |gap|.
  breakeven  = what a gap must beat before buying the cheaper side has positive expectancy: half the Kalshi spread (we pay the
               ask, not the mid) + Kalshi's taker fee at the price we would pay + `--sharp-err` (the sharp line's own error,
               default 1 cent). The fee is the app's own: 0.07 * p * (1 - p) per contract (engine `single_fee`, unrounded),
               about 1.75 cents at 50 cents. At mid prices the total is roughly 3 cents.
  share      = share of snapshots where the BEST side's expected profit after fee and error is above zero (buy YES at the ask when
               fair > ask + fee + err; buy NO at 1 - bid when (1 - fair) > (1 - bid) + fee + err). Rows without a bid use the
               mid-based test only.
  settled    = for those same rows once the game settled: average realised cents per contract after fee, and the number of
               distinct games behind it.

CAVEATS (read before believing any number):
  * Snapshots of the same game are strongly correlated; count GAMES, not rows. The settled line reports both.
  * "Sharp consensus" is whatever the app's odds feed carried at that moment; stale or wrongly matched lines look like edge.
  * A gap above breakeven is not a bet: no depth, no fill, no latency, and the settled sample here is usually tiny.
  * The likeliest honest answer is NO EDGE after fees (settled Kalshi evidence is negative after fees, and the sharp book is
    the better price). Nothing here changes any setting; the project's evidence gate (day-split, bootstrap, 60+ clusters)
    still decides, not this table.
"""
import argparse
import math
import os
import sqlite3
import sys

FEE_RATE = 0.07            # keep equal to the engine's FEE_RATE (a test pins single_fee(p) == fee(p))


def fee(p):
    """Kalshi taker fee per contract at price p (fraction), the engine's `single_fee` without per-order rounding."""
    return FEE_RATE * p * (1.0 - p)


def load(db_path):
    con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(db_path)) + "?mode=ro", uri=True)
    try:
        cur = con.execute("select league, event, ticker, ask, bid, mid, fair, mins, result from thin_edge "
                          "where ask is not null and fair is not null")
        return cur.fetchall()
    finally:
        con.close()


def pct(sorted_vals, q):
    """Linear-interpolated quantile of a sorted list (q in 0..1); None when empty."""
    if not sorted_vals:
        return None
    k = (len(sorted_vals) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def row_edge(r, err):
    """(gap, breakeven, best_side, net) for one row (league, event, ticker, ask, bid, mid, fair, mins, result).
    net = expected profit per contract of the better side, after fee and sharp error (None side when neither beats it)."""
    _, _, _, ask, bid, mid, fair, _, _ = r
    m = mid if mid is not None else ask
    gap = fair - m
    half = (ask - bid) / 2.0 if bid is not None and bid <= ask else 0.0
    yes = fair - ask - fee(ask) - err
    no = (bid - fair - fee(1.0 - bid) - err) if bid is not None else None
    be = half + fee(min(max(m, 0.0), 1.0)) + err
    if no is not None and no > yes:
        return gap, be, "no", no
    return gap, be, "yes", yes


def realised(r, side):
    """Cents-free realised profit per contract of buying `side` in this row once it settled (fraction), None when unsettled."""
    _, _, _, ask, bid, _, _, _, res = r
    if res not in (0, 1):
        return None
    if side == "yes":
        return (1.0 if res == 1 else 0.0) - ask - fee(ask)
    if bid is None:
        return None
    price = 1.0 - bid
    return (1.0 if res == 0 else 0.0) - price - fee(price)


def block(rs, err):
    gaps = sorted(row_edge(r, err)[0] for r in rs)
    absg = sorted(abs(g) for g in gaps)
    bes = sorted(row_edge(r, err)[1] for r in rs)
    spreads = sorted(r[3] - r[4] for r in rs if r[4] is not None and r[4] <= r[3])
    over = [(r, s) for r in rs for g, be, s, net in [row_edge(r, err)] if net > 0]
    b = {"n": len(rs), "games": len({r[1] for r in rs}), "mean_gap": sum(gaps) / len(gaps), "p10": pct(gaps, 0.1),
         "median": pct(gaps, 0.5), "p90": pct(gaps, 0.9), "abs_median": pct(absg, 0.5), "abs_p90": pct(absg, 0.9),
         "be_median": pct(bes, 0.5), "spread_median": pct(spreads, 0.5),
         "over": len(over), "over_share": len(over) / len(rs), "over_games": len({r[1] for r, _ in over})}
    done = [x for x in ((realised(r, s), r[1]) for r, s in over) if x[0] is not None]
    if done:
        b["settled_rows"] = len(done)
        b["settled_games"] = len({g for _, g in done})
        b["settled_avg"] = sum(v for v, _ in done) / len(done)
    return b


def analyse(rows, err=0.01):
    """Pure: summary numbers from log rows (league, event, ticker, ask, bid, mid, fair, mins, result)."""
    out = {"rows": len(rows), "games": len({r[1] for r in rows}), "err": err, "leagues": {}}
    if rows:
        out["all"] = block(rows, err)
        for lg in sorted({r[0] for r in rows}):
            out["leagues"][lg] = block([r for r in rows if r[0] == lg], err)
    return out


def _c(x):
    return "n/a" if x is None else f"{x * 100:+.2f}c"


def _a(x):
    return "n/a" if x is None else f"{x * 100:.2f}c"


def render(res, min_rows=30):
    L = ["Thin-league edge log: Kalshi ask/bid/mid vs the sharp-book fair chance (record only). Prices are fractions of 1; 'c' = cents.",
         f"Breakeven = half the Kalshi spread + Kalshi taker fee 0.07*p*(1-p) + sharp-line error allowance {res['err'] * 100:.1f}c.",
         f"Rows: {res['rows']}   games: {res['games']}"]
    if not res["rows"]:
        L.append("No rows yet.")
        return "\n".join(L)
    for name, b in [("ALL", res["all"])] + sorted(res["leagues"].items()):
        thin = "  (TOO FEW ROWS: do not read anything into it)" if b["n"] < min_rows else ""
        L.append(f"{name}: rows {b['n']}  games {b['games']}{thin}")
        L.append(f"    gap (fair - mid): mean {_c(b['mean_gap'])}  median {_c(b['median'])}  p10 {_c(b['p10'])}  p90 {_c(b['p90'])}"
                 f"   |gap| median {_a(b['abs_median'])}  p90 {_a(b['abs_p90'])}")
        L.append(f"    median spread {_a(b['spread_median'])}   median breakeven {_a(b['be_median'])}")
        L.append(f"    snapshots beyond breakeven: {b['over']} of {b['n']} ({b['over_share']:.1%}), in {b['over_games']} of {b['games']} games")
        if "settled_avg" in b:
            L.append(f"    settled: {b['settled_rows']} rows in {b['settled_games']} games, average realised {_c(b['settled_avg'])} per contract after fee"
                     f"  (rows of one game are not independent)")
        else:
            L.append("    settled: none yet")
    L.append("Caveats: snapshots of one game are correlated (count games); stale or mismatched sharp lines look like edge; a gap is not a "
             "fill; the likeliest result is no edge after fees. Nothing here changes any setting.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--sharp-err", type=float, default=0.01, help="allowance for the sharp line's own error (fraction, default 0.01)")
    ap.add_argument("--min-rows", type=int, default=30, help="flag a league with fewer rows than this")
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as err:
        print(f"cannot read the log: {type(err).__name__}")
        return 1
    print(render(analyse(rows, a.sharp_err), a.min_rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
