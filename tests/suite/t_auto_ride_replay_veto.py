# CHECK: group=engine
# Let it ride replay and the state-aware loss-cut veto (docs/changes/ride-replay-veto.md). The veto can only HOLD a cut, so the replay that
# judges Let it ride must not cut where live would have held. Seeded worlds on the real _ride_load -> _RidePasses -> _replay_real -> shared
# gate prove: a held cut changes the replayed outcome (and the ride evidence flips); with the veto off, missing, stale, for another bet or in a
# league it has not been turned on for, the replay is IDENTICAL to what it was; the kill switch loss_cut_state off behaves as before; the
# veto only ever REMOVES cut moments (tighten-only); the gate still takes 0.05 steps inside the Cautious / Bold fences. No dollars.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.MAIN_SAVED = os.path.join(E.HERE, "no_such_saved.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = float(int(time.time() // 3600 * 3600))
DAY = 86400
KEY = "ride:nba"
TKS = ["KXNBAGAME-26NOV20DALNYG-DAL"]
GROUPS = [0.8860, 0.8820, 0.8785, 0.8740, 0.8715, 0.8670]
CAUT = [0.8860, 0.8290, 0.8250, 0.8205]
BOLD = [0.9065, 0.8860]


def T(k):
    return NOW - 7 * DAY + k * 8 * DAY


def seed(kind, n, k=0, shares=None, tk="KXNBAGAME-26NOV20DALNYG-DAL", sg=False):
    """n settled one-pick combos (stake 5, pays 10). 'dip': the chance climbs from 50% to a 90% peak (smart sell's line is reached at a
    different scale on each of six offer-share groups), then falls to 10% for four minutes late in the game (the learned loss cut's guards
    hold on the fourth look) and then the pick WINS. 'plain' is t_auto_ride_replay's crash world (no score lines, no cut). Returns the items."""
    """sg=True: the same world filed as singles (live holds singles only)."""
    items = []
    CL = range(41, 44) if (kind == "single" or sg) else range(50, 91)      # a single never reaches smart sell's line before the dip
    for i in range(n):
        kick = float(int((T(k) - 7 * DAY + (i + 0.5) * (6.5 * DAY / n)) // 3600 * 3600))
        share = (shares or GROUPS)[i % len(shares or GROUPS)]
        t, cid = f"{tk}{i}", f"KXMVE-{kind}{i}"
        if kind in ("mixed", "single"):
            long_ = kind == "mixed" and i % 2 == 1               # mixed: even bets dip 4 looks and WIN, odd bets dip 12 looks and LOSE
            tail = [(0.10, "DAL 60-80 NYG Q4 8:00")] * (12 if long_ else 4) + ([(0.02, "DAL 60-90 NYG Q4 0:30")] if long_ else [(0.97, "DAL 90-80 NYG Q4 1:00"), (0.99, "DAL 92-80 NYG Q4 0:30")])
            climb = CL
            pts = [(0.40, None), (0.40, None)] + [(x / 100, "DAL 54-50 NYG Q2 5:00") for x in climb] + tail
            won = not long_
        elif kind == "late":                                      # a long dip that runs from NBA Q4 9:00 (early) into Q4 4:00 (past 90% played) and LOSES
            pts = [(0.40, None), (0.40, None)] + [(x / 100, "DAL 54-50 NYG Q2 5:00") for x in CL] \
                + [(0.10, "DAL 60-80 NYG Q4 9:00")] * 6 + [(0.08, "DAL 60-82 NYG Q4 4:00")] * 6 + [(0.02, "DAL 60-90 NYG Q4 0:30")]
            won = False
        elif kind == "dip":
            pts = [(0.40, None), (0.40, None)] + [(x / 100, "DAL 54-50 NYG Q2 5:00") for x in CL] \
                + [(0.10, "DAL 60-80 NYG Q4 8:00")] * 4 + [(0.97, "DAL 90-80 NYG Q4 1:00"), (0.99, "DAL 92-80 NYG Q4 0:30")]
            won = True
        else:
            pts = [(x / 100, None) for x in range(40, 91)] + [(0.6, None), (0.3, None), (0.01, None)]
            won = False
        for j, (x, sc) in enumerate(pts):
            E.store_x("insert into ticks(ts, ticker, chance, state, score) values(?,?,?,?,?)", (kick + 60 * j, t, x, "in", sc))
            E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (kick + 60 * j, cid, x, 10.0, 10.0 * x, share * x * 10.0, 1, "hold"))
        if kind == "single" or sg:
            items.append({"id": f"S{i}", "market": t, "kind": "single", "stake": 5.0, "price": 0.4, "paid": 0.4, "kick": kick, "pl": 5.0 if won else -5.0,
                          "result": "won" if won else "lost", "legs": [{"ticker": t, "p": 0.4}]})
            continue
        items.append({"id": cid, "market": cid, "kind": "combo", "stake": 5.0, "pays": 10.0, "kick": kick, "pl": 5.0 if won else -5.0,
                      "result": "won" if won else "lost", "legs": [{"ticker": t, "p": 0.4}]})
    E._panel_table()
    E.store_x("insert into panel(mode, ts, body) values(?,?,?)", ("paper", T(k), json.dumps({"items": items})))
    return items


def clear():
    for t in ("panel", "ticks", "offers", "ap_chal", "loss_cut_state"):
        E.store_x(f"delete from {t}", ()) if t != "loss_cut_state" or E._lcs_table() else None
    E.ride_cache_clear()


def setcfg(ride=2, smart=True, auto=True, lcs=True):
    E.CFG["ride"], E.CFG["smart_sell"], E.CFG["ride_auto"], E.CFG["loss_cut_state"] = ride, smart, auto, lcs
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


def total(d):
    return round(sum(x[1] for x in d), 2)


def league_on(on=True, **extra):
    E.save_json(E.LCS_FILE, {"v": {"nba": 1} if on else {}, **extra})


def cut_moments(row):
    """the replay's own cut moments for one loaded row (what the loss cut's guards allow), before any veto."""
    pr = row["pr"]
    return E._cut_guard_ts(row["c"], row["slp"], pr["loss"]) if pr["loss"] else set()


def veto_rows(rows, guard="ok", would=1, dt=20.0, kind=None, tick_for=None):
    """one shadow row per bet, `dt` seconds after the bet's first replay cut moment (the live row is written at the live cut candidate)."""
    E._lcs_table()
    n = 0
    for r in rows:
        cm = sorted(cut_moments(r))
        if not cm:
            continue
        E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted) values(?,?,?,?,?,?,?,?,?,?)",
                  (cm[0] + dt, tick_for or r["c"]["market"], kind or r["c"]["kind"], "yes", "nba", r["c"]["market"], guard, 0.1, would, 0))
        n += 1
    E.store_x("update loss_cut_state set frac = 0.5 where frac is null")
    return n


def load(k=0):
    by, ps = E._ride_load("ride", T(k))
    return by.get(KEY) or [], ps


def sig(ps, rows):
    return [(round(ps.ds(rows, a, b) and total(ps.ds(rows, a, b)), 2)) for a, b in ((1.0, 1.05), (1.0, 0.95), (1.0, 1.0), (1.05, 1.1))]


_sp = E.smart_params          # singles get a real loss cut in these worlds (a combo's own loss cut comes from its offers)
E.smart_params = lambda tk, single=False, **k: dict(_sp(tk, single=single, **k), loss=0.125, floor=9.0) if single else _sp(tk, single=single, **k)
E._price_table()
E.ap_chal_pass(E.fa_state(), NOW, force=True)
setcfg(2)
league_on(False)

# 0. the world is what it says: the loss cut's guards hold on the fourth dip look, and nothing without score lines cuts
clear(); seed("dip", 60)
rows, ps = load()
cm = [sorted(cut_moments(r)) for r in rows]
ok("setup: the real loader reads the dip bets, each with a loss cut and exactly one cut moment", len(rows) == 60 and all(r["pr"]["loss"] for r in rows) and all(len(x) == 1 for x in cm))
base = sig(ps, rows)
up0, dn0 = ps.ds(rows, 1.0, 1.05), ps.ds(rows, 1.0, 0.95)
ok("today's replay (no veto): riding into the dip is CUT at a loss, so a notch that sells sooner on the climb looks like a gain", total(up0) > 0 and min(x[1] for x in up0) >= 0)

# 1. a COMBO is never held (live's lcs_review blocks singles only), so combo shadow rows, old or new, change nothing in the replay
clear(); seed("dip", 60); rows, ps = load()
ok("a shadow row per combo was seeded", veto_rows(rows) == 60)
league_on(True)
rows, ps = load()
ok("combo rows recorded, veto on: the replay is IDENTICAL to no veto (a combo is never held, as live)", sig(ps, rows) == base and ps.ds(rows, 1.0, 1.05) == up0 and ps.ds(rows, 1.0, 0.95) == dn0)
ok("...and every combo cut moment stays a cut", all(ps._hold(r["c"], set(cut_moments(r)), r["slp"]) == set(cut_moments(r)) for r in rows) and all(cut_moments(r) for r in rows))
ok("...even with the combo's market and legs all matching a row", E.lcs_replay_rows() and all(k[0] == "combo" for k in E.lcs_replay_rows()))
# 1b. (#191) a combo IS held in the replay, but only where ITS OWN pool ("league|combo") is on, exactly as live; always a subset
def combo_pool(**extra):
    E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}, **extra})


combo_pool(); E.CFG.pop("loss_cut_state", None)
rows, ps = load()
held = [ps._hold(r["c"], set(cut_moments(r)), r["slp"]) for r in rows]
ok("(#191) combo pool on, would-veto rows: every result is a subset of the cut moments, and some are held (a strict subset)",
   all(h <= set(cut_moments(r)) for h, r in zip(held, rows)) and any(h != set(cut_moments(r)) for h, r in zip(held, rows)))
league_on(True); rows, ps = load()
ok("(#191) only the SINGLE pool on: a combo's cuts all stay", all(ps._hold(r["c"], set(cut_moments(r)), r["slp"]) == set(cut_moments(r)) for r in rows))
combo_pool(frozen={"nba|combo": True}); rows, ps = load()
ok("(#191) the combo pool frozen: a combo's cuts all stay", all(ps._hold(r["c"], set(cut_moments(r)), r["slp"]) == set(cut_moments(r)) for r in rows))
combo_pool(); E.CFG["loss_cut_state"] = False; rows, ps = load()
ok("(#191) the kill switch off: a combo's cuts all stay", all(ps._hold(r["c"], set(cut_moments(r)), r["slp"]) == set(cut_moments(r)) for r in rows))
E.CFG.pop("loss_cut_state", None)
league_on(True)
ok("the notch that sells sooner on the climb still looks like a gain (no phantom hold in the evidence)", total(ps.ds(rows, 1.0, 1.05)) > 0 and total(ps.ds(rows, 1.0, 1.05)) == total(up0))
# tighten-only: the veto only removes cut moments (on singles)
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows); league_on(True); E.ride_cache_clear(); rows, ps = load()
ok("tighten-only: the held set is always a subset of the original cut moments, never a new or moved one",
   all(ps._hold(r["c"], set(cut_moments(r)), r["slp"]) <= set(cut_moments(r)) for r in rows) and all(not ps._hold(r["c"], set(cut_moments(r)), r["slp"]) for r in rows))
extra = {max(cut_moments(rows[0])) + 3000}
ok("a cut moment far from any recorded row is never held, and none is ever added", ps._hold(rows[0]["c"], set(cut_moments(rows[0])) | extra, rows[0]["slp"]) == extra)

# 2. byte-identical wherever the veto does not apply (singles: the only kind live holds)
clear(); seed("single", 60); league_on(False); E.ride_cache_clear(); rows, ps = load()
def sig(ps, rows):
    return [(round(ps.ds(rows, a, b) and total(ps.ds(rows, a, b)), 2)) for a, b in ((1.0, 1.05), (1.0, 0.95), (1.0, 1.0), (1.05, 1.1))] + [round(sum(ps._res(r, 1.0, False) for r in rows), 2)]
base = sig(ps, rows)
up0, dn0 = ps.ds(rows, 1.0, 1.05), ps.ds(rows, 1.0, 0.95)
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows)
league_on(True)
veto_rows(rows); league_on(True); E.ride_cache_clear(); r1_, p1_ = load()
ok("positive control: with the veto on and recorded, a single's replay DIFFERS from no veto", sig(p1_, r1_) != base)
def ident(label, prep, undo=lambda: None):
    prep()
    E.ride_cache_clear()
    r2, p2 = load()
    same = sig(p2, r2) == base and [x[1] for x in p2.ds(r2, 1.0, 1.05)] == [x[1] for x in up0] and [x[1] for x in p2.ds(r2, 1.0, 0.95)] == [x[1] for x in dn0]
    ok(label, same)
    undo()
    E.ride_cache_clear()
ident("kill switch loss_cut_state off: the replay is identical to today's", lambda: setcfg(2, lcs=False), lambda: setcfg(2))
ident("the league's veto not turned on: identical", lambda: league_on(False), lambda: league_on(True))
ident("a frozen league: identical", lambda: league_on(True, frozen={"nba": True}), lambda: league_on(True))
ident("a cautious full-auto brake: identical", lambda: league_on(True, cautious=True), lambda: league_on(True))
def _damage(): open(E.LCS_FILE, "w").write("[1,2")
ident("a damaged state file: identical", _damage, lambda: league_on(True))
_role = E.ROLE_BACKUP
def _pi(): E.ROLE_BACKUP = True
def _mac(): E.ROLE_BACKUP = _role
ident("the Pi (never acts): identical", _pi, _mac)
def _boom(): E.lcs_replay_rows = lambda now=None: (_ for _ in ()).throw(ValueError("boom"))
_rr = E.lcs_replay_rows
ident("an error reading the shadow rows: identical (fail open)", _boom, lambda: setattr(E, "lcs_replay_rows", _rr))
E.lcs_replay_rows = _rr
def _acts_boom(): E.lcs_acts = lambda lg: (_ for _ in ()).throw(ValueError("boom"))
_ra = E.lcs_acts
ident("an error deciding whether the veto acts: identical (fail open)", _acts_boom, lambda: setattr(E, "lcs_acts", _ra))
E.lcs_acts = _ra
for label, kw in (("a row where the model would NOT veto", dict(would=0)), ("a row where a guard held the cut anyway", dict(guard="held")),
                  ("a row too far from the cut moment (stale)", dict(dt=900.0)), ("a row filed as a combo, not this single", dict(kind="combo"))):
    clear(); seed("single", 60); rows, ps = load(); veto_rows(rows, **kw); league_on(True); E.ride_cache_clear()
    r2, p2 = load()
    ok(label + ": identical", sig(p2, r2) == base)
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows, tick_for="KXMVE-OTHER"); league_on(True); E.ride_cache_clear()
r2, p2 = load()
ok("a row for a different bet: identical", sig(p2, r2) == base)
clear(); seed("single", 60); E.store_x("drop table loss_cut_state"); E.LCS_BUF["ddl"] = None; E.ride_cache_clear(); league_on(True)
r2, p2 = load()
ok("no shadow table at all: identical, and the replay does not create one", sig(p2, r2) == base and not E.store_rows("select 1 from sqlite_master where name='loss_cut_state'"))
# a row dated before the history window
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows); E.store_x("update loss_cut_state set ts = ts - ? ", (200 * DAY,)); league_on(True); E.ride_cache_clear()
r2, p2 = load()
ok("rows older than the shadow log's own keep window: identical", sig(p2, r2) == base)

# 3. the existing no-cut worlds are untouched: with veto rows for other bets and the league on, t_auto_ride_replay's crash world is the same
clear(); seed("plain", 90); E._lcs_table(); league_on(True)
rA, pA = load()
a1, a2 = [x[1] for x in pA.ds(rA, 1.0, 1.05)], [x[1] for x in pA.ds(rA, 1.0, 0.95)]
E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted) values(?,?,?,?,?,?,?,?,?,?)",
          (T(0), "KXMVE-plain3", "combo", "yes", "nba", "g", "ok", 0.1, 1, 0))
E.ride_cache_clear(); rB, pB = load()
ok("the plain crash world (no cut moments): identical with a veto row and the veto on, 15 bets move for one notch as before",
   [x[1] for x in pB.ds(rB, 1.0, 1.05)] == a1 and [x[1] for x in pB.ds(rB, 1.0, 0.95)] == a2 and sum(1 for x in a1 if x > 0) == 15 and min(a1) >= 0)

# 3b. long dips: ONE row per bet per 6 h (at the first cut candidate) stands for the whole episode, so every following cut moment of the same
#     run is held too (short dips show the veto's benefit, long dips its cost; holding only the first moments would hide the cost)
clear(); seed("mixed", 60, sg=True); rows, ps = load()
ncm = [len(cut_moments(r)) for r in rows]
ok("setup: the short dips have 1 cut moment, the long dips several", len(rows) == 60 and min(ncm) == 1 and max(ncm) >= 5 and ncm.count(1) == 30)
def mixed_sum(rr, pp):
    return round(sum(pp._res(r, 1.0, False) for r in rr), 2)
league_on(False); E.ride_cache_clear(); r0, p0 = load()
S0, up_0, dn_0 = mixed_sum(r0, p0), total(p0.ds(r0, 1.0, 1.05)), total(p0.ds(r0, 1.0, 0.95))
clear(); seed("mixed", 60, sg=True); rows, ps = load(); veto_rows(rows); league_on(True); E.ride_cache_clear()
rn, pn = load()
S_new, up_n, dn_n = mixed_sum(rn, pn), total(pn.ds(rn, 1.0, 1.05)), total(pn.ds(rn, 1.0, 0.95))
_gap = E.LCS["gap"]; E.LCS["gap"] = E.LCS["replay_win"]            # only the first moments held (the window-only version)
E.ride_cache_clear(); ro, po = load()
S_old = mixed_sum(ro, po)
E.LCS["gap"] = _gap; E.ride_cache_clear()
long_bets = [r for r in rn if len(cut_moments(r)) > 1]
ok("whole-episode hold: every cut moment of a long dip's run is held, not just the first", len(long_bets) == 30 and all(not pn._hold(r["c"], set(cut_moments(r)), r["slp"]) for r in long_bets))
ok("a long dip that is held rides to its LOSS, so the veto's cost shows (the window-only version hid it and read too optimistic)", S0 < S_new < S_old)
ok("...in numbers: no veto, window-only and whole-episode sums differ, and the whole-episode one is the most pessimistic of the held versions", len({S0, S_old, S_new}) == 3 and S_new < S_old)
ok("...and the evidence for a sooner-selling notch is higher with the full cost shown than with the window-only hold", up_n > total(po.ds(ro, 1.0, 1.05)))
# a run that breaks is a new, unrecorded dip: no veto for it
r1 = long_bets[0]; cm1 = sorted(cut_moments(r1))
far = {cm1[0], cm1[1], cm1[-1] + 2000}
ok("a run that breaks (a gap over SL_GAP between cut moments) ends the hold: the later, unrecorded dip is cut as before", pn._hold(r1["c"], far, r1["slp"]) == {cm1[-1] + 2000})

# 3b2. late game: the cut moments past LCS['late_elapsed'] of the game stay cuts (live stands the veto down there)
clear(); seed("late", 20, sg=True); rows, ps = load(); veto_rows(rows); league_on(True); E.ride_cache_clear(); rows, ps = load()
lr = rows[0]; lcm = sorted(cut_moments(lr)); at_ = {round(t_): cur for t_, cur in lr["slp"]}
pl_ = {x: E._sl_played("nba", at_[x]["KXNBAGAME-26NOV20DALNYG-DAL0"][1])[0] for x in lcm}
early_m = {x for x in lcm if pl_[x] < 0.9 - 1e-9}; late_m = {x for x in lcm if pl_[x] >= 0.9 - 1e-9}
ok("setup: the cut moments run from early Q4 into the last 10% of the game", len(early_m) >= 2 and len(late_m) >= 2)
held_r = ps._hold(lr["c"], set(lcm), lr["slp"])
ok("late game: the late cut moments stay in cut_at, only the early ones are held", held_r == late_m and held_r <= set(lcm))
ok("late game: with no score lines the clock is unknown, so nothing is held (fail open)", ps._hold(lr["c"], set(lcm), []) == set(lcm) and ps._hold(lr["c"], set(lcm), None) == set(lcm))
# two legs: the late rule looks at EVERY trouble leg, not just the first one
LA, LB = "KXNBAGAME-26NOV20DALNYG-DAL0", "KXNBAGAME-26NOV20DALNYG-DAL1"
c2 = dict(lr["c"], legs=[{"ticker": LA, "p": 0.4}, {"ticker": LB, "p": 0.4}])
EARLY, LATE = "DAL 60-80 NYG Q4 9:00", "DAL 60-82 NYG Q4 4:00"


def slp_of(a, b):
    return [(float(x), {k: v for k, v in ((LA, a), (LB, b)) if v is not None}) for x in lcm]


ok("two legs both trailing, leg 1 early and leg 2 past 90%: NOT held (every trouble leg is checked)", ps._hold(c2, set(lcm), slp_of((0.1, EARLY), (0.1, LATE))) == set(lcm))
ok("...and the other way round (leg 1 late, leg 2 early): NOT held", ps._hold(c2, set(lcm), slp_of((0.1, LATE), (0.1, EARLY))) == set(lcm))
ok("two legs both trailing and both early: the cut IS held (control)", ps._hold(c2, set(lcm), slp_of((0.1, EARLY), (0.1, EARLY))) < set(lcm))
ok("a leg missing from the score line: the other trouble leg decides (early: held)", ps._hold(c2, set(lcm), slp_of((0.1, EARLY), None)) < set(lcm))
ok("a leg missing from the score line: the other trouble leg decides (late: not held)", ps._hold(c2, set(lcm), slp_of((0.1, LATE), None)) == set(lcm))
ok("no leg at all on the score line at a cut moment: no trouble leg to judge, so the cut stays", ps._hold(c2, set(lcm), slp_of(None, None)) == set(lcm))
ok("a trouble leg whose score line has no readable clock: the cut stays", ps._hold(c2, set(lcm), slp_of((0.1, EARLY), (0.1, "no clock here"))) == set(lcm))
ok("a leg that is NOT trailing (above the cut line) is not a trouble leg: the early leg decides", ps._hold(c2, set(lcm), slp_of((0.1, EARLY), (0.9, LATE))) < set(lcm))
_late = E.LCS["late_elapsed"]; E.LCS["late_elapsed"] = 0.99
ok("late game: the cutoff is the LCS constant (at 99% the whole dip is held)", ps._hold(lr["c"], set(lcm), lr["slp"]) == set())
E.LCS["late_elapsed"] = _late
# history matches: shadow rows recorded in the last 10% of the game are not read back
E.store_x("update loss_cut_state set frac = 0.5")
ok("history: rows with the game mostly left are read", len(E.lcs_replay_rows()) == 20)
E.store_x("update loss_cut_state set frac = 0.10")
ok("history: a row at exactly the cutoff is not read by the replay", E.lcs_replay_rows() == {})
E.store_x("update loss_cut_state set frac = 0.05")
ok("history: a row after the cutoff is not read by the replay", E.lcs_replay_rows() == {})
E.store_x("update loss_cut_state set frac = 0.11")
ok("history: a row just before the cutoff is read", len(E.lcs_replay_rows()) == 20)
E.store_x("update loss_cut_state set frac = NULL")
ok("history: a row with no clock recorded (unknown clock = late) is not read", E.lcs_replay_rows() == {})
clear(); E.ride_cache_clear()

# 3c. a single the veto really holds
clear(); seed("single", 60)
league_on(False); E.ride_cache_clear(); rs0, ps0 = load()
ok("setup: the real loader reads the singles with a loss cut and one cut moment each", len(rs0) == 60 and all(r["c"]["kind"] == "single" and r["pr"]["loss"] for r in rs0) and all(len(cut_moments(r)) == 1 for r in rs0))
up_s0 = total(ps0.ds(rs0, 1.0, 1.05)); S_s0 = round(sum(ps0._res(r, 1.0, False) for r in rs0), 2)
ok("setup: veto rows for singles", veto_rows(rs0) == 60)
league_on(True); E.ride_cache_clear(); rs1, ps1 = load()
up_s1 = total(ps1.ds(rs1, 1.0, 1.05))
ok("a single's held cut changes its replayed outcome (the single rides to its win instead of the cut)", round(sum(ps1._res(r, 1.0, False) for r in rs1), 2) == round(sum(r["c"]["pl"] for r in rs1), 2) and S_s0 < round(sum(ps1._res(r, 1.0, False) for r in rs1), 2))
E.store_x("update loss_cut_state set kind='combo'"); E.ride_cache_clear(); rs2, ps2 = load()
ok("the same rows filed as combos never hold a single (kind must match)", round(sum(ps2._res(r, 1.0, False) for r in rs2), 2) == S_s0)

# 3d. a row inside the window but older than the shadow log's keep days is ignored; a row with no usable time is skipped without blanking the rest
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows); league_on(True); E.ride_cache_clear()
okrows = E.lcs_replay_rows()
_days = E.LCS["days"]; E.LCS["days"] = 0.001                      # every seeded row is now older than the keep window, yet within 150 s of its cut moment
E.ride_cache_clear(); r2, p2 = load()
ok("a row in the window but older than LCS['days'] is ignored (identical to no veto)", len(okrows) == 60 and E.lcs_replay_rows() == {} and sig(p2, r2) == base)
E.LCS["days"] = _days; E.ride_cache_clear(); r3, p3 = load()
ok("...and the same rows count again inside the keep window (control)", sig(p3, r3) != base)
E.store_x("insert into loss_cut_state(ts, ticker, kind, guard, would_veto) values('garbled', 'KXMVE-dip0', 'combo', 'ok', 1)")
ok("a row with an unusable time is skipped, the other rows still count", len(E.lcs_replay_rows()) == len(okrows))

# 3e. the cached passes (1500 s) never serve a stale veto: the switch, a freeze and a cautious brake act at once on the SAME object
clear(); seed("single", 60); rows, ps = load(); veto_rows(rows); league_on(True); E.ride_cache_clear()
rc, pc = load()
def msum(p_, r_):
    return round(sum(p_._res(r, 1.0, False) for r in r_), 2)
withv = msum(pc, rc)
league_on(False); E.ride_cache_clear(); r0_, p0_ = load(); S3e0 = msum(p0_, r0_); league_on(True); E.ride_cache_clear()
ok("setup: the veto changes the single's replay (so the checks below are not vacuous)", withv != S3e0)
setcfg(2, lcs=False)
ok("kill switch flipped off mid-look: the same cached passes replay with no veto", msum(pc, rc) == S3e0)
setcfg(2, lcs=True)
ok("...and back on: the veto is back", msum(pc, rc) == withv)
league_on(True, frozen={"nba": True})
ok("a freeze mid-look: no veto at once", msum(pc, rc) == S3e0)
league_on(True, cautious=True)
ok("the veto state file's own cautious flag mid-look: no veto at once", msum(pc, rc) == S3e0)
league_on(True)
ok("cleared: the veto is back", msum(pc, rc) == withv)
E._fa_update(lambda s_: s_.update(brake={"kind": "streak"}))      # the REAL full-auto brake, in combo_fullauto.json
ok("the hard full-auto brake tripped mid-look: no veto at once (same cached passes)", msum(pc, rc) == S3e0)
E._fa_update(lambda s_: s_.update(brake={}))
ok("...brake cleared: the veto is back", msum(pc, rc) == withv)
E._fa_update(lambda s_: s_.update(caution={"level": 1}))          # the soft brake's confidence level
ok("the soft caution level 1 mid-look: no veto at once (same cached passes)", msum(pc, rc) == S3e0)
E._fa_update(lambda s_: s_.update(caution={"level": 0}))
ok("...caution cleared: the veto is back", msum(pc, rc) == withv)

# 4. the real gate on a veto world: 0.05 steps, fences unchanged
def run_gate(ride, shares, looks=4, rowsfn=veto_rows, sg=False):
    league_on(True)
    for k in range(looks):
        clear(); seed("dip", 90, k, shares, sg=sg)
        if rowsfn:
            rr, _p = load(k); rowsfn(rr)
        if k == 0:
            fresh(ride)
        league_on(True); E.ride_cache_clear()
        tick(T(k))
    return vals().get(KEY)
lo, hi = E.ride_bounds(2)
v = run_gate(2, None, looks=1)
v_no = run_gate(2, None, looks=1, rowsfn=None)
ok("Balanced, combo veto rows recorded: a combo is never held, so the evidence is exactly what it is without them (one 0.05 notch)", v == v_no == 1.05)
vs = run_gate(2, None, looks=1, sg=True)
vs_no = run_gate(2, None, looks=1, rowsfn=None, sg=True)
ok("a single-only world (every bet filed as a single, the veto rows recorded): the gate runs and saves nothing or one 0.05 step inside Balanced's fence",
   all(x is None or (abs(round(x * 20) - x * 20) < 1e-9 and lo - 1e-9 <= x <= hi + 1e-9) for x in (vs, vs_no)))
seen = []
for k in range(6):
    clear(); seed("dip", 90, k, None); rr, _p = load(k); veto_rows(rr); league_on(True); E.ride_cache_clear()
    if k == 0:
        fresh(2); league_on(True)
    tick(T(k)); seen.append(vals().get(KEY))
ok("every value the veto world ever saves is a 0.05 step inside Balanced's fence", all(x is None or (abs(round(x * 20) - x * 20) < 1e-9 and lo - 1e-9 <= x <= hi + 1e-9) for x in seen))
for ride, label, shares, limit in ((0, "Cautious", CAUT, lambda x: x <= 1.0 + 1e-9), (3, "Bold", BOLD, lambda x: x >= 1.0 - 1e-9)):
    for withrows in (False, True):
        for k in range(4):
            clear(); seed("dip", 90, k, shares)
            if withrows:
                rr, _p = load(k); veto_rows(rr)
            if k == 0:
                fresh(ride)
            league_on(True); E.ride_cache_clear(); tick(T(k))
        ok(f"{label} slider{' with the veto recorded' if withrows else ''}: saved values stay inside its fence and on 0.05 steps",
           all(limit(x) and abs(round(x * 20) - x * 20) < 1e-9 for x in vals().values()))
ok("the step log carries no dollars", "$" not in json.dumps((E.fa_state().get("lessons") or {}).get("log")))
