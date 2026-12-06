#!/usr/bin/env python3
"""Gate count impact report (shadow only). READ-ONLY and offline: it opens a private read-only copy of combo_history.db
(source opened with Path.as_uri() + mode=ro, so a path with spaces works), makes no Kalshi call, places no order and changes no
live behavior. It loads a throwaway COPY of the engine file only to call the engine's own `_fal_load`, `_fal_moves` and `ap_gate`
unchanged (nothing is re-implemented, so the verdicts are the real ones); the engine is never started and nothing is written back.

    python3 tools/gate_count_impact_report.py --db ~/combowatch/combo_history.db [--now EPOCH] [--out FILE]

Question (PR #935 / docs/changes/one-per-combo-dedupe.md): `ap_gate` and `ap_chal_rows` count EVERY quote of a combo toward the
minimum sample, the evidence checks and the bootstrap. Kalshi quotes the same combo many times, so repeated quotes of one combo may
make the evidence look more certain than independent evidence supports. For every registered autopilot setting the gate judges
(each key, each tighter / looser neighbour of its start value) this report computes the verdict two ways:

  (a) as today        every quote counts
  (b) one per combo   the engine's `_one_per_combo` (earliest quote of each leg set); a row with no leg set counts alone

and prints where they DIFFER: rows, mean edge, the bootstrap low end, PASS vs HOLD. Only the combo bar ("bar", from
league_shadow_q joined to quotes) carries a leg set, so it is the only setting whose count can move; every other setting is
shown as unchanged by construction (one row per bet already). Settings are evaluated from their start values (today's
behaviour); a saved autopilot position is not read.

Output is cents, percent and counts only: no ticker, no game name, no dollar balance. Nothing here changes anything by itself.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE_PATH = HERE.parent / "nfl_combo_planner.py"
R = None    # the resting-bid helper; loaded by _load_helper() when a run starts, so importing this file runs nothing


def _load_helper():
    """Load tools/resting_bid_replay.py once (the import used to run it as a side effect)."""
    global R
    if R is None:
        spec = importlib.util.spec_from_file_location("resting_bid_replay_for_gate_count", HERE / "resting_bid_replay.py")
        R = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(R)
    return R


def load_engine(path=None):
    """(engine module, cleanup). Imports a throwaway copy so nothing is created beside the real file. Raises if it cannot load."""
    src = Path(path or ENGINE_PATH)
    if not src.is_file():
        raise FileNotFoundError("engine file not found")
    tmp = tempfile.mkdtemp(prefix="gci_")
    dst = os.path.join(tmp, "engine_copy.py")
    shutil.copyfile(src, dst)
    spec = importlib.util.spec_from_file_location("gate_count_engine_copy", dst)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gate_count_engine_copy"] = mod
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(mod)

    def cleanup():
        sys.modules.pop("gate_count_engine_copy", None)
        shutil.rmtree(tmp, ignore_errors=True)
    return mod, cleanup


def _cents(x):
    return None if x is None or not math.isfinite(x) else round(x * 100, 2)


def verdict_of(E, rec, key, rs, passes, cur, new):
    """The engine's own gate on rows `rs`, as plain numbers: counts, mean edge and bootstrap low end in cents, PASS or HOLD."""
    ok, ev, lb = E.ap_gate(rec, key, rs, passes, cur, new, 0)
    ds = E._fal_ds(rs, passes, cur, new)
    changed = [d for _, d, _ in ds if abs(d) > E.KNOB_EPS and math.isfinite(d)]
    mean = sum(changed) / len(changed) if changed else None
    return {"rows": len(rs), "changed": len(changed), "mean_edge_cents": _cents(mean), "boot_low_cents": _cents(lb),
            "gain_share_pct": round(ev.get("share", 0.0) * 100, 2), "verdict": "PASS" if ok else "HOLD"}


def compare(E, rec, key, rs, passes, cur, new, dirn):
    a = verdict_of(E, rec, key, rs, passes, cur, new)
    b = verdict_of(E, rec, key, E._one_per_combo(rs), passes, cur, new)
    return {"setting": key, "move": dirn, "every_quote": a, "one_per_combo": b,
            "verdict_differs": a["verdict"] != b["verdict"], "rows_differ": a["rows"] != b["rows"]}


def run(path, now=None, engine=None, out=None):
    """(exit code, summary dict). Prints the report. 0 for a usable-or-degraded file, 2 when the file or the engine cannot be opened."""
    _load_helper()
    try:
        db, cleanup_db, note = R.open_copy(path)
    except (FileNotFoundError, R.sqlite3.Error) as e:
        print("gate_count_impact_report: cannot open the history file: " + str(e))
        return 2, {}
    try:
        try:
            E, cleanup_e = load_engine(engine)
        except Exception as e:
            print("gate_count_impact_report: cannot load the engine file: " + type(e).__name__)
            return 2, {}
        try:
            now = float(now) if now is not None else time.time()
            summary = {"data_quality": {"source": note, "settings_not_readable": {}}, "rows": []}
            E.STORE["db"] = db
            try:
                vals, err = E._fal_vals({})
                if err or not vals:
                    summary["data_quality"]["engine_defaults"] = "unreadable: no start values"
                    vals = None
                for rec, spec in list(E.AP_REG.items()):
                    if vals is None:
                        break
                    try:
                        with contextlib.redirect_stdout(io.StringIO()):
                            by, passes = spec["load"](rec, now)
                    except Exception as e:
                        msg = str(e).splitlines()[0][:80] if str(e) else ""
                        summary["data_quality"]["settings_not_readable"][rec] = type(e).__name__ + (": " + msg if msg else "")
                        continue
                    for key, rs in sorted(by.items()):
                        try:
                            cur = E._fal_cur(vals, key)
                            if not rs or isinstance(cur, bool) or not math.isfinite(cur):
                                continue
                            for dirn, new in E._fal_moves(rec, cur, rs, passes):
                                with contextlib.redirect_stdout(io.StringIO()):
                                    row = compare(E, rec, key, rs, passes, cur, new, dirn)
                                row["has_combo_key"] = any(r.get("leg") is not None for r in rs)
                                summary["rows"].append(row)
                        except Exception as e:
                            summary["data_quality"]["settings_not_readable"][key] = type(e).__name__
            finally:
                E.STORE["db"] = None
        finally:
            cleanup_e()
    finally:
        cleanup_db()
    rows = summary["rows"]
    flips = [r for r in rows if r["verdict_differs"]]
    summary["summary"] = {
        "gates_evaluated": len(rows),
        "row_count_differs": sum(1 for r in rows if r["rows_differ"]),
        "verdict_differs": len(flips),
        "pass_today_hold_when_deduped": sum(1 for r in flips if r["every_quote"]["verdict"] == "PASS"),
        "hold_today_pass_when_deduped": sum(1 for r in flips if r["every_quote"]["verdict"] == "HOLD"),
    }
    if not rows:
        result = "NO DATA: no setting had readable rows in this history file, so there is nothing to compare."
    elif flips:
        result = (f"VERDICT DIFFERS for {len(flips)} of {len(rows)} gate checks: counting one quote per combo would change "
                  "whether those steps may fire. Pete decides whether to dedupe the gate; nothing here changes anything.")
    elif summary["summary"]["row_count_differs"]:
        result = (f"SAME VERDICTS: {summary['summary']['row_count_differs']} of {len(rows)} gate checks count fewer rows deduped, "
                  "but every PASS / HOLD is unchanged.")
    else:
        result = "NO DIFFERENCE: every gate check counts the same rows and gives the same verdict either way."
    summary["result"] = result
    summary["note"] = ("Shadow only: reads a copy, makes no Kalshi call, changes no live behavior. Settings are judged from their start "
                       "values. Cents, percent and counts only.")
    text = json.dumps(summary, indent=2, default=str)
    print(text)
    print("RESULT: " + result)
    if out:
        Path(out).write_text(text + "\nRESULT: " + result + "\n")
    return 0, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy; default: combo_history.db next to the repo, then ~/combowatch)")
    ap.add_argument("--now", type=float, default=None, help="epoch seconds to judge at (default: now); for repeatable runs")
    ap.add_argument("--engine", default=None, help="engine file to load (default: nfl_combo_planner.py beside tools/)")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    a = ap.parse_args(argv)
    path = a.db
    if not path:
        for c in (HERE.parent / "combo_history.db", HERE / "combo_history.db", Path.home() / "combowatch" / "combo_history.db"):
            if c.is_file():
                path = str(c)
                break
    if not path:
        print("gate_count_impact_report: no history file found; pass --db FILE (a copy of combo_history.db)")
        return 2
    return run(path, a.now, a.engine, a.out)[0]


if __name__ == "__main__":
    sys.exit(main())
