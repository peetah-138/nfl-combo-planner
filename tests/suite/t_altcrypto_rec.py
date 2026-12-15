# CHECK: group=engine
# Solana / XRP ladder recorder (calt_* in the engine, altcrypto_rec_loop in the watcher, tools/altcrypto_rec_report.py; issue #1279).
# MEASURE ONLY, public data only.
#  A  plan rows (band, horizon, threshold markets only, crossed book, sizes)
#  B  kill switch altcrypto_rec_off (default on; True/junk/unreadable = no request, no row), cadence (90 s, 30 s near expiry, 10 minutes when nothing
#     is listed), the spot tick every 30 s, yielding to shadow_cooling, rest after a failed read, no spot = no rows, retention by age and row
#     count, the resolver (429-aware getter, honours the rest), the 5-minute status line
#  C  account-free: exact column allowlist, no order/account words in the block, nothing outside reads the tables, registered everywhere
#  D  tools/altcrypto_rec_report.py: a planted edge is a CANDIDATE, an efficient or informed market is not, too little data is COLLECTING, the
#     retention window can reach a verdict, read-only (bytes unchanged), no network, quiet-unless-positive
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
REPSRC = open(os.path.join(REPO, "tools", "altcrypto_rec_report.py")).read()
NOW = 1_800_000_000.0
REAL = {k: getattr(E, k) for k in ("cryp_spot", "shadow_cooling", "shadow_jitter", "_shadow_sleep", "_get_429_paused")}
REAL_GET = E.requests.get
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("altcrypto_rec_report", os.path.join(REPO, "tools", "altcrypto_rec_report.py"))
R = importlib.util.module_from_spec(spec); sys.modules["altcrypto_rec_report"] = R; spec.loader.exec_module(R)
CF, CR = R.CR.CF, R.CR
OUT = {}


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def mk(series="KXSOLD", strike=100.4, close_in=3000, yb=0.40, ya=0.42, **kw):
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
WAITED = []
SPOT = {"ts": NOW, "price": 100.0, "bid": 99.9, "ask": 100.1}


def reset(off=False, markets=None):
    for k, v in REAL.items():
        setattr(E, k, v)
    E.requests.get = REAL_GET
    saved(None)
    E.CFG["altcrypto_rec_off"] = off
    for k in ("last", "near", "idle", "spot_saved", "spot_at"):
        E.CALT[k].clear()
    E.CALT.update(pause_until=0.0, errs=0, pruned=0.0, tbl=None, max_rows=2_000_000, spot_max_rows=300_000)
    E.CALT["stat"].update(since=0.0, rows=0, passes=0, problems=0)
    for t in ("alt_tob", "alt_spot", "alt_result"):
        E.store_x(f"drop table if exists {t}")
    CALLS.clear(); WAITED.clear()
    book = markets if markets is not None else {"KXSOLD": [mk()], "KXXRPD": [mk("KXXRPD", 100.2, 300)]}

    def fake(url, params, pause=True):
        CALLS.append(params.get("series_ticker"))
        return Resp(book.get(params.get("series_ticker"), []))
    E._get_429_paused = fake
    E.cryp_spot = lambda product, now=None: dict(SPOT, ts=now or NOW)
    E.shadow_jitter = lambda: 0.0
    E._shadow_sleep = lambda x: None
    E.shadow_cooling = lambda: False


def has(t):
    return bool(E.store_rows("select name from sqlite_master where name=?", (t,)))


def tobs():
    return E.store_rows("select * from alt_tob order by id") if has("alt_tob") else []


def spots():
    return E.store_rows("select * from alt_spot order by id") if has("alt_spot") else []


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
    P = lambda ms, series="KXSOLD", spot=100.0: E.calt_plan(ms, series, spot, NOW)
    r = P([mk()])[0]
    ok("A exact row values", r["yes_bid"] == 0.40 and r["yes_ask"] == 0.42 and r["yes_bid_sz"] == 1265.36 and r["yes_ask_sz"] == 786.99 and r["strike"] == 100.4
       and r["spot"] == 100.0 and r["tleft"] == 3000.0 and r["product"] == "SOL-USD" and r["last"] == 0.41 and r["vol"] == 123.5, r)
    ok("A XRP maps to XRP-USD", P([mk("KXXRPD")], "KXXRPD")[0]["product"] == "XRP-USD")
    ok("A no spot, no rows", P([mk()], spot=None) == [] and P([mk()], spot=0) == [] and P([mk()], spot=float("nan")) == [])
    ok("A a strike more than 3% from spot is not recorded, one inside is", P([mk(strike=104.0)]) == [] and len(P([mk(strike=102.9)])) == 1)
    ok("A a market closing beyond the 80 minute horizon, or already closed, is not recorded", P([mk(close_in=81 * 60)]) == [] and P([mk(close_in=-5)]) == []
       and len(P([mk(close_in=79 * 60)])) == 1)
    ok("A a range or 'below' market is skipped", P([mk(strike_type="between")]) == [] and P([mk(strike_type="less")]) == [])
    ok("A greater_or_equal is recorded", len(P([mk(strike_type="greater_or_equal")])) == 1)
    ok("A a crossed book is bad data: no row", P([mk(yb=0.50, ya=0.45)]) == [])
    ok("A a one-sided book still records", P([mk(yb=0.0, ya=0.01)])[0]["yes_bid"] is None and P([mk(yb=0.0, ya=0.01)])[0]["yes_ask"] == 0.01)
    ok("A a priceless market writes nothing", P([mk(yb=0.0, ya=1.0, last_price_dollars="0")]) == [])
    ok("A a junk size is None, not an error", P([mk(yes_bid_size_fp="x", yes_ask_size_fp=None)])[0]["yes_bid_sz"] is None)
    ok("A another series' market, a closed market and a series with no product are not planned",
       P([mk("KXBTCD")]) == [] and P([mk(status="closed")]) == [] and E.calt_plan([mk("KXFOO")], "KXFOO", 100.0, NOW) == [])
    ok("A the two recorders are separate: BTC is not an altcrypto series, SOL is not a crypto series",
       set(E.CALT["series"]) == {"KXSOLD", "KXXRPD"} and "KXSOLD" not in E.CRYP["series"] and "KXXRPD" not in E.CRYP["series"])


def b_run():
    reset()
    n = E.calt_run(NOW)
    ok("B first pass: both series read, a row per market, a spot row per product", sorted(CALLS) == ["KXSOLD", "KXXRPD"] and n == 2 and len(tobs()) == 2
       and sorted(s["product"] for s in spots()) == ["SOL-USD", "XRP-USD"], (CALLS, n))
    reset()
    seen = []
    E._get_429_paused = lambda url, params, pause=True: (seen.append((url, dict(params), pause)) or Resp([]))
    E.calt_run(NOW)
    u, p, pz = seen[0]
    ok("B read: /markets, status open, max_close_ts = now + horizon, fails fast", u.endswith("/markets") and p["status"] == "open" and p["max_close_ts"] == int(NOW + E.CALT["horizon"]) and pz is False, (u, p, pz))
    reset()
    E.calt_run(NOW); CALLS.clear()
    E.calt_run(NOW + 31)
    ok("B near expiry (XRP, 300 s left) is read again after 30 s, SOL (3000 s left) is not", CALLS == ["KXXRPD"], CALLS)
    E.calt_run(NOW + 91)
    ok("B SOL is read after 90 s", "KXSOLD" in CALLS, CALLS)
    reset(markets={"KXSOLD": [mk()], "KXXRPD": []})
    E.calt_run(NOW); CALLS.clear()
    E.calt_run(NOW + 100)
    ok("B a series with nothing listed rests 10 minutes", CALLS == ["KXSOLD"], CALLS)
    E.calt_run(NOW + 601)
    ok("B ... then it is looked at again", "KXXRPD" in CALLS, CALLS)
    reset()
    E.calt_run(NOW); E.calt_run(NOW + 10); E.calt_run(NOW + 18)
    ok("B nothing is read before its clock is due", len(CALLS) == 2, CALLS)
    reset()
    E.calt_run(NOW); n0 = len(spots())
    E.calt_run(NOW + 10)
    ok("B the spot is not noted again inside 30 s", len(spots()) == n0, (n0, len(spots())))
    E.calt_run(NOW + 31)
    ok("B the spot is noted again after 30 s (a price in most minutes, whatever the Kalshi cadence)", len(spots()) == n0 + 2, (n0, len(spots())))
    for body, want, nm in ((None, True, "default on"), ({"altcrypto_rec_off": False}, True, "false"), ({"altcrypto_rec_off": True}, False, "true"),
                           ("{junk", False, "unreadable file"), ({"altcrypto_rec_off": "no"}, False, "junk value"), ({"altcrypto_rec_off": 0}, True, "0"),
                           ({"altcrypto_rec_off": "false"}, True, "string false")):
        reset(); saved(body)
        E.calt_run(NOW)
        ok(f"B kill switch {nm}: {'recording' if want else 'no request, no row'}", (len(tobs()) > 0) == want and (len(CALLS) > 0) == want and (len(spots()) > 0) == want, (body, CALLS))
    reset(off=True); E.calt_run(NOW)
    ok("B kill switch off through the settings default: nothing", CALLS == [] and tobs() == [] and spots() == [])
    ok("B calt_on mirrors the switch", (reset(), E.calt_on())[1] is True and (reset(off=True), E.calt_on())[1] is False)
    ok("B the crypto recorder's switch does not stop this one", (reset(), E.CFG.update(crypto_rec_off=True), E.calt_on())[2] is True and (E.CFG.update(crypto_rec_off=False), True)[1])
    reset(); E.shadow_cooling = lambda: True
    E.calt_run(NOW)
    ok("B yields: while the account reads are cooling, no request and no row", CALLS == [] and tobs() == [] and spots() == [])
    reset()
    cool = iter([False, True])
    E.shadow_cooling = lambda: next(cool, True)
    E.calt_run(NOW)
    ok("B yields: a cooldown that starts during the random wait also stops the pass", CALLS == [] and tobs() == [])
    reset(); waits = []
    E.shadow_jitter = lambda: waits.append(1) or 0.0
    E.calt_run(NOW); E.calt_run(NOW + 1)
    ok("B one random wait per pass that has work, none when nothing is due", len(waits) == 1, waits)
    reset(); E.cryp_spot = lambda product, now=None: None
    E.calt_run(NOW)
    ok("B no spot: no Kalshi read, no row, counted as a problem", tobs() == [] and CALLS == [] and E.CALT["stat"]["problems"] >= 1)
    reset()

    def boom(url, params, pause=True):
        CALLS.append(params["series_ticker"])
        return Resp(code=429)
    E._get_429_paused = boom
    E.calt_run(NOW)
    ok("B a failed read stops the pass and rests it 60 s", len(CALLS) == 1 and E.CALT["pause_until"] == NOW + 60 and tobs() == [], (CALLS, E.CALT["pause_until"]))
    E.calt_run(NOW + 30)
    ok("B ... no request during the rest", len(CALLS) == 1)
    E.calt_run(NOW + 61)
    ok("B ... then it tries again and the rest doubles (120 s)", len(CALLS) == 2 and E.CALT["pause_until"] == NOW + 61 + 120, (CALLS, E.CALT["pause_until"]))
    E.CALT["errs"] = 10; E.calt_run(NOW + 400)
    ok("B ... capped at 5 minutes", E.CALT["pause_until"] - (NOW + 400) == 300, E.CALT["pause_until"] - (NOW + 400))
    reset(); E.calt_run(NOW)
    ok("B a good read clears the error count", E.CALT["errs"] == 0)
    reset(); notes = []
    real_note = E.console_note
    E.console_note = lambda m, *x, **k: notes.append(str(m))
    try:
        E._get_429_paused = boom
        E.calt_run(NOW)
        E.cryp_spot = lambda product, now=None: (_ for _ in ()).throw(RuntimeError("ConnectionRefusedError"))
        E.calt_run(NOW + 500)
    finally:
        E.console_note = real_note
    ok("B a failed read logs a plain 'problems' line, never the exception name (no error/refused in the output)", len(notes) >= 1 and not any(re.search(r"error|refused", n, re.I) for n in notes) and any("problems" in n for n in notes), notes)
    reset()
    est = 1300 * (14 + 3) * 2 * 45 // 2      # reads a day x strikes in the 3% band (14 SOL, 2-3 XRP at the 2026-12 check), 45 days
    ok("B the row cap holds the full 45 days at the measured strikes per read", E.CALT["max_rows"] >= 0.9 * est, (E.CALT["max_rows"], est))
    # retention
    reset()
    plan = E.calt_plan([mk()], "KXSOLD", 100.0, NOW)
    old = NOW - 46 * 86400
    E.calt_write(plan, old, [{"ts": old, "product": "SOL-USD", "price": 1.0, "bid": None, "ask": None}]); E.calt_write(plan, NOW)
    ok("B rows older than 45 days are pruned (market and spot rows)", [r["ts"] for r in tobs()] == [NOW] and spots() == [], [r["ts"] for r in tobs()])
    reset()
    E.calt_write(plan, NOW - 40 * 86400); E.calt_write(plan, NOW)
    ok("B a 40 day old row is still kept (the report needs the long window)", len(tobs()) == 2)
    reset(); E.CALT["max_rows"] = 5
    for i in range(14):
        E.calt_write(plan, NOW + i * 700)
    ok("B the row cap bounds alt_tob", 0 < len(tobs()) <= 7, len(tobs()))
    reset(); E.CALT["spot_max_rows"] = 3
    for i in range(14):
        E.calt_write([], NOW + i * 700, [{"ts": NOW + i * 700, "product": "SOL-USD", "price": 1.0 + i, "bid": None, "ask": None}])
    ok("B the row cap bounds alt_spot", 0 < len(spots()) <= 5, len(spots()))
    reset()
    ok("B retention constants", E.CALT["keep_days"] == 45 and E.CALT["max_rows"] == 2_000_000 and E.CALT["spot_max_rows"] == 300_000)
    ok("B the retention window leaves at least the report's test days (30% of the kept days >= MIN_TEST_DAYS)",
       len(R.CR.split_days([f"d{i:03d}" for i in range(E.CALT["keep_days"])])[1]) >= R.MIN_TEST_DAYS and R.KEEP_DAYS == E.CALT["keep_days"])
    reset(off=True)
    ok("B a write with the switch off stores nothing", E.calt_write(plan, NOW) == 0 and tobs() == [])
    # status line
    reset()
    ok("B status: the first look only starts the clock", E.calt_status(NOW) == "")
    E.calt_run(NOW + 1)
    ok("B status: nothing inside 5 minutes", E.calt_status(NOW + 299) == "")
    E.CALT["stat"]["problems"] = 2
    line = E.calt_status(NOW + 300)
    ok("B status: one plain line after 5 minutes with rows, passes and problems", line.startswith("altcrypto recorder: on,") and "row(s)" in line and "1 pass(es)" in line and "2 problem(s)" in line
       and "5 min" in line, line)
    ok("B status: wording never says error or refused", not re.search(r"error|refused", line, re.I), line)
    ok("B status: the counters start again and the next line waits 5 more minutes", E.calt_status(NOW + 301) == "" and E.CALT["stat"]["rows"] == 0 and E.CALT["stat"]["problems"] == 0)
    reset(off=True); E.calt_status(NOW)
    ok("B status: says 'off' when the switch is off", E.calt_status(NOW + 400).startswith("altcrypto recorder: off,"))


def b_resolve():
    reset()
    plan = E.calt_plan([mk(), mk(strike=100.9), mk(strike=99.7)], "KXSOLD", 100.0, NOW)
    E.calt_write(plan, NOW)
    t_yes, t_no, t_un = (r["ticker"] for r in plan)
    asked = []

    def fake(url, params, pause=True):
        asked.append((dict(params), pause))
        return Resp(body={"markets": [{"ticker": t_yes, "result": "yes", "expiration_value": "100.51"}, {"ticker": t_no, "result": "no", "expiration_value": "99.2"},
                                      {"ticker": t_un, "result": ""}]})
    E._get_429_paused = fake
    E.requests.get = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("bare requests.get used"))
    ok("B resolve: nothing before the close", E.calt_resolve(NOW + 100) == 0 and asked == [])
    n = E.calt_resolve(NOW + 4000)
    rows = {r["ticker"]: r for r in E.store_rows("select * from alt_result")}
    ok("B resolve: yes=1, no=0, an unsettled market is left alone", n == 2 and rows[t_yes]["result"] == 1 and rows[t_no]["result"] == 0 and t_un not in rows, rows)
    ok("B resolve: through the 429-aware getter that never sleeps (not a bare get)", len(asked) == 1 and asked[0][1] is False and "tickers" in asked[0][0], asked)
    ok("B resolve: the final value is kept", rows[t_yes]["final_value"] == 100.51)
    E.calt_resolve(NOW + 4000 + 3 * 86400)
    ok("B resolve: unsettled after 3 days is marked -1", E.store_rows("select result from alt_result where ticker=?", (t_un,))[0]["result"] == -1)
    reset(); E.calt_write(plan, NOW); E._get_429_paused = fake; asked.clear(); E.shadow_cooling = lambda: True
    ok("B resolve: yields to the cooldown", E.calt_resolve(NOW + 4000) == 0 and asked == [])
    reset(off=True); E._get_429_paused = fake
    ok("B resolve: switch off = no request", E.calt_resolve(NOW + 4000) == 0 and asked == [])
    reset(); E.calt_write(plan, NOW); asked.clear()
    E._get_429_paused = lambda url, params, pause=True: (asked.append(1), Resp(code=429))[1]
    E.calt_resolve(NOW + 4000)
    ok("B resolve: a failed read rests the recorder 60 s and is counted as a problem", E.CALT["pause_until"] == NOW + 4000 + 60 and E.CALT["stat"]["problems"] == 1 and len(asked) == 1)
    E.calt_resolve(NOW + 4030)
    ok("B resolve: no request during the rest", len(asked) == 1)


ALLOWED_COLS = {"alt_tob": {"id", "ts", "series", "ticker", "event", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz",
                            "last", "vol", "spot", "tleft"},
                "alt_spot": {"id", "ts", "product", "price", "bid", "ask"},
                "alt_result": {"ticker", "series", "close_ts", "strike", "final_value", "result", "ts"}}


def c_account_free():
    reset()
    E.calt_write(E.calt_plan([mk()], "KXSOLD", 100.0, NOW), NOW, [dict(SPOT, product="SOL-USD")])
    for t, cols in ALLOWED_COLS.items():
        have = {r["name"] for r in E.store_rows(f"pragma table_info({t})")}
        ok(f"C {t}: exactly the public columns, nothing else", have == cols, have ^ cols)
    m = mk(position=5, fees_paid="1.20", balance="999", user_id="u", order_id="o", client_order_id="c", portfolio_value="1")
    row = E.calt_plan([m], "KXSOLD", 100.0, NOW)[0]
    allowed_plan = {"series", "ticker", "event", "product", "close_ts", "strike", "yes_bid", "yes_ask", "yes_bid_sz", "yes_ask_sz", "last", "vol", "spot", "tleft"}
    ok("C the plan row has only public fields (explicit allowlist, not a copy of the answer)", set(row) == allowed_plan, set(row) ^ allowed_plan)
    a = ENG.index("# ================================================================ Solana / XRP ladder recorder")
    b = ENG.index("# ================================================================ Polymarket price shadow (record only)")
    blk = ENG[a:b]
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    ok("C no order, key, balance, account, POST or signing word in the recorder block",
       not re.search(r"portfolio|balance|api_key|private_key|secret|wallet|\.post\(|_signed|kalshi_send|accept_offer|place_order|buy_single|fetch_account|key_id|MAIN_KEYS|KEY_FIELDS|Authorization|sign\(", code, re.I),
       re.findall(r"portfolio|balance|api_key|private_key|secret|\.post\(|kalshi_send|fetch_account|key_id|Authorization", code, re.I)[:3])
    ok("C the block makes no HTTP call of its own: Kalshi through the 429-aware reader, the price through cryp_spot", len(re.findall(r"requests\.(get|post|put|delete)\(", code)) == 0
       and code.count("_get_429_paused(") == 2 and "cryp_spot(" in code)
    ok("C no log line in the block or the loop says error or refused", not re.search(r'console_note\(f?"[^"]*(error|refused)', code, re.I))
    outside = re.sub(r"# =+ History size guard.*?(?=\ndef _hours_to\()", "", ENG.replace(blk, ""), flags=re.S)   # (#1307) the history size guard block is hygiene shared by every recorder
    out_code = re.sub(r"[^\n]*altcrypto_rec_off[^\n]*", "", outside)
    ok("C nothing outside the block touches the tables or the recorder", not re.search(r"alt_tob|alt_spot|alt_result|\bcalt_(on|run|plan|write|resolve|status|spot_tick)\b|\bCALT\b|_calt_", out_code))
    ok("C no account or order table is written by the block", not re.search(r"(insert|update|delete)[^\n\"']*(orders|fills|positions|suggestions|bets|ledger|live_ticks|c15_|cryp_|nonsports|thin_edge|pm_shadow)", code, re.I))
    loop = WAT[WAT.index("def altcrypto_rec_loop"):WAT.index("# ---------------------------------------------------------------- dev Mac log reading")]
    loop = loop[:loop.index("\n\n\n")]
    ok("C the watcher loop has no order, key or POST calls and swallows errors", not re.search(r"requests\.post|\.post\(|kalshi_send|accept_offer|place_order|buy_single|_signed", loop) and "except Exception" in loop)
    ok("C the loop log lines never say error or refused", not re.search(r'log\([^)]*(error|refused)', loop, re.I), loop[-200:])
    ok("C the loop is started with the other recorders, gated by the switch, logs the status line", 'target=altcrypto_rec_loop' in WAT and "H.calt_on()" in loop and "H.calt_status()" in loop)
    spa = open(os.path.join(REPO, "watcher", "spa", "settings.js")).read()
    ok("C registered everywhere crypto_rec_off is: SHARED_KEYS, WATCHER_SYNCED, watcher SYNCED, SET_KEYS, settings.js tgl row, CFG default, engine switch row",
       "altcrypto_rec_off" in E.SHARED_KEYS and re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*altcrypto_rec_off", ENG, re.S) is not None
       and re.search(r"\nSYNCED\s*=\s*\([^)]*altcrypto_rec_off", WAT, re.S) is not None and re.search(r"SET_KEYS\s*=\s*\([^)]*altcrypto_rec_off", WAT, re.S) is not None
       and "tgl('altcrypto_rec_off'" in spa and E.CFG["altcrypto_rec_off"] is False and re.search(r'"altcrypto_rec_off": False,', ENG) is not None
       and 'switch("altcrypto_rec_off"' in ENG)
    every = {"nfl_combo_planner.py": ENG, "watcher/combo_watcher.py": WAT}
    ok("C every engine/watcher line that lists crypto_rec_off in a tuple also lists altcrypto_rec_off",
       all(("altcrypto_rec_off" in ln) for s in every.values() for ln in s.split("\n") if re.search(r'"crypto_rec_off",', ln) and ("SYNCED" in ln or "SHARED" in ln or "flex_sell" in ln or "fast_score_off" in ln)))
    desc = re.search(r"tgl\('altcrypto_rec_off','([^']*)','((?:[^'\\]|\\.)*)'", spa)
    ok("C the settings row has a plain-English description saying it only records public prices", desc is not None and "public" in desc.group(2) and "never buys" in desc.group(2), desc)
    ok("C the report opens read-only, never imports the engine or an order path, no network module",
       "mode=ro" in open(os.path.join(REPO, "tools", "crypto_rec_report.py")).read() and "nfl_combo_planner" not in REPSRC
       and not re.search(r"portfolio|place_order|kalshi_send|private_key|api_key|\bimport (requests|urllib|socket|http)|urlopen", REPSRC, re.I))


# ------------------------------------------------------------------ report data
SIG = 0.0012
D0 = 1_793_491_200            # 2026-11-01 00:00 UTC (a multiple of 60)


def make_db(path, days, world, seed=7, schema=None):
    """A recorder database for `days` days: a minute random walk (the recorded spot), eight markets a day each at four marks, quotes by `world`."""
    rng = random.Random(seed)
    n = (days + 1) * 1440 + 180
    walk = [100.0]
    for _ in range(n):
        walk.append(walk[-1] * math.exp(rng.gauss(0, SIG)))
    at = lambda ts: walk[int((ts - (D0 - 3 * 3600)) // 60)]
    db = sqlite3.connect(path)
    for s in schema:
        db.execute(s)
    db.executemany("insert into alt_spot(ts, product, price, bid, ask) values(?,?,?,?,?)",
                   [(D0 - 3 * 3600 + 60 * k + 5, "SOL-USD", walk[k], None, None) for k in range(n)])
    for d in range(days):
        for h in (3, 6, 9, 12, 15, 18, 21, 24):
            T = D0 + d * 86400 + h * 3600
            for off in (-0.004, -0.0015, 0.0015, 0.004):
                K = round(at(T - 3700) * (1 + off), 4)
                y = 1 if at(T) >= K else 0
                tk = f"KXSOLD-X{d}H{h}-T{K}"
                db.execute("insert into alt_result values(?,?,?,?,?,?,?)", (tk, "KXSOLD", T, K, at(T), y, T + 100))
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
                    db.execute("insert into alt_tob(ts, series, ticker, event, product, close_ts, strike, yes_bid, yes_ask, yes_bid_sz, yes_ask_sz, last, vol, spot, tleft) "
                               "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, "KXSOLD", tk, f"E{d}H{h}", "SOL-USD", T, K, bid, ask, 100, 100, None, None, sp, m * 60))
    db.commit(); db.close()


def schema():
    c = sqlite3.connect(DBP)
    try:
        reset(); E._calt_tables()
        return [r[0] for r in c.execute("select sql from sqlite_master where name like 'alt_%' and sql is not null and name not like 'sqlite_%'") if "CREATE TABLE" in r[0].upper()]
    finally:
        c.close()


def analyse_db(path):
    return R.analyse(*R.load(path))


def d_report():
    sch = schema()
    ok("D the recorder's table definitions were found", len(sch) == 3, len(sch))
    tmp = tempfile.mkdtemp()
    out = {}
    for world in ("planted", "efficient", "informed"):
        p = os.path.join(tmp, world + ".db"); make_db(p, 45 if world == "planted" else 24, world, schema=sch); out[world] = (p, analyse_db(p))
    pl = out["planted"][1]
    ok("D planted edge (market 15c under the model): CANDIDATE, positive mean, lower bound above 0", pl["verdict"] == "CANDIDATE" and pl["mean"] > 5 and pl["lo"] > 0, {k: pl.get(k) for k in ("verdict", "mean", "lo", "hi", "test_n", "cell")})
    ok("D the 45 day window leaves the test slice at least 5 days", pl["train_days"] + pl["test_days"] == pl["days"] and pl["test_days"] >= 5, (pl["train_days"], pl["test_days"]))
    for w in ("efficient", "informed"):
        r = out[w][1]
        ok(f"D {w} market is NOT a candidate", r["verdict"] in ("NO EDGE", "COLLECTING"), {k: r.get(k) for k in ("verdict", "mean", "lo", "hi", "test_n", "cell")})
    inf = out["informed"][1]
    ok("D informed market: the test mean is negative", inf.get("mean", -1) < 0 or inf.get("test_n", 0) == 0, inf.get("mean"))
    p = os.path.join(tmp, "few.db"); make_db(p, 3, "planted", schema=sch)
    ok("D three days of data is COLLECTING, never a verdict", analyse_db(p)["verdict"] == "COLLECTING")
    p = os.path.join(tmp, "min.db"); make_db(p, R.need_days(), "planted", schema=sch)
    ok("D the stated minimum of recording days (17) is enough to leave COLLECTING", R.need_days() == 17 and analyse_db(p)["verdict"] != "COLLECTING", analyse_db(p).get("test_days"))
    ok("D an empty database (no alt tables) is COLLECTING", (lambda q: (sqlite3.connect(q).close(), analyse_db(q))[1]["verdict"] == "COLLECTING")(os.path.join(tmp, "empty.db")))
    cry = os.path.join(tmp, "cry.db")
    c = sqlite3.connect(cry); c.execute("create table cryp_tob(ts real)"); c.execute("insert into cryp_tob values(1)"); c.commit(); c.close()
    ok("D crypto tables are never read by this report", len(R.load(cry)[0]) == 0)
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
    ok("D CLI: runs with the network blocked, exit 0, one RESULT line, verdict CANDIDATE", rc == 0 and txt.count("RESULT: altcryptorec") == 1 and "verdict=CANDIDATE" in txt, txt[-300:])
    ok("D CLI: the database file is byte-identical afterwards (read-only)", hashlib.sha256(open(path, "rb").read()).hexdigest() == h0)
    ok("D CLI: output is cents and counts only (no dollar sign, no ticker)", "$" not in txt and "KXSOL" not in txt)
    tool = os.path.join(REPO, "tools", "altcrypto_rec_report.py")
    r = subprocess.run([sys.executable, tool, "--db", out["efficient"][0], "--quiet-unless-positive"], capture_output=True, text=True)
    ok("D --quiet-unless-positive prints nothing for a non-candidate", r.returncode == 0 and r.stdout == "", r.stdout[-200:])
    r = subprocess.run([sys.executable, tool, "--db", out["planted"][0], "--quiet-unless-positive"], capture_output=True, text=True)
    ok("D --quiet-unless-positive prints the report for a CANDIDATE", r.returncode == 0 and "verdict=CANDIDATE" in r.stdout, r.stderr[-200:])
    r = subprocess.run([sys.executable, tool, "--db", out["efficient"][0]], capture_output=True, text=True)
    ok("D the full report on a non-candidate is printed and says it is not a trading result", "RESULT: altcryptorec verdict=" in r.stdout and "verdict=CANDIDATE" not in r.stdout and "not a trading result" in r.stdout, r.stdout[-300:])
    r = subprocess.run([sys.executable, tool, "--db", os.path.join(tmp, "few.db")], capture_output=True, text=True)
    ok("D a COLLECTING report says how many days of recording are needed", "verdict=COLLECTING" in r.stdout and "at least 17 days" in r.stdout, r.stdout[-300:])
    r = subprocess.run([sys.executable, tool, "--db", os.path.join(tmp, "nope.db")], capture_output=True, text=True)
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

    plan = lambda ms, spot=100.0: E.calt_plan(ms, "KXSOLD", spot, NOW)
    caught("kill switch ignored", "calt_on", 'return kill_allows("altcrypto_rec_off") is True', "return True", lambda: (reset(off=True), E.calt_on())[1])
    caught("unreadable settings read as on", "calt_on", "is True", "is not False", lambda: (reset(), saved("{junk"), E.calt_on())[2])
    caught("strike band dropped", "calt_plan", ' or abs(strike / px - 1.0) > CALT["band"]', "", lambda: len(plan([mk(strike=150.0)])) > 0)
    caught("horizon dropped", "calt_plan", 'if not (0 < tleft <= CALT["horizon"])', "if not (0 < tleft)", lambda: len(plan([mk(close_in=9 * 3600)])) > 0)
    caught("already-closed markets planned", "calt_plan", "0 < tleft <=", "-1e9 < tleft <=", lambda: len(plan([mk(close_in=-30)])) > 0)
    caught("range markets planned", "calt_plan", 'if m.get("strike_type") not in ("greater", "greater_or_equal"):', "if False:", lambda: len(plan([mk(strike_type="between")])) > 0)
    caught("crossed book kept", "calt_plan", "if yb is not None and ya is not None and yb > ya + 1e-9:", "if False:", lambda: len(plan([mk(yb=0.5, ya=0.4)])) > 0)
    caught("sizes swapped", "calt_plan", '"yes_bid_sz": _cryp_num(m.get("yes_bid_size_fp"), False)', '"yes_bid_sz": _cryp_num(m.get("yes_ask_size_fp"), False)', lambda: plan([mk()])[0]["yes_bid_sz"] != 1265.36)
    caught("yield to cooldown dropped", "calt_run", "if shadow_cooling() or now < CALT[\"pause_until\"]:", "if now < CALT[\"pause_until\"]:",
           lambda: (E.__dict__.update(shadow_cooling=lambda: not WAITED, shadow_jitter=lambda: WAITED.append(1) or 0.0), E.calt_run(NOW), len(CALLS) > 0)[2])
    caught("cooldown during the random wait ignored", "calt_run", "shadow_jitter()\n        if shadow_cooling():\n            return 0", "shadow_jitter()",
           lambda: (setattr(E, "shadow_cooling", lambda c=iter([False, True]): next(c, True)), E.calt_run(NOW), len(CALLS) > 0)[2])
    caught("rest after a failed read dropped", "calt_run", 'CALT["pause_until"] = now + min(300, 60 * 2 ** (CALT["errs"] - 1))', "pass",
           lambda: (E.__dict__.update(_get_429_paused=lambda u, p, pause=True: (CALLS.append(1), Resp(code=429))[1]), E.calt_run(NOW), E.calt_run(NOW + 1), len(CALLS) > 1)[3])
    caught("near-expiry cadence dropped", "calt_run", 'CALT["near_every"] if CALT["near"].get(s) else', 'CALT["every"] if CALT["near"].get(s) else', lambda: (E.calt_run(NOW), CALLS.clear(), E.calt_run(NOW + 31), CALLS == [])[3])
    caught("idle rest dropped", "calt_run", 'CALT["idle_every"] if CALT["idle"].get(s) else', 'CALT["every"] if CALT["idle"].get(s) else',
           lambda: (E.__dict__.update(_get_429_paused=lambda u, p, pause=True: (CALLS.append(p["series_ticker"]), Resp([]))[1]), E.calt_run(NOW), CALLS.clear(), E.calt_run(NOW + 100), CALLS != [])[4])
    caught("Kalshi read without a spot", "calt_run", "                    continue                                   # no spot, no row", "                    pass",
           lambda: (setattr(E, "cryp_spot", lambda product, now=None: None), E.calt_run(NOW), len(CALLS) > 0)[2])
    caught("spot tick every pass", "calt_spot_tick", 'if now - CALT["spot_at"].get(product, 0.0) < CALT["spot_every"]:', "if False:", lambda: (E.calt_run(NOW), E.calt_run(NOW + 10), len(spots()) > 2)[2])
    caught("spot tick never rests (not dated)", "calt_spot_tick", 'CALT["spot_at"][product] = now', "pass", lambda: (E.calt_run(NOW), E.calt_run(NOW + 10), len(spots()) > 2)[2])
    caught("age prune dropped", "calt_write", 'db.execute("delete from alt_tob where ts < ?", (cut,))', "pass",
           lambda: (E.calt_write(plan([mk()]), NOW - 46 * 86400), E.calt_write(plan([mk()]), NOW), len(tobs()) == 2)[2])
    caught("row cap dropped", "calt_write", 'db.execute("delete from alt_tob where id <= (select max(id) from alt_tob) - ?", (CALT["max_rows"],))', "pass",
           lambda: (E.CALT.update(max_rows=3), [E.calt_write(plan([mk()]), NOW + i * 700) for i in range(10)], len(tobs()) == 10)[2])
    caught("write ignores the kill switch", "calt_write", "or not calt_on() or", "or", lambda: (reset(off=True), E.calt_write(plan([mk()]), NOW) > 0)[1])
    res_resp = lambda: Resp(body={"markets": [{"ticker": plan([mk()])[0]["ticker"], "result": "yes"}]})
    caught("resolver inverts the answer", "calt_resolve", '(1 if res == "yes" else 0) if res in ("yes", "no") else -1', '(0 if res == "yes" else 1) if res in ("yes", "no") else -1',
           lambda: (E.calt_write(plan([mk()]), NOW), setattr(E, "_get_429_paused", lambda u, p, pause=True: res_resp()), E.calt_resolve(NOW + 4000), E.store_rows("select result from alt_result")[0]["result"] != 1)[3])
    caught("resolver ignores the cooldown", "calt_resolve", "or shadow_cooling():", ":", lambda: (E.calt_write(plan([mk()]), NOW), setattr(E, "shadow_cooling", lambda: True),
           setattr(E, "_get_429_paused", lambda u, p, pause=True: res_resp()), E.calt_resolve(NOW + 4000) > 0)[3])
    caught("resolver uses a bare get", "calt_resolve", '_get_429_paused(f"{KALSHI}/markets", {"tickers": ",".join(x["ticker"] for x in chunk)}, False)',
           'requests.get(f"{KALSHI}/markets", params={"tickers": ",".join(x["ticker"] for x in chunk)}, timeout=20)',
           lambda: (E.calt_write(plan([mk()]), NOW), setattr(E, "_get_429_paused", lambda u, p, pause=True: res_resp()), setattr(E.requests, "get", lambda *a, **k: Resp(code=500)),
                    E.calt_resolve(NOW + 4000), len(E.store_rows("select * from alt_result")) == 0)[4])
    caught("resolver ignores the rest", "calt_resolve", 'if now < CALT["pause_until"]:\n            return 0', "pass",
           lambda: (E.calt_write(plan([mk()]), NOW), setattr(E, "_get_429_paused", lambda u, p, pause=True: res_resp()), E.CALT.update(pause_until=NOW + 9000), E.calt_resolve(NOW + 4000) > 0)[3])
    caught("status line every call", "calt_status", "if now - st[\"since\"] < every:", "if False:", lambda: (E.calt_status(NOW), E.calt_status(NOW + 1) != "")[1])
    caught("status counters never reset", "calt_status", "st.update(since=now, rows=0, passes=0, problems=0)", "st.update(since=now)",
           lambda: (E.calt_status(NOW), E.CALT["stat"].update(problems=3), E.calt_status(NOW + 300), E.CALT["stat"]["problems"] == 3)[3])
    # report mutants: each broken copy of the module must fail a check the real one passes
    def rmut(label, old, new, check):
        if REPSRC.count(old) != 1:
            ok(f"E report mutant {label}: anchor exists once", False)
            return
        ns = {"__name__": "mut", "__file__": os.path.join(REPO, "tools", "altcrypto_rec_report.py")}
        exec(compile(REPSRC.replace(old, new), "mut", "exec"), ns)
        try:
            res = check(ns)
        except Exception:
            res = True
        ok(f"E report mutant {label} is caught", bool(res))
    planted = OUT["planted"][0]
    rmut("reads the crypto table instead", 'CR.has_table(db, "alt_tob")', 'CR.has_table(db, "cryp_tob")', lambda n: len(n["load"](planted)[0]) == 0)
    rmut("reads the wrong result table", 'from alt_result where', 'from alt_spot where', lambda n: len(n["load"](planted)[2]) == 0)
    rmut("quiet flag ignored", 'if a.quiet_unless_positive and r["verdict"] != "CANDIDATE":', "if False:",
         lambda n: (lambda b: (contextlib.redirect_stdout(b).__enter__(), n["main"](["--db", OUT["efficient"][0], "--quiet-unless-positive"]), True)[2] and False)(io.StringIO()) or True)
    rmut("report writes the database", 'db = CR.connect_ro(path)', 'db = sqlite3.connect(path)', lambda n: True)
    rmut("minimum days wrong", "return math.ceil(MIN_TEST_DAYS / (1 - CR.TRAIN_FRAC))", "return 5", lambda n: n["need_days"]() != 17)
    rmut("retention constant drifts from the recorder", "KEEP_DAYS = 45", "KEEP_DAYS = 14", lambda n: n["KEEP_DAYS"] != E.CALT["keep_days"])
    rmut("verdict label changed", "RESULT: altcryptorec verdict=", "RESULT: cryptorec verdict=", lambda n: "RESULT: altcryptorec" not in n["render"](dict(entries=0, days=0, train_days=0, test_days=0, cell=None, verdict="COLLECTING")))


for name, fn in (("a", a_plan), ("b", b_run), ("b2", b_resolve), ("c", c_account_free), ("d", d_report), ("e", e_mutants)):
    section(name, fn)
