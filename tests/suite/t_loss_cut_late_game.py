# CHECK: group=engine
# The state-aware loss-cut veto stands down late in the game: once about 90% of game time has been played (named constant
# LCS["late_elapsed"]) it no longer holds a cut back, so the normal loss cut proceeds. It can only REMOVE a hold: it never adds a
# sell, order or buy. A missing or unreadable clock means no veto. No real orders: nothing here trades.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.CFG.pop("loss_cut_state", None)
J = E.lcs_judge
cut = E.LCS["late_elapsed"]
ok("the cutoff is a named constant near 90%", abs(cut - 0.90) < 1e-9)

def leg(frac):
    d = {"q": 0.15, "model": 0.30, "cb": None}
    if frac != "absent":
        d["frac"] = frac
    return d

# ---- the pure decision around the cutoff (frac = share of the game LEFT)
ok("early (half the game left): holds", J([leg(0.5)])[0] is True)
ok("well before the cutoff (20% left): holds", J([leg(0.2)])[0] is True)
ok("just before the cutoff (10.1% left): holds", J([leg(0.101)])[0] is True)
ok("exactly at the cutoff (10% left): no hold", J([leg(0.10)])[0] is False)
ok("just after the cutoff (9.9% left): no hold", J([leg(0.099)])[0] is False)
ok("last minutes (2% left): no hold", J([leg(0.02)])[0] is False)
ok("game over (0 left): no hold", J([leg(0.0)])[0] is False)
ok("overtime (4% left by the clock rule): no hold", J([leg(0.04)])[0] is False)
ok("a late hold-back returns no say line", J([leg(0.05)]) == (False, None))
ok("a missing clock value (None) fails open: no veto", J([leg(None)])[0] is False)
ok("an unreadable clock value fails open: no veto", J([leg("soon")])[0] is False and J([leg(float("nan"))])[0] is False)
ok("a combo: one late trouble leg is enough to stand the veto down", J([leg(0.5), leg(0.05)])[0] is False)
ok("a combo: every trouble leg early still holds", J([leg(0.5), leg(0.3)])[0] is True)
ok("the cutoff really is the constant (moved to 50%: 40% left no longer holds)", (E.LCS.__setitem__("late_elapsed", 0.5), J([leg(0.4)])[0])[1] is False)
E.LCS["late_elapsed"] = cut
ok("...and back at 90% it holds again", J([leg(0.4)])[0] is True)

# ---- each sport's clock (the share left comes from one shared function): early holds, last minutes does not
per = {"nfl": 4, "ncaaf": 4, "nba": 4, "wnba": 4, "nhl": 3, "ahl": 3, "ncaamb": 2, "ncaawb": 4, "soccer": 2, "epl": 2, "mls": 2}
for code, n_per in sorted(per.items()):
    last = n_per if code not in ("soccer", "epl", "mls") else 2
    if code in ("soccer", "epl", "mls"):
        early = E._frac_left(code, {"period": 1, "displayClock": "10'"}, n_per, "in")
        late = E._frac_left(code, {"period": 2, "displayClock": "88'"}, n_per, "in")
    else:
        early = E._frac_left(code, {"period": 1, "displayClock": "5:00"}, n_per, "in")
        late = E._frac_left(code, {"period": last, "displayClock": "0:30"}, n_per, "in")
    ot = E._frac_left(code, {"period": n_per + 1, "displayClock": "3:00"}, n_per, "in")
    ok(f"{code}: early game ({early}) holds", J([leg(early)])[0] is True)
    ok(f"{code}: final seconds ({late}) does not hold", J([leg(late)])[0] is False)
    ok(f"{code}: overtime ({ot}) does not hold", J([leg(ot)])[0] is False)

# ---- end to end through the review: the gate on, guards passed, the model says comeback
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
E.CFG.update(loss_cut_state=True)
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
def live(frac, detail):
    return {"state": "in", "frac": frac, "detail": detail, "brk": False, "me": 95, "opp": 100, "wp": 0.35}
def rev(sc, guard_ok=True):
    SC["sc"] = sc
    return E.lcs_review(T, "Combo 1", [("yes", T)], {T: 0.6}, {T: 0.15}, 0.15, guard_ok, "" if guard_ok else "held", kind="single")
ok("control: mid game, gate on, guards passed: the cut is held", rev(live(0.4, "Q3 7:12"))[0] is True)
ok("late game (5% left): the cut is NOT held (normal loss cut proceeds)", rev(live(0.05, "Q4 0:40")) == (False, ""))
ok("at the boundary (10% left): not held", rev(live(0.10, "Q4 1:12"))[0] is False)
ok("just before it (12% left): held", rev(live(0.12, "Q4 1:26"))[0] is True)
ok("late game, guards did NOT pass: still no block (the veto never creates a cut)", rev(live(0.05, "Q4 0:40"), guard_ok=False)[0] is False)
# the clock is missing: the whole collect fails open, no veto
ok("no clock on the score: no veto", rev(dict(live(None, "Q4 0:40")))[0] is False)
legs, why = E.lcs_collect([("yes", T)], {T: 0.6}, {T: 0.15}, now)
ok("collect with no clock data fails open", legs is None)
# the shadow row records the late spot as a non-veto, so the Let it ride replay stays in step with live
SC["sc"] = live(0.05, "Q4 0:40")
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
E.lcs_review("C2", "Combo 2", [("yes", T)], {T: 0.6}, {T: 0.15}, 0.15, True, "")
rows = [r for r in E.LCS_BUF["rows"] if r["ticker"] == "C2"]
ok("late spot is recorded as would_veto=0, acted=0", rows and rows[0]["would_veto"] == 0 and rows[0]["acted"] == 0)
