# CHECK: group=engine
# The measure-only shadow readers (nonsports nss_run, Polymarket pm_shadow_pass) stay out of the way of the Kalshi account
# reads (issue #168 follow-up). Mocked clock and data, no network; nothing here touches an account read, order or size.
#  A  nss_run skips its whole pass while ACCT_COOL is active (no request, no row, series stay due), and runs when it is not
#  B  jitter is bounded 0..SHADOW_JITTER_MAX and a failing sleep or random never raises
#  C  nss_run waits (jitter) before each Kalshi read, and a cooldown that starts during the wait skips that read
#  D  pm_shadow_pass skips while cooling (no lock, no fetch), runs when not, and waits with NO odds lock held
#  E  kill switches still win; an old engine without the helpers still works
import os, re, tempfile, importlib.util, traceback, types, time, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
NOW = 1_800_000_000.0
REAL_RAW, REAL_SLEEP, REAL_RAND = E.fetch_series_raw, E._shadow_sleep, E._shadow_rand


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def reset(on=True):
    E.fetch_series_raw, E._shadow_sleep, E._shadow_rand = REAL_RAW, REAL_SLEEP, REAL_RAND
    E.CFG["nonsports_shadow"] = on
    E.NSS["last"].clear()
    E.store_x("drop table if exists ns_shadow")
    E.NSS["tbl"] = None
    E.acct_cooldown_clear()


def cool():
    E.acct_cooldown_start(None)


def a_skip():
    reset()
    calls = []
    E.fetch_series_raw = lambda s, **k: calls.append(s) or []
    E._shadow_sleep = lambda s: None
    cool()
    ok("A cooling is seen", E.shadow_cooling())
    ok("A nss_run while cooling: 0 rows", E.nss_run(NOW) == 0)
    ok("A ...and no Kalshi request at all", calls == [], calls)
    ok("A ...and no series was marked read (it stays due)", E.NSS["last"] == {}, E.NSS["last"])
    E.acct_cooldown_clear()
    ok("A not cooling is seen", not E.shadow_cooling())
    E.nss_run(NOW)
    ok("A nss_run when not cooling reads every due series", sorted(calls) == sorted(E.NSS["series"]), calls)
    reset()
    cool()
    E.ACCT_COOL["until"] = time.monotonic() - 1
    ok("A an expired cooldown no longer blocks", not E.shadow_cooling())
    reset()


def b_jitter():
    reset()
    waits = []
    E._shadow_sleep = waits.append
    for r in (0.0, 0.5, 0.999999, 1.0, 7.0, -3.0):
        E._shadow_rand = lambda r=r: r
        w = E.shadow_jitter()
        ok(f"B random={r}: wait inside 0..max", 0.0 <= w <= E.SHADOW_JITTER_MAX, w)
    ok("B the bound is a few seconds", 0 < E.SHADOW_JITTER_MAX <= 5.0)
    ok("B the wait is passed to the sleeper", all(0 < x <= E.SHADOW_JITTER_MAX for x in waits) and len(waits) == 4, waits)

    def boom(*a):
        raise RuntimeError("x")
    E._shadow_rand = boom
    ok("B a failing random never raises (no wait)", E.shadow_jitter() == 0.0)
    E._shadow_rand = lambda: 0.5
    E._shadow_sleep = boom
    ok("B a failing sleep never raises", E.shadow_jitter() == 0.0)
    reset()


def c_nss_wait():
    reset()
    ev = []
    E._shadow_rand = lambda: 0.5
    E._shadow_sleep = lambda s: ev.append(("sleep", s))
    E.fetch_series_raw = lambda s, **k: ev.append(("fetch", s)) or []
    E.nss_run(NOW)
    kinds = [e[0] for e in ev]
    ok("C each series waits before its Kalshi read", kinds == ["sleep", "fetch"] * len(E.NSS["series"]), kinds)
    ok("C the wait is the bounded jitter", all(e[1] == 2.5 for e in ev if e[0] == "sleep"), ev)
    reset()
    ev.clear()

    def sleep_then_429(s):
        ev.append(("sleep", s))
        cool()
    E._shadow_sleep = sleep_then_429
    E.fetch_series_raw = lambda s, **k: ev.append(("fetch", s)) or []
    E.nss_run(NOW)
    ok("C a cooldown that starts during the wait skips the read", [e[0] for e in ev] == ["sleep"], ev)
    ok("C ...and leaves the series due for the next cycle", E.NSS["last"] == {}, E.NSS["last"])
    reset()
    # nss_run takes no engine lock while waiting
    held = []
    E._shadow_sleep = lambda s: held.append(E._SLOCK.locked() if hasattr(E._SLOCK, "locked") else False)
    E.fetch_series_raw = lambda s, **k: []
    E.nss_run(NOW)
    ok("C no engine lock is held while it waits", held and not any(held), held)
    reset()


def d_pm():
    w = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    src = w[w.index("PMS_NEAR = "):w.index("def pm_shadow_loop")]
    ns = {"time": time, "requests": E.requests}
    exec(src, ns)
    st = {"lock": 0, "held": 0, "fetch": 0, "slept_held": [], "cooling": False, "waits": 0}

    class Lock:
        def __enter__(self):
            st["lock"] += 1
            st["held"] += 1

        def __exit__(self, *a):
            st["held"] -= 1
            return False

    def mk(helpers=True, flag=True, soon=None, on_sleep=None):
        st.update(lock=0, held=0, fetch=0, slept_held=[], waits=0)

        def jit():
            st["waits"] += 1
            st["slept_held"].append(st["held"])
            if on_sleep:
                on_sleep()
            return 1.0

        def fetch(ser, pause_429=False):
            st["fetch"] += 1
            return [{"t": ser}]
        odds = types.SimpleNamespace(lock=Lock(), get=lambda c, k, cached=False: {}, soonest=lambda snap: soon)
        kw = dict(shadow_cooling=lambda: st["cooling"], shadow_jitter=jit) if helpers else {}
        H = types.SimpleNamespace(shared_flag=lambda k: flag, POLY_TAGS={"nba": 1}, LEAGUES={"nba": {"series": "KXNBAGAME"}},
                                  fetch_series_raw=fetch, week_games=lambda m: ({}, 0, 0), attach_fair=lambda g, b: None,
                                  load_book_state=lambda s: {}, pm_shadow_plan=lambda g, s: [{"x": 1}], pm_poly_read=lambda c: [], **kw)
        return odds, H
    now = 1_000_000.0
    st["cooling"] = True
    odds, H = mk(soon=now + 3600)
    ok("D cooling: pass returns [] with no lock, no wait and no fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and st["lock"] == 0 and st["fetch"] == 0 and st["waits"] == 0, st)
    st["cooling"] = False
    odds, H = mk(soon=now + 3600)
    ok("D not cooling: plans as before (two short locks, one fetch)", ns["pm_shadow_pass"](odds, H, "nba", now) == [{"x": 1}] and st["lock"] == 2 and st["fetch"] == 1, st)
    ok("D it waited once, with NO odds lock held", st["waits"] == 1 and st["slept_held"] == [0], st)

    def start_cool():
        st["cooling"] = True
    odds, H = mk(soon=now + 3600, on_sleep=start_cool)
    ok("D a cooldown that starts during the wait skips the fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and st["fetch"] == 0, st)
    st["cooling"] = False
    odds, H = mk(flag=False, soon=now + 3600)
    st["cooling"] = False
    ok("D kill switch false still wins: no wait, no fetch", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and st["waits"] == 0 and st["fetch"] == 0, st)
    odds, H = mk(soon=now + 9 * 3600)
    ok("D no game soon: no wait (nothing to read)", ns["pm_shadow_pass"](odds, H, "nba", now) == [] and st["waits"] == 0, st)
    odds, H = mk(helpers=False, soon=now + 3600)
    ok("E an engine without the helpers still plans", ns["pm_shadow_pass"](odds, H, "nba", now) == [{"x": 1}], st)
    pas = w.split("def pm_shadow_pass")[1].split("def pm_shadow_loop")[0]
    i_wait, i_fetch = pas.index("jitter()"), pas.index("H.fetch_series_raw")
    ok("D source: the wait sits between the two locks, before the fetch", pas.index("with odds.lock") < i_wait < i_fetch < pas.rindex("with odds.lock"))
    reset()


def e_engine_switch():
    reset(on=False)
    calls = []
    E.fetch_series_raw = lambda s, **k: calls.append(s) or []
    E._shadow_sleep = lambda s: calls.append("sleep")
    ok("E nonsports kill switch off: no wait, no request", E.nss_run(NOW) == 0 and calls == [], calls)
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    blk = src[src.index("SHADOW_JITTER_MAX ="):src.index("def nss_resolve")]
    ok("E no order, account-read or dollar words in the new code", not re.search(r"get_balance|place_order|spending|\$\d|balance", blk), re.findall(r"get_balance|place_order|spending|balance", blk))
    reset()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


for n, f in (("a", a_skip), ("b", b_jitter), ("c", c_nss_wait), ("d", d_pm), ("e", e_engine_switch)):
    section(n, f)
