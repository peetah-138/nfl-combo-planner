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
    ok("D the loop reads Polymarket outside the odds lock", re.search(r"with odds\.lock:.*?plan = H\.pm_shadow_plan\(games, snap\)\n\s+if plan:", w, re.S)
       and "pm_poly_read" in w.split("def pm_shadow_loop")[1].split("# ----")[0])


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
    loop = re.search(r"def pm_shadow_loop.*?\n\n\n", w, re.S).group(0)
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
        n = E.pm_shadow_resolve(NOW + 5 * 3600)
    finally:
        E.fetch_results = real
    ok("F nothing is asked for a game that cannot be over", too_soon == 0 and len(seen) == 1)
    ok("F a settled yes marks the row 1", n == 1 and rows()[0]["result"] == 1, rows())
    E.store_x("update pm_shadow set result=null")
    E.fetch_results = lambda tk: {EV + "-LAL": "no"}
    try:
        E.pm_shadow_resolve(NOW + 5 * 3600)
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


for n, f in (("a", a_values), ("b", b_swallow), ("c", c_switch), ("d", d_rate), ("e", e_unread), ("f", f_resolve), ("g", g_report)):
    section(n, f)
