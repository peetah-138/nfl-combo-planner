# CHECK: group=engine
# (A) The exit-knob stepper's clock: a run cut short by the clock earns its retry a doubled budget (60, 120, 240, 480 s), a finished run
# keeps its level, and an explicit budget is never escalated. No bar, gate or threshold is touched.
# (B) The learner scorecard (`ap_scorecard`): for each past autopilot step, what full auto's own settled bets made after fees before and
# after it, in plain words, "too early" under KNOB_HOLD_MIN bets a side, never raises, writes nothing, and no decision reads it.
import os, re, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = 86400

# ---- A: the clock
ok("a fresh start runs at the base clock", E.knob_level({}) == 0 and E.knob_budget_for(0) == E.KNOB_BUDGET)
ok("a cut run steps the level up", E.knob_level({"done": False, "lvl": 0}) == 1 and E.knob_level({"done": False, "lvl": 1}) == 2)
ok("the clock doubles", [E.knob_budget_for(i) for i in range(4)] == [E.KNOB_BUDGET * m for m in (1, 2, 4, 8)])
ok("it stops at the cap (480 s), however many cuts", E.knob_level({"done": False, "lvl": 99}) == E.KNOB_BUDGET_DOUBLINGS
   and E.knob_budget_for(99) == E.KNOB_BUDGET * 8 and E.knob_budget_for(-5) == E.KNOB_BUDGET)
ok("a finished run keeps its level (the next week never climbs again from the base)", E.knob_level({"done": True, "lvl": 2}) == 2)
ok("junk run records read as the base, never raise", all(E.knob_level(x) == 0 for x in (None, "x", [], {"lvl": "a"}, {"lvl": True})))
ok("a cut run with no saved level (an older record) steps to level 1", E.knob_level({"done": False}) == 1)
src = open("wahome/engine.py").read()
ok("only the clock changes: the evidence constants are untouched",
   re.search(r"^KNOB_BUDGET = 60\.0", src, re.M) and re.search(r"^KNOB_HOLD_MIN = 3\b", src, re.M) is not None)
ok("an explicit budget is never escalated (the test hook and forced runs)", "an explicit budget (a test, a forced run) is never escalated" in src)

# ---- the stepper's save re-reads Pete's controls. A freeze, Autopilot off and the cautious brake live in the full-auto file, not the
# knob file, so the Undo / brake signature never sees them: a live step whose knob is stopped / held / loosening-while-cautious by save time is dropped
import json
E.CFG["loss_cut_default"] = False
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SB_DIAL_FILE = os.path.join(E.HERE, "sb.json"); E.SB_GATE["dial"] = None
E.DISCOUNT_FILE = os.path.join(E.HERE, "disc.json"); E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
E.CFG["knobs_live"] = True
E.save_json(E.MAIN_SAVED, {"knobs_live": True})
E.KNOB_SWITCH["on"] = None
_bets = [({"id": i, "stake": 5.0, "kick": NOW - 50 * DAY + i * DAY * 0.75, "pl": -5.0, "kind": "single",
           "legs": [{"ticker": "KXNBAGAME-X%d-LAL" % i}]}, [], []) for i in range(60)]
_ROWS = {"replay": {"nba": _bets, "all": _bets}, "sl": {"nba": _bets[:55]}, "sb": {}}
E._knob_rows = lambda now, deadline=None: _ROWS
E._ap_fa_tickers = lambda now: set()
NBA_T = "KXNBAGAME-X1-LAL"
_MODE = {"m": "up"}
_FLIP = {"fn": None, "done": False}


def _judge(jd, rs, cur_, name, to, cache=None, **kw):
    if _FLIP["fn"] and not _FLIP["done"]:
        _FLIP["done"] = True
        _FLIP["fn"]()                                 # Pete's control changes while the run is judging
    base = [((x[0] if isinstance(x, tuple) else x).get("kick"), 0.0, 5.0) for x in rs]
    if name == "smart_floor" and ((_MODE["m"] == "up" and to == 1.8) or (_MODE["m"] == "down" and to == 1.6)):
        return [(k, (0.9 if i % 4 == 0 else 0.0), s) for i, (k, _, s) in enumerate(base)]
    return base


E.knob_judge = _judge


def _run(flip, mode="up", fa=None):
    """One forced weekly run on a fresh record; flip() fires inside the first judge call: after the controls were read, before the save."""
    for f in (E.KNOBS_FILE, E._fa_path()):
        try:
            os.remove(f)
        except OSError:
            pass
    if fa:
        E._fa_update(lambda s_: s_.update(fa))
    json.dump({"nba": {"n": 45, "floor": 1.7, "lam": 1.0, "loss": None}, "_at": NOW}, open(E.SMART_FILE, "w"))
    E.SMART_CACHE["at"] = 0
    E.KNOB_STATE_CACHE["d"] = None
    E.KNOB_RUN["tune_next"] = 0.0
    _MODE["m"] = mode
    _FLIP.update(fn=flip, done=False)
    said_ = E.knob_tune(NOW, force=True)
    _FLIP.update(fn=None)
    E.KNOB_STATE_CACHE["d"] = None
    st_ = E.knob_state()
    return (st_.get("groups") or {}).get("nba") or {}, said_, st_


g0, _, st0 = _run(None)
ok("baseline: with nothing changing mid-run the live step saves (floor 1.7 to 1.8)", (g0.get("lv") or {}) == {"smart_floor": 1.8}
   and st0["run"]["done"] is True)
g1, said1, st1 = _run(lambda: E.ap_freeze("knob:smart_floor", True))
ok("a freeze that lands mid-run: nothing is saved for that group", "smart_floor" not in (g1.get("lv") or {}) and not g1.get("hist")
   and st1["run"]["done"] is False and any("while the weekly run was going" in x for x in said1))
ok("...and the live floor stays at its old value", E.smart_params([NBA_T])["floor"] == 1.7)
g2, _, st2 = _run(lambda: E.ap_freeze("knobs", True))
ok("freezing every exit knob mid-run saves nothing either", "smart_floor" not in (g2.get("lv") or {}) and st2["run"]["done"] is False)
g3, _, st3 = _run(lambda: E._fa_update(lambda s_: s_.update(fa_lessons=False)))
ok("Autopilot switched off mid-run: nothing is saved", "smart_floor" not in (g3.get("lv") or {}) and st3["run"]["done"] is False)
g4, _, st4 = _run(lambda: E._fa_update(lambda s_: s_.update(caution={"level": 2})), mode="down")
ok("the brake going cautious mid-run: a loosening step (floor 1.7 down to 1.6) is not saved",
   "smart_floor" not in (g4.get("lv") or {}) and st4["run"]["done"] is False and E.knob_loosens("smart_floor", 1.7, 1.6))
g5, _, st5 = _run(lambda: E._fa_update(lambda s_: s_.update(caution={"level": 2})), mode="up")
ok("...but a tightening step still saves when the brake goes cautious (unaffected)", (g5.get("lv") or {}) == {"smart_floor": 1.8}
   and st5["run"]["done"] is True)
g6, _, st6 = _run(lambda: E.ap_freeze("knob:trail_drop", True))
ok("freezing a different knob mid-run leaves this step alone (unaffected group still saves)",
   (g6.get("lv") or {}) == {"smart_floor": 1.8} and st6["run"]["done"] is True)
g7, _, st7 = _run(lambda: E._fa_update(lambda s_: s_.setdefault("lessons", {}).setdefault("holds", {}).update(
    {"knob:nba:smart_floor": round(NOW + DAY)})))
ok("a hold landing mid-run (Undo elsewhere) drops the step", "smart_floor" not in (g7.get("lv") or {}) and st7["run"]["done"] is False)
_rc = E.ap_knob_ctl
_calls = []


def _ctl_then_boom(now_):
    _calls.append(1)
    if len(_calls) > 1:                               # readable at the start of the run, unreadable at save time
        raise OSError("controls unreadable")
    return _rc(now_)


E.ap_knob_ctl = _ctl_then_boom
g8, _, st8 = _run(None)
E.ap_knob_ctl = _rc
ok("fail closed: if the controls can't be read at save time nothing is saved", len(_calls) == 2 and not g8.get("lv")
   and not g8.get("hist") and (st8.get("run") or {}).get("done") is not True)
_sg = {"last": [{"knob": "smart_floor", "status": "stepped", "from": 1.7, "to": 1.6}, {"knob": "trail_drop", "status": "qualifies"}]}
_c0 = {"paused": False, "frozen": set(), "holds": {}}
ok("the helper: only a live 'stepped' row counts, and only when stopped / held / loosening while cautious",
   E._knob_put_blocked("nba", _sg, _c0, False, NOW) is False and E._knob_put_blocked("nba", _sg, _c0, True, NOW) is True
   and E._knob_put_blocked("nba", _sg, dict(_c0, paused=True), False, NOW) is True
   and E._knob_put_blocked("nba", {"last": [{"knob": "smart_floor", "status": "qualifies"}]}, dict(_c0, paused=True), True, NOW) is False
   and E._knob_put_blocked_safe("nba", {"last": [{"knob": "nope", "status": "stepped", "from": 1, "to": 2}]}, _c0, True, NOW) is True)

# ---- B: the scorecard
KN = {"at": 0}
E.knob_state = lambda: {}
E.ap_knob_entries = lambda kst: []
HOLD = E.KNOB_HOLD_MIN


def rows(spec):
    """[(days_ago, dollars)] -> the shape _ap_real_rows gives."""
    return [{"k": NOW - d * DAY, "d": float(x), "s": 5.0, "m": 1.0, "day": "x"} for d, x in spec]


def score(log, rs, st_extra=None):
    st = {"lessons": {"log": log}}
    E._AP_SCORE_CACHE.update(at=0.0, key=None, val=None)
    E._ap_real_rows = lambda st_, now, days: rs
    return E.ap_scorecard(st, NOW)


step = [{"kind": "step", "at": NOW - 10 * DAY, "text": "NBA combo bar went up"}]
before = [(15, -1), (14, -1), (13, -1), (12, -1)]
after = [(8, 2), (7, 2), (5, 2), (3, 2)]
v = score(step, rows(before + after))
it = v["items"][0]
ok("before and after are summed in dollars and counted", it["n_before"] == 4 and it["n_after"] == 4 and it["net_before"] == -4.0 and it["net_after"] == 8.0)
ok("the line is plain English and says it is a clue", "Before: 4 bets" in it["line"] and "After: 4 bets" in it["line"] and "better" in it["line"]
   and "not proof" in it["line"])
ok("the summary counts the steps that could be compared", "1 step so far" in v["summary"] and "1 did better" in v["summary"])
v = score(step, rows([(15, -1), (14, -1), (8, 2), (7, 2), (5, 2)]))
ok("under the minimum on a side: too early to tell, never a verdict", "Too early to tell" in v["items"][0]["line"] and "better" not in v["items"][0]["line"]
   and HOLD > 2)
v = score(step, rows(before + [(8, -2), (7, -2), (5, -2), (3, -2)]))
ok("a step followed by worse bets says worse", "worse" in v["items"][0]["line"] and "behind" in v["items"][0]["line"])
v = score(step, rows([(15 - i, 1) for i in range(4)] + [(9 - i, 1) for i in range(4)]))
ok("the same per bet is said so", "About the same" in v["items"][0]["line"])
v = score(step, rows(before + [(11, 5)] + after[1:]))
ok("a bet bought before the step is counted before it, never after", v["items"][0]["n_before"] == 5 and v["items"][0]["n_after"] == 3)
two = [{"kind": "step", "at": NOW - 20 * DAY, "text": "first"}, {"kind": "step", "at": NOW - 10 * DAY, "text": "second"},
       {"kind": "revert", "at": NOW - 5 * DAY, "text": "a revert is not a step"}]
v = score(two, rows([(25 - i, 1) for i in range(4)] + [(19 - i, 1) for i in range(4)] + [(9 - i, 3) for i in range(4)]))
ok("the newest step is listed first, reverts are not scored as steps", [i["text"] for i in v["items"]] == ["second", "first"])
ok("each step's after window ends at the next step (no bet counted twice as after)", v["items"][1]["n_after"] == 4 and v["items"][0]["n_before"] == 4)
v = score([], [])
ok("no steps: a calm sentence, no items, no error", v["items"] == [] and v["err"] is None and "No autopilot steps" in v["summary"])


def boom(st_, now, days):
    raise RuntimeError("unreadable")


E._AP_SCORE_CACHE.update(at=0.0, key=None, val=None)
E._ap_real_rows = boom
v = E.ap_scorecard({"lessons": {"log": step}}, NOW)
ok("unreadable bets: an error in words, no items, never raises", v["items"] == [] and "Couldn't read" in (v["err"] or ""))
E._AP_SCORE_CACHE.update(at=0.0, key=None, val=None)
v = E.ap_scorecard({"lessons": "junk"}, NOW)
ok("junk state never raises", isinstance(v, dict) and v["items"] == [])
E.ap_knob_entries = lambda kst: [{"at": NOW - 6 * DAY, "text": "NBA exit moved", "g": "nba", "h": {"brake": False}},
                                 {"at": NOW - 2 * DAY, "text": "brake trip", "g": "nba", "h": {"brake": True}}]
v = score([], rows([(9, 1), (8, 1), (7, 1), (6.5, 1), (5, 1), (4, 1), (3, 1), (2.5, 1)]))
ok("a live knob step is scored, a brake reset is not", [i["text"] for i in v["items"]] == ["NBA exit moved"])
v = score([], rows([]))
ok("the card carries the scorecard", "scorecard" in open("wahome/engine.py").read().split("def fal_view")[1].split("def ", 1)[0])

# ---- no decision reads it, nothing is written
import ast
tree = ast.parse(src)
users = set()
for fn in ast.walk(tree):
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name not in ("ap_scorecard", "fal_view"):
        if any(isinstance(n, ast.Name) and n.id in ("ap_scorecard", "_ap_score_side", "_ap_score_line", "_AP_SCORE_CACHE")
               or isinstance(n, ast.Attribute) and n.attr in ("ap_scorecard",) for n in ast.walk(fn)):
            if fn.name not in ("_ap_score_side", "_ap_score_line"):
                users.add(fn.name)
ok("no function but the card view reads the scorecard (no decision path does)", users == set())
body = ast.get_source_segment(src, next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "ap_scorecard"))
ok("it writes no state file and no table", not re.search(r"save_json|_fa_update|_knob_save|store_x\(|open\(|_fal_save|fa_set", body))

# ---- review follow-ups: the level really climbs through the stepper, the cache keys on the steps, the sentence reads right
S2 = {}
E.knob_state = lambda: S2


def _cut(now_, deadline):
    raise E.KnobOutOfTime()


def _save(fn):
    return fn(S2)


E._knob_rows = _cut
E._knob_save = _save
E.ap_knob_ctl = lambda now_: {}
E._knob_cautious = lambda: False
seen = []
for i in range(5):
    E.KNOB_RUN["tune_next"] = 0.0
    S2.pop("_next", None)
    E.knob_tune(NOW + i * 2 * DAY)
    seen.append((S2.get("run") or {}).get("lvl"))
ok("the saved run level runs the base clock first, then climbs 1, 2, 3 and holds (through knob_tune itself)", seen == [0, 1, 2, 3, 3])
ok("a cut run is saved as not done", S2["run"].get("done") is False)
S2["run"] = {"done": True, "lvl": 2}
E.KNOB_RUN["tune_next"] = 0.0
E.knob_tune(NOW + 20 * DAY, force=True, budget=0.0)
ok("a forced run with its own budget keeps the saved level, never climbs", S2["run"].get("lvl") == 2)
E.knob_state = lambda: {}
E.ap_knob_entries = lambda kst: []
calls = []


def _rows(st_, now, days):
    calls.append(1)
    return rows(before + after)


E._ap_real_rows = _rows
E._AP_SCORE_CACHE.update(at=0.0, key=None, val=None)
E.ap_scorecard({"lessons": {"log": list(step)}}, NOW)
E.ap_scorecard({"lessons": {"log": list(step)}}, NOW + 5)
ok("an equal state in a new dict is a cache hit (the bets are read once)", len(calls) == 1)
many = [{"kind": "step", "at": NOW - (40 - i) * DAY, "text": f"s{i}"} for i in range(30)]
E._AP_SCORE_CACHE.update(at=0.0, key=None, val=None)
v = E.ap_scorecard({"lessons": {"log": many}}, NOW)
ok("only the newest steps are scored", len(v["items"]) == E.AP_SCORE_MAX and v["items"][0]["text"] == "s29")
line = E._ap_score_line(4, -4.0, 4, 8.0, "x")
ok("the sentence reads in plain dollars", "$3.00 better" in line and "$12.00 ahead" in line)

# ---- the stepper can run on its own thread: knob_pass(tune=False) leaves it out, knob_tune_run is it alone
ran = []
E.knob_tune = lambda *a, **k: ran.append(1) or ["step said"]
E.knob_brake_pass = lambda now_=None: []
E.feed_resolve = lambda now_=None: None
E.sell_bar_tick = lambda now_=None: []
E.league_shadow_run = lambda now_=None: None
lines, _p = E.knob_pass(NOW, tune=False)
ok("knob_pass(tune=False) does not run the stepper", ran == [] and lines == [])
lines, _p = E.knob_pass(NOW)
ok("knob_pass() still runs it inline for any other caller", ran == [1] and lines == ["self-tuning step said"])
ok("knob_tune_run is the stepper alone", E.knob_tune_run(NOW) == ["self-tuning step said"] and ran == [1, 1])
E.knob_tune = lambda *a, **k: 1 / 0
ok("knob_tune_run never raises", E.knob_tune_run(NOW) == [])

# ---- the stepper's save never lands over a brake that tripped while it ran (it can now run for minutes on its own thread)
_b0 = E._knob_brake_sig({"brake": {}}, "nba")
_b1 = E._knob_brake_sig({"brake": {"nba": {"at": 5, "until": 9}}}, "nba")
ok("a league's brake entry changes the stepper's save signature", _b0 != _b1 and E._knob_brake_sig({}, "nba") == _b0
   and E._knob_brake_sig({"brake": {"nba": {"at": 5, "until": 9}}}, "nfl") == _b0)
_ks = src[src.index("def knob_tune(now=None"):src.index("def knob_brake_pass")]
ok("knob_tune compares the brake signature when it saves", _ks.count("_knob_brake_sig(") == 2)
