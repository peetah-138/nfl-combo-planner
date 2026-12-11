#!/usr/bin/env python3
"""Resting take-profit sell report. READ-ONLY: opens the history file with mode=ro, never writes, never starts the watcher, never places an
order, no network call. Run it on a COPY of combo_history.db.

    python3 tools/resting_sell_report.py --db ~/combowatch/combo_history.db [--days N] [--json]

Reads the record-only tables `resting_sell_log` (what the module did: placed, filled, canceled, orphan, check, tripped, ...) and
`resting_sell_probe` (the ONE combo test order and Kalshi's exact answer). Prints COUNTS and RATIOS only, never an amount: how many sells were
placed, how many filled, were taken down (and why), had no clear answer, how many orphans a restart found, whether the module tripped, and
the combo probe's verdict with Kalshi's status, code and message text.
"""
import argparse
import json
import sqlite3
import sys
import time


def _rows(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.Error:
        return []


def build(con, days=None):
    since = time.time() - days * 86400 if days else 0
    log = _rows(con, "select ts, ticker, event, note from resting_sell_log where ts >= ? order by id", (since,))
    probe = _rows(con, "select ts, step, ok, status, code, message from resting_sell_probe order by id")
    ev = {}
    for r in log:
        ev[r["event"]] = ev.get(r["event"], 0) + 1
    placed, filled = ev.get("placed", 0), ev.get("fill", 0)
    why = {}
    for r in log:
        if r["event"] in ("cancel", "canceled"):
            k = (r.get("note") or "unspecified")[:60]
            why[k] = why.get(k, 0) + 1
    verdict = "no test yet"
    if probe:
        place = [p for p in probe if p["step"] == "place"]
        verdict = "no answer recorded" if not place else ("accepted" if place[-1]["ok"] == 1 else "refused" if place[-1]["ok"] == 0 else "unclear")
    return {"rows": len(log), "events": ev, "placed": placed, "filled": filled, "fill_ratio": (filled / placed) if placed else None,
            "cancel_reasons": why, "tripped": ev.get("tripped", 0), "orphans": ev.get("orphan", 0), "unclear": ev.get("check", 0),
            "probe": {"verdict": verdict, "steps": [{k: p[k] for k in ("step", "ok", "status", "code", "message")} for p in probe]}}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True)
    ap.add_argument("--days", type=float, default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        con = sqlite3.connect("file:%s?mode=ro" % a.db, uri=True)
        con.row_factory = sqlite3.Row
    except sqlite3.Error as err:
        print("cannot open the history file read-only: %s" % err)
        return 2
    rep = build(con, a.days)
    con.close()
    if a.json:
        print(json.dumps(rep, indent=1))
        return 0
    print("Resting take-profit sells: %d records" % rep["rows"])
    print("  placed %d, filled %d%s" % (rep["placed"], rep["filled"], "" if rep["fill_ratio"] is None else " (%.0f%% of placed)" % (rep["fill_ratio"] * 100)))
    print("  no clear answer %d, orphans found %d, tripped %d" % (rep["unclear"], rep["orphans"], rep["tripped"]))
    for k, v in sorted(rep["events"].items()):
        print("  event %-14s %d" % (k, v))
    for k, v in sorted(rep["cancel_reasons"].items(), key=lambda x: -x[1]):
        print("  cancelled because %-40s %d" % (k, v))
    print("Combo test order: %s" % rep["probe"]["verdict"])
    for s in rep["probe"]["steps"]:
        print("  %s ok=%s status=%s code=%s message=%s" % (s["step"], s["ok"], s["status"], s["code"], s["message"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
