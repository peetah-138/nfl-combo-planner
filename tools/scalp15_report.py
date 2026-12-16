#!/usr/bin/env python3
"""Read-only SCALP report on the 15-minute commodity markets (MEASURE ONLY: it places nothing and nothing acts on it).

    python3 tools/scalp15_report.py --db ~/combowatch/combo_history.db [--db scalp.db] [--series KXGOLD15M|all]
                                    [--src auto|live|candle] [--contracts 10] [--exit stop|settle] [--boot 500]

Opens each history file read-only (`mode=ro`), makes no network request, prints cents per contract and counts only (no account data).
Every data line starts with `RESULT`.

THE QUESTION (Pete): buy a 15-minute contract at some PRICE LEVEL and immediately rest a limit SELL k cents higher; does the sell fill
often enough that, after the fee, the spread and the cases where it never fills, the round trip nets a few cents? Which price levels
(1-99c), which sell offsets k (1-20c) and which stop/time exits, if any, do that consistently? The level is NOT hard-coded: every level 1-99 and every k is searched.

STATE, NOT CLOCK. An entry is the FIRST time (per window and side) the side's price reaches a 1c level, never a time of day.
Entries in the first 4 minutes of the window are excluded from the search (the early-window clock entry that never pays) and are
printed only as a labelled CONTROL. Entries need at least 2 minutes left; every position is closed by the 1-minute-left tick.
Both sides are searched (YES = up at its price, NO = down at 1 - YES: a NO level 30c is the mirror of YES 70c).

TWO ENTRY MODES
  TAKER  buy at the ask when the level is first reached; rest a sell at ask + k.
  MAKER  rest a buy AT THE BID when the bid first reaches the level (no spread paid; may never fill; cancelled with 3 minutes left),
         then rest a sell at bid + k once the buy fills.
HONEST FILL MODEL (queue position is unknown, so two models are always reported)
  optimistic    a resting order fills if the market TOUCHED it (a later tick's bid >= sell target / ask <= buy price). On one-minute
                candles the tick's HIGH bid / LOW ask inside the minute is used; on the live recorder only the sampled bid/ask.
  conservative  the market must trade THROUGH it by 1 cent (bid >= target + 1c; ask <= buy price - 1c). THIS is the model every verdict uses.
  A fill is only ever from a LATER tick than the entry (never the entry tick). A sell fills at its own limit price, not the better price.
  A sell that never fills is closed by its EXIT RULE at the bid of the exit tick (taker fee on that exit): hold (to the 1-minute-left tick),
  stop3/stop5/stop10 (first tick whose bid is that many cents under the entry; a stop on the same tick as a fill wins, the worst case),
  time3m (3 minutes after entry) or stop5+time3m. `--exit settle` instead holds a never-exited hold position to settlement (win 1, lose 0, no exit fee).
FEES (what was assumed): Kalshi quadratic taker fee = ceil(0.07 x N x P x (1-P) x 100) cents per ORDER of N contracts (rounded UP
  to the next cent, so small orders pay more per contract; `--contracts`, default 10). The 15-minute series report fee_type quadratic,
  multiplier 1. A RESTING (maker) order is assumed to pay NO fee on this fee type (as read from the series metadata in docs/claude/per-game-chooser-and-gate.md);
  `--maker-coef 0.0175` charges Kalshi's maker schedule as a sensitivity. The settlement itself pays no fee.

SEARCH AND THE MULTIPLE-TESTING GUARD. The search is (state x mode x k x exit x level) = up to 10 x 2 x 20 x 6 x 99 = 237,600 cells (heavily correlated). A level cell is the level
POOLED with its two neighbours each side (5 levels), so one lucky price does not count. Days are split in time: the first 70% (train)
pick cells (>= 40 trades, mean > 0, positive on >= 60% of days), and the last 30% (test, never used to pick) judge them once.
  CANDIDATE   test n >= 100 trades, test days >= 3, the lower end of the 99% day-cluster bootstrap interval, widened by a Bonferroni
              factor for the number of independent selected bands, is above 0, positive on >= 70% of test days, AND the single
              level at the centre is also positive on test
  NO EDGE     test mean <= 0, or the whole 99% interval is below 0
  COLLECTING  anything else (too few trades or days, or the interval still straddles 0): NOT PROVEN, keep watching
The expected false-positive count is printed: with M testable cells, a train screen lets through about half of a pure-noise set, so
the test stage with the Bonferroni guard is what carries the weight (about 0.5% of one false CANDIDATE overall).
Intervals resample whole Eastern-time DAYS (windows within a day move together); with few days they are WIDE on purpose.
Also printed, as controls and never searched: time remaining, how the price arrived (dip / spike / flat), recent choppiness, and a
volatility profile by level (round trips through each level per window, spread, room for a maker buy).
"""
import argparse
import bisect
import heapq
import math
import operator
import os
import random
import sqlite3
import sys
from array import array
from datetime import datetime, timedelta, timezone

FEE = 0.07
KS = tuple(range(1, 21))    # sell offsets searched: +1c .. +20c (Pete: the 1-6c range was arbitrary)
# exit rules for a position that has NOT filled its resting sell: (stop distance in cents or None, max hold in seconds or None).
# "hold" = ride to the 1-minute-left tick (or settlement with --exit settle). A stop sells at the bid of the tick that breached it.
EXITS = {"hold": (None, None), "stop3": (3, None), "stop5": (5, None), "stop10": (10, None), "time3m": (None, 180.0), "s5+t3m": (5, 180.0)}
EXN = tuple(EXITS)
STOP_LEFT = 60.0            # every position is closed by the last tick with at least this many seconds left
ENTRY_MIN_LEFT = 120.0
ENTRY_MIN_TIN = 240.0       # entries earlier than this are the CONTROL only
BUY_WAIT_LEFT = 180.0       # a resting buy is cancelled when this many seconds are left
POOL = 2                    # a level cell = the level +/- POOL
TRAIN_SHARE = 0.7
MIN_TRAIN_N, MIN_TRAIN_POS = 40, 0.6
MIN_TEST_N, MIN_TEST_DAYS, MIN_TEST_POS = 100, 3, 0.7
TOL = 1e-9
THROUGH = 0.01
# every (fill model, k, exit) simulated per entry. Verdicts use the conservative ("c") model on every exit; the optimistic ("o")
# model is kept for the hold exit only (the touch ceiling).
CMB = [("c", k, ex) for ex in EXN for k in KS] + [("o", k, "hold") for k in KS]
CI = {c: i for i, c in enumerate(CMB)}
NC = len(CMB)
STATES = ("any", "arr:down", "arr:flat", "arr:up", "vol:calm", "vol:choppy", "tl:mid", "tl:late", "sp:tight", "sp:wide")

try:
    from zoneinfo import ZoneInfo
    ET = ZoneInfo("America/New_York")
except Exception:
    ET = timezone(timedelta(hours=-5))


def fee_c(p, n=10, coef=FEE):
    """Fee in cents PER CONTRACT of one order of n contracts at price p: ceil(coef * n * p * (1-p) * 100) cents / n."""
    if p is None or not 0 < p < 1 or n < 1:
        return 0.0
    return math.ceil(coef * n * p * (1.0 - p) * 100.0 - 1e-9) / n


def day_key(ts):
    try:
        return datetime.fromtimestamp(float(ts), ET).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"


def _f(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


# ------------------------------------------------------------------ loading
def load(db_paths, series_filter=None):
    """{(series, src): [window]} for SETTLED windows (result 0/1). window = {ticker, day, close_ts, result, ticks}; a tick is
    (tin, tleft, yes_bid, yes_ask, bid_hi, ask_lo, yes_bid_sz, yes_ask_sz). Missing tables = empty. Live rows have no hi/lo (they take the sample)."""
    out, seen_w = {}, set()
    for p in db_paths:
        con = sqlite3.connect("file:" + os.path.abspath(os.path.expanduser(p)) + "?mode=ro", uri=True)
        try:
            try:
                res = {r[0]: r[1] for r in con.execute("select ticker, result from c15_result")}
                cur = con.execute("select ticker, series, ts, open_ts, close_ts, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, tin, "
                                  "bid_hi, ask_lo, src from c15_tob order by ticker, ts, id")
            except sqlite3.OperationalError:
                continue
            cur_w = {}
            for tk, series, ts, ots, cts, yb, ya, bsz, asz, tin, bh, al, src in cur:
                if res.get(tk) not in (0, 1) or (series_filter and series not in series_filter):
                    continue
                yb, ya = _f(yb), _f(ya)
                if yb is None or ya is None or yb > ya + TOL or yb <= 0 or ya >= 1.0 + TOL:
                    continue
                o, c = _f(ots), _f(cts)
                t = _f(tin)
                if t is None and _f(ts) is not None and o is not None:
                    t = ts - o
                if t is None or o is None or c is None:
                    continue
                src = src or "live"
                if (tk, src) in seen_w and (tk, src) not in cur_w:
                    continue                                   # the same window already read from an earlier file
                bhv, alv = _f(bh), _f(al)
                bhv = yb if bhv is None else max(bhv, yb)
                alv = ya if alv is None else min(alv, ya)
                w = cur_w.get((tk, src))
                if w is None:
                    w = cur_w[(tk, src)] = {"ticker": tk, "series": series, "day": day_key(c), "close_ts": c,
                                           "result": res[tk], "ticks": []}
                w["ticks"].append((t, (c - o) - t, yb, ya, bhv, alv, _f(bsz), _f(asz)))
            for key, w in cur_w.items():
                seen_w.add(key)
                w["ticks"].sort(key=lambda x: x[0])
                out.setdefault((w["series"], key[1]), []).append(w)
        finally:
            con.close()
    return out


def side_view(ticks, side):
    """Ticks seen from `side`: (tin, tleft, bid, ask, bid_hi, ask_lo, bid_sz, ask_sz). NO = the mirror of the YES book."""
    if side == "YES":
        return list(ticks)
    return [(t, l, 1.0 - ya, 1.0 - yb, 1.0 - al, 1.0 - bh, asz, bsz) for t, l, yb, ya, bh, al, bsz, asz in ticks]


# ------------------------------------------------------------------ simulation
def lvl_of(px):
    return int(math.floor(px * 100.0 + 1e-9))


def exit_point(v, p, cost, s, m, hold):
    """Where an UNFILLED position closes: (tick index, kind). Scans ticks after the entry tick p up to the stop tick s; the first tick whose
    bid is at/below cost - m cents is a STOP, else the first tick `hold` seconds after the entry is a TIME exit, else the END (tick s)."""
    for q in range(p + 1, s + 1):
        if m is not None and v[q][2] <= cost - m / 100.0 + TOL:
            return q, "stop"
        if hold is not None and q < s and v[q][0] - v[p][0] >= hold - TOL:
            return q, "time"
    return s, "end"


def cum_hi(v, p, s):
    """Running maximum of the bid high over the ticks AFTER the entry tick (a fill is only ever from a later tick)."""
    out, m = [], -1.0
    for q in range(p + 1, s + 1):
        m = max(m, v[q][4])
        out.append(m)
    return out


def trip(v, p, cost, s, k, extra, m=None, hold=None, n=10, exit_mode="stop", win=None, fin=None, mcoef=0.0, cm=None, ep=None):
    """One round trip from a position bought at `cost` on tick p: rest a sell at cost + k cents. It fills at a LATER tick q in (p, exit] whose bid
    high >= target + extra (extra 0 = touch, 0.01 = traded through). A stop on the same tick wins (worst case). Returns (filled, net cents
    per contract after fees). The sell fills at its own limit price; a resting sell pays `mcoef` (default 0). An unfilled position is
    sold at the exit tick's bid with a taker fee (or, `exit_mode settle`, held to the result: win 1 / 0, no exit fee, only at the END)."""
    if fin is None:
        fin = fee_c(cost, n)
    cm = cum_hi(v, p, s) if cm is None else cm
    qe, kind = exit_point(v, p, cost, s, m, hold) if ep is None else ep
    target = cost + k / 100.0
    if target <= 0.995:
        idx = bisect.bisect_left(cm, target + extra - TOL)
        if idx < len(cm):
            qf = p + 1 + idx
            if qf < qe or (qf == qe and kind != "stop"):
                return 1, k - fin - fee_c(target, n, mcoef)
    if exit_mode == "settle" and kind == "end":
        return 0, (win - cost) * 100.0 - fin
    bid = v[qe][2]
    return 0, (bid - cost) * 100.0 - fin - fee_c(bid, n)


def maker_buy(v, i, w, s, extra):
    """Index of the tick that fills a buy resting AT the bid of tick i: a LATER tick j <= w (cancel time) and < s whose ask low <= bid - extra."""
    b0 = v[i][2]
    for j in range(i + 1, min(w, s - 1) + 1):
        if v[j][5] <= b0 - extra + TOL:
            return j
    return None


def trip_all(v, p, cost, s, n, exit_mode, win, fin, mcoef, mdl_extra, only_hold=False):
    """All (k, exit) results for one position: {(k, exit_name): (filled, net)}."""
    cm = cum_hi(v, p, s)
    res = {}
    for ex, (m, hold) in EXITS.items():
        if only_hold and ex != "hold":
            continue
        ep = exit_point(v, p, cost, s, m, hold)
        for k in KS:
            res[(k, ex)] = trip(v, p, cost, s, k, mdl_extra, m, hold, n, exit_mode, win, fin, mcoef, cm, ep)
    return res


def excursion(v, i, s):
    """Cents moved after a taker entry at v[i]'s ask, over the ticks after it: (max favourable within 2 min, within 5 min, until the stop tick,
    max adverse by the sampled bid until the stop tick). Favourable = best bid HIGH minus the ask (negative if price never got back above it)."""
    ask, t0 = v[i][3], v[i][0]
    f2 = f5 = fe = -1.0
    low = ask
    for q in range(i + 1, s + 1):
        up = v[q][4] - ask
        fe = max(fe, up)
        if v[q][0] - t0 <= 120.0 + TOL:
            f2 = max(f2, up)
        if v[q][0] - t0 <= 300.0 + TOL:
            f5 = max(f5, up)
        low = min(low, v[q][2])
    return (f2 * 100.0, f5 * 100.0, fe * 100.0, (ask - low) * 100.0)


def build_events(w, n=10, exit_mode="stop", mcoef=0.0):
    """Events of one window: for each side and each level FIRST reached (by the ask for TAKER, by the bid for MAKER), the state at that moment
    (state uses only ticks up to the entry) and the simulated result for every (model, k, exit) combination in CMB. e['net'][i] / e['sf'][i] /
    e['bf'][i] = net cents, sell filled, buy filled for combination CMB[i]."""
    evs = []
    for side in ("YES", "NO"):
        v = side_view(w["ticks"], side)
        win = 1 if (w["result"] == 1) == (side == "YES") else 0
        s = max((i for i, x in enumerate(v) if x[1] >= STOP_LEFT), default=None)
        wb = max((i for i, x in enumerate(v) if x[1] >= BUY_WAIT_LEFT), default=None)
        if s is None or wb is None:
            continue
        seen_t, seen_m = set(), set()
        for i in range(len(v) - 1):
            tin, tl, bid, ask = v[i][:4]
            if i >= s or tl < ENTRY_MIN_LEFT:
                break
            la, lb = lvl_of(ask), lvl_of(bid)
            want_t = 1 <= la <= 99 and la not in seen_t
            want_m = 1 <= lb <= 99 and lb not in seen_m
            if not (want_t or want_m):
                continue
            j0 = None
            for q in range(i, -1, -1):
                if v[q][0] <= tin - 120.0:
                    j0 = q
                    break
            d = None if j0 is None else ask - v[j0][3]
            arr = "na" if d is None else ("down" if d <= -0.02 else ("up" if d >= 0.02 else "flat"))
            mids = [(x[2] + x[3]) / 2.0 for x in v[:i + 1] if x[0] >= tin - 300.0]
            vol = "na" if len(mids) < 2 else ("choppy" if max(mids) - min(mids) >= 0.06 else "calm")
            base = {"day": w["day"], "side": side, "early": tin < ENTRY_MIN_TIN, "tleft": tl, "arr": arr, "vol": vol,
                    "spread": (ask - bid) * 100.0}
            if want_t:
                seen_t.add(la)
                e = dict(base, mode="T", lvl=la, net=array("d", [0.0]) * NC, sf=bytearray(NC), bf=bytearray([1]) * NC,
                         mfe=excursion(v, i, s))
                fin = fee_c(ask, n)
                for mdl, extra, only in (("c", THROUGH, False), ("o", 0.0, True)):
                    for (k, ex), (f, net) in trip_all(v, i, ask, s, n, exit_mode, win, fin, mcoef, extra, only).items():
                        c = CI.get((mdl, k, ex))
                        if c is not None:
                            e["net"][c], e["sf"][c] = net, f
                evs.append(e)
            if want_m:
                seen_m.add(lb)
                e = dict(base, mode="M", lvl=lb, net=array("d", [0.0]) * NC, sf=bytearray(NC), bf=bytearray(NC), mfe=None)
                for mdl, extra, only in (("c", THROUGH, False), ("o", 0.0, True)):
                    j = maker_buy(v, i, wb, s, extra)
                    if j is None:
                        continue
                    fin = fee_c(bid, n, mcoef)
                    for (k, ex), (f, net) in trip_all(v, j, bid, s, n, exit_mode, win, fin, mcoef, extra, only).items():
                        c = CI.get((mdl, k, ex))
                        if c is not None:
                            e["net"][c], e["sf"][c], e["bf"][c] = net, f, 1
                evs.append(e)
    return evs


# ------------------------------------------------------------------ statistics
def agg_days(evs, ci):
    """{day: [net_sum, attempts, buys_filled, sells_filled]} over events for combination index ci."""
    d = {}
    for e in evs:
        a = d.setdefault(e["day"], [0.0, 0, 0, 0])
        a[0] += e["net"][ci]
        a[1] += 1
        a[2] += e["bf"][ci]
        a[3] += e["sf"][ci]
    return d


def summarise(d, days=None):
    """(n, mean_net_per_attempt, buy_fill_rate, sell_fill_rate_of_buys, mean_net_per_fill, pos_day_share, n_days) of a day-agg."""
    sel = {k: a for k, a in d.items() if days is None or k in days}
    n = sum(a[1] for a in sel.values())
    if n == 0:
        return (0, 0.0, 0.0, 0.0, 0.0, 0.0, 0)
    tot = sum(a[0] for a in sel.values())
    buys = sum(a[2] for a in sel.values())
    sells = sum(a[3] for a in sel.values())
    pdays = [a for a in sel.values() if a[1] >= 3]
    pos = (sum(1 for a in pdays if a[0] > 0) / len(pdays)) if pdays else 0.0
    return (n, tot / n, buys / n, (sells / buys) if buys else 0.0, (tot / buys) if buys else 0.0, pos, len(pdays))


def boot_interval(d, days, conf=0.99, B=500, seed=1):
    """(lo, hi) percentile interval of the mean net per attempt, resampling whole DAYS. conf may be widened (Bonferroni)."""
    rows = [d[x] for x in days if x in d and d[x][1] > 0]
    if len(rows) < 2:
        return (float("-inf"), float("inf"))
    rng = random.Random(seed)
    means = []
    for _ in range(B):
        sm = nn = 0
        for _ in rows:
            a = rows[rng.randrange(len(rows))]
            sm += a[0]
            nn += a[1]
        means.append(sm / nn)
    means.sort()
    a = (1.0 - conf) / 2.0
    lo = means[min(B - 1, max(0, int(math.floor(a * B))))]
    hi = means[min(B - 1, max(0, int(math.ceil((1.0 - a) * B)) - 1))]
    return (lo, hi)


def verdict(test_n, test_days, mean, lo, hi, pos, centre_mean):
    """CANDIDATE / NO EDGE / COLLECTING for a cell judged once on the held-out days."""
    if test_n > 0 and (mean <= 0 or hi < 0):
        return "NO EDGE"
    if (test_n >= MIN_TEST_N and test_days >= MIN_TEST_DAYS and lo > 0 and pos >= MIN_TEST_POS and centre_mean is not None
            and centre_mean > 0):
        return "CANDIDATE"
    return "COLLECTING"


def split_days(days):
    days = sorted(days)
    nt = max(1, int(round(len(days) * TRAIN_SHARE))) if len(days) > 1 else len(days)
    return days[:nt], days[nt:]


def tags(e):
    """The state cells an event belongs to ('any' plus how the price arrived, choppiness, time left, spread)."""
    t = ["any", "arr:" + e["arr"], "vol:" + e["vol"], "tl:" + ("late" if e["tleft"] < 420 else "mid"), "sp:" + ("wide" if e["spread"] >= 2 - TOL else "tight")]
    return [x for x in t if x in STATES]


def vadd(a, b):
    return list(map(operator.add, a, b))


# ------------------------------------------------------------------ the search
def search(events, boot=300, top=60):
    """Rank every (state, mode, exit, k, level) cell. A cell is judged on the conservative fill model. Returns a dict with the selected rows,
    the best-looking-but-unproven list, counts and the guard bookkeeping. Pure."""
    alldays = sorted({e["day"] for e in events})
    train, test = split_days(alldays)
    LD = {}                                              # (state, mode, lvl) -> {day: [count, nets, buys, sells]}
    for e in events:
        if e["early"]:
            continue
        for st in tags(e):
            slot = LD.setdefault((st, e["mode"], e["lvl"]), {}).get(e["day"])
            if slot is None:
                LD[(st, e["mode"], e["lvl"])][e["day"]] = [1, list(e["net"]), list(e["bf"]), list(e["sf"])]
            else:
                slot[0] += 1
                slot[1] = vadd(slot[1], e["net"]); slot[2] = vadd(slot[2], e["bf"]); slot[3] = vadd(slot[3], e["sf"])
    cache = {}

    def pooled(st, mode, lo_l, hi_l):
        key = (st, mode, lo_l, hi_l)
        if key not in cache:
            out = {}
            for L in range(lo_l, hi_l + 1):
                for day, v in LD.get((st, mode, L), {}).items():
                    o = out.get(day)
                    out[day] = [v[0], v[1], v[2], v[3]] if o is None else [o[0] + v[0], vadd(o[1], v[1]), vadd(o[2], v[2]), vadd(o[3], v[3])]
            cache[key] = out
        return cache[key]

    def dd(P, ci):
        return {d: [v[1][ci], v[0], v[2][ci], v[3][ci]] for d, v in P.items()}

    cons = [i for i, c in enumerate(CMB) if c[0] == "c"]
    sel_rows, best, present, testable = [], [], 0, 0
    for st in STATES:
        for mode in ("T", "M"):
            for L in range(1, 100):
                if (st, mode, L) not in LD:
                    continue
                present += 1
                P = pooled(st, mode, max(1, L - POOL), min(99, L + POOL))
                if sum(v[0] for d, v in P.items() if d in train) < MIN_TRAIN_N:
                    continue
                testable += len(cons)
                for ci in cons:
                    mdl, k, ex = CMB[ci]
                    d = dd(P, ci)
                    tr = summarise(d, train)
                    al = summarise(d)
                    if al[0] >= 100:
                        item = (al[1], st, mode, ex, k, L, al, ci)
                        if len(best) < top:
                            heapq.heappush(best, item)
                        elif item[0] > best[0][0]:
                            heapq.heapreplace(best, item)
                    if tr[0] >= MIN_TRAIN_N and tr[1] > 0 and tr[5] >= MIN_TRAIN_POS:
                        sel_rows.append({"state": st, "mode": mode, "exit": ex, "k": k, "lvl": L, "ci": ci, "all": al, "train": tr, "d": d, "P": P})
    bands = {(r["state"], r["mode"], r["exit"], r["k"], r["lvl"] // 5) for r in sel_rows}
    s_eff = max(1, len(bands))
    conf = 1.0 - 0.01 / s_eff
    for r in sel_rows:
        te = summarise(r["d"], test)
        lo, hi = boot_interval(r["d"], test, conf=conf, B=boot)
        lo99, hi99 = boot_interval(r["d"], test, conf=0.99, B=boot)
        C = pooled(r["state"], r["mode"], r["lvl"], r["lvl"])
        cen = summarise(dd(C, r["ci"]), test)
        r["test"], r["lo_adj"], r["lo99"], r["hi99"], r["centre_test"] = te, lo, lo99, hi99, cen
        r["all_opt"] = summarise(dd(r["P"], CI[("o", r["k"], "hold")])) if r["exit"] == "hold" else None
        r["verdict"] = verdict(te[0], te[6], te[1], lo, hi99, te[5], cen[1] if cen[0] else None)
    best_rows = [{"state": st, "mode": mode, "exit": ex, "k": k, "lvl": L, "all": al,
                  "all_opt": summarise(dd(pooled(st, mode, max(1, L - POOL), min(99, L + POOL)), CI[("o", k, "hold")])) if ex == "hold" else None}
                 for _, st, mode, ex, k, L, al, ci in sorted(best, reverse=True)]
    for r in sel_rows:
        r.pop("P", None)
    return {"sel": sel_rows, "best": best_rows, "train": train, "test": test, "days": alldays, "present": present, "testable": testable,
            "s_eff": s_eff, "nominal": len(STATES) * 2 * len(KS) * len(EXN) * 99}


def vol_profile(windows):
    """Per YES level: share of windows that touched it, round trips (crossings / 2) per touching window, mean spread (c), share of ticks
    whose spread is >= 2c (room for a maker buy). Pure; one-minute candles undercount crossings."""
    touch, cyc, sp_sum, sp_n, wide = {}, {}, {}, {}, {}
    nwin = len(windows)
    for w in windows:
        tk = w["ticks"]
        mids = [(x[2] + x[3]) / 2.0 for x in tk]
        hit = set()
        for t, x in enumerate(tk):
            L = lvl_of(mids[t])
            if 1 <= L <= 99:
                hit.add(L)
                sp = (x[3] - x[2]) * 100.0
                sp_sum[L] = sp_sum.get(L, 0.0) + sp
                sp_n[L] = sp_n.get(L, 0) + 1
                wide[L] = wide.get(L, 0) + (1 if sp >= 2.0 - TOL else 0)
        cross = {}
        for t in range(1, len(mids)):
            a, b = mids[t - 1], mids[t]
            lo, hi = min(a, b), max(a, b)
            for L in range(max(1, lvl_of(lo) + 1), min(99, lvl_of(hi)) + 1):
                cross[L] = cross.get(L, 0) + 1                  # the move passed the edge L/100 (lo < edge <= hi)
        for L in hit | set(cross):
            touch[L] = touch.get(L, 0) + 1
            cyc[L] = cyc.get(L, 0.0) + cross.get(L, 0) / 2.0
    out = {}
    for L in touch:
        out[L] = {"touch": touch[L] / nwin if nwin else 0.0, "n": touch[L], "cycles": cyc[L] / touch[L],
                  "spread": sp_sum.get(L, 0.0) / sp_n[L] if sp_n.get(L) else None,
                  "wide": wide.get(L, 0) / sp_n[L] if sp_n.get(L) else None}
    return out


# ------------------------------------------------------------------ output
def fmt(x, d=2):
    return "n/a" if x is None or x in (float("inf"), float("-inf")) else f"{x:.{d}f}"


def band(L):
    return f"{L // 5 * 5:02d}-{L // 5 * 5 + 4:02d}"


def quant(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def mfe_section(ev, series, src, p):
    """Distribution of the best price reached after a TAKER entry (max favourable excursion), so the target is data-derived, not fixed."""
    te = [e for e in ev if e["mode"] == "T" and not e["early"] and e["mfe"] is not None and 5 <= e["lvl"] <= 95]
    p("\nHOW FAR DOES PRICE RUN AFTER AN ENTRY? (taker entries, levels 5-95, favourable = best bid high after entry minus the ask paid, cents; "
      "the first value is the share of entries that ever touched +x within the window up to the 1-minute-left tick; a sell resting at +x fills "
      "roughly that often BEFORE spread/fee/stop are charged)")
    if not te:
        p("(no entries)")
        return
    xs = (1, 2, 3, 5, 8, 10, 15, 20)
    for lab, ix in (("within 2 min", 0), ("within 5 min", 1), ("until 1 min left", 2)):
        v = [e["mfe"][ix] for e in te]
        p(f"RESULT scalp_mfe series={series} src={src} window='{lab}' n={len(v)} median={quant(v, .5):.1f} p75={quant(v, .75):.1f} p90={quant(v, .9):.1f} "
          f"p99={quant(v, .99):.1f} reach=" + ",".join(f"+{x}:{sum(1 for y in v if y >= x - TOL) / len(v) * 100:.0f}%" for x in xs))
    v = [e["mfe"][3] for e in te]
    p(f"RESULT scalp_mae series={series} src={src} adverse_move_by_sampled_bid n={len(v)} median={quant(v, .5):.1f} p75={quant(v, .75):.1f} p90={quant(v, .9):.1f}")
    p("by entry level band (until 1 min left):  band     n  median  p90   reach +3  +5  +10  +15  +20")
    for b in range(5, 96, 10):
        v = [e["mfe"][2] for e in te if b <= e["lvl"] < b + 10]
        if len(v) >= 30:
            p(f"                                   {b:02d}-{b + 9:02d} {len(v):6d} {quant(v, .5):6.1f} {quant(v, .9):5.1f}   " +
              "  ".join(f"{sum(1 for y in v if y >= x - TOL) / len(v) * 100:3.0f}%" for x in (3, 5, 10, 15, 20)))


def report_one(series, src, windows, args, out):
    p = out.append
    ev = []
    for w in windows:
        ev += build_events(w, args.contracts, args.exit, args.maker_coef)
    S = search(ev, args.boot, args.top)
    days = S["days"]
    p(f"\n===== {series} source={src}: {len(windows)} settled windows on {len(days)} days "
      f"({days[0] if days else '-'} .. {days[-1] if days else '-'}); {len(ev)} entry events =====")
    if src == "candle":
        p("GRANULARITY: one-minute candles (close bid/ask plus the minute's high bid / low ask); no sizes, no seconds. A round trip that "
          "happens inside one minute is invisible, one that touches and falls back inside a minute counts as touched (optimistic) "
          "but is not 'through' (conservative). A stop is judged on the minute's CLOSE bid (the intra-minute low is not kept), so stops are "
          "triggered later than live. The live recorder (5-10 s) is the real test.")
    p("NO UNDERLYING PRICE: the gold/commodity spot is not freely available here, so 'distance from the strike' is represented by the contract "
      "price level itself (a 50c contract is at the strike); momentum/volatility come from the contract price.")
    p(f"RESULT scalp_data series={series} src={src} windows={len(windows)} days={len(days)} train_days={len(S['train'])} "
      f"test_days={len(S['test'])} contracts={args.contracts} exit={args.exit} maker_coef={args.maker_coef}")
    nb = S["s_eff"]
    p(f"RESULT scalp_search series={series} src={src} cells_possible={S['nominal']} (states={len(STATES)} x modes=2 x k={len(KS)} x exits={len(EXN)} x levels=99) "
      f"state_level_pairs_with_entries={S['present']} cells_testable(n_train>={MIN_TRAIN_N})={S['testable']} selected_on_train={len(S['sel'])} "
      f"independent_bands={nb} expected_false_candidates_without_guard~{nb * 0.005:.1f} with_guard<=~0.01 (Bonferroni over {nb} bands, 99% interval)")
    sel = S["sel"]
    pos_test = sum(1 for r in sel if r["test"][0] > 0 and r["test"][1] > 0)
    p(f"RESULT scalp_selection series={series} src={src} train_selected={len(sel)} of_which_positive_on_test={pos_test} "
      f"(with no edge the share positive on test is at or below half, and well below when the whole grid is negative; a real edge gives clearly more than the grid itself)")

    p("\nRANKED: cells picked on TRAIN days, judged once on held-out TEST days (conservative fill: must trade through by 1c; level pooled "
      "with +/-2 neighbours; net = cents per contract per attempt after fees; fill = resting sell filled, of filled buys).")
    p("state       mode  exit    lvl  k   n_all  fill_c  net_c | trainN train | testN   test   99%lo  99%hi  adjLo  d+/dN | centre verdict")
    order = {"CANDIDATE": 0, "COLLECTING": 1, "NO EDGE": 2}
    ranked = sorted(sel, key=lambda r: (order[r["verdict"]], -max(r["lo_adj"], -99.0), -r["test"][0]))     # most defensible first, not the luckiest mean
    seen = set()
    for r in ranked:
        sig = (r["state"], r["mode"], r["exit"], r["lvl"], r["all"][0], round(r["all"][1], 6))         # same cell at a k the sell can never fill
        if sig in seen:
            r["dup"] = True
        seen.add(sig)
    shown = [r for r in ranked if not r.get("dup")]
    for r in shown[:args.top]:
        a, tr, te = r["all"], r["train"], r["test"]
        cm = r["centre_test"][1] if r["centre_test"][0] else None
        p(f"{r['state']:11s} {('TAKER' if r['mode'] == 'T' else 'MAKER'):5s} {r['exit']:7s} {r['lvl']:3d} {r['k']:2d} {a[0]:7d} {a[3] * 100:5.0f}% "
          f"{fmt(a[1]):>6s} | {tr[0]:6d} {fmt(tr[1]):>5s} | {te[0]:5d} {fmt(te[1]):>6s} {fmt(r['lo99']):>7s} {fmt(r['hi99']):>6s} "
          f"{fmt(r['lo_adj']):>6s} {round(te[5] * te[6]):d}/{te[6]:d} | {fmt(cm):>5s} {r['verdict']}")
    p("(rows with the same result at larger k, where the sell can never fill, are shown once)")
    if not ranked:
        p("(no cell passed the train screen)")
    cands = [r for r in ranked if r["verdict"] == "CANDIDATE"]
    noed = sum(1 for r in sel if r["verdict"] == "NO EDGE")
    if cands:
        c0 = cands[0]
        txt = f"CANDIDATE cells={len(cands)} (best: {c0['state']} {c0['mode']} exit={c0['exit']} lvl={c0['lvl']} k={c0['k']})"
    elif len(days) < 8 or len(S["test"]) < MIN_TEST_DAYS:
        txt = f"COLLECTING (only {len(days)} days, {len(S['test'])} test days: not enough to judge)"
    else:
        txt = "NO EDGE (no train-selected cell survived the held-out test and the guard)"
    p(f"RESULT scalp_verdict series={series} src={src} {txt} selected={len(sel)} no_edge={noed} collecting={len(sel) - noed - len(cands)}")

    p("\nBEST-LOOKING IN ALL DAYS (in-sample, includes the test days, picked after looking among the whole search: NOT PROVEN, only where to keep watching; n>=100):")
    p("state       mode  exit    lvl  k   n_all  fill_c fill_o  net_c  net_o  days+")
    seen = set()
    for r in S["best"]:
        sig = (r["state"], r["mode"], r["exit"], r["lvl"], r["all"][0], round(r["all"][1], 6))
        if sig in seen:
            continue
        seen.add(sig)
        if len(seen) > args.top:
            break
        a, ao = r["all"], r["all_opt"]
        p(f"{r['state']:11s} {('TAKER' if r['mode'] == 'T' else 'MAKER'):5s} {r['exit']:7s} {r['lvl']:3d} {r['k']:2d} {a[0]:7d} {a[3] * 100:5.0f}% "
          f"{(f'{ao[3] * 100:5.0f}%' if ao else '    -'):>6s} {fmt(a[1]):>6s} {(fmt(ao[1]) if ao else '-'):>6s}  {a[5] * 100:3.0f}%  NOT PROVEN")
    if S["best"]:
        b0 = S["best"][0]
        p(f"RESULT scalp_best_not_proven series={series} src={src} {b0['state']} {b0['mode']} exit={b0['exit']} lvl={b0['lvl']} k={b0['k']} "
          f"n={b0['all'][0]} net_c={fmt(b0['all'][1])} (best of {S['nominal']} searched cells: expect a positive-looking best by chance alone)")

    p("\nWHOLE GRID (every level pooled, conservative fill, entries >= 4 min in): net cents per contract per attempt by sell offset k=1..20")
    for mode in ("T", "M"):
        evm = [e for e in ev if e["mode"] == mode and not e["early"]]
        for ex in EXN:
            line = []
            for k in KS:
                a = summarise(agg_days(evm, CI[("c", k, ex)]))
                line.append(f"{k}:{fmt(a[1], 1)}")
            p(f"RESULT scalp_grid series={series} src={src} mode={'taker' if mode == 'T' else 'maker'} exit={ex} n={len(evm)} net_c " + " ".join(line))
        for lab, mdl in (("conservative", "c"), ("optimistic", "o")):
            fl = []
            for k in KS:
                a = summarise(agg_days(evm, CI[(mdl, k, "hold")]))
                fl.append(f"{k}:{a[3] * 100:.0f}%")
            p(f"RESULT scalp_fill series={series} src={src} mode={'taker' if mode == 'T' else 'maker'} model={lab} exit=hold sell_fill " + " ".join(fl))
    mfe_section(ev, series, src, p)

    p("\nCONTROLS (taker, hold, conservative, levels 5-95, pooled; not searched):")
    for ks in (3, 10):
        ci = CI[("c", ks, "hold")]
        for lab, flt in (("early_window_CONTROL_(first_4_min,_excluded_from_the_search)", lambda e: e["early"]), ("mid_late_(the_searched_entries)", lambda e: not e["early"])):
            a = summarise(agg_days([e for e in ev if e["mode"] == "T" and flt(e) and 5 <= e["lvl"] <= 95], ci))
            p(f"RESULT scalp_control series={series} src={src} {lab} k={ks} n={a[0]} sell_fill_c={a[3] * 100:.0f}% net_c={fmt(a[1])}")
    ci = CI[("c", 3, "hold")]
    for fld, vals in (("arr", ("down", "flat", "up")), ("vol", ("calm", "choppy"))):
        for val in vals:
            a = summarise(agg_days([e for e in ev if e["mode"] == "T" and not e["early"] and e[fld] == val and 5 <= e["lvl"] <= 95], ci))
            p(f"RESULT scalp_state series={series} src={src} k=3 {fld}={val} n={a[0]} sell_fill_c={a[3] * 100:.0f}% net_c={fmt(a[1])}")
    for lab, lo, hi in (("tleft_420+", 420, 1e9), ("tleft_120-420", 0, 420)):
        a = summarise(agg_days([e for e in ev if e["mode"] == "T" and not e["early"] and lo <= e["tleft"] < hi and 5 <= e["lvl"] <= 95], ci))
        p(f"RESULT scalp_state series={series} src={src} k=3 {lab} n={a[0]} sell_fill_c={a[3] * 100:.0f}% net_c={fmt(a[1])}")
    sp = sorted(e["spread"] for e in ev if e["mode"] == "T" and not e["early"])
    if sp:
        p(f"RESULT scalp_spread series={series} src={src} median_spread_c={sp[len(sp) // 2]:.1f} share_spread_ge_2c={sum(1 for x in sp if x >= 2 - TOL) / len(sp) * 100:.0f}% "
          f"fee_taker_at_50c_N{args.contracts}_c={fee_c(0.5, args.contracts):.2f} fee_taker_at_20c_c={fee_c(0.2, args.contracts):.2f}")

    prof = vol_profile(windows)
    p("\nVOLATILITY PROFILE by YES price level (round trips through a level per window it touched; maker room = share of ticks with spread >= 2c):")
    p("band   windows_touching  round_trips/window  mean_spread_c  maker_room")
    for b in range(0, 100, 5):
        ls = [prof[L] for L in range(max(1, b), min(99, b + 4) + 1) if L in prof]
        if not ls:
            continue
        tot = sum(x["n"] for x in ls)
        p(f"{b:02d}-{b + 4:02d}  {max(x['touch'] for x in ls) * 100:14.0f}%  {sum(x['cycles'] * x['n'] for x in ls) / tot:16.2f}  "
          f"{fmt(sum((x['spread'] or 0) * x['n'] for x in ls) / tot, 1):>13s}  {fmt(sum((x['wide'] or 0) * x['n'] for x in ls) / tot * 100, 0):>8s}%")
    chop = sorted((L for L in prof if prof[L]["n"] >= 30), key=lambda L: -prof[L]["cycles"])[:8]
    p("choppiest single levels (>= 30 windows): " + ", ".join(f"{L}c ({prof[L]['cycles']:.2f}/win, {prof[L]['n']} win)" for L in chop))
    p(f"RESULT scalp_vol series={series} src={src} choppiest=" + ",".join(f"{L}:{prof[L]['cycles']:.2f}" for L in chop))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", action="append", required=True)
    ap.add_argument("--series", default="KXGOLD15M", help="comma list or 'all'")
    ap.add_argument("--src", default="auto", choices=("auto", "live", "candle"))
    ap.add_argument("--contracts", type=int, default=10)
    ap.add_argument("--exit", default="stop", choices=("stop", "settle"))
    ap.add_argument("--maker-coef", type=float, default=0.0)
    ap.add_argument("--boot", type=int, default=300)
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args(argv)
    flt = None if a.series == "all" else {x for x in a.series.split(",") if x}
    data = load(a.db, flt)
    out = []
    if not data:
        out.append("RESULT scalp_verdict COLLECTING no settled windows with top-of-book rows yet (run the recorder or tools/scalp15_backfill.py)")
    shown = 0
    for (series, src) in sorted(data):
        if a.src != "auto" and src != a.src:
            continue
        report_one(series, src, data[(series, src)], a, out)
        shown += 1
    if data and not shown:
        out.append(f"RESULT scalp_verdict COLLECTING no settled windows with source={a.src} rows yet")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
