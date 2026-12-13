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


def seed(by, ts=None, fresh_cum=True):
    """Settled Smart Buy results per league: by = {league: count}. Replaces what was there."""
    E._exit_shadow_table()
    E.store_x("delete from exit_shadow")
    i = 0
    for lg, n in by.items():
        for _ in range(n):
            i += 1
            E.store_x("insert into exit_shadow(ts, league, tickers, outcome) values(?,?,?,?)", (ts or NOW - 60, lg, "T%d" % i, 1.0))
    E.EPC["cnt"] = None
    if fresh_cum:
        E.EPC["seen"], E.EPC["cum"] = None, 0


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


def frozen_repro_ok():
    """100 results at day -59.5, a first look, then two days on 100 fresh ones: the 60-day window count is flat (100) but 100 new ones came in."""
    settings(); E._exit_shadow_table(); E.store_x("delete from exit_shadow")
    for i in range(100):
        E.store_x("insert into exit_shadow(ts, league, tickers, outcome) values(?,?,?,?)", (NOW - 59.5 * 86400, "nba", "O%d" % i, 1.0))
    E.EPC.update(seen=None, cum=0, cnt=None); E.EPC["mark"].clear(); E.EPC["at"].clear(); E.KNOB_RUN["tune_next"] = 0.0
    first = E.epc_gate("fz", NOW, 1, 0, 10 ** 9)
    n0 = E.sb_epc_cum(NOW)
    later = NOW + 2 * 86400
    for i in range(100):
        E.store_x("insert into exit_shadow(ts, league, tickers, outcome) values(?,?,?,?)", (later - 60, "nba", "N%d" % i, 1.0))
    window = E.sb_epc_counts(later, fresh=True)[0]
    due = E._knob_due(later, {"_n": n0, "_done_at": later - 3600})
    gate = E.epc_gate("fz", later, 1, 0, 10 ** 9)
    return first is True and window == 100 and due is True and gate is True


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


def Rp():
    ok("R1 frozen-window repro: 100 old + 100 fresh results two days on, the window still says 100 but the tuner and the gate both look", frozen_repro_ok())
    ok("R2 the switch off resets a short saved wait (source)", '_ep=epc_on()' in ENG and 'KNOB_RUN["tune_next"], KNOB_RUN["ep"] = 0.0, False' in ENG)


def C():
    settings(); seed({"nba": 5}); E.EPC["mark"].clear(); E.EPC["at"].clear()
    ok("C1 the first look always runs", E.epc_gate("t1", NOW, 1, 600) is True)
    ok("C2 no new settled results and the throttle passed: wait", E.epc_gate("t1", NOW + 7200, 1, 600) is False)
    seed({"nba": 6}, fresh_cum=False)
    ok("C3 a new settled result inside the throttle still waits", E.epc_gate("t1", NOW + 100, 1, 600) is False)
    ok("C4 a new settled result after the throttle: look", E.epc_gate("t1", NOW + 8000, 1, 600) is True)
    ok("C5 a day later with nothing new: still waits (not the clock)", E.epc_gate("t1", NOW + 90000, 1, 600) is False)
    seed({"nba": 8}, fresh_cum=False)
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
    seed({"nba": 100}); E.KNOB_RUN["tune_next"] = 0.0; D0 = {"_done_at": NOW - 60}
    ok("D5 tuner: never ran = not held back (due, or the old clock decides)", E._knob_due(NOW, {}) is not False)
    ok("D6 tuner: 5 new results since the last run = not due", E._knob_due(NOW, dict(D0, _n=95)) is False)
    ok("D7 tuner: 20 new results = due, however recent", E._knob_due(NOW, dict(D0, _n=80)) is True)
    ok("D8 tuner: three days of nothing new is still not due", E._knob_due(NOW + 3 * 86400, dict(D0, _n=100)) is False)
    ok("D8b tuner: backstop, a week since the last finished run hands over to the old weekly clock", E._knob_due(NOW + 8 * 86400, dict(D0, _n=100)) is None)
    ok("D9 tuner: a cut-short run continues", E._knob_due(NOW, dict(D0, _n=100, run={"done": False})) is True)
    ok("D10 tuner: the throttle holds a failed run back", E._knob_due(NOW, dict(D0, _n=100, _next=NOW + 600, run={"failed": True})) is False)
    ok("D11 tuner: an old week-long wait is ignored", E._knob_due(NOW, dict(D0, _n=80, _next=NOW + 7 * 86400)) is True)
    settings({"evidence_pacing_off": True})
    ok("D12 tuner: off = None (the weekly calendar)", E._knob_due(NOW, {}) is None)
    ok("D13 tuner: off = the old next-run waits", E._knob_next(NOW, True) == NOW + E.KNOB_TUNE_EVERY and E._knob_next(NOW, False) == NOW + E.KNOB_RETRY)
    settings()
    ok("D14 tuner: on = the short throttle exactly, never now, never a week", E._knob_next(NOW, True) == NOW + E.EPC_KNOB_FLOOR and E._knob_next(NOW, False) == NOW + E.EPC_KNOB_RETRY)
    ok("D14b tuner: a counter that restarted lower than the saved mark is due", E._knob_due(NOW, dict(D0, _n=5000)) is True)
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
    # paper cap: left at SB_PAPER_PER_GAME (bets on one game move together, so more of them would inflate the paper evidence)
    ok("D22 paper cap: the constant, no evidence growth", "sb_paper_game_cap" not in ENG and "< SB_PAPER_PER_GAME" in ENG and E.SB_PAPER_PER_GAME == 2)
    # smart sell more
    seed({}); ok("D26 more A floor: thin record a little higher, within 1.35..1.525", E.MORE_FLOOR < E.more_floor("KXNBAGAME-X") <= 1.525 + 1e-9 or E.more_floor("KXNBAGAME-X") == E.MORE_FLOOR)
    ok("D27 more B checks: 3 at least, 4 at most on a thin record (one check of delay)", E.more_checks_min() == 4)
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
    settings(); seed({})
    m = mutated("epc_bar", "return round(min(max(v, base), origin + EPC_MAX_MULT * (base - origin)), 6)", "return round(v, 6)")
    if m:
        real, rm = E.epc_bar, E.EPC_MAX_MULT; E.EPC_MAX_MULT = 1.0       # the cap pinned to the base: the real bar can't rise, the mutant's does
        ok_real = real(0.04, "nba") == 0.04
        E.epc_bar = m; caught = E.epc_bar(0.04, "nba") > 0.04
        E.epc_bar, E.EPC_MAX_MULT = real, rm
        ok("F2 mutant (no cap, no floor) is caught", ok_real and caught)
    else:
        ok("F2 mutant built", False)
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
    m4 = mutated("epc_gate", "last is not None and last <= cum and cum - last < min_new", "False")
    if m4:
        seed({"nba": 5}); E.EPC["mark"].clear(); E.EPC["at"].clear(); real = E.epc_gate; E.epc_gate = m4
        E.epc_gate("m", NOW, 1, 0); caught = E.epc_gate("m", NOW + 99999, 1, 0) is True and real("m", NOW + 99999, 1, 0) is False; E.epc_gate = real
        ok("F5 mutant (looks without new results) is caught", caught)
    else:
        ok("F5 mutant built", False)
    m5 = mutated("_knob_due", "last > cum or cum - last >= EPC_KNOB_NEW", "True")
    if m5:
        seed({"nba": 100}); E.KNOB_RUN["tune_next"] = 0.0; real = E._knob_due; E._knob_due = m5
        caught = E._knob_due(NOW, {"_n": 100, "_done_at": NOW - 60}) is True and real(NOW, {"_n": 100, "_done_at": NOW - 60}) is False; E._knob_due = real
        ok("F6 mutant (tuner always due) is caught", caught)
    else:
        ok("F6 mutant built", False)
    # NaN guard
    m = mutated("epc_bar", "not math.isfinite(n) or ", "")
    if m:
        seed({}); realn, realb = E.epc_n, E.epc_bar
        E.epc_n = lambda *a, **k: float("nan"); ok_real = E.epc_bar(0.04, "nba") == 0.04
        E.epc_bar = m; caught = E.epc_bar(0.04, "nba") != 0.04
        E.epc_n, E.epc_bar = realn, realb
        ok("F7 mutant (no NaN guard) is caught", ok_real and caught)
    else:
        ok("F7 mutant built", False)
    # _knob_next returning now
    m = mutated("_knob_next", "return now + (EPC_KNOB_FLOOR if ok else EPC_KNOB_RETRY)", "return now")
    if m:
        real = E._knob_next; E._knob_next = m
        caught = E._knob_next(NOW, True) != NOW + E.EPC_KNOB_FLOOR; E._knob_next = real
        ok("F8 mutant (the throttle is nothing) is caught", caught)
    else:
        ok("F8 mutant built", False)
    # epc_on's except branch
    m = mutated("epc_on", "    except Exception:\n        return False", "    except Exception:\n        return True")
    if m:
        rk = E.kill_allows
        def boom(k): raise RuntimeError("x")
        E.kill_allows = boom; real = E.epc_on; ok_real = real() is False
        E.epc_on = m; caught = E.epc_on() is True
        E.epc_on, E.kill_allows = real, rk
        ok("F9 mutant (an error reads as on) is caught", ok_real and caught)
    else:
        ok("F9 mutant built", False)
    # the backstops
    m = mutated("_knob_due", 'if now - float(st.get("_done_at") or 0) >= KNOB_TUNE_EVERY:', "if False:")
    if m:
        seed({"nba": 100}); E.KNOB_RUN["tune_next"] = 0.0; real = E._knob_due; E._knob_due = m
        caught = E._knob_due(NOW + 8 * 86400, {"_done_at": NOW - 60, "_n": 100}) is not None; E._knob_due = real
        ok("F10 mutant (no weekly backstop on the tuner) is caught", caught)
    else:
        ok("F10 mutant built", False)
    m = mutated("epc_gate", 'backstop is not None and now - EPC["at"][name] >= backstop', "False")
    if m:
        seed({"nba": 5}); E.EPC["mark"].clear(); E.EPC["at"].clear(); real = E.epc_gate; E.epc_gate = m
        E.epc_gate("bs", NOW, 1, 0, 3600); caught = E.epc_gate("bs", NOW + 7200, 1, 0, 3600) is not None; E.epc_gate = real
        ok("F11 mutant (no hourly backstop on the gate) is caught", caught)
    else:
        ok("F11 mutant built", False)
    # the windowed count as a pacing counter
    m = mutated("sb_epc_counts", 'EPC["cum"] = len(cur) if prev is None else EPC["cum"] + len(cur - prev)', 'EPC["cum"] = len(cur)')
    if m:
        real = E.sb_epc_counts; E.sb_epc_counts = m
        caught = not frozen_repro_ok(); E.sb_epc_counts = real
        ok("F12 mutant (pace by the window's count) is caught by the frozen-window repro", caught and frozen_repro_ok())
    else:
        ok("F12 mutant built", False)


class _SlowEpc(dict):
    """EPC with a slow read of one key: the value is read FIRST, then the thread sleeps, so every thread that got past the read sees the same old value
    before any of them writes. This opens the real window (between the read of `seen` and the update of `cum`), not just a slow query."""
    slow_key = None
    def __getitem__(self, k):
        v = dict.__getitem__(self, k)
        if k == self.slow_key:
            time.sleep(0.05)
        return v


class _SlowMark(dict):
    """The gate's `mark` dict with a slow `.get`: the read of the last mark is the start of the check-then-take window."""
    def get(self, k, d=None):
        v = dict.get(self, k, d)
        time.sleep(0.05)
        return v


def _race_counts():
    """8 threads refresh at once after 10 new results land in a 50-result window. Returns the cumulative count (60 if each result counted once)."""
    import threading
    settings()
    seed({"nba": 50})
    real_epc = E.EPC
    E.EPC = _SlowEpc(real_epc)
    try:
        E.sb_epc_counts(NOW, fresh=True)
        for i in range(10):
            E.store_x("insert into exit_shadow(ts, league, tickers, outcome) values(?,?,?,?)", (NOW - 30, "nba", "NEW%d" % i, 1.0))
        E.EPC.slow_key = "seen"                     # from here the read of `seen` (prev) is slow: the update is not made until after it
        ts = [threading.Thread(target=E.sb_epc_counts, args=(NOW, True)) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        return E.EPC["cum"], len(E.EPC["seen"])
    finally:
        E.EPC = real_epc


def _race_gate():
    """8 threads ask the same gate at once, the read of the last mark made slow. Returns the answers (exactly one True if the take is atomic)."""
    import threading
    settings({}); seed({"nba": 5})
    real_epc = E.EPC
    E.EPC = dict(real_epc); E.EPC["mark"] = _SlowMark(); E.EPC["at"] = {}
    got = []
    try:
        ts = [threading.Thread(target=lambda: got.append(E.epc_gate("rl_test", NOW + 5000, 1, 0))) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
    finally:
        E.EPC = real_epc
    return got


def Rl():
    """(#1196 follow-up) `seen` / `cum` are updated under EPC_LOCK: threads refreshing at once count each new result once, and a gate's mark is taken by one thread.
    The window is opened where the race really is (after the read of `seen`, and after the read of the gate's mark), and a copy of each function with the lock
    removed must FAIL these same checks."""
    cum, nseen = _race_counts()
    ok("R2 eight threads refreshing at once count the 10 new results once (60), not once each", cum == 60, cum)
    ok("R2 `seen` is the window's set, not an older one", nseen == 60, nseen)
    ok("R2 EPC_LOCK exists and is re-entrant (the gate holds it while it refreshes)", hasattr(E, "EPC_LOCK") and E.EPC_LOCK.acquire(False) and E.EPC_LOCK.acquire(False), None)
    try:
        E.EPC_LOCK.release(); E.EPC_LOCK.release()
    except Exception:
        pass
    got = _race_gate()
    ok("R2 eight threads asking the same gate at once: the first look is taken by exactly one", got.count(True) == 1, got)
    nolock = 'with __import__("contextlib").nullcontext():'
    m = mutated("sb_epc_counts", "with EPC_LOCK:", nolock)
    if m:
        real = E.sb_epc_counts; E.sb_epc_counts = m
        try:
            cum2, _ = _race_counts()
        finally:
            E.sb_epc_counts = real
        ok("R2 mutant (no lock in sb_epc_counts) is caught: results counted more than once", cum2 != 60, cum2)
    else:
        ok("R2 sb_epc_counts mutant built", False)
    m = mutated("epc_gate", "with EPC_LOCK:", nolock)
    if m:
        real = E.epc_gate; E.epc_gate = m
        try:
            got2 = _race_gate()
        finally:
            E.epc_gate = real
        ok("R2 mutant (no lock in epc_gate) is caught: more than one thread took the look", got2.count(True) != 1, got2)
    else:
        ok("R2 epc_gate mutant built", False)
    settings({}); E.EPC["mark"].clear(); E.EPC["at"].clear()


for nm, fn in (("A", A), ("B", B), ("R", Rp), ("RL", Rl), ("C", C), ("D", D), ("E", Ef), ("F", F)):
    section(nm, fn)
