# CHECK: group=engine
# tools/slate_report.py (read-only report on the weekly football slate plan, measure only) on a canned log: the per-cluster net,
# the oldest-70% / newest-30% gate (PROVE / KILL / INCONCLUSIVE / COLLECTING), the stricter full-slate bar, coverage text,
# percent-only output (no dollar sign), the read-only open, a missing table, and mutants of each rule that must be caught.
import os, io, json, hashlib, sqlite3, tempfile, importlib.util, traceback, contextlib
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "slate_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
COLS = ("wk", "league", "key", "ts", "game", "games", "bet_type", "n_legs", "planned", "skip_reason", "rank_price", "rank_cal",
        "cluster", "slot", "bought", "chance", "cost", "ret", "kick", "tickers", "exp_n", "slot_n", "won", "label")
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def row(i, lg="nfl", t="single", won=1, cost=0.5, planned=1, chance=0.5, wk=None, n_legs=1, skip=None):
    r = {c: None for c in COLS}
    r.update(wk=wk or "w%03d" % i, league=lg, key="%s:%d" % (t, i), ts=1.0, game="GAME-%s-%d" % (lg, i), games="GAME-%s-%d" % (lg, i),
            bet_type=t, n_legs=n_legs, planned=planned, skip_reason=skip, rank_price=1, rank_cal=1, cluster="c%d" % i, bought=0,
            chance=chance, cost=cost, ret=(1 / cost if cost else 0), kick=1000.0 + i, won=won)
    return r


def mkdb(rows, panel=()):
    p = os.path.join(TMP, "h%d.db" % len(os.listdir(TMP)))
    c = sqlite3.connect(p)
    c.execute("create table slate_plan(%s)" % ",".join(COLS))
    c.executemany("insert into slate_plan values(%s)" % ",".join("?" * len(COLS)), [tuple(r[k] for k in COLS) for r in rows])
    c.execute("create table panel(day text, mode text, ts real, status text, body text)")
    for i, b in enumerate(panel):
        c.execute("insert into panel values(?,?,?,?,?)", ("d%d" % i, "real", 1.0, "ok", json.dumps(b)))
    c.commit(); c.close()
    return p


def run(p, *a):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--boot", "300", *a])
    return rc, buf.getvalue()


def net(n, win=1, **kw):
    return R.net_of(row(1, won=win, cost=0.5, **kw))


def A():
    ok("A win pays the odds per 1 staked", abs(net(1, 1) - 1.0) < 1e-9)
    ok("A loss is minus 1", net(1, 0) == -1.0)
    ok("A unsettled gives nothing", R.net_of(row(1, won=None)) is None)
    ok("A a bad cost gives nothing", R.net_of(dict(row(1), cost=0)) is None and R.net_of(dict(row(1), cost=1.5)) is None)
    g = lambda vals: R.gate([(i, [v]) for i, v in enumerate(vals)], 300)
    ok("A under 40 clusters is COLLECTING", g([1.0] * 39)["verdict"] == "COLLECTING")
    ok("A 40 clusters all winning is PROVE", g([1.0] * 40)["verdict"] == "PROVE")
    ok("A 40 clusters all losing is KILL", g([-1.0] * 40)["verdict"] == "KILL")
    ok("A mixed is INCONCLUSIVE", g([1.0, -1.0] * 20)["verdict"] == "INCONCLUSIVE")
    ok("A good old part but a bad newest 30% is not PROVE", g([1.0] * 28 + [-1.0] * 12)["verdict"] != "PROVE")
    ok("A nothing at all stays closed", R.gate([])["verdict"] == "COLLECTING")


def B():
    rows = [row(i) for i in range(45)] + [row(100 + i, lg="ncaaf", won=0) for i in range(45)]
    rows += [row(200, planned=0, skip="skip: no edge", won=None, t="none")]
    p = mkdb(rows)
    rc, out = run(p)
    ok("B runs and exits 0", rc == 0)
    ok("B NFL proves, college football is killed", "nfl=PROVE" in out and "ncaaf=KILL" in out, out[-300:])
    ok("B a coverage line", "covered 45 of 46 games" in out, out[:600])
    ok("B a paste-able RESULT line", any(l.startswith("RESULT slate ") for l in out.splitlines()))
    ok("B per bet type lines are exploratory", "type=single" in out and "EXPLORATORY" in out)
    ok("B best mix named", "best mix so far: single" in out)
    ok("B no dollar sign anywhere", "$" not in out)
    ok("B the skip row is not scored", "settled=45" in out)


def C():
    p = mkdb([row(i) for i in range(5)])
    h = hashlib.sha1(open(p, "rb").read()).hexdigest()
    run(p)
    ok("C the log file is untouched", hashlib.sha1(open(p, "rb").read()).hexdigest() == h)
    try:
        R.connect(p).execute("insert into slate_plan(wk) values('x')")
        ok("C opened read-only", False)
    except sqlite3.Error:
        ok("C opened read-only", True)
    odd = os.path.join(TMP, "odd dir #1?"); os.makedirs(odd, exist_ok=True)       # (#173) a path with a space, '#' and '?' still opens (URI-encoded)
    op = os.path.join(odd, "h.db"); c_ = sqlite3.connect(op); c_.execute("create table slate_plan(wk text)"); c_.commit(); c_.close()
    try:
        R.connect(op).execute("select * from slate_plan").fetchall(); odd_ok = True
    except sqlite3.Error:
        odd_ok = False
    ok("C a database path with a space, # and ? opens read-only", odd_ok)
    q = os.path.join(TMP, "none.db"); sqlite3.connect(q).close()
    rc, out = run(q)
    ok("C a log with no table reports COLLECTING", rc == 0 and "COLLECTING" in out)
    rc, out = run(os.path.join(TMP, "gone", "x.db"))
    ok("C an unreadable log stays closed", rc == 1 and "PROVE" not in out)


def D():
    def full(n, hit_every, chance, cost):
        return [row(i, t="full", won=1 if i % hit_every == 0 else 0, cost=cost, chance=chance, n_legs=15) for i in range(n)]
    f = R.full_slate(full(40, 2, 0.4, 0.05), 300)
    ok("D full slate with hit rate over the model chance proves", f["gate"]["verdict"] == "PROVE", f["gate"])
    f = R.full_slate(full(40, 2, 0.9, 0.05), 300)
    ok("D hit rate under the model chance is not PROVE", f["gate"]["verdict"] == "INCONCLUSIVE", f["gate"]["verdict"])
    f = R.full_slate(full(39, 2, 0.4, 0.05), 300)
    ok("D under 40 weeks is COLLECTING", f["gate"]["verdict"] == "COLLECTING")
    ok("D full slate rows are not in the ordinary slate", R.settled(full(5, 2, 0.4, 0.05)) == [])
    rows = full(6, 2, 0.1234, 0.05) + [row(50, planned=0, skip="skip: 2 of 16 games not priced, so no full slate", won=None, t="full")]
    rc, out = run(mkdb(rows))
    ok("D report states the model chance as a percent", "model chance 12.3% to win" in out, out)
    ok("D report names the unplanned week and why", "not planned" in out and "not priced" in out)
    ok("D RESULT line carries full chance", "full_chance=12.3%" in out)
    ok("D no dollar sign", "$" not in out)


def E():
    buys = [{"league": "nfl", "kick": 1000.0 + i, "cluster": "GAME-%d" % i, "net": 0.2} for i in range(5)]
    res = R.analyse([row(i) for i in range(5)], buys, 300)
    L = res["leagues"][0]
    ok("E actual buys are compared", L["actual_rows"] == 5 and abs(L["actual"]["mean"] - 0.2) < 1e-9)
    body = {"items": [{"state": "bought", "result": "won", "stake": 10, "pl": 5, "code": "nfl", "kick": 1005.0,
                       "legs": [{"event": "SPREAD-X"}]}, {"state": "bought", "result": "lost", "stake": 0, "pl": -1, "code": "nfl", "kick": 1.0}]}
    plan, bs = R.load(mkdb([row(1)], [body]))
    ok("E real buys are read as a ratio, a zero stake is ignored", len(bs) == 1 and abs(bs[0]["net"] - 0.5) < 1e-9 and bs[0]["cluster"] == "GAME-X")
    ok("E order test needs at least 4 rows a week", R.order_test([row(1, wk="a")], "nfl") is None)
    rows = [row(i, wk="a", won=1 if i < 2 else 0) for i in range(4)]
    for i, r in enumerate(rows):
        r["rank_cal"], r["rank_price"] = i + 1, 4 - i
    o = R.order_test(rows, "nfl")
    ok("E calibrated top half beats price top half when ranked that way", o and o[1] > o[2], o)


def F():
    # mutants: each swaps one rule and the check that guards it must change its answer
    real = R.gate
    R.gate = lambda groups, boot=300, seed="x", min_clusters=0, q=0.05: real(groups, boot, seed, 0, q)
    ok("F mutant: no minimum cluster count is caught", R.gate([(1, [1.0])] * 5)["verdict"] == "PROVE"
       and real([(i, [1.0]) for i in range(5)], 300)["verdict"] == "COLLECTING")
    R.gate = real
    rn = R.net_of
    R.net_of = lambda r: (1.0 / r["cost"] - 1.0) if r.get("cost") else None
    ok("F mutant: losses scored as wins is caught", R.net_of(row(1, won=0)) != -1.0 and rn(row(1, won=0)) == -1.0)
    R.net_of = rn
    rs = R.settled
    R.settled = lambda plan, league=None, types=None: [(r, 1.0) for r in plan if r.get("league") == league]
    res = R.analyse([row(i, won=0) for i in range(45)], [], 300)
    R.settled = rs
    real_res = R.analyse([row(i, won=0) for i in range(45)], [], 300)
    ok("F mutant: a losing slate scored as winning is caught",
       res["leagues"][0]["whole"]["verdict"] == "PROVE" and real_res["leagues"][0]["whole"]["verdict"] == "KILL")
    rf = R.FULL_LOW_Q
    ok("F the full-slate low end is stricter than the ordinary one", rf < R.LOW_Q)
    ok("F at least 40 clusters is required", R.MIN_CLUSTERS >= 40)


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E), ("F", F)):
    section(n, f)
