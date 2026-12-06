# CHECK: group=engine
# The record-only Kalshi vs Polymarket price shadow (pm_shadow_* in the engine, pm_shadow_loop in the watcher,
# tools/polymarket_gap_report.py). Public read-only Polymarket data; nothing decides from the table.
#  A  exact values: a row holds the Kalshi share, Polymarket's mid, the sharp line, minutes to kickoff; fractions only;
#     the request carries the shadow's own timeout and client name and nothing personal
#  B  every failure is swallowed and an outage writes nothing (and touches no game, line or setting)
#  C  the kill switch off: no request, no row
#  D  the rate limit: a second read inside the gap makes no request
#  E  no decision (or page, or the watcher outside its loop) reads the table; no dollar or account words in the block
#  F  settled results are marked from Kalshi's own results
#  L  review nits (#908): plan only within the near window, back-off after an HTTP error, cached first look
#  G  tools/polymarket_gap_report.py: exact average gap and fee-adjusted count, settled scoring, read-only
import os, re, json, copy, tempfile, sqlite3, importlib.util, traceback, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
NOW = 1_800_000_000.0
EV = "KXNBAGAME-26NOV23LALBOS"
KICK = NOW + 90 * 60
REAL_GET = E.requests.get


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def games():
    return {EV: [
        {"ticker": EV + "-LAL", "p": 0.55, "pick": "Los Angeles Lakers", "book_name": "Los Angeles Lakers"},
        {"ticker": EV + "-BOS", "p": 0.47, "pick": "Boston Celtics", "book_name": "Boston Celtics"}]}


SNAP = {"parts": {"Los Angeles Lakers": {"pinnacle": 0.58, "polymarket": 0.6}, "Boston Celtics": {"pinnacle": 0.42}}}


class Resp:
    ok = True

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def poly_payload(names=("Lakers", "Celtics"), prices=("0.60", "0.40"), bid=0.59, ask=0.61):
    return [{"markets": [{"sportsMarketType": "moneyline", "outcomes": json.dumps(list(names)),
                          "outcomePrices": json.dumps(list(prices)), "liquidityNum": 5000, "bestBid": bid, "bestAsk": ask}]}]


CALLS = []


def stub(data=None, exc=None):
    def get(url, **kw):
        CALLS.append((url, kw))
        if exc:
            raise exc
        return Resp(data)
    E.requests.get = get


def reset(on=True):
    del CALLS[:]
    E.requests.get = REAL_GET
    E.PMS.update(last=0.0, last_req=0.0)
    E.CFG["polymarket_shadow"] = on
    E.KICKOFF.clear(); E.KICKOFF[EV] = iso(KICK)
    E.store_x("drop table if exists pm_shadow")
    E.PMS["tbl"] = None


def rows():
    return [dict(r) for r in E.store_rows("select * from pm_shadow order by id")] if E.store_rows(
        "select name from sqlite_master where name='pm_shadow'") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        E.requests.get = REAL_GET


def a_values():
    reset()
    stub(poly_payload())
    n = E.pm_shadow_run("nba", games(), SNAP, NOW)
    r = rows()
    ok("A one row written", n == 1 and len(r) == 1, n, r)
    x = r[0] if r else {}
    ok("A Kalshi share is 0.55/(0.55+0.47)", abs(x.get("kalshi", 0) - 0.5392) < 1e-9, x.get("kalshi"))
    ok("A Polymarket price is the mid of the liquid market", x.get("poly") == 0.6, x.get("poly"))
    ok("A sharp line is carried", x.get("sharp") == 0.58, x.get("sharp"))
    ok("A minutes to kickoff is 90", x.get("mins") == 90.0, x.get("mins"))
    ok("A league, game, ticker and team are recorded", (x.get("league"), x.get("event"), x.get("ticker"), x.get("team"))
       == ("nba", EV, EV + "-LAL", "Los Angeles Lakers"), x)
    ok("A result starts empty", x.get("result") is None)
    ok("A every number is a fraction of 1", all(0 <= x[k] <= 1 for k in ("kalshi", "poly", "sharp")))
    url, kw = CALLS[0] if CALLS else ("", {})
    ok("A one request to Polymarket's public events feed, timeout 6", "gamma-api.polymarket.com/events" in url and kw.get("timeout") == 6, url, kw)
    h = kw.get("headers") or {}
    ok("A one generic client name, nothing personal, no key", list(h) == ["User-Agent", "Accept"] and h["User-Agent"].startswith("combo-planner-shadow/")
       and not re.search(r"key|auth|token|@", json.dumps(h), re.I), h)
    # Polymarket lists the other team first: the price is flipped to our side
    reset(); stub(poly_payload(names=("Celtics", "Lakers"), prices=("0.40", "0.60"), bid=0.39, ask=0.41))
    E.pm_shadow_run("nba", games(), SNAP, NOW)
    r = rows()
    ok("A the other team listed first still gives the Lakers' price", r and abs(r[0]["poly"] - 0.6) < 1e-9, r)
    # no sharp line, no Polymarket match, a started game and a tie game
    reset(); stub(poly_payload(names=("Spurs", "Suns")))
    ok("A a game Polymarket does not list writes nothing", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0 and rows() == [])
    reset(); stub(poly_payload())
    E.KICKOFF[EV] = iso(NOW - 600)
    ok("A a game already started is not recorded", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0 and not CALLS)
    reset(); stub(poly_payload())
    E.pm_shadow_run("nba", games(), {"parts": {}}, NOW)
    r = rows()
    ok("A no sharp line stores an empty sharp, not a made-up one", r and r[0]["sharp"] is None, r)
    del CALLS[:]
    plan = E.pm_shadow_plan(games(), SNAP, NOW)
    ok("A the plan is pure: no request", not CALLS)
    ok("A plan has both facts for side A only", len(plan) == 1 and plan[0]["team"] == "Los Angeles Lakers", plan)


def b_swallow():
    g, before = games(), copy.deepcopy(games())
    for label, how in (("a connection error", dict(exc=E.requests.RequestException("down"))),
                       ("a timeout", dict(exc=E.requests.Timeout("slow"))),
                       ("an odd exception", dict(exc=RuntimeError("boom"))),
                       ("junk JSON", dict(data="not a list")),
                       ("an empty answer", dict(data=[]))):
        reset(); stub(**how)
        try:
            n = E.pm_shadow_run("nba", g, SNAP, NOW)
            good = n == 0 and rows() == []
        except Exception as err:
            good = False; n = repr(err)
        ok(f"B {label} writes nothing and raises nothing", good, n)
    ok("B the games it was handed are unchanged", g == before)
    reset(); stub(poly_payload())
    for label, args in (("junk games", ({"x": 5}, SNAP)), ("no games", (None, None)), ("junk snapshot", (games(), "junk"))):
        try:
            E.pm_shadow_run("nba", *args, NOW); good = True
        except Exception:
            good = False
        ok(f"B {label} never raise", good)
    reset(); stub(poly_payload())
    db = E.STORE["db"]
    E.STORE["db"] = None
    ok("B no history file writes nothing", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0)
    E.STORE["db"] = db
    reset(); stub(poly_payload())
    E.store_x("create table pm_shadow(id integer primary key)")             # a broken old table: the insert fails
    E.PMS["tbl"] = E.STORE["db"]
    ok("B a broken insert is swallowed", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0)
    reset()
    ok("B resolve with a failing results call is swallowed", E.pm_shadow_resolve(NOW) == 0)
    ok("B the flag is a known setting that defaults on", "\"polymarket_shadow\": True" in open(os.path.join(REPO, "nfl_combo_planner.py")).read())


def c_switch():
    reset(on=False); stub(poly_payload())
    ok("C switch off: no row", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0 and rows() == [])
    ok("C switch off: no request at all", not CALLS, CALLS)
    ok("C switch off: the read and the write are each a no-op", E.pm_poly_read("nba", NOW) == [] and E.pm_shadow_write(
        E.pm_shadow_plan(games(), SNAP, NOW), [("Lakers", "Celtics", 0.6)], NOW) == 0 and rows() == [])
    ok("C switch off: nothing resolved", E.pm_shadow_resolve(NOW + 10 ** 6) == 0)
    ok("C switch off creates no table", not E.store_rows("select name from sqlite_master where name='pm_shadow'"))


def d_rate():
    reset(); stub(poly_payload())
    E.pm_poly_read("nba", NOW)
    E.pm_poly_read("nhl", NOW + 3)
    ok("D a second read inside the gap makes no request", len(CALLS) == 1, len(CALLS))
    E.pm_poly_read("nhl", NOW + E.PMS["gap"] + 1)
    ok("D after the gap it reads again", len(CALLS) == 2, len(CALLS))
    ok("D the pass period is minutes, not seconds", E.PMS["every"] >= 180 and E.PMS["timeout"] <= 10 and E.PMS["gap"] >= 5)
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    m = re.search(r"def pm_shadow_loop\(odds, every=(\d+)\)", w)
    ok("D the watcher loop sleeps at least three minutes between passes", m and int(m.group(1)) >= 180)
    pas = w.split("def pm_shadow_pass")[1].split("def pm_shadow_loop")[0]
    ok("D the Polymarket read happens outside the odds lock (not in the locked pass, in the loop)",
       "pm_poly_read" not in pas.split("with odds.lock")[1] and "pm_poly_read" in w.split("def pm_shadow_loop")[1].split("# ----")[0])
    ok("D every cheap gate comes before the lock is taken",
       all(pas.index(g) < pas.index("with odds.lock") for g in ("shared_flag", "POLY_TAGS", "hasattr")) and "odds.soonest" in pas)


def e_unread():
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    a = src.index("# ================================================================ Polymarket price shadow (record only)")
    b = src.index("def store_open(path=None):")
    blk = src[a:b]
    outside = src.replace(blk, "")
    ok("E the engine outside the block never mentions the table or its functions", not re.search(r"pm_shadow|pm_poly_read|PMS\b|_pms_", outside))
    ok("E poly_games callers outside are unchanged (the free lines pass neither timeout nor headers)",
       len(re.findall(r"poly_games\(", outside)) >= 1 and not re.search(r"poly_games\([^)]*(timeout|headers)", outside.split("def poly_games")[1][2000:]))
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    loop = w[w.index("PMS_NEAR = "):w.index("# ---------------------------------------------------------------- dev Mac log reading")]
    wout = w.replace(loop, "")
    ok("E the watcher outside the loop (and its one thread start) never mentions the table", not re.search(r"pm_shadow|pm_poly|PMS\b", wout.replace(
        'threading.Thread(target=pm_shadow_loop, args=(odds,), daemon=True, name="pmshadow").start()', "")))
    ok("E the web app files never mention it", not any(re.search(r"pm_shadow|polymarket_shadow", open(os.path.join(dp, f), errors="ignore").read())
                                                      for dp, _, fs in os.walk(os.path.join(REPO, "watcher", "spa")) for f in fs))
    ok("E inside the block only the resolver's lookup and the prune's own subquery read the table",
       len(re.findall(r"select[^\"']*from pm_shadow", blk, re.I)) == 2)
    ok("E it never writes another table", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes)", blk, re.I))
    ok("E no dollar or account-amount words in the block", not re.search(r"dollar|usd|balance|\$|wallet|api_key|secret", blk, re.I))
    ok("E the block has no POST and no signing", not re.search(r"requests\.post|\.post\(|_signed|kalshi_send|accept_offer", blk))


def f_resolve():
    reset(); stub(poly_payload())
    E.pm_shadow_run("nba", games(), SNAP, NOW)
    seen = []
    real = E.fetch_results
    E.fetch_results = lambda tk: (seen.append(list(tk)) or {EV + "-LAL": "yes"})
    try:
        too_soon = E.pm_shadow_resolve(NOW + 600)
        n = E.pm_shadow_resolve(NOW + 6 * 3600)
    finally:
        E.fetch_results = real
    ok("F nothing is asked for a game that cannot be over", too_soon == 0 and len(seen) == 1)
    ok("F a settled yes marks the row 1", n == 1 and rows()[0]["result"] == 1, rows())
    E.store_x("update pm_shadow set result=null")
    E.fetch_results = lambda tk: {EV + "-LAL": "no"}
    try:
        E.pm_shadow_resolve(NOW + 6 * 3600)
    finally:
        E.fetch_results = real
    ok("F a settled no marks the row 0", rows()[0]["result"] == 0)


def g_report():
    spec2 = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "polymarket_gap_report.py"))
    R = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(R)
    p = os.path.join(tempfile.mkdtemp(), "r.db")
    con = sqlite3.connect(p)
    con.execute("create table pm_shadow(id integer primary key, ts real, league text, event text, ticker text, team text, "
                "kalshi real, poly real, sharp real, mins real, result integer)")
    data = [("nba", "E1", "T1", "A", 0.50, 0.55, 0.52, 60.0, 1),      # gap .05, fee(.525)=.0696*.249375=.01736 -> beyond
            ("nba", "E2", "T2", "B", 0.40, 0.41, 0.40, 50.0, 0),      # gap .01 -> inside the fee
            ("nhl", "E3", "T3", "C", 0.70, 0.60, None, 30.0, None)]   # gap .10 -> beyond, unsettled
    for i, d in enumerate(data):
        con.execute("insert into pm_shadow(ts, league, event, ticker, team, kalshi, poly, sharp, mins, result) values(?,?,?,?,?,?,?,?,?,?)",
                    (NOW + i,) + d)
    con.commit(); con.close()
    before = open(p, "rb").read()
    res = R.analyse(R.load(p), 0.0174, 0.0)
    a = res["all"]
    ok("G rows and games counted", res["rows"] == 3 and res["games"] == 3)
    ok("G average gap is (0.05+0.01+0.10)/3", abs(a["avg_gap"] - 0.16 / 3) < 1e-9, a["avg_gap"])
    ok("G two of three are beyond the fee-adjusted threshold", a["beyond_fee"] == 2, a)
    ok("G the fee shape is about 1.74 cents at 50c and falls away from it", abs(R.fee(0.5, 0.0174) - 0.0174) < 1e-9 and R.fee(0.9, 0.0174) < 0.0174)
    big = R.analyse(R.load(p), 0.10, 0.0)["all"]["beyond_fee"]
    ok("G a bigger fee parameter can only lower the count", big <= a["beyond_fee"], big)
    ok("G per league blocks", set(res["leagues"]) == {"nba", "nhl"} and res["leagues"]["nba"]["beyond_fee"] == 1)
    br = a["brier"]
    ok("G settled scoring uses finished games only (2)", a["settled"] == 2)
    ok("G Brier Kalshi", abs(br["kalshi"] - ((0.5 - 1) ** 2 + (0.4 - 0) ** 2) / 2) < 1e-9, br)
    ok("G Brier Polymarket", abs(br["polymarket"] - ((0.55 - 1) ** 2 + (0.41 - 0) ** 2) / 2) < 1e-9, br)
    ok("G Brier sharp", abs(br["sharp"] - ((0.52 - 1) ** 2 + (0.40 - 0) ** 2) / 2) < 1e-9, br)
    txt = R.render(res, 0.0174, 0.0)
    ok("G the text has no dollar sign and names the promotion as not assumed", "$" not in txt and "not assumed" in txt, txt)
    ok("G an empty table prints a plain line", "No rows yet" in R.render(R.analyse([]), 0.0174, 0.0))
    ok("G the file is byte-identical after the report (read-only)", open(p, "rb").read() == before)
    ok("G a missing table is a clean message, exit 1", R.main(["--db", os.path.join(tempfile.mkdtemp(), "none.db")]) == 1)
    try:
        con = sqlite3.connect("file:" + p + "?mode=ro", uri=True); con.execute("delete from pm_shadow"); ro = False
    except sqlite3.OperationalError:
        ro = True
    ok("G read-only opening cannot write (the tool's own mode)", ro)
    src = open(os.path.join(REPO, "tools", "polymarket_gap_report.py")).read()
    ok("G the tool opens mode=ro and makes no request", "mode=ro" in src and not re.search(r"requests|urllib|socket|insert|update |delete |create ", src, re.I))


def h_gating():
    import types
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    src = w[w.index("PMS_NEAR = "):w.index("def pm_shadow_loop")]
    ns = {"time": __import__("time"), "requests": E.requests}
    exec(src, ns)
    cnt = {"lock": 0, "fetch": 0, "held": 0, "bad": [], "series": []}

    class Lock:
        def __enter__(self):
            cnt["lock"] += 1
            cnt["held"] += 1

        def __exit__(self, *a):
            cnt["held"] -= 1
            return False

    def net(what):                       # every Kalshi / Polymarket read goes through here
        if cnt["held"]:
            cnt["bad"].append(what)      # a network read while the odds lock is held: the test must FAIL

    def mk(flag=True, soon=None, tags=("nba", "nhl"), series="KXNBAGAME"):
        cnt.update(lock=0, fetch=0, held=0, bad=[], series=[])

        def fetch_series(ser, pause_429=False):
            net("fetch_series")
            cnt["fetch"] += 1
            cnt["series"].append(ser)
            return [{"t": ser}]

        def fetch_markets():
            net("fetch_markets")
            return {}
        odds = types.SimpleNamespace(lock=Lock(), get=lambda c, k, cached=False: {}, soonest=lambda snap: soon)
        H = types.SimpleNamespace(shared_flag=lambda k: flag, POLY_TAGS={t: 1 for t in tags},
                                  LEAGUES={t: {"series": series} for t in ("nba", "nhl", "ahl")},
                                  fetch_series_raw=fetch_series, fetch_markets=fetch_markets,
                                  week_games=lambda m: ({"n": len(m)}, 0, 0), attach_fair=lambda g, b: None,
                                  load_book_state=lambda s: {}, pm_shadow_plan=lambda g, s: [{"x": 1}],
                                  pm_poly_read=lambda c: [])
        return odds, H
    now = 1_000_000.0
    odds, H = mk(soon=now + 3600)
    ok("H a near game in a tagged league plans (two short locks, one fetch)", ns["pm_shadow_pass"](odds, H, "nba", now) == [{"x": 1}] and cnt["lock"] == 2 and cnt["fetch"] == 1, cnt)
    ok("H NO Kalshi/Polymarket read happens while the odds lock is held", cnt["bad"] == [] and cnt["held"] == 0, cnt)
    odds, H = mk(soon=now + 3600, series="KXNBAGAME,KXNBASPREAD")
    ns["pm_shadow_pass"](odds, H, "nba", now)
    ok("H a comma-separated series is read one series at a time, off the lock", cnt["series"] == ["KXNBAGAME", "KXNBASPREAD"] and cnt["bad"] == [], cnt)
    # self-check: a pass that DID fetch under the lock would be caught by this harness
    odds, H = mk(soon=now + 3600)
    with odds.lock:
        H.fetch_series_raw("X")
    ok("H (self-check) the harness flags a fetch made under the lock", cnt["bad"] == ["fetch_series"], cnt)
    odds, H = mk(soon=now + 3600)
    ok("H a league with no Polymarket tag (ahl): no lock, no fetch", ns["pm_shadow_pass"](odds, H, "ahl", now) == [] and cnt["lock"] == 0 and cnt["fetch"] == 0, cnt)
    odds, H = mk(flag=False, soon=now + 3600)
    ok("H kill switch false: no lock, no fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and cnt["lock"] == 0 and cnt["fetch"] == 0, cnt)
    odds, H = mk(soon=now + 9 * 3600)
    ok("H a game more than a few hours away: no Kalshi fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and cnt["fetch"] == 0, cnt)
    odds, H = mk(soon=None)
    ok("H no game at all: no fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and cnt["fetch"] == 0, cnt)
    odds, H = mk(soon=now + 3600)
    del H.pm_shadow_plan
    ok("H an old engine without the recorder: nothing, no lock", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and cnt["lock"] == 0, cnt)
    odds, H = mk(soon=now + 3600)
    flags = iter([True, False])
    H.shared_flag = lambda k: next(flags)
    a = ns["pm_shadow_pass"](odds, H, "nba", now)
    b = ns["pm_shadow_pass"](odds, H, "nhl", now)
    ok("H the switch is read per league (second league stops once saved false)", a and not b and cnt["fetch"] == 1, cnt)
    pas = w.split("def pm_shadow_pass")[1].split("def pm_shadow_loop")[0]
    blocks = []                           # the body of each "with odds.lock:" (the lines indented deeper than it)
    lines = pas.split("\n")
    for i, ln in enumerate(lines):
        if ln.strip().startswith("with odds.lock"):
            ind = len(ln) - len(ln.lstrip())
            body = []
            for nx in lines[i + 1:]:
                if nx.strip() and len(nx) - len(nx.lstrip()) <= ind:
                    break
                body.append(nx)
            blocks.append("\n".join(body))
    ok("H source: no with-odds.lock block of the pass mentions fetch_ or requests",
       len(blocks) == 2 and not any("fetch_" in b or "requests" in b or "price_seen" in b or "prop_shadow" in b or "pm_poly_read" in b for b in blocks))


def i_switch_file():
    reset(True); stub(poly_payload())
    mp = os.path.join(tempfile.mkdtemp(), "saved.json")
    old = E.MAIN_SAVED
    E.MAIN_SAVED = mp
    try:
        open(mp, "w").write(json.dumps({"polymarket_shadow": False}))
        ok("I a saved false in the shared settings file stops the recorder (CFG still true)",
           not E._pms_on() and E.pm_shadow_run("nba", games(), SNAP, NOW) == 0 and not CALLS and rows() == [])
        open(mp, "w").write(json.dumps({"polymarket_shadow": True}))
        ok("I a saved true runs it", E._pms_on() and E.pm_shadow_run("nba", games(), SNAP, NOW) == 1)
    finally:
        E.MAIN_SAVED = old


def j_nits():
    reset(); stub(poly_payload(("Lakers", "Spurs")))
    ok("J the Polymarket game must match both teams (Lakers v Spurs is not Lakers v Celtics)", E.pm_shadow_run("nba", games(), SNAP, NOW) == 0 and rows() == [])
    reset(); stub(poly_payload(("Celtics", "Lakers"), ("0.40", "0.60")))
    ok("J the reversed order still matches", E.pm_shadow_run("nba", games(), SNAP, NOW) == 1)
    ok("J the prune has an index on ts", bool(E.store_rows("select name from sqlite_master where name='pm_shadow_ts'")))


def k_resolve_order():
    reset(); E._pms_tables()

    def ins(tk, ts, mins):
        E.store_x("insert into pm_shadow(ts, league, event, ticker, team, kalshi, poly, sharp, mins, result) values(?,?,?,?,?,?,?,?,?,null)",
                  (ts, "nba", "E" + tk, tk, "T", 0.5, 0.5, None, mins))
    ins("OLD", NOW - 20 * 3600, 60)
    ins("MID", NOW - 10 * 3600, 60)
    ins("NEW", NOW - 6 * 3600, 60)
    ins("FUT", NOW - 6 * 3600, 900)           # written long ago but kicks off 9h after the write: not over yet
    seen = []
    real = E.fetch_results
    E.fetch_results = lambda tk: (seen.append(list(tk)) or {})
    try:
        E.pm_shadow_resolve(NOW, limit=2)
    finally:
        E.fetch_results = real
    ok("K newest first, a limit of 2 asks NEW and MID, never OLD", seen and seen[0] == ["NEW", "MID"], seen)
    ok("K a game whose kickoff (not write time) is under 4h ago is not asked", all("FUT" not in x for x in seen), seen)
    E.fetch_results = lambda tk: {"NEW": "yes", "MID": "no"}
    try:
        n = E.pm_shadow_resolve(NOW, limit=10)
    finally:
        E.fetch_results = real
    res = {r["ticker"]: r["result"] for r in rows()}
    ok("K settled rows are 1/0 and counted", n == 2 and res["NEW"] == 1 and res["MID"] == 0, res)
    ins("VOID", NOW - 5 * 86400, 60)
    E.fetch_results = lambda tk: {}
    try:
        n2 = E.pm_shadow_resolve(NOW, limit=10)
    finally:
        E.fetch_results = real
    res = {r["ticker"]: r["result"] for r in rows()}
    ok("K never-settled after 3 days is a void with its own value (-1), not counted as settled", res["VOID"] == -1 and n2 == 0 and res["FUT"] is None, res)


def l_nits():
    # item 2: a plan only covers games inside the near window, so a week's slate cannot fill the table
    far = games()
    far["KXNBAGAME-26NOV30FARAWAY"] = copy.deepcopy(far[EV])
    for x in far["KXNBAGAME-26NOV30FARAWAY"]:
        x["ticker"] = x["ticker"] + "F"
    E.KICKOFF["KXNBAGAME-26NOV30FARAWAY"] = iso(NOW + 3 * 86400)
    plan = E.pm_shadow_plan(far, SNAP, NOW)
    ok("L only the game inside the near window is planned (a game 3 days out is not)",
       [p["event"] for p in plan] == [EV], [p["event"] for p in plan])
    ok("L the window is the same 4 h as the watcher's PMS_NEAR", E.PMS["near"] == 4 * 3600)
    # item 3: a back-off after a rate limit / HTTP error, none for other errors
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    src = w[w.index("PMS_BACKOFF = "):w.index("def pm_shadow_pass")]
    ns = {"requests": E.requests}
    exec(src, ns)

    class R:
        status_code = 429
    he = E.requests.exceptions.HTTPError("429", response=R())
    ok("L a 429 / HTTP error backs off", ns["pm_backoff_secs"](he) == ns["PMS_BACKOFF"] > 0)
    ok("L a connection error backs off", ns["pm_backoff_secs"](E.requests.exceptions.ConnectionError()) > 0)
    ok("L a non-network error does not", ns["pm_backoff_secs"](ValueError("x")) == 0)
    loop = w.split("def pm_shadow_loop")[1].split("# ----")[0]
    ok("L the loop sleeps pm_backoff_secs(err) in its per-league except", "time.sleep(pm_backoff_secs(err))" in loop)
    # item 4: the first look reads the held snapshot (cached=True)
    pas = w.split("def pm_shadow_pass")[1].split("def pm_shadow_loop")[0]
    ok("L the pass's first odds.get is cached=True", 'odds.get(code, "", cached=True)' in pas)


for n, f in (("a", a_values), ("b", b_swallow), ("c", c_switch), ("d", d_rate), ("e", e_unread), ("f", f_resolve), ("g", g_report), ("h", h_gating), ("i", i_switch_file), ("j", j_nits), ("k", k_resolve_order), ("l", l_nits)):
    section(n, f)
