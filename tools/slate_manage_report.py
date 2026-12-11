#!/usr/bin/env python3
"""Slate PR 4a (record-only): would the per-combo chooser's action have beaten HOLDING on the held pieces of the weekly slate?

Reads the `slate_manage_shadow` table the engine fills while it watches (nothing that buys, sells, hedges or sizes reads it). Opens the
history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, cents per contract of payout (after fees)
and ratios only: no dollar amounts, no balances.

Each row is one chooser verdict (HOLD / SELL / CUT / HEDGE / DOUBLE_DOWN) for a held slate piece, with the slate's view of it. At
settlement the row is scored "what the chooser's action earned minus what holding earned", net of fees. The gate is the ENGINE's own
`chooser_gate_rows` (loaded from a throwaway copy of nfl_combo_planner.py beside tools/, so there is one copy of the rules), run per league
and per action at the same bar the live gate uses (hedge and double down stricter: t >= 3 and 30 episodes), 3+ different days, one episode
per bet, oldest 70% train / newest 30% hold out. Full-slate tickets (read from `fullslate_claim`, the panel's full-slate items and the engine's `fs_frozen`) never count; unacted loss-cut rows are all
dropped here (fail closed: the app's own gate line uses the live loss-cut bar). Anything unreadable is COLLECTING.
The per-game lines are exploratory counts and averages (a game is a cluster), never a verdict.

Usage: python3 tools/slate_manage_report.py [--db ~/combowatch/combo_history.db] [--engine path/to/nfl_combo_planner.py]
Ends with RESULT lines: slate_manage_counts, slate_manage_gain, slate_manage_hold_share, slate_manage_verdict (COLLECTING | QUALIFIES | FAILS, the best of any league/action).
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
    tmp = tempfile.mkdtemp(prefix="smr_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    home = os.environ.get("COMBOWATCH_HOME")
    os.environ["COMBOWATCH_HOME"] = tempfile.mkdtemp(prefix="smr_home_")   # never the real settings or history
    spec = importlib.util.spec_from_file_location("slate_manage_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["slate_manage_engine_copy"] = mod
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        if home is None:
            os.environ.pop("COMBOWATCH_HOME", None)
        else:
            os.environ["COMBOWATCH_HOME"] = home

    def cleanup():
        sys.modules.pop("slate_manage_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
    return mod, cleanup


def load(db_path):
    """(slate rows, full-slate tickers) as dicts / a set. A missing table is empty; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        rows = [dict(r) for r in con.execute("select * from slate_manage_shadow order by ts")] if "slate_manage_shadow" in have else []
        fs = {r[0] for r in con.execute("select market from fullslate_claim where market is not null and market != ''")} if "fullslate_claim" in have else set()
        if "panel" in have:                          # the engine's second witness for a full-slate ticket (`fs_identity` reads it too)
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


def _c(v):
    return "n/a" if v is None or not math.isfinite(v) else "%+.1f" % v


def _rv(v):
    return "na" if v is None or not math.isfinite(v) else "%.2f" % v


def game_of(r):
    """The cluster a row belongs to: its first game (a bet and a combo sharing a game are one cluster)."""
    g = str(r.get("games") or "").split()
    return g[0] if g else "?"


def render(E, rows, fs):
    scored = [r for r in rows if r.get("scored") == 1]
    with_gain = [r for r in scored if _num(r.get("gain_c")) is not None]
    acts = {a: sum(1 for r in rows if r.get("would_do") == a) for a in ("HOLD",) + ACTIONS}
    leagues = sorted({r["league"] for r in with_gain if r.get("league") and r.get("live")})
    gates = {(lg, a): E.slate_manage_gate_rows(with_gain, lg, a, fs) for lg in leagues for a in ACTIONS}
    L = ["== slate management by the per-combo chooser (record-only; cents per contract of payout, after fees; chooser's action minus holding) ==",
         "  rows: %d (scored %d, scored with a value %d); the chooser said: %s" % (
             len(rows), len(scored), len(with_gain), ", ".join("%s %d" % (a, acts[a]) for a in ("HOLD",) + ACTIONS)),
         "  games covered by the slate's own plan (latest row of each piece): %s" % (
             ", ".join("%s %s of %s" % (lg, c, n) for lg, (c, n) in sorted(
                 {r.get("slate_lg") or "?": (r.get("covered_n"), r.get("games_n")) for r in rows if r.get("games_n")}.items())) or "none yet")]
    for (lg, a), g in sorted(gates.items()):
        if g["n"] or g["verdict"] != "COLLECTING":
            L.append("  %s, chooser wanted %s: %s, %d episodes of %d needed, %d of %d days, %s cents on average, bootstrap low end %s cents" % (
                lg, a, g["verdict"], g["n"], g["need"], g["days"], g["need_days"], _c(g.get("mean")), _c(g.get("boot_low"))))
    if not any(g["n"] for g in gates.values()):
        L.append("  no disagreeing bets with a result yet")
    # the live hold-back share (it only HOLDS BACK a chooser action on a slate piece; it never adds one): per league and action, then pooled for a league with no record
    pooled = {}
    try:
        for a_ in ACTIONS:
            h = E.slate_hold_frac(with_gain, a_, None, "COLLECTING", fs)
            pooled[a_] = h
        for (lg, a_), g in sorted(gates.items()):
            if g["n"] or g["verdict"] != "COLLECTING":
                h = E.slate_hold_frac(with_gain, a_, lg, g["verdict"], fs)
                L.append("  %s, chooser wanted %s: hold-back share %s" % (lg, a_, "n/a" if h is None else "%.0f%%" % (100.0 * h)))
    except Exception:
        pooled = {}
    L.append("  a league with no record yet is held back at the pooled share: %s" % (", ".join("%s %s" % (a_, "n/a" if h is None else "%.0f%%" % (100.0 * h)) for a_, h in sorted(pooled.items())) or "n/a"))
    L.append("== by game (exploratory, no verdict: scored rows where the chooser wanted something other than hold) ==")
    by = {}
    for r in with_gain:
        if r.get("would_do") in ACTIONS and r.get("live"):
            by.setdefault((r.get("league") or "?", game_of(r)), []).append(r["gain_c"])
    for (lg, gm), v in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:40]:
        L.append("  %s %s: %d rows, %s cents on average" % (lg, gm, len(v), _c(sum(v) / len(v))))
    if not by:
        L.append("  none yet")
    L.append("== chance drift and fill slippage vs the slate's plan (exploratory, no verdict, record only; chance: live minus planned; slippage: entry cost basis minus planned price, same for every row of one holding) ==")
    dr = [r for r in rows if _num(r.get("drift_q")) is not None or _num(r.get("slip_c")) is not None]
    for lg in sorted({r.get("slate_lg") or "?" for r in dr}):
        part = [r for r in dr if (r.get("slate_lg") or "?") == lg]
        dq = [r["drift_q"] for r in part if _num(r.get("drift_q")) is not None]
        dc = [r["slip_c"] for r in part if _num(r.get("slip_c")) is not None]
        L.append("  %s: %d rows; chance moved %s points on average (%d rows), fill slippage %s cents on average (%d rows)" % (
            lg, len(part), "n/a" if not dq else "%+.1f" % (100 * sum(dq) / len(dq)), len(dq), _c(sum(dc) / len(dc) if dc else None), len(dc)))
        for name, sel in (("paid above plan", lambda r: _num(r.get("slip_c")) is not None and r["slip_c"] > 0),
                          ("paid below plan", lambda r: _num(r.get("slip_c")) is not None and r["slip_c"] < 0)):
            g = [r["gain_c"] for r in with_gain if (r.get("slate_lg") or "?") == lg and sel(r) and r.get("would_do") in ACTIONS and r.get("live")]
            if g:
                L.append("    %s, chooser wanted an action: %d scored rows, %s cents on average" % (name, len(g), _c(sum(g) / len(g))))
    if not dr:
        L.append("  none yet")
    verdicts = [g["verdict"] for g in gates.values()]
    best = "QUALIFIES" if "QUALIFIES" in verdicts else "FAILS" if "FAILS" in verdicts else "COLLECTING"
    ns = [g["n"] for g in gates.values()]
    means = [g["mean"] for g in gates.values() if g.get("mean") is not None]
    L.append("RESULT slate_manage_counts rows=%d scored=%d valued=%d hold=%d sell=%d cut=%d hedge=%d double=%d groups=%d" % (
        len(rows), len(scored), len(with_gain), acts["HOLD"], acts["SELL"], acts["CUT"], acts["HEDGE"], acts["DOUBLE_DOWN"], len(gates)))
    L.append("RESULT slate_manage_gain episodes=%d best_mean_cents=%s" % (sum(ns), _rv(max(means)) if means else "na"))
    L.append("RESULT slate_reprice_counts rows=%d with_chance_drift=%d with_fill_slip=%d" % (
        len(dr), sum(1 for r in dr if _num(r.get("drift_q")) is not None), sum(1 for r in dr if _num(r.get("slip_c")) is not None)))
    L.append("RESULT slate_manage_hold_share " + (" ".join("%s=%s" % (a_, "na" if h is None else "%.0f%%" % (100.0 * h)) for a_, h in sorted(pooled.items())) or "na") + " (pooled, a league with no record; hold-back only)")
    L.append("RESULT slate_manage_verdict %s" % best)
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
        print("could not load the engine's gate: %s" % e)
        return 1
    try:
        try:                                         # the engine's own skip set adds the held tickets automation must not sell; offline the engine copy holds nothing, so this is the same call, never a guess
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
