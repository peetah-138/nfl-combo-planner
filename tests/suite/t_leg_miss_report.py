# CHECK: group=engine
# CHECK_PORT_BASE for ad-hoc runs: 64740
# tools/leg_miss_report.py on a synthetic history file: the at-most-k-miss chance is right, leg-miss quotes are told apart from
# all-must-hit quotes (column, 2MISS or MISS text), no data degrades to "no data yet", the verdict gates on sample size and
# the fair band, the source file is untouched, no engine import, no network, no ticker or dollar sign in the output.
import os, io, json, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("M", os.path.join(REPO, "tools", "leg_miss_report.py"))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


def make(name, rows, col=None):
    p = os.path.join(TMP, name)
    c = sqlite3.connect(p)
    c.execute("create table quotes(ts real, source text, sport text, n int, legs text, stake real, pays real, fair real, "
              "kalshi real, pct real, hours real, outcome text, resolved real" + (f", {col} int" if col else "") + ")")
    for r in rows:
        c.execute("insert into quotes(ts, source, n, legs, stake, pays) values (?,?,?,?,?,?)", r[:6])
        if col:
            c.execute(f"update quotes set {col}=? where rowid=last_insert_rowid()", (r[6],))
    c.commit(); c.close()
    return p


def legs(n, p, tag="KXNBAGAME-26DEC07AAABBB-AAA"):
    return json.dumps([[f"{tag}{i}", p, p] for i in range(n)])


def rows(count, source, n, p, stake, pays):
    return [(1.8e9 + i, source, n, legs(n, p), stake, pays) for i in range(count)]


def t_math():
    ok("k=0 is all-must-hit", abs(M.at_most_k_miss([0.5, 0.5], 0) - 0.25) < 1e-9)
    ok("one miss of two legs", abs(M.at_most_k_miss([0.5, 0.5], 1) - 0.75) < 1e-9)
    ok("k at least n always pays", abs(M.at_most_k_miss([0.3, 0.2], 2) - 1.0) < 1e-9)
    ok("unequal legs", abs(M.at_most_k_miss([0.9, 0.5, 0.5], 1) - 0.7) < 1e-9, M.at_most_k_miss([0.9, 0.5, 0.5], 1))
    ok("text 2MISS", M.misses_from_text("KXMVECROSSCATEGORY-2MISS-R") == 2)
    ok("text bare miss", M.misses_from_text("x", "foo-miss-bar") == 1)
    ok("text none", M.misses_from_text("build", "KXNBAGAME-26DEC07AAABBB-AAA", None) == 0)


def t_data():
    ok("no leg-miss quotes is no data", M.run(make("a.db", rows(300, "build", 3, 0.6, 20, 100)))["verdict"] == "NO_DATA")
    p = make("b.db", rows(250, "KXMVECROSSCATEGORY-1MISS-R", 3, 0.6, 50, 100) + rows(40, "build", 3, 0.6, 50, 100))
    res = M.run(p)
    ok("only leg-miss rows counted", res["quotes"] == 250 and res["by_misses"] == {1: 250}, res)
    # 3 legs at 0.6, at most 1 miss: 0.216 + 3*0.6*0.6*0.4 = 0.648; Kalshi implied 0.5 -> gap 14.8 cents, Kalshi cheap
    ok("gap and verdict cheap", abs(res["gap_cents_mean"] - 14.8) < 0.01 and res["verdict"] == "KALSHI_CHEAP", res)
    rich = M.run(make("c.db", rows(250, "x-1MISS-y", 3, 0.5, 70, 100)))
    ok("rich when Kalshi charges above our chance", rich["verdict"] == "KALSHI_RICH" and rich["by_misses"] == {1: 250}, rich)
    fair = M.run(make("d.db", rows(250, "x-1MISS", 2, 0.5, 75, 100)))
    ok("fair inside the band", fair["verdict"] == "FAIR", fair)
    ok("small sample inconclusive", M.run(make("e.db", rows(5, "x-1MISS", 3, 0.6, 50, 100)))["verdict"] == "INCONCLUSIVE")
    col = M.run(make("f.db", rows(3, "build", 3, 0.6, 50, 100)[:0] + [(1.8e9, "build", 3, legs(3, 0.6), 50, 100, 2)], col="allowed_leg_misses"))
    ok("column marks the quote and wins over text", col["quotes"] == 1 and col["by_misses"] == {2: 1}, col)
    bad = M.run(make("g.db", [(1.8e9, "x-1MISS", 3, legs(3, 0.6), 0, 100), (1.8e9, "x-1MISS", 3, "not json", 5, 100),
                              (1.8e9, "x-1MISS", 3, legs(3, 0.6), 120, 100)]))
    ok("unusable rows skipped, not crashed", bad["verdict"] == "NO_DATA" and bad["quotes"] == 0, bad)
    c = sqlite3.connect(os.path.join(TMP, "h.db")); c.execute("create table x(a)"); c.commit(); c.close()
    ok("missing table handled", M.run(os.path.join(TMP, "h.db"))["verdict"] == "NO_DATA")
    ok("missing file handled", M.main(["--db", os.path.join(TMP, "nope.db")]) == 2)


def t_render():
    p = make("r.db", rows(250, "KXMVECROSSCATEGORY-1MISS-R", 3, 0.6, 50, 100))
    before = hashlib.sha256(open(p, "rb").read()).hexdigest()
    txt = M.render(M.run(p))
    ok("result lines", "RESULT leg_miss_counts: quotes=250 1miss=250" in txt and "RESULT leg_miss_verdict: KALSHI_CHEAP" in txt, txt)
    ok("no ticker, game or dollar sign", "KXMVE" not in txt and "KXNBA" not in txt and "$" not in txt)
    ok("source untouched", hashlib.sha256(open(p, "rb").read()).hexdigest() == before)
    nd = M.render(M.run(make("n.db", rows(10, "build", 3, 0.6, 50, 100))))
    ok("no data yet wording", "no data yet" in nd and "RESULT leg_miss_counts: quotes=0" in nd and "RESULT leg_miss_verdict: NO_DATA" in nd, nd)


def t_static():
    src = open(os.path.join(REPO, "tools", "leg_miss_report.py")).read()
    ok("no engine import", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src)
    ok("no network", all(w not in src for w in ("urllib", "requests", "http.client", "socket")))
    ok("no writes to the db", "insert into" not in src.lower() and "update " not in src.lower().replace("# update", ""))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = M.main(["--db", make("m.db", rows(3, "build", 3, 0.6, 50, 100))])
    ok("main runs", rc == 0 and "RESULT leg_miss_verdict" in buf.getvalue())


for n, f in (("math", t_math), ("data", t_data), ("render", t_render), ("static", t_static)):
    section(n, f)
