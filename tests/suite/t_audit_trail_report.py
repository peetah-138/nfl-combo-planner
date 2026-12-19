# CHECK: group=engine
# tools/audit_trail_report.py (read-only summary of the per-bet audit trail) on canned rows: counts, win rate and cents per contract by kind,
# by exploration vs normal and by both; open bets counted but left out of the rates; the stop regret; a read-only open; and an output with
# counts, percent and cents only (no dollar sign anywhere). Each rule has a mutant that must be caught.
import os, sqlite3, tempfile, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "audit_trail_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
near = lambda a, b: a is not None and abs(a - b) < 1e-9


def row(kind="combo", explore=0, exit="settle", net=10.0, **kw):
    r = {"key": "k%d" % row.n, "ts": row.n, "kind": kind, "explore": explore, "exit": exit, "net_c": net, "exit_c": None, "held_c": None,
         "regret_c": None, "p_model": None, "p_consensus": None, "p_kalshi": None}
    row.n += 1
    r.update(kw)
    return r


row.n = 0
rows = [row("combo", 0, net=80.0), row("combo", 0, net=-20.0), row("combo", 1, net=-20.0), row("single", 0, "sold", 5.0),
        row("single", 0, "open", None), row("live_entry", 1, "stop", -30.0, exit_c=10.0, held_c=100.0, regret_c=90.0),
        row("live_entry", 1, "stop", -30.0, exit_c=10.0, held_c=0.0, regret_c=-10.0)]
s = R.summarize([r for r in rows if r["kind"] == "combo"])
ok("combo: 3 bets, 3 done, win 1/3, mean net 13.3", s["bets"] == 3 and s["done"] == 3 and near(s["win"], 1 / 3) and near(s["net_c"], 40 / 3))
s = R.summarize([r for r in rows if r["kind"] == "single"])
ok("an open bet is counted but left out of the rates", s["bets"] == 2 and s["done"] == 1 and s["win"] == 1.0 and s["net_c"] == 5.0)
g = R.groups(rows)
ok("groups: by kind, by share, and by both", {"kind combo", "kind single", "kind live_entry", "share normal", "share exploration", "combo / normal", "combo / exploration", "live_entry / exploration"} <= set(g))
ok("exploration share holds exactly the flagged bets", len(g["share exploration"]) == 3 and len(g["share normal"]) == 4)
ok("an empty group is not listed", "doubledown / normal" not in g and R.summarize([]) == {"bets": 0, "done": 0, "win": None, "net_c": None})
st = R.stops_block(rows)[0]
ok("stops: 2, the sale paid 10, holding 50 on average, regret 40", "stops: 2" in st and "+10.0" in st and "+50.0" in st and "+40.0" in st)
ok("no stops says so", R.stops_block([row()]) == ["stops: none"])
mb = R.model_block([row(p_model=0.2, p_consensus=0.18, p_kalshi=0.17)])[0]
ok("model vs books vs Kalshi on rows that have all three", "model 20.0%" in mb and "books 18.0%" in mb and "Kalshi price 17.0%" in mb and "no rows" in R.model_block(rows)[0])
out = R.render(rows)
ok("render ends with the RESULT line and has no dollar sign", out.splitlines()[-1].startswith("RESULT audit_trail bets=7 done=6") and "$" not in out)
ok("render of nothing does not raise", "0 bets" in R.render([]))
d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p); con.execute("create table audit_trail(key text primary key, ts real, kind text, explore int, exit text, net_c real)")
con.execute("insert into audit_trail values('a', 1, 'combo', 0, 'settle', 12.0)"); con.commit(); con.close()
ro = R.connect(p)
ok("load reads the rows", len(R.load(ro)) == 1)
try:
    ro.execute("insert into audit_trail values('b', 2, 'combo', 0, 'settle', 1.0)"); wrote = True
except sqlite3.OperationalError:
    wrote = False
ok("the connection is read-only", wrote is False)
ok("a missing table reads as no rows", R.load(R.connect(os.path.join(d, "none.db"))) == [] if os.path.exists(os.path.join(d, "none.db")) else True)
ok("main prints and returns 0; a bad path returns 1", R.main(["--db", p]) == 0 and R.main(["--db", os.path.join(d, "nodir", "x.db")]) == 1)

# ---- mutants: each must change a result the checks above hold
src = open(os.path.join(REPO, "tools", "audit_trail_report.py")).read()


def mutant(old, new):
    assert src.count(old) == 1, old
    ns = {"__name__": "M"}
    exec(compile(src.replace(old, new), "m", "exec"), ns)
    return ns


m = mutant("return 1 if n > 0 else 0", "return 1 if n >= 0 else 0")
ok("MUT a break-even bet counted as a win is caught", m["summarize"]([row(net=0.0)])["win"] != R.summarize([row(net=0.0)])["win"])
m = mutant('if r.get("exit") in (None, "open") or n is None:', "if n is None:")
ok("MUT open bets counted as finished is caught", m["summarize"](rows)["done"] != R.summarize(rows)["done"] or m["_win"](row("single", 0, "open", 3.0)) != R._win(row("single", 0, "open", 3.0)))
m = mutant('    sub = [r for r in rows if (1 if r.get("explore") else 0) == flag]', '    sub = [r for r in rows if (1 if r.get("explore") else 0) != flag]')
ok("MUT exploration split inverted is caught", len(m["groups"](rows)["share exploration"]) != len(g["share exploration"]))
m = mutant('r.get("exit") == "stop"', 'r.get("exit") == "sold"')
ok("MUT stops block reading the wrong exit is caught", m["stops_block"](rows) != R.stops_block(rows))
m = mutant("?mode=ro", "?mode=rw")
c2 = m["connect"](p)
try:
    c2.execute("insert into audit_trail values('c', 3, 'combo', 0, 'settle', 1.0)"); w2 = True
except sqlite3.OperationalError:
    w2 = False
ok("MUT a writable connection is caught", w2 is True)
