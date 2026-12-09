# CHECK: group=engine
# The per-game action chooser, PR C (CUT and HEDGE go live): in Full auto, for an ordinary held combo, a CUT (sale under what was paid) or a
# HEDGE verdict that beats HOLD by the margin acts, but only in a league whose own record FOR THAT ACTION has passed the evidence gate
# (HEDGE: the strict gate, more episodes and t >= 3). Gate not passed, stale, kill switch off, record-only rows off, Full auto off, a frozen
# full-slate ticket, an armed loss rule: nothing. One try, no retries. Every live action leaves an acted evidence row. No dollar amounts.
import os, io, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, auto_sell=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.5, True, 0)], "cost": 10, "p": 0.5, "pays": 20, "won_some": False, "left": 1}
BOOK = {"bid": 0.45, "ask": 0.48}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
FA = {"on": True}
E.fa_state = lambda: {"on": FA["on"]}
E.ROLE_BACKUP = False
GATE_OK = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "QUALIFIES", "n": 30, "need": 20, "hold_n": 9}}}
GATE_NO = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


def offer_for(x, t0):
    return {"offer": x, "frac": 1.0, "rfq": "x", "contracts": 20, "at": t0}


def mkgate(cut="QUALIFIES", hedge="QUALIFIES", sell="QUALIFIES", at=None, lg="nba"):
    a = NOW if at is None else at
    d = lambda v, n=40, need=20: {lg: {"verdict": v, "n": n, "need": need, "hold_n": 9}}
    return {"at": a, "ran": a, "by": d(sell), "act": {"CUT": d(cut), "HEDGE": d(hedge, 40, 30)}}


GATE_ALL = mkgate()
hl_armed = dict(h, p=0.2, legs_left=[(0.2, True, 0)])      # low enough that the existing learned loss cut is armed on it
hl = dict(h, p=0.3, legs_left=[(0.3, True, 0)])               # a combo that is losing: low chance, so holding is worth little
HGD = {"ticker": "HT", "n": 20, "locked": 14.0, "cost": 2.0, "done": 0}
HG = {"hg": dict(HGD), "ok": True, "guard": (True, "")}
HCAP = {"v": 5.0}
FAC = {"on": True, "brake": None, "room": 50.0, "free": 50.0, "slots": 2}
HEDGES_F = os.path.join(E.HERE, "hedges.json")
E.HEDGES = HEDGES_F
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
E.hedge_beats = lambda *a, **k: True
E.hedge_cap_now = lambda: HCAP["v"]
E.hedge_guard = lambda t, h_, hg0, now=None: HG["guard"]
E.hedge_fresh = lambda t, h_, whole: (dict(HG.get("fresh") or HG["hg"]), "") if HG["ok"] and HG["hg"] else (None, "no fresh price for the hedge")
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E.manual_selling = lambda t: False
E.trading_paused = lambda: False
E.restriction_holding = lambda *a, **k: False
E.hold_refusal = lambda *a, **k: (False, "")
E.can_trade = lambda: True
E.hands_off = lambda t: False
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.save_json(E.LCS_FILE, {"v": {}})
OFF = {"o": offer_for(8.0, NOW)}
E.fresh_offer = lambda t: OFF["o"]
SC["sc"] = live
CALLS = []


def reset_hedges():
    E.save_json(HEDGES_F, {})
    E._HEDGE_UNSURE_MEM.clear(); E._HEDGE_FILLED.clear()


# ---- the gate per action
gate(GATE_ALL)
ok("gate: each action reads its own record", all(E.chooser_live_gate("nba", NOW, a)[0] for a in ("SELL", "CUT", "HEDGE")))
gate(mkgate(cut="COLLECTING"))
ok("gate: a league live for SELL but not for CUT", E.chooser_live_gate("nba", NOW, "SELL")[0] and not E.chooser_live_gate("nba", NOW, "CUT")[0])
gate(mkgate(hedge="FAILS"))
ok("gate: a league live for SELL and CUT but not for HEDGE", E.chooser_live_gate("nba", NOW, "CUT")[0] and not E.chooser_live_gate("nba", NOW, "HEDGE")[0])
gate(mkgate(sell="COLLECTING"))
ok("gate: CUT and HEDGE live while SELL is not", not E.chooser_live_gate("nba", NOW, "SELL")[0] and E.chooser_live_gate("nba", NOW, "CUT")[0] and E.chooser_live_gate("nba", NOW, "HEDGE")[0])
gate(mkgate(at=NOW - 7 * 3600))
ok("gate: a read older than the freshness limit is not live for either", not E.chooser_live_gate("nba", NOW, "CUT")[0] and not E.chooser_live_gate("nba", NOW, "HEDGE")[0])
gate(GATE_ALL)
ok("gate: another league and an unknown action fail closed", not E.chooser_live_gate("nfl", NOW, "CUT")[0] and not E.chooser_live_gate("nba", NOW, "DOUBLE")[0]
   and not E.chooser_live_gate("", NOW, "HEDGE")[0] and not E.chooser_live_gate(None, NOW, "CUT")[0])
g_old = json.loads(json.dumps(GATE_ALL)); g_old.pop("act")
gate(g_old)
ok("gate: a cache with no per-action record is not live for CUT or HEDGE (but SELL is unchanged)", not E.chooser_live_gate("nba", NOW, "CUT")[0]
   and not E.chooser_live_gate("nba", NOW, "HEDGE")[0] and E.chooser_live_gate("nba", NOW, "SELL")[0])

# ---- the evidence gate pieces
def mk(i, would, g, acted=0, tk=None, lg="nba"):
    return {"ts": 1000.0 + i * 50000.0, "ticker": tk or "G%d" % i, "league": lg, "would_do": would, "rules_did": "HOLD", "gain_c": g, "acted": acted}
cuts = [mk(i, "CUT", 10.0 + (1 if i % 2 else -1)) for i in range(30)]
ok("rows: the action filter counts only that action", E.chooser_gate_rows(cuts + [mk(100 + i, "SELL", -50.0) for i in range(30)], group="nba", action="CUT")["verdict"] == "QUALIFIES")
ok("rows: without the filter the other action's losses count (PR B shape unchanged)", E.chooser_gate_rows(cuts + [mk(100 + i, "SELL", -50.0) for i in range(30)], group="nba")["verdict"] != "QUALIFIES")
hed = [mk(i, "HEDGE", 10.0 + (1 if i % 2 else -1)) for i in range(25)]
ok("rows: 25 hedge episodes pass the plain gate", E.chooser_gate_rows(hed, group="nba", action="HEDGE")["verdict"] == "QUALIFIES")
ok("rows: 25 hedge episodes do NOT pass the strict gate (more episodes needed)", E.chooser_gate_rows(hed, group="nba", action="HEDGE", t_bar=E.KNOB_EVIDENCE_STRICT["se"], min_n=E.HEDGE_MIN_N)["verdict"] != "QUALIFIES")
hed2 = [mk(i, "HEDGE", 5.0 + (10 if i % 2 else -10)) for i in range(40)]
ok("rows: a thin edge (t under 3) passes plain but not the strict gate", E.chooser_gate_rows(hed2, group="nba", action="HEDGE")["verdict"] == "QUALIFIES"
   and E.chooser_gate_rows(hed2, group="nba", action="HEDGE", t_bar=E.KNOB_EVIDENCE_STRICT["se"], min_n=E.HEDGE_MIN_N)["verdict"] != "QUALIFIES")
ok("rows: live acted CUT rows that did worse than holding fall out", E.chooser_gate_rows(cuts + [mk(100 + i, "CUT", -12.0 + (1 if i % 2 else -1), acted=1, tk="G%d" % i) for i in range(30)], group="nba", action="CUT")["verdict"] != "QUALIFIES")

# the refresh reads each action's own live=1 rows
E._chooser_table()
E.store_x("delete from chooser_shadow")
INSR = "insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, live, scored, q) values (?,?,?,?,?,?,?,?,?,1,0.5)"
for i in range(30):
    E.store_x(INSR, (1000.0 + i * 30000.0, "K%d" % i, "combo", "yes", "nba", "CUT", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))      # cut record: good
    E.store_x(INSR, (1000.0 + i * 30000.0, "Q%d" % i, "combo", "yes", "nfl", "CUT", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 0))     # pregame: never counts
    E.store_x(INSR, (1000.0 + i * 30000.0, "X%d" % i, "combo", "yes", "mls", "CUT", "HOLD", -9.0, 1))                                # losing cuts
for i in range(25):
    E.store_x(INSR, (1000.0 + i * 30000.0, "Y%d" % i, "combo", "yes", "nba", "HEDGE", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))   # hedge: not enough for strict
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("refresh: a league with a clear cut record is live for CUT", E.chooser_live_gate("nba", NOW, "CUT")[0])
ok("refresh: pregame rows and losing cuts do not count", not E.chooser_live_gate("nfl", NOW, "CUT")[0] and not E.chooser_live_gate("mls", NOW, "CUT")[0])
ok("refresh: the same league is NOT live for HEDGE on the strict bar", not E.chooser_live_gate("nba", NOW, "HEDGE")[0])
# the strict bar's t alone: enough episodes (40, over the 30 minimum) and a t between 2 and 3: passes the plain bar, still learning on the strict one
for i in range(40):
    E.store_x(INSR, (1000.0 + i * 30000.0, "Z%d" % i, "combo", "yes", "nhl", "HEDGE", "HOLD", 5.0 + (10.0 if i % 2 else -10.0), 1))
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
r_thin = E.chooser_gate_rows(hed2, group="nba", action="HEDGE")
ok("refresh strict: the thin-edge fixture really has 2 < t < 3 with 40 episodes", 2.0 < (r_thin.get("t") or r_thin.get("hold_t") or 0) < 3.0 or print(r_thin))
ok("refresh strict: 40 hedge episodes with t between 2 and 3 are NOT live for HEDGE (the t bar alone)", not E.chooser_live_gate("nhl", NOW, "HEDGE")[0])
ok("refresh: with no SELL rows the league is not live for SELL", not E.chooser_live_gate("nba", NOW, "SELL")[0])
for i in range(25, 45):
    E.store_x(INSR, (1000.0 + i * 30000.0, "Y%d" % i, "combo", "yes", "nba", "HEDGE", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("refresh: enough hedge episodes with a clear edge: live for HEDGE", E.chooser_live_gate("nba", NOW, "HEDGE")[0])
real_rows = E.store_rows
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
E.chooser_live_refresh(NOW + 9000, force=True)
E.store_rows = real_rows
ok("refresh: a failed read clears every action (fails closed)", not any(E.chooser_live_gate("nba", NOW + 9000, a)[0] for a in ("SELL", "CUT", "HEDGE")))
E.store_x("delete from chooser_shadow")

# ---- the picks (memory only)
gate(GATE_ALL); E.SCORES_BY["nba"]["at"] = NOW; E.CFG.update(auto_hedge=False)
pk = E.chooser_cut_pick("C1", hl, NOW)
ok("cut pick: a losing combo with a real offer under what was paid: a pick with a line", pk is not None and 0 < pk["line"] <= 8.0 and pk["league"] == "nba" and pk["gain_c"] > 5.0)
ok("cut pick: the hedge pick is nothing when no hedge is on offer", E.chooser_hedge_pick("C1", hl, NOW) is None)
ok("cut pick: the SELL pick does not take a loss verdict", E.chooser_live_pick("C1", hl, NOW) is None)
# a chooser SALE never goes on top of a hedge (PR C review): same pick, with and without a hedge on record
E.CFG["chooser_live"] = True
OFF["o"] = offer_for(14.0, NOW)
ok("sell pick: a profitable combo with a good bid and no hedge is picked", E.chooser_live_pick("C1", hl, NOW) is not None)
for lab_, hv_ in (("a hedge on record", {"n": 5.0}), ("a hedge marked for a look", {"check": 1})):
    E.save_json(HEDGES_F, {"C1": hv_})
    ok("sell pick: %s means no chooser sale" % lab_, E.chooser_live_pick("C1", hl, NOW) is None)
    ok("sell recheck: %s means no chooser sale" % lab_, E.chooser_recheck("C1", hl, offer_for(14.0, NOW), "SELL")[0] is False)
reset_hedges()
OFF["o"] = offer_for(14.0, NOW)
ok("sell recheck: with no hedge the same sale passes", E.chooser_recheck("C1", hl, offer_for(14.0, NOW), "SELL")[0] is True)
OFF["o"] = None
OFF["o"] = offer_for(0.2, NOW)
ok("cut pick: an offer so low that holding wins is a hold", E.chooser_cut_pick("C1", hl, NOW) is None)
OFF["o"] = None
ok("cut pick: no real offer holds", E.chooser_cut_pick("C1", hl, NOW) is None)
OFF["o"] = offer_for(8.0, NOW)
for nm, gt in (("cut gate not passed", mkgate(cut="COLLECTING")), ("cut gate failed", mkgate(cut="FAILS")), ("stale gate", mkgate(at=NOW - 7 * 3600))):
    gate(gt)
    ok("cut pick: %s gives nothing" % nm, E.chooser_cut_pick("C1", hl, NOW) is None)
gate(mkgate(sell="COLLECTING"))
ok("cut pick: a league live for CUT is live whatever SELL says", E.chooser_cut_pick("C1", hl, NOW) is not None)
gate(GATE_ALL)
E.CFG["chooser_cuthedge"] = False
ok("cut pick: its own kill switch off gives nothing", E.chooser_cut_pick("C1", hl, NOW) is None)
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_live"] = False
ok("cut pick: the SELL switch is a separate switch (cut still works)", E.chooser_cut_pick("C1", hl, NOW) is not None)
E.CFG["chooser_live"] = True
E.CFG["chooser_shadow"] = False
ok("cut pick: record-only rows off: no cut (no evidence recording, no live action)", E.chooser_cut_pick("C1", hl, NOW) is None and E.chooser_cuthedge_on() is False)
E.CFG["chooser_shadow"] = True
FA["on"] = False
ok("cut pick: Full auto off gives nothing", E.chooser_cut_pick("C1", hl, NOW) is None)
FA["on"] = True
E.ROLE_BACKUP = True
ok("cut pick: the backup copy gives nothing", E.chooser_cut_pick("C1", hl, NOW) is None)
E.ROLE_BACKUP = False
reset_hedges(); E.save_json(HEDGES_F, {"C1": {"n": 5.0}})
ok("cut pick: a hedged combo is left to the rules", E.chooser_cut_pick("C1", hl, NOW) is None)
E.save_json(HEDGES_F, {"C1": {"check": True}})
ok("cut pick: a hedge marked for a look is left alone too", E.chooser_cut_pick("C1", hl, NOW) is None)
reset_hedges()
SC["sc"] = None
ok("cut pick: no score holds", E.chooser_cut_pick("C1", hl, NOW) is None)
SC["sc"] = live
ok("cut pick: bad input never raises", E.chooser_cut_pick("C1", None, NOW) is None and E.chooser_cut_pick("C1", {}, NOW) is None)
ok("cut pick: a spread leg holds", E.chooser_cut_pick("C1", dict(hl, need=[(("yes", "KXNBASPREAD-26NOV19LALBOS-LAL5"), "Lakers")]), NOW) is None)

# the hedge pick
E.CFG["auto_hedge"] = True
OFF["o"] = offer_for(4.0, NOW)
hp = E.chooser_hedge_pick("C1", hl, NOW)
ok("hedge pick: a losing combo where hedging beats holding by the margin: a pick", hp is not None and hp["league"] == "nba" and hp["gain_c"] > 5.0)
for nm, gt in (("hedge gate not passed", mkgate(hedge="COLLECTING")), ("hedge gate failed", mkgate(hedge="FAILS")), ("stale gate", mkgate(at=NOW - 7 * 3600))):
    gate(gt)
    ok("hedge pick: %s gives nothing" % nm, E.chooser_hedge_pick("C1", hl, NOW) is None)
gate(mkgate(cut="COLLECTING", sell="COLLECTING"))
ok("hedge pick: live for HEDGE is live whatever CUT and SELL say", E.chooser_hedge_pick("C1", hl, NOW) is not None)
gate(GATE_ALL)
E.CFG["chooser_cuthedge"] = False
ok("hedge pick: its kill switch off gives nothing", E.chooser_hedge_pick("C1", hl, NOW) is None)
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_shadow"] = False
ok("hedge pick: record-only rows off gives nothing", E.chooser_hedge_pick("C1", hl, NOW) is None)
E.CFG["chooser_shadow"] = True
FA["on"] = False
ok("hedge pick: Full auto off gives nothing", E.chooser_hedge_pick("C1", hl, NOW) is None)
FA["on"] = True
E.save_json(HEDGES_F, {"C1": {"n": 5.0}})
ok("hedge pick: already hedged gives nothing (no second hedge)", E.chooser_hedge_pick("C1", hl, NOW) is None)
reset_hedges()
E.CFG["auto_hedge"] = False
ok("hedge pick: auto-hedge off gives nothing", E.chooser_hedge_pick("C1", hl, NOW) is None)
E.CFG["auto_hedge"] = True

# ---- the recheck, CUT
E.CFG["auto_hedge"] = False
OFF["o"] = offer_for(8.0, NOW)
o = offer_for(8.0, NOW)
E.time.time = lambda: NOW
ok("recheck cut: everything holds: ok", E.chooser_recheck("C1", hl, o, "CUT")[0] is True)
ok("recheck cut: the SELL recheck refuses a loss", E.chooser_recheck("C1", hl, o, "SELL")[0] is False)
ok("recheck cut: an unknown action is refused", E.chooser_recheck("C1", hl, o, "HEDGE")[0] is False)
gate(mkgate(cut="COLLECTING"))
ok("recheck cut: the cut gate failing between pick and sale: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
gate(mkgate(at=NOW - 7 * 3600))
ok("recheck cut: a stale gate: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
gate(GATE_ALL)
E.CFG["chooser_cuthedge"] = False
ok("recheck cut: kill switch off meanwhile: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_shadow"] = False
ok("recheck cut: record-only rows off: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
E.CFG["chooser_shadow"] = True
FA["on"] = False
ok("recheck cut: Full auto switched off meanwhile: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
FA["on"] = True
E.ROLE_BACKUP = True
ok("recheck cut: backup copy: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
E.ROLE_BACKUP = False
E.save_json(HEDGES_F, {"C1": {"n": 5.0}})
ok("recheck cut: hedged meanwhile: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
reset_hedges()
ok("recheck cut: part of the position only: no", E.chooser_recheck("C1", hl, dict(o, frac=0.5, contracts=10), "CUT")[0] is False)
ok("recheck cut: an estimate is not a real offer: no", E.chooser_recheck("C1", hl, dict(o, rfq="estimate"), "CUT")[0] is False)
ok("recheck cut: an old offer: no", E.chooser_recheck("C1", hl, dict(o, at=NOW - 3600), "CUT")[0] is False)
ok("recheck cut: an offer too low for cutting to beat holding by the margin: no", E.chooser_recheck("C1", hl, offer_for(0.3, NOW), "CUT")[0] is False)
BS = dict(BOOK); BOOK.update(bid=0.0)
ok("recheck cut: no bid on the open leg: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
BOOK.clear(); BOOK.update(bid=0.45, ask=1.0)
ok("recheck cut: one-sided book: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
BOOK.clear(); BOOK.update(BS)
rfl = E.fresh_live_score
E.fresh_live_score = lambda *a, **k: (None, "stale")
ok("recheck cut: a score that is not fresh: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
E.fresh_live_score = rfl
SC["sc"] = dict(live, state="pre")
ok("recheck cut: no game in play: no", E.chooser_recheck("C1", hl, o, "CUT")[0] is False)
SC["sc"] = live
ok("recheck cut: a price at or over what was paid is never a cut", E.chooser_recheck("C1", dict(hl, cost=3.0), o, "CUT")[0] is False)
dq = E.combo_decide
E.combo_decide = lambda inp, *a, **k: dict(dq(inp, *a, **k), action="CUT", reason="forced")
ok("recheck cut: refuses a verdict of CUT on a net that is not under cost", E.chooser_recheck("C1", dict(hl, cost=3.0), o, "CUT")[0] is False)
E.combo_decide = dq
ok("recheck cut: a broken input never raises", E.chooser_recheck("C1", None, None, "CUT")[0] is False)
E.time.time = time.time

# ---- the live CUT path through auto_sell_now, every trading call faked
REAL_ACCEPT = E.accept_cash
ON_OFFER = {"fn": None}
E.fetch_account = lambda **k: ((ON_OFFER["fn"] or (lambda: None))(), ([{"ticker": "C1", "status": "pending", "pays": 20}], None))[1]
REAL_SOLD_TODAY = E.sold_today
E.sold_today = lambda: 0
E.smart_sell_singles = lambda: []
ACC = {"ctx": []}
E.accept_cash = lambda t, floor=None: (CALLS.append(("accept", t, floor)), ACC["ctx"].append((bool(getattr(E._CASH_CTX, 'one', False)), floor)), "✅ sold")[2]


def fake_hedge(t, hg=None, auto=False):
    CALLS.append(("hedge", t, auto))
    if HG.get("fill", 1.0) > 0:
        e = E.load_json(HEDGES_F, {})
        e[t] = {"n": (e.get(t) or {}).get("n", 0) + hg["n"] * HG.get("fill", 1.0)}
        E.save_json(HEDGES_F, e)
        E._HEDGE_FILLED[t] = hg["n"] * HG.get("fill", 1.0)
    return HG.get("msg", "✅ hedged")


REAL_PH = E.place_hedge
E.place_hedge = fake_hedge
E.kalshi_send = lambda *a, **k: (CALLS.append(("send",)), {})[1]
E.get_cash_offer = lambda t, f=1.0: (CALLS.append(("offer", t, f)), dict(OFF["o"] or offer_for(8.0, E.time.time()), at=E.time.time()))[1]
RUN = {"n": 0}
plan = {"acts": {}}
real_time_time = time.time


def scenario(tag, hold=None, price=8.0, passes=1, step=100, on_offer=None, stale=False):
    CALLS.clear(); ACC["ctx"].clear(); E.COMBO_WAIT.clear(); reset_hedges()
    RUN["n"] += 1
    t0 = NOW + 20000 * RUN["n"]
    for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told", "ch_line", "ch_pick"):
        E.MINE[k_] = {}
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    outs = []
    try:
        for k in range(passes):
            SC["sc"] = live
            E.time.time = lambda k=k: t0 + k * step
            E.SCORES_BY["nba"]["at"] = t0 + k * step
            E.CH_LIVE["at"] = t0 + k * step - (7 * 3600 if stale else 0)
            OFF["o"] = offer_for(price, t0 + k * step)
            ON_OFFER["fn"] = on_offer
            E.MINE["cash"] = {"C1": dict(OFF["o"])}
            E.MINE["hold"] = {"C1": dict(hold or hl)}
            with contextlib.redirect_stdout(io.StringIO()):
                outs.append(E.auto_sell_now(plan))
    finally:
        E.time.time = real_time_time
    log = ""
    if os.path.exists(E.SELL_LOG):
        recs = [json.loads(x) for x in open(E.SELL_LOG, encoding="utf-8")]
        for rc in recs:
            rc.pop("when", None)
        log = json.dumps(recs, sort_keys=True, default=str)
    return [c for c in CALLS if c[0] == "accept"], json.dumps({"outs": outs, "calls": CALLS, "log": log}, sort_keys=True, default=str), log, outs


E.CFG.update(chooser_live=True, chooser_cuthedge=True, chooser_shadow=True, auto_hedge=False, auto_sell=True)
gate(GATE_ALL)
acc, txt, log, outs = scenario("cut go")
ok("live cut: gate passed + margin: exactly one sale, through the normal accept path", len(acc) == 1 and acc[0][1] == "C1")
ok("live cut: logged as a per-game cut decision in cents with no dollar signs", '"why": "chooser cut"' in log and '"result": "sold"' in log and "$" not in log and "$" not in "".join(str(o_) for o_ in outs))
ok("live cut: ONE try (single-try marker on) and no cost floor", ACC["ctx"] == [(True, None)])
ok("live cut: the marker is cleared afterwards", getattr(E._CASH_CTX, 'one', False) is False)
ok("live cut: no hedge order came from it", not [c for c in CALLS if c[0] in ("hedge", "send")])
acc_t, _, _, _ = scenario("twice quickly", passes=2, step=30)
ok("live cut: asked again inside 90 seconds? no, one sale only", len(acc_t) == 1)
gate(mkgate(cut="COLLECTING"))
acc0, txt0, _, _ = scenario("no gate")
ok("live cut: gate not passed: no sale", acc0 == [])
gate(GATE_ALL)
acc0b, _, _, _ = scenario("stale gate", stale=True)
ok("live cut: a gate read older than six hours: no sale", acc0b == [])
gate(GATE_ALL)
E.CFG["chooser_cuthedge"] = False
acc1, txt1, _, _ = scenario("kill")
ok("live cut: its kill switch off: no sale, identical to the unpassed gate", acc1 == [] and txt1 == txt0)
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_shadow"] = False
acc2, _, _, _ = scenario("shadow off")
ok("live cut: record-only rows off: no sale", acc2 == [])
E.CFG["chooser_shadow"] = True
FA["on"] = False
acc3, txt3, _, _ = scenario("manual")
ok("live cut: Full auto off: no sale, identical to the unpassed gate", acc3 == [] and txt3 == txt0)
FA["on"] = True
gate(mkgate(sell="QUALIFIES", cut="COLLECTING"))
acc4, _, _, _ = scenario("sell live only")
ok("live cut: a league live for SELL but not CUT never cuts", acc4 == [])
gate(GATE_ALL)
real_fs = E.fs_frozen
E.fs_frozen = lambda hold: (set(), {"C1"})
acc5, _, _, _ = scenario("frozen")
E.fs_frozen = real_fs
ok("live cut: a frozen full-slate ticket is untouched", acc5 == [])
E.CFG["auto_sell"] = False
acc6, _, _, _ = scenario("autosell off")
E.CFG["auto_sell"] = True
ok("live cut: automatic selling off: nothing", acc6 == [])
E.trading_paused = lambda: True
acc7, _, _, _ = scenario("paused")
E.trading_paused = lambda: False
ok("live cut: Pause stops it", acc7 == [])
E.sold_today = lambda: 99
acc8, _, _, _ = scenario("capped")
E.sold_today = lambda: 0
ok("live cut: the daily cap stops it", acc8 == [])
acc9, _, _, _ = scenario("low offer", price=0.3)
ok("live cut: an offer too low for the cut to beat holding: no sale", acc9 == [])
E.save_json(HEDGES_F, {})
accA, _, _, _ = scenario("go again")
ok("live cut: and it works again once those are cleared (no stuck state)", len(accA) == 1)
BS = dict(BOOK); BOOK.clear(); BOOK.update(bid=0.0, ask=0.5)
accB, _, _, _ = scenario("onesided")
BOOK.clear(); BOOK.update(BS)
ok("live cut: a one-sided book: no sale", accB == [])
# the hold value rises between the pick and the sale: the recheck on the real offer stops it
def swing():
    E.MINE["hold"]["C1"]["p"] = 0.99
accC, _, logC, _ = scenario("hold value rose", on_offer=swing)
ok("live cut: the hold value rose between the pick and the sale: no sale", accC == [])
# no double act with the loss rules: a combo already low enough for the learned loss cut is the rule's alone, even with the gates passed
E.CFG["auto_hedge"] = True
E.CFG["chooser_graduated"] = False                   # (graduated live) with it ON the chooser's own numbers overrule the fixed loss cut in its share: t_chooser_graduated_live.py tests that
accE, _, logE, _ = scenario("armed loss cut", hold=hl_armed)
ok("no double act: a combo where the learned loss cut is armed gets no chooser cut and no chooser hedge", accE == [] and 'chooser' not in logE and not [c for c in CALLS if c[0] == "hedge"])
E.CFG["auto_hedge"] = False
E.CFG["chooser_graduated"] = True
E.CFG.update(stop_loss=True)
real_slc = E.stop_loss_check
E.stop_loss_check = lambda *a, **k: (True, "")
accD, _, logD, _ = scenario("stop-loss ready")
ok("no double act: a stop-loss that is ready: the chooser cut stays out (the rule's own try only)", not any('"why": "chooser cut"' in logD for _ in (0,)))
E.stop_loss_check = real_slc; E.CFG["stop_loss"] = False
src_asn = ENG[ENG.index("\ndef auto_sell_now("):]
src_asn = src_asn[:src_asn.index("\n\n\ndef ", 10)]
ok("no double act: the pick is only asked where no loss rule is ready, armed or held back", "elif not loss_block:" in src_asn and "loss_block = bool(sl_ready.get(t) or ((cut_ready.get(t) or cut_trig.get(t)) and not gd_sell))" in src_asn)
ok("no double act: the 90 second ask throttle and the selling mark gate the pick", "time.time() - asked.get(t, 0) >= 90" in src_asn and 'MINE.get("selling", set())' in src_asn)

# cancelled first accept is not retried
real_flex_on, real_flex_dec = E.flex_on, E.flex_decide
FLEX = []
E.flex_on = lambda: True
E.flex_decide = lambda *a, **k: (FLEX.append(1), real_flex_dec(*a, **k))[1]
ACC1 = []
E.accept_cash = REAL_ACCEPT
E.accept_once = lambda o, t=None: (ACC1.append(o["offer"]), "cancelled")[1]
E._cash_pause = lambda s: None
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], 300.0, None)
OFFERS = [7.5, 7.2, 7.1]
real_goff = E.get_cash_offer
E.get_cash_offer = lambda t, f=1.0: (CALLS.append(("offer", t, f)), dict(offer_for(OFFERS.pop(0) if OFFERS else 7.0, E.time.time()), at=E.time.time()))[1]
accR, _, logR, _ = scenario("cancelled")
ok("one try: a cancelled first cut accept is not retried on a fresh worse offer", len(ACC1) <= 1 and '"result": "sold"' not in logR)
ok("one try: no Flexible price on a chooser cut", FLEX == [])
ok("one try: the single-try marker is cleared afterwards", getattr(E._CASH_CTX, 'one', False) is False)
m_awr = mutate("_accept_with_retries", 'one = auto and bool(getattr(_CASH_CTX, "one", False))', "one = False")
ACC1.clear(); OFFERS[:] = [7.5, 7.2, 7.1]
real_awr = E._accept_with_retries
E._accept_with_retries = m_awr
try:
    scenario("cancelled mutant")
finally:
    E._accept_with_retries = real_awr
ok("one try: a mutant that allows retries is caught", len(ACC1) > 1)
E.flex_on, E.flex_decide, E.get_cash_offer = real_flex_on, real_flex_dec, real_goff
E.accept_cash = lambda t, floor=None: (CALLS.append(("accept", t, floor)), ACC["ctx"].append((bool(getattr(E._CASH_CTX, 'one', False)), floor)), "✅ sold")[2]
E.fetch_account = lambda **k: ((ON_OFFER["fn"] or (lambda: None))(), ([{"ticker": "C1", "status": "pending", "pays": 20}], None))[1]

# ---- the live HEDGE path
E.CFG.update(auto_hedge=True)
OFFH = 4.0
gate(GATE_ALL)
acc, txt, logH, outsH = scenario("hedge go", price=OFFH)
hcalls = [c for c in CALLS if c[0] == "hedge"]
ok("live hedge: gate passed + margin: exactly one hedge order, no sale", len(hcalls) == 1 and hcalls[0][2] is True and acc == [])
ok("live hedge: logged as a per-game hedge decision, no dollar signs", '"why": "chooser hedge"' in logH and '"result": "hedged"' in logH and "$" not in logH and "$" not in "".join(str(o_) for o_ in outsH))
acc_h2, _, _, _ = scenario("hedge twice quickly", price=OFFH, passes=2, step=30)
ok("live hedge: asked again inside 90 seconds: one order only", len([c for c in CALLS if c[0] == "hedge"]) == 1)
acc_h3, _, _, _ = scenario("hedge twice later", price=OFFH, passes=2, step=200)
ok("live hedge: once hedged, never a second chooser hedge", len([c for c in CALLS if c[0] == "hedge"]) == 1)
scenario("hedge stale gate", price=OFFH, stale=True)
ok("live hedge: a gate read older than six hours: no order", not [c for c in CALLS if c[0] == "hedge"])
for nm, gt in (("gate not passed", mkgate(hedge="COLLECTING")), ("gate failed", mkgate(hedge="FAILS"))):
    gate(gt); scenario(nm, price=OFFH)
    ok("live hedge: %s: no order" % nm, not [c for c in CALLS if c[0] == "hedge"])
gate(GATE_ALL)
gate(mkgate(sell="QUALIFIES", cut="QUALIFIES", hedge="COLLECTING"))
scenario("hedge not strict", price=OFFH)
ok("live hedge: a league live for SELL and CUT but not HEDGE never hedges", not [c for c in CALLS if c[0] == "hedge"])
gate(GATE_ALL)
E.CFG["chooser_cuthedge"] = False
scenario("hedge kill", price=OFFH)
ok("live hedge: kill switch off: no order", not [c for c in CALLS if c[0] == "hedge"])
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_shadow"] = False
scenario("hedge shadow off", price=OFFH)
ok("live hedge: record-only rows off: no order", not [c for c in CALLS if c[0] == "hedge"])
E.CFG["chooser_shadow"] = True
FA["on"] = False
scenario("hedge manual", price=OFFH)
FA["on"] = True
ok("live hedge: Full auto off: no order", not [c for c in CALLS if c[0] == "hedge"])
E.CFG["auto_hedge"] = False
scenario("hedge setting off", price=OFFH)
E.CFG["auto_hedge"] = True
ok("live hedge: the auto-hedge setting off: no order", not [c for c in CALLS if c[0] == "hedge"])
real_fs = E.fs_frozen
E.fs_frozen = lambda hold: (set(), {"C1"})
scenario("hedge frozen", price=OFFH)
E.fs_frozen = real_fs
ok("live hedge: a frozen full-slate ticket gets no hedge", not [c for c in CALLS if c[0] == "hedge"])
E.trading_paused = lambda: True
scenario("hedge paused", price=OFFH)
E.trading_paused = lambda: False
ok("live hedge: Pause stops it", not [c for c in CALLS if c[0] == "hedge"])
E.sold_today = lambda: 99
scenario("hedge capped", price=OFFH)
E.sold_today = lambda: 0
ok("live hedge: the daily cap stops it", not [c for c in CALLS if c[0] == "hedge"])
E.can_trade = lambda: False
scenario("hedge cannot trade", price=OFFH)
E.can_trade = lambda: True
ok("live hedge: Kalshi not taking orders: none", not [c for c in CALLS if c[0] == "hedge"])
E.hands_off = lambda t: True
scenario("hedge hands off", price=OFFH)
E.hands_off = lambda t: False
ok("live hedge: a hands-off combo: none", not [c for c in CALLS if c[0] == "hedge"])
# the hedge side guards
HG["guard"] = (False, "waiting to confirm")
scenario("hedge unconfirmed", price=OFFH)
HG["guard"] = (True, "")
ok("live hedge: the existing hedge guards (fresh score, confirmations) must pass", not [c for c in CALLS if c[0] == "hedge"])
HG["ok"] = False
scenario("hedge stale price", price=OFFH)
HG["ok"] = True
ok("live hedge: no fresh price on the hedge side: none", not [c for c in CALLS if c[0] == "hedge"])
HCAP["v"] = 1.0
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
scenario("hedge over cap", price=OFFH)
HCAP["v"] = 5.0
ok("live hedge: costing more than the hedge cap: none", not [c for c in CALLS if c[0] == "hedge"])
HG["hg"] = dict(HGD, cost=12.0)
scenario("hedge over stake", price=OFFH)
HG["hg"] = dict(HGD)
ok("live hedge: costing more than the original stake: none", not [c for c in CALLS if c[0] == "hedge"])
HG["hg"] = dict(HGD, n=10.0)
scenario("hedge partial cover", price=OFFH)
HG["hg"] = dict(HGD)
ok("live hedge: a hedge that does not cover the whole position: none", not [c for c in CALLS if c[0] == "hedge"])
HG["hg"] = dict(HGD, done=3.0)
scenario("hedge already part done", price=OFFH)
HG["hg"] = dict(HGD)
ok("live hedge: some of it already bought: none", not [c for c in CALLS if c[0] == "hedge"])
for nm, key, val in (("braked", "brake", {"kind": "day"}), ("no money room today", "room", 1.0), ("no free money", "free", 1.0), ("no open slot", "slots", 0), ("off", "on", False)):
    old = FAC[key]; FAC[key] = val
    scenario("hedge fa " + nm, price=OFFH)
    FAC[key] = old
    ok("live hedge: Full auto's own limits (%s): none" % nm, not [c for c in CALLS if c[0] == "hedge"])
def fa_boom(*a, **k): raise RuntimeError("x")
real_fac = E.fa_check; E.fa_check = fa_boom
scenario("hedge fa unreadable", price=OFFH)
E.fa_check = real_fac
ok("live hedge: Full auto's limits unreadable: none (fails closed)", not [c for c in CALLS if c[0] == "hedge"])
scenario("hedge again", price=OFFH)
ok("live hedge: and it works again once those are cleared", len([c for c in CALLS if c[0] == "hedge"]) == 1)
# the whole position must still be pending
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 7}], None)
scenario("hedge position changed", price=OFFH)
E.fetch_account = lambda **k: ((ON_OFFER["fn"] or (lambda: None))(), ([{"ticker": "C1", "status": "pending", "pays": 20}], None))[1]
ok("live hedge: the position changed since the pick: none", not [c for c in CALLS if c[0] == "hedge"])
# the hedge value must still win on the fresh price
scenario("hedge no longer wins", price=OFFH, on_offer=swing)
ok("live hedge: a fresh price where hedging no longer beats holding by the margin: none", not [c for c in CALLS if c[0] == "hedge"])
# hedge is one order: a refusal is not retried, and is logged without a hedge record
HG["msg"] = "❌ refused"; HG["fill"] = 0.0
scenario("hedge refused", price=OFFH)
HG.pop("msg"); HG.pop("fill")
lg_ref = open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
ok("live hedge: a refused order is one order, logged as failed, no hedge result", len([c for c in CALLS if c[0] == "hedge"]) == 1 and '"result": "hedge failed"' in lg_ref and '"result": "hedged"' not in lg_ref)
HG["msg"] = "⚠️ unsure"; HG["fill"] = 0.0
scenario("hedge unsure", price=OFFH)
HG.pop("msg"); HG.pop("fill")
lg_un = open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
ok("live hedge: an unknown outcome is marked for a look, not retried", len([c for c in CALLS if c[0] == "hedge"]) == 1 and '"result": "hedge check"' in lg_un)
HG["msg"] = "✅ hedged"; HG["fill"] = 0.0     # a check-mark but no count of what filled (a failed save): never "hedge failed"
scenario("hedge no count", price=OFFH)
HG.pop("msg"); HG.pop("fill")
lg_nc = open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
ok("live hedge: a check-mark with no fill count is logged as a check, not as failed", '"result": "hedge check"' in lg_nc and '"result": "hedge failed"' not in lg_nc and len([c for c in CALLS if c[0] == "hedge"]) == 1)
# ---- the REAL place_hedge (only Kalshi's reply and the save are faked): what the chooser logs for each real outcome
def real_hedge_run(tag, send, save_fails=False):
    real_send, real_upd = E.kalshi_send, E.hedges_update
    E.CH_BUF["rows"].clear()
    E.place_hedge = REAL_PH
    E.kalshi_send = send
    if save_fails:
        def bad(*a, **k): raise OSError("disk full")
        E.hedges_update = bad
    HG["hg"] = dict(HGD, price=0.4, fee=0.1, name="the other team")
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            scenario(tag, price=OFFH)
    finally:
        E.place_hedge, E.kalshi_send, E.hedges_update = fake_hedge, real_send, real_upd
        HG["hg"] = dict(HGD)
    return open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
sends = []
def send_full(*a, **k):
    if a and a[0] == "DELETE":     # (review follow-up) the stale cash-out request is cancelled first: not an order
        return {}
    sends.append(a); return {"fill_count": "20"}
lg_full = real_hedge_run("real full fill", send_full)
def acted_hedge_rows():
    return [r for r in E.CH_BUF["rows"] if r.get("acted") and r.get("would_do") == "HEDGE"]
ok("real hedge: a full fill writes one acted HEDGE row", len(acted_hedge_rows()) == 1 or print("rows", E.CH_BUF["rows"]))
ok("real hedge: a full fill logs hedged", len(sends) == 1 and '"result": "hedged"' in lg_full and '"result": "hedge failed"' not in lg_full)
sends.clear()
lg_ns = real_hedge_run("real fill, save fails", send_full, save_fails=True)
ok("real hedge: a fill whose save failed is logged hedged (never 'hedge failed'), one order, counted by the daily cap",
   len(sends) == 1 and '"result": "hedged"' in lg_ns and '"result": "hedge failed"' not in lg_ns and REAL_SOLD_TODAY() >= 1)
ok("real hedge: a fill whose save failed still writes its acted HEDGE row", len(acted_hedge_rows()) == 1)
def send_unknown(*a, **k):
    if a and a[0] == "DELETE":     # (review follow-up) the stale cash-out request is cancelled first: not an order
        return {}
    sends.append(a); raise TimeoutError("no answer")
sends.clear()
lg_unk = real_hedge_run("real unknown outcome", send_unknown)
ok("real hedge: an unknown outcome logs 'hedge check' (not failed, not hedged), one order, no retry", len(sends) == 1
   and '"result": "hedge check"' in lg_unk and '"result": "hedge failed"' not in lg_unk and '"result": "hedged"' not in lg_unk)
ok("real hedge: an unknown outcome counts toward the daily cap", REAL_SOLD_TODAY() >= 1)
ok("real hedge: an unknown outcome writes NO acted row", not acted_hedge_rows())
ok("real hedge: the combo is handed off afterwards (hedge_unsure)", E.hedge_unsure("C1"))
def send_none(*a, **k):
    if a and a[0] == "DELETE":     # (review follow-up) the stale cash-out request is cancelled first: not an order
        return {}
    sends.append(a); return {"fill_count": "0"}
sends.clear()
lg_none = real_hedge_run("real no fill", send_none)
ok("real hedge: no fill logs hedge failed and no hedge", len(sends) == 1 and '"result": "hedge failed"' in lg_none and '"result": "hedged"' not in lg_none)
# (review follow-up) an error AFTER the order went out is an unknown outcome: handed off, logged as a 'hedge check' (counts toward the cap), never silent
_real_ld = E.log_decision
def _ld_boom(rec):
    if rec.get("result") == "hedged":
        raise OSError("log full")
    return _real_ld(rec)
E.log_decision = _ld_boom
sends.clear()
try:
    lg_err = real_hedge_run("fill then a logging error", send_full)
finally:
    E.log_decision = _real_ld
ok("real hedge: an error after a filled order is logged as a hedge check, one order, no retry", len(sends) == 1 and '"result": "hedge check"' in lg_err and "$" not in lg_err)
ok("real hedge: an error after a filled order hands the combo off", E.hedge_unsure("C1"))
HG["fill"] = 0.5
scenario("hedge partial fill", price=OFFH)
HG.pop("fill")
lg_pf = open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""
ok("live hedge: a partial fill is recorded for the part bought and never topped up", len([c for c in CALLS if c[0] == "hedge"]) == 1 and '"result": "hedged"' in lg_pf)
real_acct = E.fetch_account
# the daily cap counts a hedge
E.fetch_account = real_acct
ok("daily cap: a chooser hedge counts toward it", '"result": "hedged"' in open("wahome/engine.py", encoding="utf-8").read().split("def sold_today")[1][:500])


# ---- the hedge order itself, every guard re-read on its own (called directly, so the pick's own guards cannot hide a missing one)
def act(hold=None, pk=None, setup=None, teardown=None):
    gate(GATE_ALL); E.CH_LIVE["at"] = time.time()
    E.SCORES_BY["nba"]["at"] = time.time(); SC["sc"] = live
    OFF["o"] = offer_for(4.0, time.time()); CALLS.clear(); reset_hedges()
    E.CFG.update(auto_hedge=True, chooser_cuthedge=True, chooser_shadow=True)
    out = []
    if setup: setup()
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = E.chooser_hedge_act("C1", hold or hl, pk or {"league": "nba", "gain_c": 9.0}, out)
    finally:
        if teardown: teardown()
    return r, len([c for c in CALLS if c[0] == "hedge"]), out
r_, n_, out_ = act()
ok("hedge order: everything clear: exactly one order and a plain note with no dollar sign", r_ is True and n_ == 1 and out_ and all("$" not in x for x in out_))
HG["fill"] = 0.5
r_p, n_p, out_p = act()
HG.pop("fill", None)
ok("hedge order: a partial fill says it bought part of the other side", n_p == 1 and any("bought part of the other side of" in x for x in out_p))
HG["fill"] = 0
r_k, n_k, out_k = act()
ok("hedge order: a check-mark with no fill count sends a not-sure phone message", n_k == 1 and any("not sure the hedge on" in x and "look in Kalshi" in x for x in out_k))
HG["msg"] = "⚠️ unsure"
r_u, n_u, out_u = act()
HG["msg"] = "✅ hedged"; HG.pop("fill", None)
ok("hedge order: an unknown outcome sends a not-sure phone message and no 'bought' text", n_u == 1 and any("not sure the hedge on" in x for x in out_u) and not any("bought" in x for x in out_u))
r_f, n_f, out_f = act()
ok("hedge order: a full fill still says bought the other side", any("bought the other side of" in x for x in out_f) and not any("part of" in x or "not sure" in x for x in out_f))
tests_ = [
    ("its own switch off", lambda: E.CFG.__setitem__("chooser_cuthedge", False), None),
    ("record-only rows off", lambda: E.CFG.__setitem__("chooser_shadow", False), None),
    ("the HEDGE gate not passed", lambda: gate(mkgate(hedge="COLLECTING")), None),
    ("the HEDGE gate stale", lambda: (gate(GATE_ALL), E.CH_LIVE.update(at=time.time() - 7 * 3600)), None),
    ("Full auto off", lambda: FA.update(on=False), lambda: FA.update(on=True)),
    ("the backup copy", lambda: setattr(E, "ROLE_BACKUP", True), lambda: setattr(E, "ROLE_BACKUP", False)),
    ("Pause", lambda: setattr(E, "trading_paused", lambda: True), lambda: setattr(E, "trading_paused", lambda: False)),
    ("hands-off", lambda: setattr(E, "hands_off", lambda t: True), lambda: setattr(E, "hands_off", lambda t: False)),
    ("Kalshi not taking orders", lambda: setattr(E, "can_trade", lambda: False), lambda: setattr(E, "can_trade", lambda: True)),
    ("the daily cap", lambda: setattr(E, "sold_today", lambda: 99), lambda: setattr(E, "sold_today", lambda: 0)),
    ("already hedged", lambda: E.save_json(HEDGES_F, {"C1": {"n": 5.0}}), None),
    ("a hedge marked for a look", lambda: E.save_json(HEDGES_F, {"C1": {"check": True}}), None),
    ("a cash-out already running", lambda: E.MINE["selling"].add("C1"), lambda: E.MINE["selling"].discard("C1")),
    ("your own cash-out tap", lambda: setattr(E, "manual_selling", lambda t: True), lambda: setattr(E, "manual_selling", lambda t: False)),
    ("buying restricted", lambda: setattr(E, "restriction_holding", lambda *a, **k: True), lambda: setattr(E, "restriction_holding", lambda *a, **k: False)),
    ("the guards not ready", lambda: HG.update(guard=(False, "wait")), lambda: HG.update(guard=(True, ""))),
    ("no hedge available", lambda: HG.update(hg=None), lambda: HG.update(hg=dict(HGD))),
    ("over the original stake (cap not in the way)", lambda: (HG.update(hg=dict(HGD, cost=12.0)), HCAP.update(v=50.0)), lambda: (HG.update(hg=dict(HGD)), HCAP.update(v=5.0))),
    ("over the hedge cap", lambda: HCAP.update(v=1.0), lambda: HCAP.update(v=5.0)),
    ("not covering the whole position", lambda: HG.update(hg=dict(HGD, n=10.0)), lambda: HG.update(hg=dict(HGD))),
    ("part already bought", lambda: HG.update(hg=dict(HGD, done=2.0)), lambda: HG.update(hg=dict(HGD))),
    ("the game not in play", lambda: SC.update(sc=dict(live, state="pre")), None),
    ("a one-sided book", lambda: (BOOK.clear(), BOOK.update(bid=0.0, ask=0.5)), lambda: (BOOK.clear(), BOOK.update(bid=0.45, ask=0.48))),
    ("no book", lambda: setattr(E, "book_depth", lambda tk, max_age=60: None), lambda: setattr(E, "book_depth", lambda tk, max_age=60: dict(BOOK) if BOOK else None)),
    ("no money room", lambda: FAC.update(room=1.0), lambda: FAC.update(room=50.0)),
    ("no free money", lambda: FAC.update(free=1.0), lambda: FAC.update(free=50.0)),
    ("no open slot", lambda: FAC.update(slots=0), lambda: FAC.update(slots=2)),
    ("the brake", lambda: FAC.update(brake={"kind": "day"}), lambda: FAC.update(brake=None)),
    ("Full auto limits off", lambda: FAC.update(on=False), lambda: FAC.update(on=True)),
    ("auto-hedge setting off", lambda: None, None),
]
for nm, su, td in tests_:
    def setup_(SU=su, nm=nm):
        E.CFG["auto_hedge"] = True
        SU()
        if nm == "auto-hedge setting off":
            E.CFG["auto_hedge"] = False
    # setup runs after act's own resets
    r2, n2, _ = act(setup=setup_, teardown=td)
    ok("hedge order: %s: no order" % nm, n2 == 0 and r2 is False)
    E.CFG["auto_hedge"] = True; E.CFG["chooser_cuthedge"] = True; E.CFG["chooser_shadow"] = True
    SC["sc"] = live
# the fresh price and the verdict
hmid = dict(h, p=0.55, legs_left=[(0.55, True, 0)])
HG["fresh"] = dict(HGD, locked=10.2)
r3, n3, _ = act(hold=hmid)
HG.pop("fresh")
ok("hedge order: the fresh price no longer beats holding by the margin: no order (the pick's older price is not used)", n3 == 0)
r3b, n3b, _ = act(hold=hmid)
ok("hedge order: same combo at the original price still goes", n3b == 1)
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 7}], None)
r4, n4, _ = act()
E.fetch_account = lambda **k: ((ON_OFFER["fn"] or (lambda: None))(), ([{"ticker": "C1", "status": "pending", "pays": 20}], None))[1]
ok("hedge order: a position that changed: no order", n4 == 0)
E.fa_check = fa_boom
r5, n5, _ = act()
E.fa_check = real_fac
ok("hedge order: Full auto limits unreadable: no order", n5 == 0)
# a refused order is not retried by the caller inside 90 seconds
HG["msg"] = "\u274c refused"; HG["fill"] = 0.0
scenario("hedge refused twice quickly", price=OFFH, passes=2, step=30)
HG.pop("msg"); HG.pop("fill")
ok("live hedge: a refused order is not asked again inside 90 seconds", len([c for c in CALLS if c[0] == "hedge"]) == 1)

# ---- acted evidence rows, one per live action, rules recorded as HOLD with the real net
net_c = 100.0 * E.combo_sale_net_info({"offer": 8.0, "contracts": 20})[0] / 20
for res, why, off, wd in (("sold", "chooser cut", 8.0, "CUT"), ("sold", "chooser sell", 14.0, "SELL"), ("hedged", "chooser hedge", None, "HEDGE")):
    E.CH_BUF["rows"].clear(); E.MINE["hold"] = {"C1": dict(hl)}; SC["sc"] = live
    rec = {"result": res, "ticker": "C1", "why": why, "purpose": "x"}
    if off: rec["offer"] = off
    else: rec.update(locked=11.0, hedge_cost=2.0, pays=20)
    E.chooser_did_note(rec)
    rw = E.CH_BUF["rows"][-1] if E.CH_BUF["rows"] else {}
    ok("acted row (%s): rules recorded as HOLD, chooser as %s, tagged acted" % (wd, wd), rw.get("rules_did") == "HOLD" and rw.get("would_do") == wd and rw.get("acted") == 1)
    if wd == "CUT":
        ok("acted row (CUT): the value is the real net per contract", abs((rw.get("rules_val_c") or -999) - net_c) < 1e-6)
    if wd == "HEDGE":
        ok("acted row (HEDGE): a real locked-in value is recorded", rw.get("rules_val_c") is not None and rw["rules_val_c"] > 0)
E.CH_BUF["rows"].clear()
E.chooser_did_note({"result": "sold", "ticker": "C1", "why": "loss cut", "offer": 8.0, "purpose": "cut a loss"})
ok("an ordinary loss cut is still recorded as before (rules acted, not tagged live)", E.CH_BUF["rows"][-1]["rules_did"] == "CUT" and not E.CH_BUF["rows"][-1].get("acted"))
ok("a chooser cut counts as a protective sale for the sell bar", "chooser cut" in E.SBAR_PROTECTIVE)
# a live act is never scored against an earlier row's 'next rules action'
ENGSRC = ENG
ok("the next-rules-action lookups exclude chooser cuts", ENGSRC.count("'chooser cut'") >= 2)

# ---- the view: counts and league names only
gate(mkgate(cut="QUALIFIES", hedge="COLLECTING"))
v = E.chooser_cuthedge_view()
ok("view: cut live, hedge learning, plain words", v["on"] and "cut in NBA" in v["text"] and "hedge: still learning" in v["text"])
gate(mkgate(cut="COLLECTING", hedge="COLLECTING"))
v = E.chooser_cuthedge_view()
ok("view: all learning, with counts", v["on"] and "cut: still learning" in v["text"] and "hedge: still learning" in v["text"] and " of the 20" in v["text"] and " of the 30" in v["text"])
E.CFG["chooser_cuthedge"] = False
ok("view: switch off says off", E.chooser_cuthedge_view()["on"] is False and "off" in E.chooser_cuthedge_view()["text"])
E.CFG["chooser_cuthedge"] = True
E.CFG["chooser_shadow"] = False
ok("view: record-only rows off is said plainly", "score-keeping" in E.chooser_cuthedge_view()["text"])
E.CFG["chooser_shadow"] = True
FA["on"] = False
ok("view: Full auto off is said plainly", "Full auto is off" in E.chooser_cuthedge_view()["text"])
FA["on"] = True
E.CFG["auto_sell"] = False
ok("view: Auto cash-out off is said plainly", "Auto cash-out is off, so nothing is sold from it." in E.chooser_cuthedge_view()["text"])
E.CFG["auto_sell"] = True
E.CFG["auto_hedge"] = False
ok("view: Hedge instead off says the hedge waits", "A hedge waits for 'Hedge instead when it locks in more' to be on." in E.chooser_cuthedge_view()["text"])
E.CFG["auto_hedge"] = True
ok("view: both on adds neither line", "Auto cash-out is off" not in E.chooser_cuthedge_view()["text"] and "waits for" not in E.chooser_cuthedge_view()["text"])
vv = []
for g_ in (GATE_ALL, mkgate(cut="COLLECTING")):
    gate(g_); vv.append(E.chooser_cuthedge_view()["text"])
ok("view: no dollar sign anywhere", all("$" not in x for x in vv))

# ---- the switch is registered everywhere chooser_live is
ok("switch: default on", E.CFG.get("chooser_cuthedge") is True)
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read()
ok("switch: in the shared and watcher-synced lists", "chooser_cuthedge" in E.SHARED_KEYS and WSRC.count('"chooser_cuthedge"') >= 3)
ok("switch: in the Settings page", "chooser_cuthedge" in open("wtest/spa/settings.js", encoding="utf-8").read())
ok("switch: in the legacy settings page", 'switch("chooser_cuthedge"' in ENG)
