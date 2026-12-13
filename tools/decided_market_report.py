#!/usr/bin/env python3
"""Late-game decided-market capture (docs/design/new_profit_surfaces.md, candidate 3). Offline, READ-ONLY, MEASURE ONLY.
Nothing here, and nothing the engine does with its output, drives a buy, sale, size, switch or veto.

    python3 tools/decided_market_report.py [--ticks ~/combowatch/live_ticks.db] [--history-db ~/combowatch/combo_history.db] [--minutes 10] [--json]

Overlap check: the live recorder (`live_ticks.db`: `lt_quote` bid / ask / depth, `lt_game` score + remaining-time share) and the recorded
outcomes (`wp_outcome`) already hold everything the LATE-GAME version needs, so this tool adds NO recording. NOT covered: the price path
AFTER the final whistle (the recorder writes state rows only while a game is in play) and markets the recorder never watched.

Question. In the last N minutes of a game, once the score margin passes a conservative per-sport "safe margin" (table below), (1) how far
below 100 cents does the leader's Kalshi ask sit, (2) what is the per-trade edge after the app's fee 0.07 * p * (1 - p) when the contract is
bought at the ask (so the spread is paid) and held to settlement, and (3) how often was the "decided" call wrong?

SAFE-MARGIN TABLES (the call is "decided" when lead >= need(minutes_left)):
    need = max(FLOOR, ceil(Z * SD * sqrt(minutes_left)))
  SD is the points (goals, runs) of score-margin standard deviation per square-root-minute, from public season-level game margins:
  NFL / college football about 13.5 over 60 min, NBA about 13 over 48, college basketball about 11 over 40, NHL about 2.3 over 60, soccer about
  1.6 over 90, MLB about 4.4 over 180. Z = 3.5 by default (a lead more than 3.5 standard deviations of the remaining random walk; the grid also
  shows 3.0 and 4.0). FLOOR keeps the rule above what one burst can erase (two possessions, one empty-net goal, a two-goal soccer lead).
  A random walk UNDERSTATES late scoring bursts (fouls, onside kicks, empty nets), so the FLOOR is the real guard and the wrong-call count is
  the real test. These are our own rules, not exchange rules; change them only with evidence from this report.

Honest limits. (a) The state clock is the time WE saw the score (ESPN cache about 2 s, `feed_latency_probe`), so a "decided" moment may be late
by seconds and the book may already have moved; the latency grid shows the ask a few seconds to a minute after our call. (b) One call per
game (the first), the game is the unit of the bootstrap; calls are NOT independent across games on one night. (c) A wrong call loses the
whole stake against a 1 to 3 cent gain, so the wrong-call upper bound (95%, Wilson) must stay under the breakeven wrong rate `1 - ask - fee`.
(d) Games with no recorded outcome are counted and left out. (e) Hold time is only the time to our last in-play row (settlement lag is not
recorded), so return per capital-hour is an upper bound. (f) Fee is the engine's unrounded per-contract formula (per-order rounding up to a
cent is not modelled, so small orders are slightly worse). Likeliest result: thin or no edge after fees.

Prints `RESULT` lines: counts, cents and percents only (no tickers, dates, balances or dollar amounts).
"""
import argparse
import bisect
import importlib.util
import json
import math
import os
import random
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _fee_rate():
    """Kalshi's fee rate, read from the engine's own line (`FEE_RATE = 0.07`) so there is ONE number; 0.07 if the engine file is not beside us."""
    try:
        m = re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", (HERE.parent / "nfl_combo_planner.py").read_text(errors="replace"), re.M)
        return float(m.group(1)) if m else 0.07
    except OSError:
        return 0.07


FEE_RATE = _fee_rate()


def fee(p):
    """The engine's single_fee(p) without per-order rounding: FEE_RATE * p * (1 - p) per contract (0..1 units)."""
    return FEE_RATE * p * (1.0 - p)


# league key (the recorder's `league` column) -> (game minutes, score-margin SD per sqrt(minute), FLOOR margin).
SAFE = {
    "nfl": (60.0, 1.75, 9), "ncaaf": (60.0, 1.75, 9),
    "nba": (48.0, 1.75, 8), "wnba": (40.0, 1.7, 8), "ncaamb": (40.0, 1.75, 8), "ncaawb": (40.0, 1.7, 8),
    "nhl": (60.0, 0.30, 3),
    "mlb": (180.0, 0.33, 5),
    "epl": (90.0, 0.17, 2), "laliga": (90.0, 0.17, 2), "mls": (90.0, 0.17, 2), "ligamx": (90.0, 0.17, 2),
    "bundesliga": (90.0, 0.17, 2), "seriea": (90.0, 0.17, 2), "ligue1": (90.0, 0.17, 2), "ucl": (90.0, 0.17, 2),
}
Z_DEFAULT = 3.5
Z_GRID = (3.0, 3.5, 4.0)
LAT_DEFAULT = 10.0
LAT_GRID = (2.0, 10.0, 30.0, 60.0)
MAX_STALE = 60.0           # the book row used must be at most this old (the recorder heartbeats slowly on quiet books)
MIN_CALLS = 30             # fewer resolved calls than this: COLLECTING
MIN_PASS_CALLS = 100       # the verdict CANDIDATE also needs this many resolved calls


def need_margin(league, minutes_left, z):
    """The safe margin for a league and minutes left, or None for a league with no table."""
    t = SAFE.get(league)
    if not t or minutes_left is None or minutes_left < 0:
        return None
    _, sd, floor = t
    return max(floor, int(math.ceil(z * sd * math.sqrt(max(minutes_left, 0.0)) - 1e-9)))


def c(x):
    return "n/a" if x is None else "%.2fc" % (100.0 * x)


def pct(x):
    return "n/a" if x is None else "%.1f%%" % (100.0 * x)


def _live_entry():
    """tools/live_entry_report.py's loader (one place knows how a recorder file joins to games and outcomes)."""
    spec = importlib.util.spec_from_file_location("live_entry_report_for_decided", HERE / "live_entry_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def quote_at(s, t, stale=MAX_STALE):
    """(bid, ask) of the last row at or before t, or None when there is none or it is older than `stale` seconds."""
    i = bisect.bisect_right(s.ts, t) - 1
    if i < 0 or t - s.ts[i] > stale:
        return None
    return s.bid[i], s.ask[i]


def calls_for(games, minutes, z):
    """One decided call per game: the first state row inside the last `minutes` whose lead meets the table. Returns (calls, counts).
    A call: dict(league, t0, lead, market series, hold_s, lapsed, reversed). States are (ts, team_a, team_b, score_a, score_b, frac)."""
    out, n = [], {"games": 0, "no_table": 0, "no_frac": 0, "never": 0, "no_market": 0}
    for g in games:
        n["games"] += 1
        t = SAFE.get(g.league)
        if not t:
            n["no_table"] += 1
            continue
        gm = t[0]
        call, had_frac = None, False
        for i, (ts, a, b, sa, sb, frac) in enumerate(g.states):
            if frac is None or sa is None or sb is None:
                continue
            had_frac = True
            left = float(frac) * gm
            if left > minutes or sa == sb:
                continue
            need = need_margin(g.league, left, z)
            lead = abs(sa - sb)
            if need is not None and lead >= need:
                call = (i, ts, a if sa > sb else b, lead)
                break
        if call is None:
            n["no_frac" if not had_frac else "never"] += 1
            continue
        i, t0, team, lead = call
        mk = [s for s in g.series.values() if s.tail == team]
        if not mk:
            n["no_market"] += 1
            continue
        lapsed = reversed_ = False
        for ts, a, b, sa, sb, frac in g.states[i + 1:]:
            if frac is None or sa is None or sb is None:
                continue
            me, op = (sa, sb) if team == a else (sb, sa)
            if me <= op:
                reversed_ = True
            need = need_margin(g.league, float(frac) * gm, z)
            if need is not None and me - op < need:
                lapsed = True
        out.append({"league": g.league, "t0": t0, "lead": lead, "s": max(mk, key=lambda s: len(s.ts)),
                    "hold_s": max(60.0, g.states[-1][0] - t0), "lapsed": lapsed, "reversed": reversed_})
    return out, n


def trades_for(calls, lat):
    """Each call priced at the first book at or before t0 + lat. Returns (trades, untradeable_count). A trade needs a two-sided-or-ask row with
    ask below 100c and a known outcome; held to settlement: net = outcome - ask - fee(ask)."""
    tr, unres, nobook, capped = [], 0, 0, 0
    for k in calls:
        s = k["s"]
        if s.y is None:
            unres += 1
            continue
        q = quote_at(s, k["t0"] + lat)
        if q is None or q[1] is None:
            nobook += 1
            continue
        bid, ask = q
        if ask >= 0.995:
            capped += 1
            continue
        tr.append({"league": k["league"], "ask": ask, "bid": bid, "y": s.y, "net": s.y - ask - fee(ask), "clean": 1.0 - ask - fee(ask),
                   "spread": None if bid is None else ask - bid, "hold_h": k["hold_s"] / 3600.0, "lapsed": k["lapsed"], "reversed": k["reversed"]})
    return tr, {"unresolved": unres, "no_book": nobook, "ask_at_100": capped}


def wilson_upper(k, n, zc=1.96):
    if n <= 0:
        return None
    p = k / n
    d = 1 + zc * zc / n
    return min(1.0, (p + zc * zc / (2 * n) + zc * math.sqrt(p * (1 - p) / n + zc * zc / (4 * n * n))) / d)


def boot_mean(vals, rng, draws=1000):
    """95% game-resample interval of the mean (one trade per game, so trades are the games)."""
    n = len(vals)
    if n < 2:
        return None, None
    ms = sorted(sum(vals[rng.randrange(n)] for _ in range(n)) / n for _ in range(draws))
    return ms[int(0.025 * draws)], ms[min(draws - 1, int(0.975 * draws))]


def summarize(tr, rng, draws):
    n = len(tr)
    if not n:
        return {"n": 0, "verdict": "COLLECTING"}
    wrong = sum(1 for x in tr if x["y"] == 0)
    mean = lambda k: sum(x[k] for x in tr) / n
    ask, net, clean = mean("ask"), mean("net"), mean("clean")
    sp = [x["spread"] for x in tr if x["spread"] is not None]
    lo, hi = boot_mean([x["net"] for x in tr], rng, draws)
    wu = wilson_upper(wrong, n)
    hours = sum(x["hold_h"] for x in tr)
    r = {"n": n, "wrong": wrong, "wrong_rate": wrong / n, "wrong_upper95": wu, "breakeven_wrong_rate": clean,
         "mean_ask": ask, "gap_to_100": 1.0 - ask, "share_ask_le_98c": sum(1 for x in tr if x["ask"] <= 0.98 + 1e-9) / n,
         "mean_spread": (sum(sp) / len(sp)) if sp else None, "mean_fee": sum(fee(x["ask"]) for x in tr) / n,
         "net_per_contract": net, "net_lo95": lo, "net_hi95": hi, "clean_net_if_never_wrong": clean,
         "return_per_capital_hour": (sum(x["net"] / x["ask"] for x in tr) / hours) if hours > 0 else None,
         "lapsed_share": sum(1 for x in tr if x["lapsed"]) / n, "reversed": sum(1 for x in tr if x["reversed"])}
    if n < MIN_CALLS:
        r["verdict"] = "COLLECTING"
    elif lo is not None and lo > 0 and wu is not None and wu < clean and n >= MIN_PASS_CALLS:
        r["verdict"] = "CANDIDATE"
    else:
        r["verdict"] = "NO_EDGE"
    return r


def line(label, r, say):
    if not r.get("n"):
        say("RESULT %s: n=0 COLLECTING" % label)
        return
    say("RESULT %s: n=%d wrong=%d (%s, upper95 %s, breakeven %s) ask=%s gap_to_100=%s ask<=98c=%s spread=%s fee=%s "
        "net/contract=%s [%s .. %s] if_never_wrong=%s lapsed=%s reversed=%d per_capital_hour<=%s -> %s" % (
            label, r["n"], r["wrong"], pct(r["wrong_rate"]), pct(r["wrong_upper95"]), pct(r["breakeven_wrong_rate"]),
            c(r["mean_ask"]), c(r["gap_to_100"]), pct(r["share_ask_le_98c"]), c(r["mean_spread"]), c(r["mean_fee"]),
            c(r["net_per_contract"]), c(r["net_lo95"]), c(r["net_hi95"]), c(r["clean_net_if_never_wrong"]),
            pct(r["lapsed_share"]), r["reversed"], pct(r["return_per_capital_hour"]), r["verdict"]))


def run(ticks, history, say, minutes=10.0, boots=1000, seed=7, as_json=False):
    L = _live_entry()
    games, au = L.load(ticks, history)
    out = {"minutes": minutes, "audit": au, "cells": {}}
    say("RESULT audit: events=%d no_state=%d outcomes=%d quote_rows=%d games_joined=%d" % (
        au.get("events", 0), au.get("no_state", 0), au.get("outcomes", 0), au.get("quote_rows", 0), len(games)))
    say("RESULT rule: last %g min, need = max(floor, ceil(Z*sd*sqrt(min_left))), headline Z=%g, latency %gs, hold to settlement, buy at ask" % (
        minutes, Z_DEFAULT, LAT_DEFAULT))
    rng = random.Random(seed)
    for z in Z_GRID:
        calls, cn = calls_for(games, minutes, z)
        if z == Z_DEFAULT:
            say("RESULT calls (Z=%g): games=%d decided=%d never_decided=%d no_table=%d no_frac=%d no_market=%d" % (
                z, cn["games"], len(calls), cn["never"], cn["no_table"], cn["no_frac"], cn["no_market"]))
            out["calls"] = dict(cn, decided=len(calls))
        for lat in LAT_GRID:
            tr, dn = trades_for(calls, lat)
            if z == Z_DEFAULT and lat == LAT_DEFAULT:
                say("RESULT tradeable (Z=%g, %gs): trades=%d unresolved=%d no_book=%d ask_at_100c=%d" % (z, lat, len(tr), dn["unresolved"], dn["no_book"], dn["ask_at_100"]))
                for lg in sorted({x["league"] for x in tr}):
                    r = summarize([x for x in tr if x["league"] == lg], rng, boots)
                    out["cells"]["%s|%g|%g" % (lg, z, lat)] = r
                    line("league=%s" % lg, r, say)
            r = summarize(tr, rng, boots)
            out["cells"]["ALL|%g|%g" % (z, lat)] = r
            line("pooled Z=%g latency=%gs" % (z, lat), r, say)
    head = out["cells"].get("ALL|%g|%g" % (Z_DEFAULT, LAT_DEFAULT), {})
    out["verdict"] = head.get("verdict", "COLLECTING")
    say("RESULT VERDICT (pooled, Z=%g, %gs): %s  (CANDIDATE needs %d+ resolved calls, bootstrap lower end above 0 and the wrong-call upper bound under breakeven; it only "
        "earns a longer look, never an order)" % (Z_DEFAULT, LAT_DEFAULT, out["verdict"], MIN_PASS_CALLS))
    if as_json:
        say(json.dumps(out, default=str, sort_keys=True))
    return out


def main(argv=None, say=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"))
    ap.add_argument("--history-db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--minutes", type=float, default=10.0, help="only calls made in the last N minutes of the game")
    ap.add_argument("--boots", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not os.path.exists(a.ticks):
        say("RESULT no recorder file at the given path: COLLECTING")
        return 0
    run(a.ticks, a.history_db, say, a.minutes, a.boots, a.seed, a.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
