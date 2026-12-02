# CHECK: group=engine
# #816 / #817: the knob_tune put closure's hedge-cap wiring. A raise blocked at save time leaves the system cap unwritten,
# gives no "changed" note and no "stepped" log row, and writes a `blocked` knob_shadow row so the move log shows the attempt
# (#816, logging only). An expired league brake does not block a raise (#817). No network, no orders.
import os, tempfile, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SB_DIAL_FILE = os.path.join(E.HERE, "sb.json")
E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = dt.datetime.now(E.PACIFIC).timestamp()
E.CFG["knobs_live"] = True; E.KNOB_SWITCH["on"] = None
E._knob_rows = lambda now, deadline=None: {"replay": {}, "sl": {}, "sb": {}, "brk": {}, "hedge": {"all": []}, "feed": {}}
STEP = {"knob": "hedge_cap", "from": 100.0, "to": 110.0, "status": "stepped", "n": 40, "gain": 5.0, "share": 0.03,
        "band": 12, "t": 2.5, "new": 25, "hold": 1.0, "hold_n": 6, "say": "raised the hedge cap from 100 to 110"}
E.knob_cap_step = lambda rows, st, live, now: dict(STEP)
CAUT = {"n": 0, "after": None}


def cautious():
    CAUT["n"] += 1
    return CAUT["after"] is not None and CAUT["n"] > CAUT["after"]


E._knob_cautious = cautious


def run(after=None, brake=None, t=now):
    CAUT.update(n=0, after=after)
    E._knob_shadow_table()
    E.store_x("delete from knob_shadow")
    if os.path.exists(E.KNOBS_FILE):
        os.remove(E.KNOBS_FILE)
    if brake is not None:
        E._knob_save(lambda d: d.update(brake=brake))
    said = E.knob_tune(t, force=True)
    sys_cap = ((E.knob_state().get("settings") or {}).get("hedge_cap") or {}).get("system")
    rows = E.store_rows("select status, why from knob_shadow where knob='hedge_cap'")
    return said, sys_cap, rows


# 1. all clear: the raise is saved, noted and logged as stepped
said, cap, rows = run()
ok("1 all clear: the cap is raised, noted and logged stepped", cap == 110.0 and any(x.startswith("changed everyone: ") for x in said)
   and [r["status"] for r in rows] == ["stepped"], said, cap, rows)

# 2. the brake went cautious mid-run: nothing written, no changed note, no stepped row, one blocked row
said, cap, rows = run(after=1)
ok("2 blocked: the system cap is not written", cap is None, cap)
ok("2b blocked: no 'changed everyone' note, the plain left-as-it-was note instead",
   not any(x.startswith("changed everyone: ") for x in said) and any("hedge cap was left as it was" in x for x in said), said)
ok("2c blocked: no stepped row; a blocked row is in the move log (#816)",
   [r["status"] for r in rows] == ["blocked"] and "not saved" in (rows[0]["why"] or ""), rows)

# 3. an expired league brake does not block a raise (#817)
said, cap, rows = run(brake={"nba": {"at": now - 20 * 86400, "until": now - 60, "why": "old"}})
ok("3 expired brake: the raise is saved", cap == 110.0 and [r["status"] for r in rows] == ["stepped"], cap, rows)

# 3b. a live league brake means no raise is judged at all (the start-of-run check)
said, cap, rows = run(brake={"nba": {"at": now - 60, "until": now + 86400, "why": "x"}})
ok("3b live brake: no raise, no row", cap is None and rows == [], cap, rows)
