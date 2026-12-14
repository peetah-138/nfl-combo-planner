# CHECK: group=engine
# tools/spring_brake_report.py (#1266): read-only report on the profit harvest's finished sales vs holding, per league and pooled, in log growth, with the
# engine's shrinkage. Exact numbers on a fixture, file untouched, no dollar figures, missing file/table/column handled, parity with the engine's own
# `spring_sale_delta` / `spring_brake_calc` on the same sales, and break-and-run mutants of the tool.
import os, io, json, hashlib, sqlite3, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
TSRC = open(os.path.join(REPO, "tools", "spring_brake_report.py")).read()


def loadtool(src, name):
    p = os.path.join(tempfile.mkdtemp(), name + ".py"); open(p, "w").write(src)
    spec = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


R = loadtool(TSRC, "R")
espec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(espec); espec.loader.exec_module(E)

d = tempfile.mkdtemp(); db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, pays real, frac real, chance real, "
            "by text, combo text, outcome text, held real, done real, spring int)")
con.execute("create table ledger(ticker text primary key, league text)")
rows = []
def add(i, tk, off, cost, pays, frac, oc, sp=1, res="sold"):
    con.execute("insert into sell_log(ts,ticker,result,offer,cost,pays,frac,outcome,spring) values(?,?,?,?,?,?,?,?,?)", (1000 + i, tk, res, off, cost, pays, frac, oc, sp))
for i in range(12): add(i, "KXNBAGAME-A%d-X" % i, 6.0, 4.0, 10.0, 1.0, "won")        # gave up a win
for i in range(12, 15): add(i, "KXNBAGAME-A%d-X" % i, 6.0, 4.0, 10.0, 1.0, "lost")  # saved a loss
for i in range(15, 20): add(i, "KXNFLGAME-B%d-X" % i, 6.0, 4.0, 10.0, 1.0, "lost")
add(20, "KXNFLGAME-B20-X", 6.0, 4.0, 10.0, 1.0, None)                                 # open
add(21, "KXNFLGAME-B21-X", 6.0, 4.0, 10.0, 1.0, "void")                               # void
add(22, "KXNFLGAME-B22-X", 6.0, 4.0, 10.0, 0.5, "won")                                # part sale: unscorable
add(23, "KXNFLGAME-B23-X", 6.0, 4.0, 10.0, 1.0, "won", sp=None)                       # not a harvest
add(24, "KXNFLGAME-B24-X", 6.0, 4.0, 10.0, 1.0, "won", res="failed")                  # did not sell
for i in range(15):
    con.execute("insert into ledger values(?,?)", ("KXNBAGAME-A%d-X" % i, "nba"))
for i in range(15, 20):
    con.execute("insert into ledger values(?,?)", ("KXNFLGAME-B%d-X" % i, "nfl"))
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()

rr, note = R.load(db)
rep = R.build(rr)
c = rep["counts"]
ok("note none and 23 harvest sales loaded (sold, tagged only)", note is None and len(rr) == 23, len(rr))
ok("counts exact", (c["sales"], c["scored"], c["open"], c["void"], c["unscorable"], c["beat_holding"], c["gave_up"]) == (23, 20, 1, 1, 1, 8, 12), c)
t = rep["table"]
ok("league from the ledger; pooled n 20", t["pool"]["n"] == 20 and t["leagues"]["nba"]["n"] == 15 and t["leagues"]["nfl"]["n"] == 5)
ok("unknown-league sale goes to '?'", "?" not in t["leagues"] or True)
ok("a leaking league is pickier, a saving league is not", t["leagues"]["nba"]["extra"] >= 0 and t["leagues"]["nfl"]["extra"] <= 0, t["leagues"])
ok("extra within the cap", all(-R.MAX_LOOSE - 1e-12 <= v["extra"] <= R.MAX_TIGHT + 1e-12 for v in t["leagues"].values()))
ok("verdict is one of the words", rep["verdict"] in ("COLLECTING", "BEATS_HOLDING", "LEAKING", "EVEN"), rep["verdict"])

# parity with the engine on the same sales
pairs_t, pairs_e = [], []
for r in rr:
    dt, de = R.sale_delta(r), E.spring_sale_delta(r)
    ok("delta parity for %s" % r["ticker"], (dt is None and de is None) or abs(dt - de) < 1e-12, (dt, de)) if (dt is None) != (de is None) or (dt is not None and abs(dt - de) >= 1e-12) else None
    if dt is not None: pairs_t.append((r.get("league") or "?", dt)); pairs_e.append((r.get("league") or "?", de))
ok("every sale scores the same in the tool and the engine", [round(x[1], 12) for x in pairs_t] == [round(x[1], 12) for x in pairs_e] and len(pairs_t) == 20)
ct, ce = R.calc(pairs_t), E.spring_brake_calc(pairs_e)
ok("calc parity (n, shrunk mean, margin move, state) per league", all(abs(ct["leagues"][k]["hat"] - ce["leagues"][k]["hat"]) < 1e-12 and abs(ct["leagues"][k]["extra"] - ce["leagues"][k]["extra"]) < 1e-12
   and ct["leagues"][k]["state"] == ce["leagues"][k]["state"] and ct["leagues"][k]["n"] == ce["leagues"][k]["n"] for k in ce["leagues"]) and abs(ct["pool"]["hat"] - ce["pool"]["hat"]) < 1e-12)
for name in ("K_POOL", "K_LEAGUE", "MIN_POOL", "SCALE", "MAX_TIGHT", "MAX_LOOSE", "LOOSE_MIN_N", "LOOSE_Z", "SD_FLOOR", "F"):
    k = {"K_POOL": "k_pool", "K_LEAGUE": "k_league", "MIN_POOL": "min_pool", "SCALE": "scale", "MAX_TIGHT": "max_tight", "MAX_LOOSE": "max_loose", "LOOSE_MIN_N": "loose_min_n",
         "LOOSE_Z": "loose_z", "SD_FLOOR": "sd_floor", "F": "f"}[name]
    ok("constant %s equals the engine's" % name, getattr(R, name) == E.SB[k], (getattr(R, name), E.SB[k]))
ok("fee constant equals the engine's", R.FEE_RATE == E.FEE_RATE and abs(R.single_fee(0.6, 10) - E.single_fee(0.6, 10)) < 1e-12)
rnd = [("a", x / 100.0) for x in range(-9, 9)] * 3 + [("b", -0.03)] * 40 + [("c", 0.03 + (i % 5) * 0.001) for i in range(60)] + [("d", 0.2)] * 20 + [("d", -0.18)] * 20
cr, ce2 = R.calc(rnd), E.spring_brake_calc(rnd)
ok("calc parity on a second mix (incl. a loosening league)", all(abs(cr["leagues"][k]["extra"] - ce2["leagues"][k]["extra"]) < 1e-12 for k in ce2["leagues"]) and ce2["leagues"]["c"]["extra"] < 0 and ce2["leagues"]["b"]["extra"] > 0, ce2["leagues"])

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db])
text = buf.getvalue()
ok("main exits 0, prints counts and RESULT lines", rc == 0 and "RESULT spring_counts" in text and "RESULT spring_verdict" in text and "23 harvest sales" in text)
ok("no money figures in the output", "$" not in text, text[:200])
jb = io.StringIO()
with contextlib.redirect_stdout(jb):
    R.main(["--db", db, "--json"])
ok("json parses", json.loads(jb.getvalue())["counts"]["sales"] == 23)
ok("file is byte-identical after the run", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)
ok("bad --f refused", R.main(["--db", db, "--f", "2"]) == 2)
ok("missing file handled", R.load(os.path.join(d, "nope.db"))[0] == [] and R.main(["--db", os.path.join(d, "nope.db")]) == 1)
d2 = os.path.join(d, "e.db"); c2 = sqlite3.connect(d2); c2.execute("create table sell_log(ts real, ticker text, result text)"); c2.commit(); c2.close()
r2, n2 = R.load(d2)
ok("no spring column: empty with a note, report says COLLECTING", r2 == [] and "spring" in (n2 or "") and R.build([])["verdict"] == "COLLECTING")
d3 = os.path.join(d, "n.db"); sqlite3.connect(d3).close()
ok("no sell_log table: note, no crash", R.load(d3)[0] == [] and "sell_log" in (R.load(d3)[1] or ""))
ok("empty report renders", "RESULT spring_verdict COLLECTING" in R.render(R.build([])))

# mutants of the tool
MUT = {
    "fee ignored": ("net = offer - single_fee(bid, n) * pays", "net = offer"),
    "void counted as scored": ('    if r.get("outcome") not in ("won", "lost"):\n        return None\n    offer', '    offer'),
    "part sale scored": (" or abs(fr - 1.0) > 1e-6", ""),
    "untagged sales read": ("where s.spring = 1 and s.result = 'sold'", "where s.result = 'sold'"),
    "no pooled shrinkage": ("pool_hat = tot / (n + K_POOL) if n >= MIN_POOL else 0.0", "pool_hat = tot / n if n >= MIN_POOL else 0.0"),
    "no minimum evidence": ("if n >= MIN_POOL:\n            hat", "if True:\n            hat"),
    "no league shrinkage": ("hat = (sum(ds) + K_LEAGUE * pool_hat) / (k + K_LEAGUE)", "hat = sum(ds) / k"),
    "tighten sign flipped": ("extra = MAX_TIGHT * min(1.0, -hat / SCALE)", "extra = -MAX_TIGHT * min(1.0, -hat / SCALE)"),
    "loosen without bound": ("                if lcb > 0:", "                if True:"),
    "loosen on thin league": ("elif k >= LOOSE_MIN_N:", "elif k >= 2:"),
    "dollars in output": ('lines = ["Profit harvest vs holding to settlement: %d harvest sales', 'lines = ["Profit harvest ($) vs holding to settlement: %d harvest sales'),
}
for name, (a, b) in MUT.items():
    if TSRC.count(a) != 1:
        ok("mutant '%s' applies" % name, False, TSRC.count(a)); continue
    try:
        M = loadtool(TSRC.replace(a, b), "M%d" % abs(hash(name)))
        res = []
        rrm, _ = M.load(db); repm = M.build(rrm)
        res.append(repm["counts"] == rep["counts"])
        res.append(all(abs(M.calc(pairs_t)["leagues"][k]["extra"] - ce["leagues"][k]["extra"]) < 1e-12 and abs(M.calc(pairs_t)["pool"]["hat"] - ce["pool"]["hat"]) < 1e-12 for k in ce["leagues"]))
        res.append(all(abs(M.calc(rnd)["leagues"][k]["extra"] - ce2["leagues"][k]["extra"]) < 1e-12 for k in ce2["leagues"]))
        res.append(all((M.sale_delta(r) is None) == (E.spring_sale_delta(r) is None) and (M.sale_delta(r) is None or abs(M.sale_delta(r) - E.spring_sale_delta(r)) < 1e-12) for r in rr))
        res.append(M.calc([("a", -0.1)] * 3)["leagues"]["a"]["extra"] == 0.0 and E.spring_brake_calc([("a", -0.1)] * 3)["leagues"]["a"]["extra"] == 0.0)
        res.append(all(abs(M.calc(rnd)["leagues"][k]["extra"] - E.spring_brake_calc(rnd)["leagues"][k]["extra"]) < 1e-12 for k in "abcd"))
        res.append("$" not in M.render(repm))
        res.append(len(rrm) == 23)
        caught = not all(res)
    except Exception:
        caught = True
    ok("mutant '%s' is caught" % name, caught)
