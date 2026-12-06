# CHECK: group=engine
# CHECK_PORT_BASE for ad-hoc runs: 64720
# tools/ladder_arb_report.py on a synthetic history file: a crossed strike ladder is found net of fees, an ordered ladder
# is not, the verdict gates on sample size, streaks are counted, the source file is untouched, no engine import, no network,
# counts and cents only in the output.
import os, io, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("L", os.path.join(REPO, "tools", "ladder_arb_report.py"))
L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
T0 = 1_796_000_000.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


def make(name, rows):
    p = os.path.join(TMP, name)
    c = sqlite3.connect(p)
    c.execute("create table price_path(ts real, ticker text, bid real, ask real, mid real, depth real, score text)")
    c.executemany("insert into price_path(ts, ticker, bid, ask) values (?,?,?,?)", rows)
    c.commit(); c.close()
    return p


def ladder(game, n_min, lo_ask, hi_bid, prefix="KXNBASPREAD"):
    rows = []
    for m in range(n_min):
        t = T0 + 60 * m
        rows.append((t, f"{prefix}-26DEC07{game}-BOS3", lo_ask - 0.02, lo_ask))
        rows.append((t + 5, f"{prefix}-26DEC07{game}-BOS6", hi_bid, hi_bid + 0.02))
    return rows


def t_net_lock():
    ok("net_lock positive when higher bid is well above lower ask", L.net_lock(0.40, 0.50, 10) > 0)
    ok("net_lock negative when ordered", L.net_lock(0.50, 0.45, 10) < 0)
    ok("fees are subtracted", L.net_lock(0.50, 0.51, 10) < 0, L.net_lock(0.50, 0.51, 10))
    ok("parse spread", L.parse("KXNBASPREAD-26NOV19BOSNYK-BOS5") == (("KXNBASPREAD", "26NOV19BOSNYK", "BOS"), 5))
    ok("parse total", L.parse("KXEPLTOTAL-26NOV27ARSCHE-2") == (("KXEPLTOTAL", "26NOV27ARSCHE", ""), 2))
    ok("parse other is None", L.parse("KXNBAGAME-26NOV19BOSNYK-BOS") is None)


def t_report():
    rows = ladder("AAABBB", 5, 0.40, 0.50)                      # crossed: 10 cents gross
    rows += ladder("CCCDDD", 300, 0.60, 0.50)                   # ordered, many pairs
    p = make("a.db", rows)
    before = hashlib.sha256(open(p, "rb").read()).hexdigest()
    res = L.run(p)
    ok("pairs compared counted", res["pairs_compared"] == 305, res["pairs_compared"])
    ok("locks found only on the crossed ladder", res["locks_seen"] == 5 and res["distinct_pair_games"] == 1, res)
    ok("streak length", res["longest_run_mins"] == 5, res["longest_run_mins"])
    ok("net cents positive and under gross", 0 < res["net_cents_median"] < 10, res["net_cents_median"])
    ok("verdict locks seen", res["verdict"] == "LOCKS_SEEN", res["verdict"])
    ok("source untouched", hashlib.sha256(open(p, "rb").read()).hexdigest() == before)
    txt = L.render(res)
    ok("result lines", "RESULT ladder_counts:" in txt and "RESULT ladder_verdict: LOCKS_SEEN" in txt)
    ok("no ticker or game in output", "AAABBB" not in txt and "KXNBA" not in txt and "$" not in txt)


def t_gates():
    ok("small sample inconclusive", L.run(make("b.db", ladder("EEEFFF", 5, 0.40, 0.50)))["verdict"] == "INCONCLUSIVE")
    res = L.run(make("c.db", ladder("GGGHHH", 300, 0.60, 0.50)))
    ok("none seen on ordered ladder", res["verdict"] == "NONE_SEEN" and res["locks_seen"] == 0, res)
    far = [(T0, "KXNBASPREAD-26DEC07IIIJJJ-BOS3", 0.38, 0.40), (T0 + 35, "KXNBASPREAD-26DEC07IIIJJJ-BOS6", 0.5, 0.52)]
    ok("rows too far apart not paired", L.run(make("d.db", far), pair_secs=10)["pairs_compared"] == 0)
    ok("rows close enough paired", L.run(make("d2.db", far), pair_secs=90)["pairs_compared"] == 1)
    ok("missing table handled", L.run(make_empty())["verdict"] == "INCONCLUSIVE")
    ok("missing file handled", L.main(["--db", os.path.join(TMP, "nope.db")]) == 2)


def make_empty():
    p = os.path.join(TMP, "e.db")
    c = sqlite3.connect(p); c.execute("create table x(a)"); c.commit(); c.close()
    return p


def t_static():
    src = open(os.path.join(REPO, "tools", "ladder_arb_report.py")).read()
    ok("no engine import", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src)
    ok("no network", all(w not in src for w in ("urllib", "requests", "http.client", "socket")))
    ok("no writes to the db", "insert into" not in src.lower() and "update " not in src.lower().replace("# update", ""))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = L.main(["--db", make("m.db", ladder("KKKLLL", 3, 0.40, 0.50))])
    ok("main runs", rc == 0 and "RESULT ladder_verdict" in buf.getvalue())


for n, f in (("net_lock", t_net_lock), ("report", t_report), ("gates", t_gates), ("static", t_static)):
    section(n, f)
