#!/usr/bin/env python3
"""Read-only report on the state-aware loss cut's shadow table (`loss_cut_state`, written by the record-only shadow).

    python3 tools/loss_cut_state_report.py --db ~/combowatch/combo_history.db [--band 0.15] [--min-played 0.5]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Every number is a chance, a
count or a percentage: there are no account amounts and no dollar figures anywhere.

Part 1, calibration: for each league, the game-winner legs that were in trouble (Kalshi's chance at or under --band) with at
least --min-played of the game gone: how often Kalshi's chance, the model's chance and ESPN's win probability were right,
against how often the leg really won. Only legs whose game finished are scored.

Part 2, the would-veto set: the cut candidates (every existing guard passed) the veto would have held back, against all the
candidates: counts, the share, and "holding vs cutting" = the average of (how the bet ended, 1 won / 0 lost, minus the chance
it had when the cut fired), with a seeded bootstrap low end. A low end above 0 means holding beat cutting at the margin,
the same dollar-free replay the engine's evidence gate uses. One row per game and league (the first cut candidate).

Part 3, all-legs clock (measure only, nothing reads it): for rows that carry `leg_fracs`, how often the lowest leg clock differs
from the stored weakest-leg `frac`, and how often more than one leg is under half the game left; rows with no list (old rows)
and unreadable lists are counted separately and skipped. Ends with one RESULT line of counts.
"""
import argparse
import math
import os
import pathlib
import random
import sqlite3
import sys
import json
import zlib

BOOT_N, BOOT_PCT = 1000, 0.05


def load(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"   # percent-escapes spaces, ?, #
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in con.execute("pragma table_info(loss_cut_state)")}
        lf = "leg_fracs" if "leg_fracs" in cols else "null as leg_fracs"   # older files lack the column
        cur = con.execute("select ts, ticker, league, game, guard, kq, mq, wp, cb, frac, p, would_veto, out, leg_out, cutval, "
                          + lf + " from loss_cut_state order by ts")
        return [dict(r) for r in cur.fetchall()]
    finally:
        con.close()


def low_end(xs, seed):
    """5th percentile of a seeded bootstrap of the mean (deterministic); -inf with fewer than 2 values."""
    xs = [x for x in xs if math.isfinite(x)]
    if len(xs) < 2:
        return -math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    n = len(xs)
    means = sorted(sum(rng.choices(xs, k=n)) / n for _ in range(BOOT_N))
    return means[int(BOOT_PCT * (BOOT_N - 1))]


def _mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def analyse(rows, band=0.15, min_played=0.5):
    """Pure: {league: {...}} from shadow rows (dicts with the table's columns)."""
    out = {}
    for lg in sorted({r["league"] or "?" for r in rows}):
        mine = [r for r in rows if (r["league"] or "?") == lg]
        cal = [r for r in mine if r["kq"] is not None and r["kq"] <= band and (r["frac"] or 0) >= min_played
               and r["leg_out"] in (0, 1) and r["mq"] is not None]
        seen, cands = set(), []
        for r in mine:                       # candidates: every guard passed; one per game
            if r["guard"] != "ok" or r["out"] not in (0, 1) or r.get("cutval") is None:   # no logged offer: not counted
                continue
            k = r["game"] or r["ticker"]
            if k in seen:
                continue
            seen.add(k)
            cands.append(r)
        veto = [r for r in cands if r["would_veto"] == 1]
        d = [r["out"] - r["cutval"] for r in veto]    # what holding paid minus the real offer after fees, per contract of payout
        out[lg] = {
            "calibration": {
                "n": len(cal), "kalshi": _mean([r["kq"] for r in cal]), "model": _mean([r["mq"] for r in cal]),
                "espn": _mean([r["wp"] for r in cal]), "actual": _mean([r["leg_out"] for r in cal])},
            "candidates": len(cands), "would_veto": len(veto),
            "share": (len(veto) / len(cands)) if cands else None,
            "hold_vs_cut": _mean(d), "low_end": low_end(d, "lcs-report-" + lg) if d else None,
        }
    return out


def leg_fracs_summary(rows, eps=1e-6):
    """Pure, measure-only: compare the stored weakest-leg `frac` with the all-legs picture in `leg_fracs`.
    Counts only (no amounts). NULL leg_fracs -> `absent`; bad JSON / wrong shape -> `unreadable`."""
    s = {"rows": len(rows), "absent": 0, "unreadable": 0, "with_legs": 0, "no_clock": 0,
         "min_differs": 0, "multi_below_half": 0}
    for r in rows:
        raw = r.get("leg_fracs")
        if raw is None:
            s["absent"] += 1
            continue
        try:
            legs = json.loads(raw)
            if not isinstance(legs, list) or not all(isinstance(x, dict) for x in legs):
                raise ValueError("shape")
            fr = []
            for x in legs:
                f = x.get("frac")
                if f is None:
                    continue
                if isinstance(f, bool) or not isinstance(f, (int, float)) or not math.isfinite(f):
                    raise ValueError("frac")
                fr.append(float(f))
        except (ValueError, TypeError, RecursionError):
            s["unreadable"] += 1
            continue
        s["with_legs"] += 1
        if not fr:
            s["no_clock"] += 1
            continue
        stored = r.get("frac")
        if stored is not None and abs(min(fr) - stored) > eps:
            s["min_differs"] += 1
        if sum(1 for f in fr if f < 0.5) > 1:
            s["multi_below_half"] += 1
    return s


def render_leg_fracs(s):
    lines = ["== all-legs game clock (leg_fracs) ==",
             "  rows: %d, no leg list (old rows): %d, unreadable: %d, with a leg list: %d (of those, no leg had a clock: %d)"
             % (s["rows"], s["absent"], s["unreadable"], s["with_legs"], s["no_clock"]),
             "  lowest leg clock differs from the stored weakest-leg clock: %d" % s["min_differs"],
             "  more than one leg under half the game left: %d" % s["multi_below_half"],
             "RESULT leg_fracs rows=%d absent=%d unreadable=%d with_legs=%d no_clock=%d min_differs=%d multi_below_half=%d"
             % (s["rows"], s["absent"], s["unreadable"], s["with_legs"], s["no_clock"], s["min_differs"],
                s["multi_below_half"])]
    return "\n".join(lines)


def pct(v):
    return "n/a" if v is None else ("%.1f%%" % (100 * v))


def render(res):
    lines = []
    for lg, a in res.items():
        c = a["calibration"]
        lines.append("== %s ==" % lg)
        lines.append("  calibration (in trouble, half the game gone): %d legs scored" % c["n"])
        lines.append("    Kalshi says %s   model says %s   ESPN says %s   really won %s"
                     % (pct(c["kalshi"]), pct(c["model"]), pct(c["espn"]), pct(c["actual"])))
        lines.append("  cut candidates with a result: %d, the veto would hold back %d (%s)"
                     % (a["candidates"], a["would_veto"], pct(a["share"])))
        hc, lo = a["hold_vs_cut"], a["low_end"]
        if hc is None:
            lines.append("  holding vs cutting: no finished games yet")
        else:
            lines.append("  holding vs cutting: %+.1f points per bet, bootstrap low end %s"
                         % (100 * hc, "n/a" if lo is None or lo == -math.inf else "%+.1f points" % (100 * lo)))
    if not lines:
        lines.append("no rows yet")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--band", type=float, default=0.15)
    ap.add_argument("--min-played", type=float, default=0.5)
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as e:
        print("could not read the history file (read-only): %s" % e)
        return 1
    print(render(analyse(rows, a.band, a.min_played)))
    print(render_leg_fracs(leg_fracs_summary(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
