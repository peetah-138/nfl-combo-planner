# CHECK: group=engine
# tools/loss_cut_acted_final_report.py: read-only counts of acted=1 loss-cut rows with no later sale, split by the combo's final
# result. Exact counts on a fixture, file untouched, missing table/column handled, no dollar amounts or tickers printed.
import os, io, hashlib, sqlite3, tempfile, contextlib, importlib.util
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "loss_cut_acted_final_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)

d = tempfile.mkdtemp()
db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table loss_cut_state(id integer primary key, ts real, ticker text, acted integer, out integer)")
con.execute("create table sell_log(ts real, ticker text, result text)")
for r in [(100, "TA", 1, 1), (100, "TB", 1, 0), (100, "TC", 1, None), (100, "TD", 1, -1), (100, "TE", 1, 1),
          (100, "TF", 0, 1), (100, "TG", 1, 1)]:
    con.execute("insert into loss_cut_state(ts,ticker,acted,out) values(?,?,?,?)", r)
con.execute("insert into sell_log values(150,'TE','sold')")      # later sale: excluded
con.execute("insert into sell_log values(50,'TG','sold')")       # sale BEFORE the row: still no later sale
con.execute("insert into sell_log values(150,'TA','failed')")    # not a sale
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()

c, notes = R.load(db)
ok("counts exact", c == {"acted_no_sale": 5, "won": 2, "lost": 1, "unknown": 2}, c)
ok("no notes", notes == [])
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db])
out = buf.getvalue()
ok("exit 0 and RESULT line", rc == 0 and "RESULT acted_no_sale=5 won=2 lost=1 unknown=2" in out, out)
ok("no tickers or dollars printed", not any(t in out for t in ("TA", "TB", "TG", "$")))
ok("file untouched", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)

# missing table
e = os.path.join(d, "e.db"); sqlite3.connect(e).close()
c, notes = R.load(e)
ok("missing table counts zero", c["acted_no_sale"] == 0 and notes)
# missing out column and missing sell_log
m = os.path.join(d, "m.db"); k = sqlite3.connect(m)
k.execute("create table loss_cut_state(ts real, ticker text, acted integer)"); k.execute("insert into loss_cut_state values(1,'X',1)")
k.commit(); k.close()
c, notes = R.load(m)
ok("missing out/sell_log: unknown, no crash", c == {"acted_no_sale": 1, "won": 0, "lost": 0, "unknown": 1} and len(notes) == 2, (c, notes))
ok("missing file: exit 1, no crash", R.main(["--db", os.path.join(d, "nope", "x.db")]) == 1)
