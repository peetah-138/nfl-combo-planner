# CHECK: group=engine
# Issue #201 (Release 171 review follow-up): Pete's force-off of loss-guard loosening (`lg265_loosen_ok` false in combo_knobs.json) used to
# stop only NEW loosening. Now it also puts an already-loosened guard (sl_prog / sl_drop / sl_checks / sl_span / sl_gap) back: to its
# value from before the loosening (never past the registry's start), written through the same locked knob-file path, recorded in the step
# history in plain words, idempotent, fail closed, safe across the two engine copies, and never loosening anything. No calendar or clock.
import os, time, tempfile, importlib.util, json, threading
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")


def load():
    spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


E, E2 = load(), load()                                   # the watcher's and the web app's engine copies: two modules, one file on disk
E.CFG["loss_cut_default"] = False
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); HERE = tempfile.mkdtemp()
for m in (E, E2):
    m.HERE = HERE
    m.SMART_FILE = os.path.join(HERE, "smart.json"); m.SMART_CACHE["at"] = 0
    m.KNOBS_FILE = os.path.join(HERE, "knobs.json"); m.MAIN_SAVED = os.path.join(HERE, "main.json")
    m.SB_DIAL_FILE = os.path.join(HERE, "sb.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
K = E.KNOB_BY
KF = E.KNOBS_FILE


def reset(m=None):
    for mm in (m,) if m else (E, E2):
        mm.KNOB_STATE_CACHE["d"] = None
        mm.LG_FORCE["at"] = -1e9


def put_file(groups, marker=None, extra=None):
    d = {"groups": groups, "brake": {}, "settings": {}}
    if marker is not None:
        d["lg265_loosen_ok"] = marker
    d.update(extra or {})
    E.save_json(KF, d)
    reset()


def raw():
    return open(KF).read() if os.path.exists(KF) else None


def step(knob, frm, to, prev_own, at=None, **kw):
    return dict({"at": int(at or now - 5000), "knob": knob, "from": frm, "to": to, "live": True, "prev_own": prev_own}, **kw)


def loosened_drop(prev_own=False):
    """sl_drop went 20 -> 15 pts live; its trial is still being watched."""
    return {"nba": {"lv": {"sl_drop": 0.15}, "lat": {"sl_drop": now - 5000}, "v": {"sl_drop": 0.15},
                    "why": {"sl_drop": "words"}, "hist": [step("sl_drop", 0.20, 0.15, prev_own)], "lstep_at": now - 5000,
                    "lgu": {"knob": "sl_drop", "from": 0.20, "to": 0.15, "at": now - 5000}}}


# ---- 1. only an explicit false does anything (fail closed)
for label, mk in (("no marker", None), ("marker true", True), ("marker null", "null"), ("marker 'no' (not a yes/no)", "no"), ("marker 0", 0)):
    put_file(loosened_drop(), marker=None if mk is None else (None if mk == "null" else mk), extra={"lg265_loosen_ok": None} if mk == "null" else None)
    before = raw()
    out = E.lg_force_off_pass(now)
    ok(f"{label}: the pass does nothing and writes nothing", out == [] and raw() == before)
open(KF, "w").write("{not json"); reset()
before = raw()
ok("a damaged file: the pass does nothing and leaves it alone", E.lg_force_off_pass(now) == [] and raw() == before)
os.remove(KF); reset()
ok("no file at all: nothing to do", E.lg_force_off_pass(now) == [] and not os.path.exists(KF))

# ---- 2. force-off puts a self-loosened guard back (back to the value from before)
put_file(loosened_drop(prev_own=False), marker=False)
ok("setup: sl_drop is loosened and live reads 15 pts without the force-off's help", E.lg_loose_values(E.knob_state()) == [("nba", "sl_drop", 0.15)])
said = E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("sl_drop is back at its 20-point start (written as the value, its stamp left alone)", g["lv"]["sl_drop"] == 0.20 and g["v"]["sl_drop"] == 0.20 and g["lat"]["sl_drop"] == now - 5000)
ok("...the test value follows and the old reason words are gone", g["v"]["sl_drop"] == 0.20 and "sl_drop" not in g["why"])
ok("...its next step waits for new bets (last-step time moved)", g["lstep_at"] == now)
ok("...the watched trial is closed", g["lgu"].get("done") == "forced_off")
ok("...the loosening step is marked undone and forced off", g["hist"][0]["undone"] is True and g["hist"][0]["forced_off"] is True)
ok("...a plain-words history line was added", g["hist"][-1].get("forced_off") and g["hist"][-1].get("revert") and "turned loosening off" in g["hist"][-1]["why"])
ok("...it says what happened in plain English (league, setting, from, to, why), no dollars",
   len(said) == 1 and "back to" in said[0] and "turned loosening off" in said[0] and "$" not in said[0] and "NBA" in said[0].upper())
ok("...and Pete's force-off marker is still false", E.lg_marker()[0] == "off")
live_v = E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)
ok("live now reads the start for it", live_v[0] == 0.20)
ents = E.ap_knob_entries(E.knob_state())
ok("the step log (status view source) shows the revert in plain words",
   any("turned loosening off" in x["text"] and x["h"].get("forced_off") and not x["h"].get("undone") for x in ents)
   and any("Taken back when you turned loosening off" in x["text"] for x in ents))
ok("no step log text carries a balance", all("balance" not in x["text"].lower() for x in ents))
ok("the revert line is not something Undo offers (no loosening via Undo)", E.ap_knob_last(E.knob_state()) is None)

# ---- 3. idempotent
snap = raw()
ok("a second run finds nothing looser and writes nothing", E.lg_force_off_pass(now + 60) == [] and raw() == snap)
ok("the other engine copy is a no-op too", E2.lg_force_off_pass(now + 61) == [] and raw() == snap)

# ---- 4. it had its own value before: back to that exact value; a chain of kept steps goes back through all of them
put_file(loosened_drop(prev_own=True), marker=False)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("it had its own 20 before: it goes back to its own 20 (not popped)", g["lv"].get("sl_drop") == 0.20 and g["lat"]["sl_drop"] == now - 5000)
put_file({"nba": {"lv": {"sl_drop": 0.10}, "lat": {}, "v": {}, "hist": [step("sl_drop", 0.20, 0.15, False, now - 9000, undone=False),
                                                                        step("sl_drop", 0.15, 0.10, True, now - 5000)]}}, marker=False)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("two kept loosenings in a row (20 -> 15 -> 10): both taken back, to the value from before the first", g["lv"]["sl_drop"] == 0.20 and g["v"]["sl_drop"] == 0.20
   and all(h.get("forced_off") for h in g["hist"][:2]))
# a step the history has lost: never stop short of the start
put_file({"nba": {"lv": {"sl_prog": 0.40}, "lat": {}, "v": {}, "hist": []}}, marker=False)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("sl_prog at 40% with no history: back to its 50% start, never left under it", g["lv"]["sl_prog"] == 0.50)
put_file({"nba": {"lv": {"sl_prog": 0.40}, "lat": {}, "v": {}, "hist": [step("sl_prog", 0.45, 0.40, True)]}}, marker=False)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("a chain that ends still under the start (45% -> 40%, older step lost): goes to the 50% start, not to 45%", g["lv"]["sl_prog"] == 0.50)

# ---- 5. every loss guard, several groups at once; nothing tighter is touched; nothing else is touched
put_file({"nba": {"lv": {"sl_prog": 0.40, "sl_drop": 0.10, "sl_checks": 4, "sl_span": 210, "sl_gap": 270, "smart_floor": 1.5}, "lat": {}, "v": {}, "hist": []},
          "nfl": {"lv": {"sl_prog": 0.35, "sl_drop": 0.25}, "lat": {}, "v": {}, "hist": []},
          "all": {"lv": {"sl_prog": 0.60, "sl_drop": 0.30, "sl_gap": 150}, "lat": {}, "v": {}, "hist": []}}, marker=False)
ok("setup: sl_checks 4, sl_span 210 and sl_gap 270 / 150 are stricter than their starts with no loosening step behind them: nothing to take back",
   {(g_, n) for g_, n, _ in E.lg_loose_values(E.knob_state())} == {("nba", "sl_prog"), ("nba", "sl_drop"), ("nfl", "sl_prog")})
E.lg_force_off_pass(now)
st = E.knob_state()["groups"]
ok("sl_prog and sl_drop in nba back to their starts", st["nba"]["lv"]["sl_prog"] == 0.50 and st["nba"]["lv"]["sl_drop"] == 0.20)
ok("sl_prog in nfl (35%) back to 50%; its tighter sl_drop 25 pts is left alone", st["nfl"]["lv"]["sl_prog"] == 0.50 and st["nfl"]["lv"]["sl_drop"] == 0.25)
ok("'all': tighter 60%, 30 pts and a tighter sl_gap (150 s; stricter is lower) are left alone",
   st["all"]["lv"]["sl_prog"] == 0.60 and st["all"]["lv"]["sl_drop"] == 0.30 and st["all"]["lv"]["sl_gap"] == 150)
ok("tightened sl_checks / sl_span and the non-loss-guard smart_floor are untouched",
   st["nba"]["lv"]["sl_checks"] == 4 and st["nba"]["lv"]["sl_span"] == 210 and st["nba"]["lv"]["smart_floor"] == 1.5)
ok("nothing is looser than its start afterwards", E.lg_loose_values(E.knob_state()) == [])

# ---- 5b. a guard that loosened BACK TOWARD its start from a tightened value (still stricter than the start) is loosened too: it goes back
put_file({"nba": {"lv": {"sl_checks": 4, "sl_span": 210, "sl_gap": 270}, "lat": {}, "v": {},
                  "hist": [step("sl_checks", 5, 4, True, now - 300), step("sl_span", 240, 210, False, now - 200), step("sl_gap", 240, 270, True, now - 100)]}}, marker=False)
ok("setup: three tightened-then-loosened guards count as loosened", {n for _, n, _ in E.lg_loose_values(E.knob_state())} == {"sl_checks", "sl_span", "sl_gap"})
ok("...and the live path reads their pre-loosening values at once", E.knob_live_value("sl_checks", "nba", None, E.knob_state(), {}, now)[0] == 5
   and E.knob_live_value("sl_span", "nba", None, E.knob_state(), {}, now)[0] == 240 and E.knob_live_value("sl_gap", "nba", None, E.knob_state(), {}, now)[0] == 240)
E.lg_force_off_pass(now)
g = E.knob_state()["groups"]["nba"]
ok("sl_checks 4 -> back to 5, sl_span 210 -> 240, sl_gap 270 -> 240",
   g["lv"]["sl_checks"] == 5 and g["lv"].get("sl_span") == 240 and g["v"]["sl_span"] == 240 and g["lv"]["sl_gap"] == 240)
ok("...none of them went past a start", all(not E.knob_loosens(n, K[n]["start"], g["lv"].get(n, K[n]["start"])) for n in ("sl_checks", "sl_span", "sl_gap")))

# ---- 6. Pete turns loosening back on (or it was never off): nothing is reverted
put_file(loosened_drop(), marker=True)
ok("marker true: a loosened guard stays (the evidence unlock owns it again)", E.lg_force_off_pass(now) == [] and E.knob_state()["groups"]["nba"]["lv"]["sl_drop"] == 0.15)

# ---- 7. under the lock a stale decision never reverts: Pete turned it back on between the read and the write
put_file(loosened_drop(), marker=False)
real_loose = E.lg_loose_values
calls = {"n": 0}


def flip(st_):
    calls["n"] += 1
    if calls["n"] == 1:                                    # the pre-check read says "off, and something loose" ...
        r_ = real_loose(st_)
        d = json.load(open(KF)); d["lg265_loosen_ok"] = True; E.save_json(KF, d)   # ... then Pete turns it back on before the locked write
        return r_
    return real_loose(st_)
E.lg_loose_values = flip
try:
    out = E.lg_force_off_pass(now)
finally:
    E.lg_loose_values = real_loose
ok("flip to true between the check and the write: the locked re-check reverts nothing", out == [] and E.knob_state()["groups"]["nba"]["lv"]["sl_drop"] == 0.15
   and json.load(open(KF))["lg265_loosen_ok"] is True)

# ---- 8. the live path reads the start at once, before the revert is written (both engine copies), and only while the force-off holds
put_file(loosened_drop(), marker=False)
ok("force-off: live reads sl_drop 20 pts (engine copy 1)", E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.20)
ok("force-off: live reads sl_drop 20 pts (engine copy 2, same file)", E2.knob_live_value("sl_drop", "nba", None, E2.knob_state(), {}, now)[0] == 0.20)
put_file(loosened_drop(), marker=None)
ok("control, no marker: live reads the loosened 15 pts (so the clamp above came from the force-off)",
   E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.15)
put_file({"nba": {"lv": {"sl_drop": 0.25, "sl_prog": 0.60, "smart_floor": 1.5}, "lat": {}, "v": {}}}, marker=False)
ok("force-off never changes a tighter loss guard or another knob on the read path",
   E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.25 and E.knob_live_value("sl_prog", "nba", None, E.knob_state(), {}, now)[0] == 0.60
   and E.knob_live_value("smart_floor", "nba", None, E.knob_state(), {}, now)[0] == 1.5)
put_file(loosened_drop(), marker=False)
E.lg_force_off_now()
d = json.load(open(KF)); d["lg265_loosen_ok"] = True; E.save_json(KF, d); E.LG_FORCE["at"] = -1e9
ok("turning loosening back on is seen on the read path within a re-read (never sticks)", E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.15)
put_file(loosened_drop(), marker="maybe")
ok("a marker that is not a clear yes or no clamps too (fail closed)", E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.20)

# ---- 9. Undo can never loosen past the force-off
put_file({"nba": {"lv": {"sl_drop": 0.20}, "lat": {"sl_drop": now - 100}, "v": {"sl_drop": 0.20},
                  "hist": [step("sl_drop", 0.15, 0.20, True, now - 100, revert=True)]}}, marker=False)
okc, msg = E.ap_undo(now + 10)
ok("Undo of a (tightening) revert is refused while loosening is off, and the value stays",
   okc is False and "loosening is turned off" in msg and E.knob_state()["groups"]["nba"]["lv"]["sl_drop"] == 0.20)
put_file({"nba": {"lv": {"sl_drop": 0.20}, "lat": {"sl_drop": now - 100}, "v": {"sl_drop": 0.20},
                  "hist": [step("sl_drop", 0.15, 0.20, True, now - 100, revert=True)]}}, marker=None)
okc, msg = E.ap_undo(now + 10)
ok("control: with no force-off the same Undo works (so the refusal came from the force-off)", okc is True)

# ---- 10. the watcher's pass runs it (knob_pass), and the status view stops showing a loosened guard
put_file(loosened_drop(), marker=False)
lines, pushes = E.knob_pass(now, tune=False)
ok("knob_pass reverts it and says so in its log lines", any("back to" in m and "turned loosening off" in m for m in lines)
   and E.knob_state()["groups"]["nba"].get("lv", {}).get("sl_drop") == 0.20)
put_file(loosened_drop(), marker=False)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("the status view with the force-off does not list a loosened league", LG["state"] == "held" and LG["leagues"] == [])
put_file(loosened_drop(), marker=None)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("control: without it, the status view lists the loosened league", len(LG["leagues"]) == 1)

# ---- 11. the stepper cannot write a stale loosening back over the revert (its group signature changed), and a run after it loosens nothing
put_file(loosened_drop(), marker=False)
sig0 = E._knob_grp_sig(E.knob_state()["groups"]["nba"])
E.lg_force_off_pass(now)
ok("the revert changes the group's signature (a stepper save that began before it is skipped, as with Undo)", E._knob_grp_sig(E.knob_state()["groups"]["nba"]) != sig0)

# ---- 12. two engine copies and threads racing: exactly one writes the revert
for rnd in range(5):
    put_file(loosened_drop(), marker=False)
    outs, errs = [], []

    def run(m):
        try:
            outs.append(m.lg_force_off_pass(now))
        except Exception as e_:
            errs.append(e_)
    ts = [threading.Thread(target=run, args=(m,)) for m in (E, E2, E, E2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    g = E.knob_state()["groups"]["nba"]
    n_lines = sum(len(o) for o in outs)
    if n_lines != 1 or errs or len([h for h in g["hist"] if h.get("revert")]) != 1 or g["lv"].get("sl_drop") != 0.20:
        break
ok("4 racing runs across both engine copies (5 rounds): exactly one revert, one history line, no error", n_lines == 1 and not errs
   and len([h for h in g["hist"] if h.get("revert")]) == 1 and g["lv"].get("sl_drop") == 0.20)

# ---- 13. the backup copy (the Pi) never writes
put_file(loosened_drop(), marker=False)
E.ROLE_BACKUP = True
try:
    snap = raw()
    ok("the backup role writes nothing (its live path still clamps)", E.lg_force_off_pass(now) == [] and raw() == snap
       and E.knob_live_value("sl_drop", "nba", None, E.knob_state(), {}, now)[0] == 0.20)
finally:
    E.ROLE_BACKUP = False

# ---- 14. never loosens: the pass only ever moves a value toward (or onto) its start
import random
random.seed(7)
okall = True
for _ in range(60):
    groups = {}
    for g_ in ("nba", "nfl", "all"):
        lv = {}
        for n in E.KNOB_LOSS_GUARDS:
            if random.random() < 0.7:
                k = K[n]; vals = [k["min"] + i * k["step"] for i in range(int(round((k["max"] - k["min"]) / k["step"])) + 1)]
                lv[n] = random.choice(vals)
        groups[g_] = {"lv": lv, "lat": {}, "v": {}, "hist": []}
    before = {g_: dict(e["lv"]) for g_, e in groups.items()}
    put_file(groups, marker=False)
    E.lg_force_off_pass(now)
    for g_, e in E.knob_state()["groups"].items():
        for n, v in before[g_].items():
            nv = e["lv"].get(n, v)
            if E.knob_loosens(n, v, nv) or E.knob_loosens(n, K[n]["start"], nv):
                okall = False
ok("60 random states: no loss guard ever ends looser than it began or looser than its start", okall)

# ---- 15. (#201 review) the revert never changes which number is IN USE for the worse: a smart-table value with a newer stamp stays in force
def in_use(n, g_, smart):
    E.KNOB_STATE_CACHE["d"] = None
    return E.knob_live_value(n, g_, [g_], E.knob_state(), smart, now)[0]


for n_, lvv, frm_, smv, smk in (("sl_drop", 0.15, 0.20, 0.25, "sl_drop"), ("sl_prog", 0.40, 0.50, 0.60, "sl_prog")):
    smart = {"nba": {"sl_n": max(E.SL_MIN_N, 60), "sl_prog": 0.60, "sl_drop": 0.25, "sl_at": int(now - 3000)}}
    smart["nba"][smk] = smv
    put_file({"nba": {"lv": {n_: lvv}, "lat": {n_: now - 9000}, "v": {n_: lvv}, "lstep_at": now - 9000,
                      "hist": [step(n_, frm_, lvv, True, now - 9000)]}}, marker=False)
    b4 = in_use(n_, "nba", smart)
    E.lg_force_off_pass(now)
    af = in_use(n_, "nba", smart)
    ok(f"{n_}: with a newer stricter smart-table value the value in use is the same after the pass (never lower)", b4 == smv and af == b4)
    put_file({"nba": {"lv": {n_: lvv}, "lat": {n_: now - 1000}, "v": {n_: lvv}, "lstep_at": now - 1000,
                      "hist": [step(n_, frm_, lvv, True, now - 1000)]}}, marker=False)
    smart["nba"]["sl_at"] = int(now - 3000)
    b4 = in_use(n_, "nba", smart)
    E.lg_force_off_pass(now)
    af = in_use(n_, "nba", smart)
    ok(f"{n_}: its own newer loosened value in use reads the start at once (the clamp) and stays there after the pass", b4 == frm_ and af == frm_)
    put_file({"nba": {"lv": {n_: lvv}, "lat": {n_: now - 9000}, "v": {}, "hist": [step(n_, frm_, lvv, False, now - 9000)]}}, marker=False)
    smart["nba"][smk] = smv
    b4 = in_use(n_, "nba", smart)
    E.lg_force_off_pass(now)
    ok(f"{n_}: when it had no value of its own before, the revert still leaves the in-use value alone", in_use(n_, "nba", smart) == b4)

okall = True
random.seed(11)
for _ in range(80):
    groups, smart = {}, {}
    for g_ in ("nba", "nfl"):
        lv, lat = {}, {}
        for n in E.KNOB_LOSS_GUARDS:
            if random.random() < 0.7:
                k = K[n]; vals = [k["min"] + i * k["step"] for i in range(int(round((k["max"] - k["min"]) / k["step"])) + 1)]
                lv[n] = random.choice(vals); lat[n] = now - random.choice([100, 5000, 9000])
        groups[g_] = {"lv": lv, "lat": lat, "v": {}, "hist": []}
        smart[g_] = {"sl_n": random.choice([0, 80]), "sl_prog": random.choice([0.5, 0.6, 0.7]), "sl_drop": random.choice([0.15, 0.2, 0.25, 0.3]),
                     "sl_at": int(now - random.choice([50, 3000, 8000]))}
    put_file(groups, marker=False)
    pre = {(g_, n): in_use(n, g_, smart) for g_ in groups for n in ("sl_prog", "sl_drop", "sl_checks", "sl_span", "sl_gap")}
    E.lg_force_off_pass(now)
    for (g_, n), v0 in pre.items():
        v1 = in_use(n, g_, smart)
        if v0 is not None and v1 is not None and E.knob_loosens(n, v0, v1):
            okall = False
ok("80 random states with smart tables: the value IN USE never ends looser than it began", okall)

# ---- 16. the clamp's own error branch never loosens a tighter-than-start value
class Bad(dict):
    def get(self, *a):
        raise RuntimeError("x")


E.LG_FORCE["at"] = time.time(); E.LG_FORCE["off"] = True
ok("clamp error branch: sl_gap 200 (tighter than its 300 start) stays 200, never 300", E._lg_clamp("sl_gap", 200, Bad()) == 200)
ok("clamp error branch: sl_drop 15 pts (looser than its start) reads the start", E._lg_clamp("sl_drop", 0.15, Bad()) == 0.20)
reset()

# ---- 17. a knob-file save resets the 5-second force-off cache in the copy that wrote it
put_file(loosened_drop(), marker=None)
E.LG_FORCE["at"] = time.time(); E.LG_FORCE["off"] = False
E._knob_save(lambda d: d.__setitem__("lg265_loosen_ok", False))
ok("after a save the next read re-checks the marker (cache reset in the writing copy)", E.LG_FORCE["at"] < 0 and E.lg_force_off_now() is True)
reset()

# ---- 18. Undo's refusal is also checked inside the lock: a force-off set in the gap stops the Undo
put_file({"nba": {"lv": {"sl_drop": 0.20}, "lat": {"sl_drop": now - 100}, "v": {"sl_drop": 0.20},
                  "hist": [step("sl_drop", 0.15, 0.20, True, now - 100, revert=True)]}}, marker=None)
real = E.lg_marker
E.lg_marker = lambda: ("auto", "")            # the first check sees "not off", then Pete sets the force-off before the save
d_ = json.load(open(KF)); d_["lg265_loosen_ok"] = False; E.save_json(KF, d_); reset()
okc, msg = E.ap_undo(now + 10)
E.lg_marker = real
ok("a force-off set between the check and the save: the Undo does not loosen", okc is False and E.knob_state()["groups"]["nba"]["lv"]["sl_drop"] == 0.20)

# ---- 19. Pete's own "Reset to start" is never reverted (release 172 review): a reset entry is skipped in the history walk
def checks_group(hist, lv=3):
    return {"nba": {"lv": {"sl_checks": lv}, "lat": {"sl_checks": now - 100}, "v": {"sl_checks": lv}, "hist": hist}}


reset_line = {"at": int(now - 100), "knob": "sl_checks", "from": 4, "to": 3, "live": True, "reset": True}
ok("reset entry skipped: a reset 4 -> 3 at the start is not loosened, plan is None",
   E.lg_revert_plan(checks_group([reset_line])["nba"], "sl_checks", 3) is None)
ok("normal loosening step 4 -> 3 is still reverted to 4",
   E.lg_revert_plan(checks_group([step("sl_checks", 4, 3, True)])["nba"], "sl_checks", 3) == (4, [step("sl_checks", 4, 3, True)], False)
   or E.lg_revert_plan(checks_group([step("sl_checks", 4, 3, True)])["nba"], "sl_checks", 3)[0] == 4)
put_file(checks_group([reset_line]), marker=False)
before = json.load(open(KF))["groups"]["nba"]["lv"]["sl_checks"]
E.knob_pass(now + 10); E2.knob_pass(now + 11)
after = json.load(open(KF))["groups"]["nba"]
ok("reset, then loosening turned off: Pete's reset value is left alone by the force-off pass",
   before == 3 and after["lv"]["sl_checks"] == 3 and not any(h.get("forced_off") for h in after["hist"]) and E._lg_clamp("sl_checks", 3, after) == 3)
reset()

# ---- 20. the history walk is a run of adjacent loosening steps: a brake or a non-loosening latest step ends it (release 172 money review)
def hs(knob, frm, to, **kw):
    return dict({"at": int(now - 900), "knob": knob, "from": frm, "to": to, "live": True}, **kw)


brake_line = {"at": int(now - 800), "knob": "*", "brake": True, "live": True}
histA = [hs("sl_prog", 0.50, 0.55), hs("sl_prog", 0.55, 0.50), brake_line, brake_line, hs("sl_prog", 0.50, 0.45)]
planA = E.lg_revert_plan({"hist": histA}, "sl_prog", 0.45)
ok("scenario A (brake between steps): 0.45 goes back to 0.50, not to the older 0.55", planA is not None and planA[0] == 0.50)
histA2 = [hs("sl_prog", 0.45, 0.50), brake_line, hs("sl_prog", 0.50, 0.45)]
ok("a brake ends the walk: an older step behind it is not linked", len(E.lg_revert_plan({"hist": histA2}, "sl_prog", 0.45)[1]) == 1)
histB = [hs("sl_drop", 0.35, 0.30), hs("sl_drop", 0.25, 0.30)]
ok("scenario B (latest step tightened 0.25 -> 0.30): an older 0.35 -> 0.30 loosening is not linked, guard 0.30 is just looser than start? no, stays",
   E.lg_revert_plan({"hist": histB}, "sl_drop", 0.30) is None or E.lg_revert_plan({"hist": histB}, "sl_drop", 0.30)[0] != 0.35)
histB2 = [hs("sl_drop", 0.35, 0.30), hs("sl_drop", 0.20, 0.30)]
ok("a latest step that is not a loosening ends the walk (older 0.35 -> 0.30 never moves the guard to 0.35)",
   (E.lg_revert_plan({"hist": histB2}, "sl_drop", 0.30) or (None,))[0] != 0.35)
ok("entries of other guards and undone entries are skipped, not stops",
   E.lg_revert_plan({"hist": [hs("sl_checks", 4, 3), hs("sl_prog", 0.50, 0.45, undone=True), hs("sl_prog", 0.50, 0.45)]}, "sl_prog", 0.45)[0] == 0.50)
# idempotent: applying the plan, then planning again from the new value with the revert line appended, is a no-op
planC = E.lg_revert_plan({"hist": [hs("sl_gap", 240, 270), hs("sl_gap", 270, 300)]}, "sl_gap", 300)
ok("scenario C: sl_gap 300 goes back to 240 in one pass (chain of two)", planC[0] == 240 and len(planC[1]) == 2)
ok("a second pass from the reverted value is a no-op",
   E.lg_revert_plan({"hist": [hs("sl_gap", 240, 270, undone=True), hs("sl_gap", 270, 300, undone=True),
                              hs("sl_gap", 300, 240, revert=True)]}, "sl_gap", 240) is None)

# randomized property: the plan never loosens, and re-planning after applying it (steps marked undone, revert line added) changes nothing
import random
rng = random.Random(172)
okr, n_rev = True, 0
for _ in range(1500):
    name = rng.choice(["sl_prog", "sl_drop", "sl_checks", "sl_span", "sl_gap"])
    st = K[name]["start"]
    vals = {"sl_prog": [0.35, 0.40, 0.45, 0.50, 0.55, 0.60], "sl_drop": [0.10, 0.15, 0.20, 0.25, 0.30, 0.35],
            "sl_checks": [3, 4, 5, 6], "sl_span": [180, 210, 240, 300, 360], "sl_gap": [120, 180, 240, 300, 360]}[name]
    hist, c = [], rng.choice(vals)
    for _s in range(rng.randint(0, 9)):
        r = rng.random()
        if r < 0.15:
            hist.append(dict(brake_line)); c = st
        elif r < 0.25:
            hist.append(hs(name, c, st, reset=True)); c = st
        else:
            n = rng.choice(vals)
            hist.append(hs(name, c, n, undone=rng.random() < 0.1)); c = n
    p1 = E.lg_revert_plan({"hist": hist}, name, c)
    if p1 is None:
        continue
    n_rev += 1
    tgt, chain, _cl = p1
    if E.knob_loosens(name, c, tgt) or tgt == c:
        okr = False
    for h in chain:
        h["undone"] = True
    hist2 = hist + [hs(name, c, tgt, revert=True)]
    if E.lg_revert_plan({"hist": hist2}, name, tgt) is not None:
        okr = False
ok("1500 random histories: the plan is always stricter and a second pass is a no-op (%d reverts planned)" % n_rev, okr and n_rev > 50)

# ---- 21. two loosened guards in one league, history at the 12-line cap: the first revert's new line pushes out the only line that made the
#          second guard loosened. Every plan is made first, so nothing raises and the other revert is still saved.
fill = [{"at": int(now - 3000 + i), "knob": "sl_checks", "from": 4, "to": 5, "live": False} for i in range(9)]
cap_hist = [step("sl_span", 210, 180, True, now - 4000)] + fill + [step("sl_prog", 0.50, 0.45, True, now - 2000), step("sl_prog", 0.45, 0.40, True, now - 1000)]
put_file({"nba": {"lv": {"sl_span": 180, "sl_prog": 0.40}, "lat": {"sl_span": now - 4000, "sl_prog": now - 1000},
                  "v": {"sl_span": 180, "sl_prog": 0.40}, "hist": cap_hist}}, marker=False)
ok("cap scenario setup: history is exactly 12 lines", len(cap_hist) == 12)
said = E.lg_force_off_pass(now + 10)
g_ = json.load(open(KF))["groups"]["nba"]
ok("history at the 12-line cap: the pass does not raise and saves the sl_prog revert (0.40 back to 0.50)", g_["lv"]["sl_prog"] == 0.50 and len(said) >= 1)
ok("history at the 12-line cap: a second pass is a no-op", E.lg_force_off_pass(now + 20) == [] and json.load(open(KF))["groups"]["nba"] == g_)
reset()
