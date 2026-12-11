# CHECK: group=engine
# tools/resting_sell_report.py: read-only counts and ratios from resting_sell_log / resting_sell_probe, no amounts; file untouched; missing file handled.
import os, io, json, hashlib, sqlite3, tempfile, contextlib, importlib.util
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "resting_sell_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
d = tempfile.mkdtemp(); db = os.path.join(d, "h.db")
con = sqlite3.connect(db)
con.execute("create table resting_sell_log(id integer primary key, ts real, ticker text, event text, coid text, order_id text, n real, price real, note text)")
con.execute("create table resting_sell_probe(id integer primary key, ts real, ticker text, step text, ok integer, status integer, code text, message text, order_id text, fill real, remaining real, note text)")
for ev, note in (("placed", ""), ("placed", ""), ("placed", ""), ("fill", ""), ("canceled", "Pause is on"), ("canceled", "Pause is on"), ("orphan", ""), ("check", "x")):
    con.execute("insert into resting_sell_log(ts, ticker, event, note, price) values(1000,'T',?,?,0.55)", (ev, note))
con.execute("insert into resting_sell_probe(ts, ticker, step, ok, status, code, message) values(1000,'KXMVE','place',0,400,'invalid_order','not allowed')")
con.commit(); con.close()
before = hashlib.sha256(open(db, "rb").read()).hexdigest()
c2 = sqlite3.connect("file:%s?mode=ro" % db, uri=True); c2.row_factory = sqlite3.Row
rep = R.build(c2)
ok("counts", rep["placed"] == 3 and rep["filled"] == 1 and abs(rep["fill_ratio"] - 1 / 3) < 1e-9 and rep["orphans"] == 1 and rep["unclear"] == 1)
ok("cancel reasons", rep["cancel_reasons"] == {"Pause is on": 2})
ok("probe verdict records Kalshi's answer", rep["probe"]["verdict"] == "refused" and rep["probe"]["steps"][0]["code"] == "invalid_order")
ok("no amount leaks", "0.55" not in json.dumps(rep) and "price" not in json.dumps(rep))
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rc = R.main(["--db", db])
ok("text report runs", rc == 0 and "placed 3, filled 1" in buf.getvalue())
ok("file untouched", hashlib.sha256(open(db, "rb").read()).hexdigest() == before)
with contextlib.redirect_stdout(io.StringIO()):
    ok("missing file handled", R.main(["--db", os.path.join(d, "none.db")]) in (0, 2))
