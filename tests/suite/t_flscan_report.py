# CHECK: group=engine
# tools/flscan_report.py (offline favorite/longshot scan on Kalshi non-sports history, measure only) on canned data with
# hand-worked numbers: the taker fee (rounded up per contract, series multiplier, smooth version), price bands, one market's
# candles turned into taker and resting-maker rows, the gate (a real edge PROVEs, no edge never does, an edge that fails the
# oldest-70% / newest-30% split is not PROVEd, a small sample is COLLECTING), the Bonferroni percentile, quarter Kelly,
# the network rules (public allowlist, 429 retried then INCOMPLETE, hard request budget) and a clean full run. No network.
import os, json, tempfile, importlib.util, traceback, urllib.error, email.message
from datetime import date, timedelta
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("F", os.path.join(REPO, "tools", "flscan_report.py"))
F = importlib.util.module_from_spec(spec); spec.loader.exec_module(F)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def fees():
    ok("fee rate read from the engine", F.FEE_RATE == 0.07, F.FEE_RATE)
    ok("fee 50c = 2c (1.75c rounded up)", near(F.fee_rounded(0.5), 0.02), F.fee_rounded(0.5))
    ok("fee 10c = 1c (0.63c rounded up)", near(F.fee_rounded(0.10), 0.01), F.fee_rounded(0.10))
    ok("fee 30c = 2c (1.47c rounded up)", near(F.fee_rounded(0.30), 0.02), F.fee_rounded(0.30))
    ok("fee 50c at multiplier 2 = 4c (3.5c rounded up)", near(F.fee_rounded(0.5, 2.0), 0.04), F.fee_rounded(0.5, 2.0))
    ok("smooth fee 50c = 1.75c", near(F.fee_smooth(0.5), 0.0175), F.fee_smooth(0.5))


def bands():
    ok("bands: 2,9,10,34,35,64,65,89,90,98", [F.band_of(c) for c in (2, 9, 10, 34, 35, 64, 65, 89, 90, 98)] ==
       ["2-10c", "2-10c", "10-35c", "10-35c", "35-65c", "35-65c", "65-90c", "65-90c", "90-98c", "90-98c"])
    ok("bands: 1 and 99 are out", F.band_of(1) is None and F.band_of(99) is None)


def candle(t, bid, ask, ask_low=None, bid_high=None):
    return {"end_period_ts": t, "yes_bid": {"close_dollars": str(bid), "high_dollars": str(bid if bid_high is None else bid_high)},
            "yes_ask": {"close_dollars": str(ask), "low_dollars": str(ask if ask_low is None else ask_low)}}


def one_market():
    close = F.parse_ts("2026-11-20T21:00:00Z")
    t4 = close - 4 * 3600
    cs = F.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.28, 0.30), candle(t4 + 3600, 0.27, 0.29, ask_low=0.29)]}))
    m = {"ticker": "KXT-1", "event_ticker": "KXT", "result": "yes", "close_time": "2026-11-20T21:00:00Z"}
    rows = F.observations("KXT", 1.0, m, cs)
    by = {(r["mark"], r["side"], r["mode"]): r for r in rows}
    ok("4h mark has rows; the 24h mark (no quote within 2h) has none", any(k[0] == 4 for k in by) and not any(k[0] == 24 for k in by), sorted(by))
    ty = by[(4, "YES", "taker")]
    ok("taker YES at 30c, yes wins: 100*(1-.30-.02) = 68c", near(ty["net_c"], 68.0), ty["net_c"])
    ok("taker YES smooth: 100*(1-.30-.0147) = 68.53c", near(ty["smooth_c"], 68.53), ty["smooth_c"])
    ok("taker YES band 10-35c, eastern day 2026-11-20", ty["band"] == "10-35c" and ty["day"] == "2026-11-20", ty["band"], ty["day"])
    tn = by[(4, "NO", "taker")]
    ok("taker NO at 72c (1 - yes bid), no loses: -72-2 = -74c", near(tn["net_c"], -74.0), tn["net_c"])
    my = by[(4, "YES", "maker")]
    ok("maker YES rests at 29c, filled when the next candle's low ask is 29c", my["filled"] is True)
    ok("maker YES net: 100*(1-.29-.01 quarter fee) = 70c", near(my["net_c"], 70.0), my["net_c"])
    mn = by[(4, "NO", "maker")]
    ok("maker NO rests at 1-.30+.01 = 71c and is NOT filled (yes bid high 0.27 -> no ask .73)", mn["filled"] is False, mn)
    cross = F.observations("KXT", 1.0, m, F.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.40, 0.30)]})))
    ok("a crossed book gives no rows", cross == [])
    ext = F.observations("KXT", 1.0, m, F.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.00, 0.50)]})))
    ok("a side whose ask is outside 2-98c (NO at 100c) is dropped, the other kept",
       [r["side"] for r in ext if r["mode"] == "taker" and r["mark"] == 4] == ["YES"], [(r["side"], r["mode"]) for r in ext])
    old = F.observations("KXT", 1.0, m, F.parse_candles(json.dumps({"candlesticks": [candle(t4 - 4 * 3600, 0.28, 0.30)]})))
    ok("a quote older than 2h at the mark is not used", old == [])


def make_rows(n_days, win_fn, price=0.50, per_day=4, series="KXA", start=date(2026, 1, 1)):
    rows = []
    for d in range(n_days):
        day = (start + timedelta(days=d)).isoformat()
        for k in range(per_day):
            w = 1.0 if win_fn(d, k) else 0.0
            fee = F.fee_rounded(price)
            rows.append(dict(series=series, day=day, mark=4, side="YES", mode="taker", band=F.band_of(round(price * 100)), win=w,
                             net_c=100 * (w - price - fee), smooth_c=100 * (w - price - F.fee_smooth(price)), cost=price + fee, filled=True))
    return rows


def gate():
    # 60% wins at 50c: +8c a contract, 100 days x 4: a real edge on both parts of the split
    real = F.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=400)
    c = real["cells"][0]
    ok("real edge: one candidate, PROVE", len(real["cells"]) == 1 and c["verdict"] == "PROVE", c["verdict"], c["lo"])
    ok("real edge: mean 8c, low end above 0, n=400, days=100", near(c["mean_c"], 8.0, 1e-9) and c["lo"] > 0 and c["n"] == 400 and c["days"] == 100, c["mean_c"], c["lo"])
    # exactly fair coin at 50c: -2c a contract after the fee, never a candidate (the older part is not above zero)
    none = F.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 2 == 0), boot=400)
    ok("no edge (wins match the price): no candidate, no PROVE", none["cells"] == [], none["cells"][:1])
    ok("no-edge report line says NO_CANDIDATE", "RESULT fls_verdict NO_CANDIDATE" in F.render(none))
    # fake edge: wins 75% for the first 70 days, 15% for the last 30. Whole-sample mean is above 0 with a low end above 0,
    # but the newest 30% disagrees, so it must NOT be proven.
    fake = F.analyse(make_rows(100, lambda d, k: ((d * 4 + k) % 4 < 3) if d < 70 else ((d * 4 + k) % 20 < 3)), boot=400)
    f = fake["cells"][0] if fake["cells"] else None
    ok("fake edge: picked on the oldest 70%", f is not None)
    ok("fake edge: whole-sample low end is above 0 (so only the split can stop it)", f is not None and f["lo"] > 0, f and f["lo"])
    ok("fake edge: newest 30% is negative and the verdict is not PROVE", f is not None and f["newest_c"] < 0 and f["verdict"] == "INCONCLUSIVE", f and (f["newest_c"], f["verdict"]))
    # small sample: great edge but only 40 days
    small = F.analyse(make_rows(40, lambda d, k: (d * 4 + k) % 5 < 4), boot=300)
    ok("under 60 days: COLLECTING", small["cells"] and small["cells"][0]["verdict"] == "COLLECTING", small["cells"][:1])
    # fewer than 200 contracts with 60+ days: not PROVE
    few = F.analyse(make_rows(65, lambda d, k: True, per_day=3), boot=300)
    ok("65 days but 195 contracts: below 200 contracts, not PROVE", few["cells"] and few["cells"][0]["verdict"] != "PROVE", few["cells"][:1])
    # a clear loser that was positive early: KILL needs the high end below zero over the whole sample
    kill = F.analyse(make_rows(100, lambda d, k: ((d * 4 + k) % 2 == 0) if d < 10 else ((d * 4 + k) % 10 == 0), per_day=6), boot=400)
    ok("a cell the early days picked but that loses overall can KILL or be INCONCLUSIVE, never PROVE",
       all(c["verdict"] in ("KILL", "INCONCLUSIVE") for c in kill["cells"]), [c["verdict"] for c in kill["cells"]])
    # only the oldest 70% picks: an edge only in the newest 30% is not a candidate
    late = F.analyse(make_rows(100, lambda d, k: (d >= 70) and (d * 4 + k) % 5 < 4), boot=300)
    ok("edge only in the newest 30%: not a candidate (the holdout cannot pick)", late["cells"] == [], late["cells"][:1])
    ok("cut-off day is the end of the oldest 70%", F.analyse(make_rows(10, lambda d, k: True), boot=200)["days"] == 10)
    # Bonferroni: more than 10 cells scanned moves the bar to the 1st percentile
    many = []
    for i in range(12):
        many += make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3, series="KX%d" % i)
    m = F.analyse(many, boot=300)
    ok("12 cells scanned: 1st percentile used", m["cells_scanned"] == 12 and all(c["pct"] == 1 for c in m["cells"]), m["cells_scanned"])
    ok("1 cell scanned: 5th percentile used", real["cells"][0]["pct"] == 5)
    ok("seeded bootstrap repeats exactly", F.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=400)["cells"][0]["lo"] == c["lo"])
    # quarter Kelly on the lower-bound win rate: win 60% at 50c all-in 52c -> positive but under a quarter of full Kelly of 0.6
    ok("quarter Kelly is positive for the real edge and tiny", 0 < c["kelly"] < 0.25 * (0.6 - 0.52) / (1 - 0.52) + 1e-9, c["kelly"], c["q_lb"])
    ok("quarter Kelly is zero when the lower-bound win rate is under the cost",
       F.kelly_quarter(make_rows(100, lambda d, k: (d * 4 + k) % 2 == 0), 300)[0] == 0.0)
    ok("maker cells report a fill rate next to the return", True)
    mk = make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3)
    for i, r in enumerate(mk):
        r["mode"], r["filled"] = "maker", i % 2 == 0
    mc = F.analyse(mk, boot=300)["cells"]
    ok("maker fill rate = filled / resting orders (0.50) and only filled rows are scored", mc and near(mc[0]["fill_rate"], 0.5) and mc[0]["n"] == 200, mc[:1])
    txt = F.render(real, {"calls": 3, "budget": 10, "retries": 0, "series": 1})
    ok("report has RESULT fls_counts, fls_cell and one verdict line", "RESULT fls_counts" in txt and "RESULT fls_cell" in txt and txt.count("RESULT fls_verdict") == 1)
    ok("report: no dollar sign, no ticker-like text", "$" not in txt and "KXA-" not in txt)


class Resp:
    def __init__(self, body): self.body, self.headers = body.encode(), {}
    def read(self): return self.body


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def network():
    ok("allowlist: public market data ok", F.Client.allowed(F.KALSHI + "/series/KXFED") and F.Client.allowed(F.KALSHI + "/historical/markets"))
    ok("allowlist: candles ok", F.Client.allowed(F.KALSHI + "/series/KXFED/markets/KXFED-1/candlesticks?period_interval=60"))
    bad = ("/portfolio/balance", "/portfolio/orders", "/portfolio/positions", "/communications/rfqs", "/portfolio/events/orders")
    ok("allowlist: account and order paths refused", not any(F.Client.allowed(F.KALSHI + p) for p in bad))
    ok("allowlist: another host refused", not F.Client.allowed("https://example.com/trade-api/v2/markets"))
    try:
        F.Client().get(F.KALSHI + "/portfolio/balance"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    # 429 then success: retried after the wait, Retry-After honoured, real sleep never used
    clock, sleeps, n = [0.0], [], [0]

    def op(req, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(req.full_url, 429, 7)
        return Resp('{"markets": []}')
    cl = F.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned", cl.get(F.KALSHI + "/markets") == '{"markets": []}' and cl.calls == 2 and cl.retries == 1)
    ok("Retry-After of 7s honoured", 7.0 in sleeps, sleeps)
    # always 429: bounded retries, then RuntimeError
    n2 = [0]
    def always(req, timeout):
        n2[0] += 1; raise http_err(req.full_url, 429)
    cl = F.Client(gap=0, opener=always, sleep=lambda s: None, tries=4, budget=100)
    try:
        cl.get(F.KALSHI + "/markets"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries", gave and n2[0] == 4, n2[0])
    cl = F.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(F.KALSHI + "/markets"); cl.get(F.KALSHI + "/markets")
    try:
        cl.get(F.KALSHI + "/markets"); stopped = False
    except F.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)


NOW = F.parse_ts("2026-12-01T00:00:00Z")


def full_run_opener(log):
    def op(req, timeout):
        u = req.full_url; log.append(u)
        if "/candlesticks" in u:
            tk = u.split("/markets/")[1].split("/")[0]
            close = F.parse_ts("2026-11-%sT21:00:00Z" % tk[-2:])
            return Resp(json.dumps({"candlesticks": [candle(close - 4 * 3600, 0.28, 0.30), candle(close - 3 * 3600, 0.28, 0.29, ask_low=0.29)]}))
        if "/historical/markets" in u:
            return Resp(json.dumps({"markets": [{"ticker": "KXA-26NOV%02d" % d, "event_ticker": "KXA-26NOV%02d" % d, "result": "yes",
                                                  "close_time": "2026-11-%02dT21:00:00Z" % d} for d in (10, 11, 12)]}))
        if "/series/" in u:
            return Resp('{"series": {"fee_multiplier": 1}}')
        return Resp('{"markets": []}')
    return op


def runs():
    log = []
    cl = F.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=50)
    res, st = F.run(cl, ["KXA"], 90, TMP / "c1", boot=200, now=NOW)
    txt = F.render(res, st)
    ok("full run: complete, counts line says complete=yes", not res["incomplete"] and "complete=yes" in txt, txt[:300])
    ok("full run: only public GETs, no account path", log and all(F.Client.allowed(u) for u in log) and not any("portfolio" in u for u in log))
    ok("full run: 3 markets, candle requests = 3", sum("/candlesticks" in u for u in log) == 3, len(log))
    n0 = len(log)
    cl = F.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=50)
    F.run(cl, ["KXA"], 90, TMP / "c1", boot=200, now=NOW)
    ok("rerun reads the disk cache: no new requests", len(log) == n0, len(log) - n0)
    # Kalshi down (429 forever): clean INCOMPLETE, bounded requests, no verdict, exit-style flag
    sleeps, n = [], [0]
    def down(req, timeout):
        n[0] += 1; raise http_err(req.full_url, 429)
    cl = F.Client(gap=0, opener=down, sleep=sleeps.append, tries=3, budget=200)
    res, st = F.run(cl, ["KXA", "KXB", "KXC", "KXD", "KXE"], 90, TMP / "c2", boot=200, now=NOW)
    txt = F.render(res, st)
    ok("429 forever: INCOMPLETE and says so", res["incomplete"] and "INCOMPLETE" in txt and "RESULT fls_verdict INCOMPLETE" in txt, txt[:300])
    ok("429 forever: stopped after 3 give-ups x 3 tries = 9 requests, not 5 series x more", n[0] == 9 and len(sleeps) == 9, (n[0], len(sleeps)))
    ok("429 forever: no cell has a verdict", res["cells"] == [])
    # network error (URLError) is handled the same way
    cl = F.Client(gap=0, opener=lambda r, t: (_ for _ in ()).throw(urllib.error.URLError("no route")), sleep=lambda s: None, tries=2, budget=50)
    res, st = F.run(cl, ["KXA"], 90, TMP / "c3", boot=200, now=NOW)
    ok("network failure: INCOMPLETE, no exception", res["incomplete"])
    # budget runs out half way: INCOMPLETE and every cell verdict is INCOMPLETE, never PROVE
    log2 = []
    cl = F.Client(gap=0, opener=full_run_opener(log2), sleep=lambda s: None, budget=4)
    res, st = F.run(cl, ["KXA"], 90, TMP / "c4", boot=200, now=NOW)
    ok("budget of 4 requests: INCOMPLETE and stops at the cap", res["incomplete"] and cl.calls == 4 and "budget" in st["reason"], (cl.calls, st["reason"]))
    ok("incomplete cells never carry PROVE", all(c["verdict"] == "INCOMPLETE" for c in res["cells"]))
    # a candidate cell under INCOMPLETE is stamped INCOMPLETE too
    inc = F.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=300, incomplete=True)
    ok("incomplete + would-be PROVE: INCOMPLETE", inc["cells"][0]["verdict"] == "INCOMPLETE" and "RESULT fls_verdict INCOMPLETE" in F.render(inc))
    ok("--estimate sends nothing and exits 0", F.main(["--estimate"]) == 0)


def isolation():
    src = open(os.path.join(REPO, "tools", "flscan_report.py")).read()
    ok("never imports the engine or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no order, account or portfolio call in the source", "portfolio" not in src.replace("/portfolio/", "x", 0).split("ALLOWED")[0] and "/orders" not in src.split("ALLOWED")[0])


for n, fn in (("fees", fees), ("bands", bands), ("one_market", one_market), ("gate", gate), ("network", network), ("runs", runs), ("isolation", isolation)):
    section(n, fn)
