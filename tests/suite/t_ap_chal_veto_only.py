# CHECK: group=engine
# The paper-challenger confirm is VETO-ONLY: it may turn a gated step into no step, never a no step (or a different step) into a step.
# Real path (fal_tick -> _fal_plan -> _fal_apply); only ap_gate is pinned. Also: a thin-only veto relaxes after CHAL['relax_weeks'] weeks
# running (the gate stays the authority), a real 'disagrees' veto never relaxes, and a share's paper rows match despite a drifting val.
import os, tempfile, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = dt.datetime.now(E.PACIFIC).timestamp()
DAY = 86400
passes = lambda rs, v: [r["at"] < v for r in rs]
E._fal_slow = lambda *a, **k: False                              # (the loosen-slow wait is a pre-filter, not what is under test: let both ways reach the gate)
GATE = {"open": lambda cur, new: True, "bar": lambda cur, new: True}
INFO = {"band": 0.1, "gain": 5.0, "hold_n": 40, "hold": 3.0}


def load(rec, now):
    rows = [{"at": 0.0, "k": NOW - DAY + i, "d": 1.0, "t": NOW - DAY + i} for i in range(60)]   # (#189) enough fresh settled bets for a loosening's pace
    return ({"open_slots": rows} if rec == "open" else {"bar:nba": []}), passes


E.AP_REG.clear()
E.ap_register("open", E.FAL_NAMES["open"], load, E._fal_min_n, E._fal_val_text, E.FAL["open"], E.FAL_START["open"], -1)
E.ap_gate = lambda rec, key, rs, passes_, cur, new, since, clv=None: (GATE[rec](cur, new), INFO, 1.0)


E.ap_chal_pass({}, NOW, force=True)                              # (creates the ap_chal table)


def reset(**extra):
    E.store_x("delete from ap_chal", ())
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update(on=True, gate="passed", max_open=16, **extra))
    E._fa_update(lambda s: s.setdefault("lessons", {"vals": {}}).setdefault("vals", {}).update({"open_slots": 14}))
    E._fa_update(lambda s: s["lessons"].setdefault("since", {}).update({"open_slots": round(NOW - 30 * DAY)}))   # (#189) a loosening needs a readable last-step time


def tick(at=NOW):
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def L():
    return E.fa_state().get("lessons") or {}


def cur(key="open_slots", rec="open"):
    return E._fal_cur(E._fal_vals(E.fa_state())[0], key)


def kinds():
    return [e.get("kind") for e in L().get("log") or []]


def seed(rec, key, variant, val, base, nets, at=NOW, diff_n=3, start=1, fresh=False):
    n = len(nets)
    if fresh:
        E.store_x("delete from ap_chal", ())
    for i, net in enumerate(nets):
        d = E._panel_day(at - (start + n - 1 - i) * DAY)
        E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (d, rec, key, variant, val, base, 6, diff_n, net, 6.0, at))


# --- (i) both directions pass the gate, only ONE is paper-confirmed: no step (old code: no step; a veto must not create one) ---
for conf_on in (True, False):
    reset(**({} if conf_on else {"chal_confirm": False}))
    seed("open", "open_slots", "tighter", 13, 14, [1.5] * 10)
    tick()
    ok(f"(i) both ways gated, only tighter confirmed (confirm {'on' if conf_on else 'off'}): no step, value unchanged", cur() == 14 and "step" not in kinds())
reset()
seed("open", "open_slots", "looser", 15, 14, [1.5] * 10)
tick()
ok("(i) both ways gated, only looser confirmed: no step", cur() == 14 and "step" not in kinds())
reset()
seed("open", "open_slots", "tighter", 13, 14, [1.5] * 10); seed("open", "open_slots", "looser", 15, 14, [1.5] * 10)
tick()
ok("(i) both ways gated and both confirmed: still no clear lesson, no step", cur() == 14 and "step" not in kinds())
GATE["open"] = lambda cur_, new: new < cur_                    # only the tighter step passes the gate
reset(); seed("open", "open_slots", "tighter", 13, 14, [1.5] * 10)
tick()
ok("one way gated and confirmed: the step still goes through", cur() == 13 and "step" in kinds())
GATE["open"] = lambda cur_, new: True

# --- (ii) gated tighter + stale looser ease-back, tighter vetoed: no step, never a fallback to the stale loosen ---
E.AP_REG.pop("bar", None)
E.ap_register("bar", E.FAL_NAMES["bar"], load, E._fal_min_n, E._fal_val_text, E.FAL["bar"], E.FAL_START["bar"], 1)
E.AP_REG.pop("open", None)                                     # (only the bar under test)
GATE["bar"] = lambda cur_, new: new > cur_                     # tighter passes the gate; the looser one does not (so it is the timed ease-back)


def reset_bar(**extra):
    reset(**extra)
    E._fa_update(lambda s: s["lessons"].update(vals={"bar:nba": 1.0}, src={"bar:nba": "borrow"}, since={"bar:nba": round(NOW - 30 * DAY)}))   # a borrowed bar, no data of its own for 28+ days


reset_bar()
tick()
ok("(ii) tighter gated, vetoed (no paper rows) + a stale loosen waiting: NO step and the bar is not loosened", cur("bar:nba") == 1.0 and "step" not in kinds())
ok("(ii) the veto is logged", "veto" in kinds())
reset_bar(chal_confirm=False)
tick()
ok("(iii) regression, veto removed: the gated tighter step goes through as before (the stale loosen loses to it)", cur("bar:nba") == 1.5 and "step" in kinds())
reset_bar()
seed("bar", "bar:nba", "tighter", 1.5, 1.0, [1.5] * 10)
tick()
ok("(ii) tighter gated and confirmed: it goes through", cur("bar:nba") == 1.5 and "step" in kinds())
GATE["bar"] = lambda cur_, new: False                          # nothing gated: only the timed ease-back is left
reset_bar()
tick()
ok("a lone stale ease-back is not subject to the paper check (protective, unchanged)", cur("bar:nba") == 0.5 and "step" in kinds())
GATE["bar"] = lambda cur_, new: new > cur_
E.AP_REG.pop("bar", None)
E.ap_register("open", E.FAL_NAMES["open"], load, E._fal_min_n, E._fal_val_text, E.FAL["open"], E.FAL_START["open"], -1)

# --- (iii) regression: with the veto removed, case (a) behaves exactly as the old code (both directions gated = no step) ---
GATE["open"] = lambda cur_, new: True
reset(chal_confirm=False)
tick()
ok("(iii) veto removed, both ways gated: no step (as the old code)", cur() == 14 and "step" not in kinds() and "veto" not in kinds())

def seed_live(rec, key, variant, val, base, nets, at=NOW, rec_days=14):
    """A live recorder: `nets` are the days the step changed a bet, the rest of the rec_days days were recorded with no changed bet."""
    seed(rec, key, variant, val, base, nets, at=at, fresh=True)
    for i in range(rec_days - len(nets)):
        d = E._panel_day(at - (len(nets) + 1 + i) * DAY)
        E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (d, rec, key, variant, val, base, 6, 0, 0.0, 0.0, at))


# --- thin-only veto: relaxes after 4 weeks of it, never a real disagreement ---
GATE["open"] = lambda cur_, new: new < cur_
WK = 7 * DAY
reset()
for k in range(4):                                             # weeks 0..3 of a thin record (3 days) while the gate keeps passing
    t = NOW + k * WK
    seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=t)
    tick(t)
    ok(f"thin for {k} week(s) in a row: still vetoed", cur() == 14 and "step" not in kinds())
ok("the log says how long it has been held back", any(("held back 3 week" in e.get("text", "") or "held back 2 week" in e.get("text", "")) for e in L().get("log") or []))
t = NOW + 4 * WK + 60                                          # (a minute past the 4-week mark: `first` is stored rounded to the second)
seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=t)
tick(t)
ok("thin for 4 weeks running: the gated step goes through", cur() == 13 and "step" in kinds())
ok("...and is logged plainly (via gate+thin, 'too thin')", any((e.get("ev") or {}).get("via") == "gate+thin" and "too thin" in e.get("text", "") for e in L().get("log") or []))

reset()                                                        # a thin record that is also LOSING is never relaxed
for k in range(6):
    t = NOW + k * WK
    seed_live("open", "open_slots", "tighter", 13, 14, [-2.0] * 3, at=t)
    tick(t)
ok("thin but losing paper days: never relaxed", cur() == 14 and "step" not in kinds())

reset()                                                        # a real 'disagrees' veto is never relaxed, however long
for k in range(6):
    t = NOW + k * WK
    seed("open", "open_slots", "tighter", 13, 14, [3.0] * 7 + [-1.0] * 3, at=t, fresh=True)
    tick(t)
ok("a real 'paper disagrees' veto is never relaxed (6 weeks)", cur() == 14 and "step" not in kinds())

reset()                                                        # a disagreement in the middle restarts the thin count
for k, nets in enumerate(([2.0] * 3, [2.0] * 3, [-1.0] * 10, [2.0] * 3, [2.0] * 3)):
    t = NOW + k * WK
    seed_live("open", "open_slots", "tighter", 13, 14, nets, at=t)
    tick(t)
ok("a disagreement in the middle restarts the count: no relax", cur() == 14 and "step" not in kinds())

reset()                                                        # weeks apart (a gap over 9 days) are not 'in a row'
for k in range(5):
    t = NOW + k * 3 * WK
    seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=t)
    tick(t)
ok("vetoes three weeks apart are not a run: no relax", cur() == 14 and "step" not in kinds())

# --- round 3: the relax needs a LIVE challenger (recorded rows on 14+ distinct days) and the count is per direction ---
def thin_weeks(variant, weeks, gate, rec_days=14, nets=None, start=0):
    for k in range(start, weeks):
        t = NOW + k * WK + (60 if k == weeks - 1 else 0)
        nt = nets if nets is not None else [2.0] * 3
        if rec_days is None:
            E.store_x("delete from ap_chal", ())               # a dead recorder: nothing recorded at all
        else:
            seed_live("open", "open_slots", variant, 13 if variant == "tighter" else 15, 14, nt, at=t, rec_days=rec_days)
        tick(t)
    return NOW + (weeks - 1) * WK + 60


reset()                                                        # (i) dead recorder: empty ap_chal for 5 weeks -> never relaxed
thin_weeks("tighter", 5, None, rec_days=None)
ok("(i) dead recorder (empty ap_chal) for 5 weeks: still vetoed", cur() == 14 and "step" not in kinds())
ok("(i) ...and the veto stays on the books", "veto" in kinds())
reset()                                                        # (i-b) a probe at the check itself
E._fa_update(lambda s: s.setdefault("lessons", {}).update(chalthin={"open_slots:tighter": {"first": round(NOW - 5 * WK), "last": round(NOW)}}))
E.store_x("delete from ap_chal", ())
E._fa_update(lambda s: s.setdefault("lessons", {}).update(chalthin={"open_slots:tighter": {"first": round(NOW - 5 * WK), "last": round(NOW)}, "open_slots": {"first": round(NOW - 5 * WK), "last": round(NOW)}}))   # also the old bare key
okc, ev = E._chal_check("open", "open_slots", "tighter", 14, 13, {}, NOW, {}, [], E.fa_state().get("lessons"))
ok("(i) _chal_check with an empty table and a 5-week thin run: not relaxed", not okc)
reset()                                                        # (ii) fewer than 14 recorded days
thin_weeks("tighter", 5, None, rec_days=13)
ok("(ii) challenger recorded on only 13 days, 5 weeks thin: still vetoed", cur() == 14 and "step" not in kinds())
reset()                                                        # (iii) per direction
GATE["open"] = lambda cur_, new: new < cur_
thin_weeks("tighter", 4, None)
ok("(iii) tighter step held 3 weeks thin: still vetoed", cur() == 14 and "step" not in kinds())
GATE["open"] = lambda cur_, new: new > cur_                    # now only the LOOSER step is gated, thin
t = NOW + 4 * WK + 60
seed_live("open", "open_slots", "looser", 15, 14, [2.0] * 3, at=t)
tick(t)
ok("(iii) a newly gated looser step after 4 weeks of thin TIGHTER: still vetoed (own counter starts)", cur() == 14 and "step" not in kinds())
ok("(iii) the tighter counter was dropped when the looser run began", "open_slots:tighter" not in (L().get("chalthin") or {}))
GATE["open"] = lambda cur_, new: new < cur_
reset()                                                        # (iv) a live challenger, 4 thin weeks: goes through
thin_weeks("tighter", 5, None)
ok("(iv) live challenger (14 recorded days), thin for 4 weeks: the gated step goes through", cur() == 13 and "step" in kinds())
ok("(iv) ...logged as gate+thin with the reworded text", any((e.get("ev") or {}).get("via") == "gate+thin" and "together they did not lose" in e.get("text", "") for e in L().get("log") or []))

reset()                                                        # (v) a recorder that died 10 days ago: 20 recorded days, newest write 10 days old
thin_weeks("tighter", 4, None)
t = NOW + 4 * WK + 60
seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=t - 10 * DAY, rec_days=20)
okc, info = E.ap_chal_confirm("open", "open_slots", "tighter", 14, 13, t, {})
ok("(v) dead recorder: rec_days counts history (20) but newest_at is 10 days old", info.get("rec_days") == 20 and abs(info.get("newest_at", 0) - (t - 10 * DAY)) < 1)
tick(t)
ok("(v) recorder dead 10 days (20 recorded days, 4+ thin weeks, gate passing): still vetoed", cur() == 14 and "step" not in kinds())
reset()                                                        # (v-b) the same, newest write today: relaxes
thin_weeks("tighter", 4, None)
t = NOW + 4 * WK + 60
seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=t, rec_days=20)
tick(t)
ok("(v) live recorder (newest write today), 4+ thin weeks: the gated step goes through", cur() == 13 and "step" in kinds())
reset()                                                        # (v-c) a missing/zero write time fails closed
thin_weeks("tighter", 4, None)
t = NOW + 4 * WK + 60
seed_live("open", "open_slots", "tighter", 13, 14, [2.0] * 3, at=0, rec_days=20)
tick(t)
ok("(v) a row with no write time (0): fails closed, vetoed", cur() == 14 and "step" not in kinds())

# --- share: paper rows match on (key, variant, base) although each day's val drifts ---
E.store_x("delete from ap_chal", ())
for i in range(9):
    d = E._panel_day(NOW - (10 - i) * DAY)
    E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (d, "share", "share:nba", "tighter", 0.9 - 0.05 * (i % 3), 1.0, 6, 3, 1.0, 6.0, NOW))
okc, info = E.ap_chal_confirm("share", "share:nba", "tighter", 1.0, 0.85, NOW, {})
ok("share: 9 matching days confirm although the neighbour value drifted day to day", okc and info.get("days") == 9)
okc, info = E.ap_chal_confirm("open", "share:nba", "tighter", 1.0, 0.85, NOW, {})
ok("a non-share setting still matches the value exactly (drifting val does not confirm)", not okc)
okc, info = E.ap_chal_confirm("share", "share:nba", "tighter", 0.5, 0.45, NOW, {})
ok("share: a different base never confirms", not okc)
