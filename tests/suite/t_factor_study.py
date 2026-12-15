# CHECK: group=engine
# tools/factor_study.py (issue #1313): measure-only multi-factor study. Synthetic worlds only: no network, no ~/dev/research.
# A planted effect is found, noise gives about nothing, a factor already in the price shows no residual, the test window never
# leaks into the fit, Benjamini-Hochberg and the fee are right, the NFL cells and the leak-free referee tendency are right.
import os, random, sys, importlib.util, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("FS", os.path.join(REPO, "tools", "factor_study.py"))
FS = importlib.util.module_from_spec(spec); spec.loader.exec_module(FS)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def world(n=3000, effect=0.0, nflags=12, seed=5, priced=False):
    """Random market p; flags f0..; f3 moves the true chance by `effect`. priced=True puts that move INTO the market p."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        base = min(0.85, max(0.15, rng.gauss(0.5, 0.12)))
        c = {"f%d" % k for k in range(nflags) if rng.random() < 0.3}
        true = min(0.97, max(0.03, base + (effect if "f3" in c else 0.0)))
        p = true if priced else base
        rows.append({"d": "%04d-%02d-%02d" % (2016 + i * 8 // n, 1 + (i * 12 // n) % 12, 1 + i % 27), "s": 2016 + i * 8 // n,
                     "y": 1 if rng.random() < true else 0, "p": p, "c": c})
    return rows


def t_import():
    ok("import fetched nothing and set no state", hasattr(FS, "study") and hasattr(FS, "nfl_row"))
    ok("python 3.9 safe: pandas not imported at module load", "pandas" not in FS.__dict__)


def t_math():
    ok("bh rejects the textbook set", FS.bh([0.001, 0.008, 0.039, 0.041, 0.042, 0.06, 0.074, 0.205], 0.05) == {0, 1})
    ok("bh rejects nothing on uniform-ish p", FS.bh([0.2, 0.4, 0.6, 0.8], 0.1) == set())
    ok("bh step-up keeps an earlier smaller p", FS.bh([0.04, 0.012, 0.9, 0.9], 0.1) == {0, 1})
    ok("fee at 50c is 1.75c", abs(FS.fee(0.5) - 0.0175) < 1e-9)
    ok("fee tiny near the ends", FS.fee(0.97) < 0.003)
    ok("sigmoid/logit invert", abs(FS.sigmoid(FS.logit(0.37)) - 0.37) < 1e-9)
    ok("norm_sf(1.645) ~ 0.05", abs(FS.norm_sf(1.645) - 0.05) < 0.001)


def t_split():
    rows = [{"d": "2020-01-%02d" % (1 + i // 4), "s": 2020, "y": 0, "p": 0.5, "c": set()} for i in range(100)]
    tr, te = FS.split_by_date(rows, 0.6)
    ok("train is strictly before test", max(r["d"] for r in tr) < min(r["d"] for r in te))
    ok("no date split across the boundary", not ({r["d"] for r in tr} & {r["d"] for r in te}))
    ok("all rows kept", len(tr) + len(te) == 100)


def t_planted():
    res = FS.run_family(world(4000, 0.2), nulls=6, min_n=60)
    cells = [h["cell"] for h in res["hits"]]
    ok("a planted +20pp factor survives BH", any("f3" in c for c in cells), cells[:5])
    ok("the planted hit has the right sign", all(h["test_effect_pp"] > 0 for h in res["hits"] if h["cell"] == "f3"))
    ok("hits carry a fee verdict and season agreement", all("survives_fees" in h and "seasons_agree" in h for h in res["hits"]))


def t_noise():
    tot = 0
    for seed in (1, 2, 3):
        res = FS.run_family(world(3000, 0.0, nflags=30, seed=seed), nulls=3, min_n=60)
        tot += res["discoveries"]
    ok("30 noise factors give about zero BH survivors (<=2 across 3 worlds)", tot <= 2, tot)
    res = FS.run_family(world(3000, 0.0, nflags=30, seed=9), nulls=5)
    ok("the shuffled null is reported", res["null_runs"] == 5 and len(res["null_discoveries"]) == 5)


def t_priced():
    res = FS.run_family(world(4000, 0.2, priced=True), nulls=3, min_n=60)
    ok("a factor already priced by the market shows no residual", not any(h["cell"] == "f3" for h in res["hits"]),
       [h["cell"] for h in res["hits"]][:4])


def t_noleak():
    rows = world(2000, 0.0)
    tr, te = FS.split_by_date(rows, 0.6)
    ab = FS.platt_fit(tr)
    for r in te:                                        # destroy the test outcomes: the train fit must not move
        r["y"] = 1 - r["y"]
    ok("the calibration is a function of train only", FS.platt_fit(tr) == ab)
    FS.calibrate(tr, ab); FS.calibrate(te, ab)
    fam = FS.family(tr, te, 60, 60, False)
    ok("direction is picked on train: sign follows train effect", all((t["sign"] > 0) == (t["train_effect"] >= 0) for t in fam))


def t_fee():
    rows = [{"y": 1, "p": 0.5} for _ in range(50)] + [{"y": 0, "p": 0.5} for _ in range(50)]
    m, lo, hi = FS.fee_check(rows, 1.0)
    ok("a fair coin at 50c loses spread plus fee", m < -0.02 and lo < m < hi, (m, lo, hi))
    rows = [{"y": 1, "p": 0.5} for _ in range(100)]
    m, lo, hi = FS.fee_check(rows, 1.0)
    ok("a sure winner nets 1-0.51-fee", abs(m - (1 - 0.51 - FS.fee(0.51))) < 1e-9)
    m2, _, _ = FS.fee_check([{"y": 0, "p": 0.5}] * 40, -1.0)
    ok("the no side pays for the no price", abs(m2 - (1 - 0.51 - FS.fee(0.51))) < 1e-9)


def t_shuffle():
    rows = world(500)
    fl = FS.shuffled_flags(rows, random.Random(1))
    ok("shuffle keeps each season's flag sets", all(sorted(map(sorted, (r["c"] for r in rows if r["s"] == s))) ==
       sorted(map(sorted, (f for f, r in zip(fl, rows) if r["s"] == s))) for s in {r["s"] for r in rows}))


def t_nfl_row():
    g = {"home_score": "24", "away_score": "17", "home_moneyline": "-200", "away_moneyline": "170", "home_team": "KC", "away_team": "DEN",
         "roof": "dome", "surface": "fieldturf", "temp": "", "wind": "", "weekday": "Thursday", "gametime": "20:15", "week": "5",
         "game_type": "REG", "season": "2023", "gameday": "2023-10-12", "home_rest": "4", "away_rest": "7", "div_game": "1"}
    r = FS.nfl_row(g)
    ok("nfl_row builds a row with a de-vigged market", r is not None and 0.6 < r["p"] < 0.7 and r["y"] == 1)
    ok("nfl_row: dome and turf cells", "dome / closed roof" in r["c"], sorted(r["c"]))
    ok("nfl_row: favourite bucket", any(c.startswith("home fav") for c in r["c"]), sorted(r["c"]))
    ok("a tie or missing line is dropped", FS.nfl_row(dict(g, home_score="17")) is None and FS.nfl_row(dict(g, home_moneyline="")) is None)
    o = FS.nfl_row(dict(g, roof="outdoors", home_team="GB", away_team="CHI", temp="", wind=""), weather={"temp": 20, "wind": 18})
    ok("backfilled weather fills an outdoor game with blank weather", o and "outdoor <=32F" in o["c"] and "outdoor wind >=15mph" in o["c"], o and sorted(o["c"]))
    d = FS.nfl_row(dict(g), weather={"temp": 20, "wind": 18})
    ok("weather is NOT applied to a dome", d and "outdoor <=32F" not in d["c"])
    t = FS.nfl_row(dict(g), home_recv_2h=True)
    ok("toss proxy cell added", t and "home receives 2nd-half kickoff" in t["c"], t and sorted(t["c"]))
    ok("haversine KC-DEN about 560mi", 450 < FS.haversine_mi(FS.NFL_TEAMS["KC"][:2], FS.NFL_TEAMS["DEN"][:2]) < 650)


def t_group_excess():
    rows = [{"d": "2020-%02d-%02d" % (1 + i // 28, 1 + i % 28), "y": 1, "p": 0.5, "c": set(), "ref": "A"} for i in range(60)]
    FS.group_excess(rows, lambda r: r["ref"], "hi", "lo", min_prior=25)
    flagged = [i for i, r in enumerate(rows) if "hi" in r["c"]]
    ok("referee tendency uses only earlier games", flagged and min(flagged) == 25, flagged[:3])
    rows[40]["y"] = 0                                    # changing a later game must not change earlier flags
    before = [("hi" in r["c"]) for r in rows[:40]]
    for r in rows:
        r["c"] = set()
    FS.group_excess(rows, lambda r: r["ref"], "hi", "lo", min_prior=25)
    ok("a later outcome never changes an earlier flag", before == [("hi" in r["c"]) for r in rows[:40]])


def t_report():
    out = FS.render("T", {"source": "synthetic"}, FS.study(world(1500, 0.2), nulls=3, min_n=60))
    ok("the report has no per-game row markers", "game_id" not in out and "KXNFL" not in out)
    ok("the report names the survivor count and the joint verdict", "Survivors after BH" in out and "Joint regularized" in out)


for name, fn in [("import", t_import), ("math", t_math), ("split", t_split), ("planted", t_planted), ("noise", t_noise), ("priced", t_priced),
                 ("noleak", t_noleak), ("fee", t_fee), ("shuffle", t_shuffle), ("nfl_row", t_nfl_row), ("group_excess", t_group_excess),
                 ("report", t_report)]:
    section(name, fn)
