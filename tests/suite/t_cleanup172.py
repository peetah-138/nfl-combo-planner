# CHECK: group=engine
# Issue #172: small cleanups (no money behaviour): the force-off Undo refusal says so plainly, the LOSING early-cut window has plain words,
# the step log reads cleanly for a not-undone force-off entry, and the force-off pass never makes an empty `lat` for a group without one.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.CFG["loss_cut_default"] = False
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); HERE = tempfile.mkdtemp()
E.HERE = HERE
E.SMART_FILE = os.path.join(HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.KNOBS_FILE = os.path.join(HERE, "knobs.json"); E.MAIN_SAVED = os.path.join(HERE, "main.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
KF = E.KNOBS_FILE


def put_file(groups, marker=None):
    d = {"groups": groups, "brake": {}, "settings": {}}
    if marker is not None:
        d["lg265_loosen_ok"] = marker
    E.save_json(KF, d)
    E.KNOB_STATE_CACHE["d"] = None; E.LG_FORCE["at"] = -1e9


def step(**kw):
    return dict({"at": int(now - 5000), "knob": "sl_drop", "from": 0.20, "to": 0.15, "live": True, "prev_own": False}, **kw)


def tight(lat=True):
    """a tightening step (0.15 -> 0.20) that Undo would put back to the looser 0.15"""
    return {"nba": {"lv": {"sl_drop": 0.20}, "v": {"sl_drop": 0.20}, "lat": {"sl_drop": now - 100}, "lstep_at": now - 100,
                    "hist": [step(**{"from": 0.15, "to": 0.20, "prev_own": True, "at": int(now - 100), "revert": True})]}}


def grp(lat=True, hist=None):
    g = {"lv": {"sl_drop": 0.15}, "v": {"sl_drop": 0.15}, "hist": hist or [step()], "lstep_at": now - 5000}
    if lat:
        g["lat"] = {"sl_drop": now - 5000}
    return {"nba": g}


# ---- 1. the Undo refusal at the locked re-check names the force-off (Undo of a tightening would loosen)
put_file(tight(), marker=False)
real = E.lg_marker
E.lg_marker = lambda *a, **k: ("on", "")                 # the pre-check read an old "on"; the file says false by the time the lock is held
okc, msg = E.ap_undo(now + 10)
E.lg_marker = real
ok("a force-off set in the gap: Undo refused, and the message says loosening is turned off",
   okc is False and "loosening is turned off" in msg and "no longer where" not in msg)
ok("...and the value was not changed", E.knob_state()["groups"]["nba"]["lv"]["sl_drop"] == 0.20)
put_file(tight(), marker=None)
E.lg_marker = lambda *a, **k: ("on", "")
okc, msg = E.ap_undo(now + 10)
E.lg_marker = real
ok("control: with no force-off the same Undo works", okc is True)
put_file(tight(), marker=None)
st = E.knob_state()["groups"]["nba"]; st["lv"]["sl_drop"] = 0.18
E.save_json(KF, {"groups": {"nba": st}, "brake": {}, "settings": {}}); E.KNOB_STATE_CACHE["d"] = None
okc, msg = E.ap_undo(now + 10)
ok("control: a setting that really moved still says it is no longer where autopilot left it", okc is False and "no longer where autopilot left it" in msg)

# ---- 2. LOSING gets plain words in the status line
E.ECG_CACHE.update(at=now, v={"verdict": "FAILS", "n": 7, "need": 20, "leagues": {"nba": {"floor": 0.5, "by": {0.45: {"verdict": "STALE", "n": 30, "need": 20, "fresh": "LOSING"}}}}})
early = E._aps_lossguards(now, False)["early"]
ok("a LOSING window is named in plain words in the early-cut line", "average a loss" in early and "LOSING" not in early)
ok("a stale window with a losing recent run leads with the older record backing acting earlier",
   early.startswith("Early-cut check: The older record backs acting earlier, but in at least one league") and "so cutting early stays at 50% or later." in early)
ok("...and drops the old wording and the generic 'do not back' sentence", "so that holds it back" not in early and "do not back acting early" not in early)
ok("...in plain English: no dollar sign, no raw word LOSING or STALE", "$" not in early and "LOSING" not in early and "STALE" not in early)
E.ECG_CACHE.update(at=now, v={"verdict": "FAILS", "n": 7, "need": 20, "leagues": {"nba": {"floor": 0.5, "by": {
    0.45: {"verdict": "FAILS", "n": 30, "need": 20}, 0.40: {"verdict": "STALE", "n": 30, "need": 20, "fresh": "LOSING"}}}}})
early = E._aps_lossguards(now, False)["early"]
ok("an older window that is itself against keeps the plain sentence, then adds the losing-run one",
   "do not back acting early" in early and "The older record backs" not in early and early.endswith("so cutting early stays at 50% or later."))
E.ECG_CACHE.update(at=now, v={"verdict": "FAILS", "n": 7, "need": 20, "leagues": {"nba": {"floor": 0.5, "by": {0.45: {"verdict": "STALE", "n": 30, "need": 20, "fresh": "LOSING"}}}}})
E.ECG_CACHE.update(at=now, v={"verdict": "FAILS", "n": 7, "need": 20, "leagues": {"nba": {"floor": 0.5, "by": {0.45: {"verdict": "FAILS", "n": 30, "need": 20}}}}})
ok("no LOSING window: the line has no such sentence", "average a loss" not in E._aps_lossguards(now, False)["early"])

# ---- 3. the step log reads cleanly for a force-off entry that was not taken back
put_file(grp(hist=[step(forced_off=True)]), marker=False)
txt = [x["text"] for x in E.ap_knob_entries(E.knob_state())][0]
ok("not-undone force-off entry: ends cleanly with no appended text", txt.endswith("pts.") or txt.endswith("."))
ok("...and no trailing space", txt == txt.rstrip())
put_file(grp(hist=[step(forced_off=True, undone=True)]), marker=False)
ok("undone force-off entry still says it was taken back", "Taken back when you turned loosening off." in [x["text"] for x in E.ap_knob_entries(E.knob_state())][0])

# ---- 4. the force-off pass never makes an empty lat
put_file(grp(lat=False), marker=False)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("a group that had no lat does not gain an empty one", "lat" not in g and g["lv"]["sl_drop"] == 0.20 and g["lstep_at"] == now)
put_file(grp(lat=True), marker=False)
E.lg_force_off_pass(now)
ok("a group with a lat keeps it as it was", E.knob_state()["groups"]["nba"]["lat"] == {"sl_drop": now - 5000})
