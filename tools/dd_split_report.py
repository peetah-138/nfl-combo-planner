#!/usr/bin/env python3
"""Double-down split accounting (record only): how did the ORIGINAL order and the ADD-ON order of a doubled position each do?

A double down buys more contracts of the same market, so Kalshi's ledger holds one row for both orders. The engine now records, per order,
`pl_split` (the row's real profit shared by contracts and stake) and `split_role` (original | addon) on the real panel items. This report reads
those fields from the history file read-only (`mode=ro`), changes nothing and makes no network request. Output is counts and return on stake
in percent only: no dollar amounts, no balances. The only live reader is the double-down veto (`dd_hold_ok`), which can only HOLD BACK a double
down (never add one, and inert until the per-game double down is on); this report also prints the share it holds back, from the engine's own
pooled, league-shrunk record.

Usage: python3 tools/dd_split_report.py [--db ~/combowatch/combo_history.db]
Ends with RESULT lines: dd_split_counts, dd_split_hold_share.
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


def hold_lines(bodies):
    """Lines for the veto's hold-back share per league (percent only), from the engine's own functions loaded as a throwaway copy."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import slate_manage_report as SMR
        E, cleanup = SMR.load_engine(None)
    except Exception as err:
        return ["double-down hold-back share: unavailable (%s)" % type(err).__name__, "RESULT dd_split_hold_share unavailable"]
    try:
        post = E.dd_hold_post(E.dd_hold_pairs(bodies))
        out, parts = ["double-down hold-back share (a stable share of double downs is held back; it never adds one):"], []
        for lg in sorted(post["leagues"]):
            d = post["leagues"][lg]
            fr = E.dd_hold_frac(post, lg)
            out.append("  %s: %.0f%% held back (chance add-ons lose %.0f%%, %d positions)" % (lg, 100.0 * fr, 100.0 * d["p"], d["n"]))
            parts.append("%s=%.0f%%" % (lg, 100.0 * fr))
        other = E.dd_hold_frac(post, None)
        out.append("  any league with no record yet: %.0f%%" % (100.0 * other))
        out.append("RESULT dd_split_hold_share " + (" ".join(parts) or "none") + " other=%.0f%%" % (100.0 * other))
        return out
    except Exception as err:
        return ["double-down hold-back share: could not be worked out (%s)" % type(err).__name__, "RESULT dd_split_hold_share unavailable"]
    finally:
        cleanup()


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
    print("\n".join(hold_lines(bodies)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
