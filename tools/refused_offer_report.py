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

Rows marked tolerated = 1 are sales the live tolerance took, not refusals: they are left out of every count and verdict (as in the
engine's gates) and reported on their own line, `RESULT refused_offer_tolerated`.

Tolerance back-down (live tolerance, per league): a tolerated sale is scored from the combo's own record after the sale (`combo_post_sale`):
gain = 1 - (its chance 30 minutes later / its chance right after the sale), above 0 = taking was right. A league's tolerance is WITHDRAWN when
5+ sales (30-minute window closed) have gains summing below -0.005, or when ANY such sale cannot be scored for lack of a record (fail closed).
RESULT refused_tol_backdown league=.. tolerated_n=.. aged=.. scored=.. gain_sum=.. verdict=kept|withdrawn (ratios and counts only, no dollars).

Ends with RESULT lines: refused_offer_counts, refused_offer_gate_rows (one per group), refused_offer_verdict (the "all" group).

Stage 1 shadow (refused-offer tolerance, issue 179): each row also records whether a retry bar 2%, 4% or 8% lower would have taken the
offer (would_2 / would_4 / would_8: 1 yes, 0 no, null = Kalshi's sale restriction was holding, counted as restricted only on a row
marked shadow_ok = 1), net of the fee/cost floors. Scored by l30 on the STRICT bar (se 3.0) as a LOOSENING bar: 30+ scored rows and a
bootstrap lower bound above 0 (refused_tol_pick = the smallest tolerance that qualifies, per group). RESULT lines: refused_tol_counts (per tolerance), refused_tol_gate_rows (per tolerance and group, with `cents` =
mean cents per contract of payout the offer lost by 30 minutes), refused_tol_verdict (per tolerance, "all"). Nothing sells differently.
"""
import argparse
import math
import os
import pathlib
import random
import sqlite3
import statistics
import sys
import time
import zlib

KNOB_EVIDENCE = {"band_n": 10, "gain": 0.02, "se": 2.0, "new": 20, "holdout": 0.30}     # copy of the engine's shared bar
KNOB_EVIDENCE_STRICT = dict(KNOB_EVIDENCE, se=3.0)     # copy of the engine's strict bar (a sell-side money path)
KNOB_HOLD_MIN, KNOB_EPS = 3, 0.005
GATE_MIN_N = 20
TOL_MIN_N = 30                      # copy of RFO["tol_min_n"] (ECG strict_min_n): the bar a LOOSENING step clears
GUARD_BOOT = {"n": 400, "pct": 0.05}   # copy of the engine's bootstrap settings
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


def _guard_bootstrap(ds, seed, pct):
    """Copy of the engine's `_guard_bootstrap` (last_at = None): the lower percentile of a seeded bootstrap of the mean gain."""
    xs = [d for _, d, _ in ds if abs(d) > KNOB_EPS and math.isfinite(d)]
    if len(xs) < 2:
        return -math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    n = len(xs)
    means = sorted(sum(rng.choices(xs, k=n)) / n for _ in range(GUARD_BOOT["n"]))
    return means[int(pct * (GUARD_BOOT["n"] - 1))]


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


def tol_gate_rows(rows, min_n=TOL_MIN_N):
    """Same shape and logic as the engine's refused_tol_gate_rows (STRICT bar, se 3.0): for each shadow tolerance, "all" and each league,
    over the rows a tolerance would have taken (would_N = 1) that have a later real offer (l30 >= 0). A LOOSENING bar: 30+ scored rows and a
    bootstrap lower bound above 0 (at 5% / number of tolerances), `boot_low`. `cents` = mean cents per contract of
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
            boot = _guard_bootstrap(ds, "rfo_tol:%s:%s" % (t, name), GUARD_BOOT["pct"] / len(TOLS))
            row = {"group": name, "tol": t, "n": len(ds), "need": min_n, "band": ev["band"], "share": ev["share"], "t": ev["t"],
                   "hold_n": ev["hold_n"], "hold": ev["hold"], "checks": dict(ev["checks"], bootstrap=boot > 0),
                   "boot_low": round(boot, 4) if math.isfinite(boot) else None,
                   "cents": round(sum(cents) / len(cents), 2) if cents else None}
            row["verdict"] = "COLLECTING" if len(ds) < min_n or not ev["checks"]["band"] or ev["hold_n"] < KNOB_HOLD_MIN else \
                ("QUALIFIES" if ev["ok"] and boot > 0 else "FAILS")
            out.append(row)
    return out


def tol_pick(gate):
    """Same as the engine's refused_tol_pick: {group: the SMALLEST tolerance whose own gate QUALIFIES, or None}."""
    out = {}
    for g in gate or []:
        try:
            grp = g["group"]
            out.setdefault(grp, None)
            if g.get("verdict") == "QUALIFIES" and (out[grp] is None or float(g["tol"]) < out[grp]):
                out[grp] = float(g["tol"])
        except Exception:
            continue
    return out


def split_tolerated(rows):
    """(refusals, tolerated): a row marked tolerated = 1 is a profit sale the live tolerance TOOK, not a refusal. Like the engine's
    gate it is never evidence, so it stays out of every count and verdict below and is only counted on its own. Rows from before the
    marker (no `tolerated` column, or null) are refusals."""
    tol = [r for r in rows if r.get("tolerated") == 1]
    return [r for r in rows if r.get("tolerated") != 1], tol


SLIP = {"min_n": 5, "audit_wait": 2700.0, "win": 1800.0, "every": 180}     # copy of the engine's RTL / PSE["every"] settings


def load_post(db_path, tickers):
    """{ticker: [{ts, q, lost}]} from combo_post_sale for the given tickers (read-only). A missing table is no rows."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        if not con.execute("select 1 from sqlite_master where type='table' and name='combo_post_sale'").fetchone():
            return {}
        return {t: [dict(r) for r in con.execute("select ts, q, lost from combo_post_sale where combo=? order by ts", (t,))] for t in tickers}
    finally:
        con.close()


def slip_gain(post, ts):
    """Same as the engine's rtl_slip_gain: 1 - chance at 30 minutes / chance right after the sale; None = not scored."""
    try:
        rows = sorted((r for r in post if float(r["ts"]) >= ts), key=lambda r: float(r["ts"]))
        if not rows or float(rows[0]["ts"]) - ts > 2 * SLIP["every"] or rows[0].get("q") is None:
            return None
        q0 = float(rows[0]["q"])
        late = [r for r in rows if float(r["ts"]) <= ts + SLIP["win"]]
        if not q0 > 0 or not math.isfinite(q0) or not late or float(late[-1]["ts"]) < ts + SLIP["win"] - 300:
            return None
        end = late[-1]
        q1 = 0.0 if end.get("lost") else (float(end["q"]) if end.get("q") is not None else None)
        if q1 is None or not math.isfinite(q1) or not 0 <= q1 <= 1.0 or q0 > 1.0:
            return None
        return 1.0 - q1 / q0
    except Exception:
        return None


def backdown_rows(tolerated, post_by_ticker, now, held=()):
    """Same as the engine's rtl_withdrawn, one row per league with tolerated profit sales: {league, tolerated_n, aged, scored, gain_sum, verdict}."""
    by = {}
    for r in tolerated:
        if r.get("purpose") == "take a profit" and isinstance(r.get("league"), str):
            by.setdefault(r["league"], []).append(r)
    out = []
    for lg in sorted(by):
        aged = [r for r in by[lg] if now - float(r["ts"]) >= SLIP["audit_wait"] and r.get("ticker") not in held]
        gains = [g for g in (slip_gain(post_by_ticker.get(r["ticker"]) or [], float(r["ts"])) for r in aged) if g is not None]
        gsum = sum(gains)
        withdrawn = len(gains) < len(aged) or (len(gains) >= SLIP["min_n"] and gsum < -KNOB_EPS)      # ANY aged sale that cannot be scored withdraws (fail closed)
        out.append({"league": lg, "tolerated_n": len(by[lg]), "aged": len(aged), "scored": len(gains), "gain_sum": round(gsum, 4),
                    "verdict": "withdrawn" if withdrawn else "kept"})
    return out


def _restricted(r, col):
    """Honest 'restricted': the shadow step completed (shadow_ok = 1) and still had no answer, i.e. Kalshi's sale restriction was holding.
    Rows from before the marker (null / missing) and rows where the shadow step failed (0) are not restricted, just unscored."""
    return r.get("shadow_ok") == 1 and r.get(col) is None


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
    rows, tolerated = split_tolerated(rows)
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
    print("  tolerated sales (taken by the live tolerance, left out of everything above and below): %d" % len(tolerated))
    print("RESULT refused_offer_tolerated rows=%d" % len(tolerated))
    try:
        post = load_post(a.db, sorted({r["ticker"] for r in tolerated}))
    except sqlite3.Error:
        post = {}                                       # no readable post-sale record: every sale is unscored, which the audit reads as withdrawn (fail closed)
    for b in backdown_rows(tolerated, post, time.time()):
        print("RESULT refused_tol_backdown league=%s tolerated_n=%d aged=%d scored=%d gain_sum=%s verdict=%s"
              % (b["league"], b["tolerated_n"], b["aged"], b["scored"], b["gain_sum"], b["verdict"]))
    # Stage 1 shadow: would a retry bar 2 / 4 / 8% lower have taken the refused offer? Scored by the later l30 offer, strict bar (se 3.0).
    tg = tol_gate_rows(rows)
    took = {t: sum(1 for r in rows if r.get(col) == 1) for t, col in TOLS}
    held = sum(1 for r in rows if _restricted(r, "would_2"))
    older = sum(1 for r in rows if r.get("shadow_ok") is None)
    failed = sum(1 for r in rows if r.get("shadow_ok") == 0)
    print("Shadow tolerance (records only, nothing is sold differently): %d of %d rows were scored while no restriction held "
          "(%d held by Kalshi's restriction, %d from before the marker, %d where the shadow step failed)"
          % (len(rows) - held - older - failed, len(rows), held, older, failed))
    for g in tg:
        print("  tol %d%% %-8s %-10s would-take n=%d/%d cents=%s share=%s t=%s hold_n=%d"
              % (round(g["tol"] * 100), g["group"], g["verdict"], g["n"], g["need"], fmt(g["cents"]), g["share"], g["t"], g["hold_n"]))
    for t, col in TOLS:
        print("RESULT refused_tol_counts tol=%d%% would_take=%d scored=%d restricted=%d unmarked=%d shadow_failed=%d"
              % (round(t * 100), took[t], next(g["n"] for g in tg if g["tol"] == t and g["group"] == "all"),
                 sum(1 for r in rows if _restricted(r, col)), older, failed))
    for g in tg:
        print("RESULT refused_tol_gate_rows tol=%d%% group=%s verdict=%s n=%d need=%d cents=%s share=%s t=%s hold_n=%d boot_low=%s"
              % (round(g["tol"] * 100), g["group"], g["verdict"], g["n"], g["need"], fmt(g["cents"]), g["share"], g["t"], g["hold_n"],
                 fmt(g["boot_low"])))
    for grp, pick in tol_pick(tg).items():
        print("RESULT refused_tol_pick group=%s tol=%s" % (grp, "none" if pick is None else "%d%%" % round(pick * 100)))
    for t, col in TOLS:
        print("RESULT refused_tol_verdict tol=%d%% %s" % (round(t * 100), next(g["verdict"] for g in tg if g["tol"] == t and g["group"] == "all")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
