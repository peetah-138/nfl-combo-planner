#!/usr/bin/env python3
"""Read-only report on REFUSED cash-out offers (#172): auto cash-outs that stopped with "offer too low" after the first accepted offer was
backed out. MEASURE ONLY: nothing here, and nothing in the recorder behind it, changes a sell decision or moves money.

    python3 tools/refused_offer_report.py --db ~/combowatch/combo_history.db

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, ratios and shares only: no
account amounts, balances or dollar figures anywhere.

Data: `refused_offer`, one row per refusal (at most one per combo per two minutes): offer / smart-sell bar, net offer / cost floor, the
offer as a share of the payout (`offer_share`), the win-chance estimate then and its change since the round began, the round number, why
the first accept failed; then, filled later by the engine's follow-up pass: the best later offer over the refused one at 5/15/30 minutes
(b5/b15/b30), the last one at 30 minutes (l30), whether the combo was sold later by another path, and how the combo ended.
A later ratio above 1 means the offer improved after the refusal; below 1, it got worse; -1 = no real offer was recorded in that window.

Evidence gate (the engine's `refused_offer_gate_rows`, the shared KNOB_EVIDENCE bar: 10+ rows, a mean gain of 2% or more, t of 2 or more,
20+ rows, and the newest 30% (3+ rows) must gain too): per row the gain is 1 - l30, so it asks whether TAKING the refused offer beat
waiting. QUALIFIES = refusing is costing money on this evidence; FAILS = it is not; COLLECTING = too little data. Parity with the engine's
gate is held by a test.

Ends with RESULT lines: refused_offer_counts, refused_offer_gate_rows (one per group), refused_offer_verdict (the "all" group).

Stage 1 shadow (refused-offer tolerance, issue 179): each row also records whether a retry bar 2%, 4% or 8% lower would have taken the
offer (would_2 / would_4 / would_8: 1 yes, 0 no, null = Kalshi's sale restriction was holding), net of the fee/cost floors. Scored by l30 on
the STRICT bar (se 3.0). RESULT lines: refused_tol_counts (per tolerance), refused_tol_gate_rows (per tolerance and group, with `cents` =
mean cents per contract of payout the offer lost by 30 minutes), refused_tol_verdict (per tolerance, "all"). Nothing sells differently.
"""
import argparse
import math
import os
import pathlib
import sqlite3
import statistics
import sys

KNOB_EVIDENCE = {"band_n": 10, "gain": 0.02, "se": 2.0, "new": 20, "holdout": 0.30}     # copy of the engine's shared bar
KNOB_EVIDENCE_STRICT = dict(KNOB_EVIDENCE, se=3.0)     # copy of the engine's strict bar (a sell-side money path)
KNOB_HOLD_MIN, KNOB_EPS = 3, 0.005
GATE_MIN_N = 20
TOLS = ((0.02, "would_2"), (0.04, "would_4"), (0.08, "would_8"))     # the shadow tolerances (engine RFO["tols"] / RFO_WOULD_COLS)


def load(db_path):
    """The refused_offer rows as dicts, oldest first. A missing table is no rows; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = con.execute("select 1 from sqlite_master where type='table' and name='refused_offer'").fetchone()
        if not have:
            return []
        return [dict(r) for r in con.execute("select * from refused_offer order by ts")]
    finally:
        con.close()


def _knob_evidence(ds, ev=None):
    """The engine's knob_evidence on (ts, gain, stake) triples (plain bar unless `ev` is given)."""
    ev = ev or KNOB_EVIDENCE
    after = sorted(ds, key=lambda x: x[0] or 0)
    cut = int(len(after) * (1 - ev["holdout"])) if after else 0
    cut = min(cut, max(len(after) - 1, 0))
    train, test = after[:cut], after[cut:]
    band = [d for _, d, _ in train if abs(d) > KNOB_EPS]
    gain = sum(band)
    t_stake = sum(s_ or 0 for _, _, s_ in train)
    share = gain / t_stake if t_stake else 0.0
    if len(band) >= 2:
        m, sd = gain / len(band), statistics.stdev(band)
        t = m / (sd / math.sqrt(len(band))) if sd > 0 else (math.inf if m > 0 else -math.inf if m < 0 else 0.0)
    else:
        t = 0.0
    hold = [d for _, d, _ in test if abs(d) > KNOB_EPS]
    h_gain = sum(hold)
    checks = {"band": len(band) >= ev["band_n"], "gain": share >= ev["gain"] - 1e-12, "se": t >= ev["se"],
              "new": len(after) >= ev["new"], "holdout": len(hold) >= KNOB_HOLD_MIN and h_gain > KNOB_EPS}
    return {"band": len(band), "share": round(share, 4), "t": round(t, 2) if math.isfinite(t) else (99.0 if t > 0 else -99.0),
            "hold_n": len(hold), "hold": round(h_gain, 2), "checks": checks, "ok": all(checks.values())}


def gate_rows(rows, min_n=GATE_MIN_N):
    """Same shape and logic as the engine's refused_offer_gate_rows: one row for "all" and one per league."""
    groups = [("all", None)] + [(lg, lg) for lg in sorted({r.get("league") for r in rows if r.get("league")})]
    out = []
    for name, lg in groups:
        ds = [(r.get("ts") or 0, 1.0 - float(r["l30"]), 1.0) for r in rows
              if (lg is None or r.get("league") == lg) and r.get("l30") is not None and float(r["l30"]) >= 0]
        ev = _knob_evidence(ds)
        row = {"group": name, "n": len(ds), "need": min_n, "band": ev["band"], "share": ev["share"], "t": ev["t"],
               "hold_n": ev["hold_n"], "hold": ev["hold"], "checks": ev["checks"]}
        row["verdict"] = "COLLECTING" if len(ds) < min_n or not ev["checks"]["band"] or ev["hold_n"] < KNOB_HOLD_MIN else \
            ("QUALIFIES" if ev["ok"] else "FAILS")
        out.append(row)
    return out


def tol_gate_rows(rows, min_n=GATE_MIN_N):
    """Same shape and logic as the engine's refused_tol_gate_rows (STRICT bar, se 3.0): for each shadow tolerance, "all" and each league,
    over the rows a tolerance would have taken (would_N = 1) that have a later real offer (l30 >= 0). `cents` = mean cents per contract of
    payout those offers lost by the 30-minute mark (a share of payout, never an account amount)."""
    groups = [("all", None)] + [(lg, lg) for lg in sorted({r.get("league") for r in rows if r.get("league")})]
    out = []
    for t, col in TOLS:
        for name, lg in groups:
            sel = [r for r in rows if (lg is None or r.get("league") == lg) and r.get(col) == 1
                   and r.get("l30") is not None and float(r["l30"]) >= 0]
            ds = [(r.get("ts") or 0, 1.0 - float(r["l30"]), 1.0) for r in sel]
            ev = _knob_evidence(ds, KNOB_EVIDENCE_STRICT)
            cents = [float(r["offer_share"]) * (1.0 - float(r["l30"])) * 100.0 for r in sel if r.get("offer_share") is not None]
            row = {"group": name, "tol": t, "n": len(ds), "need": min_n, "band": ev["band"], "share": ev["share"], "t": ev["t"],
                   "hold_n": ev["hold_n"], "hold": ev["hold"], "checks": ev["checks"],
                   "cents": round(sum(cents) / len(cents), 2) if cents else None}
            row["verdict"] = "COLLECTING" if len(ds) < min_n or not ev["checks"]["band"] or ev["hold_n"] < KNOB_HOLD_MIN else \
                ("QUALIFIES" if ev["ok"] else "FAILS")
            out.append(row)
    return out


def _med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 4) if xs else None


def _share(k, n):
    return None if not n else round(k / n, 3)


def summarize(rows):
    """Counts, medians and shares from the rows (pure)."""
    n = len(rows)
    l30 = [float(r["l30"]) for r in rows if r.get("l30") is not None and float(r["l30"]) >= 0]
    b30 = [float(r["b30"]) for r in rows if r.get("b30") is not None and float(r["b30"]) >= 0]
    closed = [r for r in rows if r.get("outcome") is not None]        # follow-up finished (a result, or gave up waiting)
    won = sum(1 for r in closed if r["outcome"] == "won")
    lost = sum(1 for r in closed if r["outcome"] == "lost")
    sold = sum(1 for r in rows if r.get("sold_later"))
    return {"rows": n, "auto": sum(1 for r in rows if r.get("auto")), "scored": len(l30), "closed": len(closed),
            "median_ratio_bar": _med([r.get("ratio_bar") for r in rows]),
            "median_ratio_floor": _med([r.get("ratio_floor") for r in rows]),
            "median_l30": _med(l30), "median_b30": _med(b30),
            "improved": _share(sum(1 for x in l30 if x > 1.0), len(l30)), "worsened": _share(sum(1 for x in l30 if x < 1.0), len(l30)),
            "best_over_1": _share(sum(1 for x in b30 if x > 1.0), len(b30)),
            "sold_later": _share(sold, n), "won": _share(won, won + lost), "lost": _share(lost, won + lost),
            "median_p_trend": _med([r.get("p_trend") for r in rows])}


def fmt(x):
    return "-" if x is None else str(x)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as err:
        print("cannot read the history file: %s" % err)
        return 1
    s = summarize(rows)
    print("Refused cash-out offers (counts, ratios and shares only)")
    print("  refusals: %d (auto %d); scored at 30 min: %d; finished: %d" % (s["rows"], s["auto"], s["scored"], s["closed"]))
    print("  median offer / smart-sell bar: %s   median net offer / cost floor: %s" % (fmt(s["median_ratio_bar"]), fmt(s["median_ratio_floor"])))
    print("  later offer vs the refused one at 30 min: improved %s, worsened %s (median %s); best seen over 1.0: %s (median %s)"
          % (fmt(s["improved"]), fmt(s["worsened"]), fmt(s["median_l30"]), fmt(s["best_over_1"]), fmt(s["median_b30"])))
    print("  sold later by another path: %s; combo won %s, lost %s; median win-chance change since the round began: %s"
          % (fmt(s["sold_later"]), fmt(s["won"]), fmt(s["lost"]), fmt(s["median_p_trend"])))
    gates = gate_rows(rows)
    for g in gates:
        print("  gate %-8s %-10s n=%d/%d band=%d share=%s t=%s hold_n=%d" % (g["group"], g["verdict"], g["n"], g["need"], g["band"],
                                                                         g["share"], g["t"], g["hold_n"]))
    print("RESULT refused_offer_counts rows=%d auto=%d scored=%d closed=%d improved=%s worsened=%s sold_later=%s median_ratio_bar=%s"
          % (s["rows"], s["auto"], s["scored"], s["closed"], fmt(s["improved"]), fmt(s["worsened"]), fmt(s["sold_later"]),
             fmt(s["median_ratio_bar"])))
    for g in gates:
        print("RESULT refused_offer_gate_rows group=%s verdict=%s n=%d need=%d share=%s t=%s hold_n=%d"
              % (g["group"], g["verdict"], g["n"], g["need"], g["share"], g["t"], g["hold_n"]))
    print("RESULT refused_offer_verdict %s" % gates[0]["verdict"])
    # Stage 1 shadow: would a retry bar 2 / 4 / 8% lower have taken the refused offer? Scored by the later l30 offer, strict bar (se 3.0).
    tg = tol_gate_rows(rows)
    took = {t: sum(1 for r in rows if r.get(col) == 1) for t, col in TOLS}
    held = sum(1 for r in rows if r.get("would_2") is None and "would_2" in r)
    print("Shadow tolerance (records only, nothing is sold differently): rows with no restriction note %d of %d" % (len(rows) - held, len(rows)))
    for g in tg:
        print("  tol %d%% %-8s %-10s would-take n=%d/%d cents=%s share=%s t=%s hold_n=%d"
              % (round(g["tol"] * 100), g["group"], g["verdict"], g["n"], g["need"], fmt(g["cents"]), g["share"], g["t"], g["hold_n"]))
    for t, col in TOLS:
        print("RESULT refused_tol_counts tol=%d%% would_take=%d scored=%d restricted=%d"
              % (round(t * 100), took[t], next(g["n"] for g in tg if g["tol"] == t and g["group"] == "all"),
                 sum(1 for r in rows if col in r and r.get(col) is None)))
    for g in tg:
        print("RESULT refused_tol_gate_rows tol=%d%% group=%s verdict=%s n=%d need=%d cents=%s share=%s t=%s hold_n=%d"
              % (round(g["tol"] * 100), g["group"], g["verdict"], g["n"], g["need"], fmt(g["cents"]), g["share"], g["t"], g["hold_n"]))
    for t, col in TOLS:
        print("RESULT refused_tol_verdict tol=%d%% %s" % (round(t * 100), next(g["verdict"] for g in tg if g["tol"] == t and g["group"] == "all")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
