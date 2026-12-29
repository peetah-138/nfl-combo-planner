# CHECK: group=engine
# A waiting take-profit fill records its contracts, so a winner is not saved as "holding would have paid 0"; old rows are
# repaired from the ask, or left unknown. Record only; Kalshi is fake.
import os, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
NOW = 2_000_000_000.0
E._ledger_table()
def add(t, offer, pays, ask, by="resting", outcome=None, held=None):
    E.store_x("insert into sell_log(ts, ticker, result, kind, side, offer, pays, frac, \"by\", ask, outcome, held, done) "
              "values(?,?,'sold','single','yes',?,?,1.0,?,?,?,?,?)",
              (NOW - 7200, t, offer, pays, by, ask, outcome, held, None if outcome is None else NOW - 100))
add("OLDWON", 7.0, None, 0.7, outcome="won", held=0.0)        # the bad row: 10 contracts that would have paid 10
add("OLDLOST", 7.0, None, 0.7, outcome="lost", held=0.0)
add("NOASK", 7.0, None, None, outcome="won", held=0.0)
add("OPEN", 3.5, None, 0.7)
add("OPENBLIND", 3.5, None, None)
class R:
    def raise_for_status(self): pass
    def json(self): return {"markets": [{"ticker": t, "result": "yes"} for t in ("OPEN", "OPENBLIND")]}
E.requests.get = lambda *a, **k: R()
E.sale_import = lambda: 0
E.SALE_OUT["at"] = 0
E.sale_outcomes(NOW)
g = {r["ticker"]: r for r in E.store_rows("select ticker, pays, held, outcome from sell_log")}
ok("an old winner is repaired", g["OLDWON"]["pays"] == 10 and g["OLDWON"]["held"] == 10, g["OLDWON"])
ok("a loser still paid nothing", g["OLDLOST"]["held"] == 0 and g["OLDLOST"]["pays"] == 10, g["OLDLOST"])
ok("no way to count: unknown, not zero", g["NOASK"]["held"] is None and g["NOASK"]["outcome"] == "won", g["NOASK"])
ok("an open fill settles with its count", g["OPEN"]["held"] == 5, g["OPEN"])
ok("an open fill with no count settles as unknown", g["OPENBLIND"]["held"] is None and g["OPENBLIND"]["outcome"] == "won", g["OPENBLIND"])
E.sale_pays_repair()
ok("running it again changes nothing", {r["ticker"]: r for r in E.store_rows("select ticker, pays, held, outcome from sell_log")} == g)
src = open("wahome/engine.py", encoding="utf-8").read()
ok("new resting fills record contracts", '"pays": round(delta, 2)' in src and '"pays": round(fl, 2)' in src)
