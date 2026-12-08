# CHECK: group=engine
# (#221) Chooser edge diagnostics, measure only: skip counters by reason, an hourly console line, no change to any edge row, and the
# report's "why no edge rows" line and reason x live table. Every call is faked.
import os, io, tempfile, importlib.util, contextlib, sqlite3
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
E.CH_BUF["edge"].clear(); E.CH_BUF["seen"].clear()
E.CH_SKIP.update(cycle={}, total={}, noted=0.0)
now = 1_000_000.0
E._chooser_edge_rows("T1", "combo", "nba", [("yes", "A", None, 0.5), ("yes", "B", 0.6, None), ("yes", "C", 0.6, 1.5), ("yes", "D", 0.6, 0.0), ("yes", "G", 0.6, 0.5)], now)
st = E.chooser_skip_stats()
ok("counts by reason", st["total"] == {"q_missing": 1, "price_missing": 1, "price_out_of_range": 2})
ok("only the good leg wrote an edge row", [r["leg"] for r in E.CH_BUF["edge"]] == ["G"])
E._chooser_edge_rows("T1", "combo", "nba", [("yes", "G", 0.6, 0.5)], now + 1)
ok("a leg inside its gap is not counted as a skip", sum(E.chooser_skip_stats()["total"].values()) == 4 and len(E.CH_BUF["edge"]) == 1)
notes = []
E.console_note = lambda m: notes.append(m)
E._chooser_skip_note(now)
E._chooser_skip_note(now + 60)
ok("one console line per hour, then the cycle counts reset", len(notes) == 1 and "q_missing 1" in notes[0] and E.chooser_skip_stats()["cycle"] == {} and sum(E.chooser_skip_stats()["total"].values()) == 4)
E._chooser_skip("self_sell_list"); E._chooser_skip_note(now + 3700)
ok("next hour prints again", len(notes) == 2 and "self_sell_list 1" in notes[1])
E._chooser_skip_note(now + 8000)
ok("no skips, no line", len(notes) == 2)
E.CH_SKIP["cycle"] = None
E._chooser_skip("q_missing"); E._chooser_skip_note(now + 99999)
ok("a broken counter never raises", True)

spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
rows = [{"ts": i, "reason": "no real offer or hedge to compare with", "live": 0} for i in range(3)] + [{"ts": 9, "reason": "no score for a pick still to play", "live": 0}]
out = R.render(rows, [], [])
ok("why-no-edge line with counts", "why no edge rows" in out and "3 of 4" in out and "1 of 4" in out)
ok("reason x live table", "shadow rows by reason x live" in out and "not live" in out and "$" not in out)
ok("no why-line when edge rows exist", "why no edge rows" not in R.render(rows, [{"edge_c": 1.0}], []))
