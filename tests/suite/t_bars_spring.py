# CHECK: group=engine
# Bars spring (Pete, 2026-12-11/13: per-game, state-aware in-game decisions, not global fixed bars). Kill switch `bars_spring_off` (default False = on).
# (1) A LIVE single bet may be sold at a profit below the fixed EXIT_Q_MIN (50%) bar when the live posterior says the sale nets clearly more than holding is
#     worth (the profit-side twin of the live cut). The profit line (floor2), the cost floor, a fresh score in play, a fresh two-sided narrow book all hold.
# (2) A LIVE combo's real-offer ask back-off tops out at 240 s instead of 600 s (the per-hour caps and the one-a-minute gap are untouched).
# Everything Kalshi / score / settings is faked; no balances. Includes break-and-run mutants of the engine source, kill-switch-off = old, and a replay of
# recorded-style states (synthetic ticks) showing the decision before and after.
import os, re, time, tempfile, importlib.util, random, json, types
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
SRC = open("wahome/engine.py").read()


def load(src, name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py"); open(p, "w").write(src)
    spec = importlib.util.spec_from_file_location(name, p); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
    M.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); M.HERE = tempfile.mkdtemp(); M.console_note = lambda *a, **k: None
    return M


E = load(SRC, "E")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"

# ---------------------------------------------------------------- switches (A)
ok("A1 the switch defaults to False (on)", E.CFG.get("bars_spring_off") is False)
ok("A2 it is a shared setting and the watcher syncs it", "bars_spring_off" in E.SHARED_KEYS and '"bars_spring_off"' in open("wtest/combo_watcher.py").read() if os.path.exists("wtest/combo_watcher.py") else "bars_spring_off" in E.SHARED_KEYS)
flags = {}


def setup(M):
    M.kill_allows = lambda k: flags.get(k, True)
    M.LV_FLAGS.clear(); M.LVP_CACHE.clear()


def reset(M=E):
    flags.clear(); M.kill_allows = lambda k: flags.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear(); M.LVC_HIT.clear()


reset()
ok("A3 clean: on", E.bars_spring_on())
flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("A4 killed: off", not E.bars_spring_on())
reset(); E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
ok("A5 unreadable settings: off (old bars)", not E.bars_spring_on())


def real_reader(val):
    p = os.path.join(tempfile.mkdtemp(), "s.json"); json.dump({"bars_spring_off": val}, open(p, "w")); E.MAIN_SAVED = p
    return E.kill_allows("bars_spring_off")


import importlib
E_real_ka = load(SRC, "Ek")           # a module with the REAL kill_allows
def real_ka(val):
    p = os.path.join(tempfile.mkdtemp(), "s.json")
    if val is not None: json.dump({"bars_spring_off": val}, open(p, "w"))
    else: open(p, "w").write("{not json")
    E_real_ka.MAIN_SAVED = p; E_real_ka.LV_FLAGS.clear(); E_real_ka.ROLE_BACKUP = False
    return E_real_ka.bars_spring_on()
ok("A7 real reader: False / 'false' / 0 = on; True / 'true' / 1 / junk / unreadable file = off",
   real_ka(False) and real_ka("false") and real_ka(0) and not real_ka(True) and not real_ka("true") and not real_ka(1) and not real_ka("junk") and not real_ka(None) and not real_ka([]))
E_real_ka.ROLE_BACKUP = True; E_real_ka.LV_FLAGS.clear(); p = os.path.join(tempfile.mkdtemp(), "s.json"); json.dump({"bars_spring_off": False}, open(p, "w")); E_real_ka.MAIN_SAVED = p
ok("A8 the backup copy (the Pi) never runs it", not E_real_ka.bars_spring_on())
reset()
def boom(*a, **k): raise RuntimeError("x")
E.kill_allows = boom; E.LV_FLAGS.clear()
ok("A9 a crashing settings read is off, never raises", E.bars_spring_on() is False)
reset()

# ---------------------------------------------------------------- harvest_cond (B), PURE
BID = 0.50
fee = E.FEE_RATE * BID * (1 - BID)
net = BID - fee
c_lo = 0.40                                         # cost per contract under the net: a profit
ok("B1 posterior well under the net, a profit: harvest", E.harvest_cond(0.30, BID, 1.0, c_lo))
ok("B2 posterior at the net: no", not E.harvest_cond(net, BID, 1.0, c_lo) and not E.harvest_cond(0.9, BID, 1.0, c_lo))
edge1 = E.LVP["edge_base"]; edge0 = E.LVP["edge_base"] + E.LVP["edge_extra"]
ok("B3 the margin shrinks with evidence (same rule as the live cut)", E.harvest_cond(net - edge1, BID, 1.0, c_lo) and not E.harvest_cond(net - edge1, BID, 0.0, c_lo) and E.harvest_cond(net - edge0, BID, 0.0, c_lo))
ok("B4 COST FLOOR: a net under what one contract cost never harvests", not E.harvest_cond(0.05, BID, 1.0, net + 0.001) and E.harvest_cond(0.05, BID, 1.0, net - 0.001))
ok("B5 junk in = no", not any(E.harvest_cond(*a) for a in ((None, BID, 1, c_lo), (0.1, None, 1, c_lo), (0.1, 0.0, 1, c_lo), (0.1, 1.0, 1, c_lo), (0.1, BID, 1, None), (0.1, BID, 1, 0),
   (0.1, BID, 1, -1), (float("nan"), BID, 1, c_lo), ("x", BID, 1, c_lo), (0.1, BID, 1, float("nan")))))

# ---------------------------------------------------------------- harvest_spring (C): the state guards
SC = {"state": "in", "frac": 0.6, "me": 3, "opp": 10, "brk": False}
X = {"t": T, "kind": "win", "side": "yes", "n": 10.0, "cost": 4.0, "chance": 0.40, "state": "live", "sport": "nba", "label": "x"}   # $0.40 a contract
model = {"v": 0.10}
E.BOOK_DEPTH.clear(); E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53, "spread": 0.03})
E._ecs_model = lambda t, pre, sc: model["v"]
E.chooser_live_fraction = lambda lg, act, n=None: 1.0
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, "") if SC else (None, "no score feed")
E.single_pre = lambda x: 0.55
E.at_break = lambda sc: False
reset()
ok("C1 live, fresh score, fresh two-sided book, a model far under the net: harvest", E.harvest_spring(X, BID, now) is True)
E.LVP_CACHE.clear(); model["v"] = 0.60
ok("C2 the model agrees with the market: no", E.harvest_spring(X, BID, now) is False)
E.LVP_CACHE.clear(); model["v"] = None
ok("C3 no model (the mid alone never says sell): no", E.harvest_spring(X, BID, now) is False)
model["v"] = 0.10; E.LVP_CACHE.clear()
ok("C4 a loss (cost over the sale's net): no", E.harvest_spring(dict(X, cost=6.0), BID, now) is False)
E.BOOK_DEPTH[T] = (now - 500, {"bid": BID, "ask": 0.53}); E.LVP_CACHE.clear()
ok("C5 a stale book: no", E.harvest_spring(X, BID, now) is False)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.70}); E.LVP_CACHE.clear()
ok("C6 a wide book: no", E.harvest_spring(X, BID, now) is False)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": None}); E.LVP_CACHE.clear()
ok("C7 a one-sided book: no", E.harvest_spring(X, BID, now) is False)
E.BOOK_DEPTH.clear(); E.LVP_CACHE.clear()
ok("C8 no book: no", E.harvest_spring(X, BID, now) is False)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53}); E.LVP_CACHE.clear()
SCsave = SC
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (None, "score feed stale")
ok("C9 a stale or missing score feed: no", E.harvest_spring(X, BID, now) is False)
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (dict(SC, state="pre"), "")
ok("C10 a game not in play: no", E.harvest_spring(X, BID, now) is False)
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, ""); E.LVP_CACHE.clear()
E.at_break = lambda sc: True
ok("C11 at a break: no", E.harvest_spring(X, BID, now) is False)
E.at_break = lambda sc: False
E.single_pre = lambda x: None
ok("C12 no pregame chance: no", E.harvest_spring(X, BID, now) is False)
E.single_pre = lambda x: 0.55
ok("C13 not a game-winner bet (no live model): no", E.harvest_spring(dict(X, kind="spread"), BID, now) is False)
ok("C14 junk bid / size / cost: no", not any(E.harvest_spring(x, b, now) for x, b in ((X, None), (X, "x"), (dict(X, n=0), BID), (dict(X, cost=0), BID), (dict(X, n=None), BID), (None, BID))))
E.LVP_CACHE.clear(); flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("C15 the switch off: no", E.harvest_spring(X, BID, now) is False)
reset(); flags["live_posterior_off"] = False; E.LV_FLAGS.clear()
ok("C16 the posterior killed: no (no evidence, old bar)", E.harvest_spring(X, BID, now) is False)
reset(); E.ROLE_BACKUP = True
ok("C17 the backup copy: no", E.harvest_spring(X, BID, now) is False)
E.ROLE_BACKUP = False; reset()
E._ecs_model = boom
ok("C18 a crashing model read: the mid alone, so no", E.harvest_spring(X, BID, now) is False)
E._ecs_model = lambda t, pre, sc: model["v"]; E.LVP_CACHE.clear()
E.fresh_live_score = boom
ok("C19 a crashing score read: no, never raises", E.harvest_spring(X, BID, now) is False)
E.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, ""); E.LVP_CACHE.clear()
ok("C20 the caller's bid is never trusted over the held book (the lower wins)", E.harvest_spring(X, 0.30, now) is False and E.harvest_spring(X, BID, now) is True)

# ---------------------------------------------------------------- exit_policy (D)
S = {"kind": "single", "value": 4.6, "peak": 4.6, "pays": 10.0, "cost": 4.0, "q": 0.40, "live": True}
PRM = {"tp": 0, "trail": False, "cut_ok": False, "smart": True, "lam": 0.5, "floor": 1.1, "loss": None, "checkpoint": False}
d0 = E.exit_policy(S, dict(PRM))
ok("D1 q under the bar, no spring: holds (the old rule)", not d0["sell"])
d1 = E.exit_policy(S, dict(PRM, q_spring=True))
ok("D2 q under the bar + spring + a profit over floor2: sells as 'smart', marked spring", d1["sell"] and d1["reason"] == "smart" and d1.get("spring") is True)
ok("D3 spring never lowers the profit line: value under floor2 holds", not E.exit_policy(dict(S, value=4.3), dict(PRM, q_spring=True))["sell"])
ok("D4 spring never sells under what was paid", not E.exit_policy(dict(S, value=3.9, cost=4.0), dict(PRM, q_spring=True, floor=0.5))["sell"])
ok("D5 only a literal True counts (junk reads as no spring)", not any(E.exit_policy(S, dict(PRM, q_spring=v))["sell"] for v in (1, "yes", "true", [1], None, 0.9)))
ok("D6 a combo never uses it (no posterior for a combo)", not E.exit_policy(dict(S, kind="combo", real=4.6), dict(PRM, q_spring=True))["sell"])
ok("D7 q at the bar sells with or without it, unmarked", E.exit_policy(dict(S, q=0.5), dict(PRM))["sell"] and "spring" not in E.exit_policy(dict(S, q=0.5), dict(PRM, q_spring=True)))
ok("D8 the tuned q_min is still the bar when there is no spring", not E.exit_policy(S, dict(PRM, q_min=0.55))["sell"] and E.exit_policy(S, dict(PRM, q_min=0.3))["sell"])

# the OLD exit_policy, verbatim, against the new one with no spring: identical on thousands of states
m = re.search(r"def exit_policy\(s, prm\):.*?\n    return \{\"sell\": False[^\n]*\n", SRC, re.S)
old_src = m.group(0)
old_src = old_src.replace('        spring_q = g("q_spring") is True and not combo and val >= cost\n', '        spring_q = False\n')
old_src = re.sub(r'"floor": floor2,\n\s+\*\*\(\{"spring": True\}[^\n]*\}\n', '"floor": floor2}\n', old_src)
ns = dict(vars(E)); exec(old_src.replace("def exit_policy", "def exit_policy_nospring"), ns)
rng = random.Random(1213); same = 0; bad = 0
for _ in range(4000):
    pays = rng.choice([5, 10, 50]); cost = round(rng.uniform(0.2, 0.9) * pays, 2); q = rng.random()
    s = {"kind": rng.choice(["single", "combo"]), "value": round(rng.uniform(0, 1) * pays, 2), "real": rng.choice([0, round(rng.uniform(0, 1) * pays, 2)]),
         "peak": round(rng.uniform(0, 1) * pays, 2), "pays": pays, "cost": cost, "q": q, "live": rng.random() < 0.8}
    prm = {"tp": rng.choice([0, 0.5, 0.8]), "trail": rng.random() < 0.7, "cut_ok": rng.random() < 0.5, "smart": rng.random() < 0.9, "lam": rng.choice([0.3, 1.0, 2.0]),
           "floor": rng.choice([1.0, 1.2, 1.5]), "loss": rng.choice([None, 0.125, 0.25]), "checkpoint": rng.random() < 0.3}
    if rng.random() < 0.3: prm["q_min"] = rng.choice([0.3, 0.55, 0.65])
    a = E.exit_policy(s, dict(prm)); b = ns["exit_policy_nospring"](s, dict(prm))
    a2 = {k: v for k, v in a.items() if k != "spring"}
    if a2 == b and "spring" not in a: same += 1
    else: bad += 1
ok("D9 no spring flag: the new exit_policy is the old one on 4000 random states", bad == 0 and same == 4000, bad)

# ---------------------------------------------------------------- single_sell_reason end to end (E)
E.CFG["loss_cut_default"] = False
E.CFG.update(take_profit=0, lock_trail=False, smart_sell=True)
E.knob_exit_prm = lambda tks: {}
E.smart_params = lambda tks, single=False: {"floor": 1.1, "lam": 0.5, "loss": None}
E.ride_lam = lambda tks, single=False: 1.0
E.swing_lambda = lambda h: (1.0, "")
E._score_leg = lambda t, kind, side, code: {"ticker": t, "side": side}
reset(); E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53, "spread": 0.03}); E.LVP_CACHE.clear(); model["v"] = 0.10
E.MINE["peak"] = {}
why, line = E.single_sell_reason(dict(X), BID, 0.53)
ok("E1 on: a live single under 50% with the posterior far under the net sells as smart sell", why == "smart", why)
flags["bars_spring_off"] = False; E.LV_FLAGS.clear(); E.LVP_CACHE.clear()
why_off, line_off = E.single_sell_reason(dict(X), BID, 0.53)
ok("E2 switch off: exactly the old answer (hold at q under 50%)", why_off is None)
reset(); E.LVP_CACHE.clear()
ok("E3 not live (pregame): never", E.single_sell_reason(dict(X, state="pre"), BID, 0.53)[0] is None)
ok("E4 'smart sell more' and paper-cap callers never get it", E.single_sell_reason(dict(X), BID, 0.53, more="A")[0] is None and E.single_sell_reason(dict(X), BID, 0.53, cap=5.0)[0] is None)
E.LVP_CACHE.clear()
ok("E5 a loss (cost 6.00 on a 5.00-net sale) is never harvested", E.single_sell_reason(dict(X, cost=6.0), BID, 0.53)[0] is None)
E.LVP_CACHE.clear()
ok("E6 a price below the profit line (floor 1.1 x cost): holds", E.single_sell_reason(dict(X, cost=4.6), BID, 0.53)[0] is None)
E.LVP_CACHE.clear(); model["v"] = 0.60
ok("E7 the model sees a good chance: holds", E.single_sell_reason(dict(X), BID, 0.53)[0] is None)
E.LVP_CACHE.clear(); model["v"] = 0.10
ok("E8 q at or over 50% is untouched by it (the old rule answers)", E.single_sell_reason(dict(X, chance=0.7), BID, 0.53)[0] in ("smart", None))
E.BOOK_DEPTH[T] = (now - 500, {"bid": BID, "ask": 0.53}); E.LVP_CACHE.clear()
ok("E9 stale book: the old bar", E.single_sell_reason(dict(X), BID, 0.53)[0] is None)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53}); E.LVP_CACHE.clear()

# ---------------------------------------------------------------- real-offer ask back-off (F)
C = "KXMVECOMBO-9"
def gate(M, live, low=6, exempt=False, ago=300):
    M.MINE["hold"] = {C: {"legs_left": [(0.5, bool(live), 0)]}}
    M.MINE["real_asks"] = {"by": {C: [now - ago]}, "all": [now - ago], "low": {C: low}}
    return M.real_ask_gate(C, now, exempt=exempt)
reset(); E.CFG["real_offer_ask"] = True
ok("F1 a live combo after 5 minutes at the 240 s cap: asks again", gate(E, True, ago=300)[0] is True)
ok("F2 ...but not inside the 240 s cap", gate(E, True, ago=200)[0] is False)
ok("F3 a not-live combo keeps the old 600 s cap", gate(E, False, ago=300)[0] is False and gate(E, False, ago=620)[0] is True)
flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
ok("F4 switch off: a live combo keeps the old 600 s cap", gate(E, True, ago=300)[0] is False)
reset()
ok("F5 an exempt ask (lock-in, stop loss) is unchanged (plain 60 s)", gate(E, True, exempt=True, ago=70)[0] is True and gate(E, True, exempt=True, ago=30)[0] is False)
E.MINE["hold"] = {C: {"legs_left": [(0.5, True, 0)]}}
E.MINE["real_asks"] = {"by": {C: [now - 300 - i * 60 for i in range(E.REAL_ASK_HOUR_COMBO)]}, "all": [], "low": {C: 6}}
ok("F6 the per-hour cap per combo still holds on a live combo", E.real_ask_gate(C, now)[0] is False)
E.MINE["real_asks"] = {"by": {C: [now - 300]}, "all": [now - 100 - i for i in range(E.REAL_ASK_HOUR_ALL)], "low": {C: 6}}
ok("F7 the all-combos hourly cap still holds", E.real_ask_gate(C, now)[0] is False)
E.MINE["hold"] = {}
ok("F8 an unknown / unreadable hold = the old cap", E.real_ask_backoff_max("nope") == E.REAL_ASK_BACKOFF_MAX)
E.MINE["hold"] = {C: "junk"}
ok("F9 a junk hold = the old cap", E.real_ask_backoff_max(C) == E.REAL_ASK_BACKOFF_MAX)
ok("F10 the spring cap is never longer than the old cap", E.BARS["ask_backoff_live"] <= E.REAL_ASK_BACKOFF_MAX)
E.MINE["hold"] = {C: {"legs_left": [(0.5, True, 0)]}}
E.MINE["ch_asks"] = {"by": {C: [now - 300]}, "low": {C: 6}}; E.MINE["real_asks"] = {"by": {}, "all": []}
ok("F11 the chooser's own ask gate uses the same live cap", E.chooser_ask_gate(C, now)[0] is True)
flags["bars_spring_off"] = False; E.LV_FLAGS.clear()
E.MINE["ch_asks"] = {"by": {C: [now - 300]}, "low": {C: 6}}
ok("F12 ...and the old one when the switch is off", E.chooser_ask_gate(C, now)[0] is False)
reset(); E.MINE["hold"] = {}

# ---------------------------------------------------------------- the kept bars are untouched (G)
ok("G1 the kept constants are unchanged", (E.EXIT_Q_MIN, E.TP_MIN_GAIN, E.TRAIL_FLOOR, E.LOSS_CUT_DEFAULT, E.PUSH_MIN_LEAD, E.CUT_START, E.SELL_FAIL_MAX, E.REAL_ASK_BACKOFF_MAX,
   E.LOSSCUT_CLOCK_SECS, E.LOSSCUT_CLOCK_MAX, E.COMBO_RETRY_MOVE) == (0.5, 1.25, 1.1, 0.125, 900, 95.0, 3, 600, 300, 6, 0.05))

# ---------------------------------------------------------------- break-and-run mutants (H): each broken engine must FAIL the same battery
def battery(M):
    """True when the engine behaves as designed on the five properties that matter most. Runs on a fresh module with its own fakes."""
    f = {}
    M.kill_allows = lambda k: f.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    M.BOOK_DEPTH.clear(); M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": 0.53, "spread": 0.03})
    M._ecs_model = lambda t, pre, sc: 0.10
    M.chooser_live_fraction = lambda lg, act, n=None: 1.0
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, "")
    M.leg_score = lambda l: SC
    M.single_pre = lambda x: 0.55; M.at_break = lambda sc: False
    M.CFG.update(take_profit=0, lock_trail=False, smart_sell=True, loss_cut_default=False)
    M.knob_exit_prm = lambda tks: {}
    M.smart_params = lambda tks, single=False: {"floor": 1.1, "lam": 0.5, "loss": None}
    M.ride_lam = lambda tks, single=False: 1.0; M.swing_lambda = lambda h: (1.0, "")
    M._score_leg = lambda t, kind, side, code: {"ticker": t, "side": side}
    M.MINE["peak"] = {}
    res = []
    res.append(M.single_sell_reason(dict(X), BID, 0.53)[0] == "smart")                                   # 1 it fires when it should
    M.LVP_CACHE.clear(); res.append(M.single_sell_reason(dict(X, cost=6.0), BID, 0.53)[0] is None)       # 2 never at a loss
    M.LVP_CACHE.clear(); res.append(M.single_sell_reason(dict(X, cost=4.6), BID, 0.53)[0] is None)       # 3 never under the profit line
    f["bars_spring_off"] = False; M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    res.append(M.single_sell_reason(dict(X), BID, 0.53)[0] is None)                                      # 4 switch off = old
    f.clear(); M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": None}); res.append(M.single_sell_reason(dict(X), BID, 0.53)[0] is None)   # 5 one-sided book
    M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": 0.53, "spread": 0.03}); M.LVP_CACHE.clear()
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (None, "score feed stale")
    res.append(M.single_sell_reason(dict(X), BID, 0.53)[0] is None)                                      # 6 stale score
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SC, ""); M.LVP_CACHE.clear()
    M._ecs_model = lambda t, pre, sc: None; res.append(M.single_sell_reason(dict(X), BID, 0.53)[0] is None)   # 7 no model
    M._ecs_model = lambda t, pre, sc: 0.10; M.LVP_CACHE.clear()
    res.append(M.single_sell_reason(dict(X, state="pre"), BID, 0.53)[0] is None)                         # 8 not live
    M.MINE["hold"] = {C: {"legs_left": [(0.5, False, 0)]}}                                               # 9 a not-live combo keeps 600
    M.MINE["real_asks"] = {"by": {C: [now - 300]}, "all": [now - 300], "low": {C: 6}}
    res.append(M.real_ask_gate(C, now)[0] is False)
    M.knob_exit_prm = lambda tks: {}
    M.smart_params = lambda tks, single=False: {"floor": 0.5, "lam": 0.5, "loss": None}   # a floor under 1 x cost: only the explicit cost check stops a sale under cost
    M.LVP_CACHE.clear(); M.MINE["peak"] = {}
    res.append(M.single_sell_reason(dict(X, cost=4.9), BID, 0.53)[0] is None)                            # 10 never under what was paid (cost 4.9 vs net 4.88)
    M.smart_params = lambda tks, single=False: {"floor": 1.1, "lam": 0.5, "loss": None}
    pr = {"tp": 0, "trail": False, "cut_ok": False, "smart": True, "lam": 0.5, "floor": 1.1, "loss": None, "checkpoint": False, "q_spring": True}
    res.append(not M.exit_policy({"kind": "combo", "value": 4.6, "real": 4.6, "peak": 4.6, "pays": 10.0, "cost": 4.0, "q": 0.4, "live": True}, pr)["sell"])   # 11 never a combo
    res.append(not M.exit_policy({"kind": "single", "value": 3.9, "peak": 3.9, "pays": 10.0, "cost": 4.0, "q": 0.4, "live": True}, dict(pr, floor=0.5))["sell"])   # 18 exit_policy itself never sells under cost on a spring
    res.append(not M.exit_policy({"kind": "single", "value": 4.3, "peak": 4.3, "pays": 10.0, "cost": 4.0, "q": 0.4, "live": True}, pr)["sell"])               # 12 never under the profit line
    res.append(M.harvest_cond(0.05, BID, 1.0, 0.4975) is False and M.harvest_cond(0.05, BID, 1.0, 0.40) is True)   # 13 the cost floor inside the harvest rule
    res.append(M.harvest_cond(0.49 - 0.001, BID, 1.0, 0.40) is False)                                          # 14 a real margin is needed
    f["bars_spring_off"] = False; M.LV_FLAGS.clear()
    M.MINE["hold"] = {C: {"legs_left": [(0.5, True, 0)]}}; M.MINE["real_asks"] = {"by": {C: [now - 300]}, "all": [now - 300], "low": {C: 6}}
    res.append(M.real_ask_gate(C, now)[0] is False)                                                      # 15 a live combo with the switch off keeps 600
    f.clear(); M.LV_FLAGS.clear(); M.MINE["real_asks"] = {"by": {C: [now - 300]}, "all": [now - 300], "low": {C: 6}}
    res.append(M.real_ask_gate(C, now)[0] is True)                                                       # 16 a live combo on: asks again after 300 s
    M.MINE["real_asks"] = {"by": {C: [now - 100]}, "all": [now - 100], "low": {C: 6}}
    res.append(M.real_ask_gate(C, now)[0] is False)                                                      # 17 ...but not after 100 s
    return res


# (Not mutated, because they are equivalent by design: the "has a model" check, which the posterior's own mid-only answer can never pass, and a LONGER live
#  back-off cap, which min() clamps to the old one.)
MUT = {
    "no cost check (value >= cost)": ('spring_q = g("q_spring") is True and not combo and val >= cost', 'spring_q = g("q_spring") is True and not combo'),
    "spring also for combos": ('spring_q = g("q_spring") is True and not combo and val >= cost', 'spring_q = g("q_spring") is True and val >= cost'),
    "no profit line (floor2) with spring": ('if (q >= g("q_min", EXIT_Q_MIN) or spring_q) and (max(val / g("est_smart", EXIT_EST_SMART), real) if combo else val) >= floor2:',
                                          'if (q >= g("q_min", EXIT_Q_MIN) and (max(val / g("est_smart", EXIT_EST_SMART), real) if combo else val) >= floor2) or spring_q:'),
    "harvest ignores the kill switch": ("        if not bars_spring_on() or not live_post_on() or not x or x.get(\"kind\") != \"win\":", "        if not live_post_on() or not x or x.get(\"kind\") != \"win\":"),
    "harvest ignores a stale score feed": ("sc, _why = fresh_live_score(leg[\"ticker\"], leg[\"side\"], now)", "sc, _why = leg_score({\"ticker\": leg[\"ticker\"], \"side\": leg[\"side\"]}), \"\""),
    "harvest cond drops the cost floor": ("    return net >= cost_per - 1e-12 and live_cut_cond(p, bid, evid)", "    return live_cut_cond(p, bid, evid)"),
    "harvest margin zero": ("    return net >= cost_per - 1e-12 and live_cut_cond(p, bid, evid)", "    return net >= cost_per - 1e-12 and _ecg_num(p) and p <= net + 0.2"),
    "spring set when the switch is off (call site)": ("and harvest_spring(x, bid):               # (bars spring)", "and True:               # (bars spring)"),
    "backoff ignores live": ("if bars_spring_on() and _combo_live(t):", "if bars_spring_on():"),
    "backoff ignores kill switch": ("if bars_spring_on() and _combo_live(t):", "if _combo_live(t):"),
    "backoff cap far too short": ('BARS = {"ask_backoff_live": 240}', 'BARS = {"ask_backoff_live": 30}'),
}
base = battery(load(SRC, "Mbase"))
ok("H0 the real engine passes the whole battery", all(base), base)
for name, (a, b) in MUT.items():
    if SRC.count(a) != 1:
        ok(f"H mutant '{name}' applies", False, SRC.count(a)); continue
    try:
        r = battery(load(SRC.replace(a, b), "M" + str(abs(hash(name)))))
        caught = not all(r)
    except Exception as err:
        caught = True
    ok(f"H mutant '{name}' is caught", caught)

# ---------------------------------------------------------------- replay (I): recorded-style live ticks, before vs after
# Synthetic ticks (one per row, no balances): ticker, model chance after calibration, held side bid/ask, contracts, cost per contract, score frac left.
TICKS = json.load(open("fixtures/bars_spring_ticks.json"))
E2 = load(SRC, "Er"); battery(E2)           # same fakes as the battery, fresh module
E2.kill_allows = lambda k: flags.get(k, True)
rows = []; changed = 0; unsafe = 0
for tk in TICKS:
    flags.clear(); E2.LV_FLAGS.clear(); E2.LVP_CACHE.clear(); E2.MINE["peak"] = {}
    E2.BOOK_DEPTH.clear(); E2.BOOK_DEPTH[T] = (time.time(), {"bid": tk["bid"], "ask": tk["ask"], "spread": round(tk["ask"] - tk["bid"], 4)})
    E2._ecs_model = lambda t, pre, sc, v=tk["model"]: v
    x = dict(X, n=10.0, cost=round(10 * tk["cost_per"], 2), chance=tk["q"])
    new = E2.single_sell_reason(x, tk["bid"], tk["ask"])[0]
    flags["bars_spring_off"] = False; E2.LV_FLAGS.clear(); E2.LVP_CACHE.clear(); E2.MINE["peak"] = {}
    old = E2.single_sell_reason(x, tk["bid"], tk["ask"])[0]
    net_per = tk["bid"] - E2.single_fee(tk["bid"], 10.0)
    if new != old:
        changed += 1
        if old is not None or new != "smart" or net_per < tk["cost_per"] or tk["q"] >= 0.5:
            unsafe += 1
    rows.append((tk["name"], tk["q"], tk["bid"], tk["cost_per"], old or "hold", new or "hold"))
print("replay (decision before the change -> after):")
for r in rows: print("   %-34s q=%.2f bid=%.2f cost=%.2f   old=%-6s new=%s" % r)
ok("I1 the replay changed some decisions (a profit taken below the old 50% bar)", changed >= 2, changed)
ok("I2 every changed decision is a hold -> smart sell, at a profit, with q under 50%", unsafe == 0, unsafe)
ok("I3 every replayed state at or over 50%, at a loss, or on a thin book decided exactly as before",
   all(o == n for (nm, q, b, c, o, n) in rows if q >= 0.5 or c > b or "thin" in nm or "stale" in nm or "loss" in nm))
