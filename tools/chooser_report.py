#!/usr/bin/env python3
"""Per-combo action chooser, record-only: would the chooser's pick (hold / sell / hedge / cut) have beaten what the rules did?

Reads the `chooser_shadow`, `chooser_edge` and `chooser_exposure` tables the engine fills while it watches (PR A: nothing here or in the
engine acts on them). Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, cents per
contract of payout (after fees) and percents only, never a dollar amount.

Only rows where the chooser and the rules DISAGREE count toward the gate, and only the FIRST such row of each bet (one bet is one episode;
its later ten-minute rows are near copies and would inflate t). The oldest 70% train, the newest 30% hold out; QUALIFIES needs 20+ episodes
(10+ train, 3+ holdout), both slices gaining, t >= 2 and a bootstrap low end above 0 cents, AND the same on a FIXED holdout (a bet is holdout or train once, by a hash of its id), AND on a second fixed holdout split by game day (league plus local date, so a whole day is train or holdout; 2+ holdout days, holdout mean at least one standard error above 0). Anything unreadable is COLLECTING.

Usage: python3 tools/chooser_report.py [--db ~/combowatch/combo_history.db] [--min-n 20]
Ends with RESULT lines: chooser_counts, chooser_gain, chooser_verdict (COLLECTING | QUALIFIES | FAILS).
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
import hashlib
import datetime as dt

ACTIONS = ("HOLD", "SELL", "HEDGE", "CUT")
MIN_N, TRAIN_MIN, HOLD_MIN, T_BAR, HOLDOUT, BOOT_N, BOOT_PCT = 20, 10, 3, 2.0, 0.30, 1000, 0.05
DAY_SALT, HOLD_DAYS, SE_MULT, DAY_CUTOVER_S = "chooser-fixed-holdout-day-v1", 2, 1.0, 6 * 3600     # (#238) twin of the engine's day split
FIXED_PCT, FIXED_SALT = 30, "chooser-fixed-holdout-v1"     # (#236) twin of the engine's CH_FIXED: 30 of every 100 bets, by a hash of the bet's id


def fixed_bucket(ticker):
    """Twin of the engine's chooser_fixed_bucket: 0..99 from sha256 of the id, None for a bet with no usable id."""
    if not isinstance(ticker, str) or not ticker.strip():
        return None
    return int(hashlib.sha256((FIXED_SALT + "|" + ticker).encode("utf-8")).hexdigest()[:12], 16) % 100


def load(db_path):
    """(shadow rows, edge rows, exposure rows) as dicts. A missing table is an empty list; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        return tuple([dict(r) for r in con.execute("select * from %s order by ts" % t)] if t in have else []
                     for t in ("chooser_shadow", "chooser_edge", "chooser_exposure"))
    finally:
        con.close()


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return float(x) if math.isfinite(x) else None


def low_end(xs, seed, n=BOOT_N):
    """5th percentile of a seeded bootstrap of the mean (deterministic, same as the engine's); -inf with fewer than 2 values."""
    xs = [x for x in xs if math.isfinite(x)]
    if len(xs) < 2:
        return -math.inf
    rng = random.Random(zlib.crc32(seed.encode()))
    k = len(xs)
    means = sorted(sum(rng.choices(xs, k=k)) / k for _ in range(n))
    return means[int(BOOT_PCT * (n - 1))]


def day_key(league, ts):
    """Twin of the engine's chooser_day_key: league plus the US Eastern calendar date (6 a.m. cutover) of the bet's first disagreeing row; None when unusable."""
    try:
        if not isinstance(league, str) or not league.strip() or isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts):
            return None
        try:
            from zoneinfo import ZoneInfo
            zone = ZoneInfo("America/New_York")
        except Exception:
            zone = dt.timezone(dt.timedelta(hours=-5))
        return league.strip() + "|" + dt.datetime.fromtimestamp(ts - DAY_CUTOVER_S, tz=zone).date().isoformat()
    except Exception:
        return None


def day_bucket(league, ts):
    k = day_key(league, ts)
    return None if k is None else int(hashlib.sha256((DAY_SALT + "|" + k).encode("utf-8")).hexdigest()[:12], 16) % 100


def gate(rows, group=None, min_n=MIN_N):
    """Pure, standalone twin of the engine's chooser_gate_rows. Returns a dict (cents per contract) with `verdict`."""
    out = {"verdict": "COLLECTING", "n": 0, "train_n": 0, "hold_n": 0, "agree": 0, "mean": None, "train_mean": None,
           "hold_mean": None, "t": None, "boot_low": None, "by": {}, "fx_train_n": 0, "fx_hold_n": 0, "fx_none": 0,
           "fx_train_mean": None, "fx_hold_mean": None, "fx_t": None,
           "dy_train_n": 0, "dy_hold_n": 0, "dy_hold_days": 0, "dy_none": 0, "dy_hold_mean": None}
    first, agree, dayat = {}, 0, {}
    for r in sorted([r for r in rows if isinstance(r, dict)], key=lambda r: _num(r.get("ts")) or 0.0):
        g, ts = _num(r.get("gain_c")), _num(r.get("ts"))
        if g is None or ts is None or (group and group != "all" and (r.get("league") or "?") != group):
            continue
        if r.get("would_do") not in ACTIONS or r.get("rules_did") not in ACTIONS:
            continue
        if r["would_do"] == r["rules_did"]:
            agree += 1
            continue
        dayat.setdefault(r.get("ticker"), (ts, r.get("league")))     # (#238) game day and league from the FIRST disagreeing row; a sale never moves them
        if r.get("acted"):     # a real live chooser sale replaces the bet's earlier model-valued row (as the engine's gate does)
            first[r.get("ticker")] = (ts, g, r.get("league") or "?", r["would_do"])
        else:
            first.setdefault(r.get("ticker"), (ts, g, r.get("league") or "?", r["would_do"]))
    out["agree"] = agree
    xs = sorted(first.values())
    n = len(xs)
    cut = min(int(n * (1 - HOLDOUT)), max(n - 1, 0)) if n else 0
    train, hold = [x[1] for x in xs[:cut]], [x[1] for x in xs[cut:]]
    out.update(n=n, train_n=len(train), hold_n=len(hold), mean=(sum(x[1] for x in xs) / n) if n else None,
               train_mean=(sum(train) / len(train)) if train else None, hold_mean=(sum(hold) / len(hold)) if hold else None)
    for _, g, lg, act in xs:
        out["by"].setdefault((lg, act), []).append(g)
    if len(train) >= 2:
        sd, m = statistics.stdev(train), sum(train) / len(train)
        out["t"] = (m / (sd / math.sqrt(len(train)))) if sd > 0 else (math.inf if m > 0 else -math.inf if m < 0 else 0.0)
    if n >= 2:
        out["boot_low"] = low_end([x[1] for x in xs], "chooser|%s" % group)
    if n < min_n or len(hold) < HOLD_MIN or len(train) < TRAIN_MIN:
        return out
    checks = (out["train_mean"] > 0, out["t"] is not None and out["t"] >= T_BAR, out["hold_mean"] > 0,
              out["boot_low"] is not None and out["boot_low"] > 0)
    if not all(checks):
        out["verdict"] = "FAILS"
        return out
    out["verdict"] = "COLLECTING"       # (#236) a pass also needs the FIXED holdout (assigned once by the bet's id hash); too small stays COLLECTING
    ftr, fho = [], []
    for tk, x in first.items():
        b = fixed_bucket(tk)
        if b is None:
            out["fx_none"] += 1
        elif b < FIXED_PCT:
            fho.append(x[1])
        else:
            ftr.append(x[1])
    out.update(fx_train_n=len(ftr), fx_hold_n=len(fho), fx_train_mean=(sum(ftr) / len(ftr)) if ftr else None,
               fx_hold_mean=(sum(fho) / len(fho)) if fho else None)
    if len(ftr) >= 2:
        fsd, fm = statistics.stdev(ftr), sum(ftr) / len(ftr)
        out["fx_t"] = (fm / (fsd / math.sqrt(len(ftr)))) if fsd > 0 else (math.inf if fm > 0 else -math.inf if fm < 0 else 0.0)
    if len(fho) < HOLD_MIN or len(ftr) < TRAIN_MIN:
        return out
    fchecks = (out["fx_train_mean"] > 0, out["fx_t"] is not None and out["fx_t"] >= T_BAR, out["fx_hold_mean"] > 0)
    if not all(fchecks):
        out["verdict"] = "FAILS"
        return out
    out["verdict"] = "COLLECTING"       # (#238) and a pass also needs the by-game-day holdout (a whole league-day is train or holdout)
    dtr, dho, ddays = [], [], set()
    try:
        for tk, x in first.items():
            dts_, dlg = dayat.get(tk, (None, None))
            b = day_bucket(dlg, dts_)
            if b is None:
                out["dy_none"] += 1        # no league (or no time): left out of both sides, as in the engine
            elif b < FIXED_PCT:
                dho.append(x[1])
                ddays.add(day_key(dlg, dts_))
            else:
                dtr.append(x[1])
    except Exception:
        return out                         # fail closed: COLLECTING
    out.update(dy_train_n=len(dtr), dy_hold_n=len(dho), dy_hold_days=len(ddays), dy_hold_mean=(sum(dho) / len(dho)) if dho else None)
    if len(dho) < HOLD_MIN or len(dtr) < TRAIN_MIN or len(ddays) < HOLD_DAYS:
        return out
    dsd, dm = statistics.stdev(dtr), sum(dtr) / len(dtr)
    dt_ = (dm / (dsd / math.sqrt(len(dtr)))) if dsd > 0 else (math.inf if dm > 0 else -math.inf if dm < 0 else 0.0)
    hm, hse = sum(dho) / len(dho), statistics.stdev(dho) / math.sqrt(len(dho))
    out["verdict"] = "QUALIFIES" if (dm > 0 and dt_ >= T_BAR and hm > 0 and hm >= SE_MULT * hse) else "FAILS"
    return out


def _c(v):
    return "n/a" if v is None or not math.isfinite(v) else "%+.1f" % v


def _rv(v):
    return "na" if v is None or not math.isfinite(v) else "%.2f" % v


def render(rows, edges, expos, min_n=MIN_N):
    rows = [r for r in rows if r.get("kind") != "hedge_unknown"]   # an unknown-fill hedge marker is not a decision row: it must not move the HEDGE or disagree counts
    g = gate(rows, None, min_n)
    scored = [r for r in rows if r.get("scored") == 1]
    unscored = [r for r in scored if _num(r.get("gain_c")) is None]
    acts = {a: sum(1 for r in rows if r.get("would_do") == a) for a in ACTIONS}
    did = {a: sum(1 for r in rows if r.get("rules_did") == a) for a in ACTIONS}
    disagree = sum(1 for r in rows if r.get("would_do") in ACTIONS and r.get("would_do") != r.get("rules_did"))
    e_open = [_num(e.get("edge_c")) for e in edges]
    e_open = [x for x in e_open if x is not None]
    e_pos = [e for e in edges if (_num(e.get("edge_c")) or 0) > 0 and _num(e.get("gain_c")) is not None]
    L = ["== per-combo action chooser (record-only; cents per contract of payout, after fees; pooled over every league, for information only) ==",
         "  rows: %d (scored %d, scored but a value unknown %d); chooser would: %s" % (
             len(rows), len(scored), len(unscored), ", ".join("%s %d" % (a, acts[a]) for a in ACTIONS)),
         "  the rules did: %s; the two disagreed on %d rows" % (", ".join("%s %d" % (a, did[a]) for a in ACTIONS), disagree),
         "  disagreeing bets with a result (first row of each bet): %d (agreeing scored rows left out: %d)" % (g["n"], g["agree"])]
    if g["n"]:
        L.append("  chooser minus rules: %s cents per contract on average, bootstrap low end %s cents" % (_c(g["mean"]), _c(g["boot_low"])))
        L.append("    oldest 70%% (%d): %s cents, t %s;   newest 30%% (%d): %s cents" % (
            g["train_n"], _c(g["train_mean"]), "n/a" if g["t"] is None else ("%.2f" % g["t"] if math.isfinite(g["t"]) else "inf"),
            g["hold_n"], _c(g["hold_mean"])))
        for (lg, act) in sorted(g["by"]):
            v = g["by"][(lg, act)]
            L.append("    %s, chooser wanted %s: %d bets, %s cents on average" % (lg, act, len(v), _c(sum(v) / len(v))))
        L.append("    fixed holdout (30%% of bets by a hash of the bet id, never moves): train %d bets %s cents;  holdout %d bets %s cents;  no id (left out) %d" % (
            g["fx_train_n"], _c(g["fx_train_mean"]), g["fx_hold_n"], _c(g["fx_hold_mean"]), g["fx_none"]))
        L.append("    by game day (a whole league-day is train or holdout): train %d bets;  holdout %d bets over %d days, %s cents;  no day (left out) %d" % (
            g["dy_train_n"], g["dy_hold_n"], g["dy_hold_days"], _c(g["dy_hold_mean"]), g["dy_none"]))
    else:
        L.append("  no disagreeing bets with a result yet")
    L.append("  verdict: %s (needs %d bets, 10+ in the oldest 70%%, 3+ in the newest 30%%, both gaining, t >= 2, bootstrap low end > 0)"
             % (g["verdict"], min_n))
    L.append("== more value than the ask (the model's chance minus the board price minus the fee; observation only, nothing buys) ==")
    L.append("  notes: %d, with edge above 0: %d, mean edge %s cents; of the %d above 0 with a result, realized %s cents on average" % (
        len(edges), sum(1 for x in e_open if x > 0), _c(sum(e_open) / len(e_open) if e_open else None), len(e_pos),
        _c(sum(e["gain_c"] for e in e_pos) / len(e_pos) if e_pos else None)))
    if not edges:
        L.append("  why no edge rows: none were ever written. A note needs the model's chance AND a board price strictly between 0 and 1 for a "
                 "pick; %d of %d shadow rows say there was nothing to compare with and %d of %d have no score for a pick still to play "
                 "(the engine counts each skip by reason in memory and prints it hourly: 'chooser: edge notes skipped')." % (
                     sum(1 for r in rows if "no real offer" in str(r.get("reason") or "")), len(rows),
                     sum(1 for r in rows if "no score" in str(r.get("reason") or "")), len(rows)))
    L.append("== shadow rows by reason x live (1 = a game in play) ==")
    by = {}
    for r in rows:
        k = (str(r.get("reason") or "(none)"), "live" if r.get("live") else "not live")
        by[k] = by.get(k, 0) + 1
    for (why, lv), n in sorted(by.items(), key=lambda kv: (-kv[1], kv[0])):
        L.append("  %5d  %-9s %s" % (n, lv, why))
    if not by:
        L.append("  none yet")
    L.append("== exposure snapshots (shares of the open stake, no amounts) ==")
    if expos:
        last = expos[-1]
        L.append("  snapshots: %d; latest: %s open, %s live, top pick %s%%, top game %s%%, combos sharing a pick %s, at risk %s%% of bankroll" % (
            len(expos), last.get("n_open"), last.get("n_live"), _rv(_num(last.get("top_leg_pct"))), _rv(_num(last.get("top_game_pct"))),
            last.get("shared_combos"), _rv(_num(last.get("at_risk_pct")))))
    else:
        L.append("  none yet")
    probe = sum(1 for r in scored if r.get("bid_src") == "probe")
    L.append("  scored rows by where the bid came from: probe quote %d, real offer or older row %d (gate evidence from probe quotes: %s%%)" % (
        probe, len(scored) - probe, "n/a" if not scored else "%.0f" % (100.0 * probe / len(scored))))
    L.append("RESULT chooser_bid_src scored=%d probe=%d real=%d" % (len(scored), probe, len(scored) - probe))
    L.append("RESULT chooser_counts rows=%d scored=%d unscored=%d hold=%d sell=%d hedge=%d cut=%d disagree=%d edge_notes=%d edge_pos=%d exposure=%d"
             % (len(rows), len(scored), len(unscored), acts["HOLD"], acts["SELL"], acts["HEDGE"], acts["CUT"], disagree, len(edges),
                sum(1 for x in e_open if x > 0), len(expos)))
    L.append("RESULT chooser_gain n=%d agree=%d mean_cents=%s boot_low_cents=%s train_cents=%s hold_cents=%s"
             % (g["n"], g["agree"], _rv(g["mean"]), _rv(g["boot_low"]), _rv(g["train_mean"]), _rv(g["hold_mean"])))
    L.append("RESULT chooser_verdict %s" % g["verdict"])
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--min-n", type=int, default=MIN_N)
    a = ap.parse_args(argv)
    try:
        rows, edges, expos = load(a.db)
    except sqlite3.Error as e:
        print("could not read the history file (read-only): %s" % e)
        return 1
    print(render(rows, edges, expos, max(1, a.min_n)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
