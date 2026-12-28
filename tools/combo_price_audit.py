#!/usr/bin/env python3
"""What did combos cost over Kalshi's own prices for their picks, and what did they return? READ-ONLY: opens the history file
with mode=ro, or asks the production Mac's read-only log window through tools/read_prod_logs.py. Never writes, never starts the
watcher, never places an order, nothing the app calls.

    python3 tools/combo_price_audit.py --db ~/combowatch/combo_history.db
    python3 tools/combo_price_audit.py --prod --since 2026-12-19     # after a rule change
    python3 tools/combo_price_audit.py --prod --until 2026-12-18     # and before it

Money comes from the `ledger` table (all fees, partial sales and settlements); the chance from `bets.p_first`, which is what
KALSHI'S OWN prices gave the combo when the watcher first saw it (in-game prices if a game had started). It is NOT the
sportsbooks' chance: "over" measures the parlay's markup and fees against buying at Kalshi's prices, not whether Kalshi was
wrong. Every finished combo the watcher recorded counts, Full auto's and hand-placed ones alike. A hedge is a separate bet and
is not included. Output is counts, cents and percentages only: never dollar balances or account amounts.

  over        all-in price per $1 of payout minus that chance, in cents, averaged per bet
  cost above  share of combos that cost more than that chance
  expected    the return that chance implies for this money (weighted by money, as `returned` is)
  returned    the return actually made
  held: won/chance  combos never sold: how often they won, against the average chance. Selling early picks which ones are held,
              so this is not a fair test of the chance.
"""
import argparse
import datetime
import importlib.util
import json
import math
import os
import pathlib
import sqlite3
import subprocess
import sys
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
PACIFIC = zoneinfo.ZoneInfo("America/Los_Angeles")
MIN_N = 30
DEFAULT_LIMIT = 1000


def _load_timing_report():
    spec = importlib.util.spec_from_file_location("timing_report", os.path.join(HERE, "timing_report.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _start(day):
    """Epoch of 4 a.m. Pacific on `day` (the panel's day boundary, as tools/clv_scorecard.py counts days)."""
    d = datetime.date.fromisoformat(day)
    return int(datetime.datetime(d.year, d.month, d.day, 4, tzinfo=PACIFIC).timestamp())


def sql(since=None, until=None):
    """Every recorded combo first seen on those days (both inclusive), with its ledger row when there is one. Only computed
    numbers go into the text."""
    w = []
    if since:
        w.append(f"b.first_seen >= {_start(since)}")
    if until:
        w.append(f"b.first_seen < {_start((datetime.date.fromisoformat(until) + datetime.timedelta(days=1)).isoformat())}")
    return ("select b.first_seen, b.p_first, l.status, l.cost, l.back, l.unit_cost, l.n_bought, l.n_sold, l.legs "
            "from bets b left join ledger l on l.ticker = b.combo and l.kind = 'combo'"
            + (" where " + " and ".join(w) if w else "") + " order by b.first_seen desc")


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def is_open(r):
    return r.get("status") not in ("won", "lost", "sold")


def normalise(r):
    """One finished row to what the report needs, or None when a number it needs is missing or impossible (never read as 0).
    A chance of 0 means there was no price to read."""
    cost, back, unit, n, p = (_num(r.get(k)) for k in ("cost", "back", "unit_cost", "n_bought", "p_first"))
    if None in (cost, back, unit, n, p) or not (cost > 0 and back >= 0 and unit > 0 and n > 0 and 0 < p <= 1):
        return None
    try:
        legs = len(json.loads(r.get("legs") or ""))
    except (TypeError, ValueError):
        legs = 0
    return {"legs": legs, "cost": cost, "back": back, "unit": unit, "n": n, "p": p, "status": r.get("status"),
            "sold_any": (_num(r.get("n_sold")) or 0) > 0 or r.get("status") == "sold"}


def stats(rows):
    n = len(rows)
    if not n:
        return {"n": 0, "few": True}
    cost = sum(r["cost"] for r in rows)
    held = [r for r in rows if not r["sold_any"]]
    return {"n": n, "few": n < MIN_N,
            "over_c": round(sum(r["unit"] - r["p"] for r in rows) / n * 100, 2),
            "above": round(sum(1 for r in rows if r["unit"] > r["p"]) / n, 3),
            "expected": round(sum(r["p"] * r["n"] for r in rows) / cost - 1, 3),
            "returned": round(sum(r["back"] for r in rows) / cost - 1, 3),
            "sold": n - len(held), "held": len(held),
            "held_won": round(sum(1 for r in held if r["status"] == "won") / len(held), 3) if held else None,
            "held_p": round(sum(r["p"] for r in held) / len(held), 3) if held else None}


def build(raw, limit=None):
    done = [r for r in raw if not is_open(r)]
    rows = [x for x in (normalise(r) for r in done) if x]
    groups = (("All combos", lambda r: True), ("2 legs", lambda r: r["legs"] == 2), ("3+ legs", lambda r: r["legs"] >= 3))
    return {"min_n": MIN_N, "open": len(raw) - len(done), "skipped": len(done) - len(rows),
            "cut_short": bool(limit) and len(raw) >= min(limit, DEFAULT_LIMIT),
            "groups": {k: stats([r for r in rows if f(r)]) for k, f in groups}}


def render(rep):
    out = ["Combo price audit: finished combos. The chance is Kalshi's own price for the picks, not the sportsbooks'.",
           f"{'group':<12}{'bets':>6}{'over':>11}{'cost above':>12}{'expected':>10}{'returned':>10}{'sold':>6}{'held: won/chance':>19}"]
    for name, s in rep["groups"].items():
        if not s["n"]:
            out.append(f"{name:<12}{0:>6}")
            continue
        held = f"{s['held_won']*100:.0f}% / {s['held_p']*100:.0f}%" if s["held"] else "n/a"
        out.append(f"{name:<12}{s['n']:>6}{s['over_c']:>+10.1f}c{s['above']*100:>11.0f}%{s['expected']*100:>+9.0f}%"
                   f"{s['returned']*100:>+9.0f}%{s['sold']:>6}{held:>19}" + (f"  too few to judge (under {rep['min_n']})" if s["few"] else ""))
    if rep["skipped"]:
        out.append(f"{rep['skipped']} finished combos left out: a price, count or chance was missing.")
    if rep["open"]:
        out.append(f"{rep['open']} combos not finished (or not in the ledger). Losers finish before winners, so recent days look worse.")
    if rep["cut_short"]:
        out.append("CUT SHORT: only the newest rows were read. Narrow the days with --since / --until.")
    out.append("Returns swing widely with few bets. Hedges are not included.")
    return "\n".join(out)


def from_db(path, since=None, until=None):
    con = sqlite3.connect(pathlib.Path(os.path.expanduser(path)).absolute().as_uri() + "?mode=ro", uri=True)
    try:
        cur = con.execute(sql(since, until))
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        con.close()


def from_prod(limit=DEFAULT_LIMIT, since=None, until=None):
    p = subprocess.run([sys.executable, os.path.join(HERE, "read_prod_logs.py"), "--source", "db", "--sql", sql(since, until),
                        "--json", "--limit", str(limit)], capture_output=True, text=True, timeout=120)
    sys.stderr.write(p.stderr or "")                        # includes the "answer was cut short" warning
    if p.returncode:
        raise subprocess.SubprocessError(f"the production read failed (exit {p.returncode})")
    return _load_timing_report().parse_prod_lines(p.stdout)


def _day(text):
    try:
        return datetime.date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date like 2026-12-19: {text!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", help="path to combo_history.db (opened read-only)")
    ap.add_argument("--prod", action="store_true", help="read through tools/read_prod_logs.py")
    ap.add_argument("--since", type=_day, help="only combos first seen from this day on (YYYY-MM-DD, inclusive)")
    ap.add_argument("--until", type=_day, help="only combos first seen up to this day (inclusive)")
    ap.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not a.db and not a.prod:
        ap.error("give --db FILE or --prod")
    try:
        raw = from_db(a.db, a.since, a.until) if a.db else from_prod(a.limit, a.since, a.until)
    except (sqlite3.Error, OSError, ValueError, subprocess.SubprocessError) as err:
        print(f"skipped: could not read the data ({type(err).__name__}: {err})")
        return 1
    rep = build(raw, a.limit if a.prod else None)
    if (a.since or a.until) and not a.json:
        print(f"Only combos from {a.since or 'the start'} to {a.until or 'now'}.")
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
