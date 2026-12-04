# CHECK: group=engine
# tools/sharp_line_edge.py (offline sharp-line edge test) on a tiny synthetic fixture with exact answers: the moneyline
# de-vig, kickoff time from the nflverse date and time, matching games to Kalshi winner tickers (including JAC/JAX),
# the fee-adjusted net per $1 staked of a hand-worked trade, the chronological 70/30 split (X chosen on the first part,
# the last part scored exactly once), a seeded bootstrap that repeats exactly, the verdict rule, and that no network
# function is touched. No network is used.
import os, importlib.util, traceback, io, contextlib
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("S", os.path.join(REPO, "tools", "sharp_line_edge.py"))
S = importlib.util.module_from_spec(spec); spec.loader.exec_module(S)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def close(a, b, tol=1e-9):
    return a is not None and abs(a - b) < tol


def fixture(n=20, away="AAA"):
    """n games, one a day, home fair 0.60 (-150/+150 de-vigged). Home ask .50 / bid .48 at T-15, away ask .52 / bid .50.
    The home side wins unless the game index is 4 mod 5."""
    games, markets, rows = [], [], {}
    for i in range(n):
        day = "2025-09-%02d" % (i + 1)
        kick = S.kickoff_epoch(day, "13:00")
        games.append({"home": "BBB", "away": away, "day": day, "kick": kick, "fair_home": S.devig(-150, 150), "season": "2025"})
        home_win = i % 5 != 4
        ev = "KXNFLGAME-25SEP%02d%sBBB" % (i + 1, "AAA")
        for team, settle, bid, ask in (("BBB", 10000 if home_win else 0, 4800, 5000), ("AAA", 0 if home_win else 10000, 5000, 5200)):
            t = ev + "-" + team
            markets.append({"ticker": t, "event": ev, "result": "yes" if settle else "no", "settle": settle})
            rows[t] = [[kick - 1200, bid, ask, bid, ask, None, 1]]
    return games, markets, rows


def devig_and_time():
    ok("even money de-vigs to 0.5", close(S.devig(-110, -110), 0.5))
    ok("-200/+200 is exactly 2/3", close(S.devig(-200, 200), 2 / 3))
    ok("-150/+130 proportional de-vig", close(S.devig(-150, 130), 0.6 / (0.6 + 100 / 230.0)), S.devig(-150, 130))
    ok("a pick'em with a favourite's margin sums to 1", close(S.devig(-120, 100) + S.devig(100, -120), 1.0))
    ok("kickoff is Eastern time converted to UTC (1pm EDT = 17:00Z)", S.kickoff_epoch("2025-09-07", "13:00") == 1757264400, S.kickoff_epoch("2025-09-07", "13:00"))
    ok("an empty kickoff time is None", S.kickoff_epoch("2025-09-07", "") is None)
    ok("ticker parse", S.parse_ticker("KXNFLGAME-25SEP07DALPHI-DAL") == ("2025-09-07", "DALPHI", "DAL"))
    ok("a non-winner ticker is refused", S.parse_ticker("KXNFLSPREAD-25SEP07DALPHI-DAL5") is None)


def matching():
    games, markets, rows = fixture(3, away="JAX")                       # nflverse says JAX, Kalshi says AAA: no match
    recs, cnt = S.match_games(markets, games, rows.get)
    ok("an unmatched game is not guessed", len(recs) == 0 and cnt["matched"] == 0, cnt)
    games, markets, rows = fixture(3, away="AAA")
    games.append({"home": "ZZZ", "away": "YYY", "day": "2025-12-01", "kick": 1, "fair_home": .5, "season": "2025"})
    recs, cnt = S.match_games(markets, games, rows.get)
    ok("three games matched, the extra one is not", len(recs) == 3 and cnt["matched"] == 3 and cnt["games_in_file"] == 4, cnt)
    ok("records are in kickoff order", [r["kick"] for r in recs] == sorted(r["kick"] for r in recs))
    jm = [dict(m, ticker=m["ticker"].replace("AAA", "JAC"), event=m["event"].replace("AAA", "JAC")) for m in markets]
    jr = {k.replace("AAA", "JAC"): v for k, v in rows.items()}
    g2 = [dict(g, away="JAX") for g in games[:3]]
    recs, cnt = S.match_games(jm, g2, jr.get)
    ok("Kalshi's JAC matches nflverse's JAX", len(recs) == 3, cnt)
    recs, cnt = S.match_games(markets, games[:3], lambda t: None)
    ok("no candles is counted, not guessed", len(recs) == 0 and cnt["no_candles"] == 3, cnt)


def fee_and_net():
    games, markets, rows = fixture(20)
    recs, _ = S.match_games(markets, games, rows.get)
    ok("fee at 50c for 100 contracts is 175c, so 1.75c a contract", close(S.fee_dollars_per_contract(0.5), 0.0175))
    tr = S.trades_at(recs, 15, 8)
    ok("only the home side is cheap by 8c (fair .60 vs ask .50; away fair .40 vs ask .52)", len(tr) == 20, len(tr))
    ok("stake = ask + fee", all(close(t[1], 0.5175) for t in tr))
    ok("net of a win and a loss", close(tr[0][2], 1 - 0.5175) and close(tr[4][2], -0.5175), (tr[0], tr[4]))
    ok("X=11c is too demanding: no trades", S.trades_at(recs, 15, 11) == [])
    ok("X=10c fires (a 10c gap is enough)", len(S.trades_at(recs, 15, 10)) == 20)
    win_t = [t for t in tr[:5]]
    want = 100 * (4 * (1 - 0.5175) - 0.5175) / (5 * 0.5175)
    ok("net cents per $1 staked, hand worked", close(S.net_cents(win_t), want), (S.net_cents(win_t), want))
    ok("no stake, no number", S.net_cents([]) is None)
    ok("a quote older than 10 minutes is not used", S.trades_at(recs, 60, 3) == [])
    kal, fair = S.score_prices(recs, 15)
    ok("Kalshi mid and sharp fair are scored on the same games", len(kal) == len(fair) == 20 and close(kal[0][0], 0.49) and close(fair[0][0], 0.6))
    ok("Brier of the sharp fair, hand worked", close(S.brier(fair), (16 * 0.16 + 4 * 0.36) / 20), S.brier(fair))
    ok("log loss is positive and finite", 0 < S.logloss(kal) < 5)
    cal = S.calibration(kal)
    ok("calibration puts the .49 mids in the 40-50% bucket", len(cal) == 1 and cal[0][2] == 20 and close(cal[0][4], 0.8), cal)


def split_and_boot():
    games, markets, rows = fixture(20)
    recs, _ = S.match_games(markets, games, rows.get)
    train, test = S.split_games(recs)
    ok("70/30 split by time", len(train) == 14 and len(test) == 6 and train[-1]["kick"] < test[0]["kick"])
    calls = []
    real = S.trades_at
    S.trades_at = lambda r, m, x: (calls.append(r), real(r, m, x))[1]
    try:
        res = S.evaluate(recs, 15, 300, 7)
    finally:
        S.trades_at = real
    ok("the held-out games are scored exactly once", sum(1 for c in calls if c is not recs[:14] and len(c) == 6) == 1 and sum(1 for c in calls if len(c) == 6) == 1, [len(c) for c in calls])
    ok("X is chosen on training games only; ties go to the smaller X", res["x"] == 3, res["x"])
    ok("test net is the hand-worked held-out number", close(res["test"][0], 100 * (4 * (1 - 0.5175) - 2 * 0.5175) / (6 * 0.5175)), res["test"])
    ok("sample size reported", res["n_train"] == 14 and res["n_test"] == 6 and res["test_trades"] == 6)
    a = S.boot_range(real(test, 15, 3), 300, 7)
    b = S.boot_range(real(test, 15, 3), 300, 7)
    c = S.boot_range(real(test, 15, 3), 300, 8)
    ok("the bootstrap repeats exactly for a seed", a == b)
    ok("a different seed gives a different resample (sd differs)", a[3] != c[3], (a, c))
    ok("the range brackets the point", a[1] <= a[0] <= a[2] and a[4] == 6, a)
    ok("a rule needs 10 training trades to be eligible", S.choose_threshold(recs[:5], 15)[0] is None)
    ok("no trades, no bootstrap", S.boot_range([], 10, 7) is None)
    ok("minimum detectable edge is 2.8 standard errors", close(S.mde(2.0), 5.6) and S.mde(None) is None)


def verdicts():
    ok("PROVE when the low end is above zero", S.verdict((5.0, 0.4, 9.0, 2, 50)) == "PROVE")
    ok("KILL when the point is below zero", S.verdict((-1.0, -6.0, 3.0, 2, 50)) == "KILL")
    ok("INCONCLUSIVE when the range spans zero and the point is not negative", S.verdict((1.0, -3.0, 5.0, 2, 50)) == "INCONCLUSIVE")
    ok("INCONCLUSIVE when nothing was scored", S.verdict(None) == "INCONCLUSIVE")
    ok("a low end of exactly zero is not PROVE", S.verdict((2.0, 0.0, 4.0, 1, 50)) == "INCONCLUSIVE")


def report_text():
    games, markets, rows = fixture(20)
    recs, cnt = S.match_games(markets, games, rows.get)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        S.report(recs, cnt, 15, 200, 7, out=print)
    txt = buf.getvalue()
    ok("the report prints the verdict line", "VERDICT: " in txt)
    ok("the report says no edge means no BIG edge", "no BIG edge" in txt and "minimum detectable edge" in txt)
    ok("no dollar signs in the output (cents per $1 only)", "$" not in txt.replace("per $1", ""), [l for l in txt.splitlines() if "$" in l.replace("per $1", "")][:2])


def no_network():
    src = open(os.path.join(REPO, "tools", "sharp_line_edge.py")).read()
    ok("the only network call is the one CSV download", src.count("urlopen(") == 1 and "def fetch_games" in src)
    ok("no order, key or portfolio path in the tool", not any(w in src.lower() for w in ("portfolio", "kalshi_send", "api_key", "orders/")))
    ok("games URL is the public nflverse file", S.GAMES_URL.startswith("https://raw.githubusercontent.com/nflverse/nfldata/"))


for name, fn in (("devig_and_time", devig_and_time), ("matching", matching), ("fee_and_net", fee_and_net),
                 ("split_and_boot", split_and_boot), ("verdicts", verdicts), ("report_text", report_text),
                 ("no_network", no_network)):
    section(name, fn)
