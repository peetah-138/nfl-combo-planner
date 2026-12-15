# CHECK: group=engine
# Crypto minute recorder (cryp_* in the engine, crypto_rec_loop in the watcher, tools/crypto_rec_report.py). MEASURE ONLY, public data only.
#  A  plan rows (band, horizon, threshold markets only, crossed book, sizes), the Coinbase spot read (cache, 429 rest, junk)
#  B  kill switch crypto_rec_off (default on; True/junk/unreadable = no request, no row), cadence (60 s, 20 s near expiry), yielding to
#     shadow_cooling, rest after a refused read, no spot = no rows, retention by age and by row count, the resolver
#  C  account-free: exact column allowlist, no order/account words in the block, nothing outside reads the tables, registered everywhere
#  D  tools/crypto_rec_report.py: a planted edge is a CANDIDATE, an efficient or informed market is not, too little data is COLLECTING,
#     train/test never overlap, read-only (bytes unchanged), no network, quiet-unless-positive, exact fee/side maths
#  E  mutants: each deliberately broken copy of a guarded function or rule is caught
import os, re, json, tempfile, sqlite3, importlib.util, traceback, subprocess, sys, hashlib, random, math, socket, io, contextlib, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
NOW = 1_800_000_000.0
REAL = {k: getattr(E, k) for k in ("cryp_spot", "shadow_cooling", "shadow_jitter", "_shadow_sleep", "_get_429_paused")}
REAL_GET = E.requests.get
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("crypto_rec_report", os.path.join(REPO, "tools", "crypto_rec_report.py"))
R = importlib.util.module_from_spec(spec); sys.modules["crypto_rec_report"] = R; spec.loader.exec_module(R)
CF = R.CF
OUT = {}


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def mk(series="KXBTCD", strike=46800.0, close_in=3000, yb=0.40, ya=0.42, **kw):
    m = {"ticker": f"{series}-26DEC1417-T{strike}", "event_ticker": f"{series}-26DEC1417", "status": "active", "strike_type": "greater",
         "floor_strike": strike, "close_time": iso(NOW + close_in), "volume_fp": "123.50", "last_price_dollars": "0.4100",
         "yes_bid_dollars": f"{yb:.4f}", "yes_ask_dollars": f"{ya:.4f}", "yes_bid_size_fp": "1265.36", "yes_ask_size_fp": "786.99"}
    m.update(kw)
    return m


def saved(body):
    if os.path.exists(E.MAIN_SAVED):
        os.remove(E.MAIN_SAVED)
    if body is not None:
        open(E.MAIN_SAVED, "w").write(body if isinstance(body, str) else json.dumps(body))


class Resp:
    def __init__(self, markets=None, code=200, body=None):
        self.status_code, self._m, self._b, self.headers = code, markets or [], body, {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"http {self.status_code}")

    def json(self):
        return self._b if self._b is not None else {"markets": self._m}


CALLS = []
SPOT = {"ts": NOW, "price": 46760.0, "bid": 46759.0, "ask": 46761.0}


def reset(off=False, markets=None):
    for k, v in REAL.items():
        setattr(E, k, v)
    E.requests.get = REAL_GET
    saved(None)
    E.CFG["crypto_rec_off"] = off
    for k in ("last", "near", "spot", "spot_saved"):
        E.CRYP[k].clear()
    E.CRYP.update(spot_pause=0.0, pause_until=0.0, errs=0, pruned=0.0, tbl=None, max_rows=4_000_000, spot_max_rows=500_000)
    for t in ("cryp_tob", "cryp_spot", "cryp_result"):
        E.store_x(f"drop table if exists {t}")
    CALLS.clear()
    book = markets if markets is not None else {"KXBTCD": [mk()], "KXETHD": [], "KXBTC15M": [mk("KXBTC15M", 46760.0, 300)], "KXETH15M": []}

    def fake(url, params, pause=True):
        if "series_ticker" not in params:                  # (#1277) the resolver's read goes through the real shared reader (tests fake requests.get)
            return REAL["_get_429_paused"](url, params, pause)
        CALLS.append(params["series_ticker"])
        return Resp(book.get(params["series_ticker"], []))
    E._get_429_paused = fake
    E.cryp_spot = lambda product, now=None: dict(SPOT, ts=now or NOW)
    E.shadow_jitter = lambda: 0.0
    E._shadow_sleep = lambda x: None
    E.shadow_cooling = lambda: False


def has(t):
    return bool(E.store_rows("select name from sqlite_master where name=?", (t,)))


def tobs():
    return E.store_rows("select * from cryp_tob order by id") if has("cryp_tob") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        for k, v in REAL.items():
            setattr(E, k, v)
        E.requests.get = REAL_GET
        saved(None)


def a_plan():
    reset()
    P = lambda ms, series="KXBTCD", spot=46760.0: E.cryp_plan(ms, series, spot, NOW)
    r = P([mk()])[0]
    ok("A exact row values", r["yes_bid"] == 0.40 and r["yes_ask"] == 0.42 and r["yes_bid_sz"] == 1265.36 and r["yes_ask_sz"] == 786.99 and r["strike"] == 46800.0
       and r["spot"] == 46760.0 and r["tleft"] == 3000.0 and r["product"] == "BTC-USD" and r["last"] == 0.41 and r["vol"] == 123.5, r)
    ok("A no spot, no rows (a quote without its reference price answers nothing)", P([mk()], spot=None) == [] and P([mk()], spot=0) == [] and P([mk()], spot=float("nan")) == [])
    ok("A a strike more than 3% from spot is not recorded (band), one inside is", P([mk(strike=50000.0)]) == [] and len(P([mk(strike=46760.0 * 1.029)])) == 1)
    ok("A a market closing beyond the 4 h horizon, or already closed, is not recorded", P([mk(close_in=5 * 3600)]) == [] and P([mk(close_in=-5)]) == [])
    ok("A a range or 'below' market is not a threshold question: skipped", P([mk(strike_type="between")]) == [] and P([mk(strike_type="less")]) == [])
    ok("A greater_or_equal (the 15-minute windows) is recorded", len(P([mk("KXBTC15M", 46760.0, 300, strike_type="greater_or_equal")], "KXBTC15M")) == 1)
    ok("A a crossed book is bad data: no row", P([mk(yb=0.50, ya=0.45)]) == [])
    ok("A a one-sided book still records (the empty side is None)", P([mk(yb=0.0, ya=0.01)])[0]["yes_bid"] is None and P([mk(yb=0.0, ya=0.01)])[0]["yes_ask"] == 0.01)
    ok("A a priceless market writes nothing", P([mk(yb=0.0, ya=1.0, last_price_dollars="0")]) == [])
    ok("A a junk size is None, not an error", P([mk(yes_bid_size_fp="x", yes_ask_size_fp=None)])[0]["yes_bid_sz"] is None)
    ok("A another series' market, a closed market and a series with no product are not planned",
       P([mk("KXETHD")]) == [] and P([mk(status="closed")]) == [] and E.cryp_plan([mk("KXFOO")], "KXFOO", 46760.0, NOW) == [])
    # spot reads
    reset()
    got = []
    E.requests.get = lambda url, **k: (got.append((url, k)) or Resp(body={"price": "46759.74", "bid": "46759.5", "ask": "46760.0"}))
    E.cryp_spot = REAL["cryp_spot"]
    s = E.cryp_spot("BTC-USD", NOW)
    ok("A spot: one public GET to the Coinbase ticker, price parsed", s["price"] == 46759.74 and got[0][0] == "https://api.exchange.coinbase.com/products/BTC-USD/ticker" and len(got) == 1, got)
    ok("A spot: no key or auth header, a generic client name", set(got[0][1]["headers"]) == {"User-Agent"} and "combo-planner" in got[0][1]["headers"]["User-Agent"])
    E.cryp_spot("BTC-USD", NOW + 3)
    ok("A spot: cached for 8 s (no second request)", len(got) == 1)
    E.cryp_spot("BTC-USD", NOW + 9)
    ok("A spot: read again after the cache time", len(got) == 2)
    reset(); got.clear()
    E.requests.get = lambda url, **k: (got.append(1) or Resp(code=429))
    E.cryp_spot = REAL["cryp_spot"]
    ok("A spot: a refused read gives None", E.cryp_spot("BTC-USD", NOW) is None)
    E.cryp_spot("BTC-USD", NOW + 5)
    ok("A spot: a refused read rests the spot reads 30 s (no second request)", len(got) == 1)
    reset(); E.cryp_spot = REAL["cryp_spot"]
    E.requests.get = lambda url, **k: Resp(body={"price": "junk"})
    ok("A spot: a junk or zero price is None", E.cryp_spot("BTC-USD", NOW) is None)
    E.requests.get = lambda url, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    ok("A spot: an exception is swallowed", E.cryp_spot("ETH-USD", NOW + 100) is None)


def b_run():
    reset()
    n = E.cryp_run(NOW)
    ok("B first pass: all four series read, rows for the two with markets, a spot row per product used", sorted(CALLS) == ["KXBTC15M", "KXBTCD", "KXETH15M", "KXETHD"]
       and n == 2 and len(tobs()) == 2 and len(E.store_rows("select * from cryp_spot")) == 2, (CALLS, n))
    reset()
    seen = []
    E._get_429_paused = lambda url, params, pause=True: (seen.append((url, dict(params), pause)) or Resp([]))
    E.cryp_run(NOW)
    u, p, pz = seen[0]
    ok("B read: /markets, status open, max_close_ts = now + horizon, fails fast", u.endswith("/markets") and p["status"] == "open" and p["max_close_ts"] == int(NOW + E.CRYP["horizon"]) and pz is False, (u, p, pz))
    reset()
    E.cryp_run(NOW); CALLS.clear()
    E.cryp_run(NOW + 25)
    ok("B near expiry (15-minute window, 300 s left) is read again after 20 s, the ladder (3000 s left) is not", CALLS == ["KXBTC15M"], CALLS)
    E.cryp_run(NOW + 61)
    ok("B the ladder is read after 60 s", "KXBTCD" in CALLS, CALLS)
    reset()
    E.cryp_run(NOW); E.cryp_run(NOW + 10); E.cryp_run(NOW + 18)
    ok("B nothing is read before its clock is due", len(CALLS) == 4, CALLS)
    for body, want, nm in ((None, True, "default on"), ({"crypto_rec_off": False}, True, "false"), ({"crypto_rec_off": True}, False, "true"),
                           ("{junk", False, "unreadable file"), ({"crypto_rec_off": "no"}, False, "junk value"), ({"crypto_rec_off": 0}, True, "0"),
                           ({"crypto_rec_off": "false"}, True, "string false")):
        reset(); saved(body)
        E.cryp_run(NOW)
        ok(f"B kill switch {nm}: {'recording' if want else 'no request, no row'}", (len(tobs()) > 0) == want and (len(CALLS) > 0) == want, (body, CALLS))
    reset(off=True); E.cryp_run(NOW)
    ok("B kill switch off through the settings default: nothing", CALLS == [] and not has("cryp_tob") or tobs() == [])
    ok("B cryp_on mirrors the switch", (reset(), E.cryp_on())[1] is True and (reset(off=True), E.cryp_on())[1] is False)
    reset(); E.shadow_cooling = lambda: True
    E.cryp_run(NOW)
    ok("B yields: while the account reads are cooling, no request and no row", CALLS == [] and tobs() == [])
    reset()
    cool = iter([False, True])
    E.shadow_cooling = lambda: next(cool, True)
    E.cryp_run(NOW)
    ok("B yields: a cooldown that starts during the random wait also stops the pass", CALLS == [] and tobs() == [])
    reset(); waits = []
    E.shadow_jitter = lambda: waits.append(1) or 0.0
    E.cryp_run(NOW); E.cryp_run(NOW + 1)
    ok("B one random wait per pass that has work, none when nothing is due", len(waits) == 1, waits)
    reset(); E.cryp_spot = lambda product, now=None: None
    E.cryp_run(NOW)
    ok("B no spot: no Kalshi read for that series, no row", tobs() == [] and CALLS == [])
    reset()

    def boom(url, params, pause=True):
        CALLS.append(params["series_ticker"])
        return Resp(code=429)
    E._get_429_paused = boom
    E.cryp_run(NOW)
    ok("B a refused read stops the pass and rests it 60 s", len(CALLS) == 1 and E.CRYP["pause_until"] == NOW + 60 and tobs() == [], (CALLS, E.CRYP["pause_until"]))
    E.cryp_run(NOW + 30)
    ok("B ... no request during the rest", len(CALLS) == 1)
    E.cryp_run(NOW + 61)
    ok("B ... then it tries again and the rest doubles (120 s)", len(CALLS) == 2 and E.CRYP["pause_until"] == NOW + 61 + 120, (CALLS, E.CRYP["pause_until"]))
    E.CRYP["errs"] = 10; E.cryp_run(NOW + 400)
    ok("B ... capped at 5 minutes", E.CRYP["pause_until"] - (NOW + 400) == 300, E.CRYP["pause_until"] - (NOW + 400))
    reset(); E.cryp_run(NOW)
    ok("B a good read clears the error count", E.CRYP["errs"] == 0)
    # retention
    reset()
    plan = E.cryp_plan([mk()], "KXBTCD", 46760.0, NOW)
    E.cryp_write(plan, NOW - 46 * 86400, [{"ts": NOW - 46 * 86400, "product": "BTC-USD", "price": 1.0, "bid": None, "ask": None}]); E.cryp_write(plan, NOW)
    ok("B rows older than 45 days are pruned (market rows and spot rows)", [r["ts"] for r in tobs()] == [NOW] and E.store_rows("select * from cryp_spot") == [], [r["ts"] for r in tobs()])
    reset(); E.CRYP["max_rows"] = 5
    for i in range(14):
        E.cryp_write(plan, NOW + i * 700)
    ok("B the row cap bounds cryp_tob", 0 < len(tobs()) <= 7, len(tobs()))
    reset(); E.CRYP["spot_max_rows"] = 3
    for i in range(14):
        E.cryp_write([], NOW + i * 700, [{"ts": NOW + i * 700, "product": "BTC-USD", "price": 1.0 + i, "bid": None, "ask": None}])
    ok("B the row cap bounds cryp_spot", 0 < len(E.store_rows("select * from cryp_spot")) <= 5, len(E.store_rows("select * from cryp_spot")))
    ok("B retention constants", E.CRYP["keep_days"] == 45 and E.CRYP["max_rows"] == 4_000_000)
    est = (1920 * (28 + 17) + 2600 * 2) * 45      # reads a day (60 s, 20 s near a close) x strikes in the 3% band (28 BTC, 17 ETH, 1 each 15-minute) at the 2026-12 check, 45 days
    ok("B the row cap holds the full 45 days at the measured strikes per read", E.CRYP["max_rows"] >= 0.9 * est, (E.CRYP["max_rows"], est))
    ok("B the report's 30% test slice reaches its minimum days at the kept days", len(R.split_days([f"d{i:03d}" for i in range(E.CRYP["keep_days"])])[1]) >= R.MIN_TEST_DAYS, E.CRYP["keep_days"])
    reset(off=True)
    ok("B a write with the switch off stores nothing", E.cryp_write(plan, NOW) == 0 and tobs() == [])


def b_resolve():
    reset()
    plan = E.cryp_plan([mk(), mk(strike=46900.0), mk(strike=46700.0)], "KXBTCD", 46760.0, NOW)
    E.cryp_write(plan, NOW)
    t_yes, t_no, t_un = (r["ticker"] for r in plan)
    asked = []

    def fake(url, params=None, **k):
        asked.append(params)
        return Resp(body={"markets": [{"ticker": t_yes, "result": "yes", "expiration_value": "46801.2"}, {"ticker": t_no, "result": "no", "expiration_value": "46700.5"},
                                      {"ticker": t_un, "result": ""}]})
    E.requests.get = fake
    ok("B resolve: nothing before the close", E.cryp_resolve(NOW + 100) == 0 and asked == [])
    n = E.cryp_resolve(NOW + 4000)
    rows = {r["ticker"]: r for r in E.store_rows("select * from cryp_result")}
    ok("B resolve: yes=1, no=0, an unsettled market is left alone", n == 2 and rows[t_yes]["result"] == 1 and rows[t_no]["result"] == 0 and t_un not in rows, rows)
    ok("B resolve: the final value is kept", rows[t_yes]["final_value"] == 46801.2)
    E.cryp_resolve(NOW + 4000 + 3 * 86400)
    ok("B resolve: unsettled after 3 days is marked -1", E.store_rows("select result from cryp_result where ticker=?", (t_un,))[0]["result"] == -1)
    reset(); E.cryp_write(plan, NOW); E.shadow_cooling = lambda: True; asked.clear(); E.requests.get = fake
    ok("B resolve: yields to the cooldown", E.cryp_resolve(NOW + 4000) == 0 and asked == [])
    reset(); E.cryp_write(plan, NOW); E.requests.get = fake; asked.clear(); E.CRYP["pause_until"] = NOW + 4000 + 100
    ok("B resolve: honours the recorder's rest (pause_until)", E.cryp_resolve(NOW + 4000) == 0 and asked == [])
    reset(); E.cryp_write(plan, NOW); E.requests.get = lambda url, **k: Resp(code=429)
    E.cryp_resolve(NOW + 4000)
    ok("B resolve: a refused read rests the recorder", E.CRYP["pause_until"] > NOW + 4000)
    reset(off=True); E.requests.get = fake
    ok("B resolve: switch off = no request", E.cryp_resolve(NOW + 4000) == 0 and asked == [])


ALLOWED_COLS = {"cryp_tob": {"id", "ts", "series", "ticker", "event", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz",
                             "last", "vol", "spot", "tleft"},
                "cryp_spot": {"id", "ts", "product", "price", "bid", "ask"},
                "cryp_result": {"ticker", "series", "close_ts", "strike", "final_value", "result", "ts"}}


def c_account_free():
    reset()
    E.cryp_write(E.cryp_plan([mk()], "KXBTCD", 46760.0, NOW), NOW, [dict(SPOT, product="BTC-USD")])
    for t, cols in ALLOWED_COLS.items():
        have = {r["name"] for r in E.store_rows(f"pragma table_info({t})")}
        ok(f"C {t}: exactly the public columns, nothing else", have == cols, have ^ cols)
    m = mk(position=5, fees_paid="1.20", balance="999", user_id="u", order_id="o", client_order_id="c", portfolio_value="1")
    row = E.cryp_plan([m], "KXBTCD", 46760.0, NOW)[0]
    allowed_plan = {"series", "ticker", "event", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz", "last", "vol", "spot", "tleft"}
    ok("C the plan row has only public fields (explicit allowlist, not a copy of the answer)", set(row) == allowed_plan, set(row) ^ allowed_plan)
    a = ENG.index("# ================================================================ Crypto minute recorder")
    b = ENG.index("# ================================================================ Solana / XRP ladder recorder")   # the sibling recorder (#1279) follows this block
    blk = ENG[a:b]
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    ok("C no order, key, balance, account, POST or signing word in the recorder block",
       not re.search(r"portfolio|balance|api_key|private_key|secret|wallet|\.post\(|_signed|kalshi_send|accept_offer|place_order|buy_single|fetch_account|key_id|MAIN_KEYS|KEY_FIELDS|Authorization|sign\(", code, re.I),
       re.findall(r"portfolio|balance|api_key|private_key|secret|\.post\(|kalshi_send|fetch_account|key_id|Authorization", code, re.I)[:3])
    ok("C its only HTTP is public GETs (Kalshi markets and the resolver via the shared reader, Coinbase ticker)",
       len(re.findall(r"requests\.(get|post|put|delete)\(", code)) == 1 and "requests.get(" in code and code.count("_get_429_paused(") == 2)
    alt = ENG[b:ENG.index("# ================================================================ Polymarket price shadow (record only)")]   # the sibling recorder reads the shared spot cache on purpose
    outside = re.sub(r"# =+ History size guard.*?(?=\ndef _hours_to\()", "", ENG.replace(blk, "").replace(alt, ""), flags=re.S)   # (#1307) the history size guard block is hygiene shared by every recorder
    out_code = re.sub(r"[^\n]*crypto_rec_off[^\n]*", "", outside)
    ok("C nothing outside the block touches the tables or the recorder", not re.search(r"cryp_tob|cryp_spot|cryp_result|\bcryp_(on|run|plan|write|resolve)\b|\bCRYP\b|_cryp_", out_code))
    ok("C no account or order table is written by the block", not re.search(r"(insert|update|delete)[^\n\"']*(orders|fills|positions|suggestions|bets|ledger|live_ticks|c15_|nonsports|thin_edge|pm_shadow)", code, re.I))
    loop = WAT[WAT.index("def crypto_rec_loop"):WAT.index("# ---------------------------------------------------------------- dev Mac log reading")]
    ok("C the watcher loop has no order, key or POST calls and swallows errors", not re.search(r"requests\.post|\.post\(|kalshi_send|accept_offer|place_order|buy_single|_signed", loop) and "except Exception" in loop)
    ok("C the loop is started with the other recorders and gated by the switch", 'target=crypto_rec_loop' in WAT and "H.cryp_on()" in loop)
    spa = open(os.path.join(REPO, "watcher", "spa", "settings.js")).read()
    ok("C registered in all six places (SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED, SET_KEYS, settings.js tgl row, CFG default) plus the engine switch row",
       "crypto_rec_off" in E.SHARED_KEYS and re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*crypto_rec_off", ENG, re.S) is not None
       and re.search(r"\nSYNCED\s*=\s*\([^)]*crypto_rec_off", WAT, re.S) is not None and re.search(r"SET_KEYS\s*=\s*\([^)]*crypto_rec_off", WAT, re.S) is not None
       and "tgl('crypto_rec_off'" in spa and E.CFG["crypto_rec_off"] is False and re.search(r'"crypto_rec_off": False,', ENG) is not None
       and 'switch("crypto_rec_off"' in ENG)
    desc = re.search(r"tgl\('crypto_rec_off','([^']*)','((?:[^'\\]|\\.)*)'", spa)
    ok("C the settings row has a plain-English description saying it only records public prices", desc is not None and "public" in desc.group(2) and "never buys" in desc.group(2), desc)
    ok("C the report opens read-only, never imports the engine or an order path",
       "mode=ro" in open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read() and "nfl_combo_planner" not in open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read()
       and not re.search(r"portfolio|place_order|kalshi_send|private_key|api_key|\\bimport (requests|urllib|socket|http)|urlopen", open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read(), re.I))


# ------------------------------------------------------------------ report data
SIG = 0.0012
D0 = 1_793_491_200            # 2026-11-01 00:00 UTC (a multiple of 60)


def make_db(path, days, world, seed=7, schema=None):
    """A recorder database for `days` days: a minute random walk (the recorded spot), eight markets a day each at four marks, quotes by `world`."""
    rng = random.Random(seed)
    n = (days + 1) * 1440 + 180
    walk = [46000.0]
    for _ in range(n):
        walk.append(walk[-1] * math.exp(rng.gauss(0, SIG)))
    at = lambda ts: walk[int((ts - (D0 - 3 * 3600)) // 60)]
    db = sqlite3.connect(path)
    for s in schema:
        db.execute(s)
    db.executemany("insert into cryp_spot(ts, product, price, bid, ask) values(?,?,?,?,?)",
                   [(D0 - 3 * 3600 + 60 * k + 5, "BTC-USD", walk[k], None, None) for k in range(n)])
    for d in range(days):
        for h in (3, 6, 9, 12, 15, 18, 21, 24):
            T = D0 + d * 86400 + h * 3600
            for off in (-0.004, -0.0015, 0.0015, 0.004):
                K = round(at(T - 3700) * (1 + off), 2)
                y = 1 if at(T) >= K else 0
                tk = f"KXBTCD-X{d}H{h}-T{K}"
                db.execute("insert into cryp_result values(?,?,?,?,?,?,?)", (tk, "KXBTCD", T, K, at(T), y, T + 100))
                for m in (60, 30, 10, 5):
                    ts = T - m * 60
                    sp = at(ts)
                    p = CF.fair_above(sp, K, SIG, m)
                    if p is None:
                        continue
                    if world == "planted":
                        ask, bid = p - 0.15, p - 0.17
                    elif world == "efficient":
                        ask, bid = p + 0.01, p - 0.01
                    else:                                    # informed: the market knows half of the outcome
                        mid = 0.5 * p + 0.5 * y
                        ask, bid = mid + 0.01, mid - 0.01
                    ask, bid = min(max(ask, 0.02), 0.98), min(max(bid, 0.01), 0.97)
                    db.execute("insert into cryp_tob(ts, series, ticker, event, product, close_ts, strike, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, last, vol, spot, tleft) "
                               "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, "KXBTCD", tk, f"E{d}H{h}", "BTC-USD", T, K, bid, ask, 100, 100, None, None, sp, m * 60))
    db.commit(); db.close()


def schema():
    c = sqlite3.connect(DBP)
    try:
        reset(); E._cryp_tables()
        return [r[0] for r in c.execute("select sql from sqlite_master where name like 'cryp_%' and sql is not null and name not like 'sqlite_%'") if "CREATE TABLE" in r[0].upper()]
    finally:
        c.close()


def analyse_db(path):
    tob, spot, res = R.load(path)
    return R.analyse(R.entries(tob, spot, res))


def d_report():
    sch = schema()
    ok("D the recorder's table definitions were found", len(sch) == 3, len(sch))
    tmp = tempfile.mkdtemp()
    out = {}
    for world in ("planted", "efficient", "informed"):
        p = os.path.join(tmp, world + ".db"); make_db(p, 45 if world == "planted" else 24, world, schema=sch); out[world] = (p, analyse_db(p))
    pl = out["planted"][1]
    ok("D planted edge (market 12c under the model): CANDIDATE, positive mean, lower bound above 0", pl["verdict"] == "CANDIDATE" and pl["mean"] > 5 and pl["lo"] > 0, {k: pl.get(k) for k in ("verdict", "mean", "lo", "hi", "test_n", "cell")})
    ok("D planted edge: the chosen cell was picked on train days only and the test days are the later ones", pl["train_days"] + pl["test_days"] == pl["days"] and pl["test_days"] >= 5)
    for w in ("efficient", "informed"):
        r = out[w][1]
        ok(f"D {w} market is NOT a candidate (NO EDGE, or COLLECTING when the model finds too few trades to judge)", r["verdict"] in ("NO EDGE", "COLLECTING"), {k: r.get(k) for k in ("verdict", "mean", "lo", "hi", "test_n", "cell")})
    inf = out["informed"][1]
    ok("D informed market: the test mean is negative (the model loses to a market that knows more)", inf.get("mean", -1) < 0 or inf.get("test_n", 0) == 0, inf.get("mean"))
    p = os.path.join(tmp, "few.db"); make_db(p, 3, "planted", schema=sch)
    ok("D three days of data is COLLECTING, never a verdict", analyse_db(p)["verdict"] == "COLLECTING")
    ok("D an empty or missing-table database is COLLECTING", (lambda q: (sqlite3.connect(q).close(), analyse_db(q))[1]["verdict"] == "COLLECTING")(os.path.join(tmp, "empty.db")))
    tr, te = R.split_days([f"2026-11-{d:02d}" for d in range(1, 21)])
    ok("D train and test days never overlap and test is the later part", not set(tr) & set(te) and max(tr) < min(te) and len(tr) == 14 and len(te) == 6, (len(tr), len(te)))
    # exact trade maths
    e = {"day": "d", "mark": 30, "asset": "BTC-USD", "series": "KXBTCD", "spot": 100.0, "strike": 100.0 * math.exp(0.0), "minutes": 30.0, "sig": 0.001, "bid": 0.28, "ask": 0.30, "bid_sz": 5, "ask_sz": 5, "result": 1}
    pfair = CF.fair_above(100.0, 100.0, 0.001, 30.0)
    t = R.trade(dict(e, ask=0.30, bid=0.25), 1.0, 3.0)
    ok("D YES: bought at the ask, net = payoff - ask - fee", t is not None and t["side"] == "YES" and abs(t["net_c"] - (1 - 0.30 - 0.07 * 0.30 * 0.70) * 100) < 1e-9 and abs(t["edge_c"] - (pfair - 0.30) * 100) < 1e-9, t)
    t = R.trade(dict(e, ask=0.99, bid=0.70, result=0), 1.0, 3.0)
    ok("D NO: bought at 1 - yes bid, wins when the result is 0", t is not None and t["side"] == "NO" and abs(t["ask"] - 0.30) < 1e-9 and abs(t["net_c"] - (1 - 0.30 - 0.07 * 0.30 * 0.70) * 100) < 1e-9, t)
    t = R.trade(dict(e, ask=0.99, bid=0.70, result=1), 1.0, 3.0)
    ok("D NO loses when the result is 1: net = -ask - fee", t is not None and abs(t["net_c"] + (0.30 + 0.07 * 0.30 * 0.70) * 100) < 1e-9, t)
    ok("D no size on the side, no trade", R.trade(dict(e, ask=0.30, bid=None, ask_sz=0), 1.0, 3.0) is None)
    ok("D an edge below the threshold is no trade", R.trade(dict(e, ask=pfair - 0.02, bid=None), 1.0, 3.0) is None and R.trade(dict(e, ask=pfair - 0.02, bid=None), 1.0, 1.0) is not None)
    ok("D verdict rules", R.verdict(10, 200, 1.0, 0.2, 3.0, 1.0) == "CANDIDATE" and R.verdict(10, 200, 1.0, -0.2, 3.0, 1.0) == "INCONCLUSIVE"
       and R.verdict(10, 200, -1.0, -3.0, 0.5, 1.0) == "NO EDGE" and R.verdict(4, 500, 1.0, 0.5, 2.0, 1.0) == "COLLECTING" and R.verdict(10, 50, 1.0, 0.5, 2.0, 1.0) == "COLLECTING"
       and R.verdict(10, 200, 1.0, 0.2, 3.0, -0.5) != "CANDIDATE")
    ok("D pick takes the row nearest the mark within 90 s, else nothing", R.pick([{"ts": 1000 - 3600 + 40}, {"ts": 1000 - 3600 + 85}], 1000, 60)["ts"] == 1000 - 3600 + 40 and R.pick([{"ts": 1000 - 3600 + 200}], 1000, 60) is None)
    # CLI: read-only, bytes unchanged, no network
    path = out["planted"][0]
    h0 = hashlib.sha256(open(path, "rb").read()).hexdigest()
    real_conn = socket.socket.connect
    socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("network used"))
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = R.main(["--db", path])
    finally:
        socket.socket.connect = real_conn
    txt = buf.getvalue()
    ok("D CLI: runs with the network blocked, exit 0, one RESULT line, verdict CANDIDATE", rc == 0 and txt.count("RESULT: cryptorec") == 1 and "verdict=CANDIDATE" in txt, txt[-300:])
    ok("D CLI: the database file is byte-identical afterwards (read-only)", hashlib.sha256(open(path, "rb").read()).hexdigest() == h0)
    ok("D CLI: output is cents and counts only (no dollar sign, no ticker)", "$" not in txt and "KXBTC" not in txt)
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "crypto_rec_report.py"), "--db", out["efficient"][0], "--quiet-unless-positive"], capture_output=True, text=True)
    ok("D --quiet-unless-positive prints nothing for a non-candidate", r.returncode == 0 and r.stdout == "", r.stdout[-200:])
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "crypto_rec_report.py"), "--db", out["planted"][0], "--quiet-unless-positive"], capture_output=True, text=True)
    ok("D --quiet-unless-positive prints the report for a CANDIDATE", r.returncode == 0 and "verdict=CANDIDATE" in r.stdout, r.stderr[-200:])
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "crypto_rec_report.py"), "--db", out["efficient"][0]], capture_output=True, text=True)
    ok("D the full report on a non-candidate is printed and says it is not a trading result", "RESULT: cryptorec verdict=" in r.stdout and "verdict=CANDIDATE" not in r.stdout and "not a trading result" in r.stdout, r.stdout[-300:])
    r = subprocess.run([sys.executable, os.path.join(REPO, "tools", "crypto_rec_report.py"), "--db", os.path.join(tmp, "nope.db")], capture_output=True, text=True)
    ok("D a missing file is an error, not a created empty database", r.returncode == 2 and not os.path.exists(os.path.join(tmp, "nope.db")))
    OUT.update(out)


# ------------------------------------------------------------------ mutants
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


def e_mutants():
    def caught(label, name, old, new, check):
        m = mutated(name, old, new)
        if m is None:
            ok(f"E mutant {label}: anchor text exists exactly once", False)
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
        ok(f"E mutant {label} is caught", bool(res))

    plan = lambda ms, spot=46760.0: E.cryp_plan(ms, "KXBTCD", spot, NOW)
    caught("kill switch ignored", "cryp_on", 'return kill_allows("crypto_rec_off") is True', "return True", lambda: (reset(off=True), E.cryp_on())[1])
    caught("unreadable settings read as on", "cryp_on", "is True", "is not False", lambda: (reset(), saved("{junk"), E.cryp_on())[2])
    caught("strike band dropped", "cryp_plan", ' or abs(strike / px - 1.0) > CRYP["band"]', "", lambda: len(plan([mk(strike=60000.0)])) > 0)
    caught("horizon dropped", "cryp_plan", 'if not (0 < tleft <= CRYP["horizon"])', "if not (0 < tleft)", lambda: len(plan([mk(close_in=9 * 3600)])) > 0)
    caught("already-closed markets planned", "cryp_plan", "0 < tleft <=", "-1e9 < tleft <=", lambda: len(plan([mk(close_in=-30)])) > 0)
    caught("range markets planned", "cryp_plan", 'if m.get("strike_type") not in ("greater", "greater_or_equal"):', "if False:", lambda: len(plan([mk(strike_type="between")])) > 0)
    caught("crossed book kept", "cryp_plan", "if yb is not None and ya is not None and yb > ya + 1e-9:", "if False:", lambda: len(plan([mk(yb=0.5, ya=0.4)])) > 0)
    caught("sizes swapped", "cryp_plan", '"yes_bid_sz": _cryp_num(m.get("yes_bid_size_fp"), False)', '"yes_bid_sz": _cryp_num(m.get("yes_ask_size_fp"), False)', lambda: plan([mk()])[0]["yes_bid_sz"] != 1265.36)
    real_run = E.cryp_run
    exec(func_src("cryp_run").replace("shadow_cooling()", "False"), E.__dict__)
    mut_run = E.cryp_run; E.cryp_run = real_run
    reset(); E.shadow_cooling = lambda: True; E.cryp_run = mut_run
    try:
        mut_run(NOW); got_call = len(CALLS) > 0
    finally:
        E.cryp_run = real_run; reset()
    ok("E mutant yield to cooldown dropped is caught", got_call)
    caught("rest after a refused read dropped", "cryp_run", 'CRYP["pause_until"] = now + min(300, 60 * 2 ** (CRYP["errs"] - 1))', "pass",
           lambda: (E.__dict__.update(_get_429_paused=lambda u, p, pause=True: (CALLS.append(1), Resp(code=429))[1]), E.cryp_run(NOW), E.cryp_run(NOW + 1), len(CALLS) > 1)[3])
    caught("near-expiry cadence dropped", "cryp_run", 'CRYP["near_every"] if CRYP["near"].get(s) else CRYP["every"]', 'CRYP["every"]', lambda: (E.cryp_run(NOW), CALLS.clear(), E.cryp_run(NOW + 25), CALLS == [])[3])
    caught("rows written without a spot", "cryp_run", "if sp is None:", "if False:", lambda: (setattr(E, "cryp_spot", lambda product, now=None: None), E.cryp_run(NOW), len(CALLS) > 0)[2])
    caught("age prune dropped", "cryp_write", 'db.execute("delete from cryp_tob where ts < ?", (cut,))', "pass",
           lambda: (E.cryp_write(plan([mk()]), NOW - 15 * 86400), E.cryp_write(plan([mk()]), NOW), len(tobs()) == 2)[2])
    caught("row cap dropped", "cryp_write", 'db.execute("delete from cryp_tob where id <= (select max(id) from cryp_tob) - ?", (CRYP["max_rows"],))', "pass",
           lambda: (E.CRYP.update(max_rows=3), [E.cryp_write(plan([mk()]), NOW + i * 700) for i in range(10)], len(tobs()) == 10)[2])
    caught("write ignores the kill switch", "cryp_write", "or not cryp_on() or", "or", lambda: (reset(off=True), E.cryp_write(plan([mk()]), NOW) > 0)[1])
    caught("resolver inverts the answer", "cryp_resolve", '(1 if res == "yes" else 0) if res in ("yes", "no") else -1', '(0 if res == "yes" else 1) if res in ("yes", "no") else -1',
           lambda: (E.cryp_write(plan([mk()]), NOW), setattr(E.requests, "get", lambda u, params=None, **k: Resp(body={"markets": [{"ticker": plan([mk()])[0]["ticker"], "result": "yes"}]})),
                    E.cryp_resolve(NOW + 4000), E.store_rows("select result from cryp_result")[0]["result"] != 1)[3])
    caught("resolver ignores the cooldown", "cryp_resolve", "or shadow_cooling():", ":", lambda: (E.cryp_write(plan([mk()]), NOW), setattr(E, "shadow_cooling", lambda: True),
           setattr(E.requests, "get", lambda u, params=None, **k: Resp(body={"markets": [{"ticker": plan([mk()])[0]["ticker"], "result": "yes"}]})), E.cryp_resolve(NOW + 4000) > 0)[3])
    # report mutants: each broken copy of the module must fail a check the real one passes
    rep = open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read()

    def rmut(label, old, new, check):
        if rep.count(old) != 1:
            ok(f"E report mutant {label}: anchor exists once", False)
            return
        ns = {"__name__": "mut", "__file__": os.path.join(REPO, "tools", "crypto_rec_report.py")}
        exec(compile(rep.replace(old, new), "mut", "exec"), ns)
        try:
            res = check(ns)
        except Exception:
            res = True
        ok(f"E report mutant {label} is caught", bool(res))
    e0 = {"day": "d", "mark": 30, "asset": "BTC-USD", "series": "KXBTCD", "spot": 100.0, "strike": 100.0, "minutes": 30.0, "sig": 0.001, "bid": 0.25, "ask": 0.30, "bid_sz": 5, "ask_sz": 5, "result": 1}
    want = R.trade(e0, 1.0, 3.0)["net_c"]
    rmut("fee ignored in net", "(win - ask - fee(ask)) * 100.0", "(win - ask) * 100.0", lambda n: abs(n["trade"](e0, 1.0, 3.0)["net_c"] - want) > 1e-9)
    e1 = dict(e0, ask=0.99, bid=0.70, result=0)
    want1 = R.trade(e1, 1.0, 3.0)["net_c"]
    rmut("NO wins when the result is 1", '1 if e["result"] == 0 else 0)', '1 if e["result"] == 1 else 0)', lambda n: abs(n["trade"](e1, 1.0, 3.0)["net_c"] - want1) > 1e-9)
    rmut("NO bought at the yes bid instead of 1 - bid", "ask_no = 1.0 - e[\"bid\"]", "ask_no = e[\"bid\"]", lambda n: abs(n["trade"](e1, 1.0, 3.0)["net_c"] - want1) > 1e-9)
    rmut("size requirement dropped", 'if e["ask"] is not None and (e["ask_sz"] or 0) > 0:', 'if e["ask"] is not None:', lambda n: n["trade"](dict(e0, ask_sz=0, bid=None), 1.0, 3.0) is not None)
    rmut("edge threshold ignored", "if edge < edge_c - 1e-9:", "if False:", lambda n: n["trade"](dict(e0, ask=0.499, bid=None), 1.0, 3.0) is not None)
    rmut("guard skipped (lower bound not required)", "and lo is not None and lo > 0:", "and True:", lambda n: n["verdict"](10, 200, 1.0, -0.2, 3.0, 1.0) == "CANDIDATE")
    rmut("train mean not required", "if train_mean is not None and train_mean > 0 and", "if", lambda n: n["verdict"](10, 200, 1.0, 0.2, 3.0, -0.5) == "CANDIDATE")
    rmut("sample-size gate dropped", "if test_days < MIN_TEST_DAYS or n < MIN_TEST_N:", "if False:", lambda n: n["verdict"](1, 5, 1.0, 0.2, 3.0, 1.0) != "COLLECTING")
    ds = [f"d{i:02d}" for i in range(20)]
    rmut("train and test overlap", "return ds[:k], ds[k:]", "return ds, ds[k:]", lambda n: bool(set(n["split_days"](ds)[0]) & set(n["split_days"](ds)[1])))
    rmut("test days used to pick the cell", "cell = choose_cell(train)", "cell = choose_cell(test)", lambda n: n["analyse"](R.entries(*R.load(OUT["planted"][0])))["cell"] != R.analyse(R.entries(*R.load(OUT["planted"][0])))["cell"])
    rmut("mark tolerance widened", "MARK_TOL_S = 90", "MARK_TOL_S = 9000", lambda n: n["pick"]([{"ts": 1000 - 3600 + 200}], 1000, 60) is not None)
    rmut("near-strike exclusion dropped", "if abs(r[\"strike\"] / r[\"spot\"] - 1.0) < CF.EXCLUDE_NEAR:", "if False:",
         lambda n: len(n["entries"]({"t": [{"ts": 3600.0 * 5, "series": "s", "ticker": "t", "product": "P", "close_ts": 3600.0 * 6, "strike": 100.0, "yes_bid": .4, "yes_ask": .45, "yes_bid_sz": 1, "yes_ask_sz": 1,
                                            "spot": 100.0, "tleft": 3600.0}]}, {"P": [(3600.0 * 5 - 60 * k + 5, 100.0 * (1.001 if k % 2 else 1.0)) for k in range(0, 120)][::-1]}, {"t": 1})) > 0)
    rmut("unsettled markets entered", 'if tk not in res or not rows:', 'if not rows:', lambda n: len(n["entries"]({"t": [{"ts": 3600.0 * 5, "series": "s", "ticker": "t", "product": "P", "close_ts": 3600.0 * 6, "strike": 101.0, "yes_bid": .4, "yes_ask": .45,
                                                                                                                       "yes_bid_sz": 1, "yes_ask_sz": 1, "spot": 100.0, "tleft": 3600.0}]},
                                                                                   {"P": [(3600.0 * 5 - 60 * k + 5, 100.0 * (1.001 if k % 2 else 1.0)) for k in range(0, 120)][::-1]}, {})) > 0)


for name, fn in (("a", a_plan), ("b", b_run), ("b2", b_resolve), ("c", c_account_free), ("d", d_report), ("e", e_mutants)):
    section(name, fn)
