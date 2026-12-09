# CHECK: group=engine
# Chooser: a leg with no board price is counted as skipped once per gap, not on every pass (observation only; no row, no decision).
# Every call is faked.
import os, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
notes = []
E.console_note = lambda m: notes.append(m)
gap = E.CHOOSER["gap"]
legs = [("yes", "KXA-1", 0.6, None), ("yes", "KXB-2", 0.6, None), ("no", "KXC-3", 0.6, 0.5)]

def reset():
    E.CH_BUF["edge"].clear(); E.CH_BUF["seen"].clear()
    E.CH_SKIP.update(cycle={}, total={}, noted=0.0, pm_tk=None)
    del notes[:]

def run_passes(n, step, start=1_000_000.0):
    for i in range(n):
        E._chooser_edge_rows("T1", "combo", "nfl", legs, start + i * step)

reset()
run_passes(500, 5.0)                     # 500 passes inside ~42 minutes
n = E.chooser_skip_stats()["total"].get("price_missing", 0)
gaps = int(500 * 5.0 // gap) + 1
ok("count per gap == number of priceless legs (2 per gap)", n == 2 * gaps)
ok("the priced leg still wrote its edge row once per gap", len(E.CH_BUF["edge"]) == gaps and all(r["leg"] == "KXC-3" for r in E.CH_BUF["edge"]))

reset()
E._chooser_edge_rows("T1", "combo", "nfl", [("yes", "KXA-1", None, 0.5), ("yes", "KXD-4", 0.6, 1.5)], 1_000_000.0)
E._chooser_edge_rows("T1", "combo", "nfl", [("yes", "KXA-1", None, 0.5), ("yes", "KXD-4", 0.6, 1.5)], 1_000_001.0)
ok("q_missing and out-of-range are counted once per gap too", E.chooser_skip_stats()["total"] == {"q_missing": 1, "price_out_of_range": 1})

reset()
E._chooser_edge_rows("T1", "single", "nfl", [("yes", "KXA-1", 0.6, None)], 1_000_000.0)
E._chooser_edge_rows("T1", "single", "nfl", [("yes", "KXA-1", 0.6, 0.5)], 1_000_001.0)
ok("no row is written for a priceless leg, and no decision input changes", E.CH_BUF["edge"] == [])

reset()
run_passes(3, 1.0)
E._chooser_skip_note(1_000_000.0 + 3700)
ok("hourly line names the first priceless ticker, ticker only", len(notes) == 1 and "KXA-1" in notes[0] and "KXB-2" not in notes[0] and "$" not in notes[0])
run_passes(1, 1.0, 1_000_000.0 + 7300)
E._chooser_skip_note(1_000_000.0 + 7200)
ok("not repeated within the hour", len(notes) == 1)
E._chooser_skip_note(1_000_000.0 + 11000)
ok("later hour prints again with the ticker", len(notes) == 2 and "KXA-1" in notes[1])

reset()
E.CH_BUF["seen"].update({("e", "x", str(i)): 1.0 for i in range(4001)})
E._chooser_skip_seen(("e", "T9", "Z"), 5.0)
ok("seen pruning matches _chooser_put", len(E.CH_BUF["seen"]) == 1)
