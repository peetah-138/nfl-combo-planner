# CHECK: group=engine
# Let it ride (ride_auto), the REAL replay path on seeded history (#927 N1). t_auto_ride.py fakes the loader and the replay; this one
# seeds settled bets and their recorded prices into the history database and runs the real _ride_load -> _RidePasses -> _replay_real
# -> shared gate. Proves: the replay reads the rows and changes results; a step is one 0.05 notch and never leaves the slider's one-detent
# fence (a Cautious slider cannot tighten, a Bold one cannot loosen); the kill switch (and Smart sell off / Ride it out) reads nothing and
# steps nothing, and switching it back on restores the saved value (N5); the 30 s read cache keeps smart_params / knob reads off every
# bet evaluation without ever widening the fence (N4). Nothing here shows dollars.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.MAIN_SAVED = os.path.join(E.HERE, "no_such_saved.json")
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = float(int(time.time() // 3600 * 3600))   # whole hours and whole minutes everywhere: the recorded prices line up with the replay's minute reads the same on every run
DAY = 86400
KEY = "ride:nba"
SEEDED = []


GROUPS = [0.8860, 0.8820, 0.8785, 0.8740, 0.8715, 0.8670]   # the offer share at which a bet first sells: already at 1.0, or only from 1.05, 1.10, 1.15, 1.20, 1.25
BOLD = [0.9065, 0.8860]                                        # the same for a Bold slider (a 0.75 base scale): sells at 1.0, but not from 0.95
CAUT = [0.8860, 0.8290, 0.8250, 0.8205]                        # the same for a Cautious slider (a 1.4 base scale): sells from 1.0 already, or only from 1.05, 1.10, 1.15


def T(k):
    """the k-th look, 8 days apart (the gate looks at most once a week, and judges its last step on one look before taking the next)."""
    return NOW - 7 * DAY + k * 8 * DAY


def seed(kind, n, k=0, shares=None, tk="KXNBAGAME-26NOV20DALNYG-DAL"):
    """n settled one-pick combos (stake 5, pays 10) with their recorded chance and the real Kalshi offers that went with it. The chance
    climbs a point at a time from 40% to a 90% peak; every offer is a share (86.7% to 88.6%, six groups) of
    the chance x the payout, so smart sell's line (lower for a bigger Let it ride scale) is reached at a different scale on each bet and a
    0.05 notch moves some bets' sales and not others. 'crash': after the peak the pick loses (selling sooner wins). 'win': after the peak
    it wins (holding longer wins)."""
    items = []
    for i in range(n):
        kick = float(int((T(k) - 7 * DAY + (i + 0.5) * (6.5 * DAY / n)) // 3600 * 3600))
        peak = 90
        share = (shares or GROUPS)[i % len(shares or GROUPS)]
        xs = [x / 100 for x in range(40, peak + 1)] + ([0.6, 0.3, 0.01] if kind == "crash" else [0.97, 0.99])
        won = kind == "win"
        t, cid = f"{tk}{i}", f"KXMVE-{kind}{i}"
        for j, x in enumerate(xs):
            E.store_x("insert into ticks(ts, ticker, chance, state, score) values(?,?,?,?,?)", (kick + 60 * j, t, x, "in", None))
            E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (kick + 60 * j, cid, x, 10.0, 10.0 * x, share * x * 10.0, 1, "hold"))
        items.append({"id": cid, "market": cid, "kind": "combo", "stake": 5.0, "pays": 10.0, "kick": kick, "pl": 5.0 if won else -5.0,
                      "result": "won" if won else "lost", "legs": [{"ticker": t, "p": 0.4}]})
    E._panel_table()
    E.store_x("insert into panel(mode, ts, body) values(?,?,?)", ("paper", T(k), json.dumps({"items": items})))
    return items


def clear():
    E.store_x("delete from panel", ())
    E.store_x("delete from ticks", ())
    E.store_x("delete from offers", ())
    E.store_x("delete from ap_chal", ())
    E.ride_cache_clear()


def setcfg(ride=2, smart=True, auto=True):
    E.CFG["ride"], E.CFG["smart_sell"], E.CFG["ride_auto"] = ride, smart, auto
    E.ride_cache_clear()


def fresh(ride=2):
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    setcfg(ride)
    E._fa_update(lambda s: s.update(on=True, gate="passed"))


def tick(at=NOW):
    E.ap_chal_pass(E.fa_state(), at, force=True)
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    r = E.fal_tick(E.fa_state(), at, lambda *a: None)
    E.ride_cache_clear()
    return r


def vals():
    return (E.fa_state().get("lessons") or {}).get("vals") or {}


E._price_table()
E.ap_chal_pass(E.fa_state(), NOW, force=True)
setcfg(2)

TKS = ["KXNBAGAME-26NOV20DALNYG-DAL"]


def total(d):
    return round(sum(x[1] for x in d), 2)


def week(k):
    return T(k)


# 1. the real loader reads the seeded rows and the real replay changes results
clear(); seed("crash", 90)
by, passes = E._ride_load("ride", T(0))
rows = by.get(KEY) or []
ok("the real _ride_load reads the seeded bets into the league's rows", len(rows) == 90 and isinstance(passes, E._RidePasses) and passes.idx == 2)
ok("each row carries its recorded path, its smart-sell settings and the real result", all(len(r["path"]) >= 3 and r["pr"] and r["d"] in (-5.0, 5.0) for r in rows))
ok("the same multiplier changes nothing", total(passes.ds(rows, 1.0, 1.0)) == 0.0 and not any(abs(x[1]) > 1e-9 for x in passes.ds(rows, 1.05, 1.05)))
up, dn = passes.ds(rows, 1.0, 1.05), passes.ds(rows, 1.0, 0.95)
ok("a crash world: a notch that sells sooner helps some bets and hurts none", total(up) > 0 and min(x[1] for x in up) >= 0 and sum(1 for x in up if x[1] > 0) == 15)
ok("the other groups (already selling, or only at a bigger notch) are untouched by this one notch", sum(1 for x in up if abs(x[1]) > 1e-9) == 15)

# 2. the real gate on the real replay: a crash world at Balanced steps ONE 0.05 notch a week, and stops at the fence (1.2: Steady's scale)
lo, hi = E.ride_bounds(2)
clear(); seed("crash", 90, 0); fresh(2)
tick(T(0))
ok("the first look takes exactly one 0.05 notch (tighter), nothing more", vals().get(KEY) == 1.05)
tick(T(0) + 3600)
ok("a second look the same week takes no further step", vals().get(KEY) == 1.05)
E.ride_cache_clear()
ok("the live read gives that step, from the real saved file", E.ride_mult(TKS) == 1.05 and abs(E.ride_lam(TKS) - 1.05 * E.RIDE_LAM[2]) < 1e-9)
seen = [vals().get(KEY)]
for k in range(1, 10):
    clear(); seed("crash", 90, k)
    tick(T(k))
    seen.append(vals().get(KEY))
ok("it takes one 0.05 step every other look (the look between judges the last step): 1.05, 1.10, 1.15, 1.20", [seen[i] for i in (0, 2, 4, 6)] == [1.05, 1.1, 1.15, 1.2])
ok("every saved value stays inside the one-detent fence", all(lo - 1e-9 <= x <= hi + 1e-9 for x in seen if x))
ok("it stops AT the fence (1.2) and takes no further step, however many looks follow", seen[6:] == [1.2] * 4 and hi == 1.2)
by2, ps2 = E._ride_load("ride", T(9) + 3600)
ok("the evidence still wanted more past the fence, so the stop is the fence and not a lack of evidence (positive control)",
   total(ps2.ds(by2[KEY], 1.2, 1.25)) > 0)
ok("the step log carries no dollars", "$" not in json.dumps((E.fa_state().get("lessons") or {}).get("log")))

# 3. a Cautious slider (a 1.4 base scale) cannot tighten above 1.0: its neighbour is Steady's, bolder side is out of the fence
clear(); seed("crash", 90, 0, CAUT); fresh(0)
by3, ps3 = E._ride_load("ride", T(0))
ok("Cautious slider: the evidence does want a tighter notch (positive control)", total(ps3.ds(by3[KEY], 1.0, 1.05)) > 0)
for k in range(4):
    if k:
        clear(); seed("crash", 90, k, CAUT)
    tick(T(k))
ok("Cautious slider: no value above 1.0 is ever saved, the fence is 0.9 to 1.0", all(x <= 1.0 + 1e-9 for x in vals().values()) and E.ride_bounds(0) == (0.9, 1.0))
ok("Cautious slider: the read side gives at most the slider's own scale", E.ride_lam(TKS) <= E.RIDE_LAM[0] + 1e-9)

# 4. a win world: holding longer wins, so a Balanced slider loosens (a lower multiple) and a Bold slider cannot go below 1.0
clear(); seed("win", 90, 0); fresh(2)
tick(T(0))
ok("a win world at Balanced: the first look loosens by exactly one notch (0.95)", vals().get(KEY) == 0.95)
clear(); seed("win", 90, 0, BOLD); fresh(3)
byb, psb = E._ride_load("ride", T(0))
ok("a Bold slider's evidence does want it lower (positive control)", any(total(psb.ds(byb[KEY], 1.0, m)) > 0 for m in (0.95, 0.9, 0.85, 0.8, 0.75)))
for k in range(4):
    if k:
        clear(); seed("win", 90, k, BOLD)
    tick(T(k))
ok("Bold slider: nothing below 1.0 is ever saved (the fence's lower end is the slider itself)", all(x >= 1.0 - 1e-9 for x in vals().values()) and E.ride_bounds(3)[0] == 1.0)

# 5. the kill switch and Smart sell off: the real loader reads nothing, no step is taken, the slider alone is live, and the saved value waits
clear(); seed("crash", 90, 0); fresh(2); tick(T(0))
ok("setup: a step is saved and live", vals().get(KEY) == 1.05 and E.ride_mult(TKS) == 1.05)
for label, kw in (("kill switch off", dict(auto=False)), ("Smart sell off", dict(smart=False))):
    setcfg(2, **kw)
    clear(); seed("crash", 90, 1)
    got = E._ride_load("ride", T(1))
    before = dict(vals())
    tick(T(1))
    ok(f"{label}: the real loader reads no bets, no step is taken, the saved file is untouched", got[0] == {} and vals() == before == {KEY: 1.05})
    ok(f"{label}: the live multiplier is exactly 1.0 and the scale is exactly the slider's", E.ride_mult(TKS) == 1.0 and E.ride_lam(TKS) == E.RIDE_LAM[2])
    setcfg(2)
    ok(f"{label}, then back on: the saved multiplier comes back, inside the fence (the Settings text says so)", E.ride_mult(TKS) == 1.05)
E._fa_update(lambda s: s["lessons"]["vals"].update({KEY: 1.4}))
E.ride_cache_clear()
ok("a hand-edited value past the fence is clamped on read, never widened", E.ride_mult(TKS) == hi)
setcfg(4)
clear(); seed("crash", 90, 1)
got = E._ride_load("ride", T(1))
tick(T(1))
ok("Ride it out (no scale): the real loader reads nothing, nothing is saved and the live multiplier is 1.0",
   got[0] == {} and not vals().get(KEY) and E.ride_mult(TKS) == 1.0)

# 6. the 30 second read cache: the league's risk weight is worked out once, not on every bet evaluation, and the fence still holds
setcfg(2)
E._fa_update(lambda s: (s["lessons"].update(ride_idx=2), s["lessons"]["vals"].update({KEY: 1.15})))
E.ride_cache_clear()
calls = {"sp": 0, "kn": 0}
_sp, _kn = E.smart_params, E.knob_live_value
E.smart_params = lambda *a, **k: (calls.__setitem__("sp", calls["sp"] + 1) or _sp(*a, **k))
E.knob_live_value = lambda *a, **k: (calls.__setitem__("kn", calls["kn"] + 1) or _kn(*a, **k))
first = E.ride_mult(TKS)
one = dict(calls)
many = [E.ride_mult(TKS) for _ in range(200)]
ok("200 more bet evaluations read nothing more: the cached weight is used", calls == one and set(many) == {first} and first == 1.15 and one["sp"] >= 1)
E.ride_mult(TKS, single=True)
ok("a single is its own cache entry (its settings differ), worked out once", calls["sp"] == one["sp"] + 1)
E._fa_update(lambda s: None)
E.ride_mult(TKS)
ok("a save in this process drops the cache at once", calls["sp"] > one["sp"] + 1)
E.ride_mult(TKS)
settled = calls["sp"]
E._knob_save(lambda d: None)
E.ride_mult(TKS)
ok("a self-tuning (knob) save in this process drops the ride cache at once", calls["sp"] > settled)
E._fa_update(lambda s: s["lessons"]["vals"].update({KEY: 1.4}))
ok("a cached weight never widens the fence: a value saved past it still reads the fence", E.ride_mult(TKS) == hi and E.ride_mult(TKS) == hi)
E.smart_params, E.knob_live_value = _sp, _kn
