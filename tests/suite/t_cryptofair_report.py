# CHECK: group=engine
# tools/cryptofair_report.py (offline crypto fair-value check on KXBTCD / KXETHD, measure only) on canned data with hand-worked
# numbers: the taker fee, N(d2) fair price, vol from 1-minute returns, the entry rows (near-spot exclusion, quote age, YES/NO),
# the day-clustered bootstrap, the H1 verdict logic, the network allowlist (Kalshi + Coinbase public GETs only, redirects too),
# the retry / budget rules and a clean full run on faked data. Each rule also has a mutant that must be caught. No network.
import os, json, math, tempfile, importlib.util, traceback, urllib.error, urllib.request, email.message
from datetime import date, timedelta
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("C", os.path.join(REPO, "tools", "cryptofair_report.py"))
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def swap(name, new):
    """Replace a module function; returns the real one so the caller can put it back."""
    real = getattr(C, name)
    setattr(C, name, new)
    return real


def math_checks():
    ok("fee 50c = 1.75c", near(C.fee(0.5), 0.0175), C.fee(0.5))
    ok("fee 10c = 0.63c", near(C.fee(0.10), 0.0063), C.fee(0.10))
    ok("fee is zero at 0 and 1", C.fee(0.0) == 0 and C.fee(1.0) == 0)
    ok("normal cdf: 0 -> .5, 1.96 -> .975", near(C.norm_cdf(0), 0.5) and near(C.norm_cdf(1.96), 0.9750021, 1e-6))
    ok("fair at the money, zero drift: slightly under .5 (the -s^2/2 term)", C.fair_above(100, 100, 0.001, 60) < 0.5 and
       near(C.fair_above(100, 100, 0.001, 60), C.norm_cdf(-0.5 * 0.001 * math.sqrt(60)), 1e-9))
    s = 0.001 * math.sqrt(60)
    ok("fair 1 sigma above the strike: N((ln(spot/K) - s^2/2)/s)", near(C.fair_above(100 * math.exp(s), 100, 0.001, 60), C.norm_cdf(1 - 0.5 * s), 1e-9))
    ok("fair far above strike ~1, far below ~0", C.fair_above(110, 100, 0.001, 60) > 0.999 and C.fair_above(90, 100, 0.001, 60) < 0.001)
    ok("fair needs vol and time: zero vol or zero minutes gives None", C.fair_above(100, 100, 0, 60) is None and C.fair_above(100, 100, 0.001, 0) is None)
    t0 = 1_700_000_000 - 1_700_000_000 % 60
    closes = {t0 - 60 * k: 100.0 * (1.001 if k % 2 else 1.0) for k in range(0, 80)}
    sig = C.vol_1m(closes, t0, 60)
    ok("vol: alternating +-0.1% closes give stdev near 0.001", sig is not None and abs(sig - 0.0010005) < 1e-4, sig)
    ok("vol: too few returns gives None", C.vol_1m({t0 - 60: 100.0, t0 - 120: 100.0}, t0, 60) is None)
    ok("spot is the close of the candle that started a minute before", C.spot_at({t0 - 60: 5.0, t0: 9.0}, t0) == 5.0)
    # mutants: sign of d2, missing fee
    real = swap("norm_cdf", lambda x: 1 - 0.5 * math.erfc(-x / math.sqrt(2.0)))
    ok("mutant: a flipped normal cdf is caught (fair above strike would drop under .5)", not C.fair_above(105, 100, 0.001, 60) > 0.5)
    C.norm_cdf = real
    real = swap("fee", lambda p: 0.0)
    ok("mutant: a zero fee is caught (the 50c fee would not be 1.75c)", not near(C.fee(0.5), 0.0175))
    C.fee = real


def candle(t, bid, ask):
    return {"end_period_ts": t, "yes_bid": {"close_dollars": str(bid)}, "yes_ask": {"close_dollars": str(ask)}}


CLOSE = C.parse_ts("2026-11-20T22:00:00Z")      # 17:00 Eastern
MKT = {"ticker": "KXBTCD-26NOV2017-T100000", "result": "yes", "close_time": "2026-11-20T22:00:00Z", "strike_type": "greater", "floor_strike": 100000.0}


def closes_flat(spot, wiggle=0.0005):
    """1-minute closes for the whole window around CLOSE: spot with a tiny alternating wiggle so vol is positive."""
    return {k: spot * (1 + wiggle * (k // 60 % 2)) for k in range(CLOSE - 7020, CLOSE + 60, 60)}


def entry_rows():
    cs = C.parse_candles(json.dumps({"candlesticks": [candle(CLOSE - 3600, 0.40, 0.42)]}))
    rows = C.entries("BTC-USD", MKT, closes_flat(100500.0), cs)
    by = {(r["mark"], r["side"]): r for r in rows}
    ok("rows exist for all four snapshots and both sides", set(by) == {(m, s) for m in C.MARKS_MIN for s in ("YES", "NO")}, sorted(by))
    r = by[(60, "YES")]
    ok("YES ask is the candle's yes ask (42c); NO ask = 1 - yes bid (60c)", near(r["ask"], 0.42) and near(by[(60, "NO")]["ask"], 0.60), (r["ask"], by[(60, "NO")]["ask"]))
    ok("spot 100500 vs strike 100000 (0.5% ITM) fair is far above the 42c ask, edge well over 5c", r["edge_c"] > 5, r["edge_c"])
    ok("YES wins: net = 100*(1 - .42 - fee(.42)) cents", near(r["net_c"], 100 * (1 - 0.42 - C.fee(0.42)), 1e-6), r["net_c"])
    ok("NO loses: net = -100*(ask + fee)", near(by[(60, "NO")]["net_c"], -100 * (0.60 + C.fee(0.60)), 1e-6))
    ok("day is the Eastern calendar date of the close", r["day"] == "2026-11-20" and C.eastern_day(C.parse_ts("2026-11-21T03:00:00Z")) == "2026-11-20")
    ok("quote age at the 60 minute mark is 0, at 5 minutes 55 minutes", by[(60, "YES")]["age_s"] == 0 and by[(5, "YES")]["age_s"] == 55 * 60)
    ok("a quote older than the allowed age is not used", all(r["mark"] == 60 for r in C.entries("BTC-USD", MKT, closes_flat(100500.0), cs, 60, 600)))
    near_strike = dict(MKT, floor_strike=100500.0 * (1 - 0.0003))
    flat2 = closes_flat(100500.0, 0.00002)
    ok("strike 0.03% from spot is excluded", C.entries("BTC-USD", near_strike, flat2, cs) == [])
    ok("strike 0.07% from spot is kept", C.entries("BTC-USD", dict(MKT, floor_strike=100500.0 * (1 - 0.0007)), flat2, cs) != [])
    below = dict(MKT, strike_type="less", floor_strike=None, cap_strike=100000.0)
    rb = {(r["mark"], r["side"]): r for r in C.entries("BTC-USD", below, closes_flat(100500.0), cs)}
    ok("a 'below' market flips fair: spot above strike makes YES unlikely", rb[(60, "YES")]["fair_yes"] < 0.2 < 0.8 < by[(60, "YES")]["fair_yes"])
    ok("ticker fallback reads -T100000 as above 100000", C.parse_strike({"ticker": "KXETHD-X-T3500.99"}) == ("above", 3500.99))
    ok("range markets are skipped", C.parse_strike({"ticker": "KXBTC-X-B100000", "strike_type": "between", "floor_strike": 1, "cap_strike": 2}) is None)
    ok("crossed book gives no rows", C.entries("BTC-USD", MKT, closes_flat(100500.0), C.parse_candles(json.dumps({"candlesticks": [candle(CLOSE - 3600, 0.50, 0.40)]}))) == [])
    ok("ask outside 2-98c is dropped (YES 99c)", [r["side"] for r in C.entries("BTC-USD", MKT, closes_flat(100500.0),
       C.parse_candles(json.dumps({"candlesticks": [candle(CLOSE - 3600, 0.98, 0.99)]}))) if r["mark"] == 60] == ["NO"])
    # mutant: no near-spot exclusion
    old = C.EXCLUDE_NEAR
    C.EXCLUDE_NEAR = 0.0
    ok("mutant: with the near-spot exclusion off the 0.03% strike comes back (caught)", C.entries("BTC-USD", near_strike, flat2, cs) != [])
    C.EXCLUDE_NEAR = old


def make_rows(n_days, win_fn, ask=0.40, per_day=6, start=date(2026, 1, 1), edge_c=8.0):
    rows = []
    for d in range(n_days):
        day = (start + timedelta(days=d)).isoformat()
        for k in range(per_day):
            w = 1.0 if win_fn(d, k) else 0.0
            rows.append(dict(asset="BTC-USD", day=day, mark=30, side="YES", fair=ask + edge_c / 100, fair_yes=ask + edge_c / 100, yes_won=bool(w),
                             ask=ask, edge_c=edge_c, win=w, age_s=0, net_c=100 * (w - ask - C.fee(ask))))
    return rows


def stats_checks():
    # bootstrap by whole days: one wild day among many; resampling rows instead would be far tighter
    cl = {f"d{i}": [1.0, 1.0, 1.0, 1.0] for i in range(30)}
    cl.update({f"e{i}": [-1.0, -1.0, -1.0, -1.0] for i in range(30)})
    m, lo, hi = C.day_bootstrap(cl, "k", 1000)
    ok("bootstrap mean is the pooled per-contract mean", near(m, 0.0))
    ok("bootstrap range brackets the mean and is deterministic", lo < 0 < hi and C.day_bootstrap(cl, "k", 1000) == (m, lo, hi))
    ok("bootstrap width matches whole-day resampling (about +-0.25 for 60 +-1 days)", 0.15 < hi < 0.45, (lo, hi))
    flat = [x for v in cl.values() for x in v]
    rng_means = C.day_bootstrap({i: [x] for i, x in enumerate(flat)}, "k", 1000)
    ok("resampling single contracts would be much tighter than resampling days (the reason we cluster)", rng_means[2] < hi * 0.6, (rng_means[2], hi))
    ok("one day only: infinite range", C.day_bootstrap({"d": [1.0, 2.0]}, "k", 100)[1:] == (-math.inf, math.inf))
    ok("no data: None", C.day_bootstrap({}, "k", 100) is None)
    by = C.by_day(make_rows(3, lambda d, k: True, per_day=2))
    ok("by_day groups rows by their day", sorted(by) == ["2026-01-01", "2026-01-02", "2026-01-03"] and all(len(v) == 2 for v in by.values()))
    # a bootstrap that resamples contracts (mutant) turns a day-driven INCONCLUSIVE into a false PROVE
    rows = []
    for d in range(70):
        win = d % 2 == 0                                     # whole days win or lose together
        rows += make_rows(1, lambda dd, k: win, per_day=8, start=date(2026, 1, 1) + timedelta(days=d))
    real_res = C.analyse(rows, boot=400)
    real = swap("by_day", lambda rs, field="net_c": {i: [r[field]] for i, r in enumerate(rs)})
    mut_res = C.analyse(rows, boot=400)
    C.by_day = real
    ok("day-correlated outcomes: real bootstrap range is wider than the contract-level mutant (caught)",
       (real_res["hi"] - real_res["lo"]) > 1.3 * (mut_res["hi"] - mut_res["lo"]), (real_res["lo"], real_res["hi"], mut_res["lo"], mut_res["hi"]))


def verdict_checks():
    V = C.verdict
    ok("PROVE: 60 days, 300 contracts, lower bound above 0", V(60, 300, 0.5, 9.0) == "PROVE")
    ok("lower bound at or below 0 is not PROVE", V(90, 900, 0.0, 9.0) == "INCONCLUSIVE" and V(90, 900, -1.0, 9.0) == "INCONCLUSIVE")
    ok("KILL: upper bound below 0 with the full sample", V(90, 900, -9.0, -0.1) == "KILL")
    ok("59 days or 299 contracts: INCONCLUSIVE even with a great bound", V(59, 900, 5.0, 9.0) == "INCONCLUSIVE" and V(90, 299, 5.0, 9.0) == "INCONCLUSIVE")
    ok("short sample never KILLs", V(10, 50, -9.0, -5.0) == "INCONCLUSIVE")
    ok("incomplete download never PROVEs or KILLs", V(90, 900, 5.0, 9.0, True) == "INCONCLUSIVE" and V(90, 900, -9.0, -5.0, True) == "INCONCLUSIVE")
    # end to end on rows
    win = C.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 < 6, ask=0.40), boot=400)       # 60% win at a 40c ask: real edge
    ok("a real edge (60% wins at 40c), 80 days x 6: PROVE", win["verdict"] == "PROVE" and win["h1"]["n"] == 480 and win["h1"]["days"] == 80, (win["verdict"], win["h1"], win["lo"]))
    lose = C.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 < 2, ask=0.40), boot=400)      # 20% wins at 40c: model was wrong
    ok("a wrong model (20% wins at 40c): KILL", lose["verdict"] == "KILL", (lose["verdict"], lose["hi"]))
    fair = C.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 < 4, ask=0.40), boot=400)      # 40% wins: market right, fee eats it
    ok("an efficient market (40% wins at 40c): not PROVE", fair["verdict"] != "PROVE", fair["verdict"])
    short = C.analyse(make_rows(20, lambda d, k: True), boot=300)
    ok("20 days of sure wins: INCONCLUSIVE (too few days)", short["verdict"] == "INCONCLUSIVE")
    inc = C.analyse(make_rows(80, lambda d, k: True), boot=300, incomplete=True)
    ok("incomplete flag forces INCONCLUSIVE", inc["verdict"] == "INCONCLUSIVE")
    small = C.analyse(make_rows(80, lambda d, k: True, edge_c=4.0), boot=300)
    ok("edges under 5c are outside H1 (no contracts) but still counted in the 3c bucket", small["h1"]["n"] == 0 and small["buckets"][0][1]["n"] == 480 and small["buckets"][1][1]["n"] == 0)
    ok("edge exactly 5c is inside H1 (float safe)", C.analyse(make_rows(2, lambda d, k: True, edge_c=100 * (0.45 - 0.40)), boot=50)["h1"]["n"] == 12)
    txt = C.render(win)
    last = txt.splitlines()[-1]
    ok("last line is a RESULT: line with the verdict, contracts, days, p5/p95", last.startswith("RESULT: cryptofair verdict=PROVE contracts=480 days=80 ") and " p5_c=" in last and " p95_c=" in last, last)
    ok("calibration table has 10 deciles", sum(l.startswith("CAL decile=") for l in txt.splitlines()) == 10)
    ok("report names the gate, the basis caveat and shows no dollar sign", "60+ days" in txt and "CF Benchmarks" in txt and "$" not in txt)
    ok("report has no failure-word lines", "FAIL" not in txt.upper().replace("FAIRS", ""), [l for l in txt.splitlines() if "FAIL" in l.upper()][:1])
    # mutant: verdict that ignores the lower bound
    real = swap("verdict", lambda days, n, lo, hi, incomplete=False: "PROVE" if days >= 60 and n >= 300 else "INCONCLUSIVE")
    bad = C.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 < 4, ask=0.40), boot=300)
    C.verdict = real
    ok("mutant: a verdict that skips the lower-bound test would PROVE an efficient market (caught)", bad["verdict"] == "PROVE" and fair["verdict"] != "PROVE")
    # calibration is real: all rows with fair .48 and 48% wins
    cal = C.analyse(make_rows(60, lambda d, k: (d * 6 + k) % 25 < 12, ask=0.40), boot=50)["calibration"]
    row = [c for c in cal if c[1]][0]
    ok("calibration decile 5: model .48 vs realized .48", row[0] == 4 and near(row[2], 0.48) and abs(row[3] - 0.48) < 0.03, row)


class Resp:
    def __init__(self, body): self.body, self.headers = body.encode(), {}
    def read(self, n=-1): return self.body


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def network():
    A = C.Client.allowed
    ok("allowlist: Kalshi markets, historical markets and both candle routes ok",
       A(C.KALSHI + "/markets") and A(C.KALSHI + "/historical/markets") and A(C.KALSHI + "/historical/markets/KXBTCD-1/candlesticks?x=1")
       and A(C.KALSHI + "/series/KXBTCD/markets/KXBTCD-1/candlesticks?period_interval=60"))
    ok("allowlist: Coinbase BTC and ETH candles ok", A(C.COINBASE_HOST + "/products/BTC-USD/candles?granularity=60") and A(C.COINBASE_HOST + "/products/ETH-USD/candles"))
    bad = (C.KALSHI + "/portfolio/balance", C.KALSHI + "/portfolio/orders", C.KALSHI + "/portfolio/positions", C.KALSHI + "/communications/rfqs",
           C.COINBASE_HOST + "/orders", C.COINBASE_HOST + "/accounts", C.COINBASE_HOST + "/products/DOGE-USD/candles", C.COINBASE_HOST + "/products/BTC-USD/book",
           "https://example.com/trade-api/v2/markets", "https://api.exchange.coinbase.com.evil.com/products/BTC-USD/candles",
           "http://api.exchange.coinbase.com/products/BTC-USD/candles", "https://api.elections.kalshi.com/products/BTC-USD/candles",
           "https://api.exchange.coinbase.com/trade-api/v2/markets")
    ok("allowlist: account, order, other-coin, other-host, plain http and cross-host paths refused", not any(A(u) for u in bad), [u for u in bad if A(u)])
    try:
        C.Client().get(C.KALSHI + "/portfolio/balance"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    # redirects re-checked
    h = C.AllowlistRedirect()
    req = urllib.request.Request(C.COINBASE_HOST + "/products/BTC-USD/candles")
    try:
        h.redirect_request(req, None, 302, "x", email.message.Message(), "https://evil.example.com/x"); redir = False
    except urllib.error.HTTPError:
        redir = True
    ok("a redirect off the allowlist is refused", redir)
    # mutant: an allowlist that lets any host through is caught by the checks above
    real = C.Client.allowed
    C.Client.allowed = staticmethod(lambda url: True)
    caught = C.Client.allowed("https://example.com/x") and not (not C.Client.allowed(C.COINBASE_HOST + "/accounts"))
    C.Client.allowed = staticmethod(real)
    ok("mutant: an allow-everything check is caught (it would pass example.com and /accounts)", caught and not C.Client.allowed("https://example.com/x"))
    # retry, Retry-After, give-up, budget
    clock, sleeps, n = [0.0], [], [0]

    def op(req, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(req.full_url, 429, 7)
        return Resp('{"markets": []}')
    cl = C.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned, Retry-After of 7s honoured", cl.get(C.KALSHI + "/markets") == '{"markets": []}' and cl.calls == 2 and 7.0 in sleeps, sleeps)
    ok("polite gap between requests", (cl.get(C.KALSHI + "/markets"), sleeps[-1])[1] >= 0)
    n2 = [0]

    def always(req, timeout):
        n2[0] += 1; raise http_err(req.full_url, 429)
    cl = C.Client(gap=0, opener=always, sleep=lambda s: None, tries=4, budget=100)
    try:
        cl.get(C.KALSHI + "/markets"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries", gave and n2[0] == 4, n2[0])
    cl = C.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(C.KALSHI + "/markets"); cl.get(C.KALSHI + "/markets")
    try:
        cl.get(C.KALSHI + "/markets"); stopped = False
    except C.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)


NOW = C.parse_ts("2026-12-01T00:00:00Z")


def full_run_opener(log):
    """Fake Kalshi + Coinbase for three BTC markets closing 17:00 Eastern on three days; spot sits 0.5% above the 100000 strike."""
    days = (10, 11, 12)

    def op(req, timeout):
        u = req.full_url; log.append(u)
        if u.startswith(C.COINBASE_HOST):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
            start = C.parse_ts(q["start"][0])
            return Resp(json.dumps([[start + 60 * k, 1, 1, 1, 100500.0 * (1 + 0.0005 * (k % 2)), 1] for k in range(300)]))
        if "/candlesticks" in u:
            tk = u.split("/markets/")[1].split("/")[0]
            close = C.parse_ts("2026-11-%sT22:00:00Z" % tk.split("-")[1][-2:])
            return Resp(json.dumps({"candlesticks": [candle(close - 3600, 0.40, 0.42)]}))
        if "/historical/markets" in u and "/candlesticks" not in u:
            return Resp(json.dumps({"markets": [{"ticker": "KXBTCD-%02d-T100000" % d, "result": "yes", "close_time": "2026-11-%02dT22:00:00Z" % d,
                                                  "strike_type": "greater", "floor_strike": 100000.0} for d in days]}))
        return Resp('{"markets": []}')
    return op


import urllib.parse


def runs():
    log = []
    cl = C.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=400)
    res, st = C.run(cl, 30, TMP / "c1", boot=100, now=NOW)
    txt = C.render(res, st)
    ok("full run: complete, RESULT line says complete=yes", not res["incomplete"] and txt.splitlines()[-1].endswith("complete=yes"), txt.splitlines()[-1])
    ok("full run: only allowlisted public GETs, no account path", log and all(C.Client.allowed(u) for u in log) and not any("portfolio" in u for u in log))
    ok("full run: read 3 BTC markets (ETH list empty), 3 Kalshi candle requests", st["markets"] == 3 and sum("/candlesticks" in u for u in log) == 3, (st, len(log)))
    ok("full run: entries found with a large edge", res["h1"]["n"] > 0 and res["h1"]["days"] == 3, res["h1"])
    n0 = len(log)
    C.run(C.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=400), 30, TMP / "c1", boot=100, now=NOW)
    ok("rerun reads the disk cache: market list and candles not fetched again", sum("kalshi" in u and "/candlesticks" in u for u in log[n0:]) == 0, len(log) - n0)
    sleeps, n = [], [0]

    def down(req, timeout):
        n[0] += 1; raise http_err(req.full_url, 429)
    res, st = C.run(C.Client(gap=0, opener=down, sleep=sleeps.append, tries=3, budget=200), 30, TMP / "c2", boot=100, now=NOW)
    ok("429 forever: INCOMPLETE, bounded: 2 series x 3 tries = 6 requests", res["incomplete"] and n[0] == 6 and res["verdict"] == "INCONCLUSIVE", (n[0], res["verdict"]))
    ok("INCOMPLETE shows in the report and the RESULT line", "INCOMPLETE" in C.render(res, st) and C.render(res, st).splitlines()[-1].endswith("complete=no"))
    log2 = []
    cl = C.Client(gap=0, opener=full_run_opener(log2), sleep=lambda s: None, budget=3)
    res, st = C.run(cl, 30, TMP / "c3", boot=100, now=NOW)
    ok("tiny budget: stops at the cap and says INCOMPLETE", res["incomplete"] and cl.calls == 3 and "budget" in st["reason"], (cl.calls, st["reason"]))
    ok("--estimate sends nothing and exits 0", C.main(["--estimate"]) == 0)


def isolation():
    src = open(os.path.join(REPO, "tools", "cryptofair_report.py")).read()
    ok("never imports the engine, requests, or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no order or account path in the allowlist", "portfolio" not in src.split("SERIES =")[0].split("ALLOWED = {")[1] and "/orders" not in src.split("SERIES =")[0])
    ok("the fee matches the non-sports shadow report", C.FEE == 0.07 and "0.07 x P x (1 - P)" in open(os.path.join(REPO, "tools", "nonsports_shadow_report.py")).read())


class BigResp:
    """A response of `size` bytes (optionally gzip-packed); read(n) hands out at most n bytes, like a socket."""
    def __init__(self, raw, gz=False):
        import gzip as _gz
        self.body = _gz.compress(raw) if gz else raw
        self.headers = {"Content-Encoding": "gzip"} if gz else {}
    def read(self, n=-1): return self.body if n is None or n < 0 else self.body[:n]


def body_limits():
    M = C
    lim = M.MAX_BODY_BYTES
    ok("body cap is about 50 MB", 40_000_000 <= lim <= 60_000_000, lim)
    small = M.Client(gap=0, opener=lambda r, t: BigResp(b'{"markets": []}'), sleep=lambda s: None)
    ok("a small plain answer is returned whole", small.get(M.KALSHI + "/markets") == '{"markets": []}')
    smallgz = M.Client(gap=0, opener=lambda r, t: BigResp(b'{"markets": []}', gz=True), sleep=lambda s: None)
    ok("a small gzip answer is unpacked", smallgz.get(M.KALSHI + "/markets") == '{"markets": []}')
    real = M.MAX_BODY_BYTES
    try:
        M.MAX_BODY_BYTES = 1000
        for label, resp in (("plain", BigResp(b"x" * 5000)), ("gzip, big only once unzipped", BigResp(b"x" * 500_000, gz=True))):
            n = [0]
            def op(r, t, resp=resp):
                n[0] += 1; return resp
            cl = M.Client(gap=0, opener=op, sleep=lambda s: None)
            try:
                cl.get(M.KALSHI + "/markets"); msg = None
            except RuntimeError as e:
                msg = str(e)
            ok(f"over-size answer ({label}) stops with a clear error, no retry", msg is not None and "too big" in msg and n[0] == 1, msg)
        ok("an answer exactly at the cap is accepted", M.Client(gap=0, opener=lambda r, t: BigResp(b" " * 1000), sleep=lambda s: None).get(M.KALSHI + "/markets") == " " * 1000)
    finally:
        M.MAX_BODY_BYTES = real
    # the read itself is bounded: a source that would hand out far more than the cap is only asked for cap + 1 bytes
    asked = []
    class Spy:
        headers = {}
        def read(self, n=-1): asked.append(n); return b"{}"
    M.Client(gap=0, opener=lambda r, t: Spy(), sleep=lambda s: None).get(M.KALSHI + "/markets")
    ok("the socket read is limited to cap + 1 bytes", asked == [lim + 1], asked)
    bad_gz = type("R", (), {"headers": {"Content-Encoding": "gzip"}, "read": lambda self, n=-1: b"not gzip at all"})()
    cl = M.Client(gap=0, opener=lambda r, t: bad_gz, sleep=lambda s: None, tries=2)
    try:
        cl.get(M.KALSHI + "/markets"); got = None
    except RuntimeError as e:
        got = str(e)
    ok("a damaged gzip answer is retried then gives up plainly", got == "gave up after retries" and cl.calls == 2, (got, cl.calls))


def wrong_shape():
    M = C
    def cl(txt):
        return M.Client(gap=0, opener=lambda r, t: Resp(txt), sleep=lambda s: None)
    def raises(fn):
        try:
            fn(); return None
        except RuntimeError as e:
            return str(e)
        except Exception as e:
            return "WRONG TYPE " + type(e).__name__
    for label, txt in (("a list", "[1, 2]"), ("a number", "7"), ("null", "null"), ("not JSON", "<html>oops</html>")):
        m1 = raises(lambda: M._pages(cl(txt), "/markets", {}))
        m2 = raises(lambda: M.parse_candles(txt))
        ok(f"market list of the wrong shape ({label}): plain error, no AttributeError", m1 is not None and not m1.startswith("WRONG TYPE") and "market list" in m1, m1)
        ok(f"candles of the wrong shape ({label}): plain error, no AttributeError", m2 is not None and not m2.startswith("WRONG TYPE") and "candles" in m2, m2)
    ok("markets that is not a list: plain error", "not a list" in (raises(lambda: M._pages(cl('{"markets": {"a": 1}}'), "/markets", {})) or ""))
    ok("candlesticks that is not a list: plain error", "not a list" in (raises(lambda: M.parse_candles('{"candlesticks": 5}')) or ""))
    ok("a candle entry that is not an object: plain error", "not an object" in (raises(lambda: M.parse_candles('{"candlesticks": [1]}')) or ""))
    ok("empty answers still mean empty", M._pages(cl(""), "/markets", {}) == [] and M.parse_candles("") == [] and M.parse_candles("{}") == [])
    r1 = raises(lambda: M.fetch_cb_chunk(cl('{"message": "rate limited"}'), "BTC-USD", 5))
    ok("Coinbase answering an object: plain error", r1 is not None and "expected a JSON list" in r1, r1)
    r2 = raises(lambda: M.fetch_cb_chunk(cl('[1, 2]'), "BTC-USD", 5))
    ok("Coinbase rows that are not lists: plain error", r2 is not None and "not a list" in r2, r2)
    ok("Coinbase empty answer is an empty chunk", M.fetch_cb_chunk(cl(""), "BTC-USD", 5) == {})



for n, fn in (("math", math_checks), ("entries", entry_rows), ("stats", stats_checks), ("verdict", verdict_checks), ("network", network), ("runs", runs), ("isolation", isolation), ("body limits", body_limits), ("wrong shape", wrong_shape)):
    section(n, fn)
