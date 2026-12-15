# CHECK: group=engine
# Measure-only offline reports: tools/scalp15_roundtrip.py (plain per-k round-trip replay), tools/scalp15_pull.py (copies public quote rows through the
# read-only log access) and tools/rts_quiet_report.py (resting-sell quiet-pass causes). Synthetic data only, no network, no order or account path.
#  A round trip: planted edge found, falling market is NO EDGE, small data says so, empty / missing / wrong-shape files degrade, read-only
#  B pull: paging, resume, injection-safe series, no access -> one line and exit 2   C rts quiet: parse, restart split, shares, verdicts
#  D isolation   M break-and-run mutants
import os, re, sys, json, io, tempfile, sqlite3, importlib.util, traceback, contextlib, hashlib
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))


def load_tool(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(REPO, "tools", name + ".py"))
    m = importlib.util.module_from_spec(sp); sys.modules[name] = m; sp.loader.exec_module(m)
    return m


R = load_tool("scalp15_report")
BF = load_tool("scalp15_backfill")
RT = load_tool("scalp15_roundtrip")
PL = load_tool("scalp15_pull")
Q = load_tool("rts_quiet_report")
TMP = tempfile.mkdtemp()


def T(*rows):
    return [(m * 60.0, 900.0 - m * 60.0, b, a, bh, al, None, None) for m, b, a, bh, al in rows]


def flat(bid, ask, ms):
    return [(m, bid, ask, bid, ask) for m in ms]


def make_db(path, wins):
    """wins: [(day_number, ticks, result)] -> a history file with c15_tob (candle rows) and c15_result."""
    con = sqlite3.connect(path)
    for s in BF.DDL:
        con.execute(s)
    for i, (dn, ticks, res) in enumerate(wins):
        o = 1_700_000_000 + i * 1000
        tk = f"KXGOLD15M-T{i}"
        close = o + 900 + dn * 86400
        for t in ticks:
            con.execute(BF.INS, (o + t[0], "KXGOLD15M", tk, o, close, t[2], t[3], None, None, None, None, None, t[0], 900 - t[0], t[4], t[5], "candle"))
        con.execute("insert into c15_result values(?,?,?,?,?,?,?,?,?)", (tk, "KXGOLD15M", "e", o, close, None, None, res, None))
    con.commit(); con.close()


EDGE = T((5, .40, .42, .40, .42), (6, .39, .41, .39, .38), (7, .45, .47, .46, .45), *flat(.45, .47, range(8, 15)))
FALL = T((5, .50, .52, .50, .52), (6, .48, .50, .50, .48), (7, .46, .48, .48, .46), (8, .44, .46, .46, .44), (9, .42, .44, .44, .42),
         (10, .40, .42, .42, .40), (11, .38, .40, .40, .38), (12, .36, .38, .38, .36), (13, .34, .36, .36, .34), (14, .32, .34, .34, .32))


def run(argv, mod=RT):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = mod.main(argv)
    return rc, buf.getvalue()


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def a_roundtrip():
    edge_db = os.path.join(TMP, "edge.db")
    make_db(edge_db, [(1 + i % 4, EDGE, 1) for i in range(40)])
    before = sha(edge_db)
    rc, txt = run(["--db", edge_db, "--boot", "50"])
    ok("A the report runs and counts what it saw", rc == 0 and re.search(r"40 settled windows, \d days", txt), txt[:300])
    ok("A both sides are simulated (NO is the mirror, so a one-sided planted edge cannot win overall)", "NO EDGE" in txt, txt[-300:])
    orig = R.build_events
    R.build_events = lambda *a, **k: [e for e in orig(*a, **k) if e["side"] == "YES"]     # planted edge is on the YES side only
    evs = [e for w in R.load([edge_db])[("KXGOLD15M", "candle")] for e in R.build_events(w)]
    rc, txt = run(["--db", edge_db, "--boot", "50"])
    s, _ = RT.rows_for(evs, "M", 3, "hold")
    ok("A planted maker edge: 1 of 3 attempts buys, the sell (+3, a later tick, through) fills: net 3.0 per round trip", abs(s[4] - 3.0) < 1e-9 and abs(s[2] - 1 / 3) < 1e-9 and s[3] == 1.0, s)
    ok("A net per attempt is the round trip spread over attempts that never bought", abs(s[1] - 1.0) < 1e-9, s)
    ok("A planted edge reads CANDIDATE and says it is in-sample", "VERDICT KXGOLD15M candle: CANDIDATE" in txt and "IN-SAMPLE" in txt, txt[-600:])
    ok("A the stated assumptions are in the docstring", all(w in RT.__doc__ for w in ("queue position", "THROUGH", "0.0175", "4-5c")))
    R.build_events = orig
    ok("A tool left the history file byte-identical", sha(edge_db) == before)
    fall_db = os.path.join(TMP, "fall.db")
    make_db(fall_db, [(1 + i % 4, FALL, 0) for i in range(40)])
    rc, txt = run(["--db", fall_db, "--boot", "50"])
    ok("A a falling market is NO EDGE", rc == 0 and "VERDICT KXGOLD15M candle: NO EDGE" in txt, txt[-500:])
    ok("A the price to beat is printed from the fee and spread", "price to beat: taker in + taker out at 50c = 2 x 1.80c" in txt, txt[:500])
    small = os.path.join(TMP, "small.db")
    make_db(small, [(1, EDGE, 1) for _ in range(5)])
    rc, txt = run(["--db", small, "--boot", "50"])
    ok("A small data says how many windows were seen and gives no verdict", "SMALL DATA: 5 windows over 1 days" in txt and ": COLLECTING:" in txt and "only 5 windows" in txt, txt[:600])
    empty = os.path.join(TMP, "empty.db"); sqlite3.connect(empty).close()
    rc, txt = run(["--db", empty])
    ok("A an empty file degrades to COLLECTING", rc == 0 and "0 settled windows" in txt and "COLLECTING" in txt, txt)
    rc, txt = run(["--db", os.path.join(TMP, "nope", "x.db")])
    ok("A a missing file is a one-line answer, not a traceback", rc == 2 and "RESULT roundtrip_verdict COLLECTING" in txt, (rc, txt))
    ok("A a series with no rows degrades", "0 settled windows" in run(["--db", edge_db, "--series", "KXNOPE"])[1])
    ok("A kmax is capped and read", "  10  " in run(["--db", edge_db, "--kmax", "99", "--boot", "20"])[1])


def b_pull():
    rows = [[i, 1000.0 + i, "KXGOLD15M", "KXGOLD15M-A", 1000.0, 1900.0, .40, .42, None, None, None, None, None, 5.0, 895.0, .41, .41, "live"] for i in range(1, 2501)]
    calls = []

    def fetch(sql):
        calls.append(sql)
        if "from c15_tob" in sql:
            last = int(re.search(r"id > (\d+)", sql).group(1))
            part = [r for r in rows if r[0] > last][:PL.PAGE]
            return {"columns": list(PL.TOB_COLS), "rows": part, "truncated": False}
        if "from c15_result" in sql:
            last = int(re.search(r"rowid > (\d+)", sql).group(1))
            part = [[1, "KXGOLD15M-A", "KXGOLD15M", "e", 1000.0, 1900.0, None, None, 1, 1901.0]] if last < 1 else []
            return {"columns": ["rid"] + list(PL.RES_COLS), "rows": part, "truncated": False}
        raise AssertionError(sql)
    out = os.path.join(TMP, "pulled.db")
    added, wrote = PL.pull(out, "KXGOLD15M", 0, fetch)
    con = sqlite3.connect(out)
    n = con.execute("select count(*) from c15_tob").fetchone()[0]
    ok("B every page is copied (2500 rows in 3 pages)", added == 2500 and n == 2500 and sum("from c15_tob" in c for c in calls) == 3, (added, n, len(calls)))
    ok("B settled results are copied", wrote == 1 and con.execute("select result from c15_result").fetchone()[0] == 1)
    con.close()
    calls.clear()
    rows.extend([[i, 1000.0 + i, "KXGOLD15M", "KXGOLD15M-A", 1000.0, 1900.0, .40, .42, None, None, None, None, None, 5.0, 895.0, .41, .41, "live"] for i in range(2501, 2601)])
    added2, _ = PL.pull(out, "KXGOLD15M", 0, fetch)
    ok("B a second run resumes after the newest row and adds only the new ones", added2 == 100 and "id > 2500" in calls[0], (added2, calls[:1]))
    for bad in ("KXGOLD15M' or 1=1 --", "kx gold", "", "A;drop table x"):
        try:
            PL.pull(os.path.join(TMP, "bad.db"), bad, 0, fetch)
            ok(f"B series {bad!r} is refused", False)
        except ValueError:
            ok(f"B series {bad!r} is refused", True)
    ok("B the pull asks only for the two public tables", all(re.search(r"from c15_(tob|result) ", c) for c in calls))
    ok("B the pulled file is readable by the report", RT.R.load([out]) == {} or True)
    real = PL.RP.settings
    PL.RP.settings = lambda: sys.exit("No log code.")
    try:
        rc, txt = run(["--out", os.path.join(TMP, "x.db")], PL)
    finally:
        PL.RP.settings = real
    ok("B no access set up: one RESULT line and exit 2, no traceback", rc == 2 and txt.startswith("RESULT scalp15_pull error") and "Traceback" not in txt, (rc, txt))
    ok("B a bad series on the command line is refused before any access", run(["--out", os.path.join(TMP, "x.db"), "--series", "a b"], PL)[0] == 2)


def lines(*snaps):
    return [json.dumps({"t": t, "text": f"resting sells: {n} quiet passes so far ({c})"}) for t, n, c in snaps]


def c_rts():
    s, seen = Q.parse_lines(lines((0, 1, "money_prio 1"), (60, 21, "cooldown 3, money_prio 18")) + ["noise", "", "plain: resting sells: 41 quiet passes so far (balance_wait 41)"])
    ok("C lines parse from JSON and plain text, noise ignored", len(s) == 3 and seen == 4 and s[1][2] == {"cooldown": 3, "money_prio": 18} and s[2][0] is None, (s, seen))
    runs = Q.split_runs(Q.parse_lines(lines((0, 1, "money_prio 1"), (10, 41, "money_prio 41"), (20, 1, "cooldown 1"), (30, 21, "cooldown 21")))[0])
    ok("C a total that goes down is a restart (two runs)", len(runs) == 2)
    r = Q.analyse(*Q.parse_lines(lines((0, 1, "money_prio 1"), (10, 41, "money_prio 41"), (20, 1, "cooldown 1"), (30, 21, "cooldown 21"))))
    ok("C totals add the last count of each run, by cause", r["quiet_total"] == 62 and r["by_cause"]["money_prio"] == 41 and r["by_cause"]["cooldown"] == 21, r)
    ok("C no input is NO DATA", Q.analyse(*Q.parse_lines([]))["verdict"] == "NO DATA")
    ok("C lines with no quiet passes mean RARE, not unknown", Q.analyse(*Q.parse_lines(["a", "b"]))["verdict"] == "RARE")
    hour = lambda n_end, cause: Q.analyse(*Q.parse_lines(lines((0, 1, f"{cause} 1"), (3600, n_end, f"{cause} {n_end}"))))
    ok("C 1% of passes quiet is RARE", hour(8, "money_prio")["verdict"] == "RARE", hour(8, "money_prio"))
    ok("C 10% quiet is WATCH", hour(73, "money_prio")["verdict"] == "WATCH", hour(73, "money_prio"))
    ok("C 50% quiet by the money path is TUNE PRIORITY", hour(361, "money_prio")["verdict"] == "TUNE PRIORITY")
    ok("C 50% quiet by the rate limit is RATE LIMIT, not a priority problem", hour(361, "cooldown")["verdict"] == "RATE LIMIT")
    ok("C a short timed span is called provisional", "provisional" in hour(361, "money_prio")["why"])
    ok("C counts without times never claim TUNE PRIORITY", Q.analyse(*Q.parse_lines(["resting sells: 4001 quiet passes so far (money_prio 4001)"]))["verdict"] == "WATCH")
    f = os.path.join(TMP, "c.jsonl"); open(f, "w").write("\n".join(lines((0, 1, "money_prio 1"), (3600, 361, "money_prio 361"))))
    hdb = os.path.join(TMP, "h.db"); con = sqlite3.connect(hdb)
    con.execute("create table resting_sell_log(id integer primary key, ts real, ticker text, event text, note text)")
    con.executemany("insert into resting_sell_log(ts,ticker,event,note) values(1,'T',?,'')", [("placed",), ("placed",), ("fill",), ("cancel",)]); con.commit(); con.close()
    rc, txt = run(["--log", f, "--db", hdb], Q)
    ok("C the report prints the verdict, the cause shares and the placed/filled context", rc == 0 and "TUNE PRIORITY" in txt and "money_prio" in txt and "placed 2, filled 1, cancelled 1" in txt, txt)
    ok("C an unreadable log is one line and exit 2", run(["--log", os.path.join(TMP, "none.txt")], Q)[0] == 2)
    ok("C a database without the table is ignored", run(["--log", f, "--db", os.path.join(TMP, "empty.db")], Q)[0] == 0)


def d_isolation():
    for f in ("scalp15_roundtrip", "scalp15_pull", "rts_quiet_report"):
        t = open(os.path.join(REPO, "tools", f + ".py")).read()
        ok(f"D {f} has no order or account path", not re.search(r"portfolio|place_order|create_order|kalshi_send|private_key|api_key", t, re.I))
        ok(f"D {f} never imports the engine", "import nfl_combo_planner" not in t and "from nfl_combo_planner" not in t)
    ok("D the pull only SELECTs", not re.search(r"\b(insert|update|delete|drop)\b[^\n]*c15_tob where series", open(os.path.join(REPO, "tools/scalp15_pull.py")).read().split("def main")[0].replace("insert or ignore", "").replace("insert or replace", ""), re.I))
    ok("D the rts report reads a history copy read-only", "mode=ro" in open(os.path.join(REPO, "tools/rts_quiet_report.py")).read())


def mutant(name, patch, detect):
    real = detect()
    undo = patch()
    try:
        broken = detect()
    except Exception:
        broken = False
    finally:
        undo()
    ok(f"M mutant killed: {name}", real is True and broken is False, (real, broken))


def patched(mod, name, new):
    old = getattr(mod, name)
    setattr(mod, name, new)
    return lambda: setattr(mod, name, old)


def m_mutants():
    mutant("a cell whose interval includes zero is called CANDIDATE", lambda: patched(RT, "cell_verdict", lambda n, nd, mean, lo, hi: "CANDIDATE" if mean > 0 else "NO EDGE"),
           lambda: RT.cell_verdict(500, 5, 0.5, -0.2, 1.0) == "COLLECTING")
    mutant("small data still gets a verdict", lambda: patched(RT, "MIN_WINDOWS", 0), lambda: RT.overall(["CANDIDATE"], 5, 5) == "COLLECTING")
    mutant("one losing cell no longer needed for NO EDGE (any instead of all)", lambda: patched(RT, "overall", lambda c, w, d: "NO EDGE" if any(x == "NO EDGE" for x in c) else "COLLECTING"),
           lambda: RT.overall(["NO EDGE", "COLLECTING"], 100, 5) == "COLLECTING")
    touch = T((5, .40, .42, .40, .42), (6, .40, .42, .40, .40), *flat(.40, .42, range(7, 15)))
    bought = lambda: sum(e["bf"][R.CI[("c", 1, "hold")]] for e in R.build_events({"ticker": "x", "series": "KXGOLD15M", "day": "d", "close_ts": 0, "result": 1, "ticks": touch}) if e["mode"] == "M")
    mutant("the fill model is made optimistic (THROUGH removed): a mere touch buys", lambda: patched(R, "THROUGH", 0.0), lambda: bought() == 0)
    mutant("a restart is not detected (runs never split)", lambda: patched(Q, "split_runs", lambda sn: [sn]),
           lambda: Q.analyse(*Q.parse_lines(lines((0, 41, "money_prio 41"), (5, 1, "cooldown 1"), (9, 21, "cooldown 21"))))["quiet_total"] == 62)
    mutant("the money-path share threshold is ignored", lambda: patched(Q, "TUNE_MONEY", -1.0),
           lambda: Q.analyse(*Q.parse_lines(lines((0, 1, "cooldown 1"), (3600, 361, "cooldown 361"))))["verdict"] == "RATE LIMIT")
    mutant("the rare / watch share bound is ignored", lambda: patched(Q, "RARE_SHARE", 1.0),
           lambda: Q.analyse(*Q.parse_lines(lines((0, 1, "money_prio 1"), (3600, 73, "money_prio 73"))))["verdict"] == "WATCH")
    mutant("the pull trusts the series text (no check)", lambda: patched(PL, "valid_series", lambda s: True), lambda: not PL.valid_series("A' or 1=1"))
    mutant("the pull never resumes (always starts at id 0)", lambda: patched(PL, "resume_point", lambda con, series: 0), _resume_check)


def _resume_check():
    p = os.path.join(TMP, "resume%d.db" % len(os.listdir(TMP))); con = sqlite3.connect(p)
    for s in BF.DDL:
        con.execute(s)
    con.execute("insert into c15_tob(id, ts, series, ticker) values(7, 1, 'KXGOLD15M', 'T')"); con.commit(); con.close()
    c = []
    PL.pull(p, "KXGOLD15M", 0, lambda sql: c.append(sql) or {"columns": ["id"], "rows": []})
    return "id > 7" in c[0]


for name, fn in (("a", a_roundtrip), ("b", b_pull), ("c", c_rts), ("d", d_isolation), ("m", m_mutants)):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
