#!/usr/bin/env python3
"""Capped profit line (#375) paper report. READ-ONLY: opens the history file with mode=ro, never writes, never starts the
watcher, never places an order, no network call. Run it on a COPY of combo_history.db.

    python3 tools/exit_cap_report.py --db ~/combowatch/combo_history.db [--days N] [--json]

Reads the `exit_cap_shadow` table (written record-only by the engine while the `exit_cap_shadow` setting is on: today's smart-sell
answer and the answer of a profit line capped just under the top sale price, for a held single whose normal line is out of reach)
and the `ledger` table (what each bet really returned). For every bet that has settled or been sold, it finds the FIRST time the
capped line would have sold while today's rule held, and compares that paper sale with what really happened. Prints COUNTS and
RATIOS only (money back per unit of cost), never an amount. Bets the cap never fired on are counted apart; bets not yet closed are
"open" and not scored. A paper sale is assumed to fill at the recorded bid after fees (no queue, no depth), so it is a best case.
"""
import argparse
import json
import os
import pathlib
import sqlite3
import sys
from collections import OrderedDict

MIN_N = 20                      # fewer scored bets than this in a group: shown, flagged "too few"
INF = float("inf")


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v not in (INF, -INF) else None


def _first_fire(rows, closed):
    """The earliest shadow row where the capped rule sells and today's rule holds (and the bet was still open), or None."""
    best = None
    for r in rows:
        ts = _num(r.get("ts"))
        if ts is None or (closed is not None and ts > closed):
            continue
        if (r.get("alt_decision") or "hold") != "hold" and (r.get("live_decision") or "hold") == "hold":
            if best is None or ts < _num(best.get("ts")):
                best = r
    return best


def classify(bet):
    """'never' | 'open' | 'unscored' | 'cap_better' | 'cap_worse' | 'tie' for one per-bet record (a dict)."""
    if not bet.get("fired"):
        return "never"
    if bet.get("status") not in ("won", "lost", "sold"):
        return "open"
    d = _num(bet.get("delta"))
    if d is None:
        return "unscored"
    return "cap_better" if d > 1e-9 else "cap_worse" if d < -1e-9 else "tie"


def join(shadow, ledger):
    """One record per bet seen in the shadow table: league, status, whether the cap fired, paper and actual return per unit of cost."""
    by = {}
    for r in shadow:
        by.setdefault(r.get("ticker"), []).append(r)
    out = []
    for t, rows in by.items():
        led = ledger.get(t) or {}
        status = led.get("status")
        closed = _num(led.get("closed")) if status in ("won", "lost", "sold") else None
        fire = _first_fire(rows, closed)
        cost = _num(led.get("cost"))
        back = _num(led.get("back"))
        paper = _num(fire.get("net")) if fire else None
        pcost = _num(fire.get("cost")) if fire else None
        paper_r = paper / pcost if paper is not None and pcost and pcost > 0 else None
        actual_r = back / cost if back is not None and cost and cost > 0 else None
        out.append({"ticker": t, "league": led.get("league") or "unknown", "status": status or "open", "fired": fire is not None,
                    "paper_ratio": paper_r, "actual_ratio": actual_r,
                    "delta": paper_r - actual_r if paper_r is not None and actual_r is not None else None})
    return out


def _group(bets):
    g = {"n": len(bets), "never": 0, "open": 0, "unscored": 0, "cap_better": 0, "cap_worse": 0, "tie": 0}
    deltas = []
    for b in bets:
        c = classify(b)
        g[c] += 1
        if c in ("cap_better", "cap_worse", "tie"):
            deltas.append(b["delta"])
    g["scored"] = g["cap_better"] + g["cap_worse"] + g["tie"]
    g["mean_delta_per_cost"] = round(sum(deltas) / len(deltas), 4) if deltas else None   # paper minus actual, per unit of cost
    g["better_rate"] = round(g["cap_better"] / g["scored"], 4) if g["scored"] else None
    g["too_few"] = g["scored"] < MIN_N
    return g


def build(bets):
    """The whole report as plain dicts. Pure function of the per-bet records; no money field is carried out."""
    out = OrderedDict(total=_group(bets))
    for name, key in (("league", lambda b: b.get("league") or "unknown"), ("how_it_ended", lambda b: b.get("status") or "open")):
        by = {}
        for b in bets:
            by.setdefault(key(b), []).append(b)
        out[name] = OrderedDict((k, _group(v)) for k, v in sorted(by.items()))
    return out


def load(db, days=None):
    """(shadow rows, ledger dict, note). Opens read-only; a missing file or table is a note, not a crash."""
    try:
        con = sqlite3.connect(pathlib.Path(os.path.expanduser(str(db))).absolute().as_uri() + "?mode=ro", uri=True)
    except sqlite3.Error as err:
        return [], {}, f"cannot open the history file ({type(err).__name__})"
    try:
        con.row_factory = sqlite3.Row
        q = "select ts, ticker, cost, net, live_decision, alt_decision from exit_cap_shadow"
        args = ()
        if days:
            q += " where ts >= (select max(ts) from exit_cap_shadow) - ?"
            args = (days * 86400,)
        shadow = [dict(r) for r in con.execute(q, args)]
        try:
            ledger = {r["ticker"]: dict(r) for r in con.execute("select ticker, league, cost, back, status, closed from ledger")}
        except sqlite3.Error:
            ledger = {}
        return shadow, ledger, None
    except sqlite3.Error as err:
        return [], {}, f"no exit_cap_shadow table to read ({type(err).__name__})"
    finally:
        con.close()


def render(rep):
    t = rep["total"]
    lines = [f"Capped profit line paper test: {t['n']} bets recorded, cap never fired on {t['never']}, {t['open']} fired but still open, "
             f"{t['unscored']} unscored, {t['scored']} scored.",
             f"Scored: the paper sale beat what happened {t['cap_better']}, did worse {t['cap_worse']}, tie {t['tie']}"
             + (f" (better {t['better_rate'] * 100:.1f}% of the time)" if t["better_rate"] is not None else "")
             + (f"; mean paper-minus-actual return per unit of cost {t['mean_delta_per_cost']:+.3f}" if t["mean_delta_per_cost"] is not None else "")
             + (" - too few to trust" if t["too_few"] else "") + ".",
             "Paper sales are assumed to fill at the recorded bid after fees (a best case). Nothing here changes any decision."]
    for name in ("league", "how_it_ended"):
        lines.append("")
        lines.append(f"By {name.replace('_', ' ')}:")
        for k, g in rep[name].items():
            md = "n/a" if g["mean_delta_per_cost"] is None else f"{g['mean_delta_per_cost']:+.3f}"
            lines.append(f"  {k:<12} bets {g['n']:>5}  scored {g['scored']:>4}  cap better {g['cap_better']:>4}  worse {g['cap_worse']:>4}  "
                         f"tie {g['tie']:>3}  never {g['never']:>4}  open {g['open']:>4}  mean delta {md}"
                         + ("  (too few)" if g["too_few"] else ""))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="a COPY of combo_history.db")
    ap.add_argument("--days", type=int, help="only the newest N days of shadow rows")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    shadow, ledger, note = load(a.db, a.days)
    if note:
        print(note, file=sys.stderr)
        return 1
    rep = build(join(shadow, ledger))
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
