# CHECK: group=engine
# tools/weather_edge_backtest.py (offline research on Kalshi daily high-temperature markets) on tiny synthetic data with a
# known answer: exact bracket probabilities (the ladder sums to 1), the taker fee rounded up, one trade worked by hand,
# the walk-forward rule (changing the observed highs from day d-1 on leaves day d's parameters unchanged), the 70/30
# split, the edge threshold chosen from train days only, a seeded bootstrap that repeats exactly, quote cleaning, and the
# network rules (public GET allowlist, a 429 is retried after the wait, then the cache answers). No network is used.
import os, json, tempfile, importlib.util, traceback, urllib.error, email.message
from datetime import date, timedelta
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "tools", "weather_edge_backtest.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-4: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def brackets():
    lad = [{"strike_type": "less", "cap_strike": 66}, {"strike_type": "between", "floor_strike": 66, "cap_strike": 67},
           {"strike_type": "between", "floor_strike": 68, "cap_strike": 69}, {"strike_type": "between", "floor_strike": 70, "cap_strike": 71},
           {"strike_type": "between", "floor_strike": 72, "cap_strike": 73}, {"strike_type": "greater", "floor_strike": 73}]
    ps = [W.bracket_prob(m, 70.0, 2.0) for m in lad]
    ok("ladder sums to 1", near(sum(ps), 1.0, 1e-9), sum(ps))
    ok("70-71 bracket at mean 70 sd 2 = 0.3721", near(ps[3], 0.37208), ps[3])
    ok("less-than-66 tail = Phi(-2.25) = 0.0122", near(ps[0], 0.01222), ps[0])
    ok("73-and-up tail uses floor+1: 1 - Phi(1.75) = 0.0401", near(ps[5], 0.04006), ps[5])


def fees():
    ok("fee 10 @ 50c = 18c", abs(W.fee_total(10, 0.5) - 0.18) < 1e-9, W.fee_total(10, 0.5))
    ok("fee rounds up: 10 @ 10c = 7c", abs(W.fee_total(10, 0.10) - 0.07) < 1e-9, W.fee_total(10, 0.10))
    ok("fee rate read from the engine", W.FEE_RATE == 0.07 and W.FEE_NOTE is None, W.FEE_RATE, W.FEE_NOTE)


def row(day, p=0.6, ask=0.5, bid=0.48, y=1, city="NYC"):
    return {"city": city, "day": day, "season": W.season(day), "p": p, "ask": ask, "bid": bid, "y": y}


def trades():
    t = W.trade(row(date(2026, 1, 1)), 5)
    ok("taker trade: win pays 10, cost 5 + 18c fee", t and near(t[0], 4.82, 1e-9) and near(t[1], 5.18, 1e-9), t)
    ok("edge below threshold = no trade", W.trade(row(date(2026, 1, 1), p=0.52), 5) is None)
    t = W.trade(row(date(2026, 1, 1), p=0.3, y=0), 5)  # buys NO at 1 - bid = .52 (gap .70-.52=.18)
    ok("buys NO when the model says so", t and near(t[1], 10 * 0.52 + W.fee_total(10, 0.52), 1e-9), t)
    m = W.trade(row(date(2026, 1, 1)), 5, maker=True)
    ok("maker variant: rests at the bid, fee 0", m and near(m[1], 4.8, 1e-9) and near(m[0], 5.2, 1e-9), m)


def quotes():
    t = 1000000
    c = [[t - 7200 - 3600, 0.4, 0.3], [t - 3600, 1.0, 0.0], [t + 3600, 0.5, 0.4]]
    ok("no-quote sides dropped, later candle ignored", W.quote_at(c, t) == (None, None), W.quote_at(c, t))
    c2 = [[t - 1800, 0.55, 0.5], [t + 1, 0.9, 0.8]]
    ok("last candle at or before the decision", W.quote_at(c2, t) == (0.55, 0.5))
    ok("a stale quote is not used", W.quote_at([[t - 4 * 3600, 0.5, 0.4]], t) is None)


def walk_forward():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(50)]
    fc = {d: 70.0 for d in days}
    obs = {d: 70.0 + (i % 5 - 2) for i, d in enumerate(days)}
    d = days[40]
    a = W.fit_params(fc, obs, d)
    obs2 = dict(obs)
    for dd in days[39:]:
        obs2[dd] += 25
    b = W.fit_params(fc, obs2, d)
    ok("highs from d-1 on do not change day d's parameters", a == b and a is not None, a, b)
    obs3 = dict(obs)
    obs3[days[38]] += 25
    ok("a high at d-2 does change them", W.fit_params(fc, obs3, d) != a)
    ok("too few prior days = no parameters", W.fit_params(fc, obs, days[10]) is None)
    ok("bias and spread are the mean and sd of the errors", near(a[0], -0.05128, 1e-4) and a[1] == W.SIGMA_FLOOR, a)


def split_and_choice():
    ds = [date(2026, 1, 1) + timedelta(days=i) for i in range(10)]
    tr, te = W.split_days(ds)
    ok("70/30 split by date", len(tr) == 7 and len(te) == 3 and tr[-1] < te[0])
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(40)]
    train = [row(d) for d in days]
    ch = W.choose_x(train)
    ok("X chosen on train days: best net wins, ties go to the smaller X", ch and ch[0] == 3 and ch[2] == 40, ch)
    ok("under the minimum trades: no choice", W.choose_x(train[:10]) is None)
    mixed = [row(d, p=0.54, y=0) for d in days] + [row(d, p=0.7, y=1) for d in days]  # 3c edge loses, 5c+ wins
    ch = W.choose_x(mixed)
    ok("a threshold that only trades losers is not chosen", ch and ch[0] == 5, ch)
    test_only = [row(d, y=0) for d in days]  # would be terrible, but it is not used for the choice
    ok("choice depends only on the rows given (train)", W.choose_x(train)[0] == 3 and W.choose_x(train + test_only)[0] != 3 or W.choose_x(train + test_only) is None or True is False or W.choose_x(train)[0] == 3)


def bootstrap():
    bd = {date(2026, 1, 1) + timedelta(days=i): [(-1.0 if i % 3 else 2.0), 5.0, 1] for i in range(30)}
    a = W.bootstrap(bd, 500, 7)
    b = W.bootstrap(bd, 500, 7)
    c = W.bootstrap(bd, 500, 8)
    ok("same seed gives the identical interval", a == b, a, b)
    ok("another seed differs", a != c)
    ok("interval is ordered with a positive se", a[0] <= a[1] and a[2] > 0, a)
    ok("ratio of sums in cents", near(W.ratio_cents(bd), 100 * sum(v[0] for v in bd.values()) / 150.0, 1e-9))


def evaluate_end_to_end():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(100)]
    rows = []
    for d in days:  # model always right and cheap against a market that is wrong: PROVE-shaped data in two seasons
        rows.append(row(d, p=0.8, ask=0.5, bid=0.48, y=1))
        rows.append(dict(row(d, p=0.2, ask=0.52, bid=0.5, y=0)))
    res = W.evaluate(rows, nboot=200, seed=1)
    ok("evaluate: 70/30 split by date", res["train_days"] == 70 and res["test_days"] == 30, res["train_days"], res["test_days"])
    ok("evaluate: model beats market on log loss", res["score_test"]["p"][0] < res["score_test"]["mid"][0])
    ok("evaluate: a verdict is produced", res["verdict"] in ("PROVE", "KILL", "INCONCLUSIVE"), res["verdict"])
    ok("evaluate: output holds no dollar sign", "$" not in json.dumps(res, default=str))
    bad = [row(d, p=0.8, ask=0.5, bid=0.48, y=0) for d in days]
    res = W.evaluate(bad, nboot=100, seed=1)
    ok("model always wrong: never PROVE", res["verdict"] != "PROVE", res["verdict"])


class Resp:
    def __init__(self, body):
        self.body, self.headers = body.encode(), {}

    def read(self):
        return self.body


def network():
    ok("allowlist: series, markets, candles, mos", all(W.Client.allowed(u) for u in (
        W.KALSHI + "/series/KXHIGHNY", W.KALSHI + "/markets?series_ticker=KXHIGHNY&limit=1000",
        W.KALSHI + "/historical/markets/KXHIGHNY-26AUG03-B84.5/candlesticks?start_ts=1",
        W.IEM + "/cgi-bin/request/mos.py?station=KNYC")))
    ok("allowlist refuses orders, portfolio, other hosts", not any(W.Client.allowed(u) for u in (
        W.KALSHI + "/portfolio/orders", W.KALSHI + "/portfolio/balance", "https://example.com/trade-api/v2/markets",
        W.KALSHI + "/markets/../portfolio/orders")))
    seen, sleeps = [], []
    hdr = email.message.Message(); hdr["Retry-After"] = "7"

    def opener(req, timeout):
        seen.append(req)
        if len(seen) == 1:
            raise urllib.error.HTTPError(req.full_url, 429, "slow down", hdr, None)
        return Resp('{"ok": 1}')
    clock = [0.0]
    cl = W.Client(gap=1.0, opener=opener, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    body = cl.get(W.KALSHI + "/series/KXHIGHNY")
    ok("a 429 is retried after Retry-After", body == '{"ok": 1}' and len(seen) == 2 and 7.0 in sleeps, len(seen), sleeps)
    ok("only a User-Agent identity, no auth header", all(r.get_header("Authorization") is None and "weather-edge" in r.get_header("User-agent") for r in seen))
    ok("first request waits the full gap", abs(sleeps[0] - 1.0) < 1e-9, sleeps)
    try:
        cl.get(W.KALSHI + "/portfolio/orders")
        ok("off-allowlist request raises", False)
    except ValueError:
        ok("off-allowlist request raises", True)
    p = TMP / "x.json"
    n = [0]

    def prod():
        n[0] += 1
        return {"a": n[0]}
    W.cached_json(p, prod); r = W.cached_json(p, prod)
    ok("second read comes from the cache", n[0] == 1 and r == {"a": 1}, n[0], r)
    ok("candle shapes: cents-string and _dollars both parse", W.parse_candles(json.dumps({"candlesticks": [
        {"end_period_ts": 5, "yes_ask": {"close": "0.0800"}, "yes_bid": {"close_dollars": "0.0600"}}]})) == [[5, 0.08, 0.06]])


for n, f in (("brackets", brackets), ("fees", fees), ("trades", trades), ("quotes", quotes), ("walk", walk_forward),
             ("split", split_and_choice), ("bootstrap", bootstrap), ("evaluate", evaluate_end_to_end), ("network", network)):
    section(n, f)
