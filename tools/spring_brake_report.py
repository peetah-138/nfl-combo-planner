#!/usr/bin/env python3
"""Read-only report on the profit harvest ("bars spring", #1254/#1255) and its self-brake (#1266): how the harvest's own sales did against holding to
settlement, per league and pooled, and how far the self-brake would move the harvest's margin. MEASURE ONLY: nothing here changes a decision.

    python3 tools/spring_brake_report.py --db ~/combowatch/combo_history.db [--f 0.05] [--json]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, fractions and log-growth numbers only: no
balances and no dollar amounts anywhere.

Data: `sell_log` rows with `spring = 1` and `result = 'sold'` (a profit the harvest took below the old 50% bar), once the market has settled
(`outcome` won/lost; voids and unsettled sales are counted, never scored). League comes from the `ledger` table (unknown = "?").
Per finished sale, in log-growth terms of a nominal stake fraction f (default 5% of a bankroll; no real bankroll is read):
    sold = ln(1 + f * (net / cost - 1))     net = the sale's offer less Kalshi's rounded order fee
    held = ln(1 + f * (payout / cost - 1))  payout = contracts if the pick won, else 0
    delta = sold - held                      above 0: the harvest beat waiting
Shrinkage and the margin move are the engine's (`spring_brake_calc`), copied here and held equal by a test:
    pooled mean shrunk toward 0 with K_POOL pseudo-sales, each league shrunk toward the pooled value with K_LEAGUE; fewer than MIN_POOL scored
    sales anywhere = no move. A negative shrunk mean tightens the harvest's margin (up to MAX_TIGHT, linear over SCALE); a positive one loosens it
    only for a league with LOOSE_MIN_N sales whose lower confidence bound is above 0 (up to MAX_LOOSE). Never off: the cap leaves a low posterior able to sell.

Ends with RESULT lines: spring_counts, spring_pool, spring_verdict (COLLECTING | BEATS_HOLDING | LEAKING | EVEN).
"""
import argparse
import json
import math
import os
import pathlib
import sqlite3
import sys

FEE_RATE = 0.07
F = 0.05
K_POOL, K_LEAGUE, MIN_POOL = 10.0, 15.0, 5
SCALE, MAX_TIGHT, MAX_LOOSE = 0.02, 0.06, 0.01
LOOSE_MIN_N, LOOSE_Z, SD_FLOOR = 30, 1.64, 0.01


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def single_fee(p, n):
    """Kalshi's fee per contract with the order's fee rounded up to the cent (the engine's single_fee)."""
    return math.ceil(round(n * FEE_RATE * p * (1 - p) * 100, 6)) / 100 / n


def sale_delta(r, f=F):
    """Log-growth gain of a finished spring sale over holding, or None when it cannot be scored."""
    if r.get("outcome") not in ("won", "lost"):
        return None
    offer, cost, pays, fr = r.get("offer"), r.get("cost"), r.get("pays"), r.get("frac")
    fr = 1.0 if fr is None else fr
    if not all(_num(v) for v in (offer, cost, pays, fr)) or abs(fr - 1.0) > 1e-6 or cost <= 0 or pays < 1 or offer <= 0:
        return None
    n = int(math.floor(float(pays) + 1e-6))
    bid = offer / pays
    if not (0 < bid < 1):
        return None
    net = offer - single_fee(bid, n) * pays
    r_sold = max(0.0, net / cost)
    r_held = (float(pays) / cost) if r["outcome"] == "won" else 0.0
    g = lambda x: math.log(1.0 + f * (x - 1.0))
    d = g(r_sold) - g(r_held)
    return d if math.isfinite(d) else None


def calc(pairs):
    """[(league, delta)] -> {"pool": {n, mean, hat}, "leagues": {league: {n, mean, hat, extra, state}}}. The engine's spring_brake_calc."""
    pairs = [(lg or "?", d) for lg, d in pairs if _num(d)]
    n = len(pairs)
    tot = sum(d for _, d in pairs)
    out = {"pool": {"n": n, "mean": (tot / n) if n else None, "hat": 0.0}, "leagues": {}}
    pool_hat = tot / (n + K_POOL) if n >= MIN_POOL else 0.0
    out["pool"]["hat"] = pool_hat
    for lg in sorted({lg for lg, _ in pairs}):
        ds = [d for g, d in pairs if g == lg]
        k = len(ds)
        row = {"n": k, "mean": sum(ds) / k, "hat": 0.0, "extra": 0.0, "state": "steady"}
        if n >= MIN_POOL:
            hat = (sum(ds) + K_LEAGUE * pool_hat) / (k + K_LEAGUE)
            extra = 0.0
            if hat < 0:
                extra = MAX_TIGHT * min(1.0, -hat / SCALE)
            elif k >= LOOSE_MIN_N:
                m = sum(ds) / k
                sd = max(math.sqrt(sum((d - m) ** 2 for d in ds) / (k - 1)), SD_FLOOR)
                lcb = hat - LOOSE_Z * sd / math.sqrt(k)
                if lcb > 0:
                    extra = -MAX_LOOSE * min(1.0, lcb / SCALE)
            row.update(hat=hat, extra=extra, state="pickier" if extra > 1e-9 else "looser" if extra < -1e-9 else "steady")
        out["leagues"][lg] = row
    return out


def load(db_path):
    """(rows, note). rows: spring sells as dicts with league. Missing file/table/column = ([], note)."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as err:
        return [], "cannot open the history file (%s)" % type(err).__name__
    try:
        con.row_factory = sqlite3.Row
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "sell_log" not in have:
            return [], "no sell_log table"
        if "spring" not in {r[1] for r in con.execute("pragma table_info(sell_log)")}:
            return [], "no spring column yet (no harvest has been recorded)"
        lg = "(select league from ledger g where g.ticker = s.ticker)" if "ledger" in have else "null"
        q = ("select s.ts, s.ticker, s.offer, s.cost, s.pays, s.frac, s.outcome, %s as league from sell_log s "
             "where s.spring = 1 and s.result = 'sold' order by s.ts" % lg)
        return [dict(r) for r in con.execute(q)], None
    except sqlite3.Error as err:
        return [], "cannot read sell_log (%s)" % type(err).__name__
    finally:
        con.close()


def build(rows, f=F):
    c = {"sales": len(rows), "open": 0, "void": 0, "unscorable": 0, "scored": 0, "beat_holding": 0, "gave_up": 0, "even": 0}
    pairs = []
    for r in rows:
        if r.get("outcome") not in ("won", "lost"):
            c["void" if r.get("outcome") == "void" else "open"] += 1
            continue
        d = sale_delta(r, f)
        if d is None:
            c["unscorable"] += 1
            continue
        c["scored"] += 1
        c["beat_holding" if d > 1e-12 else "gave_up" if d < -1e-12 else "even"] += 1
        pairs.append((r.get("league") or "?", d))
    t = calc(pairs)
    p = t["pool"]
    if p["n"] < MIN_POOL:
        verdict = "COLLECTING"
    else:
        verdict = "BEATS_HOLDING" if p["hat"] > 0 else "LEAKING" if p["hat"] < 0 else "EVEN"
    return {"counts": c, "table": t, "verdict": verdict}


def render(rep):
    c, t = rep["counts"], rep["table"]
    lines = ["Profit harvest vs holding to settlement: %d harvest sales, %d scored, %d still open, %d void, %d unscorable." %
             (c["sales"], c["scored"], c["open"], c["void"], c["unscorable"])]
    if c["scored"]:
        lines.append("Scored: the harvest beat waiting %d times, gave up money %d times, even %d." % (c["beat_holding"], c["gave_up"], c["even"]))
        p = t["pool"]
        lines.append("Pooled: mean log-growth gain per sale %+.4f, shrunk %+.4f (scored n=%d)." % (p["mean"], p["hat"], p["n"]))
        lines.append("By league (margin move: + pickier, - looser; the harvest margin is 2 to 5 cents):")
        for lg, v in t["leagues"].items():
            lines.append("  %-10s n=%-4d mean %+.4f  shrunk %+.4f  margin move %+.3f  %s" % (lg, v["n"], v["mean"], v["hat"], v["extra"], v["state"]))
    lines.append("RESULT spring_counts " + json.dumps(c, sort_keys=True))
    lines.append("RESULT spring_pool n=%d hat=%s" % (t["pool"]["n"], "%.5f" % t["pool"]["hat"]))
    lines.append("RESULT spring_verdict " + rep["verdict"])
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="a COPY of combo_history.db")
    ap.add_argument("--f", type=float, default=F, help="nominal stake fraction for log growth (default 0.05)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not (0 < a.f < 1):
        print("--f must be between 0 and 1", file=sys.stderr)
        return 2
    rows, note = load(a.db)
    if note:
        print(note, file=sys.stderr)
        if not rows and note.startswith("cannot"):
            return 1
    rep = build(rows, a.f)
    print(json.dumps(rep, indent=1, sort_keys=True) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
