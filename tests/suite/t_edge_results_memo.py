# CHECK: group=engine
# perf: edge_stats remembers settled results (edge_results) instead of asking Kalshi for every cashed combo's picks on each
# Results open. Same numbers as the plain fetch_results path; only tickers with no result yet are asked again.
import os, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
asked = []
TRUTH = {"A": "yes", "B": "no", "C": "", "D": "yes"}
def fake(ts):
    asked.append(set(ts))
    return {t: TRUTH.get(t, "") for t in ts if t in TRUTH}
E.fetch_results = fake
E.EDGE_RES.clear()
r1 = E.edge_results({"A", "B", "C"})
ok("first read is exactly what fetch_results says", r1 == fake({"A", "B", "C"}), r1)
asked.clear()
r2 = E.edge_results({"A", "B", "C", "D"})
ok("settled ones are not asked again (only C and D)", asked == [{"C", "D"}], asked)
ok("merged answer equals a full fetch", r2 == fake({"A", "B", "C", "D"}), r2)
asked.clear()
r3 = E.edge_results({"A", "B"})
ok("all remembered: no request", asked == [] and r3 == {"A": "yes", "B": "no"}, (asked, r3))
ok("unsettled (empty) results are never remembered", "C" not in E.EDGE_RES)
ok("empty input", E.edge_results(set()) == {})
