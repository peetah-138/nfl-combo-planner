#!/usr/bin/env python3
"""Has selling early beaten holding, in cents per contract, by the reason for the sale? READ-ONLY: opens the history file with
mode=ro, or asks the production Mac's read-only log window through tools/read_prod_logs.py. Never writes, never places an order.

    python3 tools/sold_vs_held_report.py --db ~/combowatch/combo_history.db
    python3 tools/sold_vs_held_report.py --prod --since 2026-12-01

Reads the sale log (`sell_log`, result 'sold') with the `ledger` row of the same bet, counted as the app's sale scorecard
counts them: one bet once however many sales it took, Kalshi's own sale money after the fee when the ledger has it. Only
bets whose outcome is known (won or lost) count. Combos and singles are kept apart, and a bet sold for more than one reason,
or partly by hand, is in its own group. Every average is per bet, whatever its size. The 1-contract test sells are left out.
Counts and cents only, never an amount.

  sold, held   average cents per contract from selling, and from holding to the end
  gain         sold minus held (above 0: selling did better), with a 90% range made by resampling whole days
  verdict      selling better / holding better only when the whole range is on one side, with MIN_N bets and MIN_EACH
               of both winners and losers. Sales near 0c or 100c need far more than that to be trusted.
"""
import argparse
import datetime
import importlib.util
import json
import math
import os
import pathlib
import random
import sqlite3
import subprocess
import sys
import zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
PACIFIC = zoneinfo.ZoneInfo("America/Los_Angeles")
MIN_N = 30
MIN_DAYS = 5
MIN_EACH = 5          # both wins and losses needed: resampling cannot show an outcome that never happened
BOOT = 2000
DEFAULT_LIMIT = 1000


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _start(day):
    """Epoch of 4 a.m. Pacific on `day`."""
    d = datetime.date.fromisoformat(day)
    return int(datetime.datetime(d.year, d.month, d.day, 4, tzinfo=PACIFIC).timestamp())


def sql(since=None, until=None):
    """Every sale on those days (both inclusive), newest first. Only computed numbers go into the text."""
    w = ["s.result = 'sold'"]
    if since:
        w.append(f"s.ts >= {_start(since)}")
    if until:
        w.append(f"s.ts < {_start((datetime.date.fromisoformat(until) + datetime.timedelta(days=1)).isoformat())}")
    return ("select s.ts, s.ticker, s.why, s.kind, s.offer, s.pays, s.frac, s.done, s.outcome, s.held, "
            "l.n_sold, l.sold_back, l.sell_fees, l.held as l_held, l.outcome as l_outcome "
            "from sell_log s left join ledger l on l.ticker = s.ticker where " + " and ".join(w) + " order by s.ts desc")


def _num(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def fee_c(price):
    """Taker fee in dollars per contract sold at `price`, used when the ledger has no sale money (for combos the same
    assumption the engine makes)."""
    return 0.07 * price * (1 - price) if 0 < price < 1 else 0.0


def bets(raw):
    """One row per bet: (rows, {why it was left out: how many}). A missing number is never read as 0."""
    per = {}
    for r in sorted(raw, key=lambda r: _num(r.get("ts")) or 0):
        if "test sell" not in str(r.get("why") or "").lower():
            per.setdefault(r.get("ticker"), []).append(r)
    out, left = [], {"not settled": 0, "no contract count or price": 0}
    for sales in per.values():
        last = sales[-1]
        ts = _num(last.get("ts"))
        whys = {str(s.get("why") or "sold").split("$")[0].strip()[:30] or "sold" for s in sales}
        parts = [(_num(s.get("offer")), _num(s.get("pays")), _num(s.get("frac"))) for s in sales]
        logged = None if any(p is None or p <= 0 for _, p, _ in parts) else sum(p * (f or 1.0) for _, p, f in parts)
        n_led, back, fees, held_led = (_num(last.get(k)) for k in ("n_sold", "sold_back", "sell_fees", "l_held"))
        by_hand = False
        if n_led and n_led > 0 and back is not None and last.get("l_outcome") in ("won", "lost") and held_led is not None:
            n, sold, held, won = n_led, back - (fees or 0), held_led, last.get("l_outcome") == "won"
            by_hand = logged is not None and n_led > logged * 1.01 + 0.01
        else:
            if any(s.get("outcome") not in ("won", "lost") or s.get("done") is None for s in sales):
                left["not settled"] += 1
                continue
            if logged is None or any(o is None for o, _, _ in parts) or any(_num(s.get("held")) is None for s in sales):
                left["no contract count or price"] += 1
                continue
            n = logged
            sold = sum(o - fee_c(o / (p * (f or 1.0))) * p * (f or 1.0) for o, p, f in parts)
            held = sum(_num(s.get("held")) for s in sales)
            won = last.get("outcome") == "won"
        if ts is None or n <= 0:
            left["no contract count or price"] += 1
            continue
        why = "partly sold by hand" if by_hand else "several reasons" if len(whys) > 1 else whys.pop()
        out.append({"why": why, "kind": "combo" if last.get("kind") == "combo" else "single", "won": won,
                    "day": datetime.datetime.fromtimestamp(ts - 4 * 3600, PACIFIC).date().isoformat(),
                    "sold": sold / n * 100, "held": held / n * 100})
    return out, left


def interval(rows, seed=1, boot=BOOT):
    """(low, high) of the mean gain in cents, 90%, resampling whole days; None under MIN_DAYS days."""
    days = {}
    for r in rows:
        days.setdefault(r["day"], []).append(r["sold"] - r["held"])
    groups = [days[d] for d in sorted(days)]
    if len(groups) < MIN_DAYS:
        return None
    rng, means = random.Random(seed), []
    for _ in range(boot):
        pick = [x for g in (rng.choice(groups) for _ in groups) for x in g]
        means.append(sum(pick) / len(pick))
    means.sort()
    return means[int(0.05 * (boot - 1))], means[int(math.ceil(0.95 * (boot - 1)))]


def stats(rows):
    n = len(rows)
    if not n:
        return {"n": 0}
    sold, held = sum(r["sold"] for r in rows) / n, sum(r["held"] for r in rows) / n
    iv = interval(rows)
    won = sum(1 for r in rows if r["won"])
    verdict = "not enough" if n < MIN_N or iv is None or min(won, n - won) < MIN_EACH else "selling better" if iv[0] > 0 else "holding better" if iv[1] < 0 \
        else "can't tell yet"
    return {"n": n, "won": won, "sold_c": round(sold, 1), "held_c": round(held, 1), "gain_c": round(sold - held, 1),
            "range_c": None if iv is None else [round(iv[0], 1), round(iv[1], 1)], "verdict": verdict}


def build(raw, limit=None):
    rows, left = bets(raw)
    groups = {}
    for r in rows:
        groups.setdefault(f"{r['kind']}: {r['why']}", []).append(r)
    kinds = {f"All {k}s": [r for r in rows if r["kind"] == k] for k in ("combo", "single")}
    return {"left_out": left, "cut_short": bool(limit) and len(raw) >= min(limit, DEFAULT_LIMIT),
            "totals": {k: stats(v) for k, v in kinds.items()},
            "reasons": {k: stats(v) for k, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))}}


def render(rep):
    out = ["Sold versus held, average per bet in cents per contract (gain above 0: selling did better).",
           f"{'reason':<30}{'bets':>6}{'sold':>7}{'held':>7}{'gain':>8}{'90% range':>18}  verdict"]
    for name, s in list(rep["totals"].items()) + list(rep["reasons"].items()):
        if not s["n"]:
            out.append(f"{name[:29]:<30}{0:>6}")
            continue
        rng = "too few days" if s["range_c"] is None else f"{s['range_c'][0]:+.1f} to {s['range_c'][1]:+.1f}"
        out.append(f"{name[:29]:<30}{s['n']:>6}{s['sold_c']:>7.1f}{s['held_c']:>7.1f}{s['gain_c']:>+8.1f}{rng:>18}  {s['verdict']}")
    for reason, n in rep["left_out"].items():
        if n:
            out.append(f"{n} sold bets left out: {reason}.")
    if rep["cut_short"]:
        out.append("CUT SHORT: only the newest sales were read. Narrow the days with --since / --until.")
    out.append("With several reasons, one can look one-sided by luck.")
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
    sys.stderr.write(p.stderr or "")
    if p.returncode:
        raise subprocess.SubprocessError(f"the production read failed (exit {p.returncode})")
    return _load("timing_report").parse_prod_lines(p.stdout)


def _day(text):
    try:
        return datetime.date.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a date like 2026-12-19: {text!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", help="path to combo_history.db (opened read-only)")
    ap.add_argument("--prod", action="store_true", help="read through tools/read_prod_logs.py")
    ap.add_argument("--since", type=_day, help="only sales from this day on (YYYY-MM-DD, inclusive)")
    ap.add_argument("--until", type=_day, help="only sales up to this day (inclusive)")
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
    print(json.dumps(rep, indent=1) if a.json else render(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
