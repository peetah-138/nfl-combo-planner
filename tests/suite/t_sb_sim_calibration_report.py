# CHECK: group=engine
# tools/sb_sim_calibration_report.py (read-only Smart Buy simulator calibration report, issue #137 stage 1) on canned price paths: the pre-game
# drift, the share of the gap closed, the in-play gap widening and the jump size come out at known values; a league with too little data says
# COLLECTING and borrows from the pool; missing data is named; the file opens read-only; the output has no dollar sign; the copied constants equal the
# engine's; the engine does not read the tool. Each rule has a mutant that must be caught.
import os, re, json, math, sqlite3, tempfile, statistics, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
TOOL = os.path.join(REPO, "tools", "sb_sim_calibration_report.py")
spec = importlib.util.spec_from_file_location("R", TOOL)
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
near = lambda a, b, t=1e-6: a is not None and abs(a - b) < t
cdf = statistics.NormalDist().cdf
KICK = 1_000_000.0
H = 3600.0


def row(ts, z=None, mid=None, half=0.01, score=None, ticker="T1"):
    m = cdf(z) if mid is None else mid
    return {"ts": ts, "ticker": ticker, "bid": m - half, "ask": m + half, "mid": m, "score": score}


def build(lead_h=10, league="nfl"):
    pre = [row(KICK - h * H, z=0.5 * (10 - h) / 9) for h in range(10, 0, -1)]            # z climbs 0 -> 0.5 in nine hourly steps
    live = [row(KICK + 600 * i, mid=0.5, half=0.015, score=s) for i, s in enumerate(["0-0 Q1", "7-0 Q1", "7-7 Q2", "14-7 Q3"])]
    live.append(row(KICK + 5000, mid=0.99, half=0.005, score="21-7 Final"))
    sh = {"ts": KICK - lead_h * H, "league": league, "tickers": json.dumps(["T1"]), "kick": KICK, "price": 0.5, "fair": cdf(1.0)}
    return {"paths": {"T1": pre + live}, "shadow": [sh], "have_frac": True}


D = build()
pv = R.pre_vol_samples(D)["nfl"]
ok("pre-game drift: 9 hourly steps of 0.0556 probit = 0.272 per sqrt day", pv[2] == 9 and near(R._vol(pv), (0.5 / 9) / math.sqrt(1 / 24), 1e-6))
pc = R.pre_close_samples(D)["nfl"]
ok("close share: the line moved 0.5 of a 1.0 gap to fair", pc[2] == 1 and near(R._close(pc), 0.5, 1e-6))
ok("a first check under 3 hours before the start is not used", R.pre_close_samples(build(lead_h=2)) == {})
lw = R.live_widen_samples(D)["nfl"]
ok("live widening: in-play gap 0.03 over pre-game gap 0.02 = 1.5", lw[2] == 1 and near(R._widen(lw), 1.5, 1e-6))
js = R.jump_samples(D)["nfl"]
ok("jumps: three changes of 7 points, one final margin of 14", js["jumps"] == [7, 7, 7] and js["finals"] == [14])
big = {"jumps": [7] * 30, "finals": [13.5, -13.5] * 4}
ok("jump size = mean jump over the spread of final margins (7 / 13.5)", near(R._unit(big), 7 / 13.5) and R._unit(js) is None)
ok("borrowing: shrunk toward the pool; nothing of its own = the pool; no pool = its own",
   near(R.borrow(0.2, 10, 0.4), 1 / 3) and R.borrow(None, 0, 0.4) == 0.4 and R.borrow(0.2, 10, None) == 0.2 and R.borrow(None, 0, None) is None)
rows, pooled = R.metric_rows({"nfl": pv, "nba": [0.01, 1.0, 1]}, R._vol, 2, 20)
st = {r[0]: r for r in rows}
ok("a league under the floor is COLLECTING and shows a borrowed value", st["nfl"][3] == "COLLECTING" and st["nba"][3] == "COLLECTING" and st["nba"][4] is not None and st["nba"][4] != st["nba"][1])
rows, pooled = R.metric_rows({"nfl": [1.0, 1.0, 50]}, R._vol, 2, 40)
ok("a league at the floor is ok and shows its own number", rows[0][3] == "ok" and rows[0][4] == rows[0][1] and pooled[2] == "ok")
out = R.render(D)
ok("render ends with the RESULT line, names the constants, no dollar sign", out.splitlines()[-1].startswith("RESULT sb_sim_calibration") and "SB_PRE_VOL" in out and "$" not in out)
empty = {"paths": {}, "shadow": [], "have_frac": False}
oe = R.render(empty)
ok("empty data does not raise and lists what is missing", "Data missing:" in oe and "no price_path rows" in oe and "no exit_shadow" in oe and "RESULT sb_sim_calibration" in oe)

d = tempfile.mkdtemp(); p = os.path.join(d, "h.db"); now = KICK + 86400
con = sqlite3.connect(p)
con.execute("create table price_path(ts real, ticker text, bid real, ask real, mid real, depth real, score text, frac real)")
con.execute("create table exit_shadow(ts real, cand text, source text, league text, kind text, tickers text, kick real, price real, fair real)")
for r in D["paths"]["T1"]:
    con.execute("insert into price_path(ts, ticker, bid, ask, mid, score) values(?,?,?,?,?,?)", (r["ts"], r["ticker"], r["bid"], r["ask"], r["mid"], r["score"]))
s = D["shadow"][0]
con.execute("insert into exit_shadow values(?,?,?,?,?,?,?,?,?)", (s["ts"], "c1", "panel", "nfl", "single", s["tickers"], s["kick"], s["price"], s["fair"]))
con.commit(); con.close()
ro = R.connect(p)
L = R.load(ro, 30, now)
ok("load reads paths and the first check of each candidate", len(L["paths"]["T1"]) == 15 and len(L["shadow"]) == 1 and L["have_frac"])
ok("the report from the file matches the canned data", near(R._close(R.pre_close_samples(L)["nfl"]), 0.5, 1e-6))
try:
    ro.execute("insert into price_path(ts) values(1)"); wrote = True
except sqlite3.OperationalError:
    wrote = False
ok("the connection is read-only", wrote is False)
e = sqlite3.connect(os.path.join(d, "e.db")); e.commit(); e.close()
ok("a file with neither table reads as empty", R.load(R.connect(os.path.join(d, "e.db")), 30, now)["paths"] == {})
ok("main prints and returns 0; a bad path returns 1", R.main(["--db", p, "--days", "100000"]) == 0 and R.main(["--db", os.path.join(d, "nodir", "x.db")]) == 1)

src = open(TOOL).read()
ENG = open(os.path.join(REPO, "nfl_combo_planner.py"), encoding="utf-8").read()
cur = {k: float(re.search(r"^%s = ([0-9.]+)" % k, ENG, re.M).group(1)) for k in R.CURRENT}
ok("the copied constants equal the engine's", cur == R.CURRENT)
unit = eval(re.search(r"^SB_SCORE_UNIT = (\{.*?\})", ENG, re.M).group(1), {"__builtins__": {}})
ok("the copied jump sizes equal the engine's", all(near(unit[k], R.SCORE_UNIT[k], 1e-12) for k in unit) and set(unit) == set(R.SCORE_UNIT))
ok("the engine does not read the tool", "sb_sim_calibration" not in ENG)
ok("the tool never writes or imports the engine", not re.search(r"\b(insert|update|delete|create|drop|alter)\b\s", src, re.I) and "import nfl_combo_planner" not in src and "?mode=ro" in src)


def mutant(old, new):
    assert src.count(old) == 1, old
    ns = {"__name__": "M"}
    exec(compile(src.replace(old, new), "m", "exec"), ns)
    return ns


m = mutant("return math.sqrt(a[0] / a[1]) if a and a[1] > 0 else None", "return a[0] / a[1] if a and a[1] > 0 else None")
ok("MUT drift without the square root is caught", not near(m["_vol"](pv), R._vol(pv)))
m = mutant("return (n * own + k * pool) / (n + k)", "return pool")
ok("MUT borrowing that ignores the league's own rows is caught", not near(m["borrow"](0.2, 10, 0.4), R.borrow(0.2, 10, 0.4)))
m = mutant("or kick - r[\"ts\"] < MIN_LEAD_S", "")
ok("MUT close check allowed too near the start is caught", m["pre_close_samples"](build(lead_h=2)) != {})
m = mutant("if r[\"ts\"] - last[0] < MIN_GAP_S:", "if False:")
tight = build(); tight["paths"]["T1"] = tight["paths"]["T1"][:1] + [row(KICK - 10 * H + 60, z=0.3)] + tight["paths"]["T1"][1:]
ok("MUT rows closer than an hour used for drift is caught", m["pre_vol_samples"](tight)["nfl"][2] != R.pre_vol_samples(tight)["nfl"][2])
m = mutant("if r.get(\"score\") and not _is_final(r[\"score\"]):", "if r.get(\"score\"):")
d2 = build(); d2["paths"]["T1"].append(row(KICK + 6000, mid=0.99, half=0.2, score="21-7 Final"))
ok("MUT a final row counted as in play is caught", not near(R._widen(m["live_widen_samples"](d2)["nfl"]), R._widen(R.live_widen_samples(d2)["nfl"])))
m = mutant("?mode=ro", "?mode=rw")
c2 = m["connect"](p)
try:
    c2.execute("insert into price_path(ts) values(2)"); w2 = True
except sqlite3.OperationalError:
    w2 = False
ok("MUT a writable connection is caught", w2 is True)
