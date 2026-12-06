# CHECK: group=engine
# Loss-cut cleanup: (1) the loss-cut switches' phone help text carries no dollar figure (no-amounts-in-UI rule);
# (2) tools/loss_cut_state_report.py opens a database whose path has a space, '?' and '#'. Fake data only.
import os, re, sqlite3, tempfile, importlib.util
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SETJS = open("wtest/spa/settings.js", encoding="utf-8").read()
for key in ("loss_cut_default", "loss_cut_state"):
    m = re.search(r"tgl\('" + key + r"',(.*)", SETJS)
    ok(key + " toggle exists", bool(m))
    ok(key + " help text has no dollar sign", bool(m) and "$" not in m.group(1))
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "loss_cut_state_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
d = os.path.join(tempfile.mkdtemp(), "odd dir? #1"); os.makedirs(d)
p = os.path.join(d, "h #2?.db")
con = sqlite3.connect(p)
con.execute("create table loss_cut_state (ts, ticker, league, game, guard, kq, mq, wp, cb, frac, p, would_veto, out, leg_out, cutval)")
con.execute("insert into loss_cut_state values (1,'T','nba','g',1,0,0,0.2,0,0.5,0.2,1,0,0,0)")
con.commit(); con.close()
rows = R.load(p)
ok("report reads a db at a path with space, ? and #", len(rows) == 1 and rows[0]["league"] == "nba")
