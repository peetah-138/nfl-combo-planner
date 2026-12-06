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


def seed(kind, n, k=0, shares=None, tk="KXNBAGAME-26NOV20DALNYG-DAL"):
    """n settled one-pick combos (stake 5, pays 10). 'dip': the chance climbs from 50% to a 90% peak (smart sell's line is reached at a
    different scale on each of six offer-share groups), then falls to 10% for four minutes late in the game (the learned loss cut's guards
    hold on the fourth look) and then the pick WINS. 'plain' is t_auto_ride_replay's crash world (no score lines, no cut). Returns the items."""
    items = []
    for i in range(n):
        kick = float(int((T(k) - 7 * DAY + (i + 0.5) * (6.5 * DAY / n)) // 3600 * 3600))
        share = (shares or GROUPS)[i % len(shares or GROUPS)]
        t, cid = f"{tk}{i}", f"KXMVE-{kind}{i}"
        if kind == "dip":
            pts = [(0.40, None), (0.40, None)] + [(x / 100, "DAL 54-50 NYG Q2 5:00") for x in range(50, 91)] \
                + [(0.10, "DAL 60-80 NYG Q4 8:00")] * 4 + [(0.97, "DAL 90-80 NYG Q4 1:00"), (0.99, "DAL 92-80 NYG Q4 0:30")]
            won = True
        else:
            pts = [(x / 100, None) for x in range(40, 91)] + [(0.6, None), (0.3, None), (0.01, None)]
            won = False
        for j, (x, sc) in enumerate(pts):
            E.store_x("insert into ticks(ts, ticker, chance, state, score) values(?,?,?,?,?)", (kick + 60 * j, t, x, "in", sc))
            E.store_x("insert into offers values(?,?,?,?,?,?,?,?)", (kick + 60 * j, cid, x, 10.0, 10.0 * x, share * x * 10.0, 1, "hold"))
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


def veto_rows(rows, guard="ok", would=1, dt=20.0, kind="combo", tick_for=None):
    """one shadow row per bet, `dt` seconds after the bet's first replay cut moment (the live row is written at the live cut candidate)."""
    E._lcs_table()
    n = 0
    for r in rows:
        cm = sorted(cut_moments(r))
        if not cm:
            continue
        E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted) values(?,?,?,?,?,?,?,?,?,?)",
                  (cm[0] + dt, tick_for or r["c"]["market"], kind, "yes", "nba", r["c"]["market"], guard, 0.1, would, 0))
        n += 1
    return n


def load(k=0):
    by, ps = E._ride_load("ride", T(k))
    return by.get(KEY) or [], ps


def sig(ps, rows):
    return [(round(ps.ds(rows, a, b) and total(ps.ds(rows, a, b)), 2)) for a, b in ((1.0, 1.05), (1.0, 0.95), (1.0, 1.0), (1.05, 1.1))]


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

# 1. the veto holds the cut: the replayed outcome changes and the ride evidence flips
clear(); seed("dip", 60); rows, ps = load()
ok("a shadow row per bet was seeded", veto_rows(rows) == 60)
league_on(True)
rows, ps = load()
up1, dn1 = ps.ds(rows, 1.0, 1.05), ps.ds(rows, 1.0, 0.95)
ok("veto on and recorded: the held cut rides on to the win, so the notch that sells sooner now GIVES UP the win (evidence flips)", total(up1) < 0 and total(up1) < total(up0) and max(x[1] for x in up1) <= 0)
ok("...and the notch that sells later (loosening) now helps, where before it was neutral or worse", total(dn1) > total(dn0))
ok("the same multiplier still changes nothing", total(ps.ds(rows, 1.0, 1.0)) == 0.0)
res = [ps._res(r, 1.0, False) for r in rows]
ok("a held cut changes the replayed outcome of the bets that rode into the dip: they end at the win, +5.0", res.count(5.0) > 0 and all(x in (5.0,) or x > -5.0 for x in res))
# tighten-only: the veto only removes cut moments
ok("tighten-only: the held set is always a subset of the original cut moments, never a new or moved one",
   all(ps._hold(r["c"], set(cut_moments(r))) <= set(cut_moments(r)) for r in rows) and all(not ps._hold(r["c"], set(cut_moments(r))) for r in rows))
extra = {max(cut_moments(rows[0])) + 3000}
ok("a cut moment far from any recorded row is never held, and none is ever added", ps._hold(rows[0]["c"], set(cut_moments(rows[0])) | extra) == extra)

# 2. byte-identical wherever the veto does not apply
clear(); seed("dip", 60); rows, ps = load(); veto_rows(rows)
league_on(True)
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
                  ("a row too far from the cut moment (stale)", dict(dt=900.0)), ("a row for a single, not this combo", dict(kind="single"))):
    clear(); seed("dip", 60); rows, ps = load(); veto_rows(rows, **kw); league_on(True); E.ride_cache_clear()
    r2, p2 = load()
    ok(label + ": identical", sig(p2, r2) == base)
clear(); seed("dip", 60); rows, ps = load(); veto_rows(rows, tick_for="KXMVE-OTHER"); league_on(True); E.ride_cache_clear()
r2, p2 = load()
ok("a row for a different bet: identical", sig(p2, r2) == base)
clear(); seed("dip", 60); E.store_x("drop table loss_cut_state"); E.LCS_BUF["ddl"] = None; E.ride_cache_clear(); league_on(True)
r2, p2 = load()
ok("no shadow table at all: identical, and the replay does not create one", sig(p2, r2) == base and not E.store_rows("select 1 from sqlite_master where name='loss_cut_state'"))
# a row dated before the history window
clear(); seed("dip", 60); rows, ps = load(); veto_rows(rows); E.store_x("update loss_cut_state set ts = ts - ? ", (200 * DAY,)); league_on(True); E.ride_cache_clear()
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

# 4. the real gate on a veto world: 0.05 steps, fences unchanged
def run_gate(ride, shares, looks=4, rowsfn=veto_rows):
    league_on(True)
    for k in range(looks):
        clear(); seed("dip", 90, k, shares)
        if rowsfn:
            rr, _p = load(k); rowsfn(rr)
        if k == 0:
            fresh(ride)
        league_on(True); E.ride_cache_clear()
        tick(T(k))
    return vals().get(KEY)
lo, hi = E.ride_bounds(2)
v = run_gate(2, None, looks=1)
ok("Balanced, veto world: a notch that sells sooner no longer looks like a gain, so the gate does not tighten", v is None or v <= 1.0 + 1e-9)
v_no = run_gate(2, None, looks=1, rowsfn=None)
ok("positive control: the same bets WITHOUT the veto recorded do tighten, one 0.05 notch", v_no == 1.05)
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
