# CHECK: group=engine
# tools/min_stake_report.py: its sizing figure is the engine's own (_size, before the $2 floor and the cap), bets are grouped
# by how far $2 rounded them up, returns are per dollar, and the database is only read.
import ast, importlib.util, json, os, sqlite3, tempfile, hashlib
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("MS", os.path.join(REPO, "tools", "min_stake_report.py"))
MS = importlib.util.module_from_spec(spec); spec.loader.exec_module(MS)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))

src = open(os.path.join(REPO, "nfl_combo_planner.py"), encoding="utf-8").read()
tree = ast.parse(src)
ns = {"PANEL": {"max_bet_share": 1e9}, "FEE_RATE": MS.FEE_RATE}
for node in tree.body:
    if isinstance(node, ast.FunctionDef) and node.name in ("_size", "single_fee"):
        exec(compile(ast.Module([node], []), "engine", "exec"), ns)
ok("the fee rate is the engine's", f"\nFEE_RATE = {MS.FEE_RATE}" in src)
cases = [{"kind": "single", "chance": 0.62, "price": 0.55}, {"kind": "line", "chance": 0.4, "price": 0.33},
         {"kind": "early", "chance": 0.8, "price": 0.7, "exit_price": 0.86}, {"kind": "combo", "chance": 0.3, "pct": 1.1, "fair_mult": 3.4},
         {"kind": "single", "chance": 0.5, "price": 0.6}]
same = all(abs(ns["_size"](dict(c, exit=c.get("exit_price")), base) - round(max(2.0, MS.rule_stake(dict(c, base=base))), 2)) < 0.011
           for c in cases for base in (50, 300, 2000))
ok("the same figure as the engine's _size, floor aside", same)

DB = os.path.join(tempfile.mkdtemp(), "h.db")
con = sqlite3.connect(DB)
con.execute("create table timing_log(key text primary key, ts real, upd real, mode text, day text, auto int, league text, kind text, "
            "live int, kick real, bought_at real, hours real, bucket text, p_build real, p_buy real, close real, clv real, clv_buy real, "
            "stake real, fees real, result text, pl real, pl_real real)")
con.execute("create table panel(mode text, day text, body text)")
def item(i, chance, price): return {"id": i, "kind": "single", "state": "bought", "stake": 2, "chance": chance, "price": price}
con.execute("insert into panel values('real','d',?)", (json.dumps({"base": 40, "items": [
    item("a", 0.62, 0.55), item("b", 0.80, 0.55), item("c", 0.50, 0.60), {"id": "x", "state": "bought", "kind": "single"},
    dict(item("z", 0.62, 0.55), state="skipped")]}),))
for i, res, pl in (("a", "won", 1.5), ("b", "lost", -2.0), ("c", "open", None)):
    con.execute("insert into timing_log(key, mode, day, result, stake, pl_real) values(?,?,?,?,?,?)", (f"real|d|{i}", "real", "d", res, 2.0, pl))
con.commit(); con.close()
before = hashlib.sha256(open(DB, "rb").read()).hexdigest()

class A: db = DB
rep = MS.build(*MS.read(A))
g = rep["modes"]["real"]
ok("rounded up double or more", g[MS.GROUPS[2]] == {"bets": 1, "settled": 1, "return_pct": 75.0}, g)
ok("rule said $2 or more", g[MS.GROUPS[0]] == {"bets": 1, "settled": 1, "return_pct": -100.0}, g)
ok("no edge, still open: counted, not settled", g[MS.GROUPS[3]] == {"bets": 1, "settled": 0, "return_pct": None}, g)
ok("an item with too little stored is left out and counted; a skipped one is not read", rep["skipped"] == 1 and sum(x["bets"] for x in g.values()) == 3)
text = MS.render(rep)
ok("plain text with the too-few warning", "too few to judge" in text and "3 bought panel bets" in text, text)
ok("the database is not changed", hashlib.sha256(open(DB, "rb").read()).hexdigest() == before)
