# CHECK: group=engine
# CHECK_PORT_BASE for ad-hoc runs: 64706
# tools/incentive_scan.py with a FAKE api (no network): active liquidity programs scored from order books, the reference
# price rule, fee and drift cost, the proxy fallback when the endpoint is not public, the three RESULT lines, cents and
# counts only, GET-only, read-only history file, no engine import.
import os, io, re, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback, time
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("I", os.path.join(REPO, "tools", "incentive_scan.py"))
I = importlib.util.module_from_spec(spec); spec.loader.exec_module(I)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
NOW = 1_796_000_000.0   # fixed clock
ISO = lambda t: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


class Fake:
    """Fake public api: routes maps a path to JSON or an ApiError instance."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, path, params=None):
        self.calls.append((path, dict(params or {})))
        r = self.routes.get(path)
        if r is None:
            for k, v in self.routes.items():
                if path.startswith(k):
                    r = v
        if isinstance(r, Exception):
            raise r
        if r is None:
            raise I.ApiError("HTTP 404")
        return r


def prog(t, reward=1_000_000, target=1000, days=1, ends_in=86400 * 3, kind="liquidity"):
    end = NOW + ends_in
    return {"market_ticker": t, "incentive_type": kind, "period_reward": reward, "target_size": target,
            "start_date": ISO(end - days * 86400), "end_date": ISO(end)}


def book(yes, no):
    return {"orderbook": {"yes": yes, "no": no}}


def go(api, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = I.run(api, now=NOW, pause=0, **kw)
    return code, s, buf.getvalue()


def a_pure():
    ref, ahead = I.reference_price([(60, 50), (59, 100), (58, 300)], 1000)   # need 200: 50, 150, 450 -> price 58
    ok("A reference price walks down until 1/5 of the target is covered", ref == 58 and ahead == 450, (ref, ahead))
    ok("A a book too thin for a reference returns None", I.reference_price([(60, 5)], 1000)[0] is None)
    y, n = I.parse_book({"orderbook_fp": {"yes_dollars": [["0.4000", "10.00"], ["0.5500", "20.00"]], "no_dollars": [["0.3000", "5"]]}})
    ok("A dollar-string book is parsed to cents best bid first", y[0] == (55.0, 20.0) and n == [(30.0, 5.0)], (y, n))
    ok("A cents book is parsed", I.parse_book(book([[40, 3], [45, 4]], [[50, 2]]))[0][0] == (45.0, 4.0))
    ok("A reward unit: 1,000,000 is 10,000 cents", I.parse_program(prog("X"), NOW)["reward_c_day"] == 10000.0)
    ok("A ended and non-liquidity programs are dropped", I.parse_program(prog("X", ends_in=-10 * 86400), NOW) is None and I.parse_program(prog("X", kind="volume"), NOW) is None)
    ok("A a 2-day period is halved to a per-day reward", I.parse_program(prog("X", days=2, reward=2_000_000), NOW)["reward_c_day"] == 10000.0)
    ok("A fee is zero at the price extremes and about 1.75c at 50c", I.fee_cents(0, 1) == 0 and abs(I.fee_cents(50, 1) - 1.75) < 0.01, I.fee_cents(50, 1))


def b_ticker_escaped():
    odd = "KXA/B?x=1#2"
    api = Fake({"/incentive_programs": {"incentive_programs": [prog(odd)]}, "/markets/KXA%2FB%3Fx%3D1%232/orderbook": book([[50, 210]], [[48, 210]])})
    code, s, text = go(api, size=100, top=10)
    ok("B2 an API-supplied ticker is percent-escaped in the order book path (no slash, query or fragment injection)",
       any(p == "/markets/KXA%2FB%3Fx%3D1%232/orderbook" for p, _ in api.calls) and not any("?" in p or "#" in p for p, _ in api.calls), api.calls)


def b_incentive_mode():
    deep = book([[50, 1000], [49, 1000]], [[48, 1000], [47, 1000]])        # lots ahead of us: small share
    thin = book([[50, 210]], [[48, 210]])                                   # only 210 ahead: big share
    routes = {"/incentive_programs": {"incentive_programs": [prog("KXDEEP-1", 2_000_000), prog("KXTHIN-1", 2_000_000),
                                                           prog("KXFAR-1", 1_000_000, ends_in=86400 * 400), prog("KXVOL-1", kind="volume")]},
              "/markets/KXDEEP-1/orderbook": deep, "/markets/KXTHIN-1/orderbook": thin, "/markets/KXFAR-1/orderbook": thin}
    api = Fake(routes)
    code, s, text = go(api, size=100, top=10)
    rows = {r["ticker"]: r for r in s["rows"]}
    ok("B exits 0 in incentive mode", code == 0 and s["mode"] == "incentive", s.get("mode"))
    ok("B volume program ignored, three liquidity programs ranked", set(rows) == {"KXDEEP-1", "KXTHIN-1", "KXFAR-1"}, list(rows))
    ok("B thin book earns more per dollar than the deep book", rows["KXTHIN-1"]["reward_c_per_dollar_day"] > rows["KXDEEP-1"]["reward_c_per_dollar_day"])
    ok("B share is our size over size ahead plus ours (100 / (100+210))", abs(rows["KXTHIN-1"]["share_yes"] - 100 / 310) < 0.001, rows["KXTHIN-1"]["share_yes"])
    ok("B ranked best reward per dollar first", s["rows"][0]["ticker"] in ("KXTHIN-1", "KXFAR-1"))
    ok("B three RESULT lines", len(re.findall(r"^RESULT incentive_(api|scored|verdict):", text, re.M)) == 3, text[-400:])
    ok("B a program running past 2027-01-01 is counted as renewed", "renewed_past_2027_01_01=1" in text, text[-500:])
    ok("B only GET to public endpoints, no order paths", all(p.startswith(("/incentive_programs", "/markets")) and "order" not in p.replace("orderbook", "") for p, _ in api.calls), api.calls)
    ok("B cents and counts only: no dollar sign", "$" not in text)


def c_proxy():
    mk = lambda t, b, a, v: {"ticker": t, "yes_bid": b, "yes_ask": a, "volume_24h": v, "open_interest": 10}
    api = Fake({"/incentive_programs": I.ApiError("HTTP 401"),
                "/markets": {"markets": [mk("AAA", 40, 42, 1000), mk("BBB", 40, 50, 5000), mk("CCC", 50, 49, 9), {"ticker": "DDD"}]}})
    code, s, text = go(api)
    ok("C an unreadable endpoint falls back to the proxy and says so", code == 0 and s["mode"] == "proxy" and "NO public incentive field" in text and "public=no" in text, text[:300])
    ok("C proxy ranks volume per cent of spread (AAA 500 beats BBB 500? tie broken by order, crossed book dropped)", [r["ticker"] for r in s["rows"]] in (["AAA", "BBB"], ["BBB", "AAA"]), [r["ticker"] for r in s["rows"]])
    ok("C verdict is proxy-only", "RESULT incentive_verdict: PROXY_ONLY_NO_REWARD_DATA" in text)
    code, s, text = go(Fake({"/incentive_programs": {"incentive_programs": []}, "/markets": {"markets": []}}))
    ok("C empty everything is INCONCLUSIVE, exit 0", code == 0 and "incentive_verdict: INCONCLUSIVE" in text and "public=empty" in text)
    code, s, text = go(Fake({"/incentive_programs": I.ApiError("URLError"), "/markets": I.ApiError("URLError")}))
    ok("C Kalshi unreachable still exits 0 with three RESULT lines", code == 0 and len(re.findall(r"^RESULT ", text, re.M)) == 3)


def d_history():
    p = os.path.join(TMP, "h.db")
    db = sqlite3.connect(p); db.execute("create table other(a)"); db.commit(); db.close()
    before = hashlib.md5(open(p, "rb").read()).hexdigest()
    api = Fake({"/incentive_programs": {"incentive_programs": [prog("KXTHIN-1")]}, "/markets/KXTHIN-1/orderbook": book([[50, 210]], [[48, 210]])})
    code, s, text = go(api, db_path=p)
    ok("D a history file with no data still works and says drift was not used", code == 0 and "adverse drift NOT used" in text, text[-600:])
    ok("D the history file is byte-identical afterwards", hashlib.md5(open(p, "rb").read()).hexdigest() == before)
    ok("D a missing history file exits 2", go(api, db_path=os.path.join(TMP, "nope.db"))[0] == 2)
    # adverse drift raises the cost per fill and lowers fill room
    lo = I.score_program(I.parse_program(prog("T"), NOW), book([[50, 210]], [[48, 210]]), 100, 1.0, 0.0)
    hi = I.score_program(I.parse_program(prog("T"), NOW), book([[50, 210]], [[48, 210]]), 100, 1.0, 2.0)
    ok("D adverse drift lowers fill room", hi["fill_room_pct"] < lo["fill_room_pct"] and hi["cost_c_per_fill"] > lo["cost_c_per_fill"], (lo, hi))
    ok("D zero maker fee ratio leaves only drift as the cost", I.score_program(I.parse_program(prog("T"), NOW), book([[50, 210]], [[48, 210]]), 100, 0.0, 0.0)["fill_room_pct"] is None)


def e_source():
    src = open(os.path.join(REPO, "tools", "incentive_scan.py")).read()
    ok("E no engine import", not re.search(r"^\s*(import|from)\s+(nfl_combo_planner|requests)", src, re.M))
    ok("E GET only: no POST/DELETE/PUT, no auth header, no key", not re.search(r"method=\"(POST|DELETE|PUT)|KALSHI-ACCESS|private_key|/orders\b|/portfolio", src, re.I))
    ok("E history is opened through the read-only copy helper", "R.open_copy" in src and "mode=ro" in open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read())


for n, f in (("A", a_pure), ("B", b_incentive_mode), ("B2", b_ticker_escaped), ("C", c_proxy), ("D", d_history), ("E", e_source)):
    section(n, f)
