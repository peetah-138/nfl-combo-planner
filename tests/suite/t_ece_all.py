# CHECK: group=engine
# ECE sheet (MEASURE ONLY): tools/ece_all.py prints one ECE line per probability model on a frozen holdout.
#  A  ece(): perfect calibration is 0, a constant 0.9 forecast on a 50% outcome is 0.4, empty input is None, bad rows are dropped
#  B  the holdout is a stable hash of the id: same answer twice, about 30 of 100, ids with no text are never holdout
#  C  measure() on a synthetic db: closes and chooser_shadow score; missing tables are SKIPPED; thin n is COLLECTING; void and unsettled are left out
#  D  the db is opened read-only and a missing file is reported, not raised
#  E  the source writes nothing and imports no engine
import os, io, contextlib, importlib.util, tempfile, sqlite3, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
SRC = os.path.join(REPO, "tools", "ece_all.py")
spec = importlib.util.spec_from_file_location("EA", SRC); EA = importlib.util.module_from_spec(spec); spec.loader.exec_module(EA)


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def A():
    m = EA.ece([(0.0, 0)] * 5 + [(1.0, 1)] * 5)
    ok("A1 perfect forecasts give 0", m["ece"] == 0 and m["brier"] == 0 and m["n"] == 10, m)
    m = EA.ece([(0.9, 1), (0.9, 0)] * 10)
    ok("A2 a 0.9 forecast that is right half the time is off by 0.4", abs(m["ece"] - 0.4) < 1e-9 and abs(m["base"] - 0.5) < 1e-9, m)
    ok("A3 empty is None", EA.ece([]) is None)
    m = EA.ece([(None, 1), (1.5, 1), (0.5, 2), (0.5, 1)])
    ok("A4 bad rows are dropped", m["n"] == 1, m)
    m = EA.ece([(1.0, 1)])
    ok("A5 p=1.0 lands in the last bin", m["ece"] == 0 and m["n"] == 1)


def B():
    ids = ["T-%d" % i for i in range(400)]
    h = [EA.in_holdout(i) for i in ids]
    ok("B1 stable", h == [EA.in_holdout(i) for i in ids])
    ok("B2 about 30 percent", 90 <= sum(h) <= 150, sum(h))
    ok("B3 no id is never holdout", not EA.in_holdout("") and not EA.in_holdout(None) and not EA.in_holdout("  "))
    ok("B4 same rule as the chooser report", EA.SALT == "chooser-fixed-holdout-v1" and EA.HOLDOUT_PCT == 30)


def mkdb():
    p = os.path.join(tempfile.mkdtemp(), "h.db")
    c = sqlite3.connect(p)
    c.execute("create table closes(ticker text primary key, sport text, event text, fair real, price real, kick real, ts real, outcome text)")
    c.execute("create table chooser_shadow(id integer primary key, ts real, ticker text, q real, out integer, scored integer)")
    ho = [t for t in ("K-%d" % i for i in range(2000)) if EA.in_holdout(t)][:60]
    cold = [t for t in ("K-%d" % i for i in range(2000)) if not EA.in_holdout(t)][:20]
    for i, t in enumerate(ho):
        c.execute("insert into closes values(?,?,?,?,?,?,?,?)", (t, "s", "e", 0.5, 0.5, 0, 0, "yes" if i % 2 else "no"))
    for t in cold:
        c.execute("insert into closes values(?,?,?,?,?,?,?,?)", (t, "s", "e", 0.99, 0.5, 0, 0, "no"))
    c.execute("insert into closes values('VOID','s','e',0.5,0.5,0,0,'void')")
    for i, t in enumerate(ho[:3]):
        c.execute("insert into chooser_shadow values(?,?,?,?,?,?)", (i, 0, t, 0.6, 1, 1))
    c.execute("insert into chooser_shadow values(9,0,?,0.6,1,0)", (ho[0],))
    c.commit(); c.close()
    return p


def C():
    p = mkdb()
    conn = EA.connect(p)
    rows = {r["model"]: r for r in EA.measure(conn)}
    conn.close()
    r = rows["closes.fair"]
    ok("C1 closes scored on the holdout only", r["status"] == "OK" and r["n"] == 60 and abs(r["ece"]) < 1e-9, r)
    r = rows["chooser_shadow.q"]
    ok("C2 thin chooser rows are COLLECTING and the unscored row is left out", r["status"] == "COLLECTING" and r["n"] == 3, r)
    ok("C3 a missing table is SKIPPED", rows["wp_shadow.wp"]["status"] == "SKIPPED" and rows["mkt_fair.p"]["status"] == "SKIPPED")
    out = EA.render(list(rows.values()))
    ok("C4 one RESULT line per model plus the summary", out.count("RESULT ece model=") == len(EA.MODELS) and "RESULT ece_all models=%d scored=1" % len(EA.MODELS) in out, out[-200:])


def D():
    p = mkdb()
    conn = EA.connect(p)
    try:
        conn.execute("insert into closes values('X','s','e',0.5,0.5,0,0,'yes')")
        wrote = True
    except sqlite3.Error:
        wrote = False
    conn.close()
    ok("D1 the connection is read-only", not wrote)
    with contextlib.redirect_stdout(io.StringIO()):
        rc_missing = EA.main(["--db", os.path.join(tempfile.mkdtemp(), "nope.db")])
        rc_real = EA.main(["--db", p])
    ok("D2 a missing db exits 2 without raising", rc_missing == 2)
    ok("D3 a real db exits 0", rc_real == 0)


def E_():
    s = open(SRC, encoding="utf-8").read()
    ok("E1 no insert/update/delete, no engine import, no network", not any(t in s.lower() for t in ("insert into", "update ", "delete from", "nfl_combo_planner", "urllib", "requests")))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_)):
    section(n, f)
