#!/usr/bin/env python3
"""Single-game bets against combos, by how each bet ended (held to the end or sold early), pooled across leagues. MEASURE ONLY: nothing in this report
buys, sells or sizes. The panel's single-game nudge reads the same numbers (`svc_post` in the engine), but only to rank approved bets a little higher.

    python3 tools/single_vs_combo_report.py [--db ~/combowatch/combo_history.db] [--engine path/to/nfl_combo_planner.py]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts, percentages and probabilities only: no dollar
amounts, no balances. The return of a bet is (money back - money paid) / money paid after every fee, so a return above 0 beat its fill price over the
whole round trip. Uses the ENGINE's own `svc_post` (loaded from a throwaway copy of nfl_combo_planner.py), so there is one copy of the maths.

Ends with RESULT lines: single_vs_combo_counts, one single_vs_combo_cell per type and path (single|combo x held|sold|all: bets, pooled shrunk return
in percent, the chance it is above 0), single_vs_combo_diff (singles minus combos, leagues with both, in percentage points, and the chance singles are
ahead), single_vs_combo_league per league and type, single_vs_combo_nudge (the share of eligible singles the panel nudges on this evidence), and
single_vs_combo_mix (the share of settled bets that were sold early, per type: early selling moves results more than the type does).
"""
import argparse
import contextlib
import importlib.util
import io
import math
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_PATH = HERE.parent / "nfl_combo_planner.py"


def load_engine(path=None):
    """(engine module, cleanup): a throwaway copy, so nothing is created beside the real file. Raises when it cannot load."""
    src = pathlib.Path(path or ENGINE_PATH)
    if not src.is_file():
        raise FileNotFoundError("engine file not found")
    tmp = tempfile.mkdtemp(prefix="svc_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    home = os.environ.get("COMBOWATCH_HOME")
    os.environ["COMBOWATCH_HOME"] = tempfile.mkdtemp(prefix="svc_home_")   # never the real settings or history
    spec = importlib.util.spec_from_file_location("single_vs_combo_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["single_vs_combo_engine_copy"] = mod
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        if home is None:
            os.environ.pop("COMBOWATCH_HOME", None)
        else:
            os.environ["COMBOWATCH_HOME"] = home

    def cleanup():
        sys.modules.pop("single_vs_combo_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
    return mod, cleanup


def load(db_path):
    """The finished ledger rows as dicts. A missing table is empty; a damaged file raises sqlite3.Error."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True)
    con.row_factory = sqlite3.Row
    try:
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "ledger" not in have:
            return []
        return [dict(r) for r in con.execute("select ticker, kind, league, cost, back, n_sold, status, closed from ledger "
                                             "where cost > 0 and status in ('won','lost','sold')")]
    finally:
        con.close()


def _pct(x):
    return "n/a" if x is None or not math.isfinite(x) else "%.1f" % (100.0 * x)


def render(E, rows):
    post = E.svc_post(rows)
    used = E._svc_rows(rows)
    L = ["Single-game bets against combos, after fees (settled bets only; percent of money paid)", ""]
    L.append("RESULT single_vs_combo_counts rows=%d usable=%d singles=%d combos=%d" % (
        len(rows), len(used), sum(1 for r in used if r["type"] == "single"), sum(1 for r in used if r["type"] == "combo")))
    for typ in ("single", "combo"):
        for path in ("held", "sold", "all"):
            c = post["cells"]["%s|%s" % (typ, path)]
            L.append("RESULT single_vs_combo_cell type=%s path=%s bets=%d leagues=%d return_pct=%s p_above_zero=%s" % (
                typ, path, c["n"], c["leagues"], _pct(c["mean"]), _pct(c["p"])))
    d = post["diff"]
    L.append("RESULT single_vs_combo_diff leagues_with_both_bets=%d singles_minus_combos_points=%s p_singles_ahead=%s" % (d["n"], _pct(d["mean"]), _pct(d["p"])))
    for typ in ("single", "combo"):
        for lg, v in sorted(post["cells"]["%s|all" % typ]["lg"].items()):
            L.append("RESULT single_vs_combo_league type=%s league=%s bets=%d return_pct=%s" % (typ, lg, v["n"], _pct(v["mean"])))
    for typ in ("single", "combo"):
        a = sum(1 for r in used if r["type"] == typ)
        s = sum(1 for r in used if r["type"] == typ and r["path"] == "sold")
        L.append("RESULT single_vs_combo_mix type=%s sold_early_share_pct=%s" % (typ, _pct(s / a) if a else "n/a"))
    L.append("RESULT single_vs_combo_nudge share_pct=%s settled_singles=%d p_singles_above_zero=%s" % (_pct(E.svc_frac_calc(post)), post["n"], _pct(post["p_pos"])))
    L.append("")
    L.append("The nudge reads only singles' own pooled return (above 0 after fees), never the singles-minus-combos gap, and never changes a stake.")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default="~/combowatch/combo_history.db")
    ap.add_argument("--engine", default=None, help="engine file to load (default: nfl_combo_planner.py beside tools/)")
    a = ap.parse_args(argv)
    try:
        rows = load(a.db)
    except sqlite3.Error as e:
        print("could not read the history file (read-only): %s" % e)
        return 1
    try:
        E, cleanup = load_engine(a.engine)
    except Exception as e:
        print("could not load the engine's tracker: %s" % e)
        return 1
    try:
        print(render(E, rows))
    finally:
        cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
