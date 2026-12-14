#!/usr/bin/env python3
"""Read-only report on the profit harvest ("bars spring", #1254/#1255) and its self-brake (#1266): how the harvest's own sales did against holding to
settlement, per league and pooled, and how far the self-brake would move the harvest's margin. MEASURE ONLY: nothing here changes a decision.

    python3 tools/spring_brake_report.py --db ~/combowatch/combo_history.db [--engine path/to/nfl_combo_planner.py] [--json]

Opens the history file read-only (`mode=ro`), changes nothing, makes no network request. Output is counts and per-dollar-of-cost fractions only: no balances
and no dollar amounts anywhere.

ONE copy of the maths: the engine's own `spring_sale_delta`, `spring_brake_calc`, `bet_key` and `SB` constants are used (loaded from a throwaway copy of
nfl_combo_planner.py), and the rows are chosen by the SAME rule the engine's brake reads: `spring = 1`, `result = 'sold'`, `outcome` won/lost, `done` not
null, newest SB["rows"] by time. League is `bet_key([ticker])`. Open, void and unfinished harvest sales are only counted, never scored.
Per finished sale: delta = (what the sale kept after Kalshi's rounded fee - what holding paid) / cost. Above 0 the harvest beat waiting.

--engine runs the given Python file (the engine copy is executed to load its maths): only point it at a file you trust.

Ends with RESULT lines: spring_counts, spring_pool, spring_verdict (COLLECTING | BEATS_HOLDING | LEAKING | EVEN).
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import sqlite3
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_PATH = HERE.parent / "nfl_combo_planner.py"


def load_engine(path=None):
    """(engine module, cleanup): a throwaway copy with a throwaway home, so nothing real is touched. Raises when it cannot load."""
    src = pathlib.Path(path or ENGINE_PATH)
    if not src.is_file():
        raise FileNotFoundError("engine file not found")
    tmp = tempfile.mkdtemp(prefix="sbr_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    home = os.environ.get("COMBOWATCH_HOME")
    fake_home = tempfile.mkdtemp(prefix="sbr_home_")
    os.environ["COMBOWATCH_HOME"] = fake_home
    spec = importlib.util.spec_from_file_location("spring_brake_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["spring_brake_engine_copy"] = mod
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        if home is None:
            os.environ.pop("COMBOWATCH_HOME", None)
        else:
            os.environ["COMBOWATCH_HOME"] = home

    def cleanup():
        sys.modules.pop("spring_brake_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(fake_home, ignore_errors=True)
    return mod, cleanup


def load(db_path, E):
    """(scored-candidate rows, extra counts, note). Rows are chosen exactly like the engine's brake. Missing file/table/column = ([], {}, note)."""
    uri = pathlib.Path(os.path.expanduser(db_path)).absolute().as_uri() + "?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
    except sqlite3.Error as err:
        return [], {}, "cannot open the history file (%s)" % type(err).__name__
    try:
        con.row_factory = sqlite3.Row
        have = {r[0] for r in con.execute("select name from sqlite_master where type='table'")}
        if "sell_log" not in have:
            return [], {}, "no sell_log table"
        cols = {r[1] for r in con.execute("pragma table_info(sell_log)")}
        if "spring" not in cols:
            return [], {}, "no spring column yet (no harvest has been recorded)"
        if not {"outcome", "done"} <= cols:
            return [], {}, "sell_log has no settled-outcome columns yet"
        rows = [dict(r) for r in con.execute(
            "select ticker, offer, cost, pays, frac, outcome from sell_log where spring = 1 and result = 'sold' "
            "and outcome in ('won','lost') and done is not null order by ts desc limit ?", (E.SB["rows"],))]
        for r in rows:
            r["league"] = E.bet_key([r.get("ticker")])
        more = {"sales": con.execute("select count(*) from sell_log where spring = 1 and result = 'sold'").fetchone()[0],
                "void": con.execute("select count(*) from sell_log where spring = 1 and result = 'sold' and outcome = 'void'").fetchone()[0]}
        return rows, more, None
    except sqlite3.Error as err:
        return [], {}, "cannot read sell_log (%s)" % type(err).__name__
    finally:
        con.close()


def build(rows, E, more=None):
    more = more or {}
    sc = {"scored": 0, "beat_holding": 0, "gave_up": 0, "even": 0, "unscorable": 0}
    pairs = []
    for r in rows:
        d = E.spring_sale_delta(r)
        if d is None:
            sc["unscorable"] += 1
            continue
        sc["scored"] += 1
        sc["beat_holding" if d > 1e-12 else "gave_up" if d < -1e-12 else "even"] += 1
        pairs.append((r.get("league") or "?", d))
    c = dict(sc, sales=more.get("sales", len(rows)), void=more.get("void", 0))
    c["open"] = max(0, c["sales"] - c["void"] - len(rows))        # sales not yet finished (no result or not yet marked done), plus any older than the newest window
    t = E.spring_brake_calc(pairs)
    p = t["pool"]
    if p["n"] < E.SB["min_pool"]:
        verdict = "COLLECTING"
    else:
        verdict = "BEATS_HOLDING" if p["hat"] > 0 else "LEAKING" if p["hat"] < 0 else "EVEN"
    return {"counts": c, "table": t, "verdict": verdict}


def render(rep):
    c, t = rep["counts"], rep["table"]
    lines = ["Profit harvest vs holding to settlement: %d harvest sales, %d scored, %d not finished or older than the newest 400, %d void, %d unscorable." %
             (c["sales"], c["scored"], c["open"], c["void"], c["unscorable"])]
    if c["scored"]:
        lines.append("Scored: the harvest beat waiting %d times, gave up money %d times, even %d." % (c["beat_holding"], c["gave_up"], c["even"]))
        p = t["pool"]
        lines.append("Pooled: mean gain per dollar of cost per sale %+.4f, shrunk %+.4f (scored n=%d)." % (p["mean"], p["hat"], p["n"]))
        lines.append("By league (margin move: + pickier, - looser; the harvest margin is 2 to 5 cents):")
        for lg, v in t["leagues"].items():
            lines.append("  %-10s n=%-4d shrunk %+.4f  margin move %+.3f  %s" % (lg, v["n"], v["hat"], v["extra"], v["state"]))
    lines.append("RESULT spring_counts " + json.dumps(c, sort_keys=True))
    lines.append("RESULT spring_pool n=%d hat=%s" % (t["pool"]["n"], "%.5f" % t["pool"]["hat"]))
    lines.append("RESULT spring_verdict " + rep["verdict"])
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", required=True, help="a COPY of combo_history.db")
    ap.add_argument("--engine", default=None, help="path to nfl_combo_planner.py (default: the one beside tools/)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        E, cleanup = load_engine(a.engine)
    except Exception as err:
        print("cannot load the engine (%s)" % type(err).__name__, file=sys.stderr)
        return 1
    try:
        rows, more, note = load(a.db, E)
        if note:
            print(note, file=sys.stderr)
            if not rows and note.startswith("cannot"):
                return 1
        rep = build(rows, E, more)
        print(json.dumps(rep, indent=1, sort_keys=True) if a.json else render(rep))
        return 0
    finally:
        cleanup()


if __name__ == "__main__":
    sys.exit(main())
