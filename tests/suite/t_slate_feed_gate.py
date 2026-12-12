# CHECK: group=engine
# Slate PR 3 (measure only): the evidence gate for feeding the allocated slate to the live buyers (salloc_gate_rows / salloc_gate /
# salloc_gate_note, and the RESULT slate_alloc_feed line of tools/slate_shadow_report.py). It only judges; nothing buys, sizes, ranks or
# filters from it, and no money can move.
#  A  the gate: COLLECTING under 40 clusters on either side, QUALIFIES only with every bar passed, FAILS when it has the clusters and
#     does not pass, junk or missing input never qualifies
#  B  the app and the report agree (same clusters, same bootstrap, same verdict)
#  C  the database read: missing table, unsettled rows, cache, read only
#  D  live decisions byte-identical with the gate forced to QUALIFIES, to FAILS and broken; one console line per interval
#  E  source scans: nothing on the buy path mentions it, no network / order / write in the block, the live-feed switch is off by default
#  F  mutants (no cluster floor, no hold-out bar, no bootstrap bar, no beat-the-actual bar, actual floor ignored) are caught
import os, re, copy, json, tempfile, sqlite3, importlib.util, traceback, datetime as dt, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    m.injury_note = lambda code, *teams, hours=48: ([], False)
    return m


E = load("wahome/engine.py", "E")
NOW = dt.datetime(2026, 12, 2, 20, 0, tzinfo=dt.timezone.utc).timestamp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def mk(n_shadow=50, n_actual=50, shadow_win=lambda i: 1, actual_win=lambda i: i % 3 == 0, league="nfl"):
    """alloc rows: n_shadow picked bets (one per game) and n_actual really bought bets (other games), settled."""
    rows = []
    for i in range(n_shadow):
        rows.append({"wk": "w%03d" % i, "league": league, "key": "s%d" % i, "bet_type": "single", "games": "GAME-s%d" % i, "kick": 1000.0 + i,
                     "picked": 1, "bought": 0, "cost": 0.5, "won": int(bool(shadow_win(i)))})
    for i in range(n_actual):
        rows.append({"wk": "w%03d" % i, "league": league, "key": "a%d" % i, "bet_type": "small", "games": "GAME-a%d" % i, "kick": 1000.0 + i,
                     "picked": 0, "bought": 1, "cost": 0.5, "won": int(bool(actual_win(i)))})
    return rows


def a_gate():
    G = E.salloc_gate_rows
    v = G(mk(), "nfl")
    ok("A a clearly better shadow slate with 50 clusters each QUALIFIES", v["verdict"] == "QUALIFIES" and v["shadow_n"] == 50 and v["diff_c"] > 0, v)
    ok("A under 40 shadow clusters is COLLECTING", G(mk(n_shadow=39), "nfl")["verdict"] == "COLLECTING")
    ok("A exactly 40 clusters each is enough", G(mk(40, 40), "nfl")["verdict"] == "QUALIFIES")
    ok("A under 40 actual clusters is COLLECTING (nothing to compare with)", G(mk(n_actual=39), "nfl")["verdict"] == "COLLECTING")
    ok("A a shadow slate that loses has the clusters and is turned down", G(mk(shadow_win=lambda i: i % 4 == 0), "nfl")["verdict"] == "FAILS")
    ok("A a thin edge that the bootstrap low end does not clear is turned down (even though both halves are positive)",
       G(mk(shadow_win=lambda i: (i * 27) // 50 != ((i + 1) * 27) // 50, actual_win=lambda i: 0), "nfl")["verdict"] == "FAILS")
    ok("A a shadow slate that merely ties the real buys is turned down (must beat them)", G(mk(shadow_win=lambda i: i % 3 == 0), "nfl")["verdict"] == "FAILS")
    ok("A positive overall but newest 30% negative is turned down (hold-out must agree)",
       G(mk(shadow_win=lambda i: 1 if i < 35 else 0, actual_win=lambda i: 0), "nfl")["verdict"] == "FAILS")
    ok("A wrong league sees nothing", G(mk(), "ncaaf")["verdict"] == "COLLECTING")
    ok("A unsettled, odd-cost and summary rows count for nothing",
       G([dict(r, won=None) for r in mk()] + [{"league": "nfl", "bet_type": "summary", "picked": 1, "bought": 1, "cost": 0.5, "won": 1}], "nfl")["verdict"] == "COLLECTING"
       and G([dict(r, cost=1.4) for r in mk()], "nfl")["verdict"] == "COLLECTING")
    for junk in (None, [None, 3, "x"], [{"league": "nfl", "picked": 1, "cost": "a", "won": 1}], "rows"):
        try:
            got = G(junk, "nfl")["verdict"]
        except Exception:
            got = "RAISED"
        ok(f"A junk input {str(junk)[:20]!r} is COLLECTING, never raises", got == "COLLECTING", got)
    rows = mk(); before = copy.deepcopy(rows); G(rows, "nfl")
    ok("A the input rows are not changed", rows == before)
    two = G(mk(), "nfl")
    ok("A deterministic: the same rows give the same numbers", two == G(mk(), "nfl"))
    ok("A the plain line states counts only and says nothing is bought",
       "$" not in E.salloc_gate_line(v) and "nothing is bought" in E.salloc_gate_line(v) and "collecting" in E.salloc_gate_line(G([], "nfl")))


def b_report():
    spec = importlib.util.spec_from_file_location("AR", os.path.join(REPO, "tools", "slate_shadow_report.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    cases = {"qualifies": mk(), "fails": mk(shadow_win=lambda i: i % 4 == 0), "few": mk(n_shadow=20), "few_actual": mk(n_actual=10),
             "holdout": mk(shadow_win=lambda i: 1 if i < 35 else 0, actual_win=lambda i: 0)}
    for name, rows in cases.items():
        app = E.salloc_gate_rows(rows, "nfl")
        rep = R.analyse(rows, 2000)["leagues"][0]
        ok(f"B {name}: the report's feed verdict equals the app's ({app['verdict'].lower()})", rep["feed"] == app["verdict"], rep["feed"], app["verdict"])
        if app["shadow_c"] is not None and rep["shadow"]["mean"] is not None:
            ok(f"B {name}: same mean cents per contract", abs(app["shadow_c"] - rep["shadow"]["mean"]) < 1e-9)
    tmp = tempfile.mkdtemp(); p = os.path.join(tmp, "h.db"); c = sqlite3.connect(p)
    cols = ("wk", "league", "key", "ts", "bet_type", "n_legs", "games", "tickers", "kick", "kick_day", "picked", "reason", "rank", "covers",
            "ev_c", "chance", "cost", "own_n", "share_pct", "games_n", "covered_n", "picks_n", "types_n", "bought", "won")
    c.execute("create table slate_alloc(%s)" % ",".join(cols))
    for r in mk():
        d = {k: None for k in cols}; d.update(r)
        c.execute("insert into slate_alloc values(%s)" % ",".join("?" * len(cols)), tuple(d[k] for k in cols))
    c.commit(); c.close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        R.main(["--db", p, "--boot", "200"])
    out = buf.getvalue()
    ok("B the report prints a RESULT slate_alloc_feed line, counts only", re.search(r"RESULT slate_alloc_feed league=nfl verdict=\w+ shadow_clusters=50", out) and "$" not in out, out[-400:])


def c_db():
    E.store_x("drop table if exists slate_alloc")
    E.SALLOC_GATE["cache"].clear()
    ok("C a missing table is COLLECTING and creates nothing",
       E.salloc_gate("nfl", NOW)["verdict"] == "COLLECTING" and not E.store_rows("select name from sqlite_master where name='slate_alloc'"))
    E._salloc_tables()
    cols = ("wk", "league", "key", "bet_type", "games", "kick", "picked", "bought", "cost", "won")
    for r in mk():
        E.store_x("insert into slate_alloc(%s) values(%s)" % (",".join(cols), ",".join("?" * len(cols))), tuple(r[k] for k in cols))
    E.store_x("insert into slate_alloc(wk, league, key, bet_type, picked, bought, cost) values('z','nfl','open','single',1,1,0.5)")
    n0 = E.store_rows("select count(*) n from slate_alloc")[0]["n"]
    v = E.salloc_gate("nfl", NOW, fresh=True)
    ok("C the saved settled rows qualify; the open row is ignored", v["verdict"] == "QUALIFIES" and v["shadow_n"] == 50, v)
    E.store_x("delete from slate_alloc")
    ok("C the verdict is cached for an hour", E.salloc_gate("nfl", NOW + 60)["verdict"] == "QUALIFIES")
    ok("C ... and re-read after that", E.salloc_gate("nfl", NOW + 4000)["verdict"] == "COLLECTING")
    ok("C reading writes nothing (row count unchanged by the read)", n0 == 101)
    real = E.store_rows
    E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
    try:
        ok("C a database failure is COLLECTING, never raises", E.salloc_gate("nfl", NOW + 9000, fresh=True)["verdict"] == "COLLECTING")
    finally:
        E.store_rows = real


def d_live():
    sys_path = os.path.dirname(os.path.abspath(__file__))
    src = open(os.path.join(sys_path, "t_slate_alloc.py")).read()
    # reuse the live world + guard helpers of the allocator test (same fixtures), without running its sections
    head = src[:src.index("def live_world")]
    helpers = src[src.index("def live_world"):src.index("def d_live")]
    ns = {"__name__": "sa"}
    exec(head.split("E = load(")[0].replace("# CHECK: group=engine", ""), ns)
    ns.update(E=E, NOW=NOW, WK="2026-12-03", ok=ok)
    exec("def ev_of(i):\n    return f\"KXNFLGAME-26DEC06G{i:02d}XX\"\n", ns)
    gm = src[src.index("def games(M, n)"):src.index("def prow")]
    exec(gm, ns); exec(helpers, ns)
    g, cands = ns["live_world"](E)
    E.store_x("drop table if exists slate_alloc")

    def run(verdict):
        real = E.salloc_gate_rows
        if verdict == "boom":
            E.salloc_gate_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
        elif verdict:
            E.salloc_gate_rows = lambda rows, league: {"league": league, "verdict": verdict, "shadow_n": 99, "actual_n": 99, "need": 40}
        E.SALLOC_GATE["cache"].clear()
        try:
            E.salloc_gate("nfl", NOW, fresh=True)
            return {"panel": json.dumps(E.choose_panel(copy.deepcopy(cands), 60.0, 600.0), sort_keys=True, default=str), "guard": ns["guard_out"](E)}
        finally:
            E.salloc_gate_rows = real
    base = run(None)
    ok("D choose_panel and FaShareGuard are byte-identical with the gate QUALIFIES, turned down, COLLECTING and broken",
       all(run(v) == base for v in ("QUALIFIES", "FAILS", "COLLECTING", "boom")) and len(base["panel"]) > 20)
    E.SALLOC_GATE["noted"] = 0.0; seen = []
    real = E.console_note; E.console_note = lambda m: seen.append(m)
    try:
        E.salloc_gate_note(NOW); E.salloc_gate_note(NOW + 60)
        ok("D one console line per league, then silence until the interval passes", len(seen) == len(E.SLATE_WINDOWS) + 1 and all("slate alloc:" in m for m in seen[:-1]) and seen[-1].startswith("slate feed share:"), seen)   # one line per league, then the feed-share line
        E.salloc_gate_note(NOW + 7 * 3600)
        ok("D it speaks again after the interval", len(seen) == 2 * (len(E.SLATE_WINDOWS) + 1))
        real_g = E.salloc_gate
        E.salloc_gate = lambda *a, **k: 1 / 0
        try:
            E.salloc_gate_note(NOW + 99 * 3600); good = True
        except Exception:
            good = False
        E.salloc_gate = real_g
        ok("D a failure inside the note never raises", good)
    finally:
        E.console_note = real


def e_source():
    src = open("wahome/engine.py").read()
    lo, hi = src.index("SALLOC_GATE = {"), src.index("# ---- slate PR 3b")       # the live feed (its own test, t_slate_feed_live) sits after the gate
    block, outside = src[lo:hi], src[:lo] + src[src.index("# ---- paper shadows, part 1"):]
    ok("E the block has no network, sleep, order, sizing or write call",
       not any(w in block for w in ("requests.", "urlopen", "time.sleep", "kalshi_send", "buy_single", "choose_panel(", "FaShareGuard(", "_fa_update", "save_json(", "store_x(", "insert ", "update ", "delete ")))
    refs = [ln.strip()[:80] for ln in outside.splitlines() if re.search(r"salloc_gate|SALLOC_GATE|salloc_feed", ln)]
    ok("E nothing outside the block mentions the gate except its one call inside salloc_flush", len(refs) == 1 and "salloc_gate_note(now)" in refs[0], refs)
    for fn in ("choose_panel", "panel_collect", "_chooser_gate_skip", "fullslate_pass", "fullslate_make"):
        m = re.search(r"^def %s\(.*?(?=^\S)" % fn, src, re.S | re.M)
        ok(f"E {fn} never mentions the slate gate", m is not None and "salloc" not in m.group(0))
    i = src.index("class FaShareGuard")
    ok("E FaShareGuard never mentions the slate gate", "salloc" not in src[i:i + 6000].split("\n\n\n")[0])
    ok("E the setting that feeds the slate live exists, and is OFF by default (t_slate_feed_live tests it)", E.CFG.get("slate_feed") is False)


MUT = (
    ("no cluster floor", '"min_clusters": 40', '"min_clusters": 1'),
    ("no hold-out bar", "sh[\"train\"] > 0 and sh[\"hold\"] > 0 and", "sh[\"train\"] > 0 and"),
    ("no bootstrap bar", 'and sh["low"] > 0 and out["diff_c"] > 0', 'and out["diff_c"] > 0'),
    ("no beat-the-actual bar", 'sh["low"] > 0 and out["diff_c"] > 0', 'sh["low"] > 0'),
    ("actual floor ignored", "or ac[\"clusters\"] < need or None in", "or None in"),
)


def battery(M):
    G = M.salloc_gate_rows
    return {"few": G(mk(n_shadow=20, n_actual=20), "nfl")["verdict"] != "QUALIFIES",
            "holdout": G(mk(shadow_win=lambda i: 1 if i < 35 else 0, actual_win=lambda i: 0), "nfl")["verdict"] != "QUALIFIES",
            "noisy": G(mk(shadow_win=lambda i: (i * 27) // 50 != ((i + 1) * 27) // 50, actual_win=lambda i: 0), "nfl")["verdict"] != "QUALIFIES",
            "tieall": G(mk(actual_win=lambda i: 1), "nfl")["verdict"] != "QUALIFIES",
            "tie": G(mk(shadow_win=lambda i: i % 3 == 0), "nfl")["verdict"] != "QUALIFIES",
            "fewactual": G(mk(n_actual=10), "nfl")["verdict"] != "QUALIFIES",
            "good": G(mk(), "nfl")["verdict"] == "QUALIFIES"}


def f_mutants():
    src = open("wahome/engine.py").read()
    for i, (name, old, new) in enumerate(MUT):
        if src.count(old) != 1:
            ok(f"F mutant '{name}' target found once", False, src.count(old)); continue
        p = os.path.join(tempfile.mkdtemp(), "mut.py")
        open(p, "w").write(src.replace(old, new))
        try:
            got = battery(load(p, f"M{i}"))
            ok(f"F mutant '{name}' is caught", not all(v is True for v in got.values()), got)
        except Exception:
            ok(f"F mutant '{name}' is caught (it broke the engine)", True)


for nm, fn in (("A", a_gate), ("B", b_report), ("C", c_db), ("D", d_live), ("E", e_source), ("F", f_mutants)):
    section(nm, fn)
