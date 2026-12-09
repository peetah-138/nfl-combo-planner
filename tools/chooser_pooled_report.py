#!/usr/bin/env python3
"""Graduated chooser PR 2 (measure only): what do ALL leagues' scored chooser rows say together about whether an action beats HOLD?

Reads the `chooser_shadow` table the engine fills while it watches (nothing that buys, sells, hedges or sizes reads this report or the posterior it
prints, and nothing here changes a decision). Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is
counts, cents per contract of payout (after fees) and probabilities only: no dollar amounts, no balances.

Uses the ENGINE's own `chooser_posterior` (loaded from a throwaway copy of nfl_combo_planner.py beside tools/, so there is one copy of the maths):
a normal-normal model with a zero prior (+/- 10 cents; the old rule is the baseline), the pooled mean plus each league's offset shrunk toward the
pool (tau 5 cents; a league's own data counts only when its offset is more than 2 standard deviations from the pool), bets of one league-day
counted as one correlated cluster, and unacted (model-valued) rows lowered by the fill gap measured on the rows where the chooser really acted.
Each bet is valued by its late-game gain (`gain_late_c`) when it has one, else the settled 0/1 gain (`gain_c`). In-play combo rows only; full-slate
tickets never count.

Usage: python3 tools/chooser_pooled_report.py [--db ~/combowatch/combo_history.db] [--engine path/to/nfl_combo_planner.py]
Ends with RESULT lines: chooser_pooled_counts, one chooser_pooled_post per action, one chooser_pooled_league per action and league, then chooser_outcome_total and chooser_outcome_class per action and group (acted | counterfactual): what kind of outcome each sell, cut or hedge was (profit locked, loss shrunk, upside given up, a cut that then won, a hold into a loss), with log growth and the worst loss beside the mean.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import math
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_PATH = HERE.parent / "nfl_combo_planner.py"
ACTIONS = ("SELL", "CUT", "HEDGE", "DOUBLE_DOWN")


def load_engine(path=None):
    """(engine module, cleanup): a throwaway copy, so nothing is created beside the real file. Raises when it cannot load."""
    src = pathlib.Path(path or ENGINE_PATH)
    if not src.is_file():
        raise FileNotFoundError("engine file not found")
    tmp = tempfile.mkdtemp(prefix="cpr_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    home = os.environ.get("COMBOWATCH_HOME")
    os.environ["COMBOWATCH_HOME"] = tempfile.mkdtemp(prefix="cpr_home_")   # never the real settings or history
    spec = importlib.util.spec_from_file_location("chooser_pooled_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["chooser_pooled_engine_copy"] = mod
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        if home is None:
            os.environ.pop("COMBOWATCH_HOME", None)
        else:
            os.environ["COMBOWATCH_HOME"] = home

    def cleanup():
        sys.modules.pop("chooser_pooled_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
    return mod, cleanup


def load(db_path):
    """(scored in-play combo rows as dicts, full-slate tickets as a set). A missing table is empty; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        rows = []
        if "chooser_shadow" in have:
            cols = {r[1] for r in con.execute("pragma table_info(chooser_shadow)")}
            opt = ", ".join(c if c in cols else "null as " + c for c in ("gain_late_c", "late_c", "cost_c", "held_c", "chooser_c"))
            rows = [dict(r) for r in con.execute(
                "select ts, ticker, league, would_do, rules_did, gain_c, %s, acted, rule_v, live from chooser_shadow "
                "where scored=1 and kind='combo' and live=1 order by ts" % opt)]
        fs = {r[0] for r in con.execute("select market from fullslate_claim where market is not null and market != ''")} if "fullslate_claim" in have else set()
        if "panel" in have:                          # the engine's second witness for a full-slate ticket
            try:
                for r in con.execute("select body from panel where mode='real#fs'"):
                    for c in json.loads(r[0]).get("items", []):
                        if c.get("market") and c.get("state") in ("buying", "bought", "check"):
                            fs.add(c["market"])
            except (sqlite3.Error, ValueError, TypeError, AttributeError):
                pass
        return rows, fs
    finally:
        con.close()


def _num(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return float(x) if math.isfinite(x) else None


CLASSES = ("a_locked_profit", "b_shrank_loss", "c_sold_into_win", "d_cut_then_won", "e_held_into_loss", "x_other")
CLASS_TEXT = {
    "a_locked_profit": "sold above cost and holding was no better (a profit locked)",
    "b_shrank_loss": "sold at a loss and holding lost more (a loss avoided or shrunk)",
    "c_sold_into_win": "sold above cost but holding would have paid more (upside given up, still a profit)",
    "d_cut_then_won": "sold at or under cost and the position then won (a real cost)",
    "e_held_into_loss": "the rules held, the position lost, and a sale would have lost less (the chooser's sale was the better call)",
    "x_other": "sold at or under cost and holding lost less (a worse sale, no win)"}


def classify(r):
    """PURE. One in-play episode (the chooser's action vs HOLD) -> (class, sale_cents, hold_cents) or None when a value is unknown. Cents per
    contract of payout after fees: sale = what the action returned minus the cost, hold = what holding returned (late-game value when there is
    one, else the settled 0/100) minus the cost. The classes are exclusive: e first (rules held through to a loss a sale would have shrunk),
    then a / c (a profitable sale: a = holding no better, c = holding paid more), then b / d / x (a sale at or under cost: b = holding lost
    more, d = holding won, x = holding lost less)."""
    cost, sale = _num(r.get("cost_c")), _num(r.get("chooser_c"))
    hold = _num(r.get("late_c"))
    hold = _num(r.get("held_c")) if hold is None else hold
    if cost is None or sale is None or hold is None or cost <= 0:
        return None
    sp, hp = sale - cost, hold - cost
    if not r.get("acted") and r.get("rules_did") == "HOLD" and hp < 0 and sp > hp:
        return "e_held_into_loss", sp, hp
    if sp > 0:
        return ("a_locked_profit" if hp <= sp else "c_sold_into_win"), sp, hp
    if hp < sp:
        return "b_shrank_loss", sp, hp
    return ("d_cut_then_won" if hp > 0 else "x_other"), sp, hp


def _growth(value, cost):
    """log(1 + return on the stake): the value over the cost, with a floor of half a cent so a total loss is a big negative, not minus infinity."""
    return math.log(max(value, 0.5) / cost)


def outcome_summary(rows, skip=None):
    """PURE. {(action, group): {"n", "classes": {class: [n, sale_sum, hold_sum]}, "mean_action", "mean_hold", "mean_diff", "log_action", "log_hold",
    "worst_action", "worst_hold", "unvalued"}} for SELL / CUT / HEDGE, group "acted" (the chooser really acted) or "counterfactual" (the rules did
    something else and the chooser's action is the recorded alternative). One episode per bet and action: its first row, a real acted row first."""
    pick = {}
    for r in sorted([r for r in rows if isinstance(r, dict)], key=lambda r: _num(r.get("ts")) or 0.0):
        a, tk = r.get("would_do"), r.get("ticker")
        if a not in ("SELL", "CUT", "HEDGE") or r.get("rules_did") == a or (skip and tk in skip):
            continue
        k = (tk, a)
        if k not in pick or (r.get("acted") and not pick[k].get("acted")):
            pick[k] = r
    out = {}
    for (tk, a), r in pick.items():
        g = "acted" if r.get("acted") else "counterfactual"
        d = out.setdefault((a, g), {"n": 0, "classes": {c: [0, 0.0, 0.0] for c in CLASSES}, "unvalued": 0, "_s": [], "_h": [], "_ls": [], "_lh": []})
        c = classify(r)
        if c is None:
            d["unvalued"] += 1
            continue
        cl, sp, hp = c
        cost = _num(r.get("cost_c"))
        d["n"] += 1
        d["classes"][cl][0] += 1
        d["classes"][cl][1] += sp
        d["classes"][cl][2] += hp
        d["_s"].append(sp)
        d["_h"].append(hp)
        d["_ls"].append(_growth(sp + cost, cost))
        d["_lh"].append(_growth(hp + cost, cost))
    for d in out.values():
        n = d["n"]
        m = lambda xs: (sum(xs) / len(xs)) if xs else None
        d["mean_action"], d["mean_hold"] = m(d["_s"]), m(d["_h"])
        d["mean_diff"] = None if not n else d["mean_action"] - d["mean_hold"]
        d["log_action"], d["log_hold"] = m(d["_ls"]), m(d["_lh"])
        d["worst_action"], d["worst_hold"] = (min(d["_s"]) if n else None), (min(d["_h"]) if n else None)
        for k in ("_s", "_h", "_ls", "_lh"):
            del d[k]
    return out


def _c(v):
    return "n/a" if v is None or not math.isfinite(v) else "%+.1f" % v


def render(E, rows, fs):
    valued = [r for r in rows if _num(r.get("gain_late_c")) is not None or _num(r.get("gain_c")) is not None]
    late = [r for r in valued if _num(r.get("gain_late_c")) is not None]
    L = ["== do the chooser's actions beat HOLD? all leagues pooled, leagues shrunk toward the pool (cents per contract of payout, after fees) ==",
         "  scored in-play combo rows: %d (with a value %d, with a late-game value %d)" % (len(rows), len(valued), len(late))]
    res = {}
    for a in ACTIONS:
        ar = [r for r in valued if r.get("would_do") == a]
        res[a] = E.chooser_posterior(ar, a, skip=fs)
    for a in ACTIONS:
        p = res[a]
        if not p["n"]:
            L.append("  %s: no episodes yet (prior only)" % a)
            continue
        L.append("  %s pooled: %d episodes on %d league-days, %s +/- %.1f cents, chance it beats HOLD %.2f, fill gap %s cents from %d acted pairs" % (
            a, p["n"], p["clusters"], _c(p["mean"]), p["sd"], p["p"], _c(p["fill_gap_c"]), p["fill_n"]))
        for lg, v in sorted(p["leagues"].items()):
            L.append("    %s: %d episodes (%d league-days), own average %s, shrunk %s +/- %.1f, offset %+.1f sd -> %s" % (
                lg, v["n"], v["clusters"], _c(v["raw_mean"]), _c(v["mean"]), v["sd"], v["z"], "own data" if v["own"] else "pooled"))
    L.append("RESULT chooser_pooled_counts rows=%d valued=%d late=%d" % (len(rows), len(valued), len(late)))
    for a in ACTIONS:
        p = res[a]
        L.append("RESULT chooser_pooled_post action=%s episodes=%d clusters=%d mean_cents=%s sd_cents=%.1f p_beats_hold=%.2f fill_gap_cents=%s" % (
            a, p["n"], p["clusters"], _c(p["mean"]), p["sd"], p["p"], _c(p["fill_gap_c"])))
        for lg, v in sorted(p["leagues"].items()):
            L.append("RESULT chooser_pooled_league action=%s league=%s episodes=%d own_mean_cents=%s shrunk_cents=%s own_data=%d" % (
                a, lg, v["n"], _c(v["raw_mean"]), _c(v["mean"]), 1 if v["own"] else 0))
    oc = outcome_summary(rows, skip=fs)
    L.append("== what kind of outcome was each sell, cut or hedge? (cents per contract of payout after fees; log growth = mean of log(1 + return on the stake)) ==")
    for c in CLASSES:
        L.append("  %s: %s" % (c, CLASS_TEXT[c]))
    for (a, g), d in sorted(oc.items()):
        L.append("  %s %s: %d valued episodes (%d unvalued), action %s c, hold %s c, difference %s c, log growth action %s vs hold %s, worst loss action %s vs hold %s c" % (
            a, g, d["n"], d["unvalued"], _c(d["mean_action"]), _c(d["mean_hold"]), _c(d["mean_diff"]),
            "n/a" if d["log_action"] is None else "%+.3f" % d["log_action"], "n/a" if d["log_hold"] is None else "%+.3f" % d["log_hold"],
            _c(d["worst_action"]), _c(d["worst_hold"])))
        for c in CLASSES:
            n, sa, sh = d["classes"][c]
            if n:
                L.append("    %s: %d episodes, action %s c, hold %s c" % (c, n, _c(sa / n), _c(sh / n)))
    for (a, g), d in sorted(oc.items()):
        L.append("RESULT chooser_outcome_total action=%s group=%s episodes=%d unvalued=%d action_cents=%s hold_cents=%s diff_cents=%s log_action=%s log_hold=%s worst_action_cents=%s worst_hold_cents=%s" % (
            a, g, d["n"], d["unvalued"], _c(d["mean_action"]), _c(d["mean_hold"]), _c(d["mean_diff"]),
            "n/a" if d["log_action"] is None else "%+.3f" % d["log_action"], "n/a" if d["log_hold"] is None else "%+.3f" % d["log_hold"],
            _c(d["worst_action"]), _c(d["worst_hold"])))
        for c in CLASSES:
            n, sa, sh = d["classes"][c]
            L.append("RESULT chooser_outcome_class action=%s group=%s class=%s episodes=%d action_cents=%s hold_cents=%s" % (
                a, g, c, n, _c(sa / n) if n else "n/a", _c(sh / n) if n else "n/a"))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--engine", default=None, help="engine file to load (default: nfl_combo_planner.py beside tools/)")
    a = ap.parse_args(argv)
    try:
        rows, fs = load(a.db)
    except sqlite3.Error as e:
        print("could not read the history file (read-only): %s" % e)
        return 1
    try:
        E, cleanup = load_engine(a.engine)
    except Exception as e:
        print("could not load the engine's posterior: %s" % e)
        return 1
    try:
        try:                                         # the engine's own skip set adds the held tickets automation must not sell
            known, frozen = E.fs_frozen()
            fs = set(fs) | set(known) | set(frozen)
        except Exception:
            pass
        print(render(E, rows, fs))
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
