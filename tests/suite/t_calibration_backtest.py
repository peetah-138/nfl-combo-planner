# CHECK: group=engine
# Calibration backtest (issue #1175), MEASURE ONLY: tools/calibration_backtest.py. The pure maths (blend, weight fit, no look-ahead in the pooled weight,
# whole-game bootstrap, one trade per game, cost), then the run on a synthetic live_ticks.db: a mid that is noisy around a state signal the model can see
# (the posterior wins and some bucket beats a 4c cost), a mid that is already the truth (wins stay at the luck count), read-only files, no tickers/dates in the
# output, SKIPPED on a missing file, and the markdown.
import os, re, math, random, hashlib, sqlite3, tempfile, importlib.util, traceback, sys
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
spec = importlib.util.spec_from_file_location("CB", os.path.join(REPO, "tools", "calibration_backtest.py"))
CB = importlib.util.module_from_spec(spec); spec.loader.exec_module(CB)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else " " + repr(why)))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def t_math():
    ok("blend is the weighted mix", abs(CB.blend(0.8, 0.4, 0.5) - 0.6) < 1e-12 and abs(CB.blend(0.8, 0.4, 1.0) - 0.8) < 1e-12 and CB.blend(None, 0.4, 0.5) == 0.4)
    ok("brier and log-loss", abs(CB.brier1(0.7, 1) - 0.09) < 1e-12 and abs(CB.logloss1(0.5, 0) - math.log(2)) < 1e-12 and math.isfinite(CB.logloss1(0.0, 1)))
    ok("lead buckets are in units of the sport's score spread", CB.lead_bucket(0, 10) == "close" and CB.lead_bucket(-30, 10) == "trail>1sd" and CB.lead_bucket(5, 10) == "lead"
       and CB.lead_bucket(15, 10) == "lead>1sd" and CB.lead_bucket(-5, 10) == "trail")
    rows = [{"game": "g%d" % i, "mid": 0.5, "p_state": 0.9 if i % 10 else 0.1, "y": 1 if i % 10 else 0} for i in range(100)]
    ok("fit_weight picks the model when only it is right, the mid when only the mid is right",
       CB.fit_weight(rows) == 1.0 and CB.fit_weight([dict(r, p_state=1 - r["p_state"]) for r in rows]) == 0.0 and CB.fit_weight([]) == CB.W0)
    ok("pooled weight: too few games stays at the day-one weight, many games move toward the fit but shrunk",
       CB.pooled_weight(rows[:5]) == CB.W0 and CB.W0 < CB.pooled_weight(rows) < 1.0
       and abs(CB.pooled_weight(rows) - (CB.W0 + 0.5 * 100 / 200.0)) < 1e-9)


def t_no_lookahead():
    rnd = random.Random(1)
    rows = [{"game": "g%d" % i, "day": i // 5, "mid": 0.5, "p_state": 0.5, "y": rnd.random() < 0.5, "league": "nba", "lead": 0, "t": 0.5} for i in range(200)]
    out, w = CB.add_posteriors(rows)
    ok("day one and any day with too little history use the day-one weight", w[0] == CB.W0 and len(out) == 200)
    # change ONLY the last day's outcomes and models: every earlier day's weight must not move
    rows2 = [dict(r, p_state=0.99, y=1) if r["day"] == 39 else r for r in rows]
    _o, w2 = CB.add_posteriors(rows2)
    ok("a day's weight depends only on strictly earlier days", all(w[d] == w2[d] for d in w if d <= 39))
    # a day's own rows must not affect its weight
    rows3 = [dict(r, p_state=0.01, y=1) if r["day"] == 20 else r for r in rows]
    _o3, w3 = CB.add_posteriors(rows3)
    ok("changing a day's own outcomes leaves that day's weight alone", w3[20] == w[20] and w3[19] == w[19])


def t_boot():
    rng = random.Random(3)
    r = CB.boot_ratio([(1.0, 1)] * 50, rng, 200)
    ok("a constant sample has a degenerate interval at the value", r == (1.0, 1.0, 1.0))
    ok("empty and single-game samples are handled", CB.boot_ratio([], rng, 50) is None and CB.boot_ratio([(0.3, 1)], rng, 50) == (0.3, None, None))
    parts = [(x, 1) for x in ([1.0] * 30 + [-1.0] * 30)]
    p, lo, hi = CB.boot_ratio(parts, rng, 500)
    ok("a mean of zero has an interval that straddles zero", abs(p) < 1e-12 and lo < 0 < hi)
    # one trade per game, the first qualifying state, long above the mid and short below
    g = [{"p_pool": 0.51, "mid": 0.5, "y": 1}, {"p_pool": 0.60, "mid": 0.5, "y": 1}, {"p_pool": 0.9, "mid": 0.5, "y": 0}]
    ok("trade_pnl takes the first state at or past the gap, long YES", abs(CB.trade_pnl(g) - 0.5) < 1e-12)
    ok("and goes long NO when the posterior is below the mid", abs(CB.trade_pnl([{"p_pool": 0.4, "mid": 0.5, "y": 0}]) - 0.5) < 1e-12
       and abs(CB.trade_pnl([{"p_pool": 0.4, "mid": 0.5, "y": 1}]) + 0.5) < 1e-12)
    ok("no state past the gap, no trade", CB.trade_pnl([{"p_pool": 0.51, "mid": 0.5, "y": 1}]) is None)
    rows = [{"game": "g%d" % i, "p_pool": 0.6, "mid": 0.5, "y": 1} for i in range(40)]
    pol = CB.policy_cell(rows, rng, draws=100)
    ok("the cost is subtracted from every trade", abs(pol["gross"][0] - 0.5) < 1e-12 and abs(pol["net"][0.05][0] - 0.45) < 1e-12 and pol["games"] == 40)
    ok("verdicts: BEATS, THIN, no", CB.verdict(pol, 0.05) == "BEATS" and CB.verdict(dict(pol, games=5), 0.05) == "THIN"
       and CB.verdict(CB.policy_cell([dict(r, y=0) for r in rows], rng, draws=100), 0.05) == "no")


def build_ticks(path, n_games, per_day, mid_noise, seed):
    rnd = random.Random(seed)
    db = sqlite3.connect(path)
    db.executescript("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
                     "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a integer, score_b integer, "
                     "period text, clock text, poss text, frac real, poss_side text);")
    out = {}
    base_ts = 1_800_000_000.0
    for g in range(n_games):
        day = g // per_day
        t0 = base_ts + day * 86400 + (g % per_day) * 3600
        a, b = "A" + chr(65 + g // 26 % 26) + chr(65 + g % 26), "B" + chr(65 + g // 26 % 26) + chr(65 + g % 26)
        ev = "26NOV%02d%s%s" % (day + 1, a, b)
        lead0 = rnd.gauss(0, 6)
        sa = sb = 0
        rows = []
        for s in range(14):
            t = 1.0 - (s + 1) / 15.0
            sa += rnd.choice((0, 0, 2, 3)); sb += rnd.choice((0, 0, 2, 3))
            lead = (sa - sb) + int(lead0 / 3)
            true = E.lqs_sigmoid(1.7 * E.lqs_z("basketball", lead, t))
            mid = E.lqs_sigmoid(E.lqs_logit(true) + (rnd.gauss(0, mid_noise) if mid_noise else 0.0))
            rows.append((t0 + s * 60.0, t, sa, sb, mid))
        mid_i = len(rows) // 2
        mz = E.lqs_z("basketball", rows[mid_i][2] - rows[mid_i][3] + int(lead0 / 3), rows[mid_i][1])
        tk = "KXNBAGAME-%s-%s" % (ev, a)
        out[tk] = "yes" if rnd.random() < E.lqs_sigmoid(1.7 * mz) else "no"
        for ts, t, sa_, sb_, mid in rows:
            db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (ts, tk, "nba", ev.upper(), mid - 0.01, mid + 0.01, mid, "book"))
            db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (ts + 0.5, "nba", "game%d" % g, a, b, sa_, sb_, "Q2", "5:00", "none", t, "none"))
    db.commit(); db.close()
    return out


def hist(path, outs):
    hd = sqlite3.connect(path); hd.execute("create table wp_outcome(ticker text, outcome text)")
    hd.executemany("insert into wp_outcome values(?,?)", list(outs.items())); hd.commit(); hd.close()


def t_run_planted():
    p, h = os.path.join(TMP, "lt.db"), os.path.join(TMP, "h.db")
    outs = build_ticks(p, 600, 8, 0.8, 5); hist(h, outs)
    before = (sha(p), sha(h))
    buf = []
    res = CB.run(E, p, h, buf.append, draws=200)
    text = "\n".join(buf)
    ok("read-only: both files are byte-identical afterwards", (sha(p), sha(h)) == before)
    ok("status OK with cells and a summary line", res["status"] == "OK" and "RESULT cal_summary cells_tested=" in text and "RESULT cal_cell league=ALL" in text)
    c = res["cells"][("ALL", "*", "*")]
    ok("a noisy mid + a visible signal: the pooled posterior's Brier is below the mid's, with the 90% range wholly below 0",
       not c["thin"] and c["score"]["d_brier"][2] < 0, c.get("score", {}).get("d_brier"))
    ok("and log-loss agrees", c["score"]["ll_pool"] < c["score"]["ll_mid"])
    ok("a bucket beats a 4c cost with 30+ traded games", res["beats4"] >= 1 and res["tested"] > res["beats4"], (res["beats4"], res["tested"]))
    ok("every printed cell is a league, time and lead bucket, with sample sizes", re.search(r"cal_cell league=nba time_left=\S+ lead=\S+ games=\d+ states=\d+", text) is not None)
    ok("no ticker, event, date or dollar sign in the output", not re.search(r"KXNBA|26NOV|game\d|\$|\d{4}-\d{2}-\d{2}", text), text[:200])
    md = CB.markdown(res)
    ok("markdown has the verdict and the luck count", "## Verdict" in md and "Expected by luck alone" in md and "| ALL |" in md)
    ok("walk-forward: the first block of days is never scored", len({r["day"] for r in res["rows"]}) < 75)


def t_run_fair():
    p, h = os.path.join(TMP, "lt2.db"), os.path.join(TMP, "h2.db")
    outs = build_ticks(p, 400, 8, 0.0, 9); hist(h, outs)
    buf = []
    res = CB.run(E, p, h, buf.append, draws=200)
    c = res["cells"][("ALL", "*", "*")]
    ok("a mid that is already the truth: 5c 'wins' stay within what luck alone gives across the buckets tested (the multiple-comparison count)",
       res["status"] == "OK" and res["beats5"] <= 2 * res["chance"] + 1, (res.get("beats5"), res.get("chance")))
    ok("and the pooled policy is not profitable after 4c", c["thin"] or c["policy"]["net"][0.04][0] < 0.0, c.get("policy", {}).get("net"))


def t_missing():
    buf = []
    r = CB.run(E, os.path.join(TMP, "nope.db"), None, buf.append)
    ok("a missing file is SKIPPED and the markdown says no verdict and what is missing", r["status"] == "SKIPPED" and "SKIPPED" in buf[0]
       and "no verdict" in CB.markdown(r) and "production Air" in CB.markdown(r))
    one = os.path.join(TMP, "one.db"); build_ticks(one, 6, 6, 0.5, 2)
    b2 = []
    ok("one game day: nothing held out, SKIPPED with the reason", CB.run(E, one, None, b2.append)["status"] == "SKIPPED")


for n, f in (("math", t_math), ("no_lookahead", t_no_lookahead), ("boot", t_boot), ("planted", t_run_planted), ("fair", t_run_fair), ("missing", t_missing)):
    section(n, f)
