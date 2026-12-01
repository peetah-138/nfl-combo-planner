#!/usr/bin/env python3
"""Per-league STARTING evidence from data we already hold (issue #484). OFFLINE and READ-ONLY.

    python3 tools/historical_priors.py --db ~/combowatch/combo_history.db --out priors.json
    python3 tools/historical_priors.py --db FILE            # prints the JSON to the screen

Opens the history file with mode=ro, makes no network call, places no order, reads no key. NOTHING in the app, the watcher or
any live code path reads the output: it is a research file for a person to look at (see docs/research/historical-priors.md).

Per league (a quote's `sport`; mixed-sport quotes are left out, as the cut-off learner does) it takes every settled
`quotes` row (won/lost) and reports:
  n, hits, hit_rate with a 95% Wilson interval; price = mean cost per $1 of payout (stake/pays); fee = Kalshi's taker fee
  on that price per $1 of payout (FEE_RATE 0.07 x p x (1-p), the engine's rate); break_even = price + fee;
  edge = hit_rate - break_even (positive = the league paid more often than the price plus fee needed);
  roi = net dollars per $1 staked held to settle, after the fee, with a 95% bootstrap interval (fixed seed);
  by_pct = the same by price-as-share-of-fair bucket (is the cut-off doing anything?);
  shrunk_roi = roi pulled toward the all-league figure by K_PSEUDO pseudo-quotes, a starting guess for a thin league.
If the file has a `timing_log` table, each league also gets timing_n / timing_roi (bets we actually made, net of fees).
Quotes in one league on the same day are strongly related (shared games), so the intervals are NARROWER than the truth;
treat them as a floor on uncertainty (the doc says so too).
"""
import argparse
import json
import math
import random
import sqlite3
import sys

FEE_RATE = 0.07            # same as nfl_combo_planner.FEE_RATE (a test keeps the two equal)
K_PSEUDO = 50              # pseudo-quotes of pooled evidence a league starts with
BOOT = 1000                # bootstrap resamples
SEED = 484
MIN_N = 30                 # below this a league is flagged "thin"
PCT_EDGES = (0.0, 0.80, 0.90, 1.00, 1.10, 9.99)   # price as a share of fair


def fee_per_dollar_paid(p):
    return FEE_RATE * p * (1 - p)


def wilson(k, n, z=1.96):
    if n <= 0:
        return None, None
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)


def net_per_dollar(row):
    """Net dollars per $1 staked, held to settle, after Kalshi's fee. row = (price, won)."""
    p, won = row
    return ((1.0 if won else 0.0) / p - 1.0 - fee_per_dollar_paid(p) / p) if p > 0 else None


def boot_ci(vals, rng):
    n = len(vals)
    if n < 2:
        return None, None
    ms = sorted(sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(BOOT))
    return round(ms[int(0.025 * BOOT)], 4), round(ms[int(0.975 * BOOT) - 1], 4)


def summarise(rows, rng):
    """rows = [(price, won)] -> the numbers above (None where there is not enough)."""
    rows = [r for r in rows if r[0] and 0 < r[0] < 1]
    n = len(rows)
    if not n:
        return {"n": 0, "thin": True}
    hits = sum(1 for r in rows if r[1])
    price = sum(r[0] for r in rows) / n
    fee = sum(fee_per_dollar_paid(r[0]) for r in rows) / n
    nets = [net_per_dollar(r) for r in rows]
    lo, hi = wilson(hits, n)
    rlo, rhi = boot_ci(nets, rng)
    return {"n": n, "hits": hits, "hit_rate": round(hits / n, 4), "hit_ci95": [lo, hi], "price": round(price, 4),
            "fee": round(fee, 4), "break_even": round(price + fee, 4), "edge": round(hits / n - price - fee, 4),
            "roi": round(sum(nets) / n, 4), "roi_ci95": [rlo, rhi], "thin": n < MIN_N}


def load(db_path):
    db = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True)
    db.row_factory = sqlite3.Row
    quotes = [dict(r) for r in db.execute(
        "select sport, stake, pays, fair, pct, outcome from quotes where outcome in ('won','lost') and stake > 0 and pays > 0")]
    try:
        timing = [dict(r) for r in db.execute("select league, stake, pl, pl_real, result from timing_log where result in ('won','lost')")]
    except sqlite3.Error:
        timing = []
    db.close()
    return quotes, timing


def build(quotes, timing):
    rng = random.Random(SEED)
    by, pooled = {}, []
    for q in quotes:
        lg = (q["sport"] or "").strip()
        if not lg or "," in lg:
            continue
        p = q["stake"] / q["pays"]
        pct = q["pct"] if q["pct"] is not None else (p / q["fair"] if q["fair"] else None)
        by.setdefault(lg, []).append((p, q["outcome"] == "won", pct))
        pooled.append((p, q["outcome"] == "won"))
    allsum = summarise(pooled, rng)
    out = {}
    for lg in sorted(by):
        rows = by[lg]
        s = summarise([(p, w) for p, w, _ in rows], rng)
        if s["n"] and allsum.get("roi") is not None:
            s["shrunk_roi"] = round((s["n"] * s["roi"] + K_PSEUDO * allsum["roi"]) / (s["n"] + K_PSEUDO), 4)
        s["by_pct"] = {}
        for a, b in zip(PCT_EDGES, PCT_EDGES[1:]):
            sub = [(p, w) for p, w, pc in rows if pc is not None and a <= pc < b]
            if sub:
                sm = summarise(sub, rng)
                s["by_pct"]["%.2f-%.2f" % (a, b)] = {k: sm.get(k) for k in ("n", "hit_rate", "edge", "roi", "thin")}
        made = [x for x in timing if (x["league"] or "") == lg and x["stake"]
                and (x["pl_real"] if x["pl_real"] is not None else x["pl"]) is not None]
        if made:
            stake = sum(x["stake"] for x in made)
            net = sum(x["pl_real"] if x["pl_real"] is not None else x["pl"] for x in made)
            s["timing_n"], s["timing_roi"] = len(made), round(net / stake, 4)
        out[lg] = s
    return {"note": "Research only. No live code reads this file. Intervals ignore same-game clustering, so they are too narrow.",
            "fee_rate": FEE_RATE, "k_pseudo": K_PSEUDO, "all_leagues": allsum, "leagues": out}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="a local copy of the history file (opened read-only)")
    ap.add_argument("--out", help="write the JSON here instead of the screen")
    a = ap.parse_args(argv)
    res = build(*load(a.db))
    text = json.dumps(res, indent=1, sort_keys=True)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
