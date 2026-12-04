# CHECK: group=engine
# tools/declined_sales_report.py: read-only counts and ratios from the sell_decline table, no amounts. Exact counts on a fixture,
# file untouched, missing file/table handled. Plus: the hold log still swallows its own errors and changes no sale.
import os, io, json, hashlib, sqlite3, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "declined_sales_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

d = tempfile.mkdtemp()
db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table sell_decline(id integer primary key, ts real, ticker text, side text, kind text, league text, tag text, "
            "real int, offer real, cost real, pays real, frac real, chance real, mins_left real, lead real, why text, "
            "outcome text, held_payout real, delta real, done real)")
rows = [  # ts, league, tag, real, offer, cost, chance, mins, outcome, held, delta
    (1000, "nba", "below_line", 1, 4.0, 5.0, 0.80, 3.0, "won", 10.0, 6.0),       # offer 0.8 of cost, 75-90%, under 5: right
    (1001, "nba", "below_line", 1, 4.5, 5.0, 0.60, 10.0, "lost", 0.0, -4.5),     # 0.9 of cost, 50-75%, 5-15: wrong
    (1002, "nba", "no_rule", 1, 5.0, 5.0, 0.95, 40.0, "won", 5.0, 0.0),          # 1.0 of cost, 90%+, 30+: tie
    (1003, "nfl", "sale_bar", 1, 6.0, 5.0, 0.30, None, "won", None, None),       # unscored
    (1004, "nfl", "sale_bar", 1, 6.0, 5.0, 0.30, 20.0, None, None, None),        # open
    (1005, "nfl", "daily_cap", 0, 6.0, 5.0, 0.30, 20.0, "won", 9.0, 3.0),        # pause, never scored
    (1006, "nfl", "no_rule", 1, 3.0, 5.0, 0.40, 20.0, "void", None, None),       # void
]
for i, (ts, lg, tag, real, off, cost, ch, mins, oc, held, dl) in enumerate(rows):
    con.execute("insert into sell_decline values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (i + 1, ts, "T%d" % i, "yes", "single", lg, tag, real, off, cost, 10.0, 1.0, ch, mins, 0, "w", oc, held, dl, None))
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()

rr, note = R.load(db)
rep = R.build(rr)
t = rep["total"]
ok("note is None and 7 rows", note is None and len(rr) == 7)
ok("total counts exact", (t["n"], t["pauses"], t["open"], t["void"], t["unscored"], t["right"], t["wrong"], t["tie"], t["scored"])
   == (7, 1, 1, 1, 1, 1, 1, 1, 3), t)
ok("right rate is 1/3 and flagged too few", t["right_rate"] == 0.3333 and t["too_few"] is True)
ok("league nba scored 3, right 1", rep["league"]["nba"]["scored"] == 3 and rep["league"]["nba"]["right"] == 1)
ok("league nfl: 1 pause, 1 open, 1 unscored, 1 void", (rep["league"]["nfl"]["pauses"], rep["league"]["nfl"]["open"],
   rep["league"]["nfl"]["unscored"], rep["league"]["nfl"]["void"]) == (1, 1, 1, 1))
ok("minutes buckets", rep["minutes_left"]["under 5 min"]["n"] == 1 and rep["minutes_left"]["30+ min"]["n"] == 1
   and rep["minutes_left"]["unknown"]["n"] == 1 and rep["minutes_left"]["15-30 min"]["n"] == 3)
ob = rep["offer_vs_cost"]
ok("offer-vs-cost buckets", (ob["50-90% of cost"]["n"], ob["90-100% of cost"]["n"], ob["100-125% of cost"]["n"]) == (2, 1, 4), ob)
ok("held per offered ratio (scored: 10+0+5 over 4+4.5+5)", rep["held_per_offered"] == round(15.0 / 13.5, 4), rep["held_per_offered"])

buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db])
text = buf.getvalue()
ok("main exits 0 and prints", rc == 0 and "7 holds recorded" in text)
ok("no money figures in the output", "$" not in text, text[:300])
jb = io.StringIO()
with contextlib.redirect_stdout(jb):
    R.main(["--db", db, "--json"])
ok("json output parses", json.loads(jb.getvalue())["total"]["n"] == 7)
ok("file is byte-identical after the run", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)

rr2, n2 = R.load(os.path.join(d, "nope.db"))
ok("missing file is a note", rr2 == [] and n2 and "cannot open" in n2)
empty = os.path.join(d, "e.db"); sqlite3.connect(empty).close()
rr3, n3 = R.load(empty)
ok("missing table is a note", rr3 == [] and n3 and "no sell_decline" in n3)
ok("--days keeps only the newest", len(R.load(db, 1)[0]) == 7 and len(R.load(db, 0)[0]) == 7)
ok("no row, no crash", R.build([])["total"]["right_rate"] is None and R.build([])["held_per_offered"] is None)

# engine: the hold logger swallows its own failures and a sale is unchanged
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(d, "e2.db")); E.HERE = d
E.SELL_LOG = os.path.join(d, "sells.jsonl"); E.SELL_DECLINED = os.path.join(d, "x", "y", "dec.json")
E.console_note = lambda *a, **k: None
E.leg_score = lambda l: {"state": "in", "frac": 0.25, "me": 60, "opp": 52}
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.SELLDEC["flush_gap"] = 0
E.sell_declined_flush = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    E.sell_declined_note({"ticker": T, "kind": "single", "offer": 4.0, "cost": 5.0, "chance": 0.7, "why": "no sell rule fired"})
    swallowed = True
except Exception:
    swallowed = False
ok("a failing hold write is swallowed", swallowed)
before_dec = E.sell_decline_tag({"why": "no sell rule fired"})
ok("tag is unchanged by logging", before_dec == ("no_rule", 1))
E.log_decision({"ticker": T + "9", "combo": "x", "result": "sold", "offer": 5.0, "cost": 4.0, "why": "smart", "pays": 10, "kind": "single"})
ok("a sale is still stored", len(E.store_rows("select 1 from sell_log where ticker=?", (T + "9",))) == 1)
