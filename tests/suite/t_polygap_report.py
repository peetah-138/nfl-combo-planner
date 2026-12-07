# CHECK: group=engine
# tools/polygap_report.py (offline Kalshi vs Polymarket gap shadow on matched BTC/ETH above-threshold ladders, measure only) on canned
# data with hand-worked numbers: naming and daylight saving, Polymarket event parsing, pair matching, the signal and its net cents
# after Kalshi's fee and the slippage allowance, the H1 gate (a real edge PROVEs, no edge never does, an edge that fails the
# oldest-70% / newest-30% split is not PROVEd, one entry only is not PROVE, a small sample is COLLECTING), thin Polymarket volume
# skipped and counted, the network rules (public allowlist on both venues, 429 retried then INCOMPLETE with exit 2, hard request
# budget) and a clean full run. No network.
import os, json, tempfile, importlib.util, traceback, urllib.error, email.message, io, contextlib
from datetime import date, timedelta
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("G", os.path.join(REPO, "tools", "polygap_report.py"))
G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())
CLOSE = G.parse_ts("2026-11-21T00:00:00Z")         # 7 PM Eastern on 2026-11-20 (standard time)


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def names():
    ok("fee rate read from the engine", G.FEE_RATE == 0.07, G.FEE_RATE)
    ok("fee 40c = 2c (1.68c rounded up)", near(G.fee_rounded(0.40), 0.02), G.fee_rounded(0.40))
    ok("fee 4c at multiplier 2 = 1c", near(G.fee_rounded(0.04, 2.0), 0.01))
    ok("Kalshi event name: series, YYMONDD, hour 19", G.kalshi_event("KXBTCD", date(2026, 10, 6)) == "KXBTCD-26OCT0619", G.kalshi_event("KXBTCD", date(2026, 10, 6)))
    ok("Polymarket slug from the date", G.poly_slug("bitcoin", date(2026, 12, 4)) == "bitcoin-above-on-december-4-2026-7pm-et")
    ok("7 PM Eastern in daylight time is 23:00Z, in standard time 00:00Z next day",
       G.close_ts_of(date(2026, 10, 6)) == G.parse_ts("2026-10-06T23:00:00Z") and G.close_ts_of(date(2026, 12, 4)) == G.parse_ts("2026-12-05T00:00:00Z"))
    ok("Eastern day of the close", G.eastern_day(CLOSE) == "2026-11-20")
    ok("source labels", G.source_label("see https://www.binance.com/en/trade/BTC_USDT") == "binance" and G.source_label("CF Benchmarks' index") == "cf benchmarks" and G.source_label("x") == "unknown")


def poly_market(thr, yes="1", vol=500, q=None, end="2026-11-21T00:00:00Z"):
    return {"question": q or f"Bitcoin above {thr:,} on November 20, 7PM ET?", "groupItemTitle": f"{thr:,}", "outcomes": '["Yes", "No"]',
            "outcomePrices": json.dumps([yes, "0" if yes == "1" else "1"]), "clobTokenIds": json.dumps([f"tok{thr}", f"nok{thr}"]), "endDate": end,
            "volumeNum": vol, "resolutionSource": "https://www.binance.com/en/trade/BTC_USDT", "description": "Binance BTC/USDT 1h candle"}


def parsing():
    evs = [dict(markets=[poly_market(85000), poly_market(85200, yes="0"), poly_market(85400, q="Bitcoin below 85,400 on November 20?"),
                         dict(poly_market(85600), outcomePrices='["0.4", "0.6"]'), dict(poly_market(85800), groupItemTitle="Other")])]
    out = G.parse_poly_event(json.dumps(evs))
    ok("only resolved 'above' threshold markets kept (below, unresolved, odd title dropped)", [o["threshold"] for o in out] == [85000.0, 85200.0], out)
    ok("result, token, source, volume parsed", out[0]["result"] == "yes" and out[1]["result"] == "no" and out[0]["token"] == "tok85000" and out[0]["source"] == "binance" and out[0]["volume"] == 500)
    ok("no event gives nothing", G.parse_poly_event("[]") == [] and G.parse_poly_event(None) == [])
    ladder = [dict(threshold=float(t), end=CLOSE, result="yes", token=str(t), source="binance", volume=500) for t in range(85000, 86400, 200)]   # 7 thresholds
    kal = [dict(ticker=f"K{t}", floor_strike=t - 0.01, close_time="2026-11-21T00:00:00Z", result="yes", source="cf benchmarks") for t in range(85000, 86400, 200)]
    pairs, miss = G.match_pairs(ladder, kal, 3)
    ok("per_event=3 takes the central three of seven by rank", [p["poly"]["threshold"] for p in pairs] == [85400.0, 85600.0, 85800.0] and miss == 0, [p["poly"]["threshold"] for p in pairs])
    ok("Kalshi strike x.99 matches the round Polymarket threshold", pairs[0]["kalshi"]["ticker"] == "K85400")
    pairs, miss = G.match_pairs(ladder[:1], [dict(kal[0], floor_strike=85050.0)], 5)
    ok("a strike two cents-worth away is not a match, counted as unmatched", pairs == [] and miss == 1)
    pairs, miss = G.match_pairs(ladder[:1], [dict(kal[0], close_time="2026-11-21T01:00:00Z")], 5)
    ok("a different close time is not a match", pairs == [] and miss == 1)


def cand(t, bid, ask):
    return {"t": t, "ac": ask, "bc": bid}


def pair(result="yes", prs="yes"):
    return dict(poly=dict(threshold=85000.0, end=CLOSE, result=prs, token="t", source="binance", volume=500),
                kalshi=dict(ticker="K", floor_strike=84999.99, close_time="2026-11-21T00:00:00Z", result=result, source="cf benchmarks"))


def observation_math():
    t50 = CLOSE - 50 * 60
    r = G.observations("btc", 1.0, pair("yes"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.50]])
    by = {x["mark"]: x for x in r}
    ok("one mark with both prices gives one row", sorted(by) == [50], sorted(by))
    y = by[50]
    ok("YES signal: Polymarket 50c vs Kalshi ask 40c, fee 2c, slip 1c leaves +7c edge, trade taken", y["side"] == "YES" and y["ask_c"] == 40, y)
    ok("YES won: net = 100 - 40 - 2 - 1 = 57c", near(y["net_c"], 57.0), y["net_c"])
    ok("gap is Polymarket minus Kalshi mid: 50 - 39 = 11c", near(y["gap_c"], 11.0), y["gap_c"])
    ok("cost includes fee and slippage: 0.40 + 0.02 + 0.01", near(y["cost"], 0.43), y["cost"])
    r = G.observations("btc", 1.0, pair("no"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.50]])
    ok("YES lost: net = -40 - 2 - 1 = -43c", near(r[0]["net_c"], -43.0), r[0]["net_c"])
    r = G.observations("btc", 1.0, pair("no"), [cand(t50, 0.60, 0.62)], [[t50 - 60, 0.45]])
    ok("NO signal: Polymarket 45c below Kalshi bid 60c, NO costs 40c; NO won: 100 - 40 - 2 - 1 = 57c", r[0]["side"] == "NO" and r[0]["ask_c"] == 40 and near(r[0]["net_c"], 57.0), r[0])
    r = G.observations("btc", 1.0, pair("yes"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.42]])
    ok("gap too small after fee and slip: compared but no trade", len(r) == 1 and r[0]["side"] is None)
    r = G.observations("btc", 1.0, pair("yes"), [cand(t50, 0.98, 0.99)], [[t50 - 60, 0.999]])
    ok("ask above 98c: no trade", r[0]["side"] is None)
    ok("slip_c raises the bar: 2c-wide edge dies at 5c slip", G.observations("btc", 1.0, pair("yes"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.46]], slip_c=5.0)[0]["side"] is None
       and G.observations("btc", 1.0, pair("yes"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.46]], slip_c=1.0)[0]["side"] == "YES")
    ok("Polymarket price older than 30 minutes is not used", G.observations("btc", 1.0, pair(), [cand(t50, 0.38, 0.40)], [[t50 - 3600, 0.5]]) == [])
    ok("Kalshi quote older than 15 minutes is not used", G.observations("btc", 1.0, pair(), [cand(t50 - 1200, 0.38, 0.40)], [[t50 - 60, 0.5]]) == [])
    ok("a crossed Kalshi book gives nothing", G.observations("btc", 1.0, pair(), [cand(t50, 0.45, 0.40)], [[t50 - 60, 0.5]]) == [])
    ok("a price after the mark is never used (no look-ahead)", G.observations("btc", 1.0, pair(), [cand(t50 + 60, 0.38, 0.40)], [[t50 + 60, 0.5]]) == [])
    ok("missing history or candles gives nothing", G.observations("btc", 1.0, pair(), [], [[t50, 0.5]]) == [] and G.observations("btc", 1.0, pair(), [cand(t50, 0.3, 0.4)], []) == [])
    r = G.observations("btc", 1.0, pair("yes", "no"), [cand(t50, 0.38, 0.40)], [[t50 - 60, 0.50]])
    ok("outcome disagreement recorded, trade still scored on the Kalshi result", r[0]["agree"] is False and r[0]["net_c"] > 0)


def make_rows(n_days, win_fn, ask_c=40, per_day=4, marks=(50, 20), start=date(2026, 1, 1), edge=True):
    rows = []
    for d in range(n_days):
        day = (start + timedelta(days=d)).isoformat()
        for mk in marks:
            for k in range(per_day):
                w = 1.0 if win_fn(d, k) else 0.0
                p = ask_c / 100
                rows.append(dict(family="btc", day=day, mark=mk, gap_c=10.0, k_mid=p, p=p + 0.1, yes_won=bool(w), agree=True, src=("binance", "cf benchmarks"),
                                 side="YES" if edge else None, ask_c=ask_c, win=w, net_c=100 * (w - p - 0.02) - 1, cost=p + 0.03))
    return rows


def gate():
    # buy YES at 40c (cost 43c with fee+slip): winning 60% of the time earns about +17c
    real = G.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=400)
    h = real["h1"][20]
    ok("real edge: PROVE at both entries, overall PROVE", real["h1"][50]["verdict"] == "PROVE" and h["verdict"] == "PROVE" and G.overall(real) == "PROVE", h["verdict"], h["lo"])
    ok("real edge: mean about 17c, low end above 0, picked on the oldest 70%, n=400, days=100", abs(h["mean_c"] - 17.0) < 1.0 and h["lo"] > 0 and h["pick"] and h["n"] == 400 and h["days"] == 100, h)
    lose = G.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 1), boot=400)
    ok("no edge (20% wins at 40c): not a candidate, KILL, never PROVE", not lose["h1"][50]["pick"] and G.overall(lose) == "KILL", lose["h1"][50])
    flat = G.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 20 < 9), boot=400)      # 45% wins at cost 43c is about +2c; 42% is about -1c
    ok("near break-even is never PROVE on a thin margin", G.overall(flat) != "PROVE" or flat["h1"][50]["lo"] > 0)
    fake = G.analyse(make_rows(100, lambda d, k: ((d * 4 + k) % 5 < 4) if d < 70 else False), boot=400)
    f = fake["h1"][50]
    ok("fake edge: picked on the oldest 70% and whole-sample low end above 0 (so only the split can stop it)", f["pick"] and f["lo"] > 0, f["pick"], f["lo"])
    ok("fake edge: newest 30% negative, INCONCLUSIVE, overall not PROVE", f["newest_c"] < 0 and f["verdict"] == "INCONCLUSIVE" and G.overall(fake) == "INCONCLUSIVE", f["newest_c"], f["verdict"])
    mix = make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3, marks=(50,)) + make_rows(100, lambda d, k: (d * 4 + k) % 5 < 1, marks=(20,))
    mx = G.analyse(mix, boot=400)
    ok("PROVE at one entry only: overall not PROVE", mx["h1"][50]["verdict"] == "PROVE" and mx["h1"][20]["verdict"] != "PROVE" and G.overall(mx) != "PROVE", (mx["h1"][50]["verdict"], mx["h1"][20]["verdict"]))
    late = G.analyse(make_rows(100, lambda d, k: d >= 70 and (d * 4 + k) % 5 < 4), boot=300)
    ok("edge only in the newest 30%: not picked, not PROVE", not late["h1"][50]["pick"] and late["h1"][50]["verdict"] != "PROVE", late["h1"][50]["verdict"])
    small = G.analyse(make_rows(40, lambda d, k: (d * 4 + k) % 5 < 3), boot=300)
    ok("under 60 days: COLLECTING", G.overall(small) == "COLLECTING", small["h1"][50]["verdict"])
    few = G.analyse(make_rows(65, lambda d, k: True, per_day=1), boot=300)
    ok("65 days but 65 contracts per entry: not PROVE", G.overall(few) != "PROVE", few["h1"][50]["verdict"])
    ok("seeded bootstrap repeats exactly", G.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=400)["h1"][20]["lo"] == h["lo"])
    ok("quarter Kelly positive and small for the real edge, zero for the loser", 0 < h["kelly"] < 0.25 and lose["h1"][50]["kelly"] == 0.0, h["kelly"], h["q_lb"])
    inc = G.analyse(make_rows(100, lambda d, k: (d * 4 + k) % 5 < 3), boot=300, incomplete=True)
    ok("incomplete + would-be PROVE: INCOMPLETE, never PROVE", G.overall(inc) == "INCOMPLETE" and "RESULT polygap_verdict INCOMPLETE" in G.render(inc))
    txt = G.render(real, {"calls": 3, "budget": 10, "retries": 0, "days": 5})
    ok("report: RESULT polygap_counts, two polygap_h1, exactly one polygap_verdict, INFO kelly", "RESULT polygap_counts" in txt and txt.count("RESULT polygap_h1") == 2
       and txt.count("RESULT polygap_verdict PROVE") == 1 and "INFO kelly" in txt and "informational only" in txt)
    ok("report: wording-source lines and count-only gap lines", "COUNT polygap_wording polymarket_source=binance kalshi_source=cf benchmarks" in txt and "COUNT polygap_gap mark=50m" in txt)
    ok("report: no dollar sign, no ticker-like text", "$" not in txt and "KXBTCD-" not in txt and "tok85" not in txt)
    thin = G.analyse(make_rows(5, lambda d, k: True, per_day=1), boot=200)
    tt = G.render(thin)
    ok("thin history is stated plainly, verdict COLLECTING", thin["thin"] and "INFO polygap_thin yes" in tt and "too thin" in tt and "RESULT polygap_verdict COLLECTING" in tt)
    ok("a rich history is not called thin", not real["thin"] and "INFO polygap_thin no" in txt)


class Resp:
    def __init__(self, body): self.body, self.headers = body.encode(), {}
    def read(self): return self.body


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def network():
    K, GM, CL = G.KALSHI, G.GAMMA, G.CLOB
    ok("allowlist: Kalshi public market data and candles ok", G.Client.allowed(K + "/series/KXBTCD") and G.Client.allowed(K + "/historical/markets") and G.Client.allowed(K + "/historical/cutoff")
       and G.Client.allowed(K + "/series/KXBTCD/markets/KXBTCD-1/candlesticks?period_interval=1"))
    ok("allowlist: Polymarket events and price history ok", G.Client.allowed(GM + "/events?slug=x") and G.Client.allowed(CL + "/prices-history?market=1"))
    bad = (K + "/portfolio/balance", K + "/portfolio/orders", K + "/portfolio/positions", K + "/communications/rfqs", K + "/portfolio/events/orders",
           GM + "/markets", GM + "/profile", GM + "/orders", CL + "/order", CL + "/orders", CL + "/auth/api-key", CL + "/data/orders", CL + "/book",
           "https://data-api.polymarket.com/positions", "https://example.com/events", "http://gamma-api.polymarket.com/events", "https://clob.polymarket.com.evil.example/prices-history")
    ok("allowlist: account, order, trading and foreign paths refused on both venues", not any(G.Client.allowed(u) for u in bad), [u for u in bad if G.Client.allowed(u)])
    ok("allowlist: a Kalshi path on the Polymarket host (and the reverse) refused", not G.Client.allowed(GM + "/trade-api/v2/markets") and not G.Client.allowed("https://api.elections.kalshi.com/events"))
    try:
        G.Client().get(CL + "/order"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    clock, sleeps, n = [0.0], [], [0]

    def op(req, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(req.full_url, 429, 7)
        return Resp("[]")
    cl = G.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned", cl.get(GM + "/events?slug=x") == "[]" and cl.calls == 2 and cl.retries == 1)
    ok("Retry-After of 7s honoured", 7.0 in sleeps, sleeps)
    n2, sl = [0], []
    def always(req, timeout):
        n2[0] += 1; raise http_err(req.full_url, 429)
    cl = G.Client(gap=0, opener=always, sleep=sl.append, tries=4, budget=100)
    try:
        cl.get(CL + "/prices-history?market=1"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries with doubling back-off", gave and n2[0] == 4 and sl[:4] == [2.0, 4.0, 8.0, 16.0], (n2[0], sl))
    cl = G.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(K + "/markets"); cl.get(K + "/markets")
    try:
        cl.get(K + "/markets"); stopped = False
    except G.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)
    cl = G.Client(gap=0, opener=lambda r, t: (_ for _ in ()).throw(http_err(r.full_url, 404)), sleep=lambda s: None)
    ok("404 is an empty answer, not an error", cl.get(GM + "/events?slug=x") is None)


NOW = G.parse_ts("2026-11-21T12:00:00Z")          # the one day asked (days=1) is 2026-11-20, close 2026-11-21T00:00Z
T50, T20 = CLOSE - 50 * 60, CLOSE - 20 * 60


def full_run_opener(log):
    def op(req, timeout):
        u = req.full_url; log.append(u)
        if "/prices-history" in u:
            tok = u.split("market=")[1].split("&")[0]
            return Resp(json.dumps({"history": [{"t": T50 - 60, "p": 0.50}, {"t": T20 - 60, "p": 0.50}]} if tok in ("tok85000", "tok85200") else {"history": []}))
        if "gamma-api" in u:
            if "bitcoin-above-on-november-20-2026" in u:
                return Resp(json.dumps([dict(markets=[poly_market(85000), poly_market(85200, yes="0"), poly_market(85400, vol=5)])]))
            return Resp("[]")
        if "/candlesticks" in u:
            return Resp(json.dumps({"candlesticks": [{"end_period_ts": T50, "yes_bid": {"close_dollars": "0.38"}, "yes_ask": {"close_dollars": "0.40"}},
                                                      {"end_period_ts": T20, "yes_bid": {"close_dollars": "0.38"}, "yes_ask": {"close_dollars": "0.40"}}]}))
        if "/historical/cutoff" in u:
            return Resp('{"market_settled_ts": "2026-10-07T00:00:00Z"}')
        if "/markets" in u and "event_ticker" in u:
            return Resp(json.dumps({"markets": [dict(ticker=f"KXBTCD-26NOV2019-T{t}", event_ticker="KXBTCD-26NOV2019", result=r, close_time="2026-11-21T00:00:00Z",
                                                     strike_type="greater", floor_strike=t - 0.01, rules_primary="CF Benchmarks index") for t, r in ((85000, "yes"), (85200, "no"), (85400, "no"))]}))
        if "/series/" in u:
            return Resp('{"series": {"fee_multiplier": 1}}')
        return Resp("{}")
    return op


def runs():
    log = []
    cl = G.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=80)
    res, st = G.run(cl, G.FAMILIES, 1, TMP / "c1", boot=200, now=NOW)
    txt = G.render(res, st)
    ok("full run: complete, COLLECTING (one day), counts say complete=yes", not res["incomplete"] and "complete=yes" in txt and "RESULT polygap_verdict COLLECTING" in txt, txt[:300])
    ok("counts: 2 day-asset pairs, 1 Polymarket event (no ETH event), 3 matched, 1 skipped for thin volume, 2 scored",
       "day_asset_pairs=2 with_polymarket_event=1 matched_pairs=3 scored_pairs=2 skipped_thin_polymarket_volume=1" in txt, [l for l in txt.split("\n") if "polygap_counts" in l])
    ok("full run: 2 scored pairs x 2 marks = 4 comparable pair-marks, all triggered (YES at 40c, Polymarket 50c)", res["compared"] == 4 and res["h1"][50]["n"] == 2 and res["h1"][20]["n"] == 2, (res["compared"], res["h1"][50]["n"]))
    ok("full run: hand-worked mean at the 50m entry: one winner +57c, one loser -43c = +7c", near(res["h1"][50]["mean_c"], 7.0, 1e-6), res["h1"][50]["mean_c"])
    ok("full run: only public GETs, no account or order path", log and all(G.Client.allowed(u) for u in log) and not any(("portfolio" in u or "/order" in u) for u in log))
    ok("full run: the thin-volume threshold got no price or candle request", not any("tok85400" in u or "T85400" in u for u in log))
    ok("full run: Kalshi settled route chosen by the cutoff (live, status=settled)", any("status=settled" in u for u in log))
    n0 = len(log)
    cl = G.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=80)
    G.run(cl, G.FAMILIES, 1, TMP / "c1", boot=200, now=NOW)
    ok("rerun reads the disk cache: no new requests (cutoff and series aside)", len(log) - n0 <= 0, len(log) - n0)
    sleeps, n = [], [0]
    def down(req, timeout):
        n[0] += 1; raise http_err(req.full_url, 429)
    cl = G.Client(gap=0, opener=down, sleep=sleeps.append, tries=3, budget=200)
    res, st = G.run(cl, G.FAMILIES, 5, TMP / "c2", boot=200, now=NOW)
    txt = G.render(res, st)
    ok("429 forever: INCOMPLETE and says so", res["incomplete"] and "INCOMPLETE" in txt and "RESULT polygap_verdict INCOMPLETE" in txt, txt[:300])
    ok("429 forever: stopped after 3 tries (first call is the cutoff, a give-up on it ends the run)", n[0] <= 9 and len(sleeps) == n[0], (n[0], len(sleeps)))
    ok("429 forever: no H1 verdict other than INCOMPLETE", all(h["verdict"] == "INCOMPLETE" for h in res["h1"].values()))
    cl = G.Client(gap=0, opener=lambda r, t: (_ for _ in ()).throw(urllib.error.URLError("no route")), sleep=lambda s: None, tries=2, budget=50)
    res, st = G.run(cl, G.FAMILIES, 3, TMP / "c3", boot=200, now=NOW)
    ok("network failure: INCOMPLETE, no exception", res["incomplete"])
    log2 = []
    cl = G.Client(gap=0, opener=full_run_opener(log2), sleep=lambda s: None, budget=5)
    res, st = G.run(cl, G.FAMILIES, 1, TMP / "c4", boot=200, now=NOW)
    ok("budget of 5 requests: INCOMPLETE and stops at the cap", res["incomplete"] and cl.calls == 5 and "budget" in st["reason"], (cl.calls, st["reason"]))
    with contextlib.redirect_stdout(io.StringIO()):
        est = G.main(["--estimate"])
    ok("--estimate sends nothing and exits 0", est == 0)
    orig = G.Client
    class Dead(orig):
        def __init__(self, **kw):
            super().__init__(gap=0, opener=down, sleep=lambda s: None, tries=2, budget=50)
    G.Client = Dead
    try:
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = G.main(["--days", "3", "--cache", str(TMP / "c6")])
    finally:
        G.Client = orig
    ok("main exits 2 and prints INCOMPLETE when a venue will not answer", code == 2 and "INCOMPLETE" in out.getvalue(), code)


def isolation():
    src = open(os.path.join(REPO, "tools", "polygap_report.py")).read()
    ok("never imports the engine or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no Polymarket trading client, wallet or signing library", not any(w in src for w in ("py_clob_client", "web3", "eth_account", "private_key", "POLY_API_KEY")))
    ok("no order, account or portfolio call in the source", "portfolio" not in src and "/orders" not in src and "post(" not in src.lower())
    ok("only GET requests: no POST method anywhere", 'method="POST"' not in src and "method='POST'" not in src and "data=" not in src)
    ok("no app-loop wiring: the engine file does not mention the tool", "polygap_report" not in open(os.path.join(REPO, "nfl_combo_planner.py")).read())


for n, fn in (("names", names), ("parsing", parsing), ("observation_math", observation_math), ("gate", gate), ("network", network), ("runs", runs), ("isolation", isolation)):
    section(n, fn)
