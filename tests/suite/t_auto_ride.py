# CHECK: group=engine
# Full auto adjusts "Let it ride" (ride_auto). Pete's five-detent slider stays the starting point and the outer fence; full auto keeps one
# multiplier per league (0.75 to 1.4 in 0.05 notches, 1.0 = exactly the slider) and moves it through the shared evidence gate: at most one
# notch a week, never past the detents one step either side of his slider, never while the brake is cautious in the loosening direction,
# with freeze, Undo and a kill switch (`ride_auto`). 'Ride it out', Smart sell and Auto cash-out are Pete's alone and never touched. With no
# evidence nothing changes. The real fal_tick -> _fal_plan -> _fal_apply path on the real gate; only the replay (what a notch would have done
# to each past bet) and Kalshi are fake. The step log and every card line carry no dollar amounts.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.ap_chal_pass(E.fa_state(), time.time(), force=True)   # creates the paper table
E.MAIN_SAVED = os.path.join(E.HERE, "no_such_saved.json")        # the shared-settings file the kill switch also reads: none here
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = 86400
KEY = "ride:nba"
TKS = ["KXNBAGAME-26NOV20DALNYG-DAL"]
WORLD = {"w": 1.0}                    # +1: a bigger multiple (sells sooner) would have helped; -1: a smaller one would have
GATE = {"rows": 120}                  # how many settled bets the fake loader hands the gate
CALLS = []


class Passes:
    """The fake replay: moving a -> b changes each bet's result by 20 x (b - a) x WORLD. +1 per bet for a 0.05 notch tighter in a +1 world."""
    def ds(self, rs, a, b):
        CALLS.append((round(a, 4), round(b, 4)))
        return [(r["k"], (b - a) * 20.0 * WORLD["w"], r["s"]) for r in rs]


def fake_load(rec, now):
    n = GATE["rows"]
    if n <= 0 or E._ride_idx(E.CFG.get("ride", 2)) not in E.RIDE_LAM:
        return {}, Passes()
    return {KEY: [{"k": NOW - (n - i) * DAY * 0.4, "d": 1.0, "s": 5.0} for i in range(n)]}, Passes()


E._ride_load = fake_load


def setcfg(ride=2, smart=True, auto=True):
    E.CFG["ride"], E.CFG["smart_sell"], E.CFG["ride_auto"] = ride, smart, auto
    E.ride_cache_clear()


def reset(world=1.0, ride=2, rows=120):
    WORLD["w"], GATE["rows"] = world, rows
    del CALLS[:]
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.store_x("delete from ap_chal", ())
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    setcfg(ride)
    E._fa_update(lambda s: s.update(on=True, gate="passed"))


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return lessons().get("vals") or {}


def mult():
    return vals().get(KEY)


def kinds():
    return [e.get("kind") for e in lessons().get("log") or []]


def ride_log():
    return [e for e in lessons().get("log") or [] if "ride" in json.dumps(e).lower() or KEY in json.dumps(e)]


def learned(v, idx=2, since=NOW - 30 * DAY, stepped=None, **extra):
    L = {"vals": {KEY: v}, "since": {KEY: since}, "ride_idx": idx}
    if stepped is not None:
        L["steps"] = {"ride": stepped}
    E._fa_update(lambda s: s.update(lessons=L, on=True, **extra))
    E.ride_cache_clear()


def chal():
    E.ap_chal_pass(E.fa_state(), NOW, force=True)


def tick(at=NOW):
    chal()
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    r = E.fal_tick(E.fa_state(), at, lambda *a: None)
    E.ride_cache_clear()
    return r


def gone(s):
    return "$" not in s


# 0. registered, start 1.0, 0.05 notch, 0.75 to 1.4, tighter = bigger, on the shared gate, on by default
b = E.AP_REG["ride"]
ok("registered on the shared gate: start 1.0, bounds 0.75 to 1.4, a 0.05 notch, bigger = tighter",
   b["start"] == 1.0 and b["bounds"]["lo"] == 0.75 and b["bounds"]["hi"] == 1.4 and abs(b["bounds"]["step"] - 0.05) < 1e-12 and b["sign"] == 1)
ok("the kill switch ships ON and is a shared setting the watcher syncs", E.CFG.get("ride_auto") is True and "ride_auto" in E.SHARED_KEYS)
ok("every prefixed record type is registered (the known-record list ties to AP_REG)", all(r in E.AP_REG for r in E._FAL_KNOWN_RECS if r != "timing"))
ok("clamp holds the range and a clean two-decimal number", E.ap_clamp("ride", 9) == 1.4 and E.ap_clamp("ride", 0.1) == 0.75 and E.ap_clamp("ride", 1.07) == 1.07 and E.ap_clamp("ride", True) is None and E.ap_clamp("ride", float("nan")) is None)

# 1. the slider's own scale and how it reads with no evidence: identical to today
setcfg(2)
ok("no evidence: ride_lam is exactly the slider's scale for every detent, with or without tickers",
   all((E.CFG.update(ride=i) or E.ride_cache_clear() or True) and E.ride_lam() == E.RIDE_LAM[i] and E.ride_lam(TKS) == E.RIDE_LAM[i]
       and E.ride_lam(TKS, single=True) == E.RIDE_LAM[i] for i in range(4)))
setcfg(4)
ok("'Ride it out' has no scale, with or without tickers", E.ride_lam() is None and E.ride_lam(TKS) is None)
setcfg(2)
ok("no evidence: the multiplier is 1.0 and exit_settings is the slider's", E.ride_mult(TKS) == 1.0
   and abs(E.exit_settings(TKS)["lam_mult"] - E.smart_params(TKS)["lam"] * E.RIDE_LAM[2]) < 1e-9)
learned(1.1)
ok("the slider's bankroll multiple (ride_level) stays the detent's own whatever full auto holds", E.ride_level() == E.RIDE[2])
setcfg(2)

# 2. migration of an old saved value to the matching detent
mig = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4), ("3", 3), (2.6, 3), (1.4, 1), (9, 4), (-2, 0), (True, 2), (None, 2), ("junk", 2), (float("nan"), 2), (float("inf"), 2)]
bad = [(k, E._ride_idx(k), v) for k, v in mig if E._ride_idx(k) != v]
ok("an old or odd saved Let it ride value lands on the matching detent" + (f" {bad}" if bad else ""), not bad)
E.CFG["ride"] = "3"
ok("an old text number still reads as its detent through ride_lam", E.ride_lam() == E.RIDE_LAM[3])
E.CFG["ride"] = 2

# 3. a stored multiplier is live only when every gate is on and it was learned for THIS slider detent
reset()
learned(1.1)
ok("a stored 1.1 for this slider changes ride_lam (positive control)", abs(E.ride_lam(TKS) - 1.1 * E.RIDE_LAM[2]) < 1e-9
   and abs(E.ride_mult(TKS) - 1.1) < 1e-9)
ok("... and the exit_settings scale", abs(E.exit_settings(TKS)["lam_mult"] - E.smart_params(TKS)["lam"] * 1.1 * E.RIDE_LAM[2]) < 1e-9)
ok("... but only for that league", E.ride_mult(["KXNHLGAME-26NOV20BOSNYR-BOS"]) == 1.0)
ok("the base (no tickers) is always the slider's own scale", E.ride_lam() == E.RIDE_LAM[2])
learned(1.1, idx=3)
ok("learned for a different slider position: exactly 1.0", E.ride_mult(TKS) == 1.0 and E.ride_lam(TKS) == E.RIDE_LAM[2])
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 1.1}, "since": {KEY: NOW}})); E.ride_cache_clear()
ok("learned with no slider position on record: exactly 1.0", E.ride_mult(TKS) == 1.0)
learned(1.1); E._fa_update(lambda s: s.update(on=False)); E.ride_cache_clear()
ok("full auto off: exactly 1.0", E.ride_mult(TKS) == 1.0)
learned(1.1); setcfg(2, auto=False)
ok("kill switch off: exactly 1.0 and the saved value is ignored, not a blocker", E.ride_mult(TKS) == 1.0 and E._fal_vals(E.fa_state())[1] is None
   and E._fal_vals(E.fa_state())[0] is not None)
setcfg(2, smart=False); learned(1.1)
ok("Smart sell off: exactly 1.0", E.ride_mult(TKS) == 1.0)
setcfg(4); learned(1.1, idx=4)
ok("'Ride it out': no scale at all, whatever is saved", E.ride_lam(TKS) is None and E.ride_mult(TKS) == 1.0)
setcfg(2); learned(1.1)
for junk in (float("nan"), float("inf"), 5.0, 0.1, "1.1", True, None):
    E._fa_update(lambda s, j=junk: s["lessons"]["vals"].update({KEY: j})); E.ride_cache_clear()
    ok(f"a malformed saved value ({junk!r}) reads as exactly 1.0 and never raises", E.ride_mult(TKS) == 1.0 and E.ride_lam(TKS) == E.RIDE_LAM[2])
# read-time clamp: a value outside Pete's one-step fence is pulled back inside it, whatever got saved
setcfg(3); learned(1.4, idx=3)
ok("read-time clamp: a Bold slider with a stored 1.4 reads at the Bold fence (1.3), never beyond",
   abs(E.ride_mult(TKS) - 1.3) < 1e-9 and E.ride_lam(TKS) <= max(E.RIDE_LAM[j] for j in (2, 3)) + 1e-9)
setcfg(0); learned(0.8, idx=0)
ok("read-time clamp: a Cautious slider with a stored 0.8 reads at its fence (0.9)", abs(E.ride_mult(TKS) - 0.9) < 1e-9)

# 4. bounds: never more aggressive or more cautious than the detents one step either side of the slider
want = {0: (0.9, 1.0), 1: (0.85, 1.15), 2: (0.75, 1.2), 3: (1.0, 1.3)}
ok("bounds per detent are the range of the neighbouring detents' scales, rounded inward", all(E.ride_bounds(i) == w for i, w in want.items()) and E.ride_bounds(4) is None)
okb = True
for i in range(4):
    lo, hi = E.ride_bounds(i)
    near = [E.RIDE_LAM[j] for j in (i - 1, i, i + 1) if j in E.RIDE_LAM]
    okb = okb and min(near) - 1e-9 <= lo * E.RIDE_LAM[i] and hi * E.RIDE_LAM[i] <= max(near) + 1e-9 and lo <= 1.0 <= hi
ok("the multiplied scale never leaves the neighbouring detents' range, and the slider itself is always allowed", okb)
ok("the knob product band is part of the bounds: a very cautious league's smart_lam shrinks the room",
   E.ride_bounds(2, 2.0)[1] <= 1.0 and E.ride_bounds(2, 0.5)[0] >= 1.0 and E.ride_bounds(2, 1.0) == (0.75, 1.2))
ok("a junk smart_lam ratio falls back to 1.0", E.ride_bounds(2, float("nan")) == (0.75, 1.2) and E.ride_bounds(2, -3) == (0.75, 1.2))

# 5. the plain label
ok("labels: the slider's own name at 1.0, '+' a bit more cautious, '-' a bit bolder",
   E.ride_label(2, 1.0) == "Balanced" and E.ride_label(1, 1.05) == "Steady+" and E.ride_label(2, 0.9) == "Balanced-"
   and E.ride_label(2, 1.2) == "Steady" and E.ride_label(9, 1.0) == "Balanced" and E.ride_label(2, "x") == "Balanced")

# 6. moves: one notch either side, inside the fence, nothing when outside it
setcfg(2)
ok("moves from the start: one notch tighter and one looser", sorted(E._fal_moves("ride", 1.0)) == [("looser", 0.95), ("tighter", 1.05)])
ok("moves never leave Balanced's fence (0.75 to 1.2): only a step back at the top, only a step up at the bottom, nothing from outside it",
   [d for d, v in E._fal_moves("ride", 1.2)] == ["looser"] and [d for d, v in E._fal_moves("ride", 0.75)] == ["tighter"]
   and E._fal_moves("ride", 1.4) == [] and E._fal_moves("ride", 0.7) == [])
setcfg(3)
ok("at a Bold slider the fence stops the move at 1.3 (only a step back is offered); a value outside the fence offers nothing",
   [v for d, v in E._fal_moves("ride", 1.3)] == [1.25] and E._fal_moves("ride", 1.35) == [] and [d for d, v in E._fal_moves("ride", 1.0)] == ["tighter"])
setcfg(4)
ok("on 'Ride it out' there is nothing to move", E._fal_moves("ride", 1.0) == [])
setcfg(2)

# 7. no evidence, no step; the fake replay is called only with whole notches
reset(rows=0)
ok("no rows at all: nothing changes", (tick() or True) and vals() == {} and E.ride_mult(TKS) == 1.0)
reset(rows=12)
ok("thin evidence: no step", (tick() or True) and vals() == {})
reset(world=0.0)
ok("a flat world (a notch changes nothing): no step", (tick() or True) and vals() == {})

# 8. a step: tighter on evidence, one notch, in plain words with no dollars
reset(world=1.0)
ok("tighter evidence: exactly one 0.05 notch from 1.0", tick() is not None and mult() == 1.05 and "step" in kinds())
st1 = [e for e in lessons()["log"] if e.get("kind") == "step" and KEY in json.dumps(e)][-1]
ok("the step is stamped with the slider detent it was learned for", lessons().get("ride_idx") == 2)
ok("the step's log line and evidence carry no dollars and no money fields", gone(json.dumps(st1)) and not ({"gain", "hold", "lb", "net"} & set(st1.get("ev") or {})))
ok("the step's evidence keeps only the band, from, to and borrow", st1.get("ev") == {"band": 84, "from": 1.0, "to": 1.05, "borrow": False}
   or set(st1.get("ev") or {}) == {"band", "from", "to", "borrow"})
ok("the log line says it in plain words", "Let it ride" in st1["text"] or "ride" in st1["text"].lower())
ok("one step a week: a second tick a day later does nothing", (tick(NOW + DAY) or True) and mult() == 1.05)
ok("the live scale now includes the multiplier", abs(E.ride_lam(TKS) - 1.05 * E.RIDE_LAM[2]) < 1e-9)
ok("the whole card and the progress rows carry no dollars while only Let it ride has moved",
   gone(json.dumps(E.fal_view(E.fa_state()), default=str)) and gone(json.dumps(E.fal_progress(E.fa_state(), NOW), default=str)))
ok("the paper line leaves Let it ride out of its dollar figures (the paper record still backs the step)",
   all(r["rec"] != "ride" for r in E.ap_chal_view(NOW)["recs"]) and E.store_rows("select count(*) n from ap_chal where rec='ride'", ())[0]["n"] > 0)

# 9. a step is watched until its new bets come in; the next notch needs its own evidence (#189: no calendar)
reset(world=1.0); tick()
ok("first step taken", mult() == 1.05)
E._fa_update(lambda s: s["lessons"]["steps"].update({"ride": NOW - 3 * DAY})); E.ride_cache_clear()
ok("three days later: still waiting", (tick(NOW) or True) and mult() == 1.05)
E._fa_update(lambda s: (s["lessons"]["steps"].update({"ride": NOW - 8 * DAY}), s["lessons"]["since"].update({KEY: NOW - 30 * DAY}), s["lessons"].pop("last", None))); E.ride_cache_clear()
E.store_x("delete from ap_chal", ())                      # the paper days rebuilt at the new value (older paper days keep the value they were written at)
ok("eight days later: the next notch", (tick(NOW) or True) and mult() == 1.1)
reset(world=1.0); learned(1.1, stepped=NOW - 8 * DAY)
tick()
ok("never two notches in one look", mult() == 1.15)

# (#189) evidence pacing on its own (no step is being watched): no bets settled since the last notch, strong evidence still waits
reset(world=1.0); learned(1.0, since=NOW + DAY, stepped=NOW - 3 * DAY)
tick()
ok("no settled bets since the last notch, nothing being watched: still no step", mult() == 1.0 and E._fal_plan(E.fa_state(), NOW)["status"]["ride"]["note"].startswith("waiting for "))
reset(world=1.0); learned(1.0, stepped=NOW - 8 * DAY)
tick()
ok("plenty of new settled bets since the last notch: the same evidence steps", mult() == 1.05)

# 10. loosening toward a bolder setting; both directions are judged on evidence
reset(world=-1.0)
ok("looser evidence from the start: one notch bolder (0.95)", (tick() or True) and mult() == 0.95)
reset(world=-1.0); learned(1.1, stepped=NOW - 30 * DAY)
ok("looser evidence from a tighter value: back one notch", (tick() or True) and mult() == 1.05)

# 11. Pete's fence: never past the detents one step either side of his slider
for idx, (lo, hi) in want.items():
    reset(world=1.0, ride=idx); learned(hi, idx=idx, stepped=NOW - 30 * DAY)
    tick()
    ok(f"slider {E.RIDE_NAMES[idx]}: already at the fence ({hi}) with more cautious evidence: no step past it", mult() == hi)
    reset(world=-1.0, ride=idx); learned(lo, idx=idx, stepped=NOW - 30 * DAY)
    tick()
    ok(f"slider {E.RIDE_NAMES[idx]}: already at the fence ({lo}) with bolder evidence: no step past it", mult() in ((lo,) if lo != 1.0 else (None, 1.0)))
# walking it up week after week stops at the fence
reset(world=1.0, ride=1)
for wk in range(8):
    tick(NOW + wk * 8 * DAY)
    E._fa_update(lambda s, wk=wk: s["lessons"]["steps"].update({"ride": NOW + wk * 8 * DAY - 9 * DAY}) if "steps" in s["lessons"] else None)
top = max([v for v in [mult()] if v is not None] or [1.0])
ok("eight weeks of 'tighter' evidence stop at the Steady fence (1.15), never beyond", top <= 1.15 + 1e-9)
# the fence is re-checked when the step is saved: Pete moving the slider between the plan and the save stops an out-of-fence notch.
# From 1.0 the "from" still matches after the move (the move resets to 1.0), so only the save-time fence can stop it.
reset(world=-1.0)
tick()
ok("control: with the slider left alone the planned bolder notch (0.95) is saved", mult() == 0.95)
_plan0 = E._fal_plan


def _plan_then_move(*a, **k):
    p = _plan0(*a, **k)
    E.CFG["ride"] = 3                                      # Pete drags it to Bold (fence 1.0 to 1.3) after the plan, before the save
    return p


reset(world=-1.0)
E._fal_plan = _plan_then_move
try:
    tick()
finally:
    E._fal_plan = _plan0
    setcfg(2)
ok("slider moved between plan and save: the out-of-fence bolder notch (0.95) is not saved", mult() != 0.95)
# Pete moves the slider: what was learned for the old detent is dropped, the new detent starts at 1.0
reset(world=0.0); learned(1.1)
setcfg(3); E.ride_cache_clear()
ok("Pete moves the slider: the old multiplier reads as exactly 1.0 at once", E.ride_mult(TKS) == 1.0 and E.ride_lam(TKS) == E.RIDE_LAM[3])
tick()
ok("... and the next look clears the stale value", mult() is None and lessons().get("ride_idx") in (None, 3))

# 12. 'Ride it out', Smart sell off and the kill switch: never any step, no change to Pete's own switches
for label, kw in (("Ride it out", dict(ride=4)), ("Smart sell off", dict(smart=False)), ("kill switch off", dict(auto=False))):
    reset(world=1.0)
    setcfg(kw.get("ride", 2), smart=kw.get("smart", True), auto=kw.get("auto", True))
    before = {k: E.CFG.get(k) for k in ("ride", "smart_sell", "auto_cash", "auto_sell")}
    tick()
    ok(f"{label}: no step even with strong evidence", vals() == {} or mult() is None)
    ok(f"{label}: Pete's own switches are exactly as they were", {k: E.CFG.get(k) for k in before} == before)
    pl = E._fal_plan(E.fa_state(), NOW)
    ok(f"{label}: the plan takes no ride action", not [a for a in pl["actions"] if "ride" in str(a)])
reset(world=1.0); setcfg(2, auto=True)
sell0 = {k: E.CFG.get(k) for k in ("auto_cash", "auto_sell", "smart_sell", "ride", "auto_hedge", "stop_loss")}
tick()
ok("a step moves only the multiplier: selling, Smart sell, the slider, auto-hedge and the stop-loss override are exactly as Pete left them",
   mult() == 1.05 and {k: E.CFG.get(k) for k in sell0} == sell0)
reset(world=1.0); E.CFG["auto_cash"] = False; E.CFG["auto_sell"] = False; tick()
ok("with Auto cash-out off, a step never turns it on", mult() == 1.05 and E.CFG["auto_cash"] is False and E.CFG["auto_sell"] is False)
E.CFG.pop("auto_cash", None); E.CFG.pop("auto_sell", None)
setcfg(2, auto=False)
ok("kill switch off: the plan says so and still has a status row (the health check needs one)",
   E._fal_plan(E.fa_state(), NOW)["status"]["ride"]["note"] == "switched off")
setcfg(2)

# 13. the brake: never loosening while cautious, tightening still allowed
def only_ride():
    """Freeze every other setting so the two-a-week cap cannot be what holds Let it ride back (a vacuous pass)."""
    for r in E.AP_REG:
        if r != "ride":
            E.ap_freeze(r, True)
reset(world=-1.0); learned(1.1, stepped=NOW - 30 * DAY); only_ride()
tick()
ok("control, no brake: the same evidence loosens one notch (so the brake test below is not vacuous)", mult() == 1.05)
reset(world=-1.0); learned(1.1, stepped=NOW - 30 * DAY); only_ride()
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
tick()
ok("brake cautious: a loosening (bolder) is blocked", mult() == 1.1)
reset(world=1.0); only_ride()
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
tick()
ok("brake cautious: a tightening (more cautious) may still pass", mult() == 1.05)

# 14. freeze and undo
reset(world=1.0); E.ap_freeze(KEY, True)
ok("one league frozen: no step", (tick() or True) and mult() is None)
E.ap_freeze(KEY, False)
reset(world=1.0); ok("the line's Freeze (the whole record) is accepted", E.ap_freeze("ride", True)[0])
ok("frozen: no step", (tick() or True) and mult() is None)
ok("the card says it is frozen", E.ride_auto_view().get("frozen") is True)
E.ap_freeze("ride", False)
ok("Resume: the card says it is not frozen", E.ride_auto_view().get("frozen") is False)
ok("unfrozen: it steps again", (tick() or True) and mult() == 1.05)
v = E.ride_auto_view()
ok("the card line: on, plain label, Undo offered", v["on"] and v["can_undo"] and "Full auto is managing this: now" in v["text"] and "Balanced+ (sells a bit sooner)" in v["text"])
ok("the card line carries no dollars", gone(json.dumps(v)))
E._fa_update(lambda s: None)
ok("a saved change is live at once: the 30 second read cache is dropped by any write", E._RIDE_LIVE["at"] == 0.0 and E.ride_mult(TKS) == 1.05)
res = E.ap_undo(NOW + 1, rec_only="ride")
ok("undo puts it back to the start (1.0) and holds it", res[0] and mult() in (None, 1.0) and E.ride_mult(TKS) == 1.0)
ok("after undo the same evidence does not step it again straight away", (tick(NOW + 2) or True) and mult() in (None, 1.0))
reset(world=1.0); tick(); E._fa_update(lambda s: s["lessons"].update(change={"rec": "bar", "key": "bar:nba", "from": 0, "to": 1, "at": NOW, "undone": False}))
ok("the ride line's Undo refuses to reverse some other setting's change", E.ap_undo(NOW + 1, rec_only="ride")[0] is False and mult() == 1.05)

# 15. fail closed: unreadable or missing data means no step and the slider alone
reset(world=1.0)
real = E._knob_items
E._ride_load = lambda rec, now: (_ for _ in ()).throw(RuntimeError("boom"))
ok("the loader fails: no step", (tick() or True) and vals() == {})
E._ride_load = lambda rec, now: (_ for _ in ()).throw(E.KnobOutOfTime())
ok("the loader runs out of time: no step", (tick() or True) and vals() == {})
E._ride_load = fake_load
class NanPasses:
    def ds(self, rs, a, b):
        return [(r["k"], float("nan"), r["s"]) for r in rs]
E._ride_load = lambda rec, now: ({KEY: [{"k": NOW - i * DAY * 0.4, "d": 1.0, "s": 5.0} for i in range(120)]}, NanPasses())
ok("a NaN in the replay: no step", (tick() or True) and vals() == {})
E._ride_load = fake_load
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 9.0}, "ride_idx": 2})); E.ride_cache_clear()
ok("a malformed saved value on the file reads as the slider alone and never raises", E.ride_mult(TKS) == 1.0)

# 16. the replay takes a multiplier, and the knob product keeps the two scales from drifting
ok("_replay and _replay_real accept a ride multiplier", "rm" in E._replay.__code__.co_varnames and "rm" in E._replay_real.__code__.co_varnames)
src = open("wahome/engine.py").read()
ok("ride_lam is the only place the slider scale and the multiplier meet at a call site",
   src.count("ride_lam(tks)") >= 2 and "RIDE_LAM[" not in src.split("def exit_settings")[1].split("def ")[0])
setcfg(2); learned(1.2)
E.ride_cache_clear()
g = E._ride_group_mults("nba")
ok("the drift guard reads the stored multiplier for that league", abs(g - 1.2) < 1e-9 if isinstance(g, (int, float)) else 1.2 in list(g))
st0 = E.KNOB_BY["smart_lam"]["start"]
ok("the knob product includes the ride multiplier: a smart_lam step that is fine alone is refused once the league's stored 1.2 multiplies in",
   E._knob_blocked("smart_lam", st0 * 1.7, {}, "nba") is not None and "Let it ride" in E._knob_blocked("smart_lam", st0 * 1.7, {}, "nba"))
learned(1.0)
ok("... and the same step is allowed when the league's multiplier is just the slider (1.0)", E._knob_blocked("smart_lam", st0 * 1.7, {}, "nba") is None)
learned(1.2)
ok("a sport or 'all' group takes the worst case of every stored league (fail closed)", E._knob_blocked("smart_lam", st0 * 1.7, {}, "all") is not None
   and E._knob_blocked("smart_lam", st0 * 1.1, {}, "all") is None)

# 17. no dollars anywhere a ride step shows
reset(world=1.0); tick()
stp = [e for e in lessons()["log"] if e.get("kind") == "step"][-1]
ok("the card's note under a Let it ride step is the plain note, never a money line", E._fal_entry_note(stp, NOW) == E.RIDE_NOTE and gone(E.RIDE_NOTE))
ok("the log entries for it carry no dollars", ride_log() != [] and gone(json.dumps(ride_log())))
ok("the change record behind Undo carries no dollars", gone(json.dumps(lessons().get("change"))))

# 18. review follow-ups: a braked league parks a bolder multiplier at the slider; a step planned under another slider is not saved
reset(world=1.0); learned(0.9)
E._RIDE_LIVE["at"] = 0.0
ok("no brake: a stored 0.9 is live", E.ride_mult(TKS) == 0.9)
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
ok("brake cautious: a stored bolder 0.9 reads as the slider (1.0) until it clears", E.ride_mult(TKS) == 1.0)
reset(world=1.0); learned(1.1); E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
ok("brake cautious: a stored more cautious 1.1 stays", E.ride_mult(TKS) == 1.1)

# 19. review follow-ups, continued: the fence is rechecked at save, an unreadable guard refuses, the whole risk weight bounds a step
reset(world=1.0); setcfg(4)  # Bold slider (index 3 is Bold; 4 is Ride it out), check by detent below
setcfg(3)
ok("save-time fence: a Bold-scale step (1.3) is allowed at a Bold slider", E._ride_in_fence("ride:nba", 1.3))
setcfg(0)
ok("save-time fence: the same step is refused once the slider is Cautious (fence 0.9 to 1.0)", not E._ride_in_fence("ride:nba", 1.3) and E._ride_in_fence("ride:nba", 0.95))
setcfg(2)
ok("save-time fence: unreadable league key refuses", not E._ride_in_fence("junk", 1.05))
_o = E.knob_live_value
E.knob_live_value = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("save-time fence: an unreadable knob record refuses (fail closed)", not E._ride_in_fence("ride:nba", 1.05))
ok("read side: an unreadable knob record reads the slider (1.0)", (learned(1.1) or True) and E.ride_mult(TKS) == 1.0)
E.knob_live_value = _o
_os = E._ride_stored
E._ride_stored = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("drift guard: an unreadable ride record refuses a smart_lam step", E._knob_blocked("smart_lam", E.KNOB_BY["smart_lam"]["start"] * 1.1, {}, "nba") is not None)
E._ride_stored = _os
_ys = [k for k in E.KNOBS if k["name"] == "your_switches"]
ok("the your_switches text names Pete's Let it ride exception on purpose (and no longer says nothing tunes it)",
   len(_ys) == 1 and "ride_auto" in _ys[0]["why"] and "Let it ride" in _ys[0]["why"] and "never" in _ys[0]["why"].lower() and "kill switch" in _ys[0]["why"].lower())
