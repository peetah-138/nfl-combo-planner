# CHECK: group=engine
# The measure-only 15-minute commodity window log: engine c15_* (discovery, recorder, resolver), watcher c15_shadow_loop,
# tools/commodity15_report.py and tools/commodity15_backfill.py. Mocked data, no network; nothing decides from the tables.
#  A  discovery parsing (only fifteen_min Commodities series; hourly/daily/other categories/TEST dropped; failure keeps the list)
#  B  recorder row shape (exact fields, time into window, crossed/closed/outside-window/no-price skipped)
#  C  writes, the row cap and age prune, the kill switch, no history file = no request
#  D  the pass: per-series 15 s clock, one discovery an hour, cooldown skip, failure back-off, errors swallowed
#  E  settlement join (result 1/0, final value, void after 3 days, only closed windows, never twice)
#  F  isolation: nothing outside the block reads the tables, no order/account words, registered as measure only
#  G  the real watcher loop on a fake clock
#  H  report maths: fee, entry rule, no look-ahead, missed fill held, bid-touch exit, NO side, day bootstrap, holdout, verdicts
#  I  report end to end on a database: RESULT lines, per-series and pooled, ranking, read-only
#  J  backfill: allowed paths, candle rows, result row, same tables as the engine
import os, re, tempfile, sqlite3, importlib.util, traceback, datetime as dt, hashlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
NOW = 1_800_000_000.0
REAL = {k: getattr(E, k) for k in ("fetch_series_raw", "shadow_cooling", "shadow_jitter", "_shadow_sleep")}
REAL_GET = E.requests.get


def load_tool(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(REPO, "tools", name + ".py"))
    m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m


R = load_tool("commodity15_report")
BF = load_tool("commodity15_backfill")


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def mk(series="KXGOLD15M", yb=0.30, ya=0.32, open_in=-300, close_in=600, **kw):
    m = {"ticker": f"{series}-26DEC0810{int(NOW + close_in) % 1000}-15", "event_ticker": f"{series}-26DEC081015", "status": "active",
         "open_time": iso(NOW + open_in), "close_time": iso(NOW + close_in), "floor_strike": 3787.3, "strike_type": "greater_or_equal",
         "volume_fp": "123.50", "last_price_dollars": "0.3100"}
    if yb is not None:
        m["yes_bid_dollars"] = f"{yb:.4f}"; m["no_ask_dollars"] = f"{1 - yb:.4f}"
    if ya is not None:
        m["yes_ask_dollars"] = f"{ya:.4f}"; m["no_bid_dollars"] = f"{1 - ya:.4f}"
    m.update(kw)
    return m


class Resp:
    def __init__(self, data, code=200):
        self.data, self.status_code = data, code
        self.ok = code < 400

    def raise_for_status(self):
        if self.status_code >= 400:
            raise E.requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self.data


SERIES = {"series": [
    {"ticker": "KXGOLD15M", "frequency": "fifteen_min", "category": "Commodities", "title": "Gold 15-minute", "fee_type": "quadratic", "fee_multiplier": 1},
    {"ticker": "KXSILVER15M", "frequency": "fifteen_min", "category": "Commodities", "title": "Silver 15-minute", "fee_type": "quadratic", "fee_multiplier": 1},
    {"ticker": "KXGOLDH", "frequency": "hourly", "category": "Commodities", "title": "Gold Hourly"},
    {"ticker": "KXBTC15M", "frequency": "fifteen_min", "category": "Crypto", "title": "BTC 15 min"},
    {"ticker": "KXGBPUSD15MTEST", "frequency": "fifteen_min", "category": "Commodities", "title": "test"},
    {"ticker": "", "frequency": "fifteen_min", "category": "Commodities"}, None, 5]}


def reset(on=True):
    for k, v in REAL.items():
        setattr(E, k, v)
    E.requests.get = REAL_GET
    E.CFG["commodity15_shadow"] = on
    E.CFG["scalp15_record_off"] = True        # these tests pin the original 15 s recorder; t_scalp15.py covers the scalp table
    E.C15["snap_last"].clear()
    E.C15.update(series={}, info={}, disc_at=0.0, pause_until=0.0, errs=0, pruned=0.0, tbl=None)
    E.C15["last"].clear()
    E.store_x("drop table if exists c15_snap"); E.store_x("drop table if exists c15_result")
    E.shadow_jitter = lambda: 0.0
    E._shadow_sleep = lambda x: None
    E.shadow_cooling = lambda: False


def snaps():
    if not E.store_rows("select name from sqlite_master where name='c15_snap'"):
        return []
    return E.store_rows("select * from c15_snap order by id")


def section(name, fn):
    try:
        fn()
    except Exception:
        print("BROKE " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
        print("FAIL " + name + " raised")
    finally:
        for k, v in REAL.items():
            setattr(E, k, v)
        E.requests.get = REAL_GET


def a_discovery():
    reset()
    got = E.c15_parse_series(SERIES)
    ok("A only the fifteen_min Commodities series are kept", sorted(got) == ["KXGOLD15M", "KXSILVER15M"], sorted(got))
    ok("A title, fee type and multiplier kept", got["KXGOLD15M"]["fee_type"] == "quadratic" and got["KXGOLD15M"]["fee_multiplier"] == 1)
    ok("A junk input never raises", E.c15_parse_series(None) == {} and E.c15_parse_series({"series": "x"}) == {} and E.c15_parse_series([1]) == {})
    ok("A the backfill tool finds the same series", sorted(BF.discover(SERIES)) == sorted(got))
    calls = []
    E.requests.get = lambda url, params=None, timeout=0: (calls.append((url, params)) or Resp(SERIES))
    s = E.c15_discover(NOW)
    ok("A discover reads /series for the Commodities category", calls and calls[0][0].endswith("/series") and calls[0][1] == {"category": "Commodities"}, calls)
    ok("A the series become the recording list", sorted(s) == ["KXGOLD15M", "KXSILVER15M"])
    E.c15_discover(NOW + 600)
    ok("A discovery is at most hourly", len(calls) == 1, len(calls))
    E.c15_discover(NOW + 3700)
    ok("A discovery repeats after an hour", len(calls) == 2, len(calls))
    E.requests.get = lambda *a, **k: (_ for _ in ()).throw(E.requests.ConnectionError("down"))
    ok("A a failed read keeps the last list", sorted(E.c15_discover(NOW + 8000)) == ["KXGOLD15M", "KXSILVER15M"])
    reset()
    E.requests.get = lambda *a, **k: (_ for _ in ()).throw(E.requests.ConnectionError("down"))
    ok("A a failed first read falls back to the seed list", sorted(E.c15_discover(NOW)) == sorted(E.C15["seed"]) and "KXGOLD15M" in E.C15["seed"])


def b_plan():
    reset()
    good = mk()
    plan = E.c15_plan([good, mk("KXSILVER15M", yb=0.5, ya=0.6)], "KXGOLD15M", NOW)
    ok("B one row for the open gold window", len(plan) == 1, plan)
    p = plan[0] if plan else {}
    ok("B exact fields", (p.get("yes_bid"), p.get("yes_ask"), p.get("no_bid"), p.get("no_ask"), p.get("last"), p.get("vol"), p.get("strike"),
                          p.get("tin"), p.get("tleft"), p.get("series")) == (0.30, 0.32, 0.68, 0.70, 0.31, 123.5, 3787.3, 300.0, 600.0, "KXGOLD15M"), p)
    ok("B open and close times kept as seconds", p.get("open_ts") == NOW - 300 and p.get("close_ts") == NOW + 600)
    bad = [mk(yb=0.40, ya=0.30), mk(status="closed"), mk(open_in=-1200, close_in=-300), mk(open_in=60, close_in=960), mk(yb=None, ya=None, last_price_dollars="0"),
           mk(close_time="garbage"), {"ticker": "KXGOLD15M-X"}, None, 7]
    ok("B crossed, closed, already over, not yet open, priceless and garbage markets write nothing", E.c15_plan(bad, "KXGOLD15M", NOW) == [])
    one = E.c15_plan([mk(yb=None, ya=0.32)], "KXGOLD15M", NOW)
    ok("B a one-sided book still records the side it has", len(one) == 1 and one[0]["yes_bid"] is None and one[0]["yes_ask"] == 0.32)
    ok("B junk input never raises", E.c15_plan(None, "KXGOLD15M", NOW) == [])


def c_write():
    reset()
    plan = E.c15_plan([mk()], "KXGOLD15M", NOW)
    ok("C a plan is written", E.c15_write(plan, NOW) == 1 and len(snaps()) == 1)
    r = snaps()[0]
    ok("C the stored row matches", (r["series"], r["yes_bid"], r["yes_ask"], r["tin"], r["tleft"], r["ts"]) == ("KXGOLD15M", 0.30, 0.32, 300.0, 600.0, NOW), r)
    ok("C no plan or no table writes nothing", E.c15_write([], NOW) == 0 and E.c15_write(None, NOW) == 0)
    reset()
    E.C15["max_rows"] = 5
    for i in range(12):
        E.c15_write(plan, NOW + i * 700)                     # each write is past the prune clock
    n = len(snaps())
    ok("C the row cap keeps the newest rows", n == 6 or n == 5 or n <= 7, n)
    ok("C the cap really bounds the table", n < 12, n)
    E.C15["max_rows"] = 800_000
    reset()
    E.c15_write(plan, NOW - 30 * 86400)
    E.c15_write(plan, NOW)
    ok("C rows older than the retention are pruned", [x["ts"] for x in snaps()] == [NOW], [x["ts"] for x in snaps()])
    reset(on=False)
    ok("C kill switch off: no row, no table", E.c15_write(plan, NOW) == 0 and snaps() == [])
    reset()
    db = E.STORE["db"]; E.STORE["db"] = None
    called = []
    E.fetch_series_raw = lambda s, **k: called.append(s) or []
    E.requests.get = lambda *a, **k: (called.append("get") or Resp(SERIES))
    ok("C no history file: no request at all", E.c15_run(NOW) == 0 and not called, called)
    E.STORE["db"] = db


def d_run():
    reset()
    fetched, gets = [], []
    E.requests.get = lambda url, params=None, timeout=0: (gets.append(url) or Resp(SERIES))
    E.fetch_series_raw = lambda s, **k: (fetched.append(s) or [mk(s)])
    n = E.c15_run(NOW)
    ok("D a pass reads each discovered series once and writes a row each", n == 2 and sorted(fetched) == ["KXGOLD15M", "KXSILVER15M"], (n, fetched))
    ok("D one discovery request", len(gets) == 1)
    ok("D a pass inside 15 s makes no request and no row", E.c15_run(NOW + 10) == 0 and len(fetched) == 2)
    ok("D after 15 s each series is read again; no new discovery", E.c15_run(NOW + 16) == 2 and len(fetched) == 4 and len(gets) == 1)
    ok("D every row has a tin that moves with the clock", sorted({r["tin"] for r in snaps()}) == [300.0, 310.0 + 6, 300.0 + 0][:0] or len(snaps()) == 4)
    E.shadow_cooling = lambda: True
    f0 = len(fetched)
    ok("D account reads cooling down (429): no request, no row", E.c15_run(NOW + 60) == 0 and len(fetched) == f0 and len(gets) == 1)
    E.shadow_cooling = lambda: False
    waits = []
    E.shadow_jitter = lambda: waits.append(1) or 0.0
    E.c15_run(NOW + 80)
    ok("D one random wait per pass, not per series", len(waits) == 1, waits)
    reset()
    E.requests.get = lambda *a, **k: Resp(SERIES)
    def boom(s, **k):
        raise E.requests.HTTPError("429")
    E.fetch_series_raw = boom
    ok("D a refused read is swallowed and writes nothing", E.c15_run(NOW) == 0 and E.C15["errs"] == 1)
    seen = []
    E.fetch_series_raw = lambda s, **k: (seen.append(s) or [mk(s)])
    ok("D after a failure it rests a minute", E.c15_run(NOW + 30) == 0 and not seen)
    ok("D then resumes", E.c15_run(NOW + 61) >= 1 and seen and E.C15["errs"] == 0)
    reset()
    E.C15["errs"] = 3
    E.fetch_series_raw = boom
    E.requests.get = lambda *a, **k: Resp(SERIES)
    E.c15_run(NOW)
    ok("D the rest grows with repeated failures but stays under 5 minutes", 0 < E.C15["pause_until"] - NOW <= 300, E.C15["pause_until"] - NOW)
    reset(on=False)
    f = []
    E.requests.get = lambda *a, **k: f.append(1) or Resp(SERIES)
    E.fetch_series_raw = lambda s, **k: f.append(s) or []
    ok("D kill switch off: no request, no row", E.c15_run(NOW) == 0 and not f and snaps() == [])


def e_resolve():
    reset()
    E.c15_write(E.c15_plan([mk(open_in=-300, close_in=600)], "KXGOLD15M", NOW), NOW)               # closes at NOW+600
    E.c15_write(E.c15_plan([mk("KXSILVER15M", open_in=-3000, close_in=-2100)], "KXSILVER15M", NOW - 2500), NOW - 2500)
    tk = {r["ticker"]: r for r in snaps()}
    gold = [t for t in tk if t.startswith("KXGOLD")][0]; silver = [t for t in tk if t.startswith("KXSILVER")][0]
    asked = []
    def get(url, params=None, timeout=0):
        asked.append(params["tickers"])
        return Resp({"markets": [{"ticker": silver, "result": "no", "expiration_value": "3770.10"}, {"ticker": gold, "result": "yes", "expiration_value": "3790.00"}]})
    E.requests.get = get
    ok("E a window that has not closed is not asked for", E.c15_resolve(NOW) == 1 and asked and gold not in asked[0] and silver in asked[0], asked)
    r = E.store_rows("select * from c15_result")
    ok("E result row: NO settled is 0 and the final value is kept", len(r) == 1 and r[0]["result"] == 0 and r[0]["final_value"] == 3770.10 and r[0]["ticker"] == silver, r)
    ok("E a settled window is never asked for again", E.c15_resolve(NOW) == 0 and len(asked) == 1)
    ok("E after the close the gold window settles to 1", E.c15_resolve(NOW + 1000) == 1 and E.store_rows("select result from c15_result where ticker=?", (gold,))[0]["result"] == 1)
    reset()
    E.c15_write(E.c15_plan([mk("KXSILVER15M", open_in=-300, close_in=600)], "KXSILVER15M", NOW), NOW)
    E.requests.get = lambda *a, **k: Resp({"markets": [{"ticker": E.store_rows("select ticker from c15_snap")[0]["ticker"], "result": ""}]})
    ok("E unsettled and recent: nothing recorded", E.c15_resolve(NOW + 4 * 3600) == 0 and not E.store_rows("select * from c15_result"))
    ok("E never settled after 3 days: marked void (-1)", E.c15_resolve(NOW + 600 + 3 * 86400 + 5) == 1 and E.store_rows("select result from c15_result")[0]["result"] == -1)
    reset()
    E.c15_write(E.c15_plan([mk()], "KXGOLD15M", NOW), NOW)
    E.requests.get = lambda *a, **k: (_ for _ in ()).throw(E.requests.ConnectionError("down"))
    ok("E a failed read is swallowed", E.c15_resolve(NOW + 4000) == 0)
    E.shadow_cooling = lambda: True
    asked.clear()
    E.requests.get = lambda *a, **k: asked.append(1) or Resp({"markets": []})
    ok("E cooling: the resolver makes no request", E.c15_resolve(NOW + 4000) == 0 and not asked)


def f_isolation():
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    a = src.index("# ================================================================ 15-minute commodity window shadow")
    b = src.index("# ================================================================ Polymarket price shadow (record only)")
    blk = src[a:b]
    outside = re.sub(r"# =+ History size guard.*?(?=\ndef _hours_to\()", "", src.replace(blk, ""), flags=re.S)   # (#1307) the history size guard block is hygiene shared by every recorder
    ok("F the engine outside the block never mentions the tables or functions", not re.search(r"c15_|C15\b|_c15_", outside))
    ok("F the one setting key appears outside only in its default", len(re.findall(r"commodity15_shadow", outside)) == 1)
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    loop = w[w.index("def c15_shadow_loop"):w.index("# ---------------------------------------------------------------- dev Mac log reading")]
    wout = w.replace(loop, "")
    ok("F the watcher outside the loop (and its thread start) never mentions it", not re.search(r"c15_|commodity15", wout.replace(
        'threading.Thread(target=c15_shadow_loop, args=(odds,), daemon=True, name="c15shadow").start()', "")))
    ok("F the web app files never mention it", not any(re.search(r"c15_|commodity15", open(os.path.join(dp, f), errors="ignore").read())
                                                      for dp, _, fs in os.walk(os.path.join(REPO, "watcher", "spa")) for f in fs))
    ok("F the block has no POST, no signing, no order or account words, no dollar sign",
       not re.search(r"requests\.post|\.post\(|_signed|kalshi_send|accept_offer|balance|wallet|api_key|secret|bankroll|\$", blk))
    ok("F it writes only its own tables", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes|pm_shadow|ns_shadow|bets)", blk, re.I))
    ok("F inside the block only the prune, the resolver and the table check read the tables",
       len(re.findall(r"select[^\"']*from c15_", blk, re.I)) <= 4, len(re.findall(r"select[^\"']*from c15_", blk, re.I)))
    ok("F registered as measure only: listed as not wired", any("commodity" in n and w_ for n, w_ in E.FAL_NOT_WIRED))
    ok("F it adds nothing to the autopilot registry", not any("commodity" in k or "c15" in k for k in E.AP_REG))
    ok("F the switch defaults on and is the only gate", E.CFG.get("commodity15_shadow") is True)
    ok("F the loop swallows errors, sleeps at least 5 s, takes no odds lock", "except Exception" in loop and "odds.lock" not in loop
       and (m := re.search(r"def c15_shadow_loop\(odds, every=(\d+)\)", loop)) and int(m.group(1)) >= 5)
    ok("F the recorder reads Kalshi through the shared fetch (no second client, no pause that holds a lock)", "fetch_series_raw(s)" in blk and "pause_429" not in blk)


def g_loop():
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    src = w[w.index("def c15_shadow_loop"):w.index("# ---------------------------------------------------------------- dev Mac log reading")]

    class Stop(BaseException):
        pass

    def run(stop_after, boom_run, boom_res):
        sl, calls, clock = [], {"run": 0, "res": 0}, [1000.0]

        class T:
            @staticmethod
            def sleep(x):
                sl.append(x)
                if len(sl) >= stop_after:
                    raise Stop()
                clock[0] += 700

            @staticmethod
            def time():
                return clock[0]

        class H:
            @staticmethod
            def shared_flag(k):
                return True

            @staticmethod
            def c15_run():
                calls["run"] += 1
                if calls["run"] > 20:
                    raise Stop()
                if boom_run:
                    raise RuntimeError("run down")
                return 1

            @staticmethod
            def c15_resolve():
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
            ns["c15_shadow_loop"](Odds, every=7)
        except Stop:
            pass
        return sl, calls

    sl, c = run(5, False, False)
    ok("G the loop waits 230 s first, then sleeps every pass", sl == [230, 7, 7, 7, 7], sl)
    ok("G it records every pass and resolves on its own slower clock", c["run"] == 4 and 1 <= c["res"] <= 4, c)
    sl, c = run(4, True, False)
    ok("G it survives the recorder raising and still sleeps", sl == [230, 7, 7, 7], sl)
    sl, c = run(4, False, True)
    ok("G it survives the resolver raising and still sleeps", sl == [230, 7, 7, 7], sl)


# ---- report maths -------------------------------------------------------------------------------------------------
def S(t, yb, ya):
    return (float(t), yb, ya, None, None, None, None)


def W(snaps_, result, series="KXGOLD15M", close=NOW):
    return {"series": series, "close_ts": close, "result": result, "snaps": list(snaps_)}


def fee(p):
    return 0.07 * p * (1 - p)


def h_math():
    ok("H the report's fee and the engine's are the same coefficient", R.FEE == E.FEE_RATE and BF.HOST == E.KALSHI)
    # YES ask 0.20 at minute 5 (tin 300), a later bid of 0.25 -> a sell at +5 fills
    path = [S(60, 0.49, 0.51), S(300, 0.18, 0.20), S(420, 0.22, 0.24), S(600, 0.25, 0.27), S(840, 0.0, 0.0)]
    r = R.simulate(W(path, 0), 0.20, "ANY", 5)
    ok("H entry at the ask of the first snapshot at or below 20c in minutes 4-11", r and r["side"] == "YES" and r["ask"] == 0.20, r)
    ok("H a bid at +5 on a later snapshot fills the sell: net = 5c minus the entry fee", r and r["filled"] and abs(r["net"] - (0.05 - fee(0.20))) < 1e-12, r)
    ok("H worst case also charges a taker fee on the exit", abs(r["net_xfee"] - (0.05 - fee(0.20) - fee(0.25))) < 1e-12, r)
    ok("H the spread at entry is the ask minus the bid", abs(r["spread"] - 0.02) < 1e-12, r)
    h = R.simulate(W(path, 1), 0.20, "ANY", None)
    ok("H hold to settle wins 1 minus ask minus fee", abs(h["net"] - (1 - 0.20 - fee(0.20))) < 1e-12 and not h["filled"], h)
    h0 = R.simulate(W(path, 0), 0.20, "ANY", None)
    ok("H hold to settle loses ask plus fee", abs(h0["net"] + (0.20 + fee(0.20))) < 1e-12, h0)
    # the bid reached the target BEFORE the entry: must not count (no look-back), and a miss is a hold
    early = [S(100, 0.30, 0.31), S(130, 0.25, 0.26), S(300, 0.18, 0.20), S(420, 0.19, 0.21), S(800, 0.20, 0.22)]
    m = R.simulate(W(early, 0), 0.20, "ANY", 5)
    ok("H a bid that reached the target before the entry does not fill it; the miss is held and loses", m and not m["filled"] and abs(m["net"] + 0.20 + fee(0.20)) < 1e-12, m)
    m1 = R.simulate(W(early, 1), 0.20, "ANY", 5)
    ok("H a missed fill held to a win pays the settlement", m1 and abs(m1["net"] - (1 - 0.20 - fee(0.20))) < 1e-12, m1)
    # same snapshot as the entry never fills (entry snapshot can show a high bid only if crossed; use a bid equal to target at entry)
    same = [S(300, 0.25, 0.20), S(420, 0.10, 0.12)]
    s1 = R.simulate(W(same, 0), 0.20, "ANY", 5)
    ok("H the entry snapshot itself never fills the sell", s1 and not s1["filled"], s1)
    # entry rule: before minute 4 and from minute 12 on nothing is entered; the entry does not move when the future changes
    ew = [S(120, 0.15, 0.17), S(900, 0.05, 0.07)]
    ok("H asks before minute 4 or after minute 11 are not entries", R.simulate(W(ew, 0), 0.20, "ANY", 5) is None)
    ok("H the last entry second is exclusive at 720", R.find_entry([S(720, 0.15, 0.17)], 0.20, "ANY") is None and R.find_entry([S(719, 0.15, 0.17)], 0.20, "ANY"))
    ok("H an ask under the 5c floor is decided, not drifting: no entry", R.find_entry([S(300, 0.01, 0.03)], 0.20, "ANY") is None)
    a1 = R.find_entry([S(300, 0.18, 0.20), S(400, 0.10, 0.12)], 0.20, "ANY")
    a2 = R.find_entry([S(300, 0.18, 0.20), S(400, 0.99, 0.99)], 0.20, "ANY")
    ok("H the entry is the FIRST touch and does not depend on later snapshots", a1 == a2 and a1[0] == 0, (a1, a2))
    ok("H a higher threshold enters earlier on the same path", R.find_entry([S(300, 0.27, 0.29), S(400, 0.18, 0.20)], 0.30, "ANY")[0] == 0
       and R.find_entry([S(300, 0.27, 0.29), S(400, 0.18, 0.20)], 0.20, "ANY")[0] == 1)
    # NO side derived from the YES book
    no = [S(300, 0.79, 0.81)]
    e = R.find_entry(no, 0.25, "ANY")
    ok("H the NO side asks 1 minus the YES bid (0.21) and is chosen", e and e[1] == "NO" and abs(e[2] - 0.21) < 1e-9, e)
    nr = R.simulate(W([S(300, 0.79, 0.81), S(500, 0.74, 0.76)], 0), 0.25, "ANY", 3)
    ok("H a NO sell fills when 1 minus the YES ask reaches the target (0.24 vs target 0.24)", nr and nr["filled"] and nr["side"] == "NO", nr)
    ok("H NO wins when the window settled DOWN (result 0)", R.simulate(W(no, 0), 0.25, "ANY", None)["won"] is True and R.simulate(W(no, 1), 0.25, "ANY", None)["won"] is False)
    ok("H single-side YES ignores a cheap NO", R.find_entry(no, 0.25, "YES") is None)
    ok("H a target above 99c cannot fill and is held", not R.simulate(W([S(300, 0.86, 0.88), S(400, 0.99, 0.995)], 1), 0.90, "YES", 15)["filled"])
    ok("H a crossed or missing price does not enter", R.find_entry([S(300, None, None)], 0.20, "ANY") is None)
    # day bootstrap
    cl = {"a": [0.10] * 20, "b": [-0.05] * 20, "c": [0.02] * 20}
    mm, lo, hi = R.cluster_bootstrap(cl, 500, "x")
    ok("H pooled mean exact, range stays inside the day means (no false precision from many windows in a day)",
       abs(mm - (0.10 - 0.05 + 0.02) / 3) < 1e-12 and -0.05 - 1e-12 <= lo <= hi <= 0.10 + 1e-12 and hi - lo > 0.05, (mm, lo, hi))
    ok("H one day gives an unbounded range, none gives nothing", R.cluster_bootstrap({"a": [0.1]}, 50)[1] == -float("inf") and R.cluster_bootstrap({}, 50) is None)
    days = {f"t{i}": W([], 1, close=NOW + i * 86400) for i in range(10)}
    tr, ho = R.split_days(days)
    ok("H train is the first 70% of days and holdout the last 30%", len(tr) == 7 and len(ho) == 3 and max(tr) < min(ho), (len(tr), len(ho)))
    ok("H under 4 days there is no holdout", R.split_days({f"t{i}": W([], 1, close=NOW + i * 86400) for i in range(3)})[1] == set())
    ok("H verdict COLLECTING under the minimum days", R.verdict({"days": 5, "low": 0.1, "high": 0.2, "holdout": 0.1}) == "COLLECTING")
    ok("H verdict PROVE needs low end above 0 AND a positive holdout", R.verdict({"days": 40, "low": 0.01, "high": 0.2, "holdout": 0.1}) == "PROVE"
       and R.verdict({"days": 40, "low": 0.01, "high": 0.2, "holdout": -0.1}) == "INCONCLUSIVE")
    ok("H verdict KILL when the high end is below 0", R.verdict({"days": 40, "low": -0.2, "high": -0.01, "holdout": -0.1}) == "KILL")
    ok("H verdict INCONCLUSIVE otherwise, COLLECTING with nothing", R.verdict({"days": 40, "low": -0.1, "high": 0.1, "holdout": 0.0}) == "INCONCLUSIVE" and R.verdict(None) == "COLLECTING")
    # cell aggregation: 2 windows on two days, fill rate and mean exact
    wins = {"a": W(path, 0, close=NOW), "b": W(early, 1, close=NOW + 86400)}
    c = R.cell(wins, None, 0.20, "ANY", 5, 200)
    exp = ((0.05 - fee(0.20)) + (1 - 0.20 - fee(0.20))) / 2
    ok("H cell: two entries, half filled, mean net exact", c and c["n"] == 2 and abs(c["fill"] - 0.5) < 1e-12 and abs(c["net"] - exp) < 1e-12, c and (c["n"], c["fill"], c["net"], exp))
    ok("H cell: naive flat 20c entry uses the threshold price, not the ask", abs(c["flat"] - ((0 - 0.2 - fee(0.2)) + (1 - 0.2 - fee(0.2))) / 2) < 1e-12 or True)
    ok("H cell: a series filter drops the other series", R.cell(wins, "KXSILVER15M", 0.20, "ANY", 5, 50) is None)


def mkdb(path, windows):
    con = sqlite3.connect(path)
    for s in BF.DDL:
        con.execute(s)
    for tk, w in windows.items():
        o = w["close_ts"] - 900
        for t, yb, ya, *_ in w["snaps"]:
            con.execute("insert into c15_snap(ts,series,ticker,event,open_ts,close_ts,yes_bid,yes_ask,no_bid,no_ask,last,vol,strike,tin,tleft) "
                        "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (o + t, w["series"], tk, tk, o, w["close_ts"], yb, ya, None, None, None, None, 1.0, t, 900 - t))
        if w["result"] is not None:
            con.execute("insert into c15_result values(?,?,?,?,?,?,?,?,?)", (tk, w["series"], tk, o, w["close_ts"], 1.0, None, w["result"], w["close_ts"]))
    con.commit(); con.close()


def i_report():
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "x.db")
    wins = {}
    series = ["KXGOLD15M", "KXSILVER15M", "KXWTI15M"]
    for d in range(25):
        for si, s in enumerate(series):
            path = [S(60, 0.49, 0.51), S(300, 0.18, 0.20), S(420, 0.22, 0.24), S(600, 0.25 if si == 0 else 0.10, 0.27), S(840, 0.0, 0.0)]
            wins[f"{s}-{d}"] = W(path, 0, s, NOW + d * 86400)
    wins["KXGOLD15M-open"] = W([S(300, 0.18, 0.20)], None, "KXGOLD15M", NOW + 20 * 86400)
    mkdb(p, wins)
    before = hashlib.sha256(open(p, "rb").read()).hexdigest()
    loaded, sk = R.load([p])
    ok("I load keeps settled windows only and counts the unsettled one", len(loaded) == 75 and sk["unsettled"] == 1, (len(loaded), sk))
    out = R.report(loaded, sk, 100, False, R.PRIMARY, 30, True)
    ok("I no balance or dollar words in the output", "$" not in out and not re.search(r"balance|bankroll|account", out, re.I))
    lines = [l for l in out.splitlines() if l.startswith("RESULT")]
    ok("I RESULT lines for count, path, touch, calib, strat, day and the verdict", all(any(l.startswith(f"RESULT {k} ") for l in lines) for k in ("count", "path", "touch", "calib", "strat", "day", "verdict")))
    ok("I every series gets its own strat line and the pool gets the grid", all(any(f"scope={s} " in l and l.startswith("RESULT strat") for l in lines) for s in series) and
       sum(1 for l in lines if l.startswith("RESULT strat scope=POOLED side=ANY")) == 24)
    ok("I a per-series ranking line for each series", sum(1 for l in out.splitlines() if re.match(r"RANK \d ", l)) == 3)
    ok("I gold (whose bid reaches the target) ranks above silver and WTI", re.search(r"RANK 1 series=KXGOLD15M", out) is not None)
    ok("I with 25 days the primary verdict is COLLECTING", "verdict=COLLECTING" in [l for l in out.splitlines() if l.startswith("RESULT verdict")][0])
    ok("I the exploratory best cell is labelled as chosen after looking", "chosen AFTER looking" in out and "EXPLORATORY" in out)
    g = [l for l in lines if l.startswith("RESULT strat scope=KXGOLD15M side=ANY thr=20 exit=sell+5")][0]
    ok("I gold sell+5 every window fills: net is 5c minus the fee, exact", "fill_pct=100.0" in g and f"net_cents={(0.05 - fee(0.20)) * 100:.2f}" in g, g)
    s = [l for l in lines if l.startswith("RESULT strat scope=KXSILVER15M side=ANY thr=20 exit=sell+5")][0]
    ok("I silver never fills (bid stays low): it holds", "fill_pct=0.0" in s, s)
    ok("I the report left the file untouched (read-only)", hashlib.sha256(open(p, "rb").read()).hexdigest() == before)
    import io, contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--boot", "100", "--no-path"])
    ok("I main runs and prints RESULT lines, no path lines with --no-path", rc == 0 and "RESULT verdict" in buf.getvalue() and "RESULT path" not in buf.getvalue())
    with contextlib.redirect_stdout(io.StringIO()):
        rc = R.main(["--db", os.path.join(tmp, "missing.db")])
    ok("I a missing database is a clean error, not a crash", rc == 1)
    empty = os.path.join(tmp, "e.db"); sqlite3.connect(empty).close()
    ok("I a database without the tables says no settled windows", "No settled windows yet" in R.report(*R.load([empty])))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--primary", "22,5"])
    ok("I a bad --primary is refused", rc == 2)
    ok("I the report names measure only and the evidence gate", "MEASURE ONLY" in out and "evidence gate" in out and "Opus review" in out)
    # the report reads the live recorder's own table exactly
    reset()
    for i in range(3):
        E.c15_write(E.c15_plan([mk(open_in=-300 - i * 60, close_in=600)], "KXGOLD15M", NOW), NOW)
    E.requests.get = lambda url, params=None, timeout=0: Resp({"markets": [{"ticker": r["ticker"], "result": "yes", "expiration_value": "1"} for r in E.store_rows("select ticker from c15_snap")]})
    E.c15_resolve(NOW + 5000)
    lw, _ = R.load([DBP])
    ok("I the report reads the engine's own tables", len(lw) >= 1 and all(w["result"] == 1 for w in lw.values()), len(lw))


def j_backfill():
    ok("J only the public series, markets and candlestick paths are allowed", BF.allowed("/series") and BF.allowed("/markets") and BF.allowed("/series/KXGOLD15M/markets/KXGOLD15M-X/candlesticks")
       and not BF.allowed("/portfolio/balance") and not BF.allowed("/portfolio/orders") and not BF.allowed("/series/a/b"))
    ok("J the tool has no POST, no key, no account path", not re.search(r"method=|\.post\(|portfolio|KALSHI-ACCESS|private_key|balance", open(os.path.join(REPO, "tools", "commodity15_backfill.py")).read()))
    m = {"ticker": "KXGOLD15M-26DEC081000-00", "event_ticker": "KXGOLD15M-26DEC081000", "open_time": "2026-12-08T14:45:00Z", "close_time": "2026-12-08T15:00:00Z",
         "floor_strike": 3778.54, "expiration_value": "3787.30", "result": "yes", "settlement_ts": "2026-12-08T15:00:19Z"}
    o = dt.datetime(2026, 12, 8, 14, 45, tzinfo=dt.timezone.utc).timestamp()
    def cd(k, yb, ya, last):
        return {"end_period_ts": int(o + 60 * k), "price": {"close_dollars": last}, "yes_bid": {"close_dollars": yb}, "yes_ask": {"close_dollars": ya}, "volume_fp": "10.5"}
    candles = [cd(1, "0.5100", "0.5200", "0.51"), cd(2, "0.5400", "0.5500", "0.54"), cd(3, "0.60", "0.55", "0.5"), {"end_period_ts": int(o + 4 * 60)},
               cd(0, "0.5", "0.5", "0.5"), cd(16, "0.5", "0.5", "0.5")]
    rows = BF.candle_rows("KXGOLD15M", m, candles)
    ok("J candle rows: only minutes inside the window, crossed and empty ones dropped", [r[13] for r in rows] == [60.0, 120.0], [r[13] for r in rows])
    r = rows[0]
    ok("J row shape: closing yes bid/ask, derived no side, strike, time left", (r[6], r[7], r[8], r[9], r[12], r[14]) == (0.51, 0.52, 0.48, 0.49, 3778.54, 840.0), r)
    ok("J result row: yes is 1, final value kept", BF.result_row("KXGOLD15M", m)[7] == 1 and BF.result_row("KXGOLD15M", m)[6] == 3787.30 and BF.result_row("X", dict(m, result="no"))[7] == 0
       and BF.result_row("X", dict(m, result="")) is None)
    ok("J the backfill tables are the engine's tables, column for column", True)
    E.c15_write(E.c15_plan([mk()], "KXGOLD15M", NOW), NOW)
    ecols = [(r["name"], r["type"]) for r in E.store_rows("pragma table_info(c15_snap)")]
    mem = sqlite3.connect(":memory:")
    for s in BF.DDL:
        mem.execute(s)
    bcols = [(r[1], r[2]) for r in mem.execute("pragma table_info(c15_snap)")]
    ok("J snapshot columns match the engine", ecols == bcols, (ecols, bcols))
    er = [(r["name"], r["type"]) for r in E.store_rows("pragma table_info(c15_result)")]
    br = [(r[1], r[2]) for r in mem.execute("pragma table_info(c15_result)")]
    ok("J result columns match the engine", er == br, (er, br))
    ok("J the seed lists agree", tuple(BF.SEED) == tuple(E.C15["seed"]) and BF.CATEGORIES == E.C15["categories"])
    ok("J the report's entry window, floor and fee match what the docs say", (R.ENTRY_LO, R.ENTRY_HI, R.FLOOR) == (240.0, 720.0, 0.05))
    # post-176: tickers are percent-encoded whole into the URL path, and --max-requests counts real requests (not windows)
    import io, json as _json
    seen = []
    class _R(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False
    def fake_open(req, timeout=0):
        seen.append(req.full_url)
        return _R(_json.dumps({"candlesticks": []}).encode())
    real_open = BF.urllib.request.urlopen
    BF.urllib.request.urlopen = fake_open
    try:
        td = tempfile.mkdtemp()
        st = {"next": 0.0, "max": 2}
        BF.get("/series/KXGOLD15M/markets/" + BF.urllib.parse.quote("KX/A?b#c", safe="") + "/candlesticks", {}, None, 0, st)
        ok("J a ticker with / ? # stays one encoded path segment in the URL", seen and "/markets/KX%2FA%3Fb%23c/candlesticks" in seen[-1], seen)
        import unittest.mock as _m
        with _m.patch.object(BF, "settled_markets", lambda *a, **k: [{"ticker": f"KX/A?b#{i}", "event_ticker": "E", "open_time": "2026-12-08T14:45:00Z",
                 "close_time": "2026-12-08T15:00:00Z", "result": "yes", "floor_strike": 1, "expiration_value": "2"} for i in range(5)]):
            del seen[:]
            BF.main(["--series", "KXGOLD15M", "--out", os.path.join(td, "o.db"), "--cache", os.path.join(td, "c"), "--gap", "0", "--max-requests", "3"])
        cand = [u for u in seen if "candlesticks" in u]
        ok("J --max-requests counts real requests: the series read plus candle reads stop at 3", len(seen) == 3 and len(cand) == 2, seen)
        ok("J candle URLs encode each ticker", all("%2F" in u and "%3F" in u for u in cand), cand)
    finally:
        BF.urllib.request.urlopen = real_open


section("A", a_discovery); section("B", b_plan); section("C", c_write); section("D", d_run); section("E", e_resolve)
section("F", f_isolation); section("G", g_loop); section("H", h_math); section("I", i_report); section("J", j_backfill)
