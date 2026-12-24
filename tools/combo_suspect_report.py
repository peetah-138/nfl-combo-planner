#!/usr/bin/env python3
"""Read-only report: do combo quotes far over our fair price deserve the COMBO_SUSPECT hold-back? (ROADMAP "Combo sanity cap", #358/#361.)
MEASURE ONLY: nothing reads this output, nothing in the engine changes, no decision uses it.

    python3 tools/combo_suspect_report.py --db ~/combowatch/combo_history.db [--days 60]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request, adds no recorder. Output is counts, ratios and
percent only: no dollar figures and no account amounts.

From the `quotes` table (one row per combo quote Kalshi gave; `pct` = quote over our fair, `outcome` won/lost once the games settled):
  bands          how many quotes landed in each share-of-fair band (under 90%, 90-100, 100-110, 110-120, 120-130, 130% and over);
  settled        how many of them have a result (quotes that allowed a leg miss are left out: they are not "every pick must hit");
  hit rate       won / settled, against our model chance (stake / fair) and the chance the quote itself implies (stake / pays);
  return ratio   what the settled quotes would have paid back per unit staked had every one been taken (a ratio, 1.00 = break even);
  verdict        for the 120% and over bands only: CAP HELD (hit rate below our model chance by 2+ standard errors, so the quotes
                 really were a wrong chance), CAP NOT SUPPORTED (hit rate at or above the model chance), INCONCLUSIVE (below it, by less than the bar), or COLLECTING (too few settled).
Quotes repeat (the same combo is asked again), so the distinct-combo count is shown next to every band: read a band by its distinct count.
The current COMBO_SUSPECT below is a copy, kept equal to the engine's by a test; it is shown only to compare with, never fed back.

Ends with a paste-able RESULT line: combo_suspect.
"""
import argparse
import json
import math
import os
import pathlib
import sqlite3
import sys
import time

COMBO_SUSPECT = 1.30                        # copy of the engine's constant (tests/suite/t_combo_suspect_report.py keeps them equal)
BANDS = [(0.0, 0.90), (0.90, 1.00), (1.00, 1.10), (1.10, 1.20), (1.20, 1.30), (1.30, 99.0)]
MIN_SETTLED = 30                            # settled quotes (and 10 distinct combos) before a band gets a verdict
MIN_DISTINCT = 10
SE_BAR = 2.0                                # standard errors of shortfall that count as "the model chance was right, the quote was wrong"
VERDICT_FROM = 1.20                         # bands starting at or above this get a verdict


def connect(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def load(con, days=60, now=None):
    """Usable quotes in the window as dicts. A missing table or column reads as empty / unfiltered."""
    now = now or time.time()
    try:
        cols = {r[1] for r in con.execute("pragma table_info(quotes)")}
        if not cols:
            return []
        miss = "allowed_leg_misses" in cols
        sql = ("select ts, legs, stake, pays, fair, pct, outcome%s from quotes where ts >= ?"
               % (", allowed_leg_misses" if miss else ""))
        rows = [dict(r) for r in con.execute(sql, (now - days * 86400,))]
    except sqlite3.Error:
        return []
    out = []
    for r in rows:
        if r.get("allowed_leg_misses"):          # a quote that allows a miss is not the all-must-hit combo this cap is about
            continue
        try:
            stake, pays, fair, pct = float(r["stake"]), float(r["pays"]), float(r["fair"]), float(r["pct"])
        except (TypeError, ValueError):
            continue
        if min(stake, pays, fair, pct) <= 0 or not all(map(math.isfinite, (stake, pays, fair, pct))):
            continue
        r.update(stake=stake, pays=pays, fair=fair, pct=pct)
        out.append(r)
    return out


def band_of(pct):
    for i, (lo, hi) in enumerate(BANDS):
        if lo <= pct < hi:
            return i
    return len(BANDS) - 1


def _key(r):
    try:
        return json.dumps(sorted(x[0] for x in json.loads(r["legs"])))
    except (TypeError, ValueError, KeyError, IndexError):
        return "row%s" % r.get("ts")


def _z_distinct(s):
    """Shortfall in standard errors with each DISTINCT combo counted once (#1404): the quotes of one combo are one
    observation (its model chance and its result averaged), not independent ones, which would overstate the significance."""
    by = {}
    for r in s:
        by.setdefault(_key(r), []).append(r)
    ps, hits = [], []
    for g in by.values():
        ps.append(sum(min(r["stake"] / r["fair"], 1.0) for r in g) / len(g))
        hits.append(sum(1 for r in g if r["outcome"] == "won") / len(g))
    se = math.sqrt(sum(p * (1 - p) for p in ps)) / len(ps)
    return (sum(hits) / len(hits) - sum(ps) / len(ps)) / se if se > 0 else None


def summarize(rows):
    """One dict per band: counts, hit rate, model and quote chances, return ratio, shortfall in standard errors."""
    res = []
    for i, (lo, hi) in enumerate(BANDS):
        b = [r for r in rows if band_of(r["pct"]) == i]
        s = [r for r in b if r.get("outcome") in ("won", "lost")]
        won = sum(1 for r in s if r["outcome"] == "won")
        d = {"lo": lo, "hi": hi, "n": len(b), "distinct": len({_key(r) for r in b}), "settled": len(s),
             "settled_distinct": len({_key(r) for r in s}), "won": won, "hit": None, "model": None, "quote": None, "ret": None, "z": None}
        if s:
            ps = [min(r["stake"] / r["fair"], 1.0) for r in s]
            d["hit"] = won / len(s)
            d["model"] = sum(ps) / len(s)
            d["quote"] = sum(min(r["stake"] / r["pays"], 1.0) for r in s) / len(s)
            d["ret"] = sum(r["pays"] for r in s if r["outcome"] == "won") / sum(r["stake"] for r in s)
            d["z"] = _z_distinct(s)
        d["verdict"] = verdict(d)
        res.append(d)
    return res


def verdict(d):
    if d["lo"] < VERDICT_FROM:
        return ""
    if d["settled"] < MIN_SETTLED or d["settled_distinct"] < MIN_DISTINCT or d["z"] is None:
        return "COLLECTING"
    short = d["hit"] < d["model"] - 1e-9                                               # short of the model, by less than the bar
    return "CAP HELD" if d["z"] <= -SE_BAR else "INCONCLUSIVE" if short else "CAP NOT SUPPORTED"


def _p(x, nd=0):
    return "-" if x is None else ("%." + str(nd) + "f%%") % (100 * x)


def render(rows, days=60):
    sm = summarize(rows)
    total = len(rows)
    lines = ["COMBO SUSPECT CAP REPORT (measure only; nothing reads this). %d usable combo quotes, last %d days; COMBO_SUSPECT now %.0f%% of fair." % (
        total, days, 100 * COMBO_SUSPECT), "",
        "  %-11s %6s %8s %7s %8s %7s %7s %7s %7s %6s  %s" % ("share of fair", "quotes", "distinct", "share", "settled", "hit", "model", "quote", "return", "z", "verdict")]
    for d in sm:
        name = "under %d%%" % round(100 * d["hi"]) if d["lo"] == 0 else ("%d%% and over" % round(100 * d["lo"]) if d["hi"] > 50 else "%d-%d%%" % (round(100 * d["lo"]), round(100 * d["hi"])))
        lines.append("  %-13s %6d %8d %7s %8d %7s %7s %7s %7s %6s  %s" % (
            name, d["n"], d["distinct"], _p(d["n"] / total if total else None), d["settled"], _p(d["hit"]), _p(d["model"]), _p(d["quote"]),
            "-" if d["ret"] is None else "%.2f" % d["ret"], "-" if d["z"] is None else "%+.1f" % d["z"], d["verdict"]))
    over20 = sum(d["n"] for d in sm if d["lo"] >= 1.20)
    over30 = sum(d["n"] for d in sm if d["lo"] >= 1.30)
    lines += ["",
              "Over 120%% of fair: %d quotes (%s). Over 130%% (held back today): %d (%s)." % (
                  over20, _p(over20 / total if total else None, 1), over30, _p(over30 / total if total else None, 1)), ""]
    missing = []
    if not total:
        missing.append("no usable quotes (the table is empty or absent in the window)")
    elif not any(d["settled"] for d in sm):
        missing.append("no settled quotes yet (outcome is filled in once the games finish)")
    for d in sm:
        if d["lo"] >= VERDICT_FROM and d["verdict"] == "COLLECTING" and total:
            missing.append("the %d%%+ band needs %d settled quotes on %d distinct combos (has %d on %d)" % (
                round(100 * d["lo"]), MIN_SETTLED, MIN_DISTINCT, d["settled"], d["settled_distinct"]))
    lines.append("Data missing: " + ("; ".join(missing) if missing else "nothing; the verdicts above stand"))
    lines.append("hit = won over settled; model = our chance (stake over fair); quote = the chance the quote implies (stake over pays); return = paid back per unit staked.")
    lines.append("CAP HELD means the over-fair quotes won less often than our model said, so holding them back was right; CAP NOT SUPPORTED means they won as often as the model said; INCONCLUSIVE means short of it, but not by enough to tell. This tool never changes COMBO_SUSPECT.")
    held = [d for d in sm if d["lo"] >= VERDICT_FROM]
    lines.append("RESULT combo_suspect quotes=%d settled=%d over120=%d over130=%d verdicts=%s" % (
        total, sum(d["settled"] for d in sm), over20, over30,
        ",".join("%d:%s" % (round(100 * d["lo"]), d["verdict"].replace(" ", "_")) for d in held)))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args(argv)
    try:
        rows = load(connect(a.db), a.days)
    except sqlite3.Error as err:
        print("cannot open the history file read-only: %s" % err)
        print("RESULT combo_suspect quotes=0")
        return 1
    print(render(rows, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
