# CHECK: group=engine
# The paper-only Bitcoin-daily / weekly-gas ladder shadow (nss_* in the engine, ns_shadow_loop in the watcher,
# tools/nonsports_shadow_report.py). Public Kalshi market data only; mocked data, no network; nothing decides from the table.
#  A  exact rows: strike, bid/ask, minutes to close, strike kind; out-of-window / dead / crossed / non-series markets skipped
#  B  every failure swallowed; no db writes nothing
#  C  kill switch off (CFG and the saved shared file): no request, no row, no resolve, no table
#  D  row cap and age prune
#  E  settled results marked (1/0, void -1 after 3 days); fee-net returns exact
#  F  isolation: nothing outside the block reads the table; no order, account or dollar words; registered as not wired
#  H  the real ns_shadow_loop run with a fake clock: sleeps every pass, survives errors from both calls
#  G  report: clustered bootstrap is by whole Eastern day (KXBTCD is hourly), H1 alone has a verdict, exact cents, RESULT lines, read-only, engine and tool constants agree
import os, re, json, tempfile, sqlite3, subprocess, sys, importlib.util, traceback, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
NOW = 1_800_000_000.0
REAL_GET = E.requests.get
REAL_RAW = E.fetch_series_raw
REAL_RES = E.fetch_results


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def mk(series, ev, strike, bid, ask, close_in, kind="greater", **kw):
    m = {"ticker": f"{ev}-T{strike}", "event_ticker": ev, "status": "open", "close_time": iso(NOW + close_in),
         "floor_strike": strike, "strike_type": kind}
    if bid is not None:
        m["yes_bid_dollars"] = f"{bid:.4f}"
    if ask is not None:
        m["yes_ask_dollars"] = f"{ask:.4f}"
    m.update(kw)
    return m


def reset(on=True):
    E.requests.get = REAL_GET
    E.fetch_series_raw = REAL_RAW
    E.fetch_results = REAL_RES
    E.CFG["nonsports_shadow"] = on
    E.NSS["last"].clear()
    E.store_x("drop table if exists ns_shadow")
    E.NSS["tbl"] = None


def rows():
    if not E.store_rows("select name from sqlite_master where name='ns_shadow'"):
        return []
    return [dict(r) for r in E.store_rows("select * from ns_shadow order by id")]


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        E.requests.get = REAL_GET; E.fetch_series_raw = REAL_RAW; E.fetch_results = REAL_RES


EV = "KXBTCD-26DEC0617"


def a_plan():
    reset()
    ms = [mk("KXBTCD", EV, 98000, 0.10, 0.12, 3600),
          mk("KXBTCD", EV, 99000, 0.97, 0.995, 3600),                 # YES ask 99.5c but NO ask 3c: still tradable
          mk("KXBTCD", EV, 120000, 0.0, 0.0, 3600),                   # dead
          mk("KXBTCD", EV, 50000, 0.40, 0.30, 3600),                  # crossed book
          mk("KXBTCD", EV, 97000, 0.40, 0.45, 6 * 3600),              # closes outside the 4 h window
          mk("KXBTCD", EV, 96000, 0.40, 0.45, -60),                   # already closed
          mk("KXOTHER", "KXOTHER-26DEC0617", 95000, 0.40, 0.45, 3600),                 # another series
          dict(mk("KXBTCD", EV, 94000, 0.40, 0.45, 3600), status="closed"),
          dict(mk("KXBTCD", EV, 93000, 0.40, 0.45, 3600), close_time="garbage"),
          {"ticker": EV + "-C", "event_ticker": EV, "close_time": iso(NOW + 600), "yes_bid": 40, "yes_ask": 44, "cap_strike": 91000, "strike_type": "less"}]
    plan = E.nss_plan(ms, "KXBTCD", NOW)
    got = {p["ticker"]: p for p in plan}
    ok("A tradable strikes kept: 98000, 99000 and the cents-format one", set(got) == {EV + "-T98000", EV + "-T99000", EV + "-C"}, sorted(got))
    p = got.get(EV + "-T98000", {})
    ok("A exact fields", (p.get("yes_bid"), p.get("yes_ask"), p.get("mins"), p.get("kind"), p.get("strike"), p.get("event"))
       == (0.10, 0.12, 60.0, "greater", 98000.0, EV), p)
    c = got.get(EV + "-C", {})
    ok("A cents-format prices read as fractions; cap_strike used", (c.get("yes_bid"), c.get("yes_ask"), c.get("strike"), c.get("kind")) == (0.4, 0.44, 91000.0, "less"), c)
    ok("A a series that is not configured plans nothing", E.nss_plan(ms, "KXNOPE", NOW) == [])
    ok("A junk input never raises", E.nss_plan(None, "KXBTCD", NOW) == [] and E.nss_plan([5, None, {}], "KXBTCD", NOW) == [])
    gas = E.nss_plan([mk("KXAAAGASW", "KXAAAGASW-26DEC08", 3.1, 0.5, 0.55, 2 * 86400)], "KXAAAGASW", NOW)
    ok("A gas weekly is planned two days out (3 day window)", len(gas) == 1 and gas[0]["mins"] == 2880.0, gas)
    reset()
    E.fetch_series_raw = lambda s: [mk(s, EV if s == "KXBTCD" else "KXAAAGASW-26DEC08", 98000, 0.1, 0.12, 3000)]
    n = E.nss_run(NOW)
    r = rows()
    ok("A a pass writes one row per due series", n == 2 and len(r) == 2 and {x["series"] for x in r} == {"KXBTCD", "KXAAAGASW"}, n, r)
    ok("A a result starts empty", all(x["result"] is None for x in r))
    ok("A a second pass inside the series' own clock writes nothing", E.nss_run(NOW + 30) == 0)
    ok("A after the BTC clock only BTC is due again", E.nss_run(NOW + 700) == 1)


def b_swallow():
    reset()
    def boom(s):
        raise E.requests.RequestException("down")
    E.fetch_series_raw = boom
    try:
        n = E.nss_run(NOW)
    except Exception as err:
        n = repr(err)
    ok("B an outage writes nothing and raises nothing", n == 0 and rows() == [], n)
    E.fetch_series_raw = lambda s: "junk"
    ok("B junk answers are swallowed", E.nss_run(NOW + 10 ** 5) == 0)
    reset()
    E.fetch_series_raw = lambda s: [mk(s, s + "-26DEC08", 98000, 0.1, 0.12, 3000)]
    db = E.STORE["db"]; E.STORE["db"] = None
    ok("B no history file writes nothing", E.nss_run(NOW) == 0)
    E.STORE["db"] = db
    reset()
    E.store_x("create table ns_shadow(id integer primary key)")        # a broken old table: the insert fails
    E.NSS["tbl"] = E.STORE["db"]
    ok("B a broken insert is swallowed", E.nss_write(E.nss_plan([mk("KXBTCD", EV, 98000, 0.1, 0.12, 3000)], "KXBTCD", NOW), NOW) == 0)
    reset()
    ok("B resolve with nothing to resolve is quiet", E.nss_resolve(NOW) == 0)
    ok("B the setting is known and defaults on", '"nonsports_shadow": True' in open(os.path.join(REPO, "nfl_combo_planner.py")).read())


def c_switch():
    reset(on=False)
    calls = []
    E.fetch_series_raw = lambda s: calls.append(s) or [mk(s, s + "-26DEC08", 98000, 0.1, 0.12, 3000)]
    ok("C switch off: no request, no row", E.nss_run(NOW) == 0 and not calls and rows() == [])
    ok("C switch off: write and resolve are no-ops", E.nss_write(E.nss_plan([mk("KXBTCD", EV, 98000, 0.1, 0.12, 3000)], "KXBTCD", NOW), NOW) == 0
       and E.nss_resolve(NOW + 10 ** 6) == 0 and rows() == [])
    ok("C switch off creates no table", not E.store_rows("select name from sqlite_master where name='ns_shadow'"))
    reset(True)
    E.fetch_series_raw = lambda s: calls.append(s) or [mk(s, s + "-26DEC08", 98000, 0.1, 0.12, 3000)]
    mp = os.path.join(tempfile.mkdtemp(), "saved.json")
    old = E.MAIN_SAVED
    E.MAIN_SAVED = mp
    try:
        open(mp, "w").write(json.dumps({"nonsports_shadow": False}))
        ok("C a saved false in the shared file stops it (CFG still true)", not E._nss_on() and E.nss_run(NOW) == 0 and not calls)
        open(mp, "w").write(json.dumps({"nonsports_shadow": True}))
        n_ = E.nss_run(NOW); ok("C a saved true runs it", E._nss_on() and n_ == 2, E._nss_on(), n_, calls)
    finally:
        E.MAIN_SAVED = old


def d_cap():
    reset()
    E._nss_tables()
    E.NSS["max_rows"], keep = 5, E.NSS["keep_days"]
    try:
        plan = [E.nss_plan([mk("KXBTCD", EV, 98000 + i, 0.1, 0.12, 3000)], "KXBTCD", NOW)[0] for i in range(4)]
        for k in range(3):
            E.nss_write(plan, NOW + k)
        ok("D the row cap prunes the oldest rows", len(rows()) == 5, len(rows()))
        E.nss_write(plan[:1], NOW + 200 * 86400)
        ok("D rows older than keep_days are pruned", all(r["ts"] >= NOW + 200 * 86400 - keep * 86400 for r in rows()) and len(rows()) == 1, len(rows()))
    finally:
        E.NSS["max_rows"] = 200_000
    ok("D indexes for the prune and resolver exist", all(E.store_rows("select name from sqlite_master where name=?", (n,)) for n in ("ns_shadow_ts", "ns_shadow_res", "ns_shadow_t")))


def e_resolve():
    reset(); E._nss_tables()
    def ins(tk, close_ts):
        E.store_x("insert into ns_shadow(ts, series, event, ticker, kind, strike, yes_bid, yes_ask, mins, close_ts) values(?,?,?,?,?,?,?,?,?,?)",
                  (close_ts - 3600, "KXBTCD", "E" + tk, tk, "greater", 1.0, 0.1, 0.12, 60, close_ts))
    ins("W", NOW - 5 * 3600); ins("L", NOW - 5 * 3600); ins("FRESH", NOW - 600); ins("VOID", NOW - 5 * 86400)
    seen = []
    E.fetch_results = lambda tk: (seen.append(sorted(tk)) or {"W": "yes", "L": "no"})
    n = E.nss_resolve(NOW)
    res = {r["ticker"]: r["result"] for r in rows()}
    ok("E settled rows are 1 / 0 and counted", n == 2 and res["W"] == 1 and res["L"] == 0, res)
    ok("E a market that closed minutes ago is not asked yet", all("FRESH" not in s for s in seen), seen)
    ok("E never settled after 3 days = -1, a fresh one stays open", res["VOID"] == -1 and res["FRESH"] is None, res)
    # fee-net returns, exactly
    y, nn = E.nss_returns(0.10, 0.08, 0)
    ok("E YES at 10c losing: -(0.10 + 0.07*0.1*0.9) = -0.1063", abs(y + 0.1063) < 1e-9, y)
    ok("E NO at 92c winning: 1 - 0.92 - 0.07*0.92*0.08 = 0.074848", abs(nn - (0.08 - 0.07 * 0.92 * 0.08)) < 1e-9, nn)
    y, nn = E.nss_returns(0.10, 0.08, 1)
    ok("E YES at 10c winning pays 0.9 minus fee; NO losing costs 0.92 plus fee", abs(y - (0.9 - 0.0063)) < 1e-9 and abs(nn + (0.92 + 0.07 * 0.92 * 0.08)) < 1e-9, (y, nn))
    ok("E unsettled or void gives nothing; a missing price gives nothing on that side",
       E.nss_returns(0.1, 0.1, None) == (None, None) and E.nss_returns(0.1, 0.1, -1) == (None, None)
       and E.nss_returns(None, 0.1, 1)[0] is None and E.nss_returns(0.1, None, 1)[1] is None)


def f_isolation():
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    a = src.index("# ================================================================ Non-sports ladder shadow")
    b = src.index("# ================================================================ Polymarket price shadow (record only)")
    blk = src[a:b]
    outside = src.replace(blk, "")
    ok("F the engine outside the block never mentions the table or its functions", not re.search(r"ns_shadow|nss_|NSS\b|_nss_", outside))
    ok("F the one setting key appears outside only in its default", len(re.findall(r"nonsports_shadow", outside)) == 1)
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    loop = w[w.index("def ns_shadow_loop"):w.index("# ---------------------------------------------------------------- dev Mac log reading")]
    wout = w.replace(loop, "")
    ok("F the watcher outside the loop (and its thread start) never mentions it", not re.search(r"ns_shadow|nss_|nonsports", wout.replace(
        'threading.Thread(target=ns_shadow_loop, args=(odds,), daemon=True, name="nsshadow").start()', "")))
    ok("F the web app files never mention it", not any(re.search(r"ns_shadow|nonsports_shadow", open(os.path.join(dp, f), errors="ignore").read())
                                                      for dp, _, fs in os.walk(os.path.join(REPO, "watcher", "spa")) for f in fs))
    ok("F the block has no POST, no signing, no order or account words, no dollar sign",
       not re.search(r"requests\.post|\.post\(|_signed|kalshi_send|accept_offer|balance|wallet|api_key|secret|bankroll|\$", blk))
    ok("F it writes only its own table", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes|pm_shadow)", blk, re.I))
    ok("F inside the block only the resolver, the prune subquery and the table check read the table",
       len(re.findall(r"select[^\"']*from ns_shadow", blk, re.I)) == 2, len(re.findall(r"select[^\"']*from ns_shadow", blk, re.I)))
    ok("F registered as measurement only: listed as not wired, with a reason",
       any("Bitcoin" in n and w_ for n, w_ in E.FAL_NOT_WIRED) and any("gas" in n for n, w_ in E.FAL_NOT_WIRED))
    ok("F it adds nothing to the autopilot registry", not any("nonsports" in k or "btc" in k.lower() or "gas" in k.lower() for k in E.AP_REG))
    ok("F the loop swallows errors and sleeps at least two minutes",
       "except Exception" in loop and (m := re.search(r"def ns_shadow_loop\(odds, every=(\d+)\)", loop)) and int(m.group(1)) >= 120)
    ok("F the loop takes no odds lock", "odds.lock" not in loop)


def g_report():
    tool = os.path.join(REPO, "tools", "nonsports_shadow_report.py")
    sp = importlib.util.spec_from_file_location("R", tool); R = importlib.util.module_from_spec(sp); sp.loader.exec_module(R)
    ok("G tool and engine agree on fee, band, minimum events and entry minutes",
       R.FEE == E.FEE_RATE and R.BAND == E.NSS["band"] and R.MIN_CLUSTERS == E.NSS["min_clusters"]
       and all(R.ENTRY_MINS[s] == c["entry_mins"] for s, c in E.NSS["series"].items()) and set(R.ENTRY_MINS) == set(E.NSS["series"]))
    # whole-event resampling: 3 events, each internally identical. A strike-level bootstrap would shrink the range; a
    # cluster one cannot go below the lowest event mean or above the highest.
    cl = {"a": [0.10] * 20, "b": [-0.05] * 20, "c": [0.02] * 20}
    m, lo, hi = R.cluster_bootstrap(cl, 500, "x")
    ok("G pooled mean exact", abs(m - (0.10 - 0.05 + 0.02) / 3) < 1e-12, m)
    ok("G a cluster bootstrap stays inside the event means (no false precision from 60 correlated strikes)", -0.05 - 1e-12 <= lo <= hi <= 0.10 + 1e-12 and hi - lo > 0.05, (lo, hi))
    ok("G one event gives an unbounded range, none gives nothing", R.cluster_bootstrap({"a": [0.1]}, 100)[1] == -float("inf") and R.cluster_bootstrap({}, 100) is None)
    ok("G deterministic", R.cluster_bootstrap(cl, 500, "x") == R.cluster_bootstrap(cl, 500, "x"))
    ok("G verdicts", R.verdict(10, 1, 2) == "COLLECTING" and R.verdict(60, 0.01, 0.2) == "PROVE" and R.verdict(60, -0.2, -0.01) == "KILL" and R.verdict(60, -0.1, 0.1) == "INCONCLUSIVE")
    # a built database: 70 BTC days, each one upside strike YES ask 10c / yes bid 8c; every day the strike misses (result 0)
    d = os.path.join(tempfile.mkdtemp(), "r.db")
    con = sqlite3.connect(d)
    con.execute("create table ns_shadow(id integer primary key, ts real, series text, event text, ticker text, kind text, strike real, "
                "yes_bid real, yes_ask real, mins real, close_ts real, result integer)")
    ins = "insert into ns_shadow(ts, series, event, ticker, kind, strike, yes_bid, yes_ask, mins, close_ts, result) values(?,?,?,?,?,?,?,?,?,?,?)"
    for i in range(70):
        ev = f"KXBTCD-D{i}"
        CT = 1_700_000_000.0 + i * 86400 + 20 * 3600     # one close per Eastern day
        con.execute(ins, (1000.0 + i, "KXBTCD", ev, ev + "-A", "greater", 1.0, 0.08, 0.10, 90, CT, 0))
        con.execute(ins, (2000.0 + i, "KXBTCD", ev, ev + "-A", "greater", 1.0, 0.50, 0.50, 5, CT, 0))      # too late: not the entry
        con.execute(ins, (1000.0 + i, "KXBTCD", ev, ev + "-B", "less", 2.0, 0.30, 0.34, 40, CT, 1))
        con.execute(ins, (1000.0 + i, "KXBTCD", ev, ev + "-C", "greater", 3.0, 0.06, 0.08, 40, CT, None))    # unsettled
    con.execute(ins, (1.0, "KXAAAGASW", "KXAAAGASW-W1", "KXAAAGASW-W1-A", "greater", 3.0, 0.40, 0.45, 2000, 1_700_000_000.0, 1))
    con.commit(); con.close()
    res = R.analyse(R.load(d), 300)
    byk = {(r["series"], r["side"], r["band"]): r for r in res["results"]}
    h1 = byk[("KXBTCD", "NO", "upside_yes_2_35c")]
    no_ask = 1 - 0.08
    exp_no = 1 - no_ask - 0.07 * no_ask * (1 - no_ask)
    ok("G H1 line: 70 events, 70 contracts, exact cents", h1["days"] == 70 and h1["contracts"] == 70 and abs(h1["mean_c"] / 100 - exp_no) < 1e-9, h1)
    ok("G identical events give a zero-width range and a PROVE verdict", h1["verdict"] == "PROVE" and abs(h1["low_c"] - h1["high_c"]) < 1e-9, h1)
    y = byk[("KXBTCD", "YES", "upside_yes_2_35c")]
    ok("G buying YES at 10c on a miss: -(10 + 0.63) cents", abs(y["mean_c"] - (-10.63)) < 1e-6, y["mean_c"])
    allb = byk[("KXBTCD", "YES", "all")]
    ok("G 'all' counts both settled strikes per event, not the unsettled one or the late snapshot", allb["contracts"] == 140, allb)
    g = byk[("KXAAAGASW", "NO", "all")]
    ok("G gas: count-only (no verdict), one day, open range", g["days"] == 1 and g["verdict"] == "EXPLORATORY", g)
    ok("G only H1 carries a verdict; every other line is EXPLORATORY",
       [k for k, r in byk.items() if r["verdict"] != "EXPLORATORY"] == [R.H1], [k for k, r in byk.items() if r["verdict"] != "EXPLORATORY"])
    # KXBTCD is hourly: 13 expiries on one Eastern day are ONE cluster, not 13; the next day is a second cluster
    d0 = 1_700_000_000.0 + 15 * 3600
    ents = [("KXBTCD", f"KXBTCD-H{h}", f"KXBTCD-H{h}-A", "greater", 0.08, 0.10, 90, 0, 1.0, d0 + h * 3600) for h in range(13)]
    ents += [("KXBTCD", "KXBTCD-N", "KXBTCD-N-A", "greater", 0.08, 0.10, 90, 0, 1.0, d0 + 86400)]
    cl = R.returns(ents, "KXBTCD", "NO", "upside_yes_2_35c")
    ok("G thirteen hourly ladders of one Eastern day are one cluster", len(cl) == 2 and sorted(len(v) for v in cl.values()) == [1, 13], {k: len(v) for k, v in cl.items()})
    ok("G a close just after Eastern midnight belongs to the next Eastern day, not the UTC day",
       R.day_key(1_700_000_000.0 + 3 * 3600, "e") != R.day_key(1_700_000_000.0 + 8 * 3600, "e") and R.day_key(None, "ev") == "ev")
    txt = R.render(res)
    ok("G the fee-rounding caveat is printed", "Fee note" in R.render(res) and "1 cent minimum" in R.render(res))
    ok("G RESULT and COUNT lines printed", len([l for l in txt.splitlines() if l.startswith("RESULT ")]) == 12 and "COUNT series=KXBTCD" in txt)
    ok("G the report prints no dollar amounts or account words", not re.search(r"\$|balance|bankroll|account|wallet", txt, re.I), txt[:300])
    # read-only and a missing table
    before = os.path.getmtime(d); size = os.path.getsize(d)
    out = subprocess.run([sys.executable, tool, "--db", d, "--boot", "100"], capture_output=True, text=True)
    ok("G the command runs and the file is untouched", out.returncode == 0 and "RESULT series=KXBTCD side=NO band=upside_yes_2_35c" in out.stdout
       and os.path.getmtime(d) == before and os.path.getsize(d) == size, out.stderr[-200:])
    e = os.path.join(tempfile.mkdtemp(), "e.db"); sqlite3.connect(e).close()
    out = subprocess.run([sys.executable, tool, "--db", e], capture_output=True, text=True)
    ok("G a database without the table prints 'No rows yet' and exits 0", out.returncode == 0 and "No rows yet" in out.stdout, out.stdout[-200:])
    src = open(tool).read()
    ok("G the tool opens read-only and never writes or fetches", "mode=ro" in src and not re.search(r"requests|urllib|insert |update |delete |create table|\.commit\(", src, re.I))


def h_loop():
    """Runs the REAL ns_shadow_loop source with a fake clock: it must sleep every pass and survive both calls raising."""
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    src = w[w.index("def ns_shadow_loop"):w.index("# ---------------------------------------------------------------- dev Mac log reading")]

    class Stop(BaseException):   # not an Exception: the loop's own except cannot swallow it
        pass

    def run(stop_after, boom_run, boom_res):
        sl, calls, clock = [], {"run": 0, "res": 0}, [1000.0]

        class T:
            @staticmethod
            def sleep(x):
                sl.append(x)
                if len(sl) >= stop_after:
                    raise Stop()
                clock[0] += 2000          # every pass is more than 1800 s after the last resolve

            @staticmethod
            def time():
                return clock[0]

        class H:
            @staticmethod
            def shared_flag(k):
                return True

            @staticmethod
            def nss_run():
                calls["run"] += 1
                if calls["run"] > 20:
                    raise Stop()          # a loop that never sleeps would spin: stop it and let the checks fail
                if boom_run:
                    raise RuntimeError("run down")
                return 1

            @staticmethod
            def nss_resolve():
                calls["res"] += 1
                if boom_res:
                    raise RuntimeError("resolve down")
                return 0

        class Odds:
            @staticmethod
            def engine():
                return H

        ns = {"time": T, "log": lambda *a: None}
        exec(src, ns)
        try:
            ns["ns_shadow_loop"](Odds, every=7)
        except Stop:
            pass
        return sl, calls

    sl, c = run(5, False, False)
    ok("H the loop waits 200 s first, then sleeps every pass", sl == [200, 7, 7, 7, 7], sl)
    ok("H it runs the logger every pass and the resolver when due", c["run"] == 4 and c["res"] == 4, c)
    sl, c = run(5, True, False)
    ok("H an error from nss_run is swallowed: the loop keeps sleeping and going", sl == [200, 7, 7, 7, 7] and c["run"] == 4, (sl, c))
    sl, c = run(5, False, True)
    ok("H an error from nss_resolve is swallowed too", sl == [200, 7, 7, 7, 7] and c["run"] == 4 and c["res"] == 4, (sl, c))


for n, f in (("a", a_plan), ("b", b_swallow), ("c", c_switch), ("d", d_cap), ("e", e_resolve), ("f", f_isolation), ("g", g_report), ("h", h_loop)):
    section(n, f)
