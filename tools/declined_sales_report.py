#!/usr/bin/env python3
"""Declined-sale report. READ-ONLY: opens the history file with mode=ro, never writes, never starts the watcher, never places
an order, no network call. Run it on a COPY of combo_history.db.

    python3 tools/declined_sales_report.py --db ~/combowatch/combo_history.db [--days N] [--json]

Reads the `sell_decline` table (one row per offer Smart Sell saw and held; written record-only by the engine, at most one row per
bet and reason per 5 minutes). Prints COUNTS and RATIOS only, never an amount: for each league, reason, minutes-left bucket,
offer-to-cost bucket and win-chance bucket, how many holds there were, how many finished, and in how many of those holding paid
more than the declined offer (declining was right), paid less (selling would have been better), or tied. A pause (a daily cap, a
wait, a retry guard, an estimate) is counted apart and is never scored as a "no". A win whose contracts were not recorded is
"unscored". Only the sign of the outcome and dimensionless ratios leave this tool.
"""
import argparse
import json
import sqlite3
import sys
from collections import OrderedDict

MIN_N = 20                      # fewer finished, scored holds than this in a group: shown, flagged "too few"
INF = float("inf")
MINS = ((0, 5, "under 5 min"), (5, 15, "5-15 min"), (15, 30, "15-30 min"), (30, INF, "30+ min"))
OFFER = ((0, 0.5, "under 50% of cost"), (0.5, 0.9, "50-90% of cost"), (0.9, 1.0, "90-100% of cost"),
         (1.0, 1.25, "100-125% of cost"), (1.25, INF, "125%+ of cost"))
CHANCE = ((0, 0.5, "under 50%"), (0.5, 0.75, "50-75%"), (0.75, 0.9, "75-90%"), (0.9, 1.01, "90%+"))


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (INF, -INF) else None


def _bucket(v, table):
    v = _num(v)
    if v is None:
        return "unknown"
    for lo, hi, name in table:
        if lo <= v < hi:
            return name
    return "unknown"


def _ratio(num, den):
    num, den = _num(num), _num(den)
    return None if num is None or not den or den <= 0 else num / den


def classify(r):
    """'pause' | 'open' | 'unscored' | 'void' | 'right' | 'wrong' | 'tie' for one row (a dict)."""
    if not r.get("real"):
        return "pause"
    if r.get("outcome") not in ("won", "lost", "void"):
        return "open"
    if r.get("outcome") == "void":
        return "void"
    d = _num(r.get("delta"))
    if d is None:
        return "unscored"
    return "right" if d > 0 else "wrong" if d < 0 else "tie"


def _group(rows):
    g = {"n": len(rows), "pauses": 0, "open": 0, "void": 0, "unscored": 0, "right": 0, "wrong": 0, "tie": 0}
    for r in rows:
        c = classify(r)
        g["pauses" if c == "pause" else c] += 1
    g["scored"] = g["right"] + g["wrong"] + g["tie"]
    g["right_rate"] = round(g["right"] / g["scored"], 4) if g["scored"] else None
    g["too_few"] = g["scored"] < MIN_N
    return g


def build(rows):
    """The whole report as plain dicts. Pure function of the rows; no money field is carried out."""
    out = OrderedDict(total=_group(rows))
    dims = (("league", lambda r: r.get("league") or "unknown"), ("reason", lambda r: r.get("tag") or "unknown"),
            ("minutes_left", lambda r: _bucket(r.get("mins_left"), MINS)),
            ("offer_vs_cost", lambda r: _bucket(_ratio(r.get("offer"), r.get("cost")), OFFER)),
            ("win_chance", lambda r: _bucket(r.get("chance"), CHANCE)))
    for name, key in dims:
        by = {}
        for r in rows:
            by.setdefault(key(r), []).append(r)
        out[name] = OrderedDict((k, _group(v)) for k, v in sorted(by.items()))
    scored = [r for r in rows if classify(r) in ("right", "wrong", "tie")]
    off = sum(_num(r.get("offer")) or 0 for r in scored)
    held = sum(_num(r.get("held_payout")) or 0 for r in scored)
    out["held_per_offered"] = round(held / off, 4) if off > 0 else None      # a ratio: above 1 = holding paid more
    return out


def load(db, days=None):
    """(rows, note). Opens read-only; a missing file or table is a note, not a crash."""
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    except sqlite3.Error as err:
        return [], f"cannot open the history file ({type(err).__name__})"
    try:
        con.row_factory = sqlite3.Row
        q = ("select ts, ticker, side, kind, league, tag, real, offer, cost, pays, frac, chance, mins_left, lead, "
             "outcome, held_payout, delta from sell_decline")
        args = ()
        if days:
            q += " where ts >= (select max(ts) from sell_decline) - ?"
            args = (days * 86400,)
        return [dict(r) for r in con.execute(q, args)], None
    except sqlite3.Error as err:
        return [], f"no sell_decline table to read ({type(err).__name__})"
    finally:
        con.close()


def render(rep):
    t = rep["total"]
    lines = [f"Declined sales: {t['n']} holds recorded, {t['pauses']} pauses (not scored), {t['open']} still open, "
             f"{t['void']} void, {t['unscored']} unscored, {t['scored']} scored.",
             f"Scored: holding paid more {t['right']}, less {t['wrong']}, tie {t['tie']}"
             + (f" (holding was right {t['right_rate'] * 100:.1f}% of the time)" if t["right_rate"] is not None else "")
             + (" - too few to trust" if t["too_few"] else "") + "."]
    if rep["held_per_offered"] is not None:
        lines.append(f"Held payout per unit of declined offer, scored holds: {rep['held_per_offered']:.3f} "
                     "(above 1 means holding paid more).")
    for name in ("league", "reason", "minutes_left", "offer_vs_cost", "win_chance"):
        lines.append("")
        lines.append(f"By {name.replace('_', ' ')}:")
        for k, g in rep[name].items():
            rate = "n/a" if g["right_rate"] is None else f"{g['right_rate'] * 100:.0f}%"
            lines.append(f"  {k:<22} holds {g['n']:>5}  scored {g['scored']:>4}  right {g['right']:>4}  wrong {g['wrong']:>4}  "
                         f"tie {g['tie']:>3}  open {g['open']:>4}  pauses {g['pauses']:>4}  right-rate {rate}"
                         + ("  (too few)" if g["too_few"] else ""))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="a COPY of combo_history.db")
    ap.add_argument("--days", type=int, help="only the newest N days of rows")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows, note = load(a.db, a.days)
    if note:
        print(note, file=sys.stderr)
        return 1
    rep = build(rows)
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
