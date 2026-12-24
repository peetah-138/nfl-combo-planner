# CHECK: group=engine
# tools/combo_suspect_report.py (read-only combo sanity cap report, ROADMAP #358/#361) on canned quotes: the bands, hit rate, model chance, return
# ratio and the CAP HELD / CAP NOT SUPPORTED / COLLECTING verdicts come out at known values; quotes that allow a leg miss and unusable rows are left out;
# the file opens read-only; the output has no dollar sign; the copied COMBO_SUSPECT equals the engine's; the engine does not read the tool.
# Each rule has a mutant that must be caught.
import os, re, json, sqlite3, tempfile, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
TOOL = os.path.join(REPO, "tools", "combo_suspect_report.py")
spec = importlib.util.spec_from_file_location("R", TOOL)
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
near = lambda a, b, t=1e-6: a is not None and abs(a - b) < t
NOW = 2_000_000_000.0


def q(i, pct, outcome, fair=20.0, stake=1.0, misses=None, legs=None):
    return {"ts": NOW - 100 - i, "sport": "nfl", "n": 2, "legs": json.dumps(legs or [["A%d" % i, 0.5, 0.5], ["B%d" % i, 0.5, 0.5]]),
            "stake": stake, "pays": fair * pct, "fair": fair, "pct": pct, "outcome": outcome, "allowed_leg_misses": misses}


ok("band edges: 0.89 under 90, 0.90 in 90-100, 1.299 in 120-130, 1.30 and 5.0 in the top band",
   [R.band_of(x) for x in (0.89, 0.90, 1.0, 1.299, 1.30, 5.0)] == [0, 1, 2, 4, 5, 5])
# 200 settled quotes at 135% of fair, model chance 1/20 = 5%: only 2 win (1%), well under the model
held = [q(i, 1.35, "won" if i < 2 else "lost") for i in range(200)]
s = R.summarize(held)[5]
ok("top band: 200 quotes, 200 distinct, hit 1%, model 5%", s["n"] == 200 and s["distinct"] == 200 and s["settled"] == 200 and near(s["hit"], 0.01) and near(s["model"], 0.05))
ok("return ratio = payout of the winners over stakes (54 / 200)", near(s["ret"], 54.0 / 200.0))
ok("shortfall is more than 2 standard errors, so CAP HELD", s["z"] < -2 and s["verdict"] == "CAP HELD")
fine = [q(i, 1.25, "won" if i < 5 else "lost") for i in range(100)]
sf = R.summarize(fine)[4]
ok("hit at the model chance: CAP NOT SUPPORTED", near(sf["hit"], 0.05) and sf["verdict"] == "CAP NOT SUPPORTED")
few = [q(i, 1.35, "lost") for i in range(10)]
ok("short of the model by less than the bar is INCONCLUSIVE", R.verdict({"lo": 1.3, "settled": 99, "settled_distinct": 99, "z": -1.0, "hit": 0.04, "model": 0.05}) == "INCONCLUSIVE")
ok("too few settled is COLLECTING", R.summarize(few)[5]["verdict"] == "COLLECTING")
same = [q(i, 1.35, "lost", legs=[["X", 0.5, 0.5], ["Y", 0.5, 0.5]]) for i in range(100)]
ok("the same combo asked 100 times is one distinct combo and stays COLLECTING", R.summarize(same)[5]["distinct"] == 1 and R.summarize(same)[5]["verdict"] == "COLLECTING")
ok("a band under 120% never carries a verdict", R.summarize(fine)[2]["verdict"] == "" and R.summarize([q(1, 1.05, "lost")])[2]["verdict"] == "")
ok("unsettled quotes count as quotes, not settled", R.summarize([q(1, 1.35, None)])[5]["n"] == 1 and R.summarize([q(1, 1.35, None)])[5]["settled"] == 0)
out = R.render(held)
ok("render ends with the RESULT line, names the cap, no dollar sign", out.splitlines()[-1].startswith("RESULT combo_suspect") and "130" in out and "$" not in out and "130:CAP_HELD" in out.splitlines()[-1])
oe = R.render([])
ok("empty data does not raise and lists what is missing", "Data missing: no usable quotes" in oe and "RESULT combo_suspect quotes=0" in oe)

d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table quotes(ts real, source text, sport text, n int, legs text, stake real, pays real, fair real, kalshi real, pct real, hours real, outcome text, resolved real, allowed_leg_misses int)")
rows = held[:3] + [q(50, 1.35, "won", misses=1), dict(q(51, 1.35, "won"), pct=None), q(52, 1.35, "won", fair=0.0), q(53, 1.35, "won")]
rows[-1]["ts"] = NOW - 90 * 86400                                              # outside a 60-day window
for r in rows:
    con.execute("insert into quotes(ts, source, sport, n, legs, stake, pays, fair, pct, outcome, allowed_leg_misses) values(?,?,?,?,?,?,?,?,?,?,?)",
                (r["ts"], "t", r["sport"], r["n"], r["legs"], r["stake"], r["pays"], r["fair"], r["pct"], r["outcome"], r["allowed_leg_misses"]))
con.commit(); con.close()
ro = R.connect(p)
L = R.load(ro, 60, NOW)
ok("load drops a leg-miss quote, a null pct, a zero fair and a row outside the window", len(L) == 3)
try:
    ro.execute("insert into quotes(ts) values(1)"); wrote = True
except sqlite3.OperationalError:
    wrote = False
ok("the connection is read-only", wrote is False)
e = sqlite3.connect(os.path.join(d, "e.db")); e.commit(); e.close()
ok("a file without the table reads as empty", R.load(R.connect(os.path.join(d, "e.db")), 60, NOW) == [])
o = sqlite3.connect(os.path.join(d, "o.db"))
o.execute("create table quotes(ts real, legs text, stake real, pays real, fair real, pct real, outcome text)")
o.execute("insert into quotes values(?,?,?,?,?,?,?)", (NOW - 5, "[]", 1, 27, 20, 1.35, "lost")); o.commit(); o.close()
ok("an older table without the leg-miss column still loads", len(R.load(R.connect(os.path.join(d, "o.db")), 60, NOW)) == 1)
ok("main prints and returns 0; a bad path returns 1", R.main(["--db", p, "--days", "100000"]) == 0 and R.main(["--db", os.path.join(d, "nodir", "x.db")]) == 1)

src = open(TOOL).read()
ENG = open(os.path.join(REPO, "nfl_combo_planner.py"), encoding="utf-8").read()
ok("the copied COMBO_SUSPECT equals the engine's", float(re.search(r"^COMBO_SUSPECT = ([0-9.]+)", ENG, re.M).group(1)) == R.COMBO_SUSPECT)
ok("the engine does not read the tool", "combo_suspect_report" not in ENG)
ok("the tool never writes or imports the engine", not re.search(r"\b(insert|update|delete|create|drop|alter)\b\s", src, re.I) and "import nfl_combo_planner" not in src and "?mode=ro" in src)


def mutant(old, new):
    assert src.count(old) == 1, old
    ns = {"__name__": "M"}
    exec(compile(src.replace(old, new), "m", "exec"), ns)
    return ns


m = mutant("return \"CAP HELD\" if d[\"z\"] <= -SE_BAR else", "return \"CAP HELD\" if d[\"z\"] <= 0 else")
ok("MUT a verdict that ignores the 2-error bar is caught", m["summarize"](fine)[4]["verdict"] != "CAP NOT SUPPORTED" or m["summarize"](held)[5]["verdict"] != "CAP HELD" or m["verdict"]({"lo": 1.3, "settled": 99, "settled_distinct": 99, "z": -1.0, "hit": 0.04, "model": 0.05}) == "CAP HELD")
m = mutant("d[\"settled_distinct\"] < MIN_DISTINCT or ", "")
ok("MUT the distinct-combo floor removed is caught", m["summarize"](same)[5]["verdict"] != "COLLECTING")
m = mutant("if r.get(\"allowed_leg_misses\"):", "if False:")
ok("MUT keeping leg-miss quotes is caught", len(m["load"](R.connect(p), 60, NOW)) != 3)
m = mutant("sum(r[\"pays\"] for r in s if r[\"outcome\"] == \"won\")", "sum(r[\"pays\"] for r in s)")
ok("MUT return counting losers as paid is caught", not near(m["summarize"](held)[5]["ret"], s["ret"]))
m = mutant("?mode=ro", "?mode=rw")
c2 = m["connect"](p)
try:
    c2.execute("insert into quotes(ts) values(2)"); w2 = True
except sqlite3.OperationalError:
    w2 = False
ok("MUT a writable connection is caught", w2 is True)

# ---- (#1404) the standard error counts each distinct combo once: repeats of one combo are not independent evidence
def uq(i, k, out):
    return q(i + 1000 * k, 1.35, out, legs=[["U%d" % i, 0.5, 0.5], ["V%d" % i, 0.5, 0.5]])


once = [uq(i, 0, "won" if i < 2 else "lost") for i in range(100)]
rep4 = [uq(i, k, "won" if i < 2 else "lost") for i in range(100) for k in range(4)]
z1, z4 = R.summarize(once)[5]["z"], R.summarize(rep4)[5]["z"]
ok("each quote asked 4 times: z equals the distinct-combo z, not 2x stronger", near(z1, z4) and R.summarize(rep4)[5]["distinct"] == 100)
m = mutant("by.setdefault(_key(r), []).append(r)", "by.setdefault(r[\"ts\"], []).append(r)")
ok("MUT repeats counted as independent is caught", not near(m["summarize"](rep4)[5]["z"], z1))
