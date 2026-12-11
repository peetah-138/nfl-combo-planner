#!/usr/bin/env python3
"""Double-down split accounting (record only): how did the ORIGINAL order and the ADD-ON order of a doubled position each do?

A double down buys more contracts of the same market, so Kalshi's ledger holds one row for both orders. The engine now records, per order,
`pl_split` (the row's real profit shared by contracts and stake) and `split_role` (original | addon) on the real panel items. This report reads
those fields from the history file read-only (`mode=ro`), changes nothing and makes no network request. Output is counts and return on stake
in percent only: no dollar amounts, no balances. Nothing that buys, sells or sizes reads these fields.

Usage: python3 tools/dd_split_report.py [--db ~/combowatch/combo_history.db]
Ends with a RESULT line: dd_split_counts.
"""
import argparse
import json
import math
import os
import sqlite3
import sys


def summarize(bodies):
    """{role: {"n", "wins", "ret_pct"}} from decoded panel bodies; items without a finite pl_split and a positive stake are ignored."""
    acc = {"original": [0, 0, 0.0, 0.0], "addon": [0, 0, 0.0, 0.0]}
    for b in bodies:
        for c in (b or {}).get("items", []):
            try:
                role, pl, st = c.get("split_role"), float(c.get("pl_split")), float(c.get("stake"))
            except (TypeError, ValueError, AttributeError):
                continue
            if role not in acc or not math.isfinite(pl) or not math.isfinite(st) or st <= 0:
                continue
            a = acc[role]
            a[0] += 1
            a[1] += pl > 0
            a[2] += pl
            a[3] += st
    return {r: {"n": a[0], "wins": a[1], "ret_pct": round(100.0 * a[2] / a[3], 1) if a[3] > 0 else None} for r, a in acc.items()}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    a = ap.parse_args(argv)
    try:
        con = sqlite3.connect("file:%s?mode=ro" % a.db, uri=True)
        bodies = [json.loads(r[0]) for r in con.execute("select body from panel where mode='real' or mode like 'real#%'")]
    except Exception as err:
        print("COLLECTING: history unreadable (%s)" % type(err).__name__)
        print("RESULT dd_split_counts unreadable")
        return 0
    s = summarize(bodies)
    for role in ("original", "addon"):
        r = s[role]
        print("%-8s orders=%d won=%d return_on_stake=%s" % (role, r["n"], r["wins"], "n/a" if r["ret_pct"] is None else "%.1f%%" % r["ret_pct"]))
    print("RESULT dd_split_counts original=%d addon=%d" % (s["original"]["n"], s["addon"]["n"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
