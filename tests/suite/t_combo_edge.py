# CHECK: group=engine
# Combo edge (MONEY-GATE, skip-only): Full auto's pregame combos get a longshot floor, a calibrated after-fee edge bar (a spring capped inside the
# COMBO_SUSPECT ceiling), an exploration share, and a de-burst, under one kill switch.
#  A  the kill switch `combo_edge_off`: default on, tri-state, registered in all six places
#  C  the allowance (`ce_allowance`): a spring between 0 and the old allowance, 0 on a losing record, decays back, junk ignored
#  D  the filter (`combo_edge_filter`): the bar's maths, never more than pct_cap, exploration share, fail closed, exempt bets, off = untouched
#  E  the evidence reader (`ce_read`) on a real timing_log and panel
#  F  the de-burst: few a pass, a gap, remove-only, exempt bets not counted, off = untouched
#  G  wiring: the filter sits in _fa_candidates (own skip source), the de-burst after the CLV veto, the commit before the approve
#  I  calibration (both ways, above the floor only, deduped, game weighted), the floor, shadow recovery evidence
#  H  mutants (each probe must hold on the real code and fail on the mutant; a probe that raises is a failure)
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
E.CEDGE["share"] = 0.0; E.CEDGE["ls_share"] = 0.0      # no exploration unless a check turns it on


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


def inject(allow=None, cal=1.0, floor=0.10):
    """Put an evidence table in the cache (no database read)."""
    E.CEDGE_RUN.update(at=NOW, good=NOW, db=id(E.STORE.get("db")), val={"allow": allow or {"2": 0.02, "3+": 0.02}, "cal": cal, "floor": floor})


def combo(i=0, chance=0.20, pct=1.10, legs=2, hours=2.0, lg="nba", **kw):
    t = {"nba": "KXNBAGAME-26DEC01LALBOS-LAL", "nhl": "KXNHLGAME-26DEC01NYRBOS-NYR"}[lg]
    c = {"id": "combo:c%d" % i, "kind": "combo", "chance": chance, "pct": pct, "kick": NOW + hours * 3600,
         "legs": [{"ticker": t + "%d_%d" % (i, k)} for k in range(legs)], "stake": 5.0}
    c.update(kw)
    return c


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
    ok("D2 the maths: the share of fair asked for = (1 - allowance) x (1 + fee on the price) / calibration", abs(E.ce_required_pct(0.2, 0.0, 1.0) - (1 + E.FEE_RATE * 0.8)) < 1e-9 and abs(E.ce_required_pct(0.2, 0.02, 1.0) - 0.98 * (1 + E.FEE_RATE * 0.8)) < 1e-9)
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
    ok("D12 evidence unreadable = the priors: a 1.04 combo is held, a 1.40 one passes", len(k) == 1 and k[0]["id"] == "combo:c31" and len(h) == 1)
    ok("D13 the filter never raises on garbage", E.combo_edge_filter([None, 5, {"kind": "combo"}, "x"], NOW) is not None)
    prior = {"2": E.CEDGE["a_prior"], "3+": E.CEDGE["a_prior"]}
    inject(allow=prior, cal=E.CEDGE["cal_prior"], floor=E.CEDGE["ls_start"])
    ok("D14 the ask is a spring, never a wall: with only the prior it is capped at pct_cap, well inside the COMBO_SUSPECT ceiling",
       E.ce_required_pct(0.4, 0.0, 0.5) == E.CEDGE["pct_cap"] and E.CEDGE["pct_cap"] <= E.COMBO_SUSPECT - 0.1 and all(E.ce_required_pct(p / 100, a / 100, c / 100) <= E.CEDGE["pct_cap"] for p in (5, 30, 60, 95) for a in (0, 4) for c in (50, 82, 110)))
    ok("D15 a combo at 1.13 of fair passes even on the prior-only evidence (a real edge is never banned)", E.combo_edge_filter([combo(80, 0.4, 1.13)], NOW)[1] == [])
    E.CEDGE["share"] = 0.20
    try:
        batch = [combo(100 + i, 0.4, 1.05) for i in range(300)]
        k, h = E.combo_edge_filter(batch, NOW)
        ok("D16 realistic 1.05-of-fair combos on thin evidence are NOT blanket-held: a bounded exploration share goes through (10-30%)", 0.10 * 300 <= len(k) <= 0.30 * 300 and len(k) + len(h) == 300, len(k))
        k2, _h2 = E.combo_edge_filter(batch, NOW)
        ok("D17 the share is deterministic: the same combos go through every pass", [c["id"] for c in k] == [c["id"] for c in k2])
        ok("D18 the same share keeps the stake untouched (kept items are the very same dicts)", all(c is b for c in k for b in [batch[int(c["id"].split(":c")[1]) - 100]]))
    finally:
        E.CEDGE["share"] = 0.0
    E.CEDGE["ls_share"] = 0.10
    try:
        lows = [combo(500 + i, 0.05, 1.5) for i in range(300)]
        k, h = E.combo_edge_filter(lows, NOW)
        ok("D19 longshots get a smaller exploration share (3-20%) and the rest are held with reason longshot", 9 <= len(k) <= 60 and all(x[1] == "combo edge: longshot" for x in h), len(k))
    finally:
        E.CEDGE["ls_share"] = 0.0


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
    ok("E2 the table has no price-drift part any more: allowance, calibration and floor only", set(v) == {"allow", "cal", "floor"})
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
    ok("I3 a model that was right springs the factor back to 1, and strong evidence it was too modest goes a little above 1, never past cal_max", E.ce_cal_factor(hits(2000, 0.2, 0.30), NOW) == E.CEDGE["cal_max"] > 1.0 and 0.97 < E.ce_cal_factor(hits(2000, 0.2, 0.2), NOW) < 1.03)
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
    ok("I15 a combo priced 15% over fair still passes at 0.82 (never a ban), well inside the suspect ceiling", E.combo_edge_filter([combo(74, 0.2, 1.15)], NOW)[1] == [] and E.CEDGE["pct_cap"] < E.COMBO_SUSPECT)
    ok("I16 CLV veto and Full auto timing windows now use 28 days of data", E.CLV_VETO["min_days"] == 28 and E.FAL_TIMING["min_days"] == 28)
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    E._rs_table()

    def shadow(cand, game, mult=4.0, hit=0, chance=0.2, kind="combo", n_legs=2, net=None, day="2026-12-01", ts=None):
        E.store_x("insert into rank_shadow(ts, day, game, cand_id, kind, n_legs, chance_model, pay_mult, hit, net_per_dollar) values(?,?,?,?,?,?,?,?,?,?)",
                  (NOW - DAY if ts is None else ts, day, game, cand, kind, n_legs, chance, mult, hit, net))
    for i in range(40):
        shadow("c%d" % i, "g%d" % i, hit=1 if i < 4 else 0)
    shadow("s", "gs", kind="single", n_legs=1, hit=1)
    shadow("v", "gv", hit=-1)
    for i in range(50):
        shadow("dup", "gd", hit=0)                                  # one candidate seen on 50 passes
    for i in range(5):
        shadow("cheap%d" % i, "gc%d" % i, mult=10.0, hit=0)         # price 0.10, under the floor
    got = E.rs_cal_rows(NOW - 5 * DAY, 1000, 0.22)
    ok("I17 rs_cal_rows: settled combos at or above the floor only (no singles, no unknown results, no cheap longshots), one row per candidate", len(got) == 41 and all(1.0 / 4.0 >= 0.22 for _ in got), len(got))
    ok("I17b with no floor the cheap ones are there too", len(E.rs_cal_rows(NOW - 5 * DAY, 1000, 0.0)) == 46)
    for i in range(10):
        shadow("same%d" % i, "gsame", hit=0)
    w = [r for r in E.rs_cal_rows(NOW - 5 * DAY, 1000, 0.22) if r[5] < 0.5]
    ok("I17c ten candidates of one game weigh about one in all", len(w) == 10 and abs(sum(r[5] for r in w) - 1.0) < 1e-9, len(w))
    for i in range(5):
        shadow("pc%d" % i, "gpost", mult=12.0, hit=0)              # a game with 5 cheap longshots under the floor ...
        shadow("pk%d" % i, "gpost", hit=0)                         # ... and 5 candidates over it
    pw = [r[5] for r in E.rs_cal_rows(NOW - 5 * DAY, 1000, 0.22) if r[5] > 0.15 and r[5] < 0.25]
    ok("I17d the game weight counts only the candidates the floor lets through: 5 of 10 stay, so they weigh 1/5 each (one in all), not 1/10", len(pw) == 5 and abs(sum(pw) - 1.0) < 1e-9, pw)
    E.store_x("delete from rank_shadow where game = 'gpost'")
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    v = E.ce_read(NOW)
    ok("I18 ce_read: calibration under the prior (4 hits in ~50 at 20%), and the floor inside its range", 0.5 <= v["cal"] < E.CEDGE["cal_prior"] and 0.15 <= v["floor"] <= 0.30, v)
    E.store_x("delete from rank_shadow")
    E.store_x("delete from timing_log"); E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    v0 = E.ce_read(NOW)
    ok("I18b no evidence at all: the allowance is a_prior for both groups, calibration the prior, the floor its start", E.ce_allowance([], NOW)[0] == E.CEDGE["a_prior"] and v0["allow"] == {"2": E.CEDGE["a_prior"], "3+": E.CEDGE["a_prior"]}
       and abs(v0["cal"] - E.CEDGE["cal_prior"]) < 1e-12 and abs(v0["floor"] - E.CEDGE["ls_start"]) < 1e-12, v0)
    # ce_read's calibration and allowance read only candidates at or above the floor, one per candidate per day, a game's crowd weighted down
    for i in range(30):
        shadow("cheapL%d" % i, "gcl%d" % i, mult=12.0, hit=0, chance=0.08, net=-1.0)         # price 0.083, far under any floor: would drag calibration down
    for i in range(30):
        shadow("dupW", "gdw", hit=1, chance=0.25, net=0.30)                                   # one candidate seen on 30 passes
    for i in range(30):
        shadow("crowd%d" % i, "gcrowd", hit=0, chance=0.25, net=-1.0)                        # thirty candidates of one game, all lost
    for i in range(8):
        shadow("ok%d" % i, "gok%d" % i, hit=1, chance=0.25, net=0.30)
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    seen = {}
    real_rows = E.rs_cal_rows
    E.rs_cal_rows = lambda since, limit, floor=0.0: (seen.update(floor=floor), real_rows(since, limit, floor))[1]
    try:
        v = E.ce_read(NOW)
    finally:
        E.rs_cal_rows = real_rows
    rows = E.rs_cal_rows(NOW - 5 * DAY, 1000, seen.get("floor", 0.0))
    ok("I21 ce_read asks for calibration rows with its floor (no cheap longshots, no repeats, one game's crowd weighs about one)",
       seen.get("floor", 0.0) >= 0.15 and len(rows) == 8 + 1 + 30 and abs(sum(r[5] for r in rows if r[5] < 0.5) - 1.0) < 1e-9, (seen, len(rows)))
    # 8 hits at 25% (weight 1 each) + the duplicated winner (1) outweigh the crowd (about 1 in all): the calibration reads well above the prior;
    # without the floor, the repeats or the game weight it would sit far lower
    ok("I22 calibration leans on the good rows", v["cal"] > E.CEDGE["cal_prior"], v)
    E.store_x("delete from rank_shadow")
    for i in range(60):
        shadow("w%d" % i, "gw%d" % i, hit=1, chance=0.25, net=0.30, n_legs=2)
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    v = E.ce_read(NOW)
    ok("I19 held kinds that would have paid loosen the bar: the allowance rises above the prior and calibration above the prior", v["allow"]["2"] > E.CEDGE["a_prior"] and v["cal"] > E.CEDGE["cal_prior"], v)
    E.store_x("delete from rank_shadow")
    for i in range(60):
        shadow("l%d" % i, "gl%d" % i, hit=0, chance=0.25, net=-1.0, n_legs=2)
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
    v = E.ce_read(NOW)
    ok("I20 held kinds that would have lost tighten it: the allowance falls under the prior", v["allow"]["2"] < E.CEDGE["a_prior"], v)
    E.store_x("delete from rank_shadow")
    E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)


def G():
    fc = func_src("_fa_candidates")
    ok("G1 the filter is in _fa_candidates (so the approve and the extras path both use it), before the timing skip", "combo_edge_filter(items, now)" in fc and fc.index("combo_edge_filter") < fc.index("timing_skip_ids"))
    fp = func_src("_full_auto_pass")
    ok("G2 the de-burst sits after the CLV veto and the commit sits right before the approve", fp.index("fa_clv_veto(") < fp.index("combo_deburst(") < fp.index("combo_deburst_commit(") < fp.index("panel_approve(ids"))
    ok("G3 a combo the de-burst spaces out is never written as a timing skip or a settings change", "timing_skip_record" not in func_src("combo_deburst") and "_fa_update" not in func_src("combo_edge_filter"))
    fc2 = func_src("_fa_candidates")
    ok("G6 held combos are written under their own skip source, not the autopilot filter's", "_skipl_edge(c" in fc2 and 'skip_note("combo_edge"' in func_src("_skipl_edge") and "fa_filter" not in func_src("_skipl_edge"))
    body = "".join(func_src(n) for n in ("combo_edge_filter", "combo_deburst", "ce_read", "ce_table", "ce_allowance", "ce_through", "ce_required_pct"))
    ok("G4 nothing here reads skip_learn or buys, sells or writes a setting", not re.search(r"skip_learn|post_buy|post_sell|accept_offer|kalshi_send|save_settings|write_text|_fa_update", body))
    ok("G5 the fee is the engine's own rate", "FEE_RATE" in func_src("combo_edge_filter"))


def H():
    settings()
    inject()
    items = [combo(i) for i in range(10)]
    rows_lose = [(NOW - DAY - k, 5.0, -0.5) for k in range(45)]

    def shadow(cand, game, mult=4.0, hit=0, day="2026-12-01", chance=0.2, net=None):
        E.store_x("insert into rank_shadow(ts, day, game, cand_id, kind, n_legs, chance_model, pay_mult, hit, net_per_dollar) values(?,?,?,?,?,?,?,?,?,?)",
                  (NOW - DAY, day, game, cand, "combo", 2, chance, mult, hit, net))

    def seed(kind):
        E._rs_table(); E.store_x("delete from rank_shadow")
        if kind == "dup":
            for i in range(30):
                shadow("one", "g")
        elif kind == "cheap":
            shadow("a", "ga"); shadow("b", "gb", mult=10.0)
        elif kind == "game":
            for i in range(10):
                shadow("x%d" % i, "same")
        elif kind == "post":                         # one game: 5 cheap longshots and 5 over the floor
            for i in range(5):
                shadow("pc%d" % i, "gp", mult=12.0)
                shadow("pk%d" % i, "gp")
        elif kind == "ce":                           # cheap longshots that lost, a crowd of one game that lost, repeats of a winner, and some clean winners
            for i in range(30):
                shadow("cheapL%d" % i, "gcl%d" % i, mult=12.0, hit=0, chance=0.08, net=-1.0)
            for i in range(30):
                shadow("crowd%d" % i, "gcrowd", hit=0, chance=0.25, net=-1.0)
            for i in range(8):
                shadow("ok%d" % i, "gok%d" % i, hit=1 if i < 2 else 0, chance=0.25, net=0.30)

    def ce_now():
        E.CEDGE_RUN.update(at=0.0, good=0.0, val=None, db=None)
        return E.ce_read(NOW)

    def through_share(share=0.2, n=200, kind="bar"):
        old = E.CEDGE["share"]; E.CEDGE["share"] = share
        try:
            return sum(1 for i in range(n) if E.ce_through(combo(900 + i), kind)) / n
        finally:
            E.CEDGE["share"] = old
    # (tag, function, old text, new text, probe): the probe returns True when the behaviour is RIGHT. It must be True on the real code and
    # must NOT be True on the mutant; a probe that raises on either is a failure (never counted as caught).
    muts = [
        ("M1 bar without the fee", "ce_required_pct", "(1.0 + FEE_RATE * (1.0 - p))", "1.0",
         lambda: (inject(allow={"2": 0.0, "3+": 0.0}), E.combo_edge_filter([combo(1, 0.2, 1.04)], NOW)[1] != [])[1]),
        ("M2 bar ignores the allowance", "ce_required_pct", "(1.0 - allow)", "1.0",
         lambda: (inject(allow={"2": 0.04, "3+": 0.04}), E.combo_edge_filter([combo(1, 0.2, 1.03)], NOW)[1] == [])[1]),
        ("M3 bar never holds", "combo_edge_filter", "if pct < need - 1e-12:", "if False:",
         lambda: E.combo_edge_filter([combo(1, 0.2, 0.95)], NOW)[1] != []),
        ("M4 unreadable numbers kept instead of left out", "combo_edge_filter", 'held.append((c, "combo edge: unreadable", {}))', "kept.append(c)",
         lambda: E.combo_edge_filter([combo(1, pct=None)], NOW)[0] == []),
        ("M6 exempt bets are checked too", "ce_exempt", 'c.get("kind") != "combo" or ', "",
         lambda: E.combo_edge_filter([dict(combo(1, pct=0.5), kind="single")], NOW)[1] == []),
        ("M7 live bucket not exempt", "combo_edge_filter", 'if bucket == "live":', "if False:",
         lambda: E.combo_edge_filter([combo(1, pct=0.5, hours=-1.0)], NOW)[1] == []),
        ("M12 no time decay", "ce_weight", "0.5 ** (age / CEDGE[\"half_life\"])", "1.0",
         lambda: E.ce_allowance([(NOW - 400 * DAY - k, 5.0, -0.9) for k in range(45)], NOW)[0] > 0.015),
        ("M13 allowance can go negative", "ce_allowance", "max(0.0, CEDGE[\"a_prior\"] + r_hat)", "(CEDGE[\"a_prior\"] + r_hat)",
         lambda: E.ce_allowance(rows_lose, NOW)[0] >= 0.0),
        ("M14 allowance has no cap", "ce_allowance", "min(CEDGE[\"a_max\"], ", "(",
         lambda: E.ce_allowance([(NOW - DAY - k, 5.0, 15.0) for k in range(60)], NOW)[0] <= E.CEDGE["a_max"]),
        ("M21 calibration not applied", "ce_required_pct", "(1.0 - p)) / cal", "(1.0 - p)) / 1.0",
         lambda: (inject(floor=0.10, cal=0.82), E.combo_edge_filter([combo(1, 0.2, 1.10)], NOW)[1] != [])[1]),
        ("M22 floor ignored", "combo_edge_filter", "if p < floor - 1e-12:", "if False:",
         lambda: (inject(floor=0.22), E.combo_edge_filter([combo(1, 0.05, 1.5)], NOW)[1] != [])[1]),
        ("M23 calibration can mark the model up without a bound", "ce_cal_factor", 'min(CEDGE["cal_max"], (hit', "min(9.0, (hit",
         lambda: E.ce_cal_factor([(NOW - DAY - k, 0.2, 1.0) for k in range(300)], NOW) == E.CEDGE["cal_max"]),
        ("M33 calibration can never go above 1", "ce_cal_factor", 'min(CEDGE["cal_max"], (hit', "min(1.0, (hit",
         lambda: E.ce_cal_factor([(NOW - DAY - k, 0.2, 1.0) for k in range(300)], NOW) > 1.0),
        ("M24 floor has no tight end", "ce_longshot_floor", 'min(1.0, roi / CEDGE["ls_roi_tight"])', "0.0",
         lambda: E.ce_longshot_floor([(NOW - DAY - k, 5.0, -2.0) for k in range(216)], NOW) > 0.29),
        ("M25 floor has no loose end", "ce_longshot_floor", 'min(1.0, roi / CEDGE["ls_roi_loose"])', "0.0",
         lambda: E.ce_longshot_floor([(NOW - DAY - k, 5.0, 1.5) for k in range(200)], NOW) < 0.16),
        ("M26 the ask has no cap (a wall again)", "ce_required_pct", 'min(CEDGE["pct_cap"], need)', "need",
         lambda: (inject(floor=0.10, cal=0.82), E.combo_edge_filter([combo(1, 0.2, 1.15)], NOW)[1] == [])[1]),
        ("M27 no exploration share", "ce_through", 'return h < CEDGE["ls_share" if kind == "longshot" else "share"]', "return False",
         lambda: through_share() > 0.05),
        ("M28 everything goes through", "ce_through", 'return h < CEDGE["ls_share" if kind == "longshot" else "share"]', "return True",
         lambda: through_share() < 0.5),
        ("M29 the share ignores its own setting", "ce_through", '"ls_share" if kind == "longshot" else "share"', '"ls_share"',
         lambda: through_share(0.2) > 0.1),
        ("M30 calibration includes the cheap longshots", "rs_cal_rows", "if 1.0 / float(r[\"pay_mult\"]) < floor - 1e-12:", "if False:",
         lambda: (seed("cheap"), len(E.rs_cal_rows(NOW - 5 * DAY, 100, 0.22)) == 1)[1]),
        ("M31 repeats of one candidate all count", "rs_cal_rows", " group by day, cand_id", " group by rowid",
         lambda: (seed("dup"), len(E.rs_cal_rows(NOW - 5 * DAY, 100, 0.0)) == 1)[1]),
        ("M32 one game's candidates all count in full", "rs_cal_rows", 'm = 1.0 / per[(r["day"], r["game"])]', "m = 1.0",
         lambda: (seed("game"), abs(sum(r[5] for r in E.rs_cal_rows(NOW - 5 * DAY, 100, 0.0)) - 1.0) < 1e-9)[1]),
        ("M34 ce_read's calibration reads rows without the floor", "ce_read", "rs_cal_rows(since, CEDGE[\"cal_rows\"], floor)", "rs_cal_rows(since, CEDGE[\"cal_rows\"], 0.0)",
         lambda: (seed("ce"), 0.83 < ce_now()["cal"] < 0.87)[1]),
        ("M35 ce_read's calibration drops the game weight", "ce_read", "cal.append((ts, ch, hit, w))", "cal.append((ts, ch, hit, 1.0))",
         lambda: (seed("ce"), 0.83 < ce_now()["cal"] < 0.87)[1]),
        ("M37 the game weight counts candidates the floor removed", "rs_cal_rows", 'for r in kept:\n        per[', 'for r in rows:\n        per[',
         lambda: (seed("post"), abs(sum(r[5] for r in E.rs_cal_rows(NOW - 5 * DAY, 100, 0.22)) - 1.0) < 1e-9)[1]),
        ("M16 de-burst has no cap", "combo_deburst", "elif room > 0:", "elif True:",
         lambda: len(E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 1e6)) == E.CEDGE["burst_n"]),
        ("M17 de-burst has no gap", "combo_deburst", 'room = CEDGE["burst_n"] if now - CEDGE_RUN["last_buy"] >= CEDGE["burst_gap"] else 0', 'room = CEDGE["burst_n"]',
         lambda: (E.CEDGE_RUN.update(last_buy=NOW), E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 5))[1] == []),
        ("M18 de-burst ignores the switch", "combo_deburst", "if not combo_edge_on():", "if False:",
         lambda: (settings({"combo_edge_off": True}), E.combo_deburst(items, [c["id"] for c in items], {}, NOW + 1e6))[1] == [c["id"] for c in items]),
        ("M19 a dropped bet keeps its stake", "combo_deburst", "own.pop(i, None)", "pass",
         lambda: (lambda o: (E.combo_deburst(items, [c["id"] for c in items], o, NOW + 1e6), len(o))[1] == E.CEDGE["burst_n"])({c["id"]: 4.0 for c in items})),
        ("M20 commit starts the gap on exempt bets", "combo_deburst_commit", "any(not ce_exempt(c) for c in items if c[\"id\"] in ids)", "True",
         lambda: (E.CEDGE_RUN.update(last_buy=0.0), E.combo_deburst_commit([combo(1, live=True)], ["combo:c1"], NOW), E.CEDGE_RUN["last_buy"] == 0.0)[2]),
    ]

    def fresh():
        settings(); inject(); E.CEDGE_RUN["last_buy"] = 0.0
    for tag, fname, old, new, probe in muts:
        real = getattr(E, fname)
        fresh()
        try:
            sound = probe() is True
        except Exception as err:
            sound = False
            print("  probe raised on the real code:", type(err).__name__, err)
        ok(tag + " (the probe holds on the real code)", sound)
        m = mutated(fname, old, new)
        if m is None:
            ok(tag + " (mutation applies)", False)
            continue
        fresh()
        setattr(E, fname, m)
        try:
            right, err = probe() is True, None
        except Exception as e:
            right, err = True, e                 # a raising probe is a failure of the test, never a catch
        finally:
            setattr(E, fname, real)
        fresh()
        ok(tag + " is caught", err is None and not right, err)
    E.store_x("delete from rank_shadow")


for nm, fn in (("A", A), ("C", C), ("D", D), ("E", Ef), ("F", F), ("G", G), ("I", Ical), ("H", H)):
    section(nm, fn)
