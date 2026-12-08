#!/usr/bin/env python3
"""Read-only scoring of the RANK SHADOW (#172): does ranking candidates by calibrated expected profit beat ranking them by Kalshi price
against the books (what the panel does today)? MEASURE ONLY: nothing here, and nothing in the recorder behind it, changes a pick.

    python3 tools/rank_shadow_report.py --db ~/combowatch/combo_history.db [--top 0.3] [--min-clusters 10] [--boot 1000]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, cents (per $1 staked) and
percent only: no account amounts and no dollar figures anywhere.

Data: `rank_shadow`, one row per candidate per ~10 minutes: its rank by price edge (`price_edge_rank`, what the panel uses) and by
calibrated EV (`cal_ev_rank`), the books' chance and our own shrunk chance, the pay multiple, the combo taker fee (UNVERIFIED: the
single-order formula at the pay multiple) and, once the games are over, `hit` and `net_per_dollar` (hit x multiple - 1 - fee). Every
number is per candidate-appearance, so the same candidate in two passes counts twice; the bootstrap therefore resamples whole GAME DAYS.

Per rank decile (each order) and per odds bucket: rows, realized net after fee vs predicted, hit rate vs the books' chance and vs the
calibrated chance. Then the head-to-head: the top share (--top, 30%) by calibrated EV against the top share by price edge, do the two
sets differ and which earned more. Verdict PROVE / KILL / INCONCLUSIVE: sort by time; the OLDEST 70% and the NEWEST 30% must each show
the calibrated-EV set ahead by at least 2 standard errors (day-clustered bootstrap), and at least --min-clusters days in each part;
KILL when the newest part shows it behind by 2 or more; anything else, or too little data, is INCONCLUSIVE (fails closed).

Ends with a paste-able RESULT line: rank_shadow_verdict.
"""
import argparse
import math
import os
import pathlib
import random
import sqlite3
import sys

HOLDOUT, T_BAR, TOP, MIN_CLUSTERS, BOOT_N = 0.30, 2.0, 0.30, 10, 1000


def connect(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def load(con):
    try:
        return [dict(r) for r in con.execute("select * from rank_shadow where hit is not null and hit >= 0 and net_per_dollar is not null "
                                             "order by ts")]
    except sqlite3.Error:
        return []


def _mean(v):
    return sum(v) / len(v) if v else None


def _c(x):
    """cents per $1, one decimal; empty is '-'"""
    return "-" if x is None else "%.1f" % (x * 100)


def _p(x):
    return "-" if x is None else "%.1f" % (x * 100)


def top_sets(rows, top):
    """(by price edge, by calibrated EV): the best `top` share of each pass's candidates, by that order's own rank."""
    a = [r for r in rows if r["price_edge_rank"] <= max(1, math.ceil(top * (r["n_cands"] or 1)))]
    b = [r for r in rows if r["cal_ev_rank"] <= max(1, math.ceil(top * (r["n_cands"] or 1)))]
    return a, b


def diff(rows, top):
    """mean net (calibrated-EV top set) - mean net (price-edge top set), in $ per $1; None when either set is empty."""
    a, b = top_sets(rows, top)
    if not a or not b:
        return None
    return _mean([r["net_per_dollar"] for r in b]) - _mean([r["net_per_dollar"] for r in a])


def boot_t(rows, top, boot=BOOT_N, seed=7):
    """(difference, standard error, t) of diff(), resampling whole days. (None, None, None) with fewer than 2 days or an empty set."""
    d0 = diff(rows, top)
    days = {}
    for r in rows:
        days.setdefault(r["day"], []).append(r)
    keys = sorted(days)
    if d0 is None or len(keys) < 2:
        return d0, None, None
    rng, ds = random.Random(seed), []
    for _ in range(boot):
        samp = []
        for k in (rng.choice(keys) for _ in keys):
            samp.extend(days[k])
        d = diff(samp, top)
        if d is not None:
            ds.append(d)
    if len(ds) < 20:
        return d0, None, None
    m = sum(ds) / len(ds)
    se = math.sqrt(sum((x - m) ** 2 for x in ds) / (len(ds) - 1))
    return d0, se, (d0 / se if se > 0 else None)


def verdict(rows, top=TOP, min_clusters=MIN_CLUSTERS, boot=BOOT_N):
    """(verdict, detail): PROVE, KILL or INCONCLUSIVE. Oldest 70% / newest 30% by time; fails closed on thin or one-sided evidence."""
    rows = sorted(rows, key=lambda r: r["ts"])
    cut = int(len(rows) * (1 - HOLDOUT))
    tr, te = rows[:cut], rows[cut:]
    det = {"train": boot_t(tr, top, boot), "test": boot_t(te, top, boot, seed=11),
           "days_train": len({r["day"] for r in tr}), "days_test": len({r["day"] for r in te})}
    if det["days_train"] < min_clusters or det["days_test"] < min_clusters:
        return "INCONCLUSIVE", det
    t_tr, t_te = det["train"][2], det["test"][2]
    if t_tr is None or t_te is None:
        return "INCONCLUSIVE", det
    if t_tr >= T_BAR and t_te >= T_BAR:
        return "PROVE", det
    if t_te <= -T_BAR:
        return "KILL", det
    return "INCONCLUSIVE", det


def block(rows, key):
    """[(label, n, hit rate, books chance, cal chance, realized cents, predicted cents)] grouped by key(row), in label order."""
    g = {}
    for r in rows:
        g.setdefault(key(r), []).append(r)
    out = []
    for k in sorted(g):
        v = g[k]
        pred = [r["ev_per_dollar_cal"] for r in v if r["ev_per_dollar_cal"] is not None]
        out.append((k, len(v), _mean([float(r["hit"]) for r in v]), _mean([r["chance_books"] for r in v if r["chance_books"] is not None]),
                    _mean([r["chance_cal"] for r in v if r["chance_cal"] is not None]), _mean([r["net_per_dollar"] for r in v]), _mean(pred)))
    return out


def decile(rank_col):
    return lambda r: min(10, int((r[rank_col] - 1) / max(1, (r["n_cands"] or 1)) * 10) + 1)


def render(rows, top=TOP, min_clusters=MIN_CLUSTERS, boot=BOOT_N):
    L = ["Rank shadow (#172): price-edge order vs calibrated-EV order, scored on finished games. Cents are per $1 staked after the fee; "
         "the combo taker fee is UNVERIFIED (single-order formula at the pay multiple).",
         "resolved candidate rows: %d on %d game days, %d bought" % (len(rows), len({r["day"] for r in rows}), sum(1 for r in rows if r.get("bought")))]

    def lines(title, b):
        L.append(title)
        L.append("  %-9s %6s %7s %8s %8s %9s %10s" % ("group", "rows", "hit %", "books %", "cal %", "net c", "pred c"))
        for k, n, h, cb, cc, net, pr in b:
            L.append("  %-9s %6d %7s %8s %8s %9s %10s" % (k, n, _p(h), _p(cb), _p(cc), _c(net), _c(pr)))
    lines("by price-edge decile (1 = best price edge)", block(rows, decile("price_edge_rank")))
    lines("by calibrated-EV decile (1 = best calibrated EV)", block(rows, decile("cal_ev_rank")))
    lines("by odds bucket", block(rows, lambda r: r["odds_bucket"] or "?"))
    a, b = top_sets(rows, top)
    ida, idb = {r["id"] for r in a}, {r["id"] for r in b}
    same = len(ida & idb)
    na, nb = _mean([r["net_per_dollar"] for r in a]), _mean([r["net_per_dollar"] for r in b])
    L.append("top %d%% by price edge: %d rows, net %s c; top %d%% by calibrated EV: %d rows, net %s c; %d rows in both (%s)" % (
        top * 100, len(a), _c(na), top * 100, len(b), _c(nb), same, "the sets differ" if ida != idb else "identical sets"))
    if na is not None and nb is not None and ida != idb:
        L.append("the %s set earned more (%s c per $1)" % ("calibrated-EV" if nb > na else "price-edge" if na > nb else "neither (tied)", _c(abs(nb - na))))
    v, det = verdict(rows, top, min_clusters, boot)
    for nm in ("train", "test"):
        d, se, t = det[nm]
        L.append("%s (days %d): difference %s c, standard error %s c, t %s" % (
            nm, det["days_" + nm], _c(d), _c(se), "-" if t is None else "%.2f" % t))
    L.append("RESULT rank_shadow_verdict %s rows=%d days=%d top_pct=%d cal_minus_price_cents=%s" % (
        v, len(rows), len({r["day"] for r in rows}), top * 100, _c(diff(rows, top))))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--top", type=float, default=TOP)
    ap.add_argument("--min-clusters", type=int, default=MIN_CLUSTERS)
    ap.add_argument("--boot", type=int, default=BOOT_N)
    a = ap.parse_args(argv)
    try:
        con = connect(a.db)
    except sqlite3.Error as err:
        print("cannot open the history file read-only: %s" % err)
        print("RESULT rank_shadow_verdict INCONCLUSIVE rows=0")
        return 1
    print(render(load(con), a.top, a.min_clusters, a.boot))
    return 0


if __name__ == "__main__":
    sys.exit(main())
