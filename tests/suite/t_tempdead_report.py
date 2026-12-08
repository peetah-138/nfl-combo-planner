# CHECK: group=engine
# tools/tempdead_report.py (offline observed-high lock on Kalshi daily high-temperature markets, measure only) on canned data with
# hand-worked numbers: the taker fee, the bracket and lock rules, the local standard-time day, the IEM observation parser, the entry
# rows (1 F risk zone, quote age, price limits, wrong locks), the day-clustered bootstrap, the H1 verdict logic, the network allowlist
# (Kalshi + IEM public GETs only, redirects too), the retry / budget rules and a clean full run on faked data.
# Each rule also has a mutant that must be caught. No network.
import os, json, math, tempfile, importlib.util, traceback, urllib.error, urllib.request, urllib.parse, email.message
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("T", os.path.join(REPO, "tools", "tempdead_report.py"))
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())
NY = ZoneInfo("America/New_York")
UTC = timezone.utc
ep = lambda y, mo, d, h=0, mi=0: int(datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def swap(name, new):
    """Replace a module function; returns the real one so the caller can put it back."""
    real = getattr(T, name)
    setattr(T, name, new)
    return real


def math_checks():
    ok("fee 50c = 1.75c", near(T.fee(0.5), 0.0175), T.fee(0.5))
    ok("fee 90c = 0.63c", near(T.fee(0.9), 0.0063), T.fee(0.9))
    ok("fee is zero at 0 and 1", T.fee(0.0) == 0 and T.fee(1.0) == 0)
    ok("whole degrees round half up: 74.5 -> 75, 74.49 -> 74, 75.0 -> 75, -0.5 -> 0", T.whole_f(74.5) == 75 and T.whole_f(74.49) == 74 and T.whole_f(75.0) == 75 and T.whole_f(-0.5) == 0)
    real = swap("fee", lambda p: 0.0)
    ok("mutant: a zero fee is caught (the 50c fee would not be 1.75c)", not near(T.fee(0.5), 0.0175))
    T.fee = real


def bracket_checks():
    B = T.bracket
    ok("'between' floor 70 cap 71 is the whole degrees 70..71", B({"strike_type": "between", "floor_strike": 70, "cap_strike": 71}) == (70, 71))
    ok("'greater' 73 means 74 and up", B({"strike_type": "greater", "floor_strike": 73.0}) == (74, None))
    ok("'less' 65 means 64 and down", B({"strike_type": "less", "cap_strike": 65}) == (None, 64))
    ok("unreadable or unknown strike types are skipped", B({"strike_type": "custom", "floor_strike": 1}) is None and B({"strike_type": "between", "floor_strike": 71, "cap_strike": 70}) is None
       and B({"strike_type": "greater"}) is None and B({}) is None)
    ok("event day is read from the ticker date (Dec 2 2026)", T.event_day({"event_ticker": "KXHIGHNY-26DEC02"}) == date(2026, 12, 2) and T.event_day({"ticker": "KXHIGHNY-26DEC02-B70.5"}) == date(2026, 12, 2))
    ok("a ticker with no date gives None", T.event_day({"ticker": "KXHIGHNY"}) is None and T.event_day({"ticker": "KXHIGHNY-XX"}) is None)
    L = T.lock
    ok("ruled out: top of the bracket 71, max 75 -> NO with gap 4", L((70, 71), 75) == ("NO", 4))
    ok("max inside or below the bracket decides nothing", L((70, 71), 71) is None and L((70, 71), 70) is None and L((70, 71), 60) is None)
    ok("one degree past the top is NO with gap 1 (the risk zone)", L((70, 71), 72) == ("NO", 1))
    ok("'or above' 74+ is hit at 76: YES gap 2; at 74: YES gap 0 not recorded, at 75 gap 1", L((74, None), 76) == ("YES", 2) and L((74, None), 74) is None and L((74, None), 75) == ("YES", 1))
    ok("'or above' bracket is never ruled out; 'or below' is never hit", L((74, None), 60) is None and L((None, 64), 40) is None)
    ok("'or below' 64- is ruled out at 70 (gap 6)", L((None, 64), 70) == ("NO", 6))


def time_checks():
    ok("winter: standard midnight is 05:00 UTC for New York, entry 15:00 EST is 20:00 UTC", T.lst_start(date(2026, 11, 20), NY) == ep(2026, 11, 20, 5) and T.entry_ts(date(2026, 11, 20), 15, NY) == ep(2026, 11, 20, 20))
    ok("daylight saving: the climate day still starts 05:00 UTC (1am EDT), entry 15:00 EDT is 19:00 UTC", T.lst_start(date(2026, 7, 1), NY) == ep(2026, 7, 1, 5) and T.entry_ts(date(2026, 7, 1), 15, NY) == ep(2026, 7, 1, 19))
    ok("Los Angeles winter midnight is 08:00 UTC; Denver 07:00 UTC", T.lst_start(date(2026, 11, 20), ZoneInfo("America/Los_Angeles")) == ep(2026, 11, 20, 8) and T.lst_start(date(2026, 7, 1), ZoneInfo("America/Denver")) == ep(2026, 7, 1, 7))
    real = swap("lst_start", lambda day, tz: T.entry_ts(day, 0, tz))
    ok("mutant: wall-clock midnight in summer (04:00 UTC) differs from the standard-time day start (caught)", T.lst_start(date(2026, 7, 1), NY) != ep(2026, 7, 1, 5))
    T.lst_start = real
    obs_ts, obs_v = [100, 200, 300, 400], [60.0, 75.4, 74.0, 90.0]
    ok("running max is inclusive of both ends and ignores the future", T.running_max(obs_ts, obs_v, 100, 300) == 75.4 and T.running_max(obs_ts, obs_v, 200, 200) == 75.4 and T.running_max(obs_ts, obs_v, 250, 300) == 74.0)
    ok("running max is None with no reading in the window", T.running_max(obs_ts, obs_v, 301, 399) is None and T.running_max(obs_ts, obs_v, 0, 50) is None)
    ok("months between two epochs", T.months_between(ep(2026, 11, 28), ep(2027, 1, 2)) == [(2026, 11), (2026, 12), (2027, 1)])


class Resp:
    def __init__(self, body): self.body, self.headers = body.encode(), {}
    def read(self, n=-1): return self.body


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def obs_parser():
    csv = "station,valid,tmpf\nNYC,2026-11-20 17:00,75.4\nNYC,2026-11-20 17:51,M\nNYC,2026-11-20 18:51,74.0\nNYC,bad,70\nNYC,2026-11-20 00:51,999\nNYC,2026-11-19 23:51,50.0\n"
    seen = []
    cl = T.Client(gap=0, opener=lambda r, t: (seen.append(r.full_url), Resp(csv))[1], sleep=lambda s: None)
    out = T.fetch_obs_month(cl, "NYC", 2026, 11)
    ok("observations: parsed ascending, missing 'M', bad dates and glitch values dropped", out == [[ep(2026, 11, 19, 23, 51), 50.0], [ep(2026, 11, 20, 17), 75.4], [ep(2026, 11, 20, 18, 51), 74.0]], out)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0]).query)
    ok("the IEM request is one UTC month, tmpf only, routine + special reports", q["sts"] == ["2026-11-01T00:00Z"] and q["ets"] == ["2026-12-01T00:00Z"] and q["data"] == ["tmpf"] and q["tz"] == ["Etc/UTC"] and q["report_type"] == ["3", "4"], q)
    dec = T.Client(gap=0, opener=lambda r, t: (seen.append(r.full_url), Resp("station,valid,tmpf\n"))[1], sleep=lambda s: None)
    T.fetch_obs_month(dec, "NYC", 2026, 12)
    ok("December rolls the month end into the next year's January 1", "ets=2027-01-01T00%3A00Z" in seen[-1] or "ets=2027-01-01T00:00Z" in seen[-1], seen[-1])
    ok("an empty answer is an empty list", T.fetch_obs_month(T.Client(gap=0, opener=lambda r, t: Resp(""), sleep=lambda s: None), "NYC", 2026, 11) == [])


def candle(t, bid, ask):
    return {"end_period_ts": t, "yes_bid": {"close_dollars": str(bid)}, "yes_ask": {"close_dollars": str(ask)}}


DAY = date(2026, 11, 20)                                  # a Friday in standard time: entry 15:00 EST = 20:00 UTC
E15 = T.entry_ts(DAY, 15, NY)
OBS_TS = [T.lst_start(DAY, NY) + 3600 * k for k in range(0, 14)]   # one reading an hour from local midnight standard time
OBS_V = [50.0 + 0.5 * k for k in range(0, 14)]
OBS_V[11] = 75.4                                          # 11:00 local: the high of the day so far (whole degrees: 75)
M_NO = {"ticker": "KXHIGHNY-26NOV20-B70.5", "event_ticker": "KXHIGHNY-26NOV20", "result": "no", "close_time": "2026-11-21T06:00:00Z", "strike_type": "between", "floor_strike": 70, "cap_strike": 71}
M_YES = {"ticker": "KXHIGHNY-26NOV20-T73", "event_ticker": "KXHIGHNY-26NOV20", "result": "yes", "close_time": "2026-11-21T06:00:00Z", "strike_type": "greater", "floor_strike": 73}


def mk_candles(bid, ask, hours=range(14, 23)):
    return T.parse_candles(json.dumps({"candlesticks": [candle(T.entry_ts(DAY, h, NY), bid, ask) for h in hours]}))


def entry_rows():
    rows = T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.10, 0.12), NY)
    ok("ruled-out bracket: one NO row per hour 15..22", [r["hour"] for r in rows] == list(T.HOURS) and all(r["side"] == "NO" for r in rows), [(r["hour"], r["side"]) for r in rows][:3])
    r = rows[0]
    ok("NO price is 1 - YES bid (90c), gap is 75 - 71 = 4", near(r["price_c"], 90.0) and r["gap"] == 4, (r["price_c"], r["gap"]))
    ok("settled NO: net = 100 * (1 - .90 - fee(.90)) = 9.37 cents", near(r["net_c"], 100 * (1 - 0.90 - T.fee(0.90)), 1e-6) and r["win"] == 1.0, r["net_c"])
    ok("day and quote age: the candle ending at the entry is 0 seconds old", r["day"] == "2026-11-20" and r["age_s"] == 0)
    wrong = T.entries("NYC", dict(M_NO, result="yes"), OBS_TS, OBS_V, mk_candles(0.10, 0.12), NY)
    ok("settled against the lock: net = -(90c + fee), counted as a wrong lock", near(wrong[0]["net_c"], -100 * (0.90 + T.fee(0.90)), 1e-6) and wrong[0]["win"] == 0.0 and T.summarize(wrong)["wrong"] == len(wrong))
    ok("YES bid under 4c on the dead bracket is not bought (the market already agrees)", T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.03, 0.05), NY) == [] and T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.0, 0.01), NY) == [])
    ok("YES bid of exactly 4c is bought", len(T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.04, 0.06), NY)) == len(T.HOURS))
    y = T.entries("NYC", M_YES, OBS_TS, OBS_V, mk_candles(0.80, 0.85), NY)
    ok("hit 'or above' bracket (74+, max 75): YES row at the 85c ask, gap 1 (risk zone)", y and y[0]["side"] == "YES" and near(y[0]["price_c"], 85.0) and y[0]["gap"] == 1, y[:1])
    ok("settled YES: net = 100 * (1 - .85 - fee(.85))", near(y[0]["net_c"], 100 * (1 - 0.85 - T.fee(0.85)), 1e-6))
    ok("YES ask of 97c or 100c (no quote) is not bought; 96c is", T.entries("NYC", M_YES, OBS_TS, OBS_V, mk_candles(0.90, 0.97), NY) == [] and T.entries("NYC", M_YES, OBS_TS, OBS_V, mk_candles(0.90, 1.0), NY) == []
       and len(T.entries("NYC", M_YES, OBS_TS, OBS_V, mk_candles(0.90, 0.96), NY)) == len(T.HOURS))
    ok("a missing ask or bid gives no row", T.entries("NYC", M_YES, OBS_TS, OBS_V, T.parse_candles(json.dumps({"candlesticks": [{"end_period_ts": E15, "yes_bid": {"close_dollars": "0.5"}}]})), NY) == []
       and T.entries("NYC", M_NO, OBS_TS, OBS_V, T.parse_candles(json.dumps({"candlesticks": [{"end_period_ts": E15, "yes_ask": {"close_dollars": "0.5"}}]})), NY) == [])
    # not locked: bracket above the max, bracket holding the max
    ok("a bracket the day can still reach (76-77) or already sits in (74-75) is not locked", T.entries("NYC", dict(M_NO, floor_strike=76, cap_strike=77), OBS_TS, OBS_V, mk_candles(0.10, 0.12), NY) == []
       and T.entries("NYC", dict(M_NO, floor_strike=74, cap_strike=75), OBS_TS, OBS_V, mk_candles(0.10, 0.12), NY) == [])
    # running max uses only readings up to the entry hour
    early = list(OBS_V)
    early[11], early[8] = 60.0, 75.4                      # the peak is at 08:00 local: known at 15:00
    late = list(OBS_V)
    late[11] = 60.0
    late_ts = OBS_TS[:]
    late_ts[13] = T.entry_ts(DAY, 18, NY) + 1             # a 75.4 reading arrives only after 18:00
    late[13] = 75.4
    rl = T.entries("NYC", M_NO, late_ts, late, mk_candles(0.10, 0.12), NY)
    ok("the max is read only up to each entry hour: a high first seen after 18:00 starts locking at 19:00", rl and min(r["hour"] for r in rl) == 19, [r["hour"] for r in rl][:2])
    ok("early peak locks from 15:00", T.entries("NYC", M_NO, OBS_TS, early, mk_candles(0.10, 0.12), NY)[0]["hour"] == 15)
    # staleness
    old = T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.10, 0.12, hours=[10]), NY)
    ok("a quote more than 2 hours old is not used", old == [], len(old))
    some = T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.10, 0.12, hours=[14]), NY)
    ok("the 14:00 candle is 1h old at 15:00, 2h at 16:00 (still used), 3h at 17:00 (dropped); ages recorded", [(r["hour"], r["age_s"]) for r in some] == [(15, 3600), (16, 7200)], [(r["hour"], r["age_s"]) for r in some])
    old_age = T.MAX_QUOTE_AGE_S
    T.MAX_QUOTE_AGE_S = 10 ** 9
    big = T.entries("NYC", M_NO, OBS_TS, OBS_V, mk_candles(0.10, 0.12, hours=[10]), NY, 10 ** 9)
    T.MAX_QUOTE_AGE_S = old_age
    ok("mutant: with the staleness cap off an 8-hour-old quote comes back (caught)", len(big) == len(T.HOURS))
    ok("no candles or an unsettled market gives no rows", T.entries("NYC", M_NO, OBS_TS, OBS_V, [], NY) == [] and T.entries("NYC", dict(M_NO, result=None), OBS_TS, OBS_V, mk_candles(0.1, 0.12), NY) == [])
    ok("lockable() uses observations only: the dead bracket yes, a higher one no", T.lockable(M_NO, OBS_TS, OBS_V, NY) and not T.lockable(dict(M_NO, floor_strike=76, cap_strike=77), OBS_TS, OBS_V, NY))
    # mutant: a lock rule that ignores the rounding margin
    ok("mutant: a rule locking at gap 0 would lock the bracket holding the max (caught by the not-locked check above)", T.lock((74, 75), 75) is None)


def make_rows(n_days, win_fn, price_c=90.0, per_day=6, start=date(2026, 1, 1), gap=4):
    rows = []
    for d in range(n_days):
        day = (start + timedelta(days=d)).isoformat()
        for k in range(per_day):
            w = 1.0 if win_fn(d, k) else 0.0
            rows.append(dict(city="NYC", day=day, key=f"{day}-{k % 3}", hour=15 + k, side="NO", gap=gap, price_c=price_c, win=w, age_s=0,
                             net_c=100 * (w - price_c / 100 - T.fee(price_c / 100))))
    return rows


def stats_checks():
    cl = {f"d{i}": [1.0, 1.0, 1.0, 1.0] for i in range(30)}
    cl.update({f"e{i}": [-1.0, -1.0, -1.0, -1.0] for i in range(30)})
    m, lo, hi = T.day_bootstrap(cl, "k", 1000)
    ok("bootstrap mean is the pooled per-contract mean", near(m, 0.0))
    ok("bootstrap range brackets the mean and is deterministic", lo < 0 < hi and T.day_bootstrap(cl, "k", 1000) == (m, lo, hi))
    ok("one day only: infinite range; no data: None", T.day_bootstrap({"d": [1.0, 2.0]}, "k", 100)[1:] == (-math.inf, math.inf) and T.day_bootstrap({}, "k", 100) is None)
    by = T.by_day(make_rows(3, lambda d, k: True, per_day=2))
    ok("by_day groups rows by their day", sorted(by) == ["2026-01-01", "2026-01-02", "2026-01-03"] and all(len(v) == 2 for v in by.values()))
    rows = []
    for d in range(70):
        win = d % 2 == 0                                   # whole days win or lose together
        rows += make_rows(1, lambda dd, k: win, per_day=8, start=date(2026, 1, 1) + timedelta(days=d))
    real_res = T.analyse(rows, boot=400)
    real = swap("by_day", lambda rs, field="net_c": {i: [r[field]] for i, r in enumerate(rs)})
    mut_res = T.analyse(rows, boot=400)
    T.by_day = real
    ok("day-correlated outcomes: the real bootstrap range is wider than the contract-level mutant (caught)", (real_res["hi"] - real_res["lo"]) > 1.3 * (mut_res["hi"] - mut_res["lo"]), (real_res["lo"], real_res["hi"], mut_res["lo"], mut_res["hi"]))
    mixed = make_rows(80, lambda d, k: True, per_day=3, gap=1) + make_rows(80, lambda d, k: True, per_day=3, gap=4)
    a = T.analyse(mixed, boot=100)
    ok("rows 1 F from the max are outside H1 and counted apart; gap 2 and up are inside", a["h1"]["n"] == 240 and a["zone"]["n"] == 240 and len(T.h1_rows(mixed)) == 240)
    ok("gap exactly 2 is inside H1 (the boundary)", len(T.h1_rows(make_rows(2, lambda d, k: True, per_day=1, gap=2))) == 2 and len(T.h1_rows(make_rows(2, lambda d, k: True, per_day=1, gap=1))) == 0)
    # mutant: no risk-zone exclusion lets a bad 1 F zone PROVE (zone rows lose, safe rows win slightly)
    zone_bad = make_rows(80, lambda d, k: False, per_day=3, gap=1, price_c=50.0)
    safe = make_rows(80, lambda d, k: (d * 3 + k) % 100 != 0, per_day=3, gap=4, price_c=99.0)
    both = zone_bad + safe
    ok("zone-only losses do not touch H1", T.analyse(both, boot=100)["h1"]["mean_c"] == T.summarize(safe)["mean_c"])
    old = T.MIN_GAP_F
    T.MIN_GAP_F = 1
    contaminated = T.analyse(both, boot=100)["h1"]["mean_c"]
    T.MIN_GAP_F = old
    ok("mutant: pulling the 1 F zone into H1 changes the answer (caught)", contaminated < T.summarize(safe)["mean_c"] - 10, contaminated)
    first = T.first_per_bracket(make_rows(1, lambda d, k: True, per_day=6))
    ok("first-hour-per-bracket keeps one row per bracket and side, the earliest hour", len(first) == 3 and sorted(r["hour"] for r in first) == [15, 16, 17], [r["hour"] for r in first])
    s = T.summarize(make_rows(2, lambda d, k: k != 0, per_day=3))
    ok("summary counts contracts, days, brackets and wrong locks", s["n"] == 6 and s["days"] == 2 and s["brackets"] == 6 and s["wrong"] == 2, s)
    ages = make_rows(2, lambda d, k: True, per_day=2)
    for i, r in enumerate(ages):
        r["age_s"] = [0, 600, 3600, 7200][i]
    an = T.analyse(ages, boot=50)
    ok("median quote age and the fresh-quote count (<= 15 min) are reported", near(an["median_age_min"], 60.0) and an["fresh"]["n"] == 2 and near(an["fresh_share"], 0.5), (an["median_age_min"], an["fresh"]))


def verdict_checks():
    V = T.verdict
    ok("PROVE: 60 days, 300 contracts, lower bound above 0", V(60, 300, 0.5, 9.0) == "PROVE")
    ok("lower bound at or below 0 is not PROVE", V(90, 900, 0.0, 9.0) == "INCONCLUSIVE" and V(90, 900, -1.0, 9.0) == "INCONCLUSIVE")
    ok("KILL: upper bound below 0 with the full sample", V(90, 900, -9.0, -0.1) == "KILL")
    ok("59 days or 299 contracts: INCONCLUSIVE even with a great bound", V(59, 900, 5.0, 9.0) == "INCONCLUSIVE" and V(90, 299, 5.0, 9.0) == "INCONCLUSIVE")
    ok("short sample never KILLs", V(10, 50, -9.0, -5.0) == "INCONCLUSIVE")
    ok("incomplete download never PROVEs or KILLs", V(90, 900, 5.0, 9.0, True) == "INCONCLUSIVE" and V(90, 900, -9.0, -5.0, True) == "INCONCLUSIVE")
    win = T.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 100 != 0, price_c=90.0), boot=400)          # 99% win at 90c: a real discount
    ok("a real discount (99% wins at 90c), 80 days x 6: PROVE", win["verdict"] == "PROVE" and win["h1"]["n"] == 480 and win["h1"]["days"] == 80, (win["verdict"], win["h1"], win["lo"]))
    lose = T.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 < 5, price_c=90.0), boot=400)          # the lock is wrong half the time
    ok("a lock that fails half the time at 90c: KILL", lose["verdict"] == "KILL", (lose["verdict"], lose["hi"]))
    fair = T.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 != 0, price_c=90.0), boot=400)         # 90% wins at 90c: priced right, fee eats it
    ok("an efficient market (90% wins at 90c): not PROVE", fair["verdict"] != "PROVE", fair["verdict"])
    ok("20 days of sure wins: INCONCLUSIVE (too few days)", T.analyse(make_rows(20, lambda d, k: True, price_c=90.0), boot=300)["verdict"] == "INCONCLUSIVE")
    ok("incomplete flag forces INCONCLUSIVE", T.analyse(make_rows(80, lambda d, k: True, price_c=90.0), boot=300, incomplete=True)["verdict"] == "INCONCLUSIVE")
    txt = T.render(win)
    last = txt.splitlines()[-1]
    ok("last line is a RESULT: line with verdict, contracts, days, p5/p95, quote age", last.startswith("RESULT: tempdead verdict=PROVE contracts=480 days=80 ") and " p5_c=" in last and " p95_c=" in last and "median_quote_age_min=" in last and "fresh_contracts=" in last, last)
    ok("report names the gate, the 1 F zone, the stale-quote note, cents only, no dollar sign", "60+ days" in txt and "within 1 F" in txt and "flatters H1" in txt and "$" not in txt)
    ok("report says H1 and H2 and gives only H1 a verdict", "H1 (pre-registered)" in txt and "H2 (counter)" in txt and "Only H1 gets a verdict" in txt)
    ok("report has no failure-word lines", "FAIL" not in txt.upper(), [ln for ln in txt.splitlines() if "FAIL" in ln.upper()][:1])
    ok("hours 15..22 each have a count line", sum(ln.startswith("COUNT h1 local_hour=") for ln in txt.splitlines()) == len(T.HOURS))
    real = swap("verdict", lambda days, n, lo, hi, incomplete=False: "PROVE" if days >= 60 and n >= 300 else "INCONCLUSIVE")
    bad = T.analyse(make_rows(80, lambda d, k: (d * 6 + k) % 10 != 0, price_c=90.0), boot=300)
    T.verdict = real
    ok("mutant: a verdict that skips the lower-bound test would PROVE an efficient market (caught)", bad["verdict"] == "PROVE" and fair["verdict"] != "PROVE")


def network():
    A = T.Client.allowed
    ok("allowlist: Kalshi markets, historical markets and both candle routes ok",
       A(T.KALSHI + "/markets") and A(T.KALSHI + "/historical/markets") and A(T.KALSHI + "/historical/markets/KXHIGHNY-1/candlesticks?x=1")
       and A(T.KALSHI + "/series/KXHIGHNY/markets/KXHIGHNY-1/candlesticks?period_interval=60"))
    ok("allowlist: the IEM ASOS archive ok", A(T.IEM_HOST + "/cgi-bin/request/asos.py?station=NYC&data=tmpf"))
    bad = (T.KALSHI + "/portfolio/balance", T.KALSHI + "/portfolio/orders", T.KALSHI + "/portfolio/positions", T.KALSHI + "/communications/rfqs",
           T.IEM_HOST + "/json/cli.py", T.IEM_HOST + "/cgi-bin/request/other.py", T.IEM_HOST + "/cgi-bin/request/asos.py/../../admin",
           "https://example.com/trade-api/v2/markets", "https://mesonet.agron.iastate.edu.evil.com/cgi-bin/request/asos.py",
           "http://mesonet.agron.iastate.edu/cgi-bin/request/asos.py", "https://api.elections.kalshi.com/cgi-bin/request/asos.py",
           "https://mesonet.agron.iastate.edu/trade-api/v2/markets")
    ok("allowlist: account, order, other-path, other-host, plain http and cross-host paths refused", not any(A(u) for u in bad), [u for u in bad if A(u)])
    try:
        T.Client().get(T.KALSHI + "/portfolio/balance"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    h = T.AllowlistRedirect()
    req = urllib.request.Request(T.IEM_HOST + "/cgi-bin/request/asos.py")
    try:
        h.redirect_request(req, None, 302, "x", email.message.Message(), "https://evil.example.com/x"); redir = False
    except urllib.error.HTTPError:
        redir = True
    ok("a redirect off the allowlist is refused", redir)
    try:
        h.redirect_request(req, None, 302, "x", email.message.Message(), T.KALSHI + "/portfolio/balance"); redir2 = False
    except urllib.error.HTTPError:
        redir2 = True
    ok("a redirect to a Kalshi account path is refused", redir2)
    real = T.Client.allowed
    T.Client.allowed = staticmethod(lambda url: True)
    caught = T.Client.allowed("https://example.com/x")
    T.Client.allowed = staticmethod(real)
    ok("mutant: an allow-everything check is caught (it would pass example.com; the real one does not)", caught and not T.Client.allowed("https://example.com/x"))
    clock, sleeps, n = [0.0], [], [0]

    def op(req, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(req.full_url, 429, 7)
        return Resp('{"markets": []}')
    cl = T.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned, Retry-After of 7s honoured", cl.get(T.KALSHI + "/markets") == '{"markets": []}' and cl.calls == 2 and 7.0 in sleeps, sleeps)
    cl.get(T.KALSHI + "/markets")
    ok("polite gap between requests: the next call waits out the 1s gap", sleeps[-1] > 0, sleeps)
    n2 = [0]

    def always(req, timeout):
        n2[0] += 1; raise http_err(req.full_url, 429)
    cl = T.Client(gap=0, opener=always, sleep=lambda s: None, tries=4, budget=100)
    try:
        cl.get(T.KALSHI + "/markets"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries", gave and n2[0] == 4, n2[0])
    cl = T.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(T.KALSHI + "/markets"); cl.get(T.KALSHI + "/markets")
    try:
        cl.get(T.KALSHI + "/markets"); stopped = False
    except T.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)
    pages = [json.dumps({"markets": [{"ticker": "S-%d" % i, "close_time": f"2026-0{9 - p}-01T00:00:00Z"} for i in range(2)], "cursor": "c%d" % p}) for p in range(1, 5)]
    seen = []

    def pg(req, timeout):
        seen.append(req.full_url); return Resp(pages[len(seen) - 1])
    got = T._pages(T.Client(gap=0, opener=pg, sleep=lambda s: None), "/historical/markets", {"series_ticker": "S"}, ep(2026, 7, 15))
    ok("historical list (newest first) stops paging once a page reaches back before the window: 2 requests, not 4", len(seen) == 2 and len(got) == 4, (len(seen), len(got)))


NOW = ep(2026, 12, 1)


def full_run_opener(log, result_no="no"):
    """Fake Kalshi + IEM for NYC: the observed max is 75 by 17:00 UTC every day; two brackets per day (70-71 ruled out, 74+ hit at 1 F)."""
    days = (10, 11, 12)

    def op(req, timeout):
        u = req.full_url; log.append(u)
        if u.startswith(T.IEM_HOST):
            rows = ["station,valid,tmpf"]
            for d in range(1, 31):
                for h in range(0, 24):
                    rows.append("NYC,2026-11-%02d %02d:00,%s" % (d, h, "75.4" if h == 17 else "60.0"))
            return Resp("\n".join(rows))
        if "/candlesticks" in u:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
            a, b = int(q["start_ts"][0]), int(q["end_ts"][0])
            t0 = a - a % 3600 + 3600
            return Resp(json.dumps({"candlesticks": [candle(t, 0.10, 0.12) for t in range(t0, b + 1, 3600)]}))
        if "/historical/markets" in u:
            ms = []
            for d in days:
                ms.append({"ticker": "KXHIGHNY-26NOV%02d-B70.5" % d, "event_ticker": "KXHIGHNY-26NOV%02d" % d, "result": result_no, "close_time": "2026-11-%02dT06:00:00Z" % (d + 1),
                           "strike_type": "between", "floor_strike": 70, "cap_strike": 71})
                ms.append({"ticker": "KXHIGHNY-26NOV%02d-T73" % d, "event_ticker": "KXHIGHNY-26NOV%02d" % d, "result": "yes", "close_time": "2026-11-%02dT06:00:00Z" % (d + 1),
                           "strike_type": "greater", "floor_strike": 73})
            return Resp(json.dumps({"markets": ms}))
        return Resp('{"markets": []}')
    return op


def runs():
    log = []
    cl = T.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=400)
    res, st = T.run(cl, 30, TMP / "c1", ["NYC"], boot=100, now=NOW)
    txt = T.render(res, st)
    ok("full run: complete, RESULT line says complete=yes", not res["incomplete"] and txt.splitlines()[-1].endswith("complete=yes"), txt.splitlines()[-1])
    ok("full run: only allowlisted public GETs, no account path", log and all(T.Client.allowed(u) for u in log) and not any("portfolio" in u for u in log))
    ok("full run: 6 brackets read, 6 candle requests, 3 IEM months (Oct, Nov, Dec)", st["markets"] == 6 and sum("/candlesticks" in u for u in log) == 6 and sum("asos.py" in u for u in log) == 3, (st, len(log)))
    ok("full run: the 70-71 brackets are H1 (NO, gap 4), the 74+ brackets sit in the 1 F zone", res["h1"]["n"] == 3 * len(T.HOURS) and res["h1"]["days"] == 3 and res["zone"]["n"] == 3 * len(T.HOURS), (res["h1"], res["zone"]))
    ok("full run: every H1 row won (settled NO) and nets 100*(1-.90-fee)", res["h1"]["wrong"] == 0 and near(res["h1"]["mean_c"], 100 * (1 - 0.90 - T.fee(0.90)), 1e-6), res["h1"])
    ok("full run: short sample is INCONCLUSIVE", res["verdict"] == "INCONCLUSIVE")
    n0 = len(log)
    T.run(T.Client(gap=0, opener=full_run_opener(log), sleep=lambda s: None, budget=400), 30, TMP / "c1", ["NYC"], boot=100, now=NOW)
    ok("rerun reads the disk cache: no candle or market request sent again", sum("/candlesticks" in u for u in log[n0:]) == 0 and sum("/markets" in u and "/candlesticks" not in u for u in log[n0:]) == 0, len(log) - n0)
    res2, _ = T.run(T.Client(gap=0, opener=full_run_opener([], "yes"), sleep=lambda s: None, budget=400), 30, TMP / "c4", ["NYC"], boot=100, now=NOW)
    ok("when the day settles against the lock, those H1 rows are counted as against the lock and lose", res2["h1"]["wrong"] == res2["h1"]["n"] > 0 and res2["h1"]["mean_c"] < 0, res2["h1"])
    sleeps, n = [], [0]

    def down(req, timeout):
        n[0] += 1; raise http_err(req.full_url, 429)
    res, st = T.run(T.Client(gap=0, opener=down, sleep=sleeps.append, tries=3, budget=200), 30, TMP / "c2", ["NYC", "CHI", "MIA", "AUS"], boot=100, now=NOW)
    ok("429 forever: INCOMPLETE, bounded: 3 cities x 3 tries = 9 requests", res["incomplete"] and n[0] == 9 and res["verdict"] == "INCONCLUSIVE", (n[0], res["verdict"]))
    ok("INCOMPLETE shows in the report and the RESULT line", "INCOMPLETE" in T.render(res, st) and T.render(res, st).splitlines()[-1].endswith("complete=no"))
    log2 = []
    cl = T.Client(gap=0, opener=full_run_opener(log2), sleep=lambda s: None, budget=3)
    res, st = T.run(cl, 30, TMP / "c3", ["NYC"], boot=100, now=NOW)
    ok("tiny budget: stops at the cap and says INCOMPLETE", res["incomplete"] and cl.calls == 3 and "budget" in st["reason"], (cl.calls, st["reason"]))
    ok("--estimate sends nothing and exits 0", T.main(["--estimate"]) == 0)
    try:
        T.main(["--cities", "ZZZ", "--estimate"]); bad = False
    except SystemExit:
        bad = True
    ok("an unknown city is refused before any request", bad)


def isolation():
    src = open(os.path.join(REPO, "tools", "tempdead_report.py")).read()
    ok("never imports the engine, requests, or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no order or account path in the allowlist", "portfolio" not in src.split("CITIES =")[0].split("ALLOWED = {")[1] and "/orders" not in src.split("CITIES =")[0])
    ok("the fee matches the crypto and non-sports shadow reports", T.FEE == 0.07 and "0.07 x P x (1 - P)" in open(os.path.join(REPO, "tools", "nonsports_shadow_report.py")).read())
    ok("eight cities, each with a Kalshi series, an IEM station and a zone", len(T.CITIES) == 8 and all(len(v) == 3 and v[0].startswith("KXHIGH") for v in T.CITIES.values()))
    ok("every zone name loads", all(ZoneInfo(v[2]) for v in T.CITIES.values()))


class BigResp:
    """A response of `size` bytes (optionally gzip-packed); read(n) hands out at most n bytes, like a socket."""
    def __init__(self, raw, gz=False):
        import gzip as _gz
        self.body = _gz.compress(raw) if gz else raw
        self.headers = {"Content-Encoding": "gzip"} if gz else {}
    def read(self, n=-1): return self.body if n is None or n < 0 else self.body[:n]


def body_limits():
    M = T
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
    M = T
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



for n, fn in (("math", math_checks), ("bracket", bracket_checks), ("time", time_checks), ("obs", obs_parser), ("entries", entry_rows), ("stats", stats_checks),
              ("verdict", verdict_checks), ("network", network), ("runs", runs), ("isolation", isolation), ("body limits", body_limits), ("wrong shape", wrong_shape)):
    section(n, fn)
