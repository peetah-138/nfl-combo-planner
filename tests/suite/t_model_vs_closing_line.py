# CHECK: group=engine
# tools/model_vs_closing_line.py (offline model-vs-closing-line test) on tiny synthetic data with exact answers: the
# moneyline de-vig, the planner's margin curve at its 13.5-point width (and that the engine still says 13.5), the
# loader (season range, ties, missing lines), log loss and Brier, the seeded bootstrap that repeats exactly, the chronological
# 70/30 split, the PROVE / KILL / INCONCLUSIVE rule, and that the report prints no dollar figures. No network is used.
import os, importlib.util, traceback, io, contextlib, math, tempfile, re
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("M", os.path.join(REPO, "tools", "model_vs_closing_line.py"))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def close(a, b, tol=1e-9):
    return a is not None and abs(a - b) < tol


def csv_file(rows):
    hdr = "game_id,season,gameday,home_team,away_team,home_score,away_score,home_moneyline,away_moneyline,spread_line\n"
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
    f.write(hdr + "".join(",".join(str(x) for x in r) + "\n" for r in rows))
    f.close()
    return f.name


def devig_t():
    ok("devig -150/+150 = 0.6", close(M.devig(-150, 150), 0.6))
    ok("devig even = 0.5", close(M.devig(-110, -110), 0.5))
    ok("devig +200/-250 sums right", close(M.devig(-250, 200), (250 / 350) / (250 / 350 + 100 / 300)))


def model_t():
    ok("model at spread 0 = 0.5", close(M.model_home_prob(0), 0.5))
    ok("model at one sd = Phi(1)", close(M.model_home_prob(13.5), 0.8413447460685429, 1e-9))
    ok("model symmetric", close(M.model_home_prob(-7) + M.model_home_prob(7), 1.0))
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    m = re.search(r'MARGIN_SD = \{"nfl": ([0-9.]+)', src)
    ok("tool width matches the engine's MARGIN_SD nfl", bool(m) and float(m.group(1)) == M.MARGIN_SD, m and m.group(1))


def load_t():
    rows = [("g1", 2018, "2018-09-09", "H", "A", 24, 17, -150, 130, 3.0),
            ("g2", 2017, "2017-09-09", "H", "A", 24, 17, -150, 130, 3.0),      # before range
            ("g3", 2019, "2019-09-09", "H", "A", 20, 20, -150, 130, 3.0),      # tie
            ("g4", 2020, "2020-09-09", "H", "A", 10, 17, "", "", ""),          # no lines
            ("g5", 2021, "2021-09-09", "H", "A", 10, 17, 150, -170, -3.0)]
    p = csv_file(rows)
    g, c = M.load_games(p)
    os.unlink(p)
    ok("loader keeps 2 games", len(g) == 2, len(g))
    ok("loader counts ties and no-lines", c["ties"] == 1 and c["no_lines"] == 1 and c["rows_in_range"] == 4, c)
    ok("loader orders by date, home result", g[0]["id"] == "g1" and g[0]["y"] == 1.0 and g[1]["y"] == 0.0)
    ok("model uses spread sign", g[0]["model"] > 0.5 > g[1]["model"])


def score_t():
    ok("logloss of 0.5", close(M.ll1(0.5, 1.0), math.log(2)))
    ok("brier", close(M.br1(0.8, 1.0), 0.04))
    ok("logloss clamps 0", math.isfinite(M.ll1(0.0, 1.0)))


def games(n, model_p, market_p, win_rate=0.6):
    out = []
    for i in range(n):
        out.append({"id": "g%04d" % i, "day": "2020-01-%02d" % (1 + i % 28), "season": 2020, "market": market_p,
                    "model": model_p, "y": 1.0 if (i % 10) < win_rate * 10 else 0.0})
    return out


def boot_t():
    g = games(400, 0.55, 0.6)
    a, b = M.boot_diff(g, 500, 5), M.boot_diff(g, 500, 5)
    ok("bootstrap repeats exactly", a == b)
    ok("interval brackets the point", a[1] <= a[0] <= a[2])
    d = M.ll1(0.55, 1.0) * 0.6 + M.ll1(0.55, 0.0) * 0.4 - (M.ll1(0.6, 1.0) * 0.6 + M.ll1(0.6, 0.0) * 0.4)
    ok("point is the hand-worked difference (model worse here)", close(a[0], d, 1e-9) and d > 0, a[0], d)
    ok("empty -> None", M.boot_diff([]) is None)
    older, newest = M.split_games(list(range(10)))
    ok("70/30 split in order", older == list(range(7)) and newest == [7, 8, 9])


def verdict_t():
    V = M.verdict
    ok("PROVE needs both upper ends below zero", V((-0.01, -0.02, -0.001), (-0.01, -0.03, -0.002), 1000, 700, 300) == "PROVE")
    ok("one segment touching zero is not PROVE", V((-0.01, -0.02, -0.001), (-0.01, -0.03, 0.002), 1000, 700, 300) == "INCONCLUSIVE")
    ok("KILL when worse on both", V((0.002, -0.001, 0.004), (0.003, -0.002, 0.008), 1000, 700, 300) == "KILL")
    ok("mixed signs inconclusive", V((0.002, -0.001, 0.004), (-0.003, -0.01, 0.008), 1000, 700, 300) == "INCONCLUSIVE")
    ok("too few games inconclusive", V((-0.01, -0.02, -0.001), (-0.01, -0.03, -0.002), 100, 70, 30) == "INCONCLUSIVE")
    ok("missing segment inconclusive", V(None, None, 0, 0, 0) == "INCONCLUSIVE")
    # end to end: a model that knows the outcome beats a flat 0.5 market
    g = games(500, 0.9, 0.5, win_rate=0.9)
    r = M.evaluate(g, 300, 3)
    ok("sharper-and-right model PROVEs end to end", r["verdict"] == "PROVE", r["verdict"])
    g2 = games(500, 0.5, 0.9, win_rate=0.9)
    ok("worse model KILLs end to end", M.evaluate(g2, 300, 3)["verdict"] == "KILL")


def report_t():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        M.report(games(400, 0.55, 0.6), {"rows_in_range": 410, "no_lines": 0, "no_score": 0, "ties": 10, "used": 400}, 200, 3)
    txt = buf.getvalue()
    ok("report has a verdict line", re.search(r"^VERDICT: (PROVE|KILL|INCONCLUSIVE)", txt, re.M) is not None)
    ok("report says it is not the live planner", "FAITHFULNESS" in txt)
    ok("report prints no dollar figures", "$" not in txt)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        M.report([], {"rows_in_range": 0, "no_lines": 0, "no_score": 0, "ties": 0, "used": 0})
    ok("empty data is INCONCLUSIVE", "VERDICT: INCONCLUSIVE" in buf.getvalue())


def network_t():
    calls = []
    orig = M.urllib.request.urlopen
    M.urllib.request.urlopen = lambda *a, **k: calls.append(a) or (_ for _ in ()).throw(OSError("blocked"))
    try:
        p = csv_file([("g1", 2018, "2018-09-09", "H", "A", 24, 17, -150, 130, 3.0)])
        M.load_games(p); os.unlink(p)
        M.evaluate(games(50, 0.5, 0.5), 50, 1)
        ok("loading and scoring never touch the network", not calls)
    finally:
        M.urllib.request.urlopen = orig


for n, f in (("devig", devig_t), ("model", model_t), ("load", load_t), ("score", score_t), ("boot", boot_t),
             ("verdict", verdict_t), ("report", report_t), ("network", network_t)):
    section(n, f)
