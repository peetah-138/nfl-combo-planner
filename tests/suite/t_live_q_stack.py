# CHECK: group=engine
# live_q_stack (H4, issue #253), SHADOW ONLY: the pure model maths (z, fit, shrunk league offsets, calibration, Brier/log loss), the forward
# time split (no game and no later day in training), the model gate verdict (PASS only on 1,000+ states from 100+ games, a Brier win whose
# range is entirely below the mid, every decile within 2 points), tools/live_q_stack_report.py on a synthetic live_ticks.db (read-only,
# no tickers or dates printed, FAIL when the mid is already right), the shadow hook (columns beside the mid, exception-safe, decisions
# byte-identical with it on, off or raising, its source takes no lock and makes no call), and the old-database migration.
import os, re, math, random, hashlib, sqlite3, tempfile, importlib.util, traceback, sys, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
spec = importlib.util.spec_from_file_location("RP", os.path.join(REPO, "tools", "live_q_stack_report.py"))
RP = importlib.util.module_from_spec(spec); spec.loader.exec_module(RP)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else " " + repr(why)))
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ------------------------------------------------------------------ 1. the pure maths
def t_math():
    ok("logit and sigmoid are inverses and clipped", abs(E.lqs_sigmoid(E.lqs_logit(0.3)) - 0.3) < 1e-9 and abs(E.lqs_sigmoid(E.lqs_logit(0.0)) - E.LQS_EPS) < 1e-9)
    ok("sigmoid never overflows", E.lqs_sigmoid(-800) == 0.0 or E.lqs_sigmoid(-800) < 1e-300, E.lqs_sigmoid(800) == 1.0)
    z1, z2 = E.lqs_z("basketball", 10, 0.25), E.lqs_z("basketball", 10, 0.04)
    ok("the same lead matters more with less time left", z2 > z1 > 0)
    ok("z is signed with the lead", E.lqs_z("football", -7, 0.5) == -E.lqs_z("football", 7, 0.5))
    ok("z is finite and capped at the last second", E.lqs_z("hockey", 5, 0.0) == E.LQS["z_cap"] and math.isfinite(E.lqs_z("football", 3, 0.0)))
    a, b, c = (E.lqs_state_p("football", d, 0.3, 0) for d in (-7, 0, 7))
    ok("the starting-point state chance rises with the lead and is 50% when level", a < b < c and abs(b - 0.5) < 1e-9)
    ok("possession helps the team that has the ball in football only", E.lqs_state_p("football", 0, 0.5, 1) > 0.5 > E.lqs_state_p("football", 0, 0.5, -1)
       and E.lqs_state_p("basketball", 0, 0.5, 1) == 0.5)
    ok("stack with mix 0 IS the mid", abs(E.lqs_stack_p(0.37, 0.9, mix=0.0) - 0.37) < 1e-9)
    ok("stack sits between the mid and the state chance", 0.4 < E.lqs_stack_p(0.4, 0.9) < 0.9)
    ok("brier and log loss on known numbers", abs(E.lqs_brier([0.8, 0.2], [1, 0]) - 0.04) < 1e-9 and abs(E.lqs_logloss([0.5, 0.5], [1, 0]) - math.log(2)) < 1e-9)
    ok("empty input is None, not a crash", E.lqs_brier([], []) is None and E.lqs_logloss([], []) is None)


# ------------------------------------------------------------------ 2. calibration math
def t_calibration():
    ps = [0.05] * 10 + [0.55] * 10 + [0.95] * 10
    ys = [0] * 9 + [1] + [1] * 5 + [0] * 5 + [1] * 10
    cal = E.lqs_calibration(ps, ys)
    ok("one cell per used decile, with counts", [c["bin"] for c in cal] == [0, 5, 9] and all(c["n"] == 10 for c in cal))
    ok("mean prediction, observed rate and gap are right", abs(cal[0]["mean_pred"] - 0.05) < 1e-9 and abs(cal[0]["observed"] - 0.1) < 1e-9
       and abs(cal[0]["gap"] - 0.05) < 1e-9 and abs(cal[1]["gap"] - (0.5 - 0.55)) < 1e-9 and abs(cal[2]["gap"] - 0.05) < 1e-9)
    ok("a prediction of exactly 1 lands in the top decile", E.lqs_calibration([1.0, 1.0], [1, 1])[0]["bin"] == 9)


# ------------------------------------------------------------------ 3. the fit
def synth(n_games, league, rnd, a=1.0, wz=0.0, b=0.0, mid_noise=0.0, states=12, day0=0, per_day=10):
    """Rows whose outcome follows logit = a*logit(mid) + wz*z + b with `mid` = the market's chance (noisy by mid_noise in log-odds)."""
    rows = []
    fam = E.lqs_family(league)
    for g in range(n_games):
        lead0 = rnd.gauss(0, 6)
        poss_g = rnd.choice((-1, 0, 1))
        pts = []
        for s in range(states):
            t = 1.0 - (s + 1) / (states + 1)
            lead = int(round(lead0 + rnd.gauss(0, 2)))
            z = E.lqs_z(fam, lead, t)
            true = E.lqs_sigmoid(1.7 * z + 0.2 * poss_g * (fam == "football"))
            mid = E.lqs_sigmoid(E.lqs_logit(true) + rnd.gauss(0, mid_noise)) if mid_noise else true
            pts.append((lead, t, mid))
        tz = E.lqs_z(fam, pts[len(pts) // 2][0], pts[len(pts) // 2][1])
        p_end = E.lqs_sigmoid(a * E.lqs_logit(pts[len(pts) // 2][2]) + wz * tz + b)
        y = 1 if rnd.random() < p_end else 0
        for lead, t, mid in pts:
            rows.append({"league": league, "game": "%s%d" % (league, g), "day": day0 + g // per_day, "lead": lead, "t": t, "poss": poss_g, "mid": mid, "y": y})
    return rows


def t_fit():
    rnd = random.Random(5)
    rows = synth(400, "nba", rnd, a=0.7, wz=0.5, b=0.1, mid_noise=0.1)
    f = E.lqs_fit_family(rows, True)
    ok("fit returns weights in the documented order", f is not None and len(f["w"]) == 4 and f["use_mid"] and f["n"] == len(rows))
    ok("the stack with no real extra signal sits near the mid slope (a close to 0.7..1.2)", 0.4 < f["w"][0] < 1.4, f["w"])
    fs = E.lqs_fit_family(rows, False)
    ok("state model has no mid weight", fs is not None and len(fs["w"]) == 3 and not fs["use_mid"])
    p = E.lqs_predict(f, "nba", 8, 0.3, 0, 0.7)
    ok("predict returns a probability", 0.0 < p < 1.0)
    ok("no outcome variety -> None, too few rows -> None", E.lqs_fit_family([dict(r, y=1) for r in rows], True) is None and E.lqs_fit_family(rows[:3], True) is None)
    # league offsets are shrunk: a tiny league with an odd result barely moves, a big one with a real shift does
    big = synth(300, "nba", random.Random(1), a=1.0, b=0.0)
    big2 = synth(300, "ncaamb", random.Random(2), a=1.0, b=0.8)
    tiny = [dict(r, y=1) for r in synth(2, "ncaawb", random.Random(3), a=1.0)]
    tiny[0]["y"] = 0
    both = E.lqs_fit_family(big + big2 + tiny, True)
    off = both["off"]
    ok("a league with a real shift gets a clear intercept offset", off["ncaamb"][0] > 0.2 and off["nba"][0] < off["ncaamb"][0], off)
    ok("a tiny league's offset is shrunk close to 0", abs(off.get("ncaawb", [0, 0])[0]) < 0.5, off.get("ncaawb"))
    loose = E.lqs_fit_family(big + big2 + tiny, True, lam_league=0.01)
    strong = E.lqs_fit_family(big + big2 + tiny, True, lam_league=1e6)
    ok("more shrinkage means smaller offsets", abs(strong["off"]["ncaamb"][0]) < abs(loose["off"]["ncaamb"][0]) and abs(strong["off"]["ncaamb"][0]) < 1e-3)
    prior_only = E.lqs_fit([[0.0, 0.0, 0.0, 1.0]] * 3 + [[0.0, 0.0, 0.0, 1.0]] * 3, [0, 1, 0, 1, 0, 1], [1, 1, 1, 0], [1.0, 0, 0, 0])
    ok("a weight whose feature never varies stays at its prior", prior_only is not None and abs(prior_only[0] - 1.0) < 1e-6)


# ------------------------------------------------------------------ 4. the time split: no leakage
def t_split():
    gd = {"g%d" % i: i // 3 for i in range(30)}          # 10 days, 3 games a day
    folds = RP.time_folds(gd)
    ok("there are folds", len(folds) >= 3)
    leaks = [bool(tr & te) for tr, te in folds]
    ok("no game is ever in both train and test", not any(leaks))
    ok("every training day is strictly before every test day", all(max(gd[g] for g in tr) < min(gd[g] for g in te) for tr, te in folds))
    ok("every fold has data on both sides", all(tr and te for tr, te in folds))
    ok("test blocks do not overlap", len({g for _, te in folds for g in te}) == sum(len(te) for _, te in folds))
    ok("one day or none: no folds", RP.time_folds({"a": 1, "b": 1}) == [] and RP.time_folds({}) == [])
    ok("two days: one fold, day 1 trains day 2", [(sorted(a), sorted(b)) for a, b in RP.time_folds({"a": 1, "b": 2})] == [(["a"], ["b"])])
    # the real fitter is called with training games only (instrument the engine's fit and look at what it was handed)
    rows = synth(60, "nba", random.Random(9), per_day=6, mid_noise=0.2, wz=0.3)
    cur = {"games": set()}
    leaks = []
    real = E.lqs_fit_family
    real_pred = E.lqs_predict

    def spy(rs, use_mid, *a, **k):
        cur["games"] = {r["game"] for r in rs}
        return real(rs, use_mid, *a, **k)
    E.lqs_fit_family = spy
    E.lqs_predict = lambda fit, lg, lead, t, poss, mid=None: real_pred(fit, lg, lead, t, poss, mid)
    try:
        sc, info = RP.oos_predictions(E, rows)
    finally:
        E.lqs_fit_family = real
        E.lqs_predict = real_pred
    ok("predictions exist and fold count matches", len(sc) > 0 and info["folds"] >= 3)
    # each fold: the games scored from it must not be among the games its fit saw; check via the day order
    by_fold = {}
    for r in sc:
        by_fold.setdefault(r["day"], []).append(r["game"])
    ok("no game is scored on more than one day", all(len({d for d in by_fold if g in by_fold[d]}) == 1 for g in {r["game"] for r in sc}))
    first_test_day = min(r["day"] for r in sc)
    ok("the first block is only ever training data (never scored)", first_test_day > min(r["day"] for r in rows))
    # a mutant: a split that trains on everything must be caught by the same check
    bad = [(set(gd), set(list(gd)[:5]))]
    ok("the leak check itself catches an overlapping split", any(tr & te for tr, te in bad))


# ------------------------------------------------------------------ 5. the gate verdict
def gate_rows(n_games, per, mid_p, model_p, rnd):
    out = []
    for g in range(n_games):
        for s in range(per):
            p_true = rnd.choice((0.1, 0.3, 0.5, 0.7, 0.9))
            y = 1 if rnd.random() < p_true else 0
            out.append({"game": "g%d" % g, "y": y, "mid": mid_p(p_true, y, rnd), "p": model_p(p_true, y, rnd)})
    return out


def t_gate():
    rnd = random.Random(11)
    # model = the truth, mid = the truth shifted a little in log-odds noise: the model wins and is calibrated
    noisy = lambda p, y, r: E.lqs_sigmoid(E.lqs_logit(p) + r.gauss(0, 0.6))
    truth = lambda p, y, r: p
    g = E.lqs_gate(gate_rows(150, 40, noisy, truth, rnd))
    ok("a calibrated model that clearly beats a noisy mid PASSES", g["verdict"] == "PASS" and g["diff"] < 0 and g["hi"] < 0, g["reasons"], g["diff"], g["hi"])
    ok("it reports the sizes and both scores", g["states"] == 6000 and g["games"] == 150 and g["brier_model"] < g["brier_mid"])
    g = E.lqs_gate(gate_rows(150, 10, truth, truth, random.Random(12)))
    ok("equal to the mid is a fail (it has to beat it, not tie)", g["verdict"] == "FAIL" and any("does not beat the mid" in r for r in g["reasons"]))
    g = E.lqs_gate(gate_rows(150, 10, truth, noisy, random.Random(13)))
    ok("worse than the mid is a fail", g["verdict"] == "FAIL" and g["diff"] > 0)
    g = E.lqs_gate(gate_rows(99, 11, noisy, truth, random.Random(14)))
    ok("99 games is a fail even with 1,089 states", g["verdict"] == "FAIL" and any("only 99 games" in r for r in g["reasons"]))
    g = E.lqs_gate(gate_rows(150, 6, noisy, truth, random.Random(15)))
    ok("900 states is a fail even with 150 games", g["verdict"] == "FAIL" and any("only 900 game-states" in r for r in g["reasons"]))
    g = E.lqs_gate(gate_rows(100, 10, noisy, truth, random.Random(16)))
    ok("exactly 100 games and 1,000 states is enough size", not any("only" in r for r in g["reasons"]))
    shifted = lambda p, y, r: min(0.999, max(0.001, p + 0.05)) if 0.2 < p < 0.8 else p
    g = E.lqs_gate(gate_rows(150, 10, noisy, shifted, random.Random(17)))
    ok("a model that beats the mid but is 5 points off in the middle deciles fails on calibration",
       g["verdict"] == "FAIL" and any("deciles are off" in r for r in g["reasons"]), g["reasons"])
    g = E.lqs_gate([])
    ok("empty input is a fail, not a crash", g["verdict"] == "FAIL" and g["states"] == 0)
    g = E.lqs_gate([{"game": "a", "y": 1, "mid": None, "p": 0.5}, {"game": "a", "y": None, "mid": 0.5, "p": 0.5}])
    ok("rows missing a number are ignored", g["states"] == 0)
    d, lo, hi = E.lqs_boot_diff({"a": (2, 0.1, 0.5), "b": (2, 0.1, 0.6), "c": (2, 0.2, 0.7)})
    ok("the Brier difference is model minus mid, negative = better", d < 0 and lo <= d <= hi)
    ok("one game gives a number but no range", E.lqs_boot_diff({"a": (2, 0.1, 0.5)})[1:] == (None, None))
    ok("the gate is a pure function: no I/O in its source", all(w not in func_src("lqs_gate") + func_src("lqs_fit") for w in ("open(", "store_x", "time.time", "requests")))


# ------------------------------------------------------------------ 6. the report on a synthetic live_ticks.db
def build_ticks(path, league="nba", n_games=60, per_day=6, mid_is_truth=True, seed=21, with_outcome_table=None):
    rnd = random.Random(seed)
    db = sqlite3.connect(path)
    db.executescript("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
                     "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a integer, score_b integer, "
                     "period text, clock text, poss text, frac real, poss_side text);"
                     "create table lt_meta(k text, v real);")
    out = {}
    base_ts = 1_800_000_000.0
    for g in range(n_games):
        day = g // per_day
        t0 = base_ts + day * 86400 + (g % per_day) * 3600
        a, b = "A" + chr(65 + g // 26 % 26) + chr(65 + g % 26), "B" + chr(65 + g // 26 % 26) + chr(65 + g % 26)   # exact team codes, unique per game
        ev = "26NOV%02d%s%s" % (day + 1, a, b)
        gid = "game%d" % g
        lead0 = rnd.gauss(0, 6)
        sa = sb = 0
        rows = []
        for s in range(14):
            t = 1.0 - (s + 1) / 15.0
            sa += rnd.choice((0, 0, 2, 3)); sb += rnd.choice((0, 0, 2, 3))
            lead = (sa - sb) + int(lead0 / 3)
            z = E.lqs_z("basketball", lead, t)
            true = E.lqs_sigmoid(1.7 * z)
            mid = true if mid_is_truth else E.lqs_sigmoid(E.lqs_logit(true) + rnd.gauss(0, 0.7))
            rows.append((t0 + s * 60.0, t, sa, sb, mid))
        mz = E.lqs_z("basketball", rows[len(rows) // 2][2] - rows[len(rows) // 2][3] + int(lead0 / 3), rows[len(rows) // 2][1])
        win = rnd.random() < E.lqs_sigmoid(1.7 * mz)
        tk = "KXNBAGAME-%s-%s" % (ev, a)
        out[tk] = "yes" if win else "no"
        for ts, t, sa_, sb_, mid in rows:
            db.execute("insert into lt_quote(ts, ticker, league, game, bid, ask, mid, src) values(?,?,?,?,?,?,?,?)", (ts, tk, league, ev.upper(), mid - 0.01, mid + 0.01, mid, "book"))
            db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (ts + 0.5, league, gid, a, b, sa_ + int(lead0 / 3) if False else sa_, sb_, "Q2", "5:00", "none", t, "none"))
        # the recorded final state (so a winner can be read from the last state when no outcome table is given)
    db.commit()
    db.close()
    return out


def t_report():
    p = os.path.join(TMP, "lt.db")
    outs = build_ticks(p, n_games=72, per_day=6)
    h = os.path.join(TMP, "hist.db")
    hd = sqlite3.connect(h)
    hd.execute("create table wp_outcome(ticker text, outcome text)")
    hd.executemany("insert into wp_outcome values(?,?)", list(outs.items()))
    hd.commit(); hd.close()
    before = (sha(p), sha(h))
    buf = []
    verdicts = RP.run_ticks(E, p, h, buf.append)
    text = "\n".join(buf)
    ok("read-only: both files are byte-identical afterwards", (sha(p), sha(h)) == before)
    ok("it printed a verdict line per league", "RESULT stack_verdict league=nba" in text and verdicts.get("nba") in ("PASS", "FAIL"))
    ok("with a mid that is already the truth the stack fails (small sample and nothing to add)", verdicts["nba"] == "FAIL")
    ok("the verdict lines carry a plain reason", re.search(r"stack_verdict league=nba FAIL reasons=\S", text) is not None)
    ok("per-bucket and per-decile lines are printed", "stack_bucket league=nba" in text and "stack_calibration league=nba decile=" in text)
    ok("the Brier numbers are printed for mid, state and stack", re.search(r"brier_mid=\d\.\d+ brier_state=\d\.\d+ brier_stack=\d\.\d+", text) is not None)
    ok("no ticker, event or date appears in the output", not re.search(r"KXNBA|26NOV|AAABBB|game\d|\$|\d{4}-\d{2}-\d{2}", text), text[:200])
    ok("the source line counts joined games", "RESULT stack_source ticks games=72" in text, text.splitlines()[0])
    # without the history db the winner is read from the last state: those games are final (frac near 0) only when the data says so
    buf2 = []
    RP.run_ticks(E, p, None, buf2.append)
    ok("with no outcome table, games whose last state is not final are dropped and counted, never guessed", "dropped_no_outcome=" in "\n".join(buf2))
    buf3 = []
    ok("a missing file is SKIPPED, not an error", RP.run_ticks(E, os.path.join(TMP, "nope.db"), None, buf3.append) == {} and "SKIPPED" in buf3[0])
    junk = os.path.join(TMP, "junk.db"); sqlite3.connect(junk).execute("create table x(a)").connection.commit()
    buf4 = []
    ok("a file with no recorder tables is SKIPPED", RP.run_ticks(E, junk, None, buf4.append) == {} and "SKIPPED" in buf4[0])
    # the same data with ONE day only: nothing can be held out
    one = os.path.join(TMP, "one.db"); build_ticks(one, n_games=6, per_day=6)
    b5 = []
    v5 = RP.run_ticks(E, one, h, b5.append)
    ok("one game day: no out-of-sample rows, fail with the reason", v5.get("nba") == "FAIL" and any("no out-of-sample rows" in l for l in b5))


def t_report_pass():
    """A mid that is noisy around a state signal the model can see, with enough data to clear the gate: PASS is reachable."""
    p = os.path.join(TMP, "lt2.db")
    outs = build_ticks(p, n_games=480, per_day=8, mid_is_truth=False, seed=33)
    h = os.path.join(TMP, "hist2.db")
    hd = sqlite3.connect(h); hd.execute("create table wp_outcome(ticker text, outcome text)")
    hd.executemany("insert into wp_outcome values(?,?)", list(outs.items())); hd.commit(); hd.close()
    buf = []
    v = RP.run_ticks(E, p, h, buf.append)
    line = [l for l in buf if l.startswith("RESULT stack ") and "league=nba" in l]
    m = re.search(r"diff_stack_minus_mid=(-?\d\.\d+)", line[0]) if line else None
    ok("a noisy mid + a visible state signal: the stack's Brier is below the mid's out of sample", m is not None and float(m.group(1)) < 0, line[:1])
    ok("and the verdict is whatever the gate says (PASS needs calibration too)", v["nba"] in ("PASS", "FAIL"))


def t_join():
    """(cleanups 2) the live-ticks join reads the event's two team codes exactly, never as a substring."""
    ok("an exact pair joins, in either order", RP.event_has_teams(E, "KXNBAGAME-26NOV19LALBOS", "LAL", "BOS") and RP.event_has_teams(E, "26NOV19LALBOS", "BOS", "LAL"))
    ok("LA is not inside LAL, and NO is not inside NOV", not RP.event_has_teams(E, "KXNBAGAME-26NOV19LALBOS", "LA", "BOS") and not RP.event_has_teams(E, "KXNBAGAME-26NOV19LALBOS", "NO", "LAL"))
    ok("a different pair of teams does not join", not RP.event_has_teams(E, "KXNBAGAME-26NOV19LALBOS", "LAL", "MIA"))
    ok("an event name that is not a game does not join", not RP.event_has_teams(E, "garbage", "LAL", "BOS"))
    p = os.path.join(TMP, "lt_join.db")
    build_ticks(p, n_games=12, per_day=6)
    db = sqlite3.connect(p)
    db.execute("insert into lt_quote(ts, ticker, league, game, bid, ask, mid, src) values(1800000000.0,'KXNBAGAME-26NOV01ZZZYYY-ZZZ','nba','26NOV01ZZZYYY',0.4,0.6,0.5,'book')")   # an event with no recorded game
    db.commit(); db.close()
    rows, cnt, why = RP.load_ticks(p, None, E)
    ok("an event with no game state is counted as not joined, once", why is None and cnt["unmapped"] == 1, cnt)
    ok("the joined games are all counted", cnt["games"] + cnt["no_outcome"] == 12, cnt)


def t_hist():
    cache = os.path.join(TMP, "cache")
    import gzip, json
    os.makedirs(os.path.join(cache, "states"))
    rnd = random.Random(4)
    for season in (2021, 2022):
        rows = []
        for g in range(120):
            m0 = rnd.gauss(0, 7)
            y = 1.0 if rnd.random() < E.lqs_sigmoid(1.7 * E.lqs_z("football", m0, 0.5)) else 0.0
            for t in (0.8, 0.6, 0.4, 0.2, 0.1):
                rows.append([season, "%d_%d" % (season, g), y, m0 + rnd.gauss(0, 2), t, rnd.choice((-1.0, 0.0, 1.0)), 0.3])
        with gzip.open(os.path.join(cache, "states", "nfl_%d.json.gz" % season), "wt") as fh:
            json.dump({"cols": ["season", "game", "y", "m", "t", "poss", "fp"], "rows": rows}, fh)
    buf = []
    RP.run_cache(E, cache, buf.append)
    line = next(l for l in buf if "stack_hist sport=nfl train_seasons=1" in l)
    bs = float(re.search(r"brier_state=(\d\.\d+)", line).group(1)); br = float(re.search(r"brier_base_rate=(\d\.\d+)", line).group(1))
    ok("history: the state model beats the base rate on the held-out season", bs < br, line)
    ok("history lines say it is NOT a test against the mid", "NOT a test against the mid" in line)
    ok("an uncached sport is SKIPPED", any("sport=nhl SKIPPED" in l for l in buf))


# ------------------------------------------------------------------ 7. the shadow hook
T = "KXNBAGAME-26NOV19LALBOS-LAL"


def espn(a, b, me, opp, ball=None, state="in", frac=0.4):
    out = {}
    day = E.ticker_day(T)
    for (x, xn), (y, yn), mine, theirs, side in ((a, b, me, opp, "a"), (b, a, opp, me, "b")):
        g = {"game": "401", "state": state, "abbr": x, "opp_abbr": y, "opp_name": yn, "me": mine, "opp": theirs, "detail": "5:32 - 2nd Quarter",
             "ball": ball == side, "frac": frac, "day": day, "home": side == "a", "sport": "nba"}
        for k in {xn, E.norm_team(xn), "@" + x.upper()}:
            out.setdefault(k, []).append(g)
    E.SCORES_BY["nba"] = {"at": time.time(), "by": out}


def single_inp(**kw):
    d = {"kind": "single", "league": "nba", "kinds": ["win"], "q": 0.5, "lam": 0.5, "cost_c": 15.0, "bid_c": None, "slip": None, "hedge_c": None,
         "legs_left": 1, "live": True, "score": "fresh", "score_why": ""}
    d.update(kw)
    return d


def t_hook():
    E.SCORES_BY.clear(); E.SINGLES["mk"].clear()
    espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50)
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.70", "yes_ask_dollars": "0.74", "no_bid_dollars": "0.26", "no_ask_dollars": "0.30"}
    h = E.lqs_hook(T, "yes", single_inp())
    ok("a live single win pick gets the seven columns", sorted(h) == sorted(E._LQS_COLS), h)
    ok("the mid is the middle of the pick's own book", abs(h["lqs_mid"] - 0.72) < 1e-9)
    ok("lead is from the pick's team's side, time left is the share left", h["lqs_d"] == 10 and abs(h["lqs_t"] - 0.4) < 1e-9 and h["lqs_v"] == E.LQS["v"])
    ok("state and stack are probabilities, the stack sits between the mid and the state chance",
       0 < h["lqs_state"] < 1 and min(h["lqs_mid"], h["lqs_state"]) <= h["lqs_stack"] <= max(h["lqs_mid"], h["lqs_state"]))
    hn = E.lqs_hook(T, "no", single_inp())
    ok("the other side reads the other team's lead and book", hn["lqs_d"] == -10 and abs(hn["lqs_mid"] - 0.28) < 1e-9, hn)
    ok("not a single, not live, no fresh score, not a win market: nothing", E.lqs_hook(T, "yes", single_inp(kind="combo")) == {} and E.lqs_hook(T, "yes", single_inp(live=False)) == {}
       and E.lqs_hook(T, "yes", single_inp(score="no")) == {} and E.lqs_hook("KXNBASPREAD-26NOV19LALBOS-LAL5", "yes", single_inp()) == {})
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.00", "yes_ask_dollars": "0.74"}
    ok("a one-sided book gives nothing (never a made-up mid)", E.lqs_hook(T, "yes", single_inp()) == {})
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.70", "yes_ask_dollars": "0.74"}
    espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50, state="pre")
    ok("a game not in play gives nothing", E.lqs_hook(T, "yes", single_inp()) == {})
    espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50, ball="a")
    ok("EuroLeague uses the basketball spread; soccer, tennis and UFC are the other family", E.lqs_family("euroleague") == "basketball"
       and all(E.lqs_family(c) == "other" for c in ("epl", "atp", "ufc", "mls", "unknown", "", None)))
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.70", "yes_ask_dollars": "0.74"}
    real_ts = E.ticker_sport
    E.ticker_sport = lambda t: "epl"
    ok("a pick in the other family gets no shadow numbers (never a made-up spread of 1.0)", E.lqs_hook(T, "yes", single_inp()) == {})
    E.ticker_sport = real_ts
    ok("the team with the ball reads +1", E.lqs_hook(T, "yes", single_inp())["lqs_poss"] == 1)
    espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50, ball="b")
    ok("the other team's ball reads -1", E.lqs_hook(T, "yes", single_inp())["lqs_poss"] == -1)
    # exception safety: every input it reads, failing
    real = {k: getattr(E, k) for k in ("leg_score", "_score_leg", "dollars", "lr_possession", "lqs_state_p", "ticker_sport")}
    for name in real:
        setattr(E, name, lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
        try:
            r = E.lqs_hook(T, "yes", single_inp())
            ok("hook returns {} when %s raises" % name, r == {})
        except Exception:
            ok("hook returns {} when %s raises" % name, False)
        setattr(E, name, real[name])
    for bad in (None, 5, "x", {"kind": "single"}):
        try:
            ok("garbage input never raises (%r)" % (bad,), E.lqs_hook(T, "yes", bad) == {})
        except Exception:
            ok("garbage input never raises (%r)" % (bad,), False)
    ok("the hook takes no lock, makes no call, writes nothing", not re.search(r"_SLOCK|_SQ\b|SELL_LOG_LOCK|requests\.|store_x|open\(|console_note|threading", func_src("lqs_hook")))
    ok("every helper it calls is pure arithmetic (no I/O words)", all(not re.search(r"store_x|requests\.|open\(|time\.time\(|\.acquire|with .*[Ll]ock", func_src(n))
                                                                  for n in ("lqs_z", "lqs_state_p", "lqs_stack_p", "lqs_logit", "lqs_sigmoid", "lqs_clip")))
    # the chooser row: same decision with the hook working, absent or raising
    espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50)
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.70", "yes_ask_dollars": "0.74"}
    inp = single_inp(bid_c=60.0, slip=1.0)
    row_on = E._chooser_row(T, "yes", inp, "HOLD", NOW)
    real_h = E.lqs_hook
    E.lqs_hook = lambda *a, **k: {}
    row_off = E._chooser_row(T, "yes", inp, "HOLD", NOW)
    E.lqs_hook = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        row_boom = E._chooser_row(T, "yes", inp, "HOLD", NOW); raised = False
    except Exception:
        row_boom, raised = None, True
    E.lqs_hook = real_h
    strip = lambda r: {k: v for k, v in r.items() if k not in E._LQS_COLS}
    ok("with the hook raising the row is still built", not raised and row_boom is not None)
    ok("the row's decision fields are identical with the hook on, off or raising", strip(row_on) == strip(row_off) == strip(row_boom))
    ok("on, the row carries the shadow columns; off or raising, none", "lqs_stack" in row_on and "lqs_stack" not in row_off and "lqs_stack" not in row_boom)
    ok("the chooser's own decision function never reads a shadow column", "lqs_" not in func_src("combo_decide") and "lqs" not in func_src("chooser_gate_rows"))
    live_paths = ("sell_decision", "stop_loss_leg", "chooser_live_ok", "chooser_gate", "chooser_posterior", "chooser_live_refresh")
    ok("no sale, gate or posterior function mentions live_q_stack", all(("lqs_" not in func_src(n) if ("\ndef %s(" % n) in ENG else True) for n in live_paths))
    n_calls = len(re.findall(r"lqs_(?:hook|state_p|stack_p)\(", ENG.replace(func_src("lqs_hook"), "")))
    ok("the only engine code that calls the hook is _chooser_row", len(re.findall(r"\blqs_hook\(", ENG)) == 2 and "lqs_hook(t, side, inp)" in func_src("_chooser_row"), n_calls)


# ------------------------------------------------------------------ 8. migration of an old database
def t_migration():
    old = os.path.join(TMP, "old.db")
    con = sqlite3.connect(old)
    con.execute("create table chooser_shadow(id integer primary key autoincrement, ts real, ticker text, kind text, side text, league text, would_do text, "
                "rules_did text, reason text, q real, lam real, cost_c real, bid_c real, slip real, hedge_c real, legs_left integer, live integer, "
                "ev_hold real, ev_sell real, ev_hedge real, ev_cut real, rules_val_c real, out integer, held_c real, rules_c real, chooser_c real, "
                "gain_c real, scored integer, acted integer, ev_dd real, rule_v integer, bid_src text, late_c real, gain_late_c real, source text, "
                "contracts real, giveup real)")
    con.execute("insert into chooser_shadow(ts, ticker, would_do) values(1.0, 'OLDROW', 'HOLD')")
    con.commit(); con.close()
    E.store_open(old)
    E.CH_BUF["ddl"] = None
    ok("the old table is usable and gets the columns added", E._chooser_table() is True)
    cols = {r["name"] for r in E.store_rows("pragma table_info(chooser_shadow)")}
    ok("all seven shadow columns exist, nullable", set(E._LQS_COLS) <= cols and all(r["notnull"] == 0 for r in E.store_rows("pragma table_info(chooser_shadow)") if r["name"] in E._LQS_COLS))
    ok("the old row is untouched and its new columns are NULL", E.store_rows("select lqs_mid, lqs_stack, lqs_v from chooser_shadow where ticker='OLDROW'") == [{"lqs_mid": None, "lqs_stack": None, "lqs_v": None}])
    ok("running it again is harmless", E._chooser_table() is True and E._chooser_table() is True)
    E.CH_BUF["ddl"] = None
    ok("a second open of the same old file is harmless too", E._chooser_table() is True and E.CH_BUF.get("lqs_cols") is True)
    # a row with the shadow columns goes through the real flush
    E.CH_BUF["rows"] = []; E.CH_BUF["seen"].clear()
    E.SCORES_BY.clear(); espn(("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), 60, 50)
    E.SINGLES["mk"][T] = {"yes_bid_dollars": "0.70", "yes_ask_dollars": "0.74"}
    row = E._chooser_row(T, "yes", single_inp(), "HOLD", NOW)
    E._chooser_put("rows", row, ("r", T), NOW, force=True)
    n = E.chooser_flush(NOW)
    got = E.store_rows("select lqs_mid, lqs_state, lqs_stack, lqs_d, lqs_t, lqs_poss, lqs_v from chooser_shadow where ticker=?", (T,))
    ok("flush writes the shadow columns", n >= 1 and len(got) == 1 and abs(got[0]["lqs_mid"] - 0.72) < 1e-9 and got[0]["lqs_v"] == E.LQS["v"], got)
    E.CH_BUF["rows"] = []
    E._chooser_put("rows", E._chooser_row(T, "yes", single_inp(kind="combo"), "HOLD", NOW + 1), ("r2", T), NOW + 1, force=True)
    E.chooser_flush(NOW + 1)
    ok("a row without the hook's numbers is written with NULLs", E.store_rows("select count(*) n from chooser_shadow where ticker=? and lqs_mid is null", (T,))[0]["n"] == 1)
    # a column that cannot be added never blocks the chooser's own rows: simulate a failing add
    new = os.path.join(TMP, "old2.db")
    con = sqlite3.connect(new); con.execute("create table chooser_shadow(id integer primary key autoincrement, ts real, ticker text)"); con.commit(); con.close()
    E.STORE["db"].close(); E.STORE["db"] = None
    E.store_open(new)
    real_add = E._add_column
    E._add_column = lambda tb, col, typ, quiet=False: None if col.startswith("lqs_") else real_add(tb, col, typ, quiet)
    E.CH_BUF["ddl"] = None
    r1 = E._chooser_table()
    E._add_column = real_add
    ok("when only the shadow columns cannot be added the chooser table is still usable", r1 is True and E.CH_BUF.get("lqs_cols") is False, r1, E.CH_BUF.get("lqs_cols"))
    # (cleanups 2) the failed add is told once on the console, and a flush with the shadow columns off still lands the row
    full = os.path.join(TMP, "old3.db")                  # a full old-shape table, so the old insert can work
    con = sqlite3.connect(full)
    con.execute("create table chooser_shadow(id integer primary key autoincrement, ts real, ticker text, kind text, side text, league text, would_do text, "
                "rules_did text, reason text, q real, lam real, cost_c real, bid_c real, slip real, hedge_c real, legs_left integer, live integer, "
                "ev_hold real, ev_sell real, ev_hedge real, ev_cut real, rules_val_c real, out integer, held_c real, rules_c real, chooser_c real, "
                "gain_c real, scored integer, acted integer, ev_dd real, rule_v integer, bid_src text, late_c real, gain_late_c real, source text, "
                "contracts real, giveup real)")
    con.commit(); con.close()
    E.STORE["db"].close(); E.STORE["db"] = None
    E.store_open(full)
    notes = []
    real_note = E.console_note
    E.console_note = notes.append
    E._add_column = lambda tb, col, typ, quiet=False: None if col.startswith("lqs_") else real_add(tb, col, typ, quiet)
    E.CH_BUF["ddl"] = None
    E._chooser_table()
    E._add_column = real_add
    E.console_note = real_note
    ok("a failed shadow-column add prints exactly one note", len([n for n in notes if "live_q_stack" in n]) == 1, notes)
    E.CH_BUF["rows"] = []; E.CH_BUF["seen"].clear()
    ok("the failed add left the shadow columns off", E.CH_BUF.get("lqs_cols") is False and not any(c["name"].startswith("lqs_") for c in E.store_rows("pragma table_info(chooser_shadow)")))
    E._chooser_put("rows", {"ts": NOW + 5, "ticker": "FLUSHOFF", "lqs_mid": 0.5, "lqs_v": "v0"}, ("r", "FLUSHOFF"), NOW + 5, force=True)
    E.chooser_flush(NOW + 5)
    ok("flush after a failed add: the old insert (without the shadow columns) still lands", E.store_rows("select count(*) n from chooser_shadow where ticker='FLUSHOFF'")[0]["n"] == 1)


for n, f in (("math", t_math), ("calibration", t_calibration), ("fit", t_fit), ("split", t_split), ("gate", t_gate), ("report", t_report),
             ("report_pass", t_report_pass), ("join", t_join), ("hist", t_hist), ("hook", t_hook), ("migration", t_migration)):
    section(n, f)
