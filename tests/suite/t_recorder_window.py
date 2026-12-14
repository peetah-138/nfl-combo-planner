# CHECK: group=engine
# (#1285) Recorder resolvers must not hold the shared history lock for a whole-table scan. MEASURE / RECORDER ONLY, no money path changes.
#  A  rec_unresolved finds exactly what the old one-shot query found (random world, both tables), skips answered markets and ones that closed
#     under 120 s ago, and never looks at more than one REC_SLICE of rows per locked query, through the existing ts index
#  B  rec_advance: the mark follows the oldest unanswered market, only passes a full or empty pass, never goes backwards
#  C  cryp_resolve / calt_resolve end to end: answers land, a second pass reads nothing new, an unsettled market is asked again until it settles,
#     the mark resets with the tables
#  D  balance requests sent through _signed are counted (and only the balance path), the answer is returned untouched
#  E  report tools read only the mark rows of settled markets, and the analysis is identical to loading every row
#  F  wording: no "fair-price model" in the settings text
#  G  mutants: each deliberately broken copy is caught
import os, random, sqlite3, tempfile, importlib.util, traceback, sys
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
SET = open(os.path.join(REPO, "watcher", "spa", "settings.js"), encoding="utf-8").read()
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("crypto_rec_report", os.path.join(REPO, "tools", "crypto_rec_report.py"))
R = importlib.util.module_from_spec(spec); sys.modules["crypto_rec_report"] = R; spec.loader.exec_module(R)
spec = importlib.util.spec_from_file_location("altcrypto_rec_report", os.path.join(REPO, "tools", "altcrypto_rec_report.py"))
AR = importlib.util.module_from_spec(spec); sys.modules["altcrypto_rec_report"] = AR; spec.loader.exec_module(AR)
NOW = 1_800_000_000.0
HOR = {"cryp_tob": 4 * 3600, "alt_tob": 80 * 60}
OLD = ("select ticker, series, close_ts, strike from {t} s where close_ts < ? and not exists (select 1 from {r} r where r.ticker = s.ticker) "
       "group by ticker order by close_ts limit ?")
RES = {"cryp_tob": "cryp_result", "alt_tob": "alt_result"}
REAL = {k: getattr(E, k) for k in ("shadow_cooling", "shadow_jitter", "_get_429_paused", "store_rows")}
REAL_GET = E.requests.get


def reset():
    for k, v in REAL.items():
        setattr(E, k, v)
    E.requests.get = REAL_GET
    for t in ("cryp_tob", "cryp_spot", "cryp_result", "alt_tob", "alt_spot", "alt_result"):
        E.store_x(f"drop table if exists {t}")
    E.CRYP.update(tbl=None, wm=0.0, pause_until=0.0, errs=0)
    E.CALT.update(tbl=None, wm=0.0, pause_until=0.0, errs=0)
    E.CFG["crypto_rec_off"] = False
    E.CFG["altcrypto_rec_off"] = False
    E._cryp_tables(); E._calt_tables()
    E.shadow_cooling = lambda: False
    E.shadow_jitter = lambda: 0.0


def add_market(tob, tk, close, rows=6, step=300.0, answered=False, strike=100.0, series="S"):
    """`rows` snapshots ending `step` s before the close (the recorder only writes before the close)."""
    for j in range(rows):
        E.store_x(f"insert into {tob}(ts, series, ticker, event, product, close_ts, strike, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, last, vol, spot, tleft) "
                  "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (close - step * (rows - j), series, tk, "e", "P", close, strike, .4, .5, 10, 10, .45, 1, 100.0, step * (rows - j)))
    if answered:
        E.store_x(f"insert into {RES[tob]}(ticker, series, close_ts, strike, final_value, result, ts) values(?,?,?,?,?,?,?)", (tk, series, close, strike, 1.0, 1, close + 60))


def world(tob, seed, n=120):
    rng = random.Random(seed)
    for i in range(n):
        close = NOW - rng.uniform(-300, 6 * 86400)           # some not closed yet, some days old
        add_market(tob, f"{tob}-{i}", close, rows=rng.randint(1, 8), answered=rng.random() < 0.7, strike=100.0 + i)


def keys(rows):
    return [(x["ticker"], x["close_ts"]) for x in rows]


class Resp:
    def __init__(s, body, code=200): s.status_code = code; s.ok = code < 400; s.content = b"x"; s._b = body
    def raise_for_status(s):
        if s.status_code >= 400: raise E.requests.HTTPError("x", response=s)
    def json(s): return s._b


def a_oracle():
    for tob in ("cryp_tob", "alt_tob"):
        reset(); world(tob, 5)
        for limit in (200, 7):
            old = E.store_rows(OLD.format(t=tob, r=RES[tob]), (NOW - 120, limit))
            new = E.rec_unresolved(tob, RES[tob], 0.0, NOW, limit, HOR[tob])
            ok(f"A {tob}: same markets, same order as the old whole-table query (limit {limit})", keys(old) == keys(new) and len(old) > 0, keys(old)[:3], keys(new)[:3])
    reset()
    add_market("cryp_tob", "recent", NOW - 60); add_market("cryp_tob", "answered", NOW - 900, answered=True); add_market("cryp_tob", "open", NOW - 900)
    add_market("cryp_tob", "future", NOW + 900)
    got = [x["ticker"] for x in E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, HOR["cryp_tob"])]
    ok("A not-yet-closed, closed under 120 s ago and answered markets are left out; the open one is returned", got == ["open"], got)
    add_market("cryp_tob", "ancient", NOW - 9 * 86400)
    got = [x["ticker"] for x in E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, HOR["cryp_tob"])]
    ok("A nothing older than REC_LOOKBACK is read", "ancient" not in got and got == ["open"], got)
    # the lock: each query covers at most one slice of ts, through the ts index
    reset(); world("cryp_tob", 9, 60)
    seen = []

    def spy(sql, args=()):
        seen.append((sql, args)); return REAL["store_rows"](sql, args)
    E.store_rows = spy
    try:
        E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, HOR["cryp_tob"])
    finally:
        E.store_rows = REAL["store_rows"]
    spans = [a[1] - a[0] for _, a in seen]
    ok("A more than one short locked query, none longer than REC_SLICE of rows", len(seen) > 1 and max(spans) <= E.REC_SLICE, spans[:4])
    plan = " ".join(str(tuple(r)) for r in E.store_x("explain query plan " + seen[0][0], seen[0][1]).fetchall())
    ok("A the query uses the existing ts index (no whole-table scan)", "cryp_tob_ts" in plan and "SCAN s" not in plan, plan)
    E.REC_SLICE, keep = 900, E.REC_SLICE
    try:
        small = keys(E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, HOR["cryp_tob"]))
    finally:
        E.REC_SLICE = keep
    ok("A the slice size does not change the answer", small == keys(E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, HOR["cryp_tob"])))
    ok("A a failed read answers [] and never raises", (setattr(E, "store_rows", lambda *a, **k: 1 / 0), E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 5, 1))[1] == [])
    E.store_rows = REAL["store_rows"]


def b_advance():
    T = lambda c: {"ticker": f"t{c}", "close_ts": float(c)}
    todo = [T(1000), T(2000), T(3000)]
    ok("B oldest unanswered market holds the mark", E.rec_advance(0.0, todo, {"t1000"}, 200, 10_000.0) == 2000.0)
    ok("B everything answered and the pass not full: just under now (an hour of margin)", E.rec_advance(0.0, todo, {"t1000", "t2000", "t3000"}, 200, 10_000.0) == 10_000.0 - 120 - 3600)
    ok("B a full pass that answered everything: the last close", E.rec_advance(0.0, todo, {"t1000", "t2000", "t3000"}, 3, 10_000.0) == 3000.0)
    ok("B never goes backwards", E.rec_advance(5000.0, todo, set(), 200, 10_000.0) == 5000.0)
    ok("B an empty pass moves it up", E.rec_advance(0.0, [], set(), 200, 10_000.0) == 10_000.0 - 120 - 3600)
    ok("B bad input keeps the mark, never raises", E.rec_advance(7.0, None, set(), 200, 1.0) == 7.0)


def c_resolve():
    for name, resolve, tob, S in (("cryp_resolve", "cryp_resolve", "cryp_tob", E.CRYP), ("calt_resolve", "calt_resolve", "alt_tob", E.CALT)):
        reset()
        asked = []
        book = {}

        def fake(url, params, pause=True):
            asked.append(params["tickers"].split(","))
            return Resp({"markets": [{"ticker": t, "result": book[t]} for t in params["tickers"].split(",") if t in book]})
        E._get_429_paused = fake
        add_market(tob, "yes", NOW - 4000); add_market(tob, "slow", NOW - 3000); add_market(tob, "fresh", NOW - 30)
        book.update(yes="yes", slow="")
        n = getattr(E, resolve)(NOW)
        ok(f"C {name}: the settled market is answered, the unsettled one and the fresh one are not", n == 1 and [r["ticker"] for r in E.store_rows(f"select ticker from {RES[tob]}")] == ["yes"])
        ok(f"C {name}: the mark waits at the unsettled market", S["wm"] == NOW - 3000, S["wm"])
        asked.clear()
        getattr(E, resolve)(NOW + 60)
        ok(f"C {name}: the unsettled market is asked again, nothing already answered is", asked == [["slow"]], asked)
        book["slow"] = "no"; book["fresh"] = "yes"
        ok(f"C {name}: both are answered once Kalshi settles them", getattr(E, resolve)(NOW + 120) == 2)
        asked.clear()
        ok(f"C {name}: much later with nothing pending: nothing asked, the mark moves up to an hour under now",
           getattr(E, resolve)(NOW + 7200) == 0 and asked == [] and S["wm"] == NOW + 7200 - 120 - 3600, S["wm"])
        add_market(tob, "late", NOW + 3600, rows=2, step=60.0); book["late"] = "yes"
        ok(f"C {name}: a market closing just after the mark is found", getattr(E, resolve)(NOW + 7260) == 1)
        S["tbl"] = None; S["wm"] = 999.0; getattr(E, "_cryp_tables" if tob == "cryp_tob" else "_calt_tables")()
        ok(f"C {name}: the mark resets when the tables are (re)opened", S["wm"] == 0.0)


def d_signed():
    import types
    real = {k: getattr(E, k) for k in ("load_private_key", "sign", "deprecation_check", "role_backup")}
    kf = os.path.join(tempfile.mkdtemp(), "k.pem"); open(kf, "w").write("x")
    sent = {"code": 200}
    old_req, old_kf = E.requests.request, E.KEYFILE
    E.load_private_key = lambda s: {"type": "x"}; E.sign = lambda k, m: b"s"; E.deprecation_check = lambda r, p: None; E.role_backup = lambda: False
    E.KEYFILE = kf
    E.requests.request = lambda *a, **k: types.SimpleNamespace(status_code=sent["code"], ok=sent["code"] < 400, content=b"{}")
    try:
        for v in E.BAL_REQ.values():
            v[:] = [0, 0]
        r = E._signed("GET", "/portfolio/balance")
        sent["code"] = 429
        r2 = E._signed("GET", "/portfolio/balance", key_file=kf, key_id="k")
        E._signed("GET", "/portfolio/positions")
        E._signed("GET", "/portfolio/intra_exchange_instance_transfers/abc")
        ok("D balance requests through _signed are counted with their 429s, other paths are not", sum(v[0] for v in E.BAL_REQ.values()) == 2 and sum(v[1] for v in E.BAL_REQ.values()) == 1, E.BAL_REQ)
        ok("D the response is returned untouched (a 429 does not raise here)", r.status_code == 200 and r2.status_code == 429)
        m = mutated("_signed", 'if path == "/portfolio/balance":', 'if False:')
        E._signed = m
        for v in E.BAL_REQ.values():
            v[:] = [0, 0]
        E._signed("GET", "/portfolio/balance")
        ok("G mutant _signed not counting is caught", sum(v[0] for v in E.BAL_REQ.values()) == 0)
    finally:
        E.requests.request, E.KEYFILE = old_req, old_kf
        for k, v in real.items():
            setattr(E, k, v)
        exec(func_src("_signed"), E.__dict__)


def build_report_db(path, alt=False):
    t, r, sp = ("alt_tob", "alt_result", "alt_spot") if alt else ("cryp_tob", "cryp_result", "cryp_spot")
    db = sqlite3.connect(path)
    db.execute(f"create table {t}(id integer primary key, ts real, series text, ticker text, event text, product text, close_ts real, strike real, yes_bid real, yes_ask real, yes_bid_sz real, yes_ask_sz real, last real, vol real, spot real, tleft real)")
    db.execute(f"create table {sp}(id integer primary key, ts real, product text, price real, bid real, ask real)")
    db.execute(f"create table {r}(ticker text primary key, series text, close_ts real, strike real, final_value real, result integer, ts real)")
    rng = random.Random(3)
    for i in range(40):
        close = 1_700_000_000.0 + i * 3600
        tk = f"T{i}"
        if i % 5 != 4:
            db.execute(f"insert into {r} values(?,?,?,?,?,?,?)", (tk, "S", close, 100.0, 1.0, rng.choice((0, 1, -1)) if i % 7 == 0 else rng.choice((0, 1)), close + 60))
        for k in range(0, 4000, 20):                      # a row every 20 s over the last ~80 minutes
            db.execute(f"insert into {t}(ts, series, ticker, product, close_ts, strike, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, spot, tleft) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                       (close - 4000 + k + rng.random() * 3, "S", tk, "P", close, 100.0 + rng.random(), .4, .5, 5, 5, 100.0, 4000 - k))
    for k in range(0, 40 * 3600, 30):
        db.execute(f"insert into {sp}(ts, product, price) values(?,?,?)", (1_700_000_000.0 - 4000 + k, "P", 100 + rng.random()))
    db.commit(); db.close()


def e_report():
    d = tempfile.mkdtemp()
    for alt, mod, tob in ((False, R, "cryp_tob"), (True, AR, "alt_tob")):
        p = os.path.join(d, f"r{alt}.db"); build_report_db(p, alt)
        a_tob, _, a_res = mod.load(p)
        db = sqlite3.connect(p); full = {}
        cols = ("ts", "series", "ticker", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz", "spot", "tleft")
        for row in db.execute(f"select {', '.join(cols)} from {tob} order by ts"):
            full.setdefault(row[2], []).append(dict(zip(cols, row)))
        total = sum(len(v) for v in full.values()); kept = sum(len(v) for v in a_tob.values()); db.close()
        spot = mod.load(p)[1]
        e_new = R.entries(a_tob, spot, a_res); e_old = R.entries(full, spot, a_res)
        ok(f"E {tob}: entries from the filtered load are identical to entries from every row", e_new == e_old and len(e_new) > 20, len(e_new), len(e_old))
        ok(f"E {tob}: only a small share of the rows is kept ({kept} of {total})", 0 < kept < total / 4, kept, total)
        ok(f"E {tob}: unsettled markets are not loaded", all(t in a_res for t in a_tob))
    # missing result table: loads nothing, no error
    p = os.path.join(d, "norest.db"); c = sqlite3.connect(p)
    c.execute("create table cryp_tob(id integer primary key, ts real, series text, ticker text, event text, product text, close_ts real, strike real, yes_bid real, yes_ask real, yes_bid_sz real, yes_ask_sz real, last real, vol real, spot real, tleft real)")
    c.commit(); c.close()
    ok("E a recorder table with no result table loads empty", R.load(p)[0] == {})


def f_wording():
    ok("F settings text no longer says the fair-price model", "fair-price model" not in SET and "the app\\'s own price estimate" in SET)


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    src, real = func_src(name), getattr(E, name)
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
        ok(f"G mutant {label} is caught", bool(res))

    def run_unsettled():                                   # a market stays unsettled for one pass, then settles
        asked = []
        add_market("cryp_tob", "slow", NOW - 3000)
        E._get_429_paused = lambda url, params, pause=True: (asked.append(1), Resp({"markets": []}))[1]
        E.cryp_resolve(NOW); E.cryp_resolve(NOW + 60)
        return len(asked)
    caught("mark skips past an unanswered market", "rec_advance", "new = min(pending)", "new = now", lambda: run_unsettled() < 2)
    caught("mark never moves", "rec_advance", "return max(wm, new)", "return wm", lambda: (reset(), add_market("cryp_tob", "a", NOW - 3000, answered=True), E.cryp_resolve(NOW), E.CRYP["wm"] == 0.0)[3])
    caught("answered markets not excluded", "rec_unresolved", "and not exists (select 1 from {res} r where r.ticker = s.ticker) ", "", lambda: (add_market("cryp_tob", "a", NOW - 3000, answered=True), len(E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 5, 14400)) > 0)[1])
    caught("no margin before the mark (a pending market's own rows fall outside the window)", "rec_unresolved", "t = wm - horizon - 3600", "t = wm",
           lambda: (add_market("cryp_tob", "p", NOW - 3000), len(E.rec_unresolved("cryp_tob", "cryp_result", NOW - 3000, NOW, 5, 14400)) == 0)[1])
    caught("one query over the whole window (no slicing)", "rec_unresolved", "t += REC_SLICE", "t += 10 * 86400",
           lambda: (world("cryp_tob", 2, 40), (lambda seen: (setattr(E, "store_rows", lambda s, a=(): (seen.append(a), REAL["store_rows"](s, a))[1]),
                                                                E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 200, 14400), setattr(E, "store_rows", REAL["store_rows"]),
                                                                len(seen) < 2)[3])([]))[1])
    caught("close cutoff dropped (a market closing now is asked about)", "rec_unresolved", "hi, found = now - 120, {}", "hi, found = now + 1e9, {}",
           lambda: (add_market("cryp_tob", "fresh", NOW - 30), len(E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 5, 14400)) > 0)[1])
    caught("lookback dropped", "rec_unresolved", "wm = max(wm, now - REC_LOOKBACK)", "wm = wm",
           lambda: (add_market("cryp_tob", "ancient", NOW - 9 * 86400), len(E.rec_unresolved("cryp_tob", "cryp_result", 0.0, NOW, 5, 14400)) > 0)[1])
    # report mutants
    src = open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read()

    def rmut(label, old, new, check):
        if src.count(old) != 1:
            ok(f"G report mutant {label}: anchor exists once", False)
            return
        ns = {"__name__": "m", "__file__": os.path.join(REPO, "tools", "crypto_rec_report.py")}
        exec(compile(src.replace(old, new), "m", "exec"), ns)
        try:
            res = check(ns)
        except Exception:
            res = True
        ok(f"G report mutant {label} is caught", bool(res))

    d = tempfile.mkdtemp(); p = os.path.join(d, "m.db"); build_report_db(p)
    base = R.load(p)

    def differs(ns):
        t, s, r = ns["load"](p)
        return ns["entries"](t, s, r) != R.entries(*base)
    rmut("tolerance of zero keeps no rows", "<= {MARK_TOL_S}", "<= 0", differs)
    rmut("unsettled markets loaded", "ticker in (select ticker from {res} where result in (0, 1)) and ", "", lambda ns: len(ns["load"](p)[0]) > len(base[0]))
    rmut("a mark dropped from the filter", "for m in MARKS_MIN)", "for m in MARKS_MIN[:2])", differs)


for name, fn in (("a", a_oracle), ("b", b_advance), ("c", c_resolve), ("d", d_signed), ("e", e_report), ("f", f_wording), ("g", g_mutants)):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        for k, v in REAL.items():
            setattr(E, k, v)
        E.requests.get = REAL_GET
