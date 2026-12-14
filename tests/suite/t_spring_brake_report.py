# CHECK: group=engine
# tools/spring_brake_report.py (#1266): read-only report on the profit harvest's finished sales vs holding, per league and pooled. The tool uses the ENGINE's
# own delta / shrinkage / league key (one copy of the maths) and picks rows by the engine's rule (spring, sold, won/lost, done, newest SB["rows"]). Exact
# counts on a fixture, file untouched, no dollar figures, missing file/table/column handled, tool == engine on the same history, and mutants of the tool.
import os, io, json, hashlib, sqlite3, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
TSRC = open(os.path.join(REPO, "tools", "spring_brake_report.py")).read()
ENGINE_FILE = os.path.abspath("wahome/engine.py")


def loadtool(src, name):
    p = os.path.join(tempfile.mkdtemp(), name + ".py"); open(p, "w").write(src)
    spec = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


R = loadtool(TSRC, "R")
R.ENGINE_PATH = type(R.ENGINE_PATH)(ENGINE_FILE)
E, cleanup = R.load_engine()

d = tempfile.mkdtemp(); db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, pays real, frac real, chance real, "
            "by text, combo text, outcome text, held real, done real, spring int)")
n_i = [0]
def add(tk, off, cost, pays, frac, oc, sp=1, res="sold", done=5.0):
    n_i[0] += 1
    con.execute("insert into sell_log(ts,ticker,result,offer,cost,pays,frac,outcome,done,spring) values(?,?,?,?,?,?,?,?,?,?)", (1000 + n_i[0], tk, res, off, cost, pays, frac, oc, done, sp))
for i in range(12): add("KXNBAGAME-26NOV19LALBOS-LAL", 6.0, 4.0, 10.0, 1.0, "won")      # gave up a win
for i in range(3): add("KXNBAGAME-26NOV19LALBOS-LAL", 6.0, 4.0, 10.0, 1.0, "lost")     # saved a loss
for i in range(5): add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "lost")
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, None, done=None)                   # open
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "void")                            # void
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 0.4, "won")                             # part fill: counted, not scored
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "won", sp=None)                    # not a harvest
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "won", res="failed")               # did not sell
add("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "won", done=None)                  # settled but not marked done: engine does not read it
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()

rows, more, note = R.load(db, E)
rep = R.build(rows, E, more)
c = rep["counts"]
ok("no note; 21 scored-candidate rows (done, won/lost, tagged, sold)", note is None and len(rows) == 21, len(rows))
ok("counts exact", (c["sales"], c["scored"], c["void"], c["unscorable"], c["open"], c["beat_holding"], c["gave_up"]) == (24, 20, 1, 1, 2, 8, 12), c)
t = rep["table"]
ok("league = the engine's bet_key of the ticker; pooled n 20", t["pool"]["n"] == 20 and t["leagues"]["nba"]["n"] == 15 and t["leagues"]["nfl"]["n"] == 5 and all(r["league"] in ("nba", "nfl") for r in rows))
ok("a leaking league is pickier, a saving league is not", t["leagues"]["nba"]["extra"] >= 0 and t["leagues"]["nfl"]["extra"] <= 0, t["leagues"])
ok("extra within the cap", all(-E.SB["max_loose"] - 1e-12 <= v["extra"] <= E.SB["max_tight"] + 1e-12 for v in t["leagues"].values()))
ok("verdict is one of the words", rep["verdict"] in ("COLLECTING", "BEATS_HOLDING", "LEAKING", "EVEN"), rep["verdict"])

# the tool and the engine's own brake agree on the same file (the engine reads it through its own store)
E.store_open(os.path.join(tempfile.mkdtemp(), "e.db")); E.console_note = lambda *a, **k: None
def engine_view(dbfile, nrows=None):
    """What the engine's brake would build from this file: same SQL text as the engine, run on a copy of the file through the engine's own functions."""
    c2 = sqlite3.connect(dbfile); c2.row_factory = sqlite3.Row
    q = ("select ticker, offer, cost, pays, frac, outcome from sell_log where spring = 1 and result = 'sold' "
         "and outcome in ('won','lost') and done is not null order by ts desc limit ?")
    rs = [dict(r) for r in c2.execute(q, (nrows or E.SB["rows"],))]; c2.close()
    pairs = []
    for r in rs:
        dd = E.spring_sale_delta(r)
        if dd is not None:
            pairs.append((E.bet_key([r.get("ticker")]), dd))
    return E.spring_brake_calc(pairs)
eng = engine_view(db)
ok("tool table == engine table on the same file (n, hat, move, state per league, and pooled)", eng["pool"] == t["pool"] and eng["leagues"] == t["leagues"], (eng["pool"], t["pool"]))
# the engine's real reader on the same data (through its own store) must give the same table too
E._ledger_table()
E.store_x("delete from sell_log")
for r in sqlite3.connect(db).execute("select ts,ticker,result,offer,cost,pays,frac,outcome,done,spring from sell_log"):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, outcome, done, spring) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (r[0], r[1], r[2], "smart", "single", "yes", r[3], r[4], r[5], r[6], r[7], r[8], r[9]))
E.SB_CACHE["at"] = 0.0; E.SB_CACHE["v"] = None
live = E.spring_brake_table(force=True)
ok("tool table == the engine's real brake table (read through its own store)", live == t, (live and live["pool"], t["pool"]))
ok("the newest-400 cut is shared: same constant, same order", E.SB["rows"] == 400 and "order by ts desc limit ?" in TSRC)
# 450 scored sales: only the newest 400 count in both
d4 = os.path.join(d, "big.db"); c4 = sqlite3.connect(d4)
c4.execute("create table sell_log(ts real, ticker text, result text, offer real, cost real, pays real, frac real, outcome text, done real, spring int)")
for i in range(450):
    c4.execute("insert into sell_log values(?,?,?,?,?,?,?,?,?,?)", (1000 + i, "KXNBAGAME-26NOV19LALBOS-LAL", "sold", 6.0, 4.0, 10.0, 1.0, "won" if i >= 50 else "lost", 5.0, 1))
c4.commit(); c4.close()
rb, mb, nb = R.load(d4, E)
ok("only the newest 400 are read (the 50 oldest 'lost' are out)", len(rb) == 400 and all(r["outcome"] == "won" for r in rb) and R.build(rb, E, mb)["table"]["pool"] == engine_view(d4)["pool"])

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db, "--engine", ENGINE_FILE])
text = buf.getvalue()
ok("main exits 0, prints counts and RESULT lines", rc == 0 and "RESULT spring_counts" in text and "RESULT spring_verdict" in text and "24 harvest sales" in text, text[:300])
ok("no money figures in the output", "$" not in text)
jb = io.StringIO()
with contextlib.redirect_stdout(jb):
    R.main(["--db", db, "--engine", ENGINE_FILE, "--json"])
ok("json parses", json.loads(jb.getvalue())["counts"]["sales"] == 24)
ok("file is byte-identical after the run", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)
ok("missing history file handled", R.load(os.path.join(d, "nope.db"), E)[0] == [] and R.main(["--db", os.path.join(d, "nope.db"), "--engine", ENGINE_FILE]) == 1)
ok("a missing history file is not created by the tool", not os.path.exists(os.path.join(d, "nope.db")))
ok("missing engine handled", R.main(["--db", db, "--engine", os.path.join(d, "none.py")]) == 1)
d2 = os.path.join(d, "e.db"); c2 = sqlite3.connect(d2); c2.execute("create table sell_log(ts real, ticker text, result text)"); c2.commit(); c2.close()
r2, m2, n2 = R.load(d2, E)
ok("no spring column: empty with a note, report says COLLECTING", r2 == [] and "spring" in (n2 or "") and R.build([], E)["verdict"] == "COLLECTING")
d3 = os.path.join(d, "n.db"); sqlite3.connect(d3).close()
ok("no sell_log table: note, no crash", R.load(d3, E)[0] == [] and "sell_log" in (R.load(d3, E)[2] or ""))
ok("empty report renders", "RESULT spring_verdict COLLECTING" in R.render(R.build([], E)))
cleanup()

# mutants of the tool
MUT = {
    "done not required": (" and done is not null", ""),
    "no newest-400 cut": ("order by ts desc limit ?\", (E.SB[\"rows\"],)", "order by ts desc\", ()"),
    "league from something else": ('r["league"] = E.bet_key([r.get("ticker")])', 'r["league"] = "all"'),
    "untagged sales read": ("where spring = 1 and result = 'sold' \"\n            \"and outcome", "where result = 'sold' \"\n            \"and outcome"),
    "void and open scored": ("and outcome in ('won','lost') and done", "and done"),
    "own copy of the delta": ("d = E.spring_sale_delta(r)", "d = 0.5"),
    "dollars in output": ('lines = ["Profit harvest vs holding to settlement: %d', 'lines = ["Profit harvest ($) vs holding to settlement: %d'),
    "file not opened read-only": ("?mode=ro", ""),
}
for name, (a, b) in MUT.items():
    if TSRC.count(a) != 1:
        ok("mutant '%s' applies" % name, False, TSRC.count(a)); continue
    try:
        M = loadtool(TSRC.replace(a, b), "M%d" % abs(hash(name)))
        M.ENGINE_PATH = type(M.ENGINE_PATH)(ENGINE_FILE)
        E2, cl2 = M.load_engine()
        res = []
        rr, mm, _ = M.load(db, E2); rp = M.build(rr, E2, mm)
        res.append(rp["counts"] == rep["counts"] and rp["table"] == t)
        rb2, mb2, _ = M.load(d4, E2)
        res.append(len(rb2) == 400)
        res.append("$" not in M.render(rp))
        res.append(len(rr) == 21)
        res.append(hashlib.sha256(open(db, "rb").read()).hexdigest() == before)
        M.load(os.path.join(d, "ghost.db"), E2); res.append(not os.path.exists(os.path.join(d, "ghost.db")))
        cl2()
        caught = not all(res)
    except Exception:
        caught = True
    ok("mutant '%s' is caught" % name, caught)
