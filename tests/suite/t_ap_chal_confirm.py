# CHECK: group=engine
# Autopilot forward confirmation (veto-only): a step the evidence gate passed is taken only when the saved paper challenger for
# that same change also backed it over the last month (enough days, positive total, newest slice agrees). It can only remove a step,
# fails closed on thin or unreadable data, and has a kill switch (chal_confirm) and the per-setting freeze. Runs the real
# fal_tick -> _fal_plan -> _fal_apply path; only ap_gate (tested elsewhere) is pinned to "passed". Kalshi is fake.
import os, tempfile, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = dt.datetime.now(E.PACIFIC).timestamp()
DAY = 86400
ROWS = []


def passes(rs, v):
    return [r["at"] < v for r in rs]


def load(rec, now):
    return {"open_slots": list(ROWS)}, passes


E.AP_REG.clear()
E.ap_register("open", E.FAL_NAMES["open"], load, E._fal_min_n, E._fal_val_text, E.FAL["open"], E.FAL_START["open"], -1)
E.ap_gate = lambda rec, key, rs, passes_, cur, new, since, clv=None: (True, {"band": 0.1, "gain": 5.0, "hold_n": 40, "hold": 3.0}, 1.0)
GATE_CALLS = []


def reset(**extra):
    E.store_x("delete from ap_chal", ())
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update(on=True, gate="passed", **extra))


def tick(at=NOW):
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def lessons():
    return E.fa_state().get("lessons") or {}


def cur():
    return E._fal_cur(E._fal_vals(E.fa_state())[0], "open_slots")


def log_kinds():
    return [e.get("kind") for e in lessons().get("log") or []]


def seed(variant, val, base, nets, diff_n=3, start=1):
    """one ap_chal row per day, oldest first, ending `start` days ago"""
    n = len(nets)
    for i, net in enumerate(nets):
        d = E._panel_day(NOW - (start + n - 1 - i) * DAY)
        E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (d, "open", "open_slots", variant, val, base, 6, diff_n, net, 6.0, NOW))


reset()
base = cur()
tight, loose = base - 1, base + 1
# find which way the stepper goes with the gate passed and nothing to confirm it
E.ap_chal_pass(E.fa_state(), NOW, force=True)   # real recorder over empty rows: nothing useful saved
tick()
ok("empty paper record: step vetoed (fail closed), value unchanged", cur() == base and "step" not in log_kinds())
ok("the veto is logged in plain English", any(e.get("kind") == "veto" and "paper check" in e["text"] and "$" not in e["text"].split("paper check")[0] for e in lessons().get("log") or []))

# discover the direction and value the planner proposes (the nochg/veto note names it); use the real plan
plan = E._fal_plan(E.fa_state(), NOW)
v =[x for x in plan.get("vetoes") or [] if x["rec"] == "open"]
ok("plan reports the vetoed step", len(v) == 1)
var, to, frm = v[0]["dir"], v[0]["to"], v[0]["from"]
ok("plan: nothing to apply when vetoed", not [a for a in plan["actions"] if a.get("do") == "step"])

# thin data: 3 good days is not enough
reset(); seed(var, to, frm, [2.0, 2.0, 2.0])
tick()
ok("thin paper data (3 of 7 days) vetoes", cur() == frm and "step" not in log_kinds())
ok("thin veto says how many days it had", any(e.get("kind") == "veto" and "only 3" in e["text"] for e in lessons().get("log") or []))

# confirmed: 10 good days, newest agree
reset(); seed(var, to, frm, [1.5] * 10)
tick()
ok("confirmed step goes through", cur() == to and "step" in log_kinds())
ok("step wording says the paper check agreed", any(e.get("kind") == "step" and "paper check backed it" in e["text"] for e in lessons().get("log") or []))
ok("evidence marks gate+chal", any((e.get("ev") or {}).get("via") == "gate+chal" for e in lessons().get("log") or [] if e.get("kind") == "step"))

# the paper rows saved by the real recorder confirm the same way (key/value/base line up end to end)
reset()
E.store_x("delete from ap_chal", ())
seed(var, to + 0.0, frm + 0.0, [1.0] * 8)
rows = E.store_rows("select key,val,base from ap_chal where variant=?", (var,))
ok("recorder row shape matches what the confirm reads", bool(rows) and rows[0]["key"] == "open_slots")

# disagreeing newest 30%: positive overall, newest days negative
reset(); seed(var, to, frm, [3.0] * 7 + [-1.0] * 3)
tick()
ok("newest 30% disagrees: vetoed", cur() == frm and "step" not in log_kinds())
ok("disagree veto logged", any(e.get("kind") == "veto" and "did not back" in e["text"] for e in lessons().get("log") or []))

# total negative
reset(); seed(var, to, frm, [-1.0] * 10)
tick()
ok("negative total: vetoed", cur() == frm and "step" not in log_kinds())

# mostly down days with one big win: share rule
reset(); seed(var, to, frm, [-0.1] * 7 + [5.0, 0.1, 0.1])
tick()
ok("up on too few days: vetoed", cur() == frm and "step" not in log_kinds())

# a different value (stale paper row for another change) does not confirm
reset(); seed(var, to + 5, frm, [1.5] * 10)
tick()
ok("paper rows for a different change do not confirm", cur() == frm and "step" not in log_kinds())

# old days outside the month do not count
reset(); seed(var, to, frm, [1.5] * 10, start=45)
tick()
ok("paper days older than the window do not count", cur() == frm and "step" not in log_kinds())

# exception: fails closed
reset(); seed(var, to, frm, [1.5] * 10)
_sr = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    tick()
    ok("exception in the confirm: no step, no crash", cur() == frm and "step" not in log_kinds())
except Exception:
    ok("exception in the confirm: no step, no crash", False)
E.store_rows_strict = _sr
okc, info = E.ap_chal_confirm("open", "open_slots", var, frm, to, NOW, E.fa_state())
ok("confirm helper never raises and is ok on good data", okc)
_db = E.STORE["db"]
E.STORE["db"] = None
okc, info = E.ap_chal_confirm("open", "open_slots", var, frm, to, NOW, E.fa_state())
ok("no history store: fail closed", not okc)
E.STORE["db"] = _db

# kill switch: back to the old behaviour (gate alone decides)
reset(chal_confirm=False)
tick()
ok("kill switch off: gate-only step goes through with no paper data", cur() == to and "step" in log_kinds())
ok("kill switch off: no veto logged", "veto" not in log_kinds())
okc, info = E.ap_chal_confirm("open", "open_slots", var, frm, to, NOW, {"chal_confirm": False})
ok("kill switch honoured by the helper", okc and info.get("off"))
okc, info = E.ap_chal_confirm("open", "open_slots", var, frm, to, NOW, {"chal_confirm": True})
ok("explicit True keeps it on (and thin data vetoes)", not okc)

# freeze: no step even when confirmed
reset(); seed(var, to, frm, [1.5] * 10)
E._fa_update(lambda s: s.setdefault("lessons", {}).setdefault("frozen", {}).update({"open_slots": {"at": NOW}}))
tick()
ok("frozen setting: no step even when confirmed", cur() == frm and "step" not in log_kinds())

# veto-only: a confirmed paper record never adds a step the gate did not pass
reset(); seed(var, to, frm, [1.5] * 10)
E.ap_gate = lambda rec, key, rs, passes_, cur_, new, since, clv=None: (False, {"band": 0, "gain": 0.0, "hold_n": 0, "hold": 0.0}, 0.0)
tick()
ok("gate says no: a confirming paper record adds no step", cur() == frm and "step" not in log_kinds())

# a veto is logged once a day, not every tick
E.ap_gate = lambda rec, key, rs, passes_, cur_, new, since, clv=None: (True, {"band": 0.1, "gain": 5.0, "hold_n": 40, "hold": 3.0}, 1.0)
reset()
tick(); tick(NOW + 600)
ok("same veto is logged once a day", log_kinds().count("veto") == 1)
