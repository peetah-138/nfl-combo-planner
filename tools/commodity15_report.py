#!/usr/bin/env python3
"""Read-only report on the 15-minute commodity up/down log (MEASURE ONLY: it places nothing and nothing acts on it).

    python3 tools/commodity15_report.py --db ~/combowatch/combo_history.db [--db backfill.db] [--boot 1000] [--full]

Opens each history file read-only (`mode=ro`), makes no network request, prints counts, cents per contract and percentages
only (no account amounts, no balances, no dollar figures). Every data line starts with `RESULT` so it can be pasted back.

The question (Pete's idea): in a 15-minute commodity window (gold, silver, WTI, Brent, natural gas, copper, platinum, palladium,
coffee ...), does the UP side or the DOWN side drift to about 20 cents mid-window, and would a buy there with a resting sell a few
cents higher collect more than the fee and the spread cost, without holding to the end? And is a 20 cent side fairly priced,
i.e. does it win about 20% of the time?

How a simulated trade is made (conservative; no look-ahead):
  * ENTRY: in minutes 4 to 11 of the window (seconds-into-window in [240, 720)), the FIRST snapshot where a side's ASK is at or
    below the threshold (15, 20, 25 or 30 cents) and at least FLOOR (5 cents: below that the side is already decided, not drifting).
    The decision uses only that snapshot and earlier ones. Buy one contract at that ask (a taker: pays the spread and the fee).
    "ANY" = whichever side qualifies first (one trade per window); "YES" (up) and "NO" (down) are the single-side versions.
  * EXIT, resting sell +N cents (N = 3, 5, 8, 10, 15) at entry ask + N: it fills only if a LATER snapshot's bid for that side is
    at or above the target (a bid that high means a buyer would have taken a resting sell at the target). The same snapshot as the
    entry never counts. A target above 99 cents cannot fill. A missed fill is held to settlement ("count missed fills as holds").
  * HOLD: no sell, paid 1 if the side wins at settlement, else 0.
  * FEE: Kalshi's taker fee 0.07 x P x (1 - P) per contract (smooth; the real fee rounds up per order, so small real orders pay a
    little more) on the ENTRY. A resting sell is a maker order and pays no fee on these series (fee type "quadratic"); the column
    `net_if_exit_fee_c` charges the same taker fee on the exit too, as a worst case. Settlement pays no fee.
Averages are per CONTRACT over all entries (fills and holds together). The bootstrap resamples whole Eastern-time calendar DAYS
(every commodity moves with the same day's news, so the days are the independent units), 5th to 95th percentile. `train` is the
first 70% of days, `hold` (holdout) the last 30%.
Only the PRIMARY cell (pooled, ANY side, 20 cents, sell +5; change with --primary) gets a verdict; every other line is
EXPLORATORY (the grid has many cells: a best cell picked after looking is not evidence):
  COLLECTING    fewer than --min-days settled days
  PROVE         bootstrap low end above 0 AND the holdout mean above 0
  KILL          bootstrap high end below 0
  INCONCLUSIVE  anything else
Sources: the live recorder (`c15_snap`, `c15_result`, every ~15 s) and/or `tools/commodity15_backfill.py`'s one-minute candle
paths (coarser: minute-closing prices only, so fills inside a minute are missed). Do not mix the two in one run unless you mean to.
"""
import argparse
import math
import os
import random
import sqlite3
import sys
import zlib
from datetime import datetime, timedelta, timezone

FEE = 0.07                      # Kalshi taker fee coefficient: FEE * P * (1 - P) per contract
THRS = (0.15, 0.20, 0.25, 0.30)
EXITS = (3, 5, 8, 10, 15, None)  # cents above the entry ask for the resting sell; None = hold to settlement
ENTRY_LO, ENTRY_HI = 240.0, 720.0   # entry window: minutes 4 to 11 of the 15 (seconds into the window)
FLOOR = 0.05                    # a side asking less than this is decided, not drifting: no entry
MAX_TARGET = 0.99
MIN_DAYS = 30
PRIMARY = (0.20, 5)
TRAIN_SHARE = 0.7
SIDES = ("ANY", "YES", "NO")
TOL = 1e-9

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:                                  # no tz database: a fixed offset still groups hours into days
    ET = timezone(timedelta(hours=-5))


def fee(p):
    return FEE * p * (1.0 - p)


def day_key(close_ts, ticker=""):
    try:
        return datetime.fromtimestamp(float(close_ts), ET).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return str(ticker)[:20]


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def load(db_paths):
    """{ticker: window} for SETTLED windows (result 0/1) with their snapshots in time order, plus counts of what was skipped.
    A window: {series, close_ts, result, snaps: [(tin, yes_bid, yes_ask, no_bid, no_ask, last, vol)]}. Missing tables = empty."""
    wins, skipped = {}, {"unsettled": 0, "void": 0}
    for p in db_paths:
        con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(p)) + "?mode=ro", uri=True)
        try:
            try:
                res = {r[0]: r[1:] for r in con.execute("select ticker, series, close_ts, result from c15_result")}
                cur = con.execute("select ticker, series, ts, open_ts, close_ts, yes_bid, yes_ask, no_bid, no_ask, last, vol, tin "
                                  "from c15_snap order by ticker, ts, id")
            except sqlite3.OperationalError:
                continue
            seen = set()
            for tk, series, ts, ots, cts, yb, ya, nb, na, last, vol, tin in cur:
                seen.add(tk)
                r = res.get(tk)
                if r is None or r[2] not in (0, 1):
                    continue
                if tk in wins and wins[tk].get("src") != p:
                    continue                                   # the same window in two files: keep the first file's
                t = _f(tin)
                if t is None and _f(ts) is not None and _f(ots) is not None:
                    t = ts - ots
                if t is None:
                    continue
                w = wins.setdefault(tk, {"series": r[0] or series, "close_ts": r[1] or cts, "result": r[2], "snaps": [], "src": p})
                w["snaps"].append((t, _f(yb), _f(ya), _f(nb), _f(na), _f(last), _f(vol)))
            skipped["void"] += sum(1 for r in res.values() if r[2] == -1)
            skipped["unsettled"] += len(seen - set(res))
        finally:
            con.close()
    for w in wins.values():
        w["snaps"].sort(key=lambda s: s[0])
    return wins, skipped


def side_px(snap, side):
    """(bid, ask) of `side` ("YES" or "NO") in a snapshot; a missing NO price is derived from the YES book (no_ask = 1 - yes_bid)."""
    _, yb, ya, nb, na = snap[:5]
    if side == "YES":
        return yb, ya
    bid = nb if nb is not None else (None if ya is None else 1.0 - ya)
    ask = na if na is not None else (None if yb is None else 1.0 - yb)
    return bid, ask


def find_entry(snaps, thr, side, floor=FLOOR, lo=ENTRY_LO, hi=ENTRY_HI):
    """(index, side, ask) of the first snapshot in [lo, hi) seconds where a side's ask is in [floor, thr]; None when none.
    Uses only the snapshot itself (never a later one). With side ANY and both sides qualifying, the cheaper ask."""
    for i, s in enumerate(snaps):
        if s[0] < lo:
            continue
        if s[0] >= hi:
            break
        best = None
        for sd in (("YES", "NO") if side == "ANY" else (side,)):
            ask = side_px(s, sd)[1]
            if ask is not None and floor - TOL <= ask <= thr + TOL and (best is None or ask < best[2]):
                best = (i, sd, ask)
        if best:
            return best
    return None


def simulate(win, thr, side, exit_c, floor=FLOOR, lo=ENTRY_LO, hi=ENTRY_HI):
    """One simulated trade on a settled window or None when no entry. Returns dict(side, ask, bid, filled, won, net, net_xfee)."""
    snaps = win["snaps"]
    e = find_entry(snaps, thr, side, floor, lo, hi)
    if e is None:
        return None
    i, sd, ask = e
    bid0 = side_px(snaps[i], sd)[0]
    wins = (win["result"] == 1) == (sd == "YES")
    cost = ask + fee(ask)
    hold = (1.0 if wins else 0.0) - cost
    out = {"side": sd, "ask": ask, "spread": None if bid0 is None else ask - bid0, "filled": False, "won": wins,
           "net": hold, "net_xfee": hold, "hold": hold}
    if exit_c is None:
        return out
    target = round(ask + exit_c / 100.0, 4)
    if target > MAX_TARGET + TOL:
        return out                                            # a sell that high cannot fill: held to settlement
    for s in snaps[i + 1:]:                                   # later snapshots only
        b = side_px(s, sd)[0]
        if b is not None and b >= target - TOL:
            out.update(filled=True, net=target - cost, net_xfee=target - cost - fee(target))
            return out
    return out


def cluster_bootstrap(clusters, boot=1000, seed="c15"):
    """(mean, low 5th pct, high 95th pct) of the pooled per-contract mean, resampling whole days. Deterministic."""
    cl = [c for c in clusters.values() if c]
    n = sum(len(c) for c in cl)
    if not cl or not n:
        return None
    mean = sum(sum(c) for c in cl) / n
    if len(cl) < 2:
        return mean, -math.inf, math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    sums = [(sum(c), len(c)) for c in cl]
    means = []
    for _ in range(boot):
        pick = rng.choices(sums, k=len(sums))
        k = sum(m for _, m in pick)
        if k:
            means.append(sum(s for s, _ in pick) / k)
    if not means:
        return mean, -math.inf, math.inf
    means.sort()
    return mean, means[int(0.05 * (len(means) - 1))], means[int(0.95 * (len(means) - 1))]


def split_days(wins):
    """(train_days, holdout_days): the first 70% of the settled calendar days and the rest. Fewer than 4 days: no holdout."""
    days = sorted({day_key(w["close_ts"], t) for t, w in wins.items()})
    if len(days) < 4:
        return set(days), set()
    cut = max(1, int(len(days) * TRAIN_SHARE))
    return set(days[:cut]), set(days[cut:])


def cell(wins, series, thr, side, exit_c, boot, floor=FLOOR):
    """Aggregate one grid cell. series None = pooled. Returns a dict or None when there were no entries."""
    byday, rows = {}, []
    for t, w in wins.items():
        if series is not None and w["series"] != series:
            continue
        r = simulate(w, thr, side, exit_c, floor)
        if r is None:
            continue
        d = day_key(w["close_ts"], t)
        r["day"] = d
        rows.append(r)
        byday.setdefault(d, []).append(r["net"])
    if not rows:
        return None
    train, hold = split_days(wins)
    n = len(rows)
    b = cluster_bootstrap(byday, boot, f"{series}|{thr}|{side}|{exit_c}")
    tr = [r["net"] for r in rows if r["day"] in train]
    ho = [r["net"] for r in rows if r["day"] in hold]
    sp = [r["spread"] for r in rows if r["spread"] is not None]
    return {"n": n, "days": len(byday), "fill": sum(r["filled"] for r in rows) / n,
            "win": sum(1 for r in rows if r["net"] > 0) / n, "settle_win": sum(r["won"] for r in rows) / n,
            "net": b[0], "low": b[1], "high": b[2], "xfee": sum(r["net_xfee"] for r in rows) / n,
            "train": (sum(tr) / len(tr)) if tr else None, "n_train": len(tr),
            "holdout": (sum(ho) / len(ho)) if ho else None, "n_hold": len(ho),
            "ask": sum(r["ask"] for r in rows) / n, "spread": (sum(sp) / len(sp)) if sp else None,
            "flat": sum((1.0 if r["won"] else 0.0) - thr - fee(thr) for r in rows) / n, "byday": byday}


def verdict(c, min_days=MIN_DAYS):
    if c is None or c["days"] < min_days:
        return "COLLECTING"
    if c["low"] > 0 and (c["holdout"] or 0) > 0:
        return "PROVE"
    if c["high"] < 0:
        return "KILL"
    return "INCONCLUSIVE"


def _c(x):
    if x is None:
        return "n/a"
    if x == math.inf:
        return "inf"
    if x == -math.inf:
        return "-inf"
    return f"{x * 100:.2f}"


def _p(x):
    return "n/a" if x is None else f"{x * 100:.1f}"


def ex_name(e):
    return "hold" if e is None else f"sell+{e}"


def strat_line(scope, thr, side, e, c, tag="EXPLORATORY"):
    if c is None:
        return f"RESULT strat scope={scope} side={side} thr={thr * 100:.0f} exit={ex_name(e)} n=0 verdict={tag if tag != 'EXPLORATORY' else 'NO_ENTRIES'}"
    return (f"RESULT strat scope={scope} side={side} thr={thr * 100:.0f} exit={ex_name(e)} n={c['n']} days={c['days']} "
            f"fill_pct={_p(c['fill'])} win_pct={_p(c['win'])} net_cents={_c(c['net'])} low_cents={_c(c['low'])} "
            f"high_cents={_c(c['high'])} net_if_exit_fee_c={_c(c['xfee'])} train_c={_c(c['train'])} holdout_c={_c(c['holdout'])} "
            f"n_train={c['n_train']} n_hold={c['n_hold']} entry_ask_c={_c(c['ask'])} entry_spread_c={_c(c['spread'])} verdict={tag}")


def counts(wins, skipped):
    out = {}
    for t, w in wins.items():
        s = out.setdefault(w["series"], {"windows": 0, "snaps": 0, "yes": 0, "days": set()})
        s["windows"] += 1
        s["snaps"] += len(w["snaps"])
        s["yes"] += 1 if w["result"] == 1 else 0
        s["days"].add(day_key(w["close_ts"], t))
    return out


def path_lines(wins, series):
    """Per minute of the window: snapshots, mean YES mid, mean spread, mean cheaper-side ask, share of snapshots with a side at 20c or less."""
    by = {}
    for w in wins.values():
        if w["series"] != series:
            continue
        for s in w["snaps"]:
            m = min(14, max(0, int(s[0] // 60)))
            by.setdefault(m, []).append(s)
    out = []
    for m in sorted(by):
        sn = by[m]
        mids = [(s[1] + s[2]) / 2 for s in sn if s[1] is not None and s[2] is not None]
        sps = [s[2] - s[1] for s in sn if s[1] is not None and s[2] is not None]
        ch = [min(a for a in (side_px(s, "YES")[1], side_px(s, "NO")[1]) if a is not None)
              for s in sn if side_px(s, "YES")[1] is not None or side_px(s, "NO")[1] is not None]
        avg = lambda v: (sum(v) / len(v)) if v else None
        out.append(f"RESULT path series={series} minute={m} n={len(sn)} yes_mid_c={_c(avg(mids))} spread_c={_c(avg(sps))} "
                   f"cheap_ask_c={_c(avg(ch))} cheap_le20_pct={_p((sum(1 for a in ch if a <= 0.20 + TOL) / len(ch)) if ch else None)}")
    return out


def touch_line(wins, series, thr):
    """How many windows had a side's ask at or below `thr` (and at least FLOOR) at some snapshot in minutes 4 to 11."""
    seen = yes = no = any_ = 0
    for w in wins.values():
        if series is not None and w["series"] != series:
            continue
        inr = [s for s in w["snaps"] if ENTRY_LO <= s[0] < ENTRY_HI]
        if not inr:
            continue
        seen += 1
        ty = any(FLOOR - TOL <= (side_px(s, "YES")[1] or 9) <= thr + TOL for s in inr)
        tn = any(FLOOR - TOL <= (side_px(s, "NO")[1] or 9) <= thr + TOL for s in inr)
        yes += ty
        no += tn
        any_ += ty or tn
    pc = lambda k: _p(k / seen) if seen else "n/a"
    return (f"RESULT touch scope={series or 'POOLED'} thr={thr * 100:.0f} windows={seen} up_pct={pc(yes)} down_pct={pc(no)} "
            f"either_pct={pc(any_)} minutes=4-11")


def calib_line(wins, series, thr, boot):
    c = cell(wins, series, thr, "ANY", None, boot)
    base = [w for w in wins.values() if series is None or w["series"] == series]
    br = (sum(1 for w in base if w["result"] == 1) / len(base)) if base else None
    if c is None:
        return f"RESULT calib scope={series or 'POOLED'} thr={thr * 100:.0f} entries=0 base_rate_up_pct={_p(br)}"
    gap = c["settle_win"] - c["ask"]
    return (f"RESULT calib scope={series or 'POOLED'} thr={thr * 100:.0f} entries={c['n']} mean_entry_ask_c={_c(c['ask'])} "
            f"settle_win_pct={_p(c['settle_win'])} gap_cents={_c(gap)} naive_flat_net_c={_c(c['flat'])} hold_net_c={_c(c['net'])} "
            f"low_cents={_c(c['low'])} high_cents={_c(c['high'])} base_rate_up_pct={_p(br)}")


def report(wins, skipped, boot=1000, full=False, primary=PRIMARY, min_days=MIN_DAYS, show_path=True):
    L = ["Commodity 15-minute window log (MEASURE ONLY: nothing here places or changes anything). Cents per contract after the entry fee;",
         "entry = first snapshot in minutes 4-11 with a side's ask at or below the threshold; sells fill only on a later snapshot's bid."]
    cnt = counts(wins, skipped)
    train, hold = split_days(wins)
    alld = {d for c in cnt.values() for d in c["days"]}
    L.append(f"RESULT days settled_days={len(alld)} train_days={len(train)} holdout_days={len(hold)} unsettled_windows={skipped['unsettled']} "
             f"void_windows={skipped['void']}")
    if not wins:
        L.append("No settled windows yet.")
        return "\n".join(L)
    names = sorted(cnt)
    for s in names:
        c = cnt[s]
        L.append(f"RESULT count series={s} windows={c['windows']} days={len(c['days'])} snaps={c['snaps']} "
                 f"snaps_per_window={c['snaps'] / c['windows']:.1f} base_rate_up_pct={_p(c['yes'] / c['windows'])}")
    if show_path:
        for s in names:
            L += path_lines(wins, s)
    for s in [None] + names:
        for thr in THRS:
            L.append(touch_line(wins, s, thr))
    for s in [None] + names:
        for thr in (THRS if s is None or full else (PRIMARY[0],)):
            L.append(calib_line(wins, s, thr, boot))
    pthr, pex = primary
    grid = []                                   # every cell printed, for the exploratory best-cell note
    for thr in THRS:
        for e in EXITS:
            c = cell(wins, None, thr, "ANY", e, boot)
            tag = verdict(c, min_days) if (thr, e) == (pthr, pex) else "EXPLORATORY"
            L.append(strat_line("POOLED", thr, "ANY", e, c, tag))
    for side in ("YES", "NO"):
        for e in EXITS:
            L.append(strat_line("POOLED", pthr, side, e, cell(wins, None, pthr, side, e, boot)))
    ranks = []
    for s in names:
        for thr in (THRS if full else (pthr,)):
            for e in EXITS:
                c = cell(wins, s, thr, "ANY", e, boot)
                L.append(strat_line(s, thr, "ANY", e, c))
                if c:
                    grid.append((s, thr, e, c))
                    if (thr, e) == (pthr, pex):
                        ranks.append((s, c))
        if full:
            for side in ("YES", "NO"):
                for e in EXITS:
                    L.append(strat_line(s, pthr, side, e, cell(wins, s, pthr, side, e, boot)))
    pc = cell(wins, None, pthr, "ANY", pex, boot)
    if pc:
        for d in sorted(pc["byday"]):
            v = pc["byday"][d]
            L.append(f"RESULT day day={d} thr={pthr * 100:.0f} exit={ex_name(pex)} n={len(v)} net_cents={_c(sum(v) / len(v))}")
    L.append(f"RANK primary thr={pthr * 100:.0f} side=ANY exit={ex_name(pex)} (series ordered by net cents; EXPLORATORY, one line each)")
    for i, (s, c) in enumerate(sorted(ranks, key=lambda x: -x[1]["net"]), 1):
        L.append(f"RANK {i} series={s} n={c['n']} days={c['days']} fill_pct={_p(c['fill'])} net_cents={_c(c['net'])} "
                 f"low_cents={_c(c['low'])} high_cents={_c(c['high'])} holdout_c={_c(c['holdout'])}")
    best = sorted((g for g in grid if g[3]["n"] >= 20), key=lambda g: -g[3]["net"])[:3]
    for s, thr, e, c in best:
        L.append(f"RANK best_cell_exploratory series={s} thr={thr * 100:.0f} exit={ex_name(e)} n={c['n']} net_cents={_c(c['net'])} "
                 f"low_cents={_c(c['low'])} (best of {len(grid)} cells chosen AFTER looking: not evidence)")
    L.append(f"RESULT verdict primary=POOLED/ANY/thr{pthr * 100:.0f}/{ex_name(pex)} days={0 if pc is None else pc['days']} "
             f"net_cents={_c(None if pc is None else pc['net'])} low_cents={_c(None if pc is None else pc['low'])} "
             f"high_cents={_c(None if pc is None else pc['high'])} holdout_c={_c(None if pc is None else pc['holdout'])} verdict={verdict(pc, min_days)}")
    L.append("Reading: positive net_cents with the low end above 0 AND a positive holdout, over at least --min-days days, is the only thing that "
             "counts. calib gap_cents = how often the side wins minus what it cost: near 0 means 20 cents is fairly priced.")
    L.append("Fee note: smooth 0.07*P*(1-P) on the entry; Kalshi rounds up per order, so a real small order pays a little more. Measure only: "
             "any live use needs the shared evidence gate and an Opus review.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", action="append", default=[], help="history file (repeatable); default ~/combowatch/combo_history.db")
    ap.add_argument("--boot", type=int, default=1000, help="bootstrap resamples")
    ap.add_argument("--full", action="store_true", help="print every series x threshold x side cell")
    ap.add_argument("--no-path", action="store_true", help="skip the per-minute price path lines")
    ap.add_argument("--min-days", type=int, default=MIN_DAYS)
    ap.add_argument("--primary", default="20,5", help="threshold cents and sell cents of the one verdict cell, e.g. 20,5 (sell 0 = hold)")
    a = ap.parse_args(argv)
    try:
        t, e = a.primary.split(",")
        primary = (int(t) / 100.0, None if int(e) == 0 else int(e))
        if primary[0] not in THRS or primary[1] not in EXITS:
            raise ValueError
    except ValueError:
        print("--primary must be like 20,5 (threshold 15/20/25/30, sell 3/5/8/10/15 or 0 for hold)")
        return 2
    try:
        wins, skipped = load(a.db or [os.path.expanduser("~/combowatch/combo_history.db")])
    except sqlite3.Error as err:
        print(f"cannot read the log: {type(err).__name__}")
        return 1
    print(report(wins, skipped, max(100, a.boot), a.full, primary, a.min_days, not a.no_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
