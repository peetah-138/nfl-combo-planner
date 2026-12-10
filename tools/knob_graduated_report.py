#!/usr/bin/env python3
"""Graduated knobs (docs/changes/256): what did the graduated tightening of the four per-bet bars look at, and what did it change?

Reads the `knob_grad` (one shadow row per setting and key per day) and `knob_grad_act` (one row per bet decided differently) tables the engine fills
while the autopilot looks. Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, shares and
probabilities only: no dollar amounts, no balances.

Usage: python3 tools/knob_graduated_report.py [--db ~/combowatch/combo_history.db]
Ends with RESULT lines: knob_grad_counts, one knob_grad_key per setting and key (latest look), one knob_grad_acts per setting and key.
"""
import argparse
import json
import os
import pathlib
import sqlite3
import sys


def load(db_path):
    """(shadow rows, act rows) as dicts, oldest first. A missing table is empty; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        shadow = [dict(r) for r in con.execute("select * from knob_grad order by day, rec, key")] if "knob_grad" in have else []
        acts = [dict(r) for r in con.execute("select * from knob_grad_act order by at")] if "knob_grad_act" in have else []
        return shadow, acts
    finally:
        con.close()


def summarize(shadow, acts):
    """Pure: {counts, keys, acts} from the rows."""
    latest = {}
    for r in shadow:
        latest[(r["rec"], r["key"])] = r                    # rows come oldest first, so the last one wins
    days = sorted({r["day"] for r in shadow})
    live_days = sum(1 for r in shadow if r.get("live"))
    per = {}
    for a in acts:
        k = (a["rec"], a["key"])
        per[k] = per.get(k, 0) + 1
    keys = []
    for (rec, key), r in sorted(latest.items()):
        keys.append({"rec": rec, "key": key, "day": r["day"], "n": r.get("n"), "days": r.get("days"), "p": r.get("p"), "frac": r.get("frac"),
                     "live": int(bool(r.get("live"))), "from": r.get("cur"), "to": r.get("cand"), "note": r.get("note")})
    return {"counts": {"look_days": len(days), "rows": len(shadow), "live_rows": live_days, "acts": len(acts)},
            "keys": keys, "acts": [{"rec": k[0], "key": k[1], "bets_decided_differently": v} for k, v in sorted(per.items())]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    a = ap.parse_args(argv)
    try:
        shadow, acts = load(a.db)
    except sqlite3.Error as e:
        print("cannot read the history file: %s" % type(e).__name__)
        return 1
    s = summarize(shadow, acts)
    c = s["counts"]
    print("Graduated tightening: %d look days, %d shadow rows (%d live), %d bets decided differently." % (c["look_days"], c["rows"], c["live_rows"], c["acts"]))
    for k in s["keys"]:
        share = "%.1f%%" % (100 * (k["frac"] or 0))
        p = "n/a" if k["p"] is None else "%.0f%%" % (100 * k["p"])
        print("  %-10s %-18s %s: %s of bets, %s sure it helps (%s changed bets over %s days), one step %s -> %s" % (
            k["rec"], k["key"], k["day"], share if k["live"] else "0.0% (shadow)", p, k["n"], k["days"], k["from"], k["to"]))
    print("RESULT knob_grad_counts " + json.dumps(c, sort_keys=True))
    for k in s["keys"]:
        print("RESULT knob_grad_key " + json.dumps(k, sort_keys=True))
    for k in s["acts"]:
        print("RESULT knob_grad_acts " + json.dumps(k, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
