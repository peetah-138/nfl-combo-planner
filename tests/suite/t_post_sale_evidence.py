# CHECK: group=engine
# (#191) Post-sale evidence for combos, and the combo loss-cut veto it unlocks. (A) a cut combo's prices used to stop at its sale,
# so no combo cut could be scored against holding it; `combo_post_sale` now records them (record-only, bounded, no network, nothing
# under odds.lock). (B) the loss-cut veto may hold a combo's cut too, but ONLY where the combo pool ("league|combo": its own
# evidence, its own Undo/Freeze) passed the shared gate. Hold-only: it can turn a cut into a hold, never a hold into a cut.
# Fail-closed: unreadable file, kill switch, frozen, cautious brake, the Pi, any error = the cut goes ahead. No dollars anywhere.
import os, re, json, time, inspect, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False)
E.CFG.pop("loss_cut_state", None)
_abc = E.ap_brake_cautious
_raw = E._ap_raw_fa
T = "KXNBAGAME-26NOV19LALBOS-LAL"
T2 = "KXNBAGAME-26NOV19MIAORL-MIA"
CB = "KXMVECROSS-26NOV19AAA"
T0 = now - 86400 * 30
D = E.kalshi_discount(True)
HC = E.KNOB_HAIRCUT["combo"]


def fresh(st=None):
    E.save_json(E.LCS_FILE, st if st is not None else {"v": {}, "next": 0})
    E._ledger_table(); E._lcs_table(); E._pse_table()
    E.store_x("delete from loss_cut_state"); E.store_x("delete from sell_log"); E.store_x("delete from combo_post_sale")
    E.PSE_STATE.update(cands=(0.0, frozenset()), n={}, first={}, at={}, done={}, prune=0.0)
    E.LCS_BUF["rows"] = []


def lrow(tk, kind="combo", ts=None, lg="nba", game=None, acted=0, out=1, cutval=0.3, leg=T, frac=0.5, guard="ok"):
    E._lcs_table()
    E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, leg, leg_side, guard, p, would_veto, acted, out, cutval, frac) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (ts if ts is not None else now - 3600, tk, kind, "yes", lg, game or tk, leg, "yes", guard, 0.15, 1, acted, out, cutval, frac))


def lsale(tk, ts, offer=0.3, disc=None):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, offer, cost, pays, frac, chance, disc) values(?,?,?,?,?,?,?,?,?,?,?)",
              (ts, tk, "sold", "cut loss", "combo", offer, 5.0, 10, 1.0, 0.1, disc))
    return E._lcs_sale_per({"ts": ts, "ticker": tk, "kind": "combo", "offer": offer, "cost": 5.0, "pays": 10, "frac": 1.0, "chance": 0.1, "live": None, "disc": disc})


def legs(wc=0.15, oc=0.9, res=None, res2=None):
    return [{"ticker": T, "chance": wc, "live": wc, "res": res, "side": "yes"}, {"ticker": T2, "chance": oc, "live": oc, "res": res2, "side": "yes"}]


def cview(t=CB, group="cashed", lg=None):
    return {"combos": [{"t": t, "group": group, "legs": lg if lg is not None else legs()}], "singles": []}


def cnt():
    return E.store_rows("select count(*) n from combo_post_sale")[0]["n"]


# ================================================================ (A) the recorder
fresh()
E._pse_frac = lambda tk, side, n: {T: 0.4, T2: 0.8}.get(tk)
ok("(A) a cashed combo that no loss-cut row names is not recorded", E.pse_pass(cview(), now) == 0)
lrow(CB)
E.PSE_STATE["cands"] = (0.0, frozenset())
ok("(A) once a loss-cut row names it, one row is written", E.pse_pass(cview(), now) == 1)
ok("(A) the sample gap: a second call a moment later writes nothing", E.pse_pass(cview(), now + 5) == 0)
ok("(A) ...and one a full gap later writes again", E.pse_pass(cview(), now + E.PSE["every"] + 1) == 1)
r = E.store_rows("select q, lost, legs from combo_post_sale order by ts")[0]
lj = json.loads(r["legs"])
ok("(A) the combo chance is the product of the legs' chances", abs(r["q"] - 0.15 * 0.9) < 1e-4 and r["lost"] == 0)
ok("(A) each leg keeps ticker, chance and its share of the game left", [(x["tk"], x["frac"]) for x in lj] == [(T, 0.4), (T2, 0.8)] and lj[0]["q"] == 0.15)
ok("(A) a pending combo is not recorded here", E.pse_pass(cview(group="pending"), now + 999) == 0)
E.pse_pass(cview(lg=legs(res="no")), now + 2 * E.PSE["every"] + 5)
last = E.store_rows("select q, lost from combo_post_sale order by ts desc limit 1")[0]
ok("(A) a settled-no leg: combo chance 0 and flagged lost", last["q"] == 0.0 and last["lost"] == 1)
fresh(); lrow(CB)
E.pse_pass(cview(lg=legs(res="yes", res2="yes")), now)
ok("(A) the sample that settles every leg is written, then recording stops", cnt() == 1 and CB in E.PSE_STATE["done"] and E.pse_pass(cview(), now + 9999) == 0)
fresh(); lrow(CB)
E.pse_pass(cview(lg=[dict(x, live=None, chance=None) for x in legs()]), now)
ok("(A) a leg with no chance at all: combo chance None, never zero", E.store_rows("select q from combo_post_sale")[0]["q"] is None)

fresh(); lrow(CB)
_pc = E.PSE["per_combo"]; E.PSE["per_combo"] = 120
n_ = sum(E.pse_pass(cview(), now + i * (E.PSE["every"] + 1)) for i in range(E.PSE["per_combo"] + 40))
ok("(A) bounded: at most PSE['per_combo'] rows for one combo", n_ == E.PSE["per_combo"] == cnt())
E.PSE["per_combo"] = _pc
ok("(A) the row cap covers the whole age window (a record is never cut short by rows before its age)", E.PSE["per_combo"] >= E.PSE["age"] // E.PSE["every"])
fresh()
for i in range(E.PSE["max_combos"] + 10):
    lrow(CB + str(i))
vm = {"combos": [{"t": CB + str(i), "group": "cashed", "legs": legs()} for i in range(E.PSE["max_combos"] + 10)], "singles": []}
ok("(A) bounded: at most PSE['max_combos'] combos at once", E.pse_pass(vm, now) == E.PSE["max_combos"])
fresh()
for i in range(E.PSE["max_combos"] + 1):
    lrow(CB + str(i))
settled = {"combos": [{"t": CB + str(i), "group": "cashed", "legs": legs(res="yes", res2="yes")} for i in range(E.PSE["max_combos"])], "singles": []}
E.pse_pass(settled, now)
ok("(A) the combo cap is 'at once': after 40 settle, a 41st new combo is still recorded",
   len(E.PSE_STATE["n"]) == 0 and E.pse_pass(cview(t=CB + str(E.PSE["max_combos"])), now + 1) == 1)
fresh(); lrow(CB)
E.pse_pass(cview(), now)
ok("(A) bounded by age: nothing once the first sample is older than PSE['age']", E.pse_pass(cview(), now + E.PSE["age"] + 100) == 0)

fresh(); lrow(CB)
E.CFG["loss_cut_state"] = False
ok("(A) the kill switch off records nothing", E.pse_pass(cview(), now) == 0)
E.CFG["loss_cut_state"] = True
E.ROLE_BACKUP = True
ok("(A) the Pi records nothing", E.pse_pass(cview(), now) == 0)
E.ROLE_BACKUP = False
ok("(A) a missing view: nothing, no crash", E.pse_pass(None, now) == 0)
_sx = E.store_x
E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("(A) any error: nothing recorded, never raises", E.pse_pass(cview(), now) == 0)
E.store_x = _sx

ok("(A) the prune window is longer than the evidence lookback plus AP_HOLD", E.PSE["keep"] > E.LCS["days"] * 86400 + E.AP_HOLD)
fresh()
E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (now - E.PSE["keep"] - 100, "OLD", 0.1, 0, "[]"))
E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (now - (E.LCS["days"] * 86400 + E.AP_HOLD) - 100, "MID", 0.1, 0, "[]"))
E.pse_prune(now)
ok("(A) prune drops only rows past the window; one still inside the lookback + hold survives",
   {x["combo"] for x in E.store_rows("select combo from combo_post_sale")} == {"MID"})
om = E.PSE["max_rows"]; E.PSE["max_rows"] = 5
for i in range(9):
    E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (now - i, "CAP%d" % i, 0.1, 0, "[]"))
E.pse_prune(now); E.PSE["max_rows"] = om
ok("(A) the row cap drops the oldest", cnt() == 5)
ok("(A) the table is created idempotently, also after a fresh process", E._pse_table() and (E.PSE_STATE.__setitem__("ddl", None), E._pse_table())[1] is True)

src = "".join(inspect.getsource(getattr(E, f)) for f in ("pse_pass", "pse_sample", "pse_prune", "_pse_cands", "_pse_table", "_pse_frac", "_lcs_held_late_combo"))
ok("(A) the recorder never sleeps, fetches or touches odds.lock", not re.search(r"sleep|requests|urlopen|fetch_|http|odds\.lock|_market_results", src))
ok("(A) record_view calls it (the watcher's loop, with or without a screen open)", "pse_pass(view, now)" in inspect.getsource(E.record_view))


# slot leak: a combo that leaves the view before it is done frees its slot; the open-leg sampling rules
fresh(); lrow(CB)
E.pse_pass(cview(), now)
ok("(A) a recorded combo holds a slot", CB in E.PSE_STATE["n"])
E.pse_pass({"combos": [], "singles": []}, now + 10)
E.pse_pass(cview(t="OTHER"), now + 20)
ok("(A) a combo that left the view frees its slot", CB not in E.PSE_STATE["n"])
q_, l_, _ = E.pse_sample({"legs": [{"ticker": T, "chance": 0.15, "live": None, "res": None}, {"ticker": T2, "chance": 0.9, "live": 0.9, "res": None}]}, now)
ok("(A) an open leg with only a stored pre-game chance (no live price): combo chance None", q_ is None)
q_, l_, _ = E.pse_sample({"legs": [{"ticker": "KXNBAGAME-26NOV19LALBOS-LAL", "live": 0.5, "res": None}, {"ticker": "KXNBASPREAD-26NOV19LALBOS-LAL5", "live": 0.5, "res": None}]}, now)
ok("(A) two open legs from the same game (not independent): combo chance None", q_ is None)

# ================================================================ (A) the combo's late-held value
def post(rows, out=1, disc=None, lost_at=None, weak=T):
    """a cut combo row, then post-sale rows [(dt, q, weak chance, weak frac, other chance, other frac)]"""
    fresh(); lrow(CB, ts=T0, leg=weak, out=out)
    for dt, q, wc, wf, oc, of in rows:
        lg = [{"tk": T, "side": "yes", "q": wc, "res": "", "frac": wf}, {"tk": T2, "side": "yes", "q": oc, "res": "", "frac": of}]
        E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (T0 + dt, CB, q, 1 if lost_at == dt else 0, json.dumps(lg)))
    return E._lcs_held_late_combo({"ts": T0, "ticker": CB, "kind": "combo", "leg": weak}, float(out), disc)


TR = [(120, 0.14, 0.15, 0.5, 0.9, 0.9), (300, 0.1, 0.12, 0.05, 0.9, 0.5)]     # trouble leg, late at the second row
v = post(TR)
ok("(A) still trailing late: held = discount x combo chance x the combo haircut", v is not None and abs(v - round(HC * D * 0.1, 4)) < 1e-9)
v2 = post(TR, disc=0.99)
ok("(A) a gentler logged discount does not flatter the held side (the lower one is used)", v2 is not None and abs(v2 - round(HC * min(D, 0.99) * 0.1, 4)) < 1e-9)
v3 = post(TR, disc=0.6)
ok("(A) a harsher logged discount lowers the held value", v3 is not None and abs(v3 - round(HC * min(D, 0.6) * 0.1, 4)) < 1e-9 and v3 <= v)
ok("(A) the combo that WON in the end is still scored at the late sale value", post(TR, out=1) < 0.2)
ok("(A) an unusable logged discount is ignored", abs(post(TR, disc=7) - v) < 1e-9)
REC = [(120, 0.14, 0.15, 0.5, 0.9, 0.9), (300, 0.6, 0.7, 0.05, 0.9, 0.05)]
ok("(A) recovered above the line with EVERY leg's game late: held keeps how it ended (win)", post(REC, out=1) == 1)
ok("(A) ...and how it ended (loss)", post(REC, out=0) == 0)
REC2 = [(120, 0.14, 0.15, 0.5, 0.9, 0.9), (300, 0.6, 0.7, 0.05, 0.9, 0.5)]
ok("(A) P2: weakest leg late but another leg's game still in play, record just stops: NOT counted", post(REC2, out=1) is None)
ok("(A) P2 variant: a leg not started yet (no clock), record stops: NOT counted",
   post([(120, 0.1, 0.15, 0.5, 0.6, None), (300, 0.5, 0.8, 0.05, 0.6, None)], out=1) is None)
L = lambda tk, q, frac, res="": {"tk": tk, "side": "yes", "q": q, "res": res, "frac": frac}
def postl(rows, out=1):
    fresh(); lrow(CB, ts=T0, out=out)
    for dt, q, lj in rows:
        E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (T0 + dt, CB, q, 0, json.dumps(lj)))
    return E._lcs_held_late_combo({"ts": T0, "ticker": CB, "kind": "combo", "leg": T}, float(out), None)
ok("(A) P1: trouble leg's clock unreadable through the late stretch, combo then WON: NOT counted (the closing all-settled row is not 'decided')",
   postl([(120, 0.1, [L(T, 0.15, 0.5), L(T2, 0.9, 0.9)]), (300, 0.1, [L(T, 0.15, None), L(T2, 0.9, 0.5)]),
          (480, 0.1, [L(T, 0.15, None), L(T2, 0.9, 0.2)]), (660, 1.0, [L(T, 1.0, None, "yes"), L(T2, 1.0, None, "yes")])], out=1) is None)
ok("(A) P1 variant: no readable clock at all and the final row all settled: NOT counted",
   postl([(120, 0.1, [L(T, 0.15, 0.5), L(T2, 0.9, 0.9)]), (660, 1.0, [L(T, 1.0, None, "yes"), L(T2, 1.0, None, "yes")])], out=1) is None)
ok("(A) decided before the late stretch with nothing settled and every clock readable: still counted (the singles rule)",
   postl([(120, 0.99, [L(T, 0.99, 0.5), L(T2, 0.995, 0.5)]), (660, 1.0, [L(T, 1.0, None, "yes"), L(T2, 1.0, None, "yes")])], out=1) == 1)
ok("(A) every game late but one leg's chance unknown, record stops: NOT counted (a missing chance is never 'above the line')",
   postl([(120, 0.7, [L(T, 0.7, 0.05), L(T2, None, 0.05)])], out=1) is None)
ok("(A) P4: decided before the late mark, then a leg settles and the other falls to 30%, rows stop: NOT counted",
   postl([(120, 0.98, [L(T, 0.99, 0.5), L(T2, 0.99, 0.5)]), (300, 0.3, [L(T, 1.0, 0.4, "yes"), L(T2, 0.3, 0.4)])], out=1) is None)
ok("(A) P5: no rows from the cut until both legs are late and above the line: NOT counted (a hole before the first row)",
   postl([(4000, 0.9, [L(T, 0.95, 0.05), L(T2, 0.95, 0.05)])], out=1) is None)
ok("(A) a hole between two rows (watcher down) before the deciding row: NOT counted",
   postl([(120, 0.98, [L(T, 0.99, 0.5), L(T2, 0.99, 0.5)]), (3000, 0.98, [L(T, 0.99, 0.05), L(T2, 0.99, 0.05)])], out=1) is None)
ok("(A) the same record without the holes IS counted",
   postl([(120, 0.98, [L(T, 0.99, 0.5), L(T2, 0.99, 0.5)]), (300, 0.98, [L(T, 0.99, 0.05), L(T2, 0.99, 0.05)])], out=1) == 1)
ok("(A) the row cap covers every combo at once (pruning never cuts a live record's start)", E.PSE["max_rows"] >= E.PSE["max_combos"] * E.PSE["per_combo"])
ok("(A) one leg settled yes, the other trailing late with the clock gone: NOT counted",
   postl([(120, 0.1, [L(T, 0.15, 0.5), L(T2, 0.9, 0.5)]), (300, 0.15, [L(T, 0.15, None), L(T2, 1.0, None, "yes")])], out=1) is None)
ok("(A) the OTHER leg in trouble and late also counts (any trouble leg, as live)",
   post([(120, 0.3, 0.7, 0.5, 0.4, 0.5), (300, 0.1, 0.7, 0.5, 0.15, 0.05)]) is not None)
ok("(A) decided (97%) before the late stretch: held keeps how it ended", post([(120, 0.98, 0.99, 0.5, 0.99, 0.5)], out=1) == 1)
ok("(A) mid-game record still under the line: unknown, NOT counted", post([(120, 0.14, 0.15, 0.5, 0.9, 0.9)]) is None)
ok("(A) not decided and never late: NOT counted", post([(120, 0.9, 0.9, 0.5, 0.9, 0.9)]) is None)
ok("(A) no post-sale rows at all: NOT counted", post([]) is None)
ok("(A) rows only BEFORE the cut do not count", post([(-500, 0.1, 0.12, 0.05, 0.9, 0.5)]) is None)
ok("(A) a trouble leg with no readable clock: skipped, never guessed", post([(300, 0.1, 0.12, None, 0.9, 0.5)]) is None)
ok("(A) a late moment with no combo chance: NOT counted (missing is never zero)", post([(300, None, 0.12, 0.05, 0.9, 0.5)]) is None)
ok("(A) a leg lost while the combo ended lost: held paid nothing", post([(120, 0.0, 0.0, 0.5, 0.9, 0.5)], out=0, lost_at=120) == 0)
ok("(A) a leg lost yet the combo WON (a miss was allowed): NOT counted", post([(120, 0.0, 0.0, 0.5, 0.9, 0.5)], out=1, lost_at=120) is None)
ok("(A) a row with no weak leg: NOT counted", post(TR, weak=None) is None)
ok("(A) a SINGLE row is never read by the combo scorer", E._lcs_held_late_combo({"ts": T0, "ticker": T, "kind": "single", "leg": T}, 1.0) is None)
E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (T0 + 5, "BADJSON", 0.1, 0, "{not json"))
ok("(A) an unreadable stored row: None, never raises", E._lcs_held_late_combo({"ts": T0, "ticker": "BADJSON", "kind": "combo", "leg": T}, 1.0) is None)

# ================================================================ (B) the gate: its own pool
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("(B) a single's evidence does NOT turn the combo veto on", E.lcs_acts("nba", "combo") is False and E.lcs_acts("nba") is True)
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
ok("(B) the combo pool on: combos act, singles do not", E.lcs_acts("nba", "combo") is True and E.lcs_acts("nba") is False)
ok("(B) a mixed or unknown league never acts for combos", E.lcs_acts("mix", "combo") is False and E.lcs_acts(None, "combo") is False)
ok("(B) an unknown kind never acts", E.lcs_acts("nba", "hedge") is False)

live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.35}
SC = {"sc": live}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
NEED = [("yes", T)]


def review(kind="combo", guard_ok=True, sc=None):
    SC["sc"] = sc or live
    return E.lcs_review(CB if kind == "combo" else T, "x", NEED, {T: 0.6}, {T: 0.15}, 0.15, guard_ok, "" if guard_ok else "too early", kind=kind)


fresh({"v": {"nba|combo": 1}})
b, say = review()
ok("(B) pool on, guards passed, model says comeback: the cut is HELD, plain words, no dollars", b is True and "$" not in say and say)
ok("(B) hold-only: guards did not pass, so the veto never creates anything", review(guard_ok=False)[0] is False)
ok("(B) a blowout: no hold", review(sc=dict(live, me=70, opp=110, wp=0.02, frac=0.1, detail="Q4 2:00"))[0] is False)
open(E.LCS_FILE, "w").write("[1,2")
ok("(B) an unreadable state file: the cut goes ahead", review()[0] is False)
for name, st in (("the combo pool frozen", {"v": {"nba|combo": 1}, "frozen": {"nba|combo": True}}),
                 ("Freeze for every league", {"v": {"nba|combo": 1}, "frozen": {E.LCS_ALL: True}}),
                 ("the saved cautious flag", {"v": {"nba|combo": 1}, "cautious": True})):
    E.save_json(E.LCS_FILE, st)
    ok("(B) %s: the cut goes ahead" % name, review()[0] is False)
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
E.CFG["loss_cut_state"] = False
ok("(B) the kill switch off: the cut goes ahead", review()[0] is False)
E.CFG["loss_cut_state"] = True
E.ap_brake_cautious = lambda *a, **k: True
ok("(B) a cautious brake read live: the cut goes ahead", review()[0] is False)
E.ap_brake_cautious = _abc
E._ap_raw_fa = lambda: (None, "unreadable")
ok("(B) an unreadable brake counts as cautious: the cut goes ahead", review()[0] is False)
E._ap_raw_fa = _raw
E.ROLE_BACKUP = True
ok("(B) the Pi never holds", review()[0] is False)
E.ROLE_BACKUP = False
_c = E.lcs_collect
E.lcs_collect = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("(B) an error inside the review: no hold, no crash", review()[0] is False)
E.lcs_collect = _c
E.save_json(E.LCS_FILE, {"v": {"nba": 1, "nba|combo": 1}})
a1 = review(kind="single")
E.save_json(E.LCS_FILE, {"v": {"nba": 1}})
ok("(B) a single's decision is the same with combo state present or not", a1[0] is True and review(kind="single")[0] is True)
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
ok("(B) combo pool on but the single pool off: a single is NOT held", review(kind="single")[0] is False)

# the 90% stand-down for combos (hold-only: late, or an unreadable clock, means the cut goes ahead)
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}})
ok("(B) combo, 90% played: stands down, the cut goes ahead", review(sc=dict(live, frac=0.10, detail="Q4 4:48"))[0] is False)
ok("(B) combo, just before the stand-down: still held", review(sc=dict(live, frac=0.12, detail="Q4 5:45"))[0] is True)
ok("(B) combo, unreadable clock: no hold", review(sc=dict(live, frac=None))[0] is False)

# ================================================================ (B) the evidence: its own pool
win80 = lambda i: 1 if i % 5 else 0


def seed(n, prefix, out=win80, lg="nba", post_rows=True):
    """n cut combos (acted=0), each with a real logged sale and a post-sale record that ends trailing late, with a high combo chance"""
    for i in range(n):
        tk = "KXMVE%s%d" % (prefix, i)
        ts = T0 + i * 3600
        lrow(tk, ts=ts, lg=lg, game="%sG%d" % (prefix, i), out=out(i) if callable(out) else out)
        lsale(tk, ts + 60, 0.3)
        if post_rows:
            lgj = [{"tk": T, "side": "yes", "q": 0.12, "res": "", "frac": 0.05}, {"tk": T2, "side": "yes", "q": 0.9, "res": "", "frac": 0.5}]
            E.store_x("insert into combo_post_sale values(?,?,?,?,?)", (ts + 300, tk, 0.108, 0, json.dumps(lgj)))


fresh(); seed(2, "Z")
rs = E._lcs_rows(now)
sp = E._lcs_sale_per({"ts": 0, "ticker": "x", "kind": "combo", "offer": 0.3, "cost": 5.0, "pays": 10, "frac": 1.0, "chance": 0.1, "live": None, "disc": None})
ok("(B) a cut combo is scored in its own pool 'nba|combo', one per game", len(rs) == 2 and all(r["lg"] == "nba|combo" for r in rs))
ok("(B) d = discounted, haircut late hold minus the real sale", abs(rs[0]["d"] - (round(HC * D * 0.108, 4) - sp)) < 1e-9)
fresh(); seed(3, "Y", post_rows=False)
ok("(B) cut combos with no post-sale record are not counted", E._lcs_rows(now) == [])
fresh(); seed(1, "X", lg="mix")
ok("(B) a mixed-league combo is scored under mix|combo, which never gets a gate", [r["lg"] for r in E._lcs_rows(now)] == ["mix|combo"])

fresh(); seed(30, "W")
E.lcs_tick(now)
stt = E._lcs_state()
ok("(B) 30 strong combo games step ONLY the combo pool on", stt["v"].get("nba|combo") == 1 and stt["v"].get("nba") != 1)
ok("(B) the step is logged in plain words with no dollars", stt["log"] and stt["log"][-1]["league"] == "nba|combo" and "$" not in json.dumps(stt["log"]))
ok("(B) lcs_acts agrees: combos act, singles do not", E.lcs_acts("nba", "combo") is True and E.lcs_acts("nba") is False)
ok("(B) the push says 'NBA combos', no dollars", any("NBA combos" in p_ for p_ in E.LCS_BUF["push"]) and not any("$" in p_ for p_ in E.LCS_BUF["push"]))
fresh(); seed(30, "V", post_rows=False)
E.lcs_tick(now)
ok("(B) no post-sale record, no evidence, no step", E._lcs_state()["v"].get("nba|combo") != 1)
fresh(); seed(15, "U")
E.lcs_tick(now)
ok("(B) under the 20-game minimum: no step", E._lcs_state()["v"].get("nba|combo") != 1)
fresh(); seed(30, "T")
E.ap_brake_cautious = lambda *a, **k: True
E.lcs_tick(now)
E.ap_brake_cautious = _abc
ok("(B) a cautious brake blocks the step ON", E._lcs_state()["v"].get("nba|combo") != 1)
fresh({"v": {}, "next": 0, "frozen": {"nba|combo": True}}); seed(30, "S")
E.lcs_tick(now)
ok("(B) a frozen combo pool takes no step", E._lcs_state()["v"].get("nba|combo") != 1)
fresh(); seed(30, "R")
E.ROLE_BACKUP = True; E.lcs_tick(now); E.ROLE_BACKUP = False
ok("(B) the Pi never steps", E._lcs_state()["v"].get("nba|combo") != 1)
fresh(); seed(30, "Q", lg="mix")
E.lcs_tick(now)
ok("(B) a mixed-league combo pool never turns on", not [k for k, x in E._lcs_state()["v"].items() if x == 1])
fresh()
for i in range(30):                                          # strong SINGLE evidence only
    lrow("SG%d" % i, kind="single", ts=T0 + i * 3600, game="SGG%d" % i, acted=1, out=win80(i), cutval=0.15)
E.lcs_tick(now)
stt = E._lcs_state()
ok("(B) strong single evidence turns the single pool on and the combo pool stays off", stt["v"].get("nba") == 1 and stt["v"].get("nba|combo") != 1)
ok("(B) ...so a combo cut still goes ahead there", E.lcs_acts("nba", "combo") is False and review()[0] is False)
E.save_json(E.LCS_FILE, {"v": {"nba|combo": 1}, "frozen": {"nba": True}})
ok("(B) Freeze of the base league also freezes its combo pool", E.lcs_acts("nba", "combo") is False)
# acted=1 combo rows from before the combo veto existed (no 90% stand-down then) are not evidence
fresh()
for i in range(30):
    lrow("KXMVEO%d" % i, ts=E.LCS_COMBO_HELD_FROM - 86400 * 5 + i * 60, game="OG%d" % i, acted=1, out=1 if i % 5 else 0, cutval=0.15)
ok("(B) old held-combo rows (before the combo veto's deploy date) feed no combo evidence", [r for r in E._lcs_rows(now) if r["lg"] == "nba|combo"] == [])
fresh()
# just after the veto's deploy date, but never older than the real-clock lookback (a fixed HELD_FROM + 1h aged out of it)
for i in range(3):
    lrow("KXMVEN%d" % i, ts=max(E.LCS_COMBO_HELD_FROM, now - 86400) + 3600 + i * 60, game="NG%d" % i, acted=1, out=1, cutval=0.15)
ok("(B) held-combo rows after it do count", len([r for r in E._lcs_rows(now) if r["lg"] == "nba|combo"]) == 3)
fresh({"v": {"nba|combo": 1}, "step_at": {"nba|combo": now - 86400 * 2}, "next": 0})
for i in range(E.KNOB_HOLD_MIN):
    lrow("KXMVEH%d" % i, ts=now - 7200 + i * 60, game="HG%d" % i, acted=1, out=0, cutval=0.3)
E.lcs_tick(now)
ok("(B) combos held that did worse than cutting put the combo pool back off", E._lcs_state()["v"].get("nba|combo") == 0)

# ================================================================ (B) undo, freeze, view, log
fresh({"v": {"nba": 1, "nba|combo": 1}})
vw = E.lcs_view()
ok("(B) the Settings line names both", "NBA combos" in vw["text"] and vw["leagues"] == ["nba"] and vw["combo_leagues"] == ["nba|combo"] and vw["can_undo"])
ok("(B) lcs_undo on the combo key turns only the combo pool off, held 14 days", E.lcs_undo("nba|combo", now) == 0)
stt = E._lcs_state()
ok("(B) ...the single key is untouched", stt["v"].get("nba") == 1 and stt["v"].get("nba|combo") == 0 and stt["holds"]["nba|combo"] > now + E.AP_HOLD - 5 and "nba" not in stt["holds"])
fresh({"v": {"nba": 1, "nba|combo": 1}})
okk, msg = E.lcs_undo_act()
stt = E._lcs_state()
ok("(B) the one Undo covers both pools, in plain words", okk and "NBA combos" in msg and stt["v"].get("nba") == 0 and stt["v"].get("nba|combo") == 0 and "$" not in msg)
fresh({"v": {"nba|combo": 1}})
ok("(B) Undo is offered when only a combo pool is on", E.lcs_view()["can_undo"] is True and E.lcs_undo_act()[0] is True)
fresh({"v": {}})
ok("(B) nothing on: nothing to undo", E.lcs_undo_act()[0] is False and E.lcs_view()["can_undo"] is False)
fresh({"v": {"nba|combo": 1}, "frozen": {E.LCS_ALL: True}})
ok("(B) Freeze stops the combo pool too", E.lcs_acts("nba", "combo") is False and E.lcs_view()["frozen"] is True)
fresh({"v": {"nba|combo": 1}, "log": [{"at": now, "league": "nba|combo", "from": 0, "to": 1, "why": "the cuts it would hold back did better held"}]})
ent = E.lcs_entries(now)
ok("(B) the Autopilot log says 'NBA combos', not the raw key", ent and "NBA combos" in ent[0][1] and "|" not in ent[0][1])
fresh({"v": {"nba": 1}})
vw = E.lcs_view()
ok("(B) a file with no combo keys: the old view, no combo pool", vw["leagues"] == ["nba"] and vw["combo_leagues"] == [] and "combos" not in vw["text"])
ok("(B) no dollar sign in the view or the log", "$" not in json.dumps(E.lcs_view()) and "$" not in json.dumps(E.lcs_entries()))

# ================================================================ (B) hold-only
ok("(B) lcs_review's block needs guard_ok", "block = bool(guard_ok and would" in inspect.getsource(E.lcs_review))

# ================================================================ (#200) the done memory evicts the oldest
fresh()
E._pse_frac = lambda tk, side, n: {T: 0.4, T2: 0.8}.get(tk)
lrow(CB)
E.PSE_STATE["done"].update({f"OLD{i}": None for i in range(2001)})
E.pse_pass(cview(), now)
ok("(#200) past 2000 done combos the oldest is evicted and the newest kept (no full reset)", len(E.PSE_STATE["done"]) == 2000
   and "OLD0" not in E.PSE_STATE["done"] and "OLD1" in E.PSE_STATE["done"] and "OLD2000" in E.PSE_STATE["done"])
E._pse_done("OLD5")
ok("(#200) re-marking a done combo makes it the newest", list(E.PSE_STATE["done"])[-1] == "OLD5" and len(E.PSE_STATE["done"]) == 2000)
print("done")
