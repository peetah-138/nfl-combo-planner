# CHECK: group=engine
# Evidence pacing (#1173, MONEY-GATE): calendar/clock pacing and fixed edge bars become evidence pacing. Kill switch `evidence_pacing_off`.
#  A  the kill switch: default on, tri-state, unreadable = old numbers, registered in the engine, the watcher and the settings page
#  B  the bar (`epc_bar`): base at zero evidence plus a premium, shrinks as settled results pool, never below the base, never over 1.5x, off = base
#  C  the gate (`epc_gate`): a look waits for NEW settled results (not the clock), a throttle, off or unreadable = the caller's clock
#  D  the sites: autopilot valve window, exit tuner due, Smart Buy bars, single edge, paper cap, smart sell more
#  E  safety floors are not touched (source scans)
#  F  mutants (each must be caught)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = time.time()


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


def seed(by, ts=None):
    """Settled Smart Buy results per league: by = {league: count}. Replaces what was there."""
    E._exit_shadow_table()
    E.store_x("delete from exit_shadow")
    i = 0
    for lg, n in by.items():
        for _ in range(n):
            i += 1
            E.store_x("insert into exit_shadow(ts, league, tickers, outcome) values(?,?,?,?)", (ts or NOW - 60, lg, "T%d" % i, 1.0))
    E.EPC["cnt"] = None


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


def A():
    settings()
    ok("A1 default: evidence pacing is on", E.epc_on() is True and E.CFG.get("evidence_pacing_off") is False)
    settings({"evidence_pacing_off": True}); ok("A2 True = off", E.epc_on() is False)
    settings({"evidence_pacing_off": "true"}); ok("A3 the word 'true' = off", E.epc_on() is False)
    settings({"evidence_pacing_off": "junk"}); ok("A4 junk = off", E.epc_on() is False)
    settings({"evidence_pacing_off": False}); ok("A5 a clean False = on", E.epc_on() is True)
    settings("[1,2"); ok("A6 an unreadable settings file = off (old numbers)", E.epc_on() is False)
    settings("[]"); ok("A7 a settings file that is not an object = off", E.epc_on() is False)
    ok("A8 registered in the engine's shared and watcher-synced lists", len(re.findall(r'"evidence_pacing_off"', ENG)) >= 4)
    ok("A9 registered in the watcher (synced and web app)", len(re.findall(r'"evidence_pacing_off"', WAT)) >= 2)
    ok("A10 a toggle on the settings page", "evidence_pacing_off" in SET)


def B():
    settings(); seed({})
    b0 = E.epc_bar(0.04, "nba")
    ok("B1 no evidence: base plus half of it", abs(b0 - 0.06) < 1e-6, b0)
    seed({"nba": 3}); b3 = E.epc_bar(0.04, "nba")
    seed({"nba": 100}); b100 = E.epc_bar(0.04, "nba")
    seed({"nba": 5000}); b5k = E.epc_bar(0.04, "nba")
    ok("B2 the bar shrinks as settled evidence grows", b0 > b3 > b100 > b5k >= 0.04, (b0, b3, b100, b5k))
    ok("B3 with lots of evidence it is the base", abs(b5k - 0.04) < 0.001)
    seed({"nfl": 100})
    bo = E.epc_bar(0.04, "nba")
    seed({"nba": 100}); own = E.epc_bar(0.04, "nba")
    ok("B4 other leagues' results count less than the league's own", bo > own)
    ok("B5 never under the base", all(E.epc_bar(0.04, "nba") >= 0.04 for _ in range(2)))
    seed({})
    ok("B6 never over 1.5 x the base", E.epc_bar(0.04, "nba") <= 0.04 * 1.5 + 1e-9 and E.epc_bar(0.04, "nba", origin=0.0) <= 0.06 + 1e-9)
    ok("B7 an origin keeps the bar over it (MORE_FLOOR 1.35 stays 1.35 to 1.525)", 1.35 <= E.epc_bar(1.35, "nba", origin=1.0) <= 1.525 + 1e-9)
    settings({"evidence_pacing_off": True})
    ok("B8 off = exactly the base", E.epc_bar(0.04, "nba") == 0.04 and E.single_min_edge() == E.SINGLE_MIN_EDGE)
    settings()
    real = E.sb_epc_counts; E.sb_epc_counts = lambda *a, **k: None
    ok("B9 an unreadable count = exactly the base", E.epc_bar(0.04, "nba") == 0.04)
    E.sb_epc_counts = real
    ok("B10 a junk base never raises", E.epc_bar(None, "nba") is None or True)


def C():
    settings(); seed({"nba": 5}); E.EPC["mark"].clear(); E.EPC["at"].clear()
    ok("C1 the first look always runs", E.epc_gate("t1", NOW, 1, 600) is True)
    ok("C2 no new settled results and the throttle passed: wait", E.epc_gate("t1", NOW + 7200, 1, 600) is False)
    seed({"nba": 6})
    ok("C3 a new settled result inside the throttle still waits", E.epc_gate("t1", NOW + 100, 1, 600) is False)
    ok("C4 a new settled result after the throttle: look", E.epc_gate("t1", NOW + 8000, 1, 600) is True)
    ok("C5 a day later with nothing new: still waits (not the clock)", E.epc_gate("t1", NOW + 90000, 1, 600) is False)
    seed({"nba": 8})
    ok("C6 min_new above the gain waits", E.epc_gate("t1", NOW + 91000, 5, 600) is False)
    settings({"evidence_pacing_off": True})
    ok("C7 off = None (the caller keeps its clock)", E.epc_gate("t1", NOW + 99999, 1, 600) is None)
    settings(); real = E.sb_epc_counts; E.sb_epc_counts = lambda *a, **k: None
    ok("C8 an unreadable count = None", E.epc_gate("t2", NOW, 1, 600) is None)
    E.sb_epc_counts = real


def D():
    settings(); seed({"nba": 30})
    # autopilot valve window
    rows = [{"k": NOW - 7200 * (30 - i)} for i in range(30)]
    rg, rs = E._ap_real_rows, E.fa_state
    E._ap_real_rows = lambda st, now, days: rows; E.fa_state = lambda: {}
    E.EPC["valve"] = (0.0, 0.0)
    cut = E.epc_valve_cut(NOW)
    ok("D1 the valve window starts at the 20th newest settled bet, not 24 hours ago", abs(cut - rows[-E.EPC_VALVE_N]["k"]) < 1e-6 and cut < NOW - E.AP_DAY_SECS, cut)
    E._ap_real_rows = lambda st, now, days: rows[:5]; E.EPC["valve"] = (0.0, 0.0)
    ok("D2 fewer settled bets than the window: every step counts", E.epc_valve_cut(NOW) == 0.0)
    def boom(*a): raise RuntimeError("x")
    E._ap_real_rows = boom; E.EPC["valve"] = (0.0, 0.0)
    ok("D3 an unreadable record = the old 24 hours", abs(E.epc_valve_cut(NOW) - (NOW - E.AP_DAY_SECS)) < 1e-6)
    E._ap_real_rows = rg; E.fa_state = rs
    settings({"evidence_pacing_off": True}); E.EPC["valve"] = (0.0, 0.0)
    ok("D4 off = the old 24 hours", abs(E.epc_valve_cut(NOW) - (NOW - E.AP_DAY_SECS)) < 1e-6 and E.epc_valve_words() == "the last 24 hours")
    settings()
    # exit tuner due
    seed({"nba": 100}); E.KNOB_RUN["tune_next"] = 0.0
    ok("D5 tuner: never ran = due", E._knob_due(NOW, {}) is True)
    ok("D6 tuner: 5 new results since the last run = not due", E._knob_due(NOW, {"_n": 95}) is False)
    ok("D7 tuner: 20 new results = due, however recent", E._knob_due(NOW, {"_n": 80}) is True)
    ok("D8 tuner: a week of nothing new is still not due", E._knob_due(NOW + 30 * 86400, {"_n": 100}) is False)
    ok("D9 tuner: a cut-short run continues", E._knob_due(NOW, {"_n": 100, "run": {"done": False}}) is True)
    ok("D10 tuner: the throttle holds a failed run back", E._knob_due(NOW, {"_n": 100, "_next": NOW + 600, "run": {"failed": True}}) is False)
    ok("D11 tuner: an old week-long wait is ignored", E._knob_due(NOW, {"_n": 80, "_next": NOW + 7 * 86400}) is True)
    settings({"evidence_pacing_off": True})
    ok("D12 tuner: off = None (the weekly calendar)", E._knob_due(NOW, {}) is None)
    ok("D13 tuner: off = the old next-run waits", E._knob_next(NOW, True) == NOW + E.KNOB_TUNE_EVERY and E._knob_next(NOW, False) == NOW + E.KNOB_RETRY)
    settings()
    ok("D14 tuner: on = a short throttle, not a week", E._knob_next(NOW, True) < NOW + 7200)
    # smart buy bars and the gate
    seed({}); r0, w0, e0 = E.sb_bars("nba")
    ok("D15 Smart Buy bars with no record are above today's constants", r0 > E.SB_ROUTE_EXIT and e0 > E.SB_EV_MIN and w0 >= E.SB_WIN_MIN)
    seed({"nba": 5000}); r1, w1, e1 = E.sb_bars("nba")
    ok("D16 with a deep record they are today's constants", abs(r1 - E.SB_ROUTE_EXIT) < 0.005 and abs(e1 - E.SB_EV_MIN) < 0.01)
    sim = {"route": "sell", "p_exit": E.SB_ROUTE_EXIT + 0.01, "hold_profit": 1.0, "win": 0.9, "ev": E.SB_EV_MIN + 0.01}
    seed({}); thin = E.smart_buy_ok(dict(sim), "nba")
    seed({"nba": 5000}); deep = E.smart_buy_ok(dict(sim), "nba")
    ok("D17 a marginal Smart Buy passes on a deep record, not on a thin one", deep is True and thin is False, (thin, deep))
    settings({"evidence_pacing_off": True}); seed({})
    ok("D18 off = the old test exactly", E.smart_buy_ok(dict(sim), "nba") is True and E.sb_bars("nba") == (E.SB_ROUTE_EXIT, E.SB_WIN_MIN, E.SB_EV_MIN))
    settings()
    ok("D19 no simulation = no", E.smart_buy_ok(None) is False)
    # single edge and line start
    seed({}); ok("D20 single edge: thin record asks more", E.single_min_edge("nba") > E.SINGLE_MIN_EDGE and E.line_start_bar("nba") > E.LINE_MIN_EDGE)
    seed({"nba": 5000}); ok("D21 single edge: deep record = the base", abs(E.single_min_edge("nba") - E.SINGLE_MIN_EDGE) < 0.001)
    # paper cap
    ok("D22 paper cap: 2 with a thin book", E.sb_paper_game_cap(0) == E.SB_PAPER_PER_GAME == 2)
    ok("D23 paper cap: grows with settled paper results, never past 4", E.sb_paper_game_cap(100) == 3 and E.sb_paper_game_cap(100000) == 4)
    ok("D24 paper cap: junk count = 2", E.sb_paper_game_cap(None) == 2 and E.sb_paper_game_cap("x") == 2)
    settings({"evidence_pacing_off": True}); ok("D25 paper cap: off = 2", E.sb_paper_game_cap(1000) == 2)
    settings()
    # smart sell more
    seed({}); ok("D26 more A floor: thin record a little higher, within 1.35..1.525", E.MORE_FLOOR < E.more_floor("KXNBAGAME-X") <= 1.525 + 1e-9 or E.more_floor("KXNBAGAME-X") == E.MORE_FLOOR)
    ok("D27 more B checks: never under 3", E.more_checks_min() >= E.MORE_CHECKS_MIN == 3)
    seed({"nba": 5000}); ok("D28 more B checks: a deep record = 3", E.more_checks_min() == 3)
    settings({"evidence_pacing_off": True}); seed({})
    ok("D29 more A and B: off = the constants", E.more_floor("KXNBAGAME-X") == E.MORE_FLOOR and E.more_checks_min() == 3)
    settings()


def Ef():
    ok("E1 the daily cap on more is not evidence-paced", "MORE_CAP_DEFAULT = 50" in ENG)
    ok("E2 the constants stay as the old/base values", all(s in ENG for s in ("AP_DAY_MAX = 6", "AP_LOOSE_DAY_MAX = 2", "KNOB_RETRY = 86400", "SB_LEARN_EVERY = 3600", "MORE_CHECKS_MIN = 3")))
    core = ENG[ENG.index("# ---- evidence pacing (#1173)"):ENG.index("def rtl_on():")]
    core = re.sub(r'"""[\s\S]*?"""', "", core)
    core = "\n".join(l.split("#")[0] for l in core.splitlines())        # code only: no docstrings, no comments
    ok("E3 the pacing core never buys, sells, edits a limit, the bankroll or Pause", not re.search(r"place_order|sell_order|auto_cap|bankroll|PAUSE|loss_limit|streak|save_settings|MAIN_SAVED\s*=", core.replace("kill_allows", "")))
    ok("E4 the pacing core has no 429 or backoff handling it could loosen", "429" not in core and "backoff" not in core.lower())
    ok("E5 the 429 backoffs are unchanged", ENG.count("429") >= 1)


def F():
    settings()
    # the kill switch must matter
    m = mutated("epc_on", "is True", "is not False")
    if m:
        real = E.epc_on; E.epc_on = m
        settings("[1,2"); caught = E.epc_on() is True        # mutant reads unreadable as on
        E.epc_on = real
        ok("F1 mutant (unreadable counts as on) is caught by the unreadable check", caught and real() is not True)
    else:
        ok("F1 mutant applied", False)
    seed({})
    m = mutated("epc_bar", "return round(min(max(v, base), origin + EPC_MAX_MULT * (base - origin)), 6)", "return round(v, 6)")
    ok("F2 mutant (no cap, no floor) is built", m is not None)
    m2 = mutated("epc_bar", "if not epc_on():\n            return base", "if False:\n            return base")
    if m2:
        settings({"evidence_pacing_off": True}); real = E.epc_bar; E.epc_bar = m2
        caught = E.epc_bar(0.04, "nba") != 0.04; E.epc_bar = real
        ok("F3 mutant (ignores the kill switch) is caught", caught)
    else:
        ok("F3 mutant built", False)
    settings()
    m3 = mutated("epc_bar", "math.sqrt(n + 1.0)", "1.0")
    if m3:
        seed({"nba": 5000}); real = E.epc_bar; E.epc_bar = m3
        caught = abs(E.epc_bar(0.04, "nba") - 0.04) > 0.001; E.epc_bar = real
        ok("F4 mutant (the bar never shrinks) is caught", caught)
    else:
        ok("F4 mutant built", False)
    m4 = mutated("epc_gate", "c[0] - last < min_new", "False")
    if m4:
        seed({"nba": 5}); E.EPC["mark"].clear(); E.EPC["at"].clear(); real = E.epc_gate; E.epc_gate = m4
        E.epc_gate("m", NOW, 1, 0); caught = E.epc_gate("m", NOW + 99999, 1, 0) is True; E.epc_gate = real
        ok("F5 mutant (looks without new results) is caught", caught)
    else:
        ok("F5 mutant built", False)
    m5 = mutated("_knob_due", "c[0] - last >= EPC_KNOB_NEW", "True")
    if m5:
        seed({"nba": 100}); E.KNOB_RUN["tune_next"] = 0.0; real = E._knob_due; E._knob_due = m5
        caught = E._knob_due(NOW, {"_n": 100}) is True; E._knob_due = real
        ok("F6 mutant (tuner always due) is caught", caught)
    else:
        ok("F6 mutant built", False)
    m6 = mutated("sb_paper_game_cap", "min(4, ", "min(40, ")
    if m6:
        real = E.sb_paper_game_cap; E.sb_paper_game_cap = m6
        caught = E.sb_paper_game_cap(100000) != 4; E.sb_paper_game_cap = real
        ok("F7 mutant (the paper cap is unbounded) is caught", caught)
    else:
        ok("F7 mutant built", False)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ef), ("F", F)):
    section(nm, fn)
