# CHECK: group=engine
# tools/chooser_report.py (record-only chooser): read-only, counts / cents / percents only, a paste-able RESULT line, the same gate as the engine.
import os, sqlite3, tempfile, importlib.util, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

d = tempfile.mkdtemp(); p = os.path.join(d, "h.db")
con = sqlite3.connect(p)
con.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, kind text, side text, league text, would_do text, rules_did text, "
            "reason text, q real, lam real, cost_c real, bid_c real, slip real, hedge_c real, legs_left integer, live integer, ev_hold real, ev_sell real, "
            "ev_hedge real, ev_cut real, rules_val_c real, out integer, held_c real, rules_c real, chooser_c real, gain_c real, scored integer, bid_src text)")
con.execute("create table chooser_edge(id integer primary key, ts real, ticker text, leg text, side text, kind text, league text, q real, ask_c real, fee_c real, edge_c real, out integer, gain_c real)")
con.execute("create table chooser_exposure(id integer primary key, ts real, n_open integer, n_live integer, top_leg_pct real, top_game_pct real, shared_combos integer, at_risk_pct real)")
for i in range(30):
    con.execute("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,gain_c,scored,out) values(?,?,?,?,?,?,?,?,?,?)",
                (1000 + i * 40000, "T%d" % i, "combo", "yes", "nba", "SELL", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1, 0))
con.execute("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,gain_c,scored,out) values(?,?,?,?,?,?,?,?,?,?)", (2000, "A1", "combo", "yes", "nba", "HOLD", "HOLD", 0.0, 1, 1))
con.execute("insert into chooser_shadow(ts,ticker,kind,side,league,would_do,rules_did,gain_c,scored,out) values(?,?,?,?,?,?,?,?,?,?)", (2001, "U1", "combo", "yes", "nba", "SELL", "HOLD", None, 1, 1))
con.execute("update chooser_shadow set bid_src='probe' where ticker in ('T0','T1','T2')")   # three scored rows whose bid came from the evidence probe
con.execute("insert into chooser_edge(ts,ticker,leg,side,kind,league,q,ask_c,fee_c,edge_c,out,gain_c) values(1,'T','L','yes','combo','nba',0.6,50,1.7,8.3,1,48.3)")
con.execute("insert into chooser_exposure(ts,n_open,n_live,top_leg_pct,top_game_pct,shared_combos,at_risk_pct) values(1,5,2,40.0,50.0,2,12.5)")
con.commit(); con.close()
before = open(p, "rb").read()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p])
out = buf.getvalue()
ok("main exits 0 and prints the three RESULT lines", rc == 0 and all(("RESULT " + k) in out for k in ("chooser_counts", "chooser_gain", "chooser_verdict")))
ok("the counts line has the rows and what the chooser would do", "RESULT chooser_counts rows=32 scored=32 unscored=1 " in out and "sell=31" in out)
ok("the split by bid source: scored rows with a probe bid vs the rest, as its own RESULT line", "RESULT chooser_bid_src scored=32 probe=3 real=29" in out and "probe quote 3, real offer or older row 29" in out)
ok("verdict QUALIFIES on 30 clean disagreeing bets", "RESULT chooser_verdict QUALIFIES" in out)
ok("agreeing rows and unscored rows are reported but not in the gate", "RESULT chooser_gain n=30 agree=1 " in out)
ok("no dollar sign anywhere", "$" not in out)
ok("the file is untouched (read-only)", open(p, "rb").read() == before)
ok("exposure and edge sections show percents and cents", "top pick 40.00%" in out and "+8.3 cents" in out)
p2 = os.path.join(d, "empty.db"); sqlite3.connect(p2).close()
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", p2])
ok("a file with no chooser tables: COLLECTING, exit 0", rc == 0 and "RESULT chooser_verdict COLLECTING" in buf.getvalue() and "rows=0 " in buf.getvalue())
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", os.path.join(d, "missing.db")])
ok("a missing file: exit 1, no crash", rc == 1)
open(os.path.join(d, "bad.db"), "w").write("not a database at all, just text\n" * 50)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", os.path.join(d, "bad.db")])
ok("a damaged file: exit 1, no crash", rc == 1)
