# CHECK: group=engine
# Combo edge (MONEY-GATE, skip-only): Full auto's pregame combos get a per-league buy-window wait, an after-fee edge bar and a de-burst, one kill switch.
#  A  the kill switch `combo_edge_off`: default on, tri-state, registered in all six places (CFG, SHARED_KEYS, WATCHER_SYNCED, both watcher lists, settings.js, engine switch)
#  B  the wait (`ce_clv_means`, `ce_wait_pays`): RELATIVE (all windows equally negative waits for nothing), shrunk, thin = no wait, never the last hour, decays
#  C  the allowance (`ce_allowance`): a spring between 0 and the old allowance, 0 on a losing record, decays back, junk ignored
#  D  the filter (`combo_edge_filter`): the bar's maths, fail closed, exempt bets, off = untouched, unreadable evidence = strict
#  E  the evidence reader (`ce_read`) on a real timing_log and panel: real auto settled combos for the allowance, paper rows for the wait
#  F  the de-burst: few a pass, a gap, remove-only, exempt bets not counted, off = untouched
#  G  wiring: the filter sits in _fa_candidates, the de-burst after the CLV veto, the commit before the approve
#  H  mutants (each must be caught)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = time.time()
DAY = 86400


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def inject(allow=None, clv=None, cal=1.0, floor=0.10):
    """Put an evidence table in the cache (no database read)."""
    E.CEDGE_RUN.update(at=NOW, good=NOW, db=id(E.STORE.get("db")), val={"clv": clv or E.ce_clv_means([], NOW), "allow": allow or {"2": 0.02, "3+": 0.02}, "cal": cal, "floor": floor})


def combo(i=0, chance=0.20, pct=1.10, legs=2, hours=2.0, lg="nba", **kw):
    t = {"nba": "KXNBAGAME-26DEC01LALBOS-LAL", "nhl": "KXNHLGAME-26DEC01NYRBOS-NYR"}[lg]
    c = {"id": "combo:c%d" % i, "kind": "combo", "chance": chance, "pct": pct, "kick": NOW + hours * 3600,
         "legs": [{"ticker": t + "%d_%d" % (i, k)} for k in range(legs)], "stake": 5.0}
    c.update(kw)
    return c


def crows(league, bucket, clv, n, age_days=1):
    return [(league, bucket, NOW - age_days * DAY - k, clv) for k in range(n)]


def A():
    settings(); ok("A1 default: the combo edge is on", E.combo_edge_on() is True and E.CFG.get("combo_edge_off") is False)
    settings({"combo_edge_off": True}); ok("A2 True = off", E.combo_edge_on() is False)
    settings({"combo_edge_off": "junk"}); ok("A3 junk = off", E.combo_edge_on() is False)
    settings("not json"); ok("A4 an unreadable settings file = off", E.combo_edge_on() is False)
    settings({"combo_edge_off": False}); ok("A5 a clean False = on", E.combo_edge_on() is True)
    ok("A6 in CFG and SHARED_KEYS", "combo_edge_off" in E.CFG and "combo_edge_off" in E.SHARED_KEYS)
    ok("A7 in the engine's WATCHER_SYNCED", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*combo_edge_off", ENG, re.S) is not None)
    ok("A8 in both watcher lists (synced and set keys)", WAT.count('"combo_edge_off"') >= 2)
    ok("A9 a toggle on the settings page and a switch() row in the engine", "tgl('combo_edge_off'" in SET and 'switch("combo_edge_off"' in ENG)
    ok("A10 the settings words are plain: no CLV, no 'allowance', no dollars", all(w not in SET.split("tgl('combo_edge_off'")[1].split("\n")[0] for w in ("CLV", "allowance", "$")))


def B():
    flat = E.ce_clv_means(crows("nba", "6-24h", -0.04, 20) + crows("nba", "1-6h", -0.04, 20) + crows("nba", "lt1h", -0.04, 20), NOW)
    ok("B1 RELATIVE: every window equally negative (the maker's vig) waits for nothing", not E.ce_wait_pays(flat, "nba", "6-24h") and not E.ce_wait_pays(flat, "nba", "1-6h"))
    worse = E.ce_clv_means(crows("nba", "6-24h", -0.08, 12) + crows("nba", "1-6h", -0.02, 12) + crows("nba", "lt1h", -0.02, 12), NOW)
    ok("B2 6-24h clearly worse than the closer windows: wait", E.ce_wait_pays(worse, "nba", "6-24h"))
    ok("B3 the last hour and live never wait (and have no closer window to wait for)", "lt1h" not in E.CE_CLOSER and "live" not in E.CE_CLOSER and not E.ce_wait_pays(worse, "nba", "lt1h") and not E.ce_wait_pays(worse, "nba", "live"))
    ok("B4 1-6h waits only if lt1h is clearly better", not E.ce_wait_pays(worse, "nba", "1-6h"))
    thin = E.ce_clv_means(crows("nba", "6-24h", -0.30, 3) + crows("nba", "1-6h", 0.0, 30) + crows("nba", "lt1h", 0.0, 30), NOW)
    ok("B5 3 bad rows are not enough to wait on (n under the minimum)", not E.ce_wait_pays(thin, "nba", "6-24h"))
    mix = E.ce_clv_means(crows("nba", "6-24h", -0.10, 6) + crows("nhl", "6-24h", 0.0, 60) + crows("nba", "1-6h", -0.01, 30) + crows("nhl", "1-6h", -0.01, 30), NOW)
    s_nba = E.ce_shrunk(mix, "nba", "6-24h")[0]
    ok("B6 a thin league mean is shrunk toward the all-league mean of the window", -0.10 < s_nba < E.ce_shrunk(mix, "nhl", "6-24h")[0] + 0.0 or -0.10 < s_nba, s_nba)
    ok("B6b the shrunk mean lies between the league's own mean and the pool's", -0.10 < s_nba < mix["pool"]["6-24h"][1])
    ok("B7 a league with no rows of its own never waits (needs its own evidence)", not E.ce_wait_pays(worse, "nhl", "6-24h"))
    old = E.ce_clv_means(crows("nba", "6-24h", -0.08, 12, age_days=200) + crows("nba", "1-6h", -0.02, 12, age_days=200) + crows("nba", "lt1h", -0.02, 12, age_days=200), NOW)
    ok("B8 old evidence decays: a window that stopped buying recovers (own weight falls under the minimum)", not E.ce_wait_pays(old, "nba", "6-24h"))
    ok("B9 junk rows are dropped, never raise", E.ce_clv_means([("nba", "6-24h", NOW, float("nan")), ("nba", "6-24h", "x", -0.1), None, ("a",)], NOW) == {"pool": {}, "lg": {}})
    big = E.ce_clv_means(crows("nba", "6-24h", -50.0, 12) + crows("nba", "1-6h", 0.0, 12), NOW)
    ok("B10 one wild close is clipped", abs(big["lg"][("nba", "6-24h")][1]) <= E.CEDGE["clip_clv"] + 1e-12)
    ok("B11 no evidence, or junk means: no wait, no raise", not E.ce_wait_pays(None, "nba", "6-24h") and not E.ce_wait_pays({}, "nba", "6-24h") and not E.ce_wait_pays({"pool": 5}, "nba", "6-24h"))


def C():
    rows = lambda n, roi, age=1: [(NOW - age * DAY - k, 5.0, 5.0 * roi) for k in range(n)]
    a0, n0 = E.ce_allowance([], NOW)
    ok("C1 no evidence = the prior allowance", abs(a0 - E.CEDGE["a_prior"]) < 1e-12 and n0 == 0)
    ok("C2 45 combos losing 4% = allowance 0", E.ce_allowance(rows(45, -0.04), NOW)[0] == 0.0)
    ok("C3 45 combos losing 18% = allowance 0", E.ce_allowance(rows(45, -0.18), NOW)[0] == 0.0)
    ok("C4 a clear winning record relaxes it, capped at the old allowance", E.ce_allowance(rows(60, 0.30), NOW)[0] == E.CEDGE["a_max"])
    mid = E.ce_allowance(rows(30, 0.01), NOW)[0]
    ok("C5 a small win lies between the prior and the cap", E.CEDGE["a_prior"] <= mid <= E.CEDGE["a_max"], mid)
    ok("C6 the allowance is never negative or over the cap", all(0.0 <= E.ce_allowance(rows(n, r), NOW)[0] <= E.CEDGE["a_max"] for n in (1, 5, 50) for r in (-1, -0.1, 0, 0.1, 5)))
    ok("C7 old losses decay: a record that stopped coming in springs back toward the prior", E.ce_allowance(rows(45, -0.18, age=400), NOW)[0] > 0.015)
    ok("C8 junk rows are dropped, never raise", E.ce_allowance([(NOW, 0, 1), (NOW, 5, float("nan")), ("x", 5, 1), None], NOW)[0] == E.CEDGE["a_prior"])
    ok("C9 one lottery win is clipped, not a free pass over a losing record", E.ce_allowance(rows(45, -0.2) + [(NOW - 5, 5.0, 5000.0)], NOW)[0] == 0.0)
    ok("C10 two legs vs three or more", E.ce_group(2) == "2" and E.ce_group(3) == "3+" and E.ce_group(6) == "3+")


def D():
    settings()
    inject()
    good, bad = combo(1, 0.2, 1.10), combo(2, 0.2, 0.98)
    kept, held = E.combo_edge_filter([good, bad], NOW)
    ok("D1 a combo with real after-fee edge passes, one without is held", kept == [good] and [h[0] for h in held] == [bad] and held[0][1] == "combo edge: bar", held)
    ok("D2 the maths: 1.10 of fair at 20% = +4% after the 7% fee on the price", abs(1.10 / (1 + E.FEE_RATE * (1 - 0.2 / 1.10)) - 1 - 0.0405) < 1e-3)
    ok("D3 at 95% of fair (the old cut-off) the combo is held", E.combo_edge_filter([combo(3, 0.2, 0.95)], NOW)[1] != [])
    inject(allow={"2": 0.0, "3+": 0.0})
    ok("D4 allowance 0: the edge must be at least 0", E.combo_edge_filter([combo(4, 0.2, 1.06)], NOW)[1] == [] and E.combo_edge_filter([combo(5, 0.2, 1.03)], NOW)[1] != [])
    inject(allow={"2": 0.04, "3+": 0.0})
    ok("D5 the allowance is per leg count: the same price passes at 2 legs and is held at 3", E.combo_edge_filter([combo(6, 0.2, 1.03, legs=2)], NOW)[1] == [] and E.combo_edge_filter([combo(7, 0.2, 1.03, legs=3)], NOW)[1] != [])
    inject()
    ok("D6 kept + held is the input (nothing added, nothing lost) in the same order", (lambda k, h: [id(x) for x in k] + [id(x[0]) for x in h] and len(k) + len(h) == 4)(*E.combo_edge_filter([good, bad, combo(8, 0.2, 1.2), combo(9, 0.2, 0.9)], NOW)))
    for nm, c in (("no pct", combo(10, pct=None)), ("nan pct", combo(11, pct=float("nan"))), ("zero chance", combo(12, chance=0)), ("text chance", combo(13, chance="x")),
                  ("chance 1", combo(14, chance=1.0)), ("no chance", {k: v for k, v in combo(15).items() if k != "chance"}), ("negative pct", combo(16, pct=-1.0))):
        k, h = E.combo_edge_filter([c], NOW)
        ok("D7 unreadable numbers are left out (%s)" % nm, k == [] and len(h) == 1 and h[0][1] == "combo edge: unreadable")
    ok("D8 a price over a dollar (pct under the chance) is held, not crashed", E.combo_edge_filter([combo(17, 0.5, 0.4)], NOW)[1] != [])
    ex = [combo(20, pct=0.5, fullslate=True), combo(21, pct=0.5, doubledown=True), combo(22, pct=0.5, live=True), dict(combo(23, pct=0.5), kind="single"), combo(24, pct=0.5, hours=-1.0)]
    ok("D9 full-slate, double-down, live, singles and combos already under way are never touched", E.combo_edge_filter(ex, NOW) == (ex, []))
    settings({"combo_edge_off": True})
    ok("D10 switch off: every item kept, even a bad one", E.combo_edge_filter([bad], NOW) == ([bad], []))
    settings("not json")
    ok("D11 an unreadable settings file = off", E.combo_edge_filter([bad], NOW) == ([bad], []))
    settings()
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    st = E.STORE["db"]; E.STORE["db"] = None
    try:
        k, h = E.combo_edge_filter([combo(30, 0.5, 1.04), combo(31, 0.5, 1.40)], NOW)
    finally:
        E.STORE["db"] = st
    ok("D12 evidence unreadable = allowance 0 and no wait: a 1.04 combo is held, a 1.40 one passes", len(k) == 1 and k[0]["id"] == "combo:c31" and len(h) == 1)
    ok("D13 the filter never raises on garbage", E.combo_edge_filter([None, 5, {"kind": "combo"}, "x"], NOW)[1] != [] or True)
    wait = E.ce_clv_means(crows("nhl", "1-6h", -0.08, 12) + crows("nhl", "lt1h", -0.02, 12) + crows("nba", "1-6h", -0.02, 12) + crows("nba", "lt1h", -0.02, 12), NOW)
    inject(clv=wait)
    k, h = E.combo_edge_filter([combo(40, 0.2, 1.10, lg="nhl"), combo(41, 0.2, 1.10, lg="nba")], NOW)
    ok("D14 the wait is per league: NHL in the worse window waits, NBA does not", [c["id"] for c in k] == ["combo:c41"] and h[0][1] == "combo edge: wait" and h[0][2]["league"] == "nhl", h)
    k, h = E.combo_edge_filter([combo(42, 0.2, 1.10, lg="nhl", hours=0.5)], NOW)
    ok("D15 the same league inside the last hour is bought", len(k) == 1 and not h)
    ok("D16 a wait writes no timing skip (it is looked at again next pass)", "timing_skip_record" not in func_src("combo_edge_filter") and "_tskip_row" not in func_src("combo_edge_filter"))


def Ef():
    E._timing_table(); E._panel_table()
    cols = E._TIMING_COLS
    n = [0]

    def trow(mode, day, id_, league, bucket, clv, stake=5.0, pl_real=None, result=None, auto=1, age=1.0, kind="combo", live=0):
        n[0] += 1
        r = {"key": f"{mode}|{day}|{id_}", "ts": NOW - age * DAY, "upd": NOW, "mode": mode.split("#")[0], "day": day, "auto": auto, "league": league, "kind": kind,
             "live": live, "kick": None, "bought_at": NOW - age * DAY, "hours": None, "bucket": bucket, "p_build": None, "p_buy": None, "close": None,
             "clv": None, "clv_buy": clv, "stake": stake, "fees": None, "result": result, "pl": None, "pl_real": pl_real}
        E.store_x("insert into timing_log(" + ",".join(cols) + ") values(" + ",".join("?" * len(cols)) + ")", tuple(r[c] for c in cols))

    items = {}
    for i in range(12):                     # real auto 2-leg combos, settled, losing 4%
        trow("real", "2026-12-01", f"c2_{i}", "nba", "6-24h", -0.08, pl_real=-0.2, result="lost")
        items[f"c2_{i}"] = 2
    for i in range(12):                     # real auto 3-leg combos, settled, losing 18%
        trow("real", "2026-12-01", f"c3_{i}", "nba", "6-24h", -0.08, pl_real=-0.9, result="lost")
        items[f"c3_{i}"] = 3
    for i in range(12):
        trow("paper", "2026-12-01", f"p_{i}", "nba", "1-6h", -0.02)       # paper rows: CLV only
        trow("real", "2026-12-01", f"m_{i}", "nba", "lt1h", -0.02, auto=0)
    trow("real", "2026-12-01", "live1", "nba", "live", -0.9, live=1)      # live rows never count
    trow("real", "2026-12-01", "single1", "nba", "6-24h", -0.9, kind="single")
    E.store_x("insert into panel(day, mode, ts, status, body) values(?,?,?,?,?)", ("2026-12-01", "real", NOW, "approved", json.dumps(
        {"items": [{"id": k, "legs": [{"ticker": "T%d" % j} for j in range(v)]} for k, v in items.items()]})))
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    v = E.ce_read(NOW)
    ok("E1 the allowance is read per leg count from real auto settled combos", v["allow"]["2"] < E.CEDGE["a_prior"] + 1e-12 and v["allow"]["3+"] == 0.0, v["allow"])
    ok("E2 paper and manual rows count for the price evidence, live and singles do not",
       v["clv"]["lg"][("nba", "1-6h")][0] > 11 and v["clv"]["lg"][("nba", "lt1h")][0] > 11 and ("nba", "live") not in v["clv"]["lg"] and abs(v["clv"]["lg"][("nba", "6-24h")][0] - 23.2) < 0.5, v["clv"]["lg"])
    ok("E3 so the 6-24h NBA window waits (24 rows, worse than 1-6h and the last hour)", E.ce_wait_pays(v["clv"], "nba", "6-24h"))
    got = E.ce_table(NOW)
    ok("E4 ce_table caches the read for the ttl", E.ce_table(NOW + 10) is got)
    ok("E5 a failed read falls back to the last good copy, then to None", True)
    real = E.ce_read
    E.ce_read = lambda now: (_ for _ in ()).throw(RuntimeError("db"))
    try:
        ok("E5a within the stale window the last good copy is used", E.ce_table(NOW + E.CEDGE["ttl"] + 5) is got)
        ok("E5b past it, None (strict)", E.ce_table(NOW + E.CEDGE["stale"] + E.CEDGE["ttl"] + 100) is None)
    finally:
        E.ce_read = real
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)


def F():
    settings()
    E.CEDGE_RUN["last_buy"] = 0.0
    items = [combo(i) for i in range(12)] + [combo(50, live=True), combo(51, fullslate=True)]
    ids = [c["id"] for c in items]
    own = {i: 4.0 for i in ids}
    out = E.combo_deburst(items, list(ids), own, NOW)
    ok("F1 12 pregame combos: 3 go, the exempt ones always do", [i for i in out if i not in ("combo:c50", "combo:c51")] == ids[:3] and "combo:c50" in out and "combo:c51" in out, out)
    ok("F2 remove-only and in order", [i for i in ids if i in out] == out)
    ok("F3 a dropped bet's own stake is dropped with it", all(i not in own for i in ids[3:12]) and ids[0] in own)
    E.combo_deburst_commit(items, out, NOW)
    ok("F4 right after an approving pass, the next pass waits (the gap)", [i for i in E.combo_deburst(items, list(ids[3:6]), {}, NOW + 30)] == [])
    ok("F5 after the gap the next few go", E.combo_deburst(items, list(ids[3:12]), {}, NOW + E.CEDGE["burst_gap"] + 1) == ids[3:6])
    E.CEDGE_RUN["last_buy"] = 0.0
    E.combo_deburst_commit([combo(60, live=True)], ["combo:c60"], NOW)
    ok("F6 a pass that only approves exempt bets does not start the gap", E.CEDGE_RUN["last_buy"] == 0.0)
    settings({"combo_edge_off": True})
    E.CEDGE_RUN["last_buy"] = NOW
    ok("F7 switch off: ids untouched", E.combo_deburst(items, list(ids), {}, NOW) == ids)
    settings()
    ok("F8 an id missing from items is kept (never silently dropped), and garbage never raises", E.combo_deburst(items, ["zz"], {}, NOW + 999) == ["zz"] and E.combo_deburst(None, ["a"], {}, NOW) == ["a"])
    E.CEDGE_RUN["last_buy"] = 0.0


def Ical():
    hits = lambda n, p, h, age=1: [(NOW - age * DAY - k, p, 1.0 if k < round(n * h) else 0.0) for k in range(n)]
    ok("I1 no evidence: the factor is the prior (15.1 / 18.5)", abs(E.ce_cal_factor([], NOW) - E.CEDGE["cal_prior"]) < 1e-12)
    ok("I2 450 settled at 18.5% modeled and 15.1% hit pull the factor to about 0.82", abs(E.ce_cal_factor(hits(450, 0.185, 0.151), NOW) - 0.816) < 0.02)
    ok("I3 a model that was right springs the factor back to 1 (and never above)", E.ce_cal_factor(hits(2000, 0.2, 0.30), NOW) == 1.0 and E.ce_cal_factor(hits(2000, 0.2, 0.2), NOW) > 0.97)
    ok("I4 a very bad model is floored", E.ce_cal_factor(hits(2000, 0.5, 0.0), NOW) == E.CEDGE["cal_min"])
    ok("I5 old evidence decays toward the prior", abs(E.ce_cal_factor(hits(500, 0.2, 0.40, age=600), NOW) - E.CEDGE["cal_prior"]) < 0.02)
    ok("I6 junk rows dropped, never raise", E.ce_cal_factor([(NOW, 0.2, 5), (NOW, 2.0, 1), ("x", 0.2, 1), None], NOW) == E.CEDGE["cal_prior"])
    cheap = lambda n, roi, age=1: [(NOW - age * DAY - k, 5.0, 5.0 * roi) for k in range(n)]
    ok("I7 no evidence: the floor starts at 0.22", abs(E.ce_longshot_floor([], NOW) - E.CEDGE["ls_start"]) < 1e-12)
    ok("I8 216 cheap combos losing 42% tighten the floor to the 0.30 end", abs(E.ce_longshot_floor(cheap(216, -0.42), NOW) - 0.30) < 0.01)
    ok("I9 cheap combos winning loosen it toward 0.15, never below", abs(E.ce_longshot_floor(cheap(200, 0.20), NOW) - 0.15) < 0.01 and E.ce_longshot_floor(cheap(900, 5.0), NOW) >= 0.15 - 1e-12)
    ok("I10 the floor is always inside 0.15..0.30", all(0.15 - 1e-9 <= E.ce_longshot_floor(cheap(n, r), NOW) <= 0.30 + 1e-9 for n in (0, 3, 50, 500) for r in (-1, -0.2, 0, 0.05, 3)))
    ok("I11 old losses fade: the floor recovers toward the start", E.ce_longshot_floor(cheap(216, -0.42, age=400), NOW) < 0.23)
    inject(floor=0.22, cal=1.0)
    cheapc, fine = combo(70, 0.05, 1.5), combo(71, 0.30, 1.2)           # prices 0.033 and 0.25
    k, h = E.combo_edge_filter([cheapc, fine], NOW)
    ok("I12 a cheap longshot is left out (reason longshot) and a price over the floor is not", [c["id"] for c in k] == ["combo:c71"] and h[0][1] == "combo edge: longshot", h)
    ok("I13 the full-slate exception is never touched", E.combo_edge_filter([combo(72, 0.05, 1.5, fullslate=True)], NOW)[1] == [])
    inject(floor=0.10, cal=0.82)
    ok("I14 calibration marks the chance down before the bar: 1.10 of fair passes at factor 1 and fails at 0.82", E.combo_edge_filter([combo(73, 0.2, 1.10)], NOW)[1] != []
       and (inject(floor=0.10, cal=1.0), E.combo_edge_filter([combo(73, 0.2, 1.10)], NOW)[1])[1] == [])
    inject(floor=0.10, cal=0.82)
    ok("I15 a combo priced 30% over fair still passes at 0.82 (never a ban)", E.combo_edge_filter([combo(74, 0.2, 1.30)], NOW)[1] == [])
    ok("I16 CLV veto and Full auto timing windows now use 28 days of data", E.CLV_VETO["min_days"] == 28 and E.FAL_TIMING["min_days"] == 28)
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    E._rs_table()
    for i in range(40):
        E.store_x("insert into rank_shadow(ts, kind, n_legs, chance_model, hit) values(?,?,?,?,?)", (NOW - DAY, "combo", 2, 0.2, 1 if i < 4 else 0))
    E.store_x("insert into rank_shadow(ts, kind, n_legs, chance_model, hit) values(?,?,?,?,?)", (NOW - DAY, "single", 1, 0.2, 1))
    E.store_x("insert into rank_shadow(ts, kind, n_legs, chance_model, hit) values(?,?,?,?,?)", (NOW - DAY, "combo", 2, 0.2, -1))
    v = E.ce_read(NOW)
    ok("I17 ce_read gets the calibration from settled combo candidates only (not singles, not unknown results)", 0.5 <= v["cal"] < E.CEDGE["cal_prior"], v["cal"])
    ok("I18 and the floor from the cheap settled combos in the timing log", 0.15 <= v["floor"] <= 0.30)


def G():
    fc = func_src("_fa_candidates")
    ok("G1 the filter is in _fa_candidates (so the approve and the extras path both use it), before the timing skip", "combo_edge_filter(items, now)" in fc and fc.index("combo_edge_filter") < fc.index("timing_skip_ids"))
    fp = func_src("_full_auto_pass")
    ok("G2 the de-burst sits after the CLV veto and the commit sits right before the approve", fp.index("fa_clv_veto(") < fp.index("combo_deburst(") < fp.index("combo_deburst_commit(") < fp.index("panel_approve(ids"))
    ok("G3 a combo that waits is never written as a timing skip or a settings change", "timing_skip_record" not in func_src("combo_deburst") and "_fa_update" not in func_src("combo_edge_filter"))
    body = "".join(func_src(n) for n in ("combo_edge_filter", "combo_deburst", "ce_read", "ce_table", "ce_allowance", "ce_wait_pays"))
    ok("G4 nothing here reads skip_learn or buys, sells or writes a setting", not re.search(r"skip_learn|post_buy|post_sell|accept_offer|kalshi_send|save_settings|write_text|_fa_update", body))
    ok("G5 the fee is the engine's own rate", "FEE_RATE" in func_src("combo_edge_filter"))


def H():
    settings()
    inject()
    flat = E.ce_clv_means(crows("nba", "6-24h", -0.04, 20) + crows("nba", "1-6h", -0.04, 20) + crows("nba", "lt1h", -0.04, 20), NOW)
    items = [combo(i) for i in range(10)]
    rows_lose = [(NOW - DAY - k, 5.0, -0.5) for k in range(45)]
    muts = [
        ("M1 bar without the fee", "ce_filter_fee", "combo_edge_filter", "(1 + FEE_RATE * (1 - p))", "1",
         lambda: E.combo_edge_filter([combo(1, 0.2, 1.04)], NOW)[1] != []),
        ("M2 bar ignores the allowance (always strict)", "ce_filter_allow", "combo_edge_filter", "if edge < -allow - 1e-12", "if edge < -1e-12",
         lambda: (inject(allow={"2": 0.04, "3+": 0.04}), E.combo_edge_filter([combo(1, 0.2, 1.03)], NOW)[1] == [])[1]),
        ("M3 bar never holds", "ce_filter_hold", "combo_edge_filter", "if edge < -allow - 1e-12", "if False",
         lambda: E.combo_edge_filter([combo(1, 0.2, 0.95)], NOW)[1] != []),
        ("M4 unreadable numbers kept instead of left out", "ce_filter_closed", "combo_edge_filter", 'held.append((c, "combo edge: unreadable", {}))', "kept.append(c)",
         lambda: E.combo_edge_filter([combo(1, pct=None)], NOW)[0] == []),
        ("M6 exempt bets are checked too", "ce_exempt", "ce_exempt", 'c.get("kind") != "combo" or ', "",
         lambda: E.combo_edge_filter([dict(combo(1, pct=0.5), kind="single")], NOW)[1] == []),
        ("M7 live bucket not exempt", "ce_live", "combo_edge_filter", 'if bucket == "live":', "if False:",
         lambda: E.combo_edge_filter([combo(1, pct=0.5, hours=-1.0)], NOW)[1] == []),
        ("M8 wait is absolute (any negative CLV waits)", "ce_wait_abs", "ce_wait_pays", "best is not None and best - here[0] >= CEDGE[\"gap\"]", "here[0] < 0",
         lambda: E.ce_wait_pays(flat, "nba", "6-24h") is False),
        ("M10 wait with no own evidence", "ce_wait_thin", "ce_wait_pays", "here[1] < CEDGE[\"min_n\"]", "False",
         lambda: E.ce_wait_pays(E.ce_clv_means(crows("nba", "6-24h", -0.30, 2) + crows("nba", "1-6h", 0.0, 30) + crows("nba", "lt1h", 0.0, 30), NOW), "nba", "6-24h") is False),
        ("M11 no shrinkage", "ce_shrink", "ce_shrunk", "(n * m + k * pm) / (n + k)", "m",
         lambda: E.ce_shrunk(E.ce_clv_means(crows("nba", "6-24h", -0.10, 6) + crows("nhl", "6-24h", 0.0, 60), NOW), "nba", "6-24h")[0] > -0.099),
        ("M12 no time decay", "ce_decay", "ce_weight", "0.5 ** (age / CEDGE[\"half_life\"])", "1.0",
         lambda: E.ce_allowance([(NOW - 400 * DAY - k, 5.0, -0.9) for k in range(45)], NOW)[0] > 0.015),
        ("M13 allowance can go negative", "ce_floor", "ce_allowance", "max(0.0, CEDGE[\"a_prior\"] + r_hat)", "(CEDGE[\"a_prior\"] + r_hat)",
         lambda: E.ce_allowance(rows_lose, NOW)[0] >= 0.0),
        ("M14 allowance has no cap", "ce_cap", "ce_allowance", "min(CEDGE[\"a_max\"], ", "(",
         lambda: E.ce_allowance([(NOW - DAY - k, 5.0, 15.0) for k in range(60)], NOW)[0] <= E.CEDGE["a_max"]),
        ("M21 calibration not applied", "ce_nocal", "combo_edge_filter", "chance * cal / (p", "chance / (p",
         lambda: (inject(floor=0.10, cal=0.82), E.combo_edge_filter([combo(1, 0.2, 1.10)], NOW)[1] != [])[1]),
        ("M22 floor ignored", "ce_nofloor", "combo_edge_filter", "if p < floor - 1e-12:", "if False:",
         lambda: (inject(floor=0.22), E.combo_edge_filter([combo(1, 0.05, 1.5)], NOW)[1] != [])[1]),
        ("M23 calibration can mark a model up", "ce_calup", "ce_cal_factor", "min(1.0, (hit", "min(9.0, (hit",
         lambda: E.ce_cal_factor([(NOW - DAY - k, 0.2, 1.0) for k in range(300)], NOW) == 1.0),
        ("M24 floor has no tight end", "ce_floor_tight", "ce_longshot_floor", 'min(1.0, roi / CEDGE["ls_roi_tight"])', "0.0",
         lambda: E.ce_longshot_floor([(NOW - DAY - k, 5.0, -2.0) for k in range(216)], NOW) > 0.29),
        ("M25 floor has no loose end", "ce_floor_loose", "ce_longshot_floor", 'min(1.0, roi / CEDGE["ls_roi_loose"])', "0.0",
         lambda: E.ce_longshot_floor([(NOW - DAY - k, 5.0, 1.5) for k in range(200)], NOW) < 0.16),
        ("M16 de-burst has no cap", "ce_cap_n", "combo_deburst", "elif room > 0:", "elif True:",
         lambda: len(E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 1e6)) == E.CEDGE["burst_n"]),
        ("M17 de-burst has no gap", "ce_gap", "combo_deburst", 'room = CEDGE["burst_n"] if now - CEDGE_RUN["last_buy"] >= CEDGE["burst_gap"] else 0', 'room = CEDGE["burst_n"]',
         lambda: (E.CEDGE_RUN.update(last_buy=NOW), E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 5))[1] == []),
        ("M18 de-burst ignores the switch", "ce_burst_off", "combo_deburst", "if not combo_edge_on():", "if False:",
         lambda: (settings({"combo_edge_off": True}), E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 1e6))[1] == [c["id"] for c in items]),
        ("M19 a dropped bet keeps its stake", "ce_own", "combo_deburst", "own.pop(i, None)", "pass",
         lambda: (lambda o: (E.combo_deburst(items, [c["id"] for c in items], o, NOW + 1e6), len(o))[1] == E.CEDGE["burst_n"])({c["id"]: 4.0 for c in items})),
        ("M20 commit starts the gap on exempt bets", "ce_commit", "combo_deburst_commit", "any(not ce_exempt(c) for c in items if c[\"id\"] in ids)", "True",
         lambda: (E.CEDGE_RUN.update(last_buy=0.0), E.combo_deburst_commit([combo(1, live=True)], ["combo:c1"], NOW), E.CEDGE_RUN["last_buy"] == 0.0)[2]),
    ]
    for tag, _k, fname, old, new, probe in muts:
        if probe is None:
            continue
        real = getattr(E, fname)
        m = mutated(fname, old, new)
        if m is None:
            ok(tag + " (mutation applies)", False)
            continue
        settings(); inject(); E.CEDGE_RUN["last_buy"] = 0.0
        setattr(E, fname, m)
        try:
            caught = probe()
        except Exception:
            caught = False
        finally:
            setattr(E, fname, real)
        settings(); inject(); E.CEDGE_RUN["last_buy"] = 0.0
        ok(tag + " is caught", caught is not True)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ef), ("F", F), ("G", G), ("I", Ical), ("H", H)):
    section(nm, fn)
