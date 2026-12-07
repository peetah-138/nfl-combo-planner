#!/usr/bin/env python3
"""Read-only replay of a state-aware EARLY loss cut (#188): what cutting on the game state before the progress clock would have done,
against holding to the end. MEASURE ONLY: nothing here, and nothing in the shadow recorder behind it, changes a sell decision.

    python3 tools/early_cut_report.py --db ~/combowatch/combo_history.db [--edge 0.02] [--min-n 20] [--boot 1000]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is cents, counts and fractions only:
no account amounts and no dollar figures anywhere.

Data: `early_cut_shadow`, one row per pick per 15 minutes when the loss guards held a pick ONLY on the progress clock (under half the
game played, or the smart-sell-more floor), with every other guard passing; plus `leg_out` (did the pick win) filled from Kalshi's
public results. Rows made before the recorder shipped do not exist, so the report starts empty and says COLLECTING.

Replay of one row (per contract of payout, after fees):
  - needs a fresh score (the row exists only with one), a model chance, a settled pick, and a TWO-SIDED book (bid and ask) at most
    LIVE_SPREAD (6 cents) wide, read from memory when the row was made. No book, or a wide one: counted, never replayed (fails closed).
  - state-aware early cut = the model's chance of winning is at least --edge (2 cents) BELOW what selling would bring now (the bid less
    Kalshi's fee), that is, the market is paying more than the game state says the pick is worth. Otherwise the replay holds.
  - cut value = bid - fee(bid); hold value = 1 if the pick won, 0 if it lost. gain = cut value - hold value: above 0 means cutting early
    beat holding. One row per game and pick (the first would-cut row).
Evidence gate (the same shape as the engine's loosening bar, #264/#265): sort by time; the OLDEST 70% must gain on average with a t
of at least 2 over at least 10 rows; the NEWEST 30% (at least 3 rows) must gain on average with no help from the first 70%; a seeded
bootstrap of the mean gain over all would-cut rows must have its 5th percentile above 0; and at least --min-n would-cut rows overall.

Also reports how many `knob_shadow` rows say "would have loosened" for sl_prog / sl_drop (the self-tuner's own locked-behind-#265
proposals to cut earlier or on a smaller fall), with how many of them had a positive logged gain share and holdout.

Ends with RESULT lines: early_cut_counts, early_cut_h1, early_cut_verdict (COLLECTING | QUALIFIES | FAILS).
"""
import argparse
import math
import os
import pathlib
import random
import sqlite3
import statistics
import sys
import zlib

LIVE_SPREAD = 0.06        # the engine's two-sided-book width limit
FEE_RATE = 0.07           # Kalshi taking fee: FEE_RATE * p * (1 - p) per contract
EDGE = 0.02               # the model must say the pick is worth this much LESS than the net bid before the replay cuts
MIN_N = 20                # would-cut rows (one per game and pick) before any verdict other than COLLECTING
TRAIN_MIN, HOLD_MIN, T_BAR = 10, 3, 2.0
HOLDOUT = 0.30
BOOT_N, BOOT_PCT = 1000, 0.05


def fee(p):
    return FEE_RATE * p * (1 - p)


def load(db_path):
    """(shadow rows, knob_shadow rows) as dicts. A missing table is an empty list; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        ecs, knobs = [], []
        if "early_cut_shadow" in have:
            ecs = [dict(r) for r in con.execute("select * from early_cut_shadow order by ts")]
        if "knob_shadow" in have:
            cols = {r[1] for r in con.execute("pragma table_info(knob_shadow)")}
            want = [c for c in ("ts", "league", "knob", "status", "share", "hold", "hold_n", "band") if c in cols]
            if "knob" in want and "status" in want:
                knobs = [dict(r) for r in con.execute(
                    "select " + ",".join(want) + " from knob_shadow where knob in ('sl_prog','sl_drop') order by ts")]
        return ecs, knobs
    finally:
        con.close()


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def low_end(xs, seed, n=BOOT_N):
    """5th percentile of a seeded bootstrap of the mean (deterministic); -inf with fewer than 2 values."""
    xs = [x for x in xs if math.isfinite(x)]
    if len(xs) < 2:
        return -math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    k = len(xs)
    means = sorted(sum(rng.choices(xs, k=k)) / k for _ in range(n))
    return means[int(BOOT_PCT * (n - 1))]


def replay(rows, edge=EDGE):
    """Pure. Returns (counts, cands): counts of what was and was not replayable, cands = [(ts, gain, league)] for the would-cut rows,
    one per game and pick. gain = cut value - hold value per contract of payout."""
    c = {"rows": len(rows), "unscored": 0, "no_model": 0, "no_book": 0, "thin_book": 0, "scored": 0, "would_cut": 0, "games": 0}
    seen, cands = set(), []
    for r in rows:
        if r.get("leg_out") not in (0, 1):
            c["unscored"] += 1
            continue
        mq, bid, ask = r.get("mq"), r.get("bid"), r.get("ask")
        if not _num(mq):
            c["no_model"] += 1
            continue
        if not (_num(bid) and _num(ask)):
            c["no_book"] += 1
            continue
        if ask - bid > LIVE_SPREAD + 1e-9 or ask < bid or not (0 < bid < 1):
            c["thin_book"] += 1
            continue
        c["scored"] += 1
        cut = bid - fee(bid)
        if not mq <= cut - edge + 1e-12:
            continue                                 # the state says hold: the replay holds
        k = (r.get("game") or r.get("ticker"), r.get("side") or "yes")
        if k in seen:
            continue
        seen.add(k)
        cands.append((r.get("ts") or 0.0, cut - r["leg_out"], r.get("league") or "?"))
    c["would_cut"] = len(cands)
    c["games"] = len({k[0] for k in seen})
    return c, cands


def gate(cands, min_n=MIN_N, boot_n=BOOT_N):
    """Pure. The shared evidence gate on [(ts, gain, league)]. Returns a dict with the numbers (cents/fractions) and `verdict`."""
    xs = sorted(cands, key=lambda x: x[0])
    n = len(xs)
    cut = min(int(n * (1 - HOLDOUT)), max(n - 1, 0)) if n else 0
    train, hold = [g for _, g, _ in xs[:cut]], [g for _, g, _ in xs[cut:]]
    out = {"n": n, "train_n": len(train), "hold_n": len(hold),
           "beat_frac": (sum(1 for _, g, _ in xs if g > 0) / n) if n else None,
           "mean": (sum(g for _, g, _ in xs) / n) if n else None,
           "train_mean": (sum(train) / len(train)) if train else None,
           "hold_mean": (sum(hold) / len(hold)) if hold else None,
           "t": None, "boot_low": None}
    if len(train) >= 2:
        sd = statistics.stdev(train)
        m = sum(train) / len(train)
        out["t"] = (m / (sd / math.sqrt(len(train)))) if sd > 0 else (math.inf if m > 0 else -math.inf if m < 0 else 0.0)
    if n >= 2:
        out["boot_low"] = low_end([g for _, g, _ in xs], "early-cut-all", boot_n)
    if n < min_n or len(hold) < HOLD_MIN or len(train) < TRAIN_MIN:
        out["verdict"] = "COLLECTING"
        return out
    checks = (out["train_mean"] > 0, out["t"] is not None and out["t"] >= T_BAR, out["hold_mean"] > 0,
              out["boot_low"] is not None and out["boot_low"] > 0)
    out["verdict"] = "QUALIFIES" if all(checks) else "FAILS"
    return out


def knob_summary(knobs):
    """Pure. Counts of the self-tuner's 'would have loosened' rows for sl_prog / sl_drop and what their own logged replay said."""
    out = {}
    for name in ("sl_prog", "sl_drop"):
        mine = [r for r in knobs if r.get("knob") == name and r.get("status") == "would have loosened"]
        pos = [r for r in mine if _num(r.get("share")) and r["share"] > 0 and _num(r.get("hold")) and r["hold"] > 0]
        shares = [r["share"] for r in mine if _num(r.get("share"))]
        out[name] = {"rows": len(mine), "leagues": len({r.get("league") for r in mine}),
                     "positive": len(pos), "median_share": statistics.median(shares) if shares else None,
                     "latest": max((r.get("ts") or 0 for r in mine), default=None)}
    return out


def cents(v):
    return "n/a" if v is None or not math.isfinite(v) else "%+.1f" % (100 * v)


def pct(v):
    return "n/a" if v is None else "%.1f%%" % (100 * v)


def _rv(v):
    return "na" if v is None or not math.isfinite(v) else "%.4f" % v


def render(rows, knobs, edge=EDGE, min_n=MIN_N, boot_n=BOOT_N):
    c, cands = replay(rows, edge)
    g = gate(cands, min_n, boot_n)
    ks = knob_summary(knobs)
    L = ["== early cut vs holding (record-only; cents per contract of payout, after fees) ==",
         "  shadow rows: %d (unsettled or not scored yet: %d, no model chance: %d, no two-sided book: %d, book wider than %d cents: %d)"
         % (c["rows"], c["unscored"], c["no_model"], c["no_book"], round(100 * LIVE_SPREAD), c["thin_book"]),
         "  replayable: %d, the state-aware rule would have cut %d (%d games)" % (c["scored"], c["would_cut"], c["games"])]
    if g["n"]:
        L.append("  cutting early vs holding: %s cents per contract on average, cutting won %s of the time, bootstrap low end %s cents"
                 % (cents(g["mean"]), pct(g["beat_frac"]), cents(g["boot_low"])))
        L.append("    oldest 70%% (%d): %s cents, t %s;   newest 30%% (%d): %s cents"
                 % (g["train_n"], cents(g["train_mean"]), "n/a" if g["t"] is None else ("%.2f" % g["t"] if math.isfinite(g["t"]) else "inf"),
                    g["hold_n"], cents(g["hold_mean"])))
        by = {}
        for _, gain, lg in cands:
            by.setdefault(lg, []).append(gain)
        for lg in sorted(by):
            v = by[lg]
            L.append("    %s: %d would-cut, %s cents on average" % (lg, len(v), cents(sum(v) / len(v))))
    else:
        L.append("  no would-cut rows with a result yet")
    L.append("  verdict: %s (needs %d would-cut rows, 10+ in the oldest 70%%, 3+ in the newest 30%%, both gaining, t >= 2, bootstrap low end > 0)"
             % (g["verdict"], min_n))
    L.append("== the self-tuner's own 'would have loosened' rows (locked behind #265; never applied) ==")
    for name, k in ks.items():
        L.append("  %s: %d rows in %d leagues; %d had a positive logged gain and holdout; median gain share %s"
                 % (name, k["rows"], k["leagues"], k["positive"], pct(k["median_share"])))
    L.append("RESULT early_cut_counts rows=%d unscored=%d no_model=%d no_book=%d thin_book=%d scored=%d would_cut=%d games=%d "
             "knob_loosen_sl_prog=%d knob_loosen_sl_drop=%d knob_pos_sl_prog=%d knob_pos_sl_drop=%d"
             % (c["rows"], c["unscored"], c["no_model"], c["no_book"], c["thin_book"], c["scored"], c["would_cut"], c["games"],
                ks["sl_prog"]["rows"], ks["sl_drop"]["rows"], ks["sl_prog"]["positive"], ks["sl_drop"]["positive"]))
    L.append("RESULT early_cut_h1 n=%d beat_hold_frac=%s mean_cents=%s boot_low_cents=%s train_cents=%s hold_cents=%s"
             % (g["n"], _rv(g["beat_frac"]), _rv(None if g["mean"] is None else 100 * g["mean"]),
                _rv(None if g["boot_low"] is None else 100 * g["boot_low"]),
                _rv(None if g["train_mean"] is None else 100 * g["train_mean"]),
                _rv(None if g["hold_mean"] is None else 100 * g["hold_mean"])))
    L.append("RESULT early_cut_verdict %s" % g["verdict"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--edge", type=float, default=EDGE)
    ap.add_argument("--min-n", type=int, default=MIN_N)
    ap.add_argument("--boot", type=int, default=BOOT_N)
    a = ap.parse_args(argv)
    try:
        rows, knobs = load(a.db)
    except sqlite3.Error as e:
        print("could not read the history file (read-only): %s" % e)
        return 1
    print(render(rows, knobs, a.edge, max(1, a.min_n), max(100, a.boot)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
