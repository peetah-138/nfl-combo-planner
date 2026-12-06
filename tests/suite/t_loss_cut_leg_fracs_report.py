# CHECK: group=engine
# Shadow report part 3: all-legs clock (leg_fracs) vs the stored weakest-leg frac. Counts only; fake data.
import os, json, sqlite3, tempfile, importlib.util, io, contextlib
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "loss_cut_state_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
L = lambda *fr: json.dumps([{"tk": "T%d" % i, "side": "yes", "q": 0.3, "frac": f} for i, f in enumerate(fr)])
rows = [
    {"frac": 0.2, "leg_fracs": L(0.2, 0.9)},          # min matches, one below half
    {"frac": 0.4, "leg_fracs": L(0.1, 0.4)},          # min differs, two below half
    {"frac": 0.3, "leg_fracs": None},                 # old row
    {"frac": 0.3, "leg_fracs": "{not json"},          # unreadable
    {"frac": 0.3, "leg_fracs": '{"a": 1}'},           # wrong shape
    {"frac": 0.3, "leg_fracs": L(None, None)},        # no clocks
    {"frac": 0.3, "leg_fracs": "[]"},                 # empty list
]
s = R.leg_fracs_summary(rows)
ok("counts rows", s["rows"] == 7)
ok("absent counted and skipped", s["absent"] == 1)
ok("unreadable counted (bad json + wrong shape)", s["unreadable"] == 2)
ok("with_legs", s["with_legs"] == 4 and s["no_clock"] == 2)
ok("min differs counted once", s["min_differs"] == 1)
ok("multi below half counted once", s["multi_below_half"] == 1)
ok("empty input is fine", R.leg_fracs_summary([])["rows"] == 0)
txt = R.render_leg_fracs(s)
ok("RESULT line present", any(l.startswith("RESULT leg_fracs rows=7 absent=1 unreadable=2") for l in txt.splitlines()))
ok("no dollar sign", "$" not in txt)

d = tempfile.mkdtemp()
p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table loss_cut_state (ts, ticker, league, game, guard, kq, mq, wp, cb, frac, p, would_veto, out, leg_out, cutval, leg_fracs text)")
con.execute("insert into loss_cut_state values (1,'T','nba','g','ok',0.1,0.1,0.1,0,0.4,0.2,1,0,0,0,?)", (L(0.1, 0.4),))
con.execute("insert into loss_cut_state values (2,'T','nba','g2','ok',0.1,0.1,0.1,0,0.4,0.2,1,0,0,0,NULL)")
con.commit(); con.close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p])
out = buf.getvalue()
ok("main exits 0 and prints RESULT", rc == 0 and "RESULT leg_fracs rows=2 absent=1 unreadable=0 with_legs=1 no_clock=0 min_differs=1 multi_below_half=1" in out)

# old file with no leg_fracs column: all rows absent, no error
p2 = os.path.join(d, "old.db")
con = sqlite3.connect(p2)
con.execute("create table loss_cut_state (ts, ticker, league, game, guard, kq, mq, wp, cb, frac, p, would_veto, out, leg_out, cutval)")
con.execute("insert into loss_cut_state values (1,'T','nba','g','ok',0.1,0.1,0.1,0,0.4,0.2,1,0,0,0)")
con.commit(); con.close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p2])
ok("old table without the column: absent, no error", rc == 0 and "rows=1 absent=1 unreadable=0" in buf.getvalue())
