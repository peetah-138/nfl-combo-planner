# CHECK: group=engine
# tools/exit_cap_report.py (#375): read-only counts and ratios from exit_cap_shadow joined to ledger, no amounts. Exact counts on a
# fixture, file untouched, missing file/table handled, and nothing in the engine reads exit_cap_shadow back.
import os, io, re, json, hashlib, sqlite3, tempfile, contextlib, importlib.util
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "exit_cap_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

d = tempfile.mkdtemp()
db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table exit_cap_shadow(ts real, ticker text, kind text, side text, n real, cost real, chance real, state text, "
            "bid real, net real, top real, live_line real, live_decision text, cap real, alt_line real, alt_decision text)")
con.execute("create table ledger(ticker text primary key, kind text, league text, side text, cost real, back real, status text, closed real)")


def sh(ts, t, cost, net, live, alt):
    con.execute("insert into exit_cap_shadow values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (ts, t, "win", "yes", 10, cost, 0.9, "live", 0.9, net, 9.7, 0, live, 9.7, 0, alt))


# A: cap fires first at ts 200 (paper ratio 1.2), bet held and won at ratio 1.5 -> cap worse (-0.3)
sh(100, "A", 8.0, 8.4, "hold", "hold"); sh(200, "A", 8.0, 9.6, "hold", "take_profit"); sh(300, "A", 8.0, 9.7, "hold", "take_profit")
con.execute("insert into ledger values('A','win','nba','yes',8.0,12.0,'won',900)")
# B: cap fires (ratio 1.1), bet lost back 0 -> cap better (+1.1)
sh(200, "B", 10.0, 11.0, "hold", "take_profit")
con.execute("insert into ledger values('B','win','nba','yes',10.0,0.0,'lost',900)")
# C: cap fires (ratio 1.0), actual 1.0 -> tie
sh(200, "C", 5.0, 5.0, "hold", "take_profit")
con.execute("insert into ledger values('C','win','nfl','yes',5.0,5.0,'sold',900)")
# D: cap never fires (both hold; and a row where live also sells does not count)
sh(200, "D", 5.0, 5.2, "hold", "hold"); sh(210, "D", 5.0, 5.3, "take_profit", "take_profit")
con.execute("insert into ledger values('D','win','nfl','yes',5.0,10.0,'won',900)")
# E: cap fired, not closed yet -> open
sh(200, "E", 5.0, 5.9, "hold", "take_profit")
# F: cap fires only AFTER the bet closed -> not counted as a fire
sh(2000, "F", 5.0, 5.9, "hold", "take_profit")
con.execute("insert into ledger values('F','win','nfl','yes',5.0,10.0,'won',900)")
# G: fires but ledger cost missing -> unscored
sh(200, "G", 5.0, 5.9, "hold", "take_profit")
con.execute("insert into ledger values('G','win','nfl','yes',NULL,10.0,'won',900)")
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()

shadow, ledger, note = R.load(db)
bets = R.join(shadow, ledger)
rep = R.build(bets)
t = rep["total"]
ok("note None, 10 shadow rows, 7 bets", note is None and len(shadow) == 10 and len(bets) == 7, (len(shadow), len(bets)))
ok("total counts exact", (t["n"], t["never"], t["open"], t["unscored"], t["cap_better"], t["cap_worse"], t["tie"], t["scored"])
   == (7, 2, 1, 1, 1, 1, 1, 3), t)
ok("mean delta is (-0.3 + 1.1 + 0) / 3", t["mean_delta_per_cost"] == round((-0.3 + 1.1 + 0.0) / 3, 4), t["mean_delta_per_cost"])
ok("better rate 1/3, flagged too few", t["better_rate"] == 0.3333 and t["too_few"] is True)
ok("league nba scored 2", rep["league"]["nba"]["scored"] == 2 and rep["league"]["nba"]["cap_better"] == 1)
ok("how it ended: sold row scored as tie", rep["how_it_ended"]["sold"]["tie"] == 1 and rep["how_it_ended"]["open"]["open"] == 1)

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db])
text = buf.getvalue()
ok("main exits 0 and prints", rc == 0 and "7 bets recorded" in text, text[:200])
ok("no money figures in the output", "$" not in text)
jb = io.StringIO()
with contextlib.redirect_stdout(jb):
    R.main(["--db", db, "--json"])
ok("json output parses", json.loads(jb.getvalue())["total"]["n"] == 7)
ok("file is byte-identical after the run", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)

s2, l2, n2 = R.load(os.path.join(d, "nope.db"))
ok("missing file is a note, not a crash", n2 is not None and s2 == [] and l2 == {})
e = os.path.join(d, "empty.db"); sqlite3.connect(e).close()
ok("missing table is a note", R.load(e)[2] is not None)
ok("main returns 1 on a missing table", R.main(["--db", e]) == 1)
c2 = sqlite3.connect(db); c2.execute("drop table ledger"); c2.commit(); c2.close()
s3, l3, n3 = R.load(db)
ok("missing ledger: every fired bet is open, none scored", n3 is None and R.build(R.join(s3, l3))["total"]["scored"] == 0)

# the engine itself never reads the shadow table back for a decision (it only inserts and prunes rows)
src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
reads = [m for m in re.findall(r"select[^\"']*\bfrom\s+exit_cap_shadow", src, re.I) if "rowid" not in m and "count(*)" not in m]
ok("engine never selects from exit_cap_shadow (only prune subqueries)", not reads, reads)
ok("the report only opens the file read-only", "mode=ro" in open(os.path.join(REPO, "tools", "exit_cap_report.py")).read())

# (#1404) the read-only URI is built with pathlib's as_uri: a folder name with a space, # or ? still opens
odd = os.path.join(tempfile.mkdtemp(), "a b#c?d"); os.makedirs(odd)
import shutil; shutil.copy(db, os.path.join(odd, "h.db"))
ok("a path with a space, # and ? opens read-only", R.load(os.path.join(odd, "h.db"))[2] is None)
ok("the report builds its URI with as_uri", "as_uri()" in open(os.path.join(REPO, "tools", "exit_cap_report.py")).read())
