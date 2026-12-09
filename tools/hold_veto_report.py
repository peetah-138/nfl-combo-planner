#!/usr/bin/env python3
"""Hold-veto PR 1 (record-only): when the OLD RULES sold (a smart sell or a loss cut) and the chooser's own numbers said holding was worth
more than that sale by more than the 5 cent margin, would holding have beaten the sale?

Reads the `hold_veto_shadow` table the engine fills while it watches (nothing that buys, sells, hedges or sizes reads it, and nothing is
vetoed: the sale already went out). Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts,
cents per contract of payout (after fees) and ratios only: no dollar amounts, no balances.

Each row is one rule sale where the chooser said hold. At settlement it is scored gain = what holding earned minus what the sale netted after
fees. The gate is the ENGINE's own `chooser_gate_rows` (loaded from a throwaway copy of nfl_combo_planner.py beside tools/, so there is one copy
of the rules) through `hold_veto_gate_rows`, per league, at the strict bar (30 episodes, t >= 3, 3+ different days, bootstrap low end above 0,
one episode per bet, oldest 70% train / newest 30% hold out, the fixed by-bet holdout and the fixed by-game-day holdout). Full-slate tickets
never count. Anything unreadable is COLLECTING. The by-rule lines are exploratory counts and averages, never a verdict.

Usage: python3 tools/hold_veto_report.py [--db ~/combowatch/combo_history.db] [--engine path/to/nfl_combo_planner.py]
Ends with RESULT lines: hold_veto_counts, hold_veto_gain, hold_veto_verdict (COLLECTING | QUALIFIES | FAILS, the best of any league).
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
RULES = ("smart sell", "loss cut")


def load_engine(path=None):
    """(engine module, cleanup): a throwaway copy, so nothing is created beside the real file. Raises when it cannot load."""
    src = pathlib.Path(path or ENGINE_PATH)
    if not src.is_file():
        raise FileNotFoundError("engine file not found")
    tmp = tempfile.mkdtemp(prefix="hvr_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    home = os.environ.get("COMBOWATCH_HOME")
    os.environ["COMBOWATCH_HOME"] = tempfile.mkdtemp(prefix="hvr_home_")   # never the real settings or history
    spec = importlib.util.spec_from_file_location("hold_veto_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["hold_veto_engine_copy"] = mod
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        if home is None:
            os.environ.pop("COMBOWATCH_HOME", None)
        else:
            os.environ["COMBOWATCH_HOME"] = home

    def cleanup():
        sys.modules.pop("hold_veto_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
    return mod, cleanup


def load(db_path):
    """(hold-veto rows, full-slate tickers) as dicts / a set. A missing table is empty; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        rows = [dict(r) for r in con.execute("select * from hold_veto_shadow order by ts")] if "hold_veto_shadow" in have else []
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


def render(E, rows, fs):
    scored = [r for r in rows if r.get("scored") == 1]
    with_gain = [r for r in scored if _num(r.get("gain_c")) is not None]
    leagues = sorted({r["league"] for r in with_gain if r.get("league") and r.get("live") and r.get("would_veto")})
    gates = {lg: E.hold_veto_gate_rows(with_gain, lg, fs) for lg in leagues}
    L = ["== would a chooser HOLD have beaten the old rules' sale? (record-only; cents per contract of payout, after fees; holding minus the sale) ==",
         "  rows: %d (scored %d, scored with a value %d); by rule: %s" % (
             len(rows), len(scored), len(with_gain), ", ".join("%s %d" % (k, sum(1 for r in rows if r.get("rule") == k)) for k in RULES))]
    for lg, g in sorted(gates.items()):
        L.append("  %s: %s, %d episodes of %d needed, %d of %d days, %s cents on average, bootstrap low end %s cents" % (
            lg, g["verdict"], g["n"], g["need"], g["days"], g["need_days"], _c(g.get("mean")), _c(g.get("boot_low"))))
    if not gates:
        L.append("  no in-play sales with a result yet")
    L.append("== by rule (exploratory, no verdict: scored rows with a value) ==")
    for k in RULES:
        v = [r["gain_c"] for r in with_gain if r.get("rule") == k and r.get("live")]
        L.append("  %s: %d rows, %s cents on average" % (k, len(v), _c(sum(v) / len(v) if v else None)))
    verdicts = [g["verdict"] for g in gates.values()]
    best = "QUALIFIES" if "QUALIFIES" in verdicts else "FAILS" if "FAILS" in verdicts else "COLLECTING"
    ns = [g["n"] for g in gates.values()]
    means = [g["mean"] for g in gates.values() if g.get("mean") is not None]
    L.append("RESULT hold_veto_counts rows=%d scored=%d valued=%d smart=%d cut=%d leagues=%d" % (
        len(rows), len(scored), len(with_gain), sum(1 for r in rows if r.get("rule") == "smart sell"),
        sum(1 for r in rows if r.get("rule") == "loss cut"), len(gates)))
    L.append("RESULT hold_veto_gain episodes=%d best_mean_cents=%s" % (sum(ns), _rv(max(means)) if means else "na"))
    L.append("RESULT hold_veto_verdict %s" % best)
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
