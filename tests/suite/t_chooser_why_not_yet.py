# CHECK: group=engine
# (#243) The plain 'why not acting yet' line in the chooser's Settings text, per league and action. Display only: the gate's counting is
# unchanged (a row counts only when the chooser said THAT action and the rules did something else, first row per bet), so thin data stays thin.
# Counts only, no dollars. Every line is built from memory (CH_LIVE), nothing is fetched.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    return ENG[i:ENG.index("\n\n\n", i)] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


# ---- the pure helper
by = {"nba": {"verdict": "COLLECTING", "n": 1, "need": 20}, "nhl": {"verdict": "COLLECTING", "n": 1, "need": 20},
      "nfl": {"verdict": "QUALIFIES", "n": 30, "need": 20}, "mlb": {"verdict": "FAILS", "n": 25, "need": 20},
      "wnba": {"verdict": "COLLECTING", "n": 22, "need": 20}}
L = E.chooser_why_lines(by, "Sell")
ok("why: collecting league says the counts", "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." in L)
ok("why: a second league gets its own line", "Sell check for NHL: still collecting evidence (1 of 20 comparisons)." in L)
ok("why: a qualified league gets no line", not any("NFL" in x for x in L))
ok("why: a failed league says it stays off", any("MLB" in x and "stays off" in x for x in L))
ok("why: enough comparisons but not through yet is said plainly", any("WNBA" in x and "22 comparisons" in x and "separate days" in x for x in L))
ok("why: no dollars and no jargon", all("$" not in x and "t-stat" not in x and "bootstrap" not in x for x in L))
ok("why: nothing and junk give no line and never raise", E.chooser_why_lines({}, "Cut") == [] and E.chooser_why_lines(None, "Cut") == [] and E.chooser_why_lines({"x": 5}, "Cut") == [])

# ---- mutants: the helper must notice each wrong turn
m = mutate("chooser_why_lines", "% (n, need)", "% (need, n)")
ok("mutant: swapped counts is caught", "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." not in m(by, "Sell"))
m = mutate("chooser_why_lines", 'v.get("verdict") == "QUALIFIES"', 'v.get("verdict") == "FAILS"')
ok("mutant: a qualified league given a line is caught", any("NFL" in x for x in m(by, "Sell")))
m = mutate("chooser_why_lines", "elif n < need:", "elif n < 0:")
ok("mutant: collecting treated as done is caught", "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." not in m(by, "Sell"))

# ---- the Settings text carries the lines (SELL, CUT, HEDGE), and the old wording is still there
E.CFG.update(chooser_shadow=True, chooser_live=True, chooser_cuthedge=True, auto_sell=True)
E.fa_state = lambda: {"on": True}
E.chooser_live_refresh = lambda *a, **k: 0                    # the view reads memory; keep the test off the database
E.CH_LIVE.clear()
E.CH_LIVE.update({"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 1, "need": 20}},
                  "act": {"CUT": {"nhl": {"verdict": "COLLECTING", "n": 2, "need": 20}}, "HEDGE": {"nba": {"verdict": "COLLECTING", "n": 0, "need": 30}}, "DOUBLE_DOWN": {}}})
t = E.chooser_live_view()["text"]
ok("view: sell text keeps its old words and adds the league line", "still learning (1 of the 20" in t and "Sell check for NBA: still collecting evidence (1 of 20 comparisons)." in t)
t2 = E.chooser_cuthedge_view()["text"]
ok("view: cut and hedge lines name league and action", "Cut check for NHL: still collecting evidence (2 of 20 comparisons)." in t2 and "Hedge check for NBA: still collecting evidence (0 of 30 comparisons)." in t2)
ok("view: no dollar sign", "$" not in t + t2)
E.CH_LIVE["by"]["nba"]["verdict"] = "QUALIFIES"
ok("view: a passed league adds no why line", "Sell check for NBA" not in E.chooser_live_view()["text"])

# ---- counting is NOT changed: only rows where the chooser said that action AND the rules did something else count, one per bet
rows = [{"ts": NOW - 1000 + i, "ticker": "T%d" % i, "league": "nba", "would_do": "SELL", "rules_did": "SELL", "gain_c": 5.0, "live": 1} for i in range(30)]
rows += [{"ts": NOW - 500 + i, "ticker": "H%d" % i, "league": "nba", "would_do": "HOLD", "rules_did": "SELL", "gain_c": 5.0, "live": 1} for i in range(30)]
rows += [{"ts": NOW - 100 + i, "ticker": "S0", "league": "nba", "would_do": "SELL", "rules_did": "HOLD", "gain_c": 5.0, "live": 1} for i in range(10)]
g = E.chooser_gate_rows(rows, group="nba", action="SELL", min_days=3)
ok("count: agreeing rows, other-action rows and repeat rows of one bet do not count (1 episode)", g["n"] == 1 and g["verdict"] == "COLLECTING")
ok("count: the gate's source still skips a row where chooser and rules agree", "if r[\"would_do\"] == r[\"rules_did\"]:" in func_src("chooser_gate_rows"))
