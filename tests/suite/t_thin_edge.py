# CHECK: group=engine
# Thin-league edge recorder (te_* in the engine, thin_edge_loop in the watcher, tools/thin_league_edge_report.py). MEASURE ONLY.
#  A  exact row values (ask, bid, mid, fair, minutes), games without a sharp line or outside the window are not planned
#  B  kill switch thin_edge_record_off: default ON, True/junk/unreadable = no rows; spacing per ticker; per-pass row budget; prune bounds
#  C  the block touches no order, key, balance or other table; nothing outside reads the table; registered in the shared lists
#  D  settled results are marked from Kalshi's own results
#  E  the watcher pass uses cached reads only and the loop swallows errors
#  F  tools/thin_league_edge_report.py: exact gap, breakeven, share, settled value, read-only, fee equals the engine's single_fee
#  G  mutants: each deliberately broken copy of a guarded function is caught
import os, re, json, tempfile, sqlite3, importlib.util, traceback, subprocess, sys, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
NOW = 1_800_000_000.0
EV = "KXATPMATCH-26NOV23ALCSIN"
KICK = NOW + 3 * 3600


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def games(src="pinnacle", fair=(0.58, 0.42), ev=EV):
    return {ev: [
        {"event": ev, "ticker": ev + "-ALC", "p": 0.60, "bid": 0.56, "pick": "Alcaraz", "book_name": "Carlos Alcaraz", "fair": fair[0], "src": src, "sharp_line": True},
        {"event": ev, "ticker": ev + "-SIN", "p": 0.44, "bid": 0.40, "pick": "Sinner", "book_name": "Jannik Sinner", "fair": fair[1], "src": src, "sharp_line": True}]}


def reset(off=None, kick=KICK):
    E.TEE["last"].clear(); E.TEE["tbl"] = None
    E.store_x("drop table if exists thin_edge")
    E.KICKOFF.clear(); E.KICKOFF[EV] = iso(kick)
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if off is not None:
        open(p, "w").write(off if isinstance(off, str) else json.dumps(off if isinstance(off, dict) else {"thin_edge_record_off": off}))
    E.MAIN_SAVED = p
    E.CFG["thin_edge_record_off"] = False


def rows():
    return [dict(r) for r in E.store_rows("select * from thin_edge order by id")] if E.store_rows(
        "select name from sqlite_master where name='thin_edge'") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def a_values():
    reset()
    plan = E.te_plan(games(), NOW)
    ok("A both sides planned", len(plan) == 2, plan)
    n = E.te_write(plan, NOW)
    r = rows()
    ok("A two rows written", n == 2 and len(r) == 2, n)
    a = r[0]
    ok("A exact values", (a["league"], a["ticker"], a["ask"], a["bid"], a["mid"], a["fair"], a["mins"], a["sharp_line"], a["result"]) ==
       ("tennis", EV + "-ALC", 0.60, 0.56, 0.58, 0.58, 180.0, 1, None), a)
    ok("A the other side too", r[1]["ask"] == 0.44 and r[1]["bid"] == 0.40 and abs(r[1]["mid"] - 0.42) < 1e-9 and r[1]["fair"] == 0.42, r[1])
    reset()
    ok("A a game without a sharp line (src None) is not planned", E.te_plan(games(src=None), NOW) == [])
    ok("A a kickoff in the past is not planned", (reset(kick=NOW - 60), E.te_plan(games(), NOW))[1] == [])
    ok("A a kickoff beyond the window is not planned", (reset(kick=NOW + 30 * 3600), E.te_plan(games(), NOW))[1] == [])
    reset()
    g = games(); g[EV][0]["bid"] = None
    p = E.te_plan(g, NOW)
    ok("A a missing bid gives a row with no bid or mid", p[0]["bid"] is None and p[0]["mid"] is None and p[0]["ask"] == 0.60)
    nba = {"KXNBAGAME-26NOV23LALBOS": [dict(s, ticker=s["ticker"].replace("KXATPMATCH-26NOV23ALCSIN", "KXNBAGAME-26NOV23LALBOS")) for s in games()[EV]]}
    E.KICKOFF["KXNBAGAME-26NOV23LALBOS"] = iso(KICK)
    ok("A a league outside the thin list (NBA) is never recorded", E.te_plan(nba, NOW) == [])
    ok("A garbage input never raises", E.te_plan(None, NOW) == [] and E.te_plan({EV: [{}]}, NOW) == [])


def big_games(n=30):
    big = {}
    for i in range(n):
        ev = f"KXATPMATCH-26NOV23P{i:02d}QQ{i:02d}"
        E.KICKOFF[ev] = iso(KICK + i)
        big.update(games(ev=ev))
    return big


def b_switch_budget():
    reset()
    ok("B default is ON (CFG False, no file)", E.CFG["thin_edge_record_off"] is False and E.te_on() is True)
    for body, want, nm in ((False, True, "false"), (True, False, "true"), ("{junk", False, "unreadable"), ('{"thin_edge_record_off": "no"}', False, "junk value"),
                           ({"thin_edge_record_off": 0}, True, "0 clean false")):
        reset(off=body)
        ok(f"B switch {nm} -> recording {want}", E.te_on() is want, E.te_on())
    reset(off=True)
    ok("B off: nothing is written", E.te_write(E.te_plan(games(), NOW), NOW) == 0 and rows() == [])
    reset()
    E.te_write(E.te_plan(games(), NOW), NOW)
    ok("B spacing: the same tickers are not planned again inside `every`", E.te_plan(games(), NOW + 60) == [])
    ok("B ...and are planned again after it", len(E.te_plan(games(), NOW + E.TEE["every"] + 1)) == 2)
    reset()
    big = big_games()
    ok("B the per-pass budget caps the rows", len(E.te_plan(big, NOW)) == E.TEE["pass_rows"] == 40, len(E.te_plan(big, NOW)))
    ok("B soonest kickoff first", E.te_plan(big, NOW)[0]["event"].endswith("QQ00"))
    reset()
    old = E.TEE["max_rows"]
    E.TEE["max_rows"] = 3
    try:
        for k in range(4):
            E.te_write(E.te_plan(games(), NOW + k * 2000), NOW + k * 2000)
    finally:
        E.TEE["max_rows"] = old
    ok("B the row cap prunes the oldest", len(rows()) <= 4, len(rows()))
    reset()
    plan = E.te_plan(games(), NOW)
    E.te_write(plan, NOW)
    E.te_write(plan, NOW + 100 * 86400)
    ok("B rows older than keep_days are dropped", len(rows()) == 2 and all(x["ts"] == NOW + 100 * 86400 for x in rows()), rows())
    reset()
    real = E.store_x
    E.store_x = lambda *a, **k: None
    try:
        ok("B a failing database writes nothing and never raises", E.te_write(E.te_plan(games(), NOW), NOW) == 0)
    finally:
        E.store_x = real


def c_isolation():
    a = ENG.index("# ================================================================ Thin-league edge recorder (measure only)")
    b = ENG.index("def store_open(path=None):")
    blk = ENG[a:b]
    outside = re.sub(r"# =+ History size guard.*?(?=\ndef _hours_to\()", "", ENG.replace(blk, ""), flags=re.S)   # (#1307) the history size guard block is hygiene shared by every recorder
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    outside_code = outside.replace('    "thin_edge_record_off": False,', "")
    outside_code = re.sub(r"[^\n]*thin_edge_record_off[^\n]*", "", outside_code)
    ok("C the engine outside the block never mentions the table or its functions", not re.search(r"thin_edge\b|\bte_(on|plan|write|resolve)\b|\bTEE\b|_te_tables", outside_code))
    ok("C inside the block only the resolver's lookup and the prune's subquery read the table", len(re.findall(r"select[^\"']*from thin_edge", code, re.I)) == 2)
    ok("C it never writes another table", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes|pm_shadow)", code, re.I))
    ok("C no dollar, balance, key, order or POST words in the block", not re.search(r"dollar|usd|balance|\$|wallet|api_key|secret|requests\.|\.post\(|_signed|kalshi_send|accept_offer|place_order|buy_single", code, re.I))
    ok("C registered in SHARED_KEYS, WATCHER_SYNCED, watcher lists, settings page, switch() row",
       "thin_edge_record_off" in E.SHARED_KEYS and re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*thin_edge_record_off", ENG, re.S) is not None
       and WAT.count('"thin_edge_record_off"') >= 2 and 'switch("thin_edge_record_off"' in ENG
       and "tgl('thin_edge_record_off'" in open(os.path.join(REPO, "watcher", "spa", "settings.js")).read())
    loop = WAT[WAT.index("def te_pass"):WAT.index("def ns_shadow_loop")]
    wout = WAT.replace(loop, "")
    wout = re.sub(r"[^\n]*thin_edge_loop[^\n]*", "", wout)
    wout = re.sub(r"[^\n]*thin_edge_record_off[^\n]*", "", wout)
    ok("C the watcher outside the loop never mentions the table or recorder", not re.search(r"thin_edge|\bte_(on|plan|write|resolve|pass)\b|\bTEE\b", wout))
    ok("C the loop has no order, key or POST calls", not re.search(r"requests\.post|\.post\(|kalshi_send|accept_offer|place_order|buy_single|_signed", loop))


def d_resolve():
    reset()
    E.te_write(E.te_plan(games(), NOW), NOW)
    seen = []
    real = E.fetch_results
    E.fetch_results = lambda tk: (seen.append(list(tk)) or {EV + "-ALC": "yes", EV + "-SIN": "no"})
    try:
        too_soon = E.te_resolve(NOW + 600)
        n = E.te_resolve(NOW + 8 * 3600)
    finally:
        E.fetch_results = real
    ok("D nothing is asked about a game that cannot be over", too_soon == 0 and len(seen) == 1, seen)
    r = {x["ticker"]: x["result"] for x in rows()}
    ok("D yes -> 1 and no -> 0", n == 2 and r[EV + "-ALC"] == 1 and r[EV + "-SIN"] == 0, r)
    reset(); E.te_write(E.te_plan(games(), NOW), NOW)
    E.fetch_results = lambda tk: {}
    try:
        E.te_resolve(NOW + 4 * 86400)
    finally:
        E.fetch_results = real
    ok("D never settled after 3 days -> -1", {x["result"] for x in rows()} == {-1})
    reset(off=True); E.fetch_results = lambda tk: (_ for _ in ()).throw(AssertionError("asked"))
    try:
        ok("D off: the resolver asks nothing", E.te_resolve(NOW + 8 * 3600) == 0)
    finally:
        E.fetch_results = real


def e_watcher():
    pas = WAT.split("def te_pass")[1].split("def thin_edge_loop")[0]
    ok("E both odds.get calls are cached=True with a blank key (no free-line refresh, no credits)", pas.count('odds.get(code, "", cached=True)') == 2 and "odds.get(code, \"\")" not in pas.replace('odds.get(code, "", cached=True)', ""))
    ok("E the Kalshi read holds no lock", re.search(r"markets = \[.*fetch_series_raw", pas) and pas.index("markets = [") > pas.index("jitter()") and pas.split("markets = [")[0].count("with odds.lock") == 1 and pas.split("markets = [")[1].count("with odds.lock") == 1 and pas.split("markets = [")[1].index("with odds.lock") > pas.split("markets = [")[1].index("\n"))
    ok("E the kill switch is checked before any lock", pas.index("te_on()") < pas.index("with odds.lock"))
    loop = WAT.split("def thin_edge_loop")[1].split("def ns_shadow_loop")[0]
    ok("E the loop swallows errors and backs off on HTTP errors", "except Exception as err" in loop and "pm_backoff_secs(err)" in loop)
    ok("E one thread start", WAT.count("target=thin_edge_loop") == 1)
    ns = {}
    exec("import time\n" + WAT[WAT.index("def te_pass"):WAT.index("def thin_edge_loop")], ns)

    class Odds:
        lock = __import__("threading").RLock()
        def __init__(self):
            self.calls = []

        def get(self, code, key, cached=False):
            self.calls.append((code, key, cached)); return {"kick": {}}
        soonest = staticmethod(lambda s: None)

    class H:
        TEE = E.TEE; LEAGUES = E.LEAGUES
        te_on = staticmethod(lambda: True); te_plan = te_write = staticmethod(lambda *a: []); fetch_series_raw = staticmethod(lambda *a, **k: [])
    o = Odds(); ns["time"] = __import__("time")
    ok("E no game soon -> [] and no Kalshi read", ns["te_pass"](o, H, "tennis") == [] and o.calls == [("tennis", "", True)], o.calls)

    class Off(H):
        te_on = staticmethod(lambda: False)
    o = Odds()
    ok("E killed -> no lock, no read", ns["te_pass"](o, Off, "tennis") == [] and o.calls == [])
    o = Odds()
    ok("E a league outside the list -> []", ns["te_pass"](o, H, "nba") == [] and o.calls == [])


def f_report():
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import importlib
    R = importlib.import_module("thin_league_edge_report")
    ok("F tool fee equals the engine's single_fee over a grid", all(abs(R.fee(p / 100) - E.single_fee(p / 100)) < 1e-12 for p in range(1, 100)))
    ok("F fee at 50c is 1.75c", abs(R.fee(0.5) - 0.0175) < 1e-12)
    # rows: (league, event, ticker, ask, bid, mid, fair, mins, result)
    base = ("tennis", "G1", "G1-A", 0.60, 0.56, 0.58, 0.58, 60, None)
    gap, be, side, net = R.row_edge(base, 0.01)
    ok("F no gap: no side beats breakeven", abs(gap) < 1e-12 and net < 0 and be > 0.03 - 0.005, (gap, be, side, net))
    ok("F breakeven at 58c = half spread 2c + fee + 1c", abs(be - (0.02 + 0.07 * 0.58 * 0.42 + 0.01)) < 1e-12, be)
    r2 = ("tennis", "G2", "G2-A", 0.60, 0.56, 0.58, 0.70, 60, 1)
    gap, be, side, net = R.row_edge(r2, 0.01)
    ok("F fair 0.70 vs ask 0.60: buy YES, net = fair - ask - fee - err", side == "yes" and abs(net - (0.70 - 0.60 - 0.07 * 0.6 * 0.4 - 0.01)) < 1e-12 and abs(gap - 0.12) < 1e-12, (side, net, gap))
    ok("F realised YES win = 1 - ask - fee", abs(R.realised(r2, "yes") - (1 - 0.60 - 0.07 * 0.6 * 0.4)) < 1e-12)
    r3 = ("tennis", "G3", "G3-A", 0.60, 0.56, 0.58, 0.40, 60, 0)
    gap, be, side, net = R.row_edge(r3, 0.01)
    ok("F fair 0.40 vs bid 0.56: buy NO at 0.44", side == "no" and abs(net - (0.56 - 0.40 - 0.07 * 0.44 * 0.56 - 0.01)) < 1e-12, (side, net))
    ok("F realised NO win (result 0) = 1 - 0.44 - fee", abs(R.realised(r3, "no") - (1 - 0.44 - 0.07 * 0.44 * 0.56)) < 1e-12)
    ok("F unsettled has no realised value", R.realised(base, "yes") is None)
    rows_ = [base, ("tennis", "G1", "G1-B", 0.44, 0.40, 0.42, 0.42, 60, None), r2, r3,
             ("ufc", "U1", "U1-A", 0.5, 0.45, 0.475, 0.475, 30, None)]
    res = R.analyse(rows_, 0.01)
    t = res["leagues"]["tennis"]
    ok("F per-league counts", res["rows"] == 5 and t["n"] == 4 and t["games"] == 3 and res["leagues"]["ufc"]["n"] == 1, t)
    ok("F share beyond breakeven = 2 of 4 tennis rows", t["over"] == 2 and abs(t["over_share"] - 0.5) < 1e-12 and t["over_games"] == 2, t)
    realised_avg = ((1 - 0.60 - 0.07 * 0.6 * 0.4) + (1 - 0.44 - 0.07 * 0.44 * 0.56)) / 2
    ok("F settled average realised after fee", t["settled_rows"] == 2 and abs(t["settled_avg"] - realised_avg) < 1e-12, t)
    ok("F mean signed gap", abs(t["mean_gap"] - ((0.0 + 0.0 + 0.12 + (0.40 - 0.58)) / 4)) < 1e-12, t["mean_gap"])
    txt = R.render(res, 30)
    ok("F render flags a tiny sample and carries the caveats", "TOO FEW ROWS" in txt and "no edge after fees" in txt and "tennis:" in txt and "ufc:" in txt)
    ok("F empty log renders", "No rows yet" in R.render(R.analyse([])))
    ok("F quantile helper", R.pct([1, 2, 3, 4], 0.5) == 2.5 and R.pct([], 0.5) is None)
    # end to end read-only against a real file
    reset(); E.te_write(E.te_plan(games(), NOW), NOW)
    out = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "thin_league_edge_report.py"), "--db", DBP], capture_output=True, text=True)
    ok("F the CLI runs on the real table", out.returncode == 0 and "tennis:" in out.stdout, out.stdout + out.stderr)
    con = sqlite3.connect("file:" + DBP + "?mode=ro", uri=True)
    n = con.execute("select count(*) from thin_edge").fetchone()[0]; con.close()
    ok("F the CLI changed nothing", n == 2)
    src = open(os.path.join(REPO, "tools", "thin_league_edge_report.py")).read()
    ok("F the tool opens read-only, has no network and no dollar words", "mode=ro" in src and not re.search(r"requests|urllib|socket|insert |update |delete |\$", src, re.I))
    bad = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "thin_league_edge_report.py"), "--db", os.path.join(tempfile.mkdtemp(), "none.db")], capture_output=True, text=True)
    ok("F a missing database is a clean error, not a crash", bad.returncode == 1 and "cannot read" in bad.stdout, bad.stdout + bad.stderr)


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def g_mutants():
    def caught(label, name, old, new, check):
        m = mutated(name, old, new)
        if m is None:
            ok(f"G mutant {label}: anchor text exists exactly once", False)
            return
        real = getattr(E, name)
        setattr(E, name, m)
        try:
            reset()
            res = check()
        except Exception:
            res = True
        finally:
            setattr(E, name, real)
            reset()
        ok(f"G mutant {label} is caught", bool(res) and res is not None)

    # each check returns True when the MUTANT behaves wrongly (i.e. the guard noticed)
    caught("kill switch ignored", "te_on", 'return kill_allows("thin_edge_record_off") is True', "return True",
           lambda: (reset(off=True), E.te_write(E.te_plan(games(), NOW), NOW) > 0)[1])
    caught("unreadable settings read as on", "te_on", 'is True', 'is not False',
           lambda: (reset(off="{junk"), E.te_on())[1])
    caught("no sharp line still planned", "te_plan", 'or not s.get("src")', "",
           lambda: len(E.te_plan(games(src=None), NOW)) > 0)
    caught("past kickoff planned", "te_plan", "if kt <= now or", "if", lambda: (reset(kick=NOW - 60), len(E.te_plan(games(), NOW)) > 0)[1])
    caught("spacing dropped", "te_plan", 'if now - TEE["last"].get(s["ticker"], 0) < TEE["every"]:', "if False:",
           lambda: (E.te_write(E.te_plan(games(), NOW), NOW), len(E.te_plan(games(), NOW + 1)) > 0)[1])
    caught("row budget dropped", "te_plan", "return out[:TEE[\"pass_rows\"]]", "return out", lambda: len(E.te_plan(big_games(), NOW)) > 40)
    caught("mid computed wrong", "te_plan", 'round((s["p"] + bid) / 2, 4)', 'round(s["p"], 4)',
           lambda: E.te_plan(games(), NOW)[0]["mid"] != 0.58)
    caught("league filter dropped", "te_plan", "lg not in TEE[\"leagues\"] or", "", lambda: (E.KICKOFF.update({"KXNBAGAME-26NOV23LALBOS": iso(KICK)}),
           len(E.te_plan({"KXNBAGAME-26NOV23LALBOS": [dict(s, ticker="KXNBAGAME-26NOV23LALBOS-" + str(k)) for k, s in enumerate(games()[EV])]}, NOW)) > 0)[1])
    caught("resolver marks yes as 0", "te_resolve", "(1 if out == \"yes\" else 0, t)", "(0 if out == \"yes\" else 1, t)",
           lambda: (E.te_write(E.te_plan(games(), NOW), NOW), setattr(E, "fetch_results", lambda tk: {EV + "-ALC": "yes"}), E.te_resolve(NOW + 8 * 3600),
                    E.store_rows("select result from thin_edge where ticker=?", (EV + "-ALC",))[0]["result"] != 1)[3])
    E.fetch_results = REAL_FR
    # report mutants
    sys.path.insert(0, os.path.join(REPO, "tools"))
    import importlib
    R = importlib.import_module("thin_league_edge_report")
    rep = open(os.path.join(REPO, "tools", "thin_league_edge_report.py")).read()

    def rmut(label, old, new, check):
        if rep.count(old) != 1:
            ok(f"G report mutant {label}: anchor exists once", False)
            return
        ns = {"__name__": "mut"}
        exec(compile(rep.replace(old, new), "mut", "exec"), ns)
        ok(f"G report mutant {label} is caught", bool(check(ns)))
    r2 = ("tennis", "G2", "G2-A", 0.60, 0.56, 0.58, 0.70, 60, 1)
    rmut("fee rate wrong", "FEE_RATE = 0.07", "FEE_RATE = 0.0", lambda n: abs(n["fee"](0.5) - E.single_fee(0.5)) > 1e-9)
    rmut("fee ignored in net", "yes = fair - ask - fee(ask) - err", "yes = fair - ask - err", lambda n: abs(n["row_edge"](r2, 0.01)[3] - R.row_edge(r2, 0.01)[3]) > 1e-9)
    rmut("half spread dropped", "be = half + fee", "be = 0 + fee", lambda n: abs(n["row_edge"](r2, 0.01)[1] - R.row_edge(r2, 0.01)[1]) > 1e-9)
    rmut("NO side result inverted", "(1.0 if res == 0 else 0.0) - price", "(1.0 if res == 1 else 0.0) - price",
         lambda n: abs(n["realised"](("t", "g", "x", 0.6, 0.56, 0.58, 0.4, 1, 0), "no") - R.realised(("t", "g", "x", 0.6, 0.56, 0.58, 0.4, 1, 0), "no")) > 1e-9)
    rmut("share counts all rows", "if net > 0]", "if True]", lambda n: n["analyse"]([("tennis", "G1", "G1-A", 0.60, 0.56, 0.58, 0.58, 60, None)], 0.01)["all"]["over"] != 0)


def h_soccer_short_games():
    SEV = "KXEPLGAME-26DEC14ARSCHE"

    def sd(t, p, pick, tie=False):
        return {"event": SEV, "ticker": SEV + "-" + t, "abbr": t, "pick": pick, "p": p, "tie": tie, "bid": p - 0.02, "exp": ""}
    book = {"Arsenal": (0.5, "pinnacle"), "Chelsea": (0.25, "pinnacle")}
    full = [sd("ARS", 0.5, "Arsenal"), sd("CHE", 0.25, "Chelsea"), sd("TIE", 0.25, "Tie", True)]
    lone = [sd("ARS", 0.5, "Arsenal"), sd("TIE", 0.25, "Tie", True)]            # Chelsea's price fell outside 2c-98c and was dropped
    drawn = [sd("TIE", 0.3, "Tie", True), sd("TIE2", 0.3, "Tie", True)]
    two = [sd("ARS", 0.5, "Arsenal"), sd("CHE", 0.5, "Chelsea")]
    try:
        E.attach_fair({SEV: [dict(x) for x in lone]}, book)
        raised = False
    except IndexError:
        raised = True
    ok("H the raw attach_fair really does run off the end on a team beside a lone draw (the production IndexError)", raised)
    c = E.te_clean_games({SEV: lone, "G2": drawn, "G3": full, "G4": two, "G5": [], "G6": [dict(x, tie=True) for x in full]})
    ok("H a lone team plus draw, two draws, an empty game and three draws are left out", set(c) == {"G3", "G4"}, list(c))
    ok("H a normal 3-way game and a plain two-team game are kept untouched (same list objects)", c["G3"] is full and c["G4"] is two)
    ok("H junk input never raises", E.te_clean_games(None) == {} and E.te_clean_games({SEV: [None]}) == {})
    ns = {}
    exec("import time\n" + WAT[WAT.index("def te_pass"):WAT.index("def thin_edge_loop")], ns)
    ns["time"] = __import__("time")

    class Odds:
        lock = __import__("threading").RLock()
        get = staticmethod(lambda code, key, cached=False: {"kick": {}})
        soonest = staticmethod(lambda s: NOW + 3600)

    def mkH(clean=True):
        class H:
            TEE = E.TEE; LEAGUES = E.LEAGUES
            te_on = staticmethod(lambda: True); te_plan = staticmethod(E.te_plan); te_write = staticmethod(lambda *a: 0)
            fetch_series_raw = staticmethod(lambda *a, **k: [])
            week_games = staticmethod(lambda m: ({SEV: [dict(x) for x in lone], "G3": [dict(x, event="G3") for x in full]}, {}, None))
            load_book_state = staticmethod(lambda snap: book)
            attach_fair = staticmethod(E.attach_fair)
        if clean:
            H.te_clean_games = staticmethod(E.te_clean_games)
        return H
    reset()
    E.KICKOFF[SEV] = iso(KICK)
    try:
        got = ns["te_pass"](Odds(), mkH(), "soccer", NOW)
        ok("H te_pass on a feed with a lone-draw game no longer raises, and still prices the normal game", isinstance(got, list), got)
    except IndexError:
        ok("H te_pass on a feed with a lone-draw game no longer raises", False)
    ok("H the watcher pass calls the cleaner before attach_fair", WAT.index("te_clean_games") < WAT.index("H.attach_fair(games, H.load_book_state(snap))", WAT.index("def te_pass")))
    # mutants: the guard is what stops the crash
    c2 = lambda g: g
    E.te_clean_games, real = c2, E.te_clean_games
    try:
        mut = mkH(clean=False)
        mut.te_clean_games = staticmethod(c2)
        try:
            ns["te_pass"](Odds(), mut, "soccer", NOW); caught_ = False
        except IndexError:
            caught_ = True
    finally:
        E.te_clean_games = real
    ok("H mutant: a cleaner that keeps everything is caught (te_pass raises IndexError)", caught_)
    src = func_src("te_clean_games")
    for label, old, new, probe in (("accepts a single team", "len(teams) == 2", "len(teams) >= 1", lone),
                                   ("accepts two draws", "<= 1", "<= 5", full + [sd("T2", .2, "Tie", True)]),
                                   ("accepts zero teams", "len(teams) == 2", "len(teams) >= 0", [sd("TIE", .3, "Tie", True)])):
        if src.count(old) != 1:
            ok(f"H mutant {label}: anchor exists once", False); continue
        exec(src.replace(old, new), E.__dict__)
        m = E.te_clean_games
        E.te_clean_games = real
        ok(f"H mutant {label} is caught", len(m({SEV: probe})) == 1)


REAL_FR = E.fetch_results
for n, f in (("a", a_values), ("b", b_switch_budget), ("c", c_isolation), ("d", d_resolve), ("e", e_watcher), ("f", f_report), ("g", g_mutants), ("h", h_soccer_short_games)):
    section(n, f)
    E.fetch_results = REAL_FR
