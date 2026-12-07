# CHECK: group=engine
# tools/wxtail_report.py (offline weather tail-band / tick-size scan on Kalshi daily-high history, measure only) on canned data
# with hand-worked numbers: the fee, the tick buckets, one market's candles into YES and NO rows, the H1 gate (a real edge
# PROVEs, no edge never does, an edge that fails the oldest-70% / newest-30% split is not PROVEd, passing at only one entry
# time is not PROVE, a small sample is COLLECTING), H2 as count-only, the overround, the network rules (public allowlist,
# 429 retried then INCOMPLETE with exit 2, hard request budget) and a clean full run. No network.
import os, json, tempfile, importlib.util, traceback, urllib.error, email.message, io, contextlib
from datetime import date, timedelta
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "tools", "wxtail_report.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def fees():
    ok("fee rate read from the engine", W.FEE_RATE == 0.07, W.FEE_RATE)
    ok("fee 4c = 1c (0.27c rounded up)", near(W.fee_rounded(0.04), 0.01), W.fee_rounded(0.04))
    ok("fee 50c = 2c (1.75c rounded up)", near(W.fee_rounded(0.5), 0.02), W.fee_rounded(0.5))
    ok("fee 4c at multiplier 2 = 1c (0.54c rounded up)", near(W.fee_rounded(0.04, 2.0), 0.01))
    ok("smooth fee 50c = 1.75c", near(W.fee_smooth(0.5), 0.0175))
    ok("tick buckets: 1c, 2c, 3-6c, outside", [W.bucket_of(c) for c in (1, 2, 3, 6)] == ["1c", "2c", "3-6c", "3-6c"] and W.bucket_of(7) is None and W.bucket_of(0) is None)
    ok("kinds from the strike type", [W.kind_of({"strike_type": s}) for s in ("less", "greater", "between", "custom", None)] ==
       ["tail_low", "tail_high", "middle", "other", "other"])


def candle(t, bid, ask):
    return {"end_period_ts": t, "yes_bid": {"close_dollars": str(bid), "high_dollars": str(bid)},
            "yes_ask": {"close_dollars": str(ask), "low_dollars": str(ask)}}


def one_market():
    close = W.parse_ts("2026-11-20T21:00:00Z")
    t4 = close - 4 * 3600
    cs = W.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.03, 0.05)]}))
    m = {"ticker": "KXHIGHT-26NOV20-T40", "event_ticker": "KXHIGHT-26NOV20", "result": "no", "close_time": "2026-11-20T21:00:00Z", "strike_type": "less"}
    rows, quotes = W.observations("KXHIGHT", 1.0, m, cs)
    by = {(r["mark"], r["side"]): r for r in rows}
    ok("only the 4h mark has rows (no quote within 2h at the others)", sorted(by) == [(4, "NO"), (4, "YES")], sorted(by))
    y = by[(4, "YES")]
    ok("YES at 5c, result no: -(5c + 1c fee) = -6c", near(y["net_c"], -6.0), y["net_c"])
    ok("YES smooth fee version: -(5 + 0.3325) = -5.33c", near(y["smooth_c"], -5.3325), y["smooth_c"])
    ok("YES row: kind tail_low, eastern day, ask 5c", y["kind"] == "tail_low" and y["day"] == "2026-11-20" and y["ask_c"] == 5)
    n = by[(4, "NO")]
    ok("NO at 97c (1 - yes bid), result no wins: 100 - 97 - 1 = 2c", near(n["net_c"], 2.0), n["net_c"])
    ok("one quote recorded for the overround", quotes == [dict(event="KXHIGHT-26NOV20", mark=4, ask_c=5)], quotes)
    mid = dict(m, strike_type="between", ticker="KXHIGHT-26NOV20-B41")
    r2, q2 = W.observations("KXHIGHT", 1.0, mid, W.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.40, 0.45)]})))
    ok("a middle bracket gives no H1/H2 rows, only an overround quote", r2 == [] and q2[0]["ask_c"] == 45, (r2, q2))
    r3, _ = W.observations("KXHIGHT", 1.0, m, W.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.00, 0.01)]})))
    ok("a 1c ask is kept as a row (reported apart)", [r["ask_c"] for r in r3 if r["side"] == "YES"] == [1])
    r4, _ = W.observations("KXHIGHT", 1.0, m, W.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.30, 0.40)]})))
    ok("a tail with ask above 6c gives no rows", r4 == [])
    r5, q5 = W.observations("KXHIGHT", 1.0, m, W.parse_candles(json.dumps({"candlesticks": [candle(t4, 0.08, 0.05)]})))
    ok("a crossed book gives nothing", r5 == [] and q5 == [])
    r6, _ = W.observations("KXHIGHT", 1.0, m, W.parse_candles(json.dumps({"candlesticks": [candle(t4 - 4 * 3600, 0.03, 0.05)]})))
    ok("a quote older than 2h is not used", r6 == [])


def make_rows(n_days, win_fn, ask_c=4, per_day=4, marks=(24, 4), start=date(2026, 1, 1), side="YES"):
    rows = []
    price = ask_c / 100
    for d in range(n_days):
        day = (start + timedelta(days=d)).isoformat()
        for mark in marks:
            for k in range(per_day):
                w = 1.0 if win_fn(d, k) else 0.0
                fee = W.fee_rounded(price)
                rows.append(dict(series="KXHIGHT", event="E", day=day, mark=mark, side=side, kind="tail_high" if k % 2 else "tail_low", ask_c=ask_c, win=w,
                                 net_c=100 * (w - price - fee), smooth_c=100 * (w - price - W.fee_smooth(price)), cost=price + fee))
    return rows


def gate():
    # 20% wins at 4c: +15c a contract on 100 days x 4, at both entry times
    real = W.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 == 0), boot=400)
    h = real["h1"][4]
    ok("real edge: PROVE at 24h and 4h, overall PROVE", real["h1"][24]["verdict"] == "PROVE" and h["verdict"] == "PROVE" and W.overall(real) == "PROVE", h["verdict"], h["lo"])
    ok("real edge: mean about 15c, low end above 0, picked on the oldest 70%, n=400, days=100", abs(h["mean_c"] - 15.0) < 1.0 and h["lo"] > 0 and h["pick"] and h["n"] == 400 and h["days"] == 100, h)
    # wins 2% at 4c (price says 4% plus fee): a clear loser, never PROVE, KILL at both entries
    lose = W.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 50 == 0), boot=400)
    ok("no edge (tail overpriced): not a candidate, KILL, never PROVE", not lose["h1"][4]["pick"] and W.overall(lose) == "KILL", lose["h1"][4])
    # exactly break-even (5% wins at 4c + 1c fee): mean 0, not above zero, so not PROVE
    flat = W.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 20 == 0), boot=400)
    ok("break-even tail: INCONCLUSIVE, never PROVE", W.overall(flat) == "INCONCLUSIVE" and flat["h1"][4]["lo"] <= 0, flat["h1"][4])
    # fake edge: 40% wins for the first 70 days, 0 for the last 30. Whole sample is positive with a low end above 0, but the newest 30% disagrees
    fake = W.analyse(make_rows(100, lambda d, k: ((d * 4 + k) % 5 < 2) if d < 70 else False), boot=400)
    f = fake["h1"][4]
    ok("fake edge: picked on the oldest 70% and whole-sample low end above 0 (so only the split can stop it)", f["pick"] and f["lo"] > 0, f["pick"], f["lo"])
    ok("fake edge: newest 30% negative, verdict INCONCLUSIVE, overall not PROVE", f["newest_c"] < 0 and f["verdict"] == "INCONCLUSIVE" and W.overall(fake) == "INCONCLUSIVE", f["newest_c"], f["verdict"])
    # edge only at the 24h entry: both entries are needed
    mix = make_rows(100, lambda d, k: (d * 4 + k) % 5 == 0, marks=(24,)) + make_rows(100, lambda d, k: (d * 4 + k) % 50 == 0, marks=(4,))
    mx = W.analyse(mix, boot=400)
    ok("PROVE at 24h only: overall not PROVE", mx["h1"][24]["verdict"] == "PROVE" and mx["h1"][4]["verdict"] != "PROVE" and W.overall(mx) != "PROVE", (mx["h1"][24]["verdict"], mx["h1"][4]["verdict"]))
    # edge only in the newest 30%: the holdout cannot pick
    late = W.analyse(make_rows(100, lambda d, k: d >= 70 and (d * 4 + k) % 5 == 0), boot=300)
    ok("edge only in the newest 30%: not picked, not PROVE", not late["h1"][4]["pick"] and late["h1"][4]["verdict"] != "PROVE", late["h1"][4]["verdict"])
    # small sample
    small = W.analyse(make_rows(40, lambda d, k: (d * 4 + k) % 5 == 0), boot=300)
    ok("under 60 days: COLLECTING", W.overall(small) == "COLLECTING", small["h1"][4]["verdict"])
    few = W.analyse(make_rows(65, lambda d, k: True, per_day=1), boot=300)
    ok("65 days but 65 contracts per entry: not PROVE", W.overall(few) != "PROVE", few["h1"][4]["verdict"])
    # 1c asks never count toward the H1 sample
    one = W.analyse(make_rows(100, lambda d, k: True, ask_c=1), boot=300)
    ok("1c asks: counted in their own slice, H1 sample empty, never PROVE", one["h1"][4]["n"] == 0 and W.overall(one) != "PROVE" and any(s["bucket"] == "1c" for s in one["slices"]), one["h1"][4])
    ok("seeded bootstrap repeats exactly", W.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 == 0), boot=400)["h1"][4]["lo"] == h["lo"])
    # quarter Kelly: informational, positive for the real edge, zero when the lower-bound win rate is under the cost
    ok("quarter Kelly positive and small for the real edge", 0 < h["kelly"] < 0.25, h["kelly"], h["q_lb"])
    ok("quarter Kelly is zero for the loser", lose["h1"][4]["kelly"] == 0.0)
    # H2: buying NO on the tail at 96c wins 98% -> about +1c gross of fee 1c ... count-only line with the under-1c flag
    no = make_rows(100, lambda d, k: (d * 4 + k) % 50 != 0, ask_c=4, side="NO")
    for r in no:
        r["net_c"] = 100 * (r["win"] - 0.96 - W.fee_rounded(0.96))
    h2 = W.analyse(no + make_rows(100, lambda d, k: False), boot=300)["h2"][4]
    ok("H2 line: buy-NO mean = 0.98*3 - 0.02*97 = 1c at 96c ask, 1c fee", abs(h2["mean_c"] - (0.98 * 3 - 0.02 * 97)) < 1e-6, h2)
    txt = W.render(real, {"calls": 3, "budget": 10, "retries": 0, "series": 1})
    ok("report has RESULT wx_counts, wx_h1 (24h and 4h) and exactly one wx_verdict line", "RESULT wx_counts" in txt and txt.count("RESULT wx_h1") == 2 and txt.count("RESULT wx_verdict PROVE") == 1)
    ok("report says only H1 gets a verdict; H2 and slices are count-only", "INFO wx_h2" not in txt or "no verdict" in txt)
    ok("report: no dollar sign, no ticker-like text", "$" not in txt and "KXHIGHT-" not in txt)
    ov = W.analyse(make_rows(70, lambda d, k: False), boot=200, overround={4: [10, 20]})
    ok("overround: mean of per-event sums over 100c", near(ov["overround"][4]["mean_c"], 15.0) and ov["overround"][4]["events"] == 2 and "wx_overround mark=4h events=2" in W.render(ov))


class Resp:
    def __init__(self, body): self.body, self.headers = body.encode(), {}
    def read(self): return self.body


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def network():
    ok("allowlist: public market data ok", W.Client.allowed(W.KALSHI + "/series/KXHIGHNY") and W.Client.allowed(W.KALSHI + "/historical/markets"))
    ok("allowlist: candles ok", W.Client.allowed(W.KALSHI + "/series/KXHIGHNY/markets/KXHIGHNY-1/candlesticks?period_interval=60"))
    bad = ("/portfolio/balance", "/portfolio/orders", "/portfolio/positions", "/communications/rfqs", "/portfolio/events/orders")
    ok("allowlist: account and order paths refused", not any(W.Client.allowed(W.KALSHI + p) for p in bad))
    ok("allowlist: another host refused", not W.Client.allowed("https://example.com/trade-api/v2/markets"))
    try:
        W.Client().get(W.KALSHI + "/portfolio/balance"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    clock, sleeps, n = [0.0], [], [0]

    def op(req, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(req.full_url, 429, 7)
        return Resp('{"markets": []}')
    cl = W.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned", cl.get(W.KALSHI + "/markets") == '{"markets": []}' and cl.calls == 2 and cl.retries == 1)
    ok("Retry-After of 7s honoured", 7.0 in sleeps, sleeps)
    n2 = [0]
    def always(req, timeout):
        n2[0] += 1; raise http_err(req.full_url, 429)
    cl = W.Client(gap=0, opener=always, sleep=lambda s: None, tries=4, budget=100)
    try:
        cl.get(W.KALSHI + "/markets"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries", gave and n2[0] == 4, n2[0])
    cl = W.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(W.KALSHI + "/markets"); cl.get(W.KALSHI + "/markets")
    try:
        cl.get(W.KALSHI + "/markets"); stopped = False
    except W.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)


NOW = W.parse_ts("2026-12-01T00:00:00Z")
ASKS = {"T40": (0.03, 0.05), "B41": (0.40, 0.45), "T50": (0.45, 0.50)}


def full_run_opener(log):
    def op(req, timeout):
        u = req.full_url; log.append(u)
        if "/candlesticks" in u:
            tk = u.split("/markets/")[1].split("/")[0]
            bid, ask = ASKS[tk.split("-")[-1]]
            close = W.parse_ts("2026-11-10T21:00:00Z")
            return Resp(json.dumps({"candlesticks": [candle(close - 4 * 3600, bid, ask)]}))
        if "/historical/markets" in u:
            return Resp(json.dumps({"markets": [{"ticker": "KXHIGHT-26NOV10-" + s, "event_ticker": "KXHIGHT-26NOV10", "result": "no", "close_time": "2026-11-10T21:00:00Z",
                                                  "strike_type": t} for s, t in (("T40", "less"), ("B41", "between"), ("T50", "greater"))]}))
        if "/series/" in u:
            return Resp('{"series": {"fee_multiplier": 1}}')
        return Resp('{"markets": []}')
    return op


def runs():
    log = []
    cl = W.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=50)
    res, st = W.run(cl, ["KXHIGHT"], 90, TMP / "c1", boot=200, now=NOW)
    txt = W.render(res, st)
    ok("full run: complete, COLLECTING (one day), counts say complete=yes", not res["incomplete"] and "complete=yes" in txt and "RESULT wx_verdict COLLECTING" in txt, txt[:200])
    ok("full run: only public GETs, no account path", log and all(W.Client.allowed(u) for u in log) and not any("portfolio" in u for u in log))
    ok("full run (no ladder): candle requests only for the 2 tail brackets", sum("/candlesticks" in u for u in log) == 2, len(log))
    n0 = len(log)
    cl = W.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=50)
    W.run(cl, ["KXHIGHT"], 90, TMP / "c1", boot=200, now=NOW)
    ok("rerun reads the disk cache: no new requests", len(log) == n0, len(log) - n0)
    log3 = []
    cl = W.Client(gap=0, opener=full_run_opener(log3), sleep=lambda s: None, budget=50)
    res, st = W.run(cl, ["KXHIGHT"], 90, TMP / "c5", boot=200, now=NOW, ladder=True)
    ok("ladder run: 3 candle requests and overround = 5 + 45 + 50 - 100 = 0c", sum("/candlesticks" in u for u in log3) == 3 and res["overround"][4]["mean_c"] == 0 and res["overround"][4]["events"] == 1, res["overround"])
    sleeps, n = [], [0]
    def down(req, timeout):
        n[0] += 1; raise http_err(req.full_url, 429)
    cl = W.Client(gap=0, opener=down, sleep=sleeps.append, tries=3, budget=200)
    res, st = W.run(cl, ["KXA", "KXB", "KXC", "KXD", "KXE"], 90, TMP / "c2", boot=200, now=NOW)
    txt = W.render(res, st)
    ok("429 forever: INCOMPLETE and says so", res["incomplete"] and "INCOMPLETE" in txt and "RESULT wx_verdict INCOMPLETE" in txt, txt[:300])
    ok("429 forever: stopped after 3 give-ups x 3 tries = 9 requests", n[0] == 9 and len(sleeps) == 9, (n[0], len(sleeps)))
    ok("429 forever: no H1 verdict other than INCOMPLETE", all(h["verdict"] == "INCOMPLETE" for h in res["h1"].values()))
    cl = W.Client(gap=0, opener=lambda r, t: (_ for _ in ()).throw(urllib.error.URLError("no route")), sleep=lambda s: None, tries=2, budget=50)
    res, st = W.run(cl, ["KXHIGHT"], 90, TMP / "c3", boot=200, now=NOW)
    ok("network failure: INCOMPLETE, no exception", res["incomplete"])
    log2 = []
    cl = W.Client(gap=0, opener=full_run_opener(log2), sleep=lambda s: None, budget=4)
    res, st = W.run(cl, ["KXHIGHT"], 90, TMP / "c4", boot=200, now=NOW)
    ok("budget of 4 requests: INCOMPLETE and stops at the cap", res["incomplete"] and cl.calls == 4 and "budget" in st["reason"], (cl.calls, st["reason"]))
    inc = W.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 == 0), boot=300, incomplete=True)
    ok("incomplete + would-be PROVE: INCOMPLETE, never PROVE", W.overall(inc) == "INCOMPLETE" and "RESULT wx_verdict INCOMPLETE" in W.render(inc))
    with contextlib.redirect_stdout(io.StringIO()):
        est = W.main(["--estimate"])
    ok("--estimate sends nothing and exits 0", est == 0)
    # exit code 2 on INCOMPLETE through main(): endless 429 from the real client path is replaced by a stub client
    orig = W.Client
    class Dead(orig):
        def __init__(self, **kw):
            super().__init__(gap=0, opener=down, sleep=lambda s: None, tries=2, budget=50)
    W.Client = Dead
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = W.main(["--series", "KXHIGHT", "--cache", str(TMP / "c6")])
    finally:
        W.Client = orig
    ok("main exits 2 and prints INCOMPLETE when Kalshi will not answer", code == 2 and "INCOMPLETE" in out.getvalue(), code)


def isolation():
    src = open(os.path.join(REPO, "tools", "wxtail_report.py")).read()
    ok("never imports the engine or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no order, account or portfolio call in the source", "portfolio" not in src and "/orders" not in src)


for n, fn in (("fees", fees), ("one_market", one_market), ("gate", gate), ("network", network), ("runs", runs), ("isolation", isolation)):
    section(n, fn)
