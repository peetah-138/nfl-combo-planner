#!/usr/bin/env python3
"""Read-only report: how far Smart Buy's simulator constants sit from what the price recorder saw (issue #137, stage 1 of the roadmap's
"calibrate the simulator"). MEASURE ONLY: nothing reads this output, nothing in the engine changes, no decision uses it.

    python3 tools/sb_sim_calibration_report.py --db ~/combowatch/combo_history.db [--days 30]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request, adds no recorder. Output is counts, ratios and
percent only: no dollar figures and no account amounts.

Per league, from `price_path` (bid/ask/mid/score/frac rows) and the first `exit_shadow` check of each candidate (its kickoff and fair chance):
  SB_PRE_VOL     pre-game drift: the spread of probit(mid) moves, per square-root day, between rows at least an hour apart before the start.
  SB_PRE_CLOSE   how much of the gap to our fair closes before the start: slope of (probit of the last pre-start mid minus the first mid)
                 on (probit of fair minus the first mid), through the origin, on checks made at least 3 hours before the start.
  SB_LIVE_WIDEN  in-play bid-ask gap over the same market's pre-game gap (markets with at least 3 rows of each).
  jump size      mean points per score change in play over the spread of final margins (the simulator's SB_SCORE_UNIT), football, hockey, soccer.
A league with too little data shows COLLECTING and is shown with a value BORROWED from all leagues pooled (shrunk toward the pool, weight
BORROW_K rows); a metric with too little data everywhere says so, and the end lists what data is missing. The current constants below are
copies, kept equal to the engine's by a test; they are shown only to compare with, never fed back.

Ends with a paste-able RESULT line: sb_sim_calibration.
"""
import argparse
import json
import math
import os
import pathlib
import re
import sqlite3
import statistics
import sys
import time

# Copies of the engine's constants (tests/suite/t_sb_sim_calibration_report.py checks they match nfl_combo_planner.py).
CURRENT = {"SB_PRE_VOL": 0.12, "SB_PRE_CLOSE": 0.5, "SB_LIVE_WIDEN": 1.5}
SCORE_UNIT = {"nfl": 7 / 13.5, "ncaaf": 7 / 16.0, "nhl": 1 / 2.4, "ahl": 1 / 2.5, "soccer": 1 / 1.9}
MIN_N = {"pre_vol": 40, "pre_close": 15, "live_widen": 10, "jump": 30}   # increments / checks / markets / score changes for a league's own number
MIN_FINALS = 8                                                           # finished games for a final-margin spread
BORROW_K = 20.0                                                          # weight, in rows, of the pooled value when a league borrows
MIN_GAP_S = 3600                                                         # pre-game rows closer than this are not used (bid/ask bounce)
MIN_LEAD_S = 3 * 3600                                                    # a close check needs the first check this long before the start
MIN_GAP_PROBIT = 0.10                                                    # a check with a smaller gap to fair says nothing about closing it


def connect(db_path):
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    return con


def _rows(con, sql, args=()):
    try:
        return [dict(r) for r in con.execute(sql, args)]
    except sqlite3.Error:
        return []


def load(con, days=30, now=None):
    """{'paths': {ticker: [rows by time]}, 'shadow': [first check per candidate], 'have_frac': bool}. A missing table reads as empty."""
    now = now or time.time()
    cut = now - days * 86400
    cols = {r["name"] for r in _rows(con, "pragma table_info(price_path)")}
    sel = "ts, ticker, bid, ask, mid, score" + (", frac" if "frac" in cols else "")
    paths = {}
    for r in _rows(con, "select %s from price_path where ts > ? order by ticker, ts" % sel, (cut,)) if cols else []:
        paths.setdefault(r["ticker"], []).append(r)
    shadow = _rows(con, "select min(ts) ts, league, tickers, kick, price, fair from exit_shadow where ts > ? and kind in ('single','line') "
                        "and kick is not null and source in ('panel', 'idea') group by cand", (cut,))
    return {"paths": paths, "shadow": shadow, "have_frac": "frac" in cols}


def probit(p):
    return statistics.NormalDist().inv_cdf(min(max(p, 1e-4), 1 - 1e-4))


def _first_ticker(r):
    try:
        return (json.loads(r.get("tickers") or "[]") or [None])[0]
    except ValueError:
        return None


def markets(data):
    """{ticker: (league, kick)} from the candidates' first checks; a market with no check has no known league or start and is left out."""
    out = {}
    for r in data["shadow"]:
        t = _first_ticker(r)
        if t and r.get("kick"):
            out[t] = (r.get("league") or "other", float(r["kick"]))
    return out


def _mid(r):
    m = r.get("mid")
    if m is None and r.get("bid") and r.get("ask"):
        m = (r["bid"] + r["ask"]) / 2
    return m


def pre_vol_samples(data):
    """{league: [sum of squared probit moves, sum of days, increments]} over pre-game rows at least an hour apart."""
    out = {}
    for t, (lg, kick) in markets(data).items():
        last = None
        for r in data["paths"].get(t, ()):
            m = _mid(r)
            if r["ts"] >= kick or r.get("score") or m is None or not 0.03 <= m <= 0.97:
                continue
            if last is None:
                last = (r["ts"], probit(m))
                continue
            if r["ts"] - last[0] < MIN_GAP_S:
                continue
            z = probit(m)
            a = out.setdefault(lg, [0.0, 0.0, 0])
            a[0] += (z - last[1]) ** 2
            a[1] += (r["ts"] - last[0]) / 86400
            a[2] += 1
            last = (r["ts"], z)
    return out


def pre_close_samples(data):
    """{league: [sum shift*gap, sum gap^2, checks]}: gap = probit(fair) - probit(first mid), shift = probit(last pre-start mid) - probit(first mid)."""
    out = {}
    for r in data["shadow"]:
        t, kick, fair = _first_ticker(r), r.get("kick"), r.get("fair")
        if not t or not kick or fair is None or not 0.0 < fair < 1.0 or kick - r["ts"] < MIN_LEAD_S:
            continue
        pre = [(p["ts"], _mid(p)) for p in data["paths"].get(t, ()) if r["ts"] <= p["ts"] < kick and not p.get("score") and _mid(p) is not None]
        first = [m for ts, m in pre if ts <= r["ts"] + 3600]
        last = [m for ts, m in pre if ts >= kick - 7200]
        if not first or not last or not 0.03 <= first[0] <= 0.97 or not 0.03 <= last[-1] <= 0.97:
            continue
        gap = probit(fair) - probit(first[0])
        if abs(gap) < MIN_GAP_PROBIT:
            continue
        a = out.setdefault(r.get("league") or "other", [0.0, 0.0, 0])
        a[0] += (probit(last[-1]) - probit(first[0])) * gap
        a[1] += gap * gap
        a[2] += 1
    return out


def _spread(r):
    return r["ask"] - r["bid"] if r.get("bid") and r.get("ask") and r["ask"] > r["bid"] else None


def _is_final(score):
    return "final" in str(score or "").lower()


def live_widen_samples(data):
    """{league: [sum live gap, sum pre gap, markets]} over markets with at least 3 pre-game and 3 in-play rows."""
    out = {}
    for t, (lg, kick) in markets(data).items():
        pre, live = [], []
        for r in data["paths"].get(t, ()):
            s = _spread(r)
            if s is None:
                continue
            if r.get("score") and not _is_final(r["score"]):
                live.append(s)
            elif not r.get("score") and r["ts"] < kick:
                pre.append(s)
        if len(pre) >= 3 and len(live) >= 3:
            a = out.setdefault(lg, [0.0, 0.0, 0])
            a[0] += sum(live) / len(live)
            a[1] += sum(pre) / len(pre)
            a[2] += 1
    return out


def _lead(score):
    m = re.match(r"^\s*(-?\d+)-(-?\d+)", str(score or ""))
    return int(m.group(1)) - int(m.group(2)) if m else None


def jump_samples(data):
    """{league: {'jumps': [abs lead changes between in-play rows], 'finals': [final leads]}}."""
    out = {}
    for t, (lg, kick) in markets(data).items():
        prev = None
        for r in data["paths"].get(t, ()):
            lead = _lead(r.get("score"))
            if lead is None:
                continue
            a = out.setdefault(lg, {"jumps": [], "finals": []})
            if _is_final(r["score"]):
                a["finals"].append(lead)
                break
            if prev is not None and lead != prev:
                a["jumps"].append(abs(lead - prev))
            prev = lead
    return out


def borrow(own, n, pool, k=BORROW_K):
    """A league's number shrunk toward the pooled one: (n*own + k*pool) / (n + k). Nothing of its own: the pool. No pool: None."""
    if pool is None:
        return own if n else None
    if own is None or not n:
        return pool
    return (n * own + k * pool) / (n + k)


def _vol(a):
    return math.sqrt(a[0] / a[1]) if a and a[1] > 0 else None


def _close(a):
    return a[0] / a[1] if a and a[1] > 0 else None


def _widen(a):
    return a[0] / a[1] if a and a[1] > 0 else None


def _pool(samples, nth=2):
    tot = None
    for a in samples.values():
        tot = list(a) if tot is None else [x + y for x, y in zip(tot, a)]
    return tot


def _unit(a):
    if not a or len(a["finals"]) < MIN_FINALS or len(a["jumps"]) == 0:
        return None
    sd = statistics.pstdev(a["finals"])
    return statistics.mean(a["jumps"]) / sd if sd > 0 else None


def metric_rows(samples, fn, n_idx, floor):
    """[(league, own value, n, status, shown value)] plus the pooled row. status COLLECTING = under `floor` of its own rows (value borrowed)."""
    pooled = _pool(samples)
    pv = fn(pooled) if pooled else None
    pn = pooled[n_idx] if pooled else 0
    rows = []
    for lg in sorted(samples, key=lambda k: -samples[k][n_idx]):
        a = samples[lg]
        own = fn(a)
        n = a[n_idx]
        if n >= floor:
            rows.append((lg, own, n, "ok", own))
        else:
            rows.append((lg, own, n, "COLLECTING", borrow(own, n, pv)))
    return rows, (pv, pn, "ok" if pn >= floor else "COLLECTING")


def _f(x, d=3):
    return "-" if x is None else ("%." + str(d) + "f") % x


def _ratio(v, cur):
    return "-" if v is None or not cur else "%.2fx" % (v / cur)


def _block(title, name, rows, pooled, cur, d=3):
    lines = [title, "  %-12s %6s %9s %9s %8s  %s" % ("league", "n", "own", "shown", "vs now", "status")]
    for lg, own, n, st, shown in rows:
        c = cur.get(lg) if isinstance(cur, dict) else cur
        lines.append("  %-12s %6d %9s %9s %8s  %s" % (lg, n, _f(own, d), _f(shown, d), _ratio(shown, c), st + (" (borrowed)" if st == "COLLECTING" and shown is not None else "")))
    pv, pn, ps = pooled
    c = cur if not isinstance(cur, dict) else None
    lines.append("  %-12s %6d %9s %9s %8s  %s" % ("all pooled", pn, _f(pv, d), _f(pv, d), _ratio(pv, c), ps))
    if not rows:
        lines.append("  no usable rows yet")
    return lines


def unit_rows(samples):
    out = []
    for lg in sorted(samples, key=lambda k: -len(samples[k]["jumps"])):
        a = samples[lg]
        n = len(a["jumps"])
        own = _unit(a)
        ok = n >= MIN_N["jump"] and own is not None
        out.append((lg, own, n, "ok" if ok else "COLLECTING", own if ok else None))
    allj = {"jumps": [j for a in samples.values() for j in a["jumps"]], "finals": []}
    return out, allj


def render(data, days=30):
    paths = data["paths"]
    nrows = sum(len(v) for v in paths.values())
    mk = markets(data)
    lines = ["SMART BUY SIMULATOR CALIBRATION (measure only; nothing reads this). %d price rows on %d markets, %d candidate checks, last %d days." % (
        nrows, len(paths), len(data["shadow"]), days), ""]
    pv = pre_vol_samples(data)
    rows, pooled = metric_rows(pv, _vol, 2, MIN_N["pre_vol"])
    lines += _block("SB_PRE_VOL (now %.2f, probit per sqrt day)" % CURRENT["SB_PRE_VOL"], "pre_vol", rows, pooled, CURRENT["SB_PRE_VOL"]) + [""]
    pc = pre_close_samples(data)
    rows2, pooled2 = metric_rows(pc, _close, 2, MIN_N["pre_close"])
    lines += _block("SB_PRE_CLOSE (now %.2f, share of the gap to fair closed before the start)" % CURRENT["SB_PRE_CLOSE"], "pre_close", rows2, pooled2, CURRENT["SB_PRE_CLOSE"]) + [""]
    lw = live_widen_samples(data)
    rows3, pooled3 = metric_rows(lw, _widen, 2, MIN_N["live_widen"])
    lines += _block("SB_LIVE_WIDEN (now %.1f, in-play gap over pre-game gap)" % CURRENT["SB_LIVE_WIDEN"], "live_widen", rows3, pooled3, CURRENT["SB_LIVE_WIDEN"], 2) + [""]
    js = jump_samples(data)
    urows, allj = unit_rows(js)
    lines.append("Jump size (score change over spread of final margins; now: %s)" % ", ".join("%s %.3f" % kv for kv in SCORE_UNIT.items()))
    lines.append("  %-12s %6s %9s %8s  %s" % ("league", "jumps", "own", "vs now", "status"))
    for lg, own, n, st, shown in urows:
        lines.append("  %-12s %6d %9s %8s  %s" % (lg, n, _f(shown), _ratio(shown, SCORE_UNIT.get(lg)), st))
    if not urows:
        lines.append("  no usable rows yet")
    lines.append("")
    missing = []
    if not paths:
        missing.append("no price_path rows in the window (the recorder has not written, or the table is absent)")
    if not data["shadow"]:
        missing.append("no exit_shadow checks with a kickoff (pre-game metrics cannot be tied to a start)")
    if paths and not data["have_frac"]:
        missing.append("price_path has no frac column (share of game left); in-play timing cannot be checked")
    if paths and not any(r.get("score") for v in paths.values() for r in v):
        missing.append("no in-play rows with a score (live widening and jump sizes need them)")
    if paths and mk and not any(t in mk for t in paths):
        missing.append("no price_path market matches a candidate check")
    if not js or not any(len(a["finals"]) >= MIN_FINALS for a in js.values()):
        missing.append("fewer than %d finished games with a final score in any league (jump sizes need the spread of final margins)" % MIN_FINALS)
    lines.append("Data missing: " + ("; ".join(missing) if missing else "nothing structural; leagues marked COLLECTING need more rows"))
    lines.append("COLLECTING leagues show a value borrowed from the pool (shrunk with weight %d rows); the 'now' constants are never changed by this tool." % BORROW_K)
    lines.append("RESULT sb_sim_calibration pre_vol=%s n=%d pre_close=%s n=%d live_widen=%s n=%d jumps=%d markets=%d" % (
        _f(pooled[0]), pooled[1], _f(pooled2[0]), pooled2[1], _f(pooled3[0], 2), pooled3[1], len(allj["jumps"]), len(paths)))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--days", type=int, default=30)
    a = ap.parse_args(argv)
    try:
        con = connect(a.db)
        data = load(con, a.days)
    except sqlite3.Error as err:
        print("cannot open the history file read-only: %s" % err)
        print("RESULT sb_sim_calibration markets=0")
        return 1
    print(render(data, a.days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
