# CHECK: group=engine
# The live spring (Pete, 2026-12-11): (a) one live win-chance posterior per pick, the model blended with the Kalshi mid and shrunk toward the mid by evidence;
# (b) the live-state loss cut that opens the half-game clock for a graduated share of positions; (c) the quick sale retry (move-triggered, short spread-scaled
# backoff) in place of the fixed 5 / 10 minute waits. Each piece has a kill switch; unreadable settings and every missing input keep the OLD behaviour.
# Every Kalshi / score / settings call is faked.
import os, time, tempfile, types, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"

# ---------------------------------------------------------------- switches (A)
ok("A1 the three kill switches default to False (on)", all(E.CFG.get(k) is False for k in ("live_posterior_off", "live_cut_off", "sell_retry_spring_off")))
ok("A2 the three switches are shared settings", all(k in E.SHARED_KEYS for k in ("live_posterior_off", "live_cut_off", "sell_retry_spring_off")))
flags = {}
E.kill_allows = lambda k: flags.get(k, True)
def reset_flags():
    flags.clear(); E.LV_FLAGS.clear(); E.LVP_CACHE.clear(); E.LVC_HIT.clear()
reset_flags()
ok("A3 clean switches: posterior, cut and retry are on", E.live_post_on() and E.live_cut_on() and E.retry_spring_on())
flags["live_posterior_off"] = False; E.LV_FLAGS.clear()
ok("A4 posterior killed: the cut is off with it", not E.live_post_on() and not E.live_cut_on())
reset_flags(); flags["live_cut_off"] = False; E.LV_FLAGS.clear()
ok("A5 cut killed: posterior stays on, cut is off", E.live_post_on() and not E.live_cut_on())
reset_flags(); flags["sell_retry_spring_off"] = False; E.LV_FLAGS.clear()
ok("A6 retry killed: only the retry is off", not E.retry_spring_on() and E.live_cut_on())
reset_flags(); E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
ok("A7 unreadable settings: all three read off (old behaviour)", not E.live_post_on() and not E.live_cut_on() and not E.retry_spring_on())
def boom(k): raise RuntimeError("x")
reset_flags(); E.kill_allows = boom
ok("A8 a crashing settings read is off, never raises", E.lv_flag("live_cut_off") is False)
E.kill_allows = lambda k: flags.get(k, True); reset_flags()
E.ROLE_BACKUP = True
ok("A9 the backup copy (the Pi) never runs the live pieces", not E.live_post_on() and not E.live_cut_on())
E.ROLE_BACKUP = False
E.LV_FLAGS.clear()
E.kill_allows = lambda k: flags.get(k, True); flags["live_cut_off"] = False
ok("A10 a flag is read at most every few seconds (cached)", E.lv_flag("live_cut_off") is False)
flags["live_cut_off"] = True
ok("A11 ...so a flip inside the window is not seen yet", E.lv_flag("live_cut_off") is False)
E.LV_FLAGS.clear()
ok("A12 ...and is seen after the window", E.lv_flag("live_cut_off") is True)
reset_flags()

# ---------------------------------------------------------------- blend (B)
p0, w0 = E.live_post_blend(0.10, 0.40, 0.0)
ok("B1 day one: the model's weight is the starting weight", abs(w0 - E.LVP["w0"]) < 1e-9 and abs(p0 - (w0 * 0.10 + (1 - w0) * 0.40)) < 1e-9)
p1, w1 = E.live_post_blend(0.10, 0.40, 1.0)
ok("B2 full evidence: the model's weight is the cap, below 1", abs(w1 - E.LVP["wmax"]) < 1e-9 and w1 < 1.0 and p1 < p0)
ok("B3 more evidence moves the answer toward the model", E.live_post_blend(0.10, 0.40, 0.5)[0] < p0 and E.live_post_blend(0.10, 0.40, 0.5)[0] > p1)
ok("B4 no model: the mid stands", E.live_post_blend(None, 0.40, 1.0) == (0.40, 0.0))
ok("B5 junk model: the mid stands", E.live_post_blend(float("nan"), 0.40, 1.0) == (0.40, 0.0) and E.live_post_blend("x", 0.40, 1.0) == (0.40, 0.0))
ok("B6 junk mid: no answer", E.live_post_blend(0.3, None, 0.5)[0] is None and E.live_post_blend(0.3, 0.0, 0.5)[0] is None and E.live_post_blend(0.3, 1.0, 0.5)[0] is None)
ok("B7 junk evidence reads as none", E.live_post_blend(0.10, 0.40, "x")[1] == E.LVP["w0"] and E.live_post_blend(0.10, 0.40, -3)[1] == E.LVP["w0"] and abs(E.live_post_blend(0.10, 0.40, 9)[1] - E.LVP["wmax"]) < 1e-9)

# evidence from the chooser's own share
for f, want in ((0.0, 0.0), (E.GRAD["start"], 0.0), (E.GRAD["cap_pre"], 1.0), (1.0, 1.0)):
    E.chooser_live_fraction = lambda lg, act, n=None, f=f: f
    ok(f"B8 evidence at share {f}: {want}", abs(E.lv_evidence("nba", now) - want) < 1e-9)
mid_f = (E.GRAD["start"] + E.GRAD["cap_pre"]) / 2
E.chooser_live_fraction = lambda lg, act, n=None: mid_f
ok("B9 halfway between the day-one and capped share: half the evidence", abs(E.lv_evidence("nba", now) - 0.5) < 1e-9)
E.chooser_live_fraction = lambda lg, act, n=None: float("nan")
ok("B10 a junk share reads as no evidence", E.lv_evidence("nba", now) == 0.0)
def boom3(*a, **k): raise RuntimeError("x")
E.chooser_live_fraction = boom3
ok("B11 a crashing share read is no evidence", E.lv_evidence("nba", now) == 0.0)

# ---------------------------------------------------------------- the rule (C)
BID, ASK = 0.30, 0.33
fee = E.FEE_RATE * BID * (1 - BID)
edge0 = E.LVP["edge_base"] + E.LVP["edge_extra"]
cut0 = BID - fee - edge0
ok("C1 at the line (no evidence) the cut holds", E.live_cut_cond(cut0, BID, 0.0) and not E.live_cut_cond(cut0 + 0.01, BID, 0.0))
cut1 = BID - fee - E.LVP["edge_base"]
ok("C2 with evidence the margin is smaller (cuts sooner)", E.live_cut_cond(cut1, BID, 1.0) and not E.live_cut_cond(cut1 + 0.01, BID, 1.0) and cut1 > cut0)
ok("C3 a chance above the net bid never cuts", not E.live_cut_cond(BID, BID, 1.0) and not E.live_cut_cond(0.9, BID, 1.0))
ok("C4 junk in = no cut", not E.live_cut_cond(None, BID, 1.0) and not E.live_cut_cond(0.1, None, 1.0) and not E.live_cut_cond(0.1, 0.0, 1.0)
   and not E.live_cut_cond(0.1, 1.0, 1.0) and not E.live_cut_cond(float("nan"), BID, 1.0) and not E.live_cut_cond("x", BID, 1.0))

# ---------------------------------------------------------------- the posterior (D)
SC = {"state": "in", "frac": 0.8, "me": 0, "opp": 10, "brk": False}
E.BOOK_DEPTH.clear(); E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK, "spread": round(ASK - BID, 4)})
E._ecs_model = lambda t, pre, sc: 0.10
E.chooser_live_fraction = lambda lg, act, n=None: 0.0
reset_flags()
post = E.live_posterior(T, "yes", 0.6, SC, now)
mid = (BID + ASK) / 2
ok("D1 a posterior: model blended with the mid", post and abs(post["p"] - (E.LVP["w0"] * 0.10 + (1 - E.LVP["w0"]) * mid)) < 1e-9 and post["mid"] == mid and post["bid"] == BID)
E._ecs_model = lambda t, pre, sc: 0.50
ok("D2 cached one second: the same answer inside the window", E.live_posterior(T, "yes", 0.6, SC, now + 0.5)["mq"] == 0.10)
ok("D3 ...and a fresh one after it (it moves each tick)", E.live_posterior(T, "yes", 0.6, SC, now + 1.5)["mq"] == 0.50)
E.LVP_CACHE.clear()
E._ecs_model = lambda t, pre, sc: None
q = E.live_posterior(T, "yes", 0.6, SC, now)
ok("D4 no model: the mid itself, model weight 0", q and q["p"] == mid and q["w"] == 0.0 and q["mq"] is None)
E._ecs_model = lambda t, pre, sc: 0.10; E.LVP_CACHE.clear()
E.BOOK_DEPTH[T] = (now - 500, {"bid": BID, "ask": ASK})
ok("D5 a stale book: no posterior", E.live_posterior(T, "yes", 0.6, SC, now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": 0.25, "ask": 0.40}); E.LVP_CACHE.clear()
ok("D6 a wide book: no posterior", E.live_posterior(T, "yes", 0.6, SC, now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": None}); E.LVP_CACHE.clear()
ok("D7 a one-sided book: no posterior", E.live_posterior(T, "yes", 0.6, SC, now) is None)
E.BOOK_DEPTH.clear(); E.LVP_CACHE.clear()
ok("D8 no book at all: no posterior", E.live_posterior(T, "yes", 0.6, SC, now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK}); E.LVP_CACHE.clear()
ok("D9 a game not in play: no posterior", E.live_posterior(T, "yes", 0.6, dict(SC, state="pre"), now) is None and E.live_posterior(T, "yes", 0.6, None, now) is None
   and E.live_posterior(T, "yes", 0.6, dict(SC, frac=None), now) is None)
E.LVP_CACHE.clear(); flags["live_posterior_off"] = False; E.LV_FLAGS.clear()
ok("D10 the posterior switch off: no posterior", E.live_posterior(T, "yes", 0.6, SC, now) is None)
reset_flags()
E._ecs_model = boom3; E.LVP_CACHE.clear()
ok("D11 a crashing model read: the mid", (E.live_posterior(T, "yes", 0.6, SC, now) or {}).get("mq") is None)
E._ecs_model = lambda t, pre, sc: 0.10; E.LVP_CACHE.clear()
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK})
ok("D12 the 'no' side reads the flipped book", abs(E.live_post_book(T, "no", now)[0] - (1 - ASK)) < 1e-9)

# ---------------------------------------------------------------- the live cut (E)
member = {"v": True}
act = {"v": (True, "")}
E.chooser_grad_member = lambda t, lg, a, n=None: member["v"]
E.chooser_grad_act_ok = lambda t, v, n=None, budget=True: act["v"]
E.chooser_live_fraction = lambda lg, act_, n=None: 1.0    # full evidence: the margin is the small one
E._ecs_model = lambda t, pre, sc: 0.02                    # model sees a lost cause
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK})
reset_flags()
ok("E1 a member, a low posterior, limits clear: cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is True)
ok("E2 ...and the hit is recorded for the short confirmation", E.lvc_recent(T, "yes", now) and not E.lvc_recent(T, "yes", now + 30))
E.LVC_HIT.clear(); E.LVP_CACHE.clear(); member["v"] = False
ok("E3 not in the exploration share: no cut (old clock)", E.live_cut_leg(T, "yes", 0.6, SC, now) is False and not E.LVC_HIT)
member["v"] = True; E.LVP_CACHE.clear()
E._ecs_model = lambda t, pre, sc: 0.60
ok("E4 the model disagrees (a good chance): no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E._ecs_model = lambda t, pre, sc: None; E.LVP_CACHE.clear()
ok("E5 no model: no cut (the mid alone never opens the clock)", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E._ecs_model = lambda t, pre, sc: 0.02; E.LVP_CACHE.clear()
act["v"] = (False, "paused or at today's cap")
ok("E6 Pause / daily cap / Full auto off or braked (the loss limit): no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
act["v"] = (True, "")
# the real act-time check, with its three inputs faked one at a time
src_ok = "chooser_grad_act_ok(ticker, 0.0, now, budget=False)" in open("wahome/engine.py").read()
ok("E7 the cut asks the shared act-time check with the weekly budget off (it is not a buy)", src_ok)
E.chooser_grad_act_ok = lambda t, v, n=None, budget=True: act["v"]
E.LVP_CACHE.clear(); flags["live_cut_off"] = False; E.LV_FLAGS.clear()
ok("E8 cut switch off: no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
reset_flags(); flags["live_posterior_off"] = False; E.LV_FLAGS.clear()
ok("E9 posterior switch off: no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
reset_flags(); E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
ok("E10 unreadable settings: no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E.kill_allows = lambda k: flags.get(k, True); reset_flags()
E.BOOK_DEPTH[T] = (now - 500, {"bid": BID, "ask": ASK})
ok("E11 stale book: no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK}); E.LVP_CACHE.clear()
E.chooser_grad_member = boom3
ok("E12 a crashing share read: no cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E.chooser_grad_member = lambda t, lg, a, n=None: member["v"]
# day one (no evidence): the shrink toward the mid makes the cut much more reluctant
E.chooser_live_fraction = lambda lg, act_, n=None: E.GRAD["start"]
E.LVP_CACHE.clear(); E._ecs_model = lambda t, pre, sc: 0.18
ok("E13 day one: a model that is only a little under the book does not cut", E.live_cut_leg(T, "yes", 0.6, SC, now) is False)
E.LVP_CACHE.clear(); E._ecs_model = lambda t, pre, sc: 0.02
ok("E14 day one: a model far under the book does cut (small early exploration)", E.live_cut_leg(T, "yes", 0.6, SC, now) is True)
E.chooser_live_fraction = lambda lg, act_, n=None: 1.0
E.LVC_HIT.clear(); E.LVP_CACHE.clear()

# ---------------------------------------------------------------- stop_loss_leg wiring (F)
E.fresh_live_score = lambda t, s, now=None, loose=False: (SC, "")
E.at_break = lambda sc: False
E.feed_note = lambda *a, **k: None
E._ecs_note = lambda *a, **k: None
E.early_cut_live = lambda *a, **k: False
PR = {"prog": 0.50, "drop": 0.20}
E._ecs_model = lambda t, pre, sc: 0.02; E.LVP_CACHE.clear()
r = E.stop_loss_leg(T, "yes", 0.6, 0.30, PR, now)
ok("F1 early in the game (20% played), live cut says cut: the guard passes", r == (True, ""), r)
E.LVC_HIT.clear(); E.LVP_CACHE.clear(); member["v"] = False
r = E.stop_loss_leg(T, "yes", 0.6, 0.30, PR, now)
ok("F2 not in the share: still 'too early in the game' (the old clock)", r == (False, "too early in the game"), r)
member["v"] = True; E.LVP_CACHE.clear()
r = E.stop_loss_leg(T, "yes", 0.6, 0.55, PR, now)
ok("F3 the drop and under-50% guards still hold under the live cut", r == (False, "not far enough below its pregame chance"), r)
r = E.stop_loss_leg(T, "yes", 0.6, 0.45, dict(PR, drop=0.10), now)
ok("F4 ...a chance under 50% and far enough below passes", r[0] is True, r)
E.fresh_live_score = lambda t, s, now=None, loose=False: (None, "score feed stale")
r = E.stop_loss_leg(T, "yes", 0.6, 0.30, PR, now)
ok("F5 a stale score feed: never", r[0] is False and r[1] == "score feed stale", r)
E.fresh_live_score = lambda t, s, now=None, loose=False: (SC, "")
E.at_break = lambda sc: True; E.break_ok = lambda *a, **k: False
ok("F6 at a break: never", E.stop_loss_leg(T, "yes", 0.6, 0.30, PR, now)[0] is False)
E.at_break = lambda sc: False
ok("F7 no pregame chance: never", E.stop_loss_leg(T, "yes", None, 0.30, PR, now)[0] is False)
LATE = dict(SC, frac=0.3)   # 70% played: the old rule passes with no live help
E.fresh_live_score = lambda t, s, now=None, loose=False: (LATE, "")
E.live_cut_leg = lambda *a, **k: (_ for _ in ()).throw(AssertionError("late game must not need the live cut"))
r = E.stop_loss_leg(T, "yes", 0.6, 0.30, PR, now)
ok("F8 past the half-game mark the old rule passes untouched", r == (True, ""), r)
# early (#193) branch: live cut OR the early-cut rule
E.fresh_live_score = lambda t, s, now=None, loose=False: (dict(SC, frac=0.55), "")
ok("F9 the live cut is a way IN before the clock only: the late-game path never calls it",
   "if not live_cut_leg(ticker, side, pre, sc, now):" in open("wahome/engine.py").read())

# ---------------------------------------------------------------- the short confirmation (G)
E.LVC_HIT.clear()
cf = (3, 180, 300)
ok("G1 a live-only cut confirms on a short run (never longer than the usual)", E.live_confirm([True], cf) == (2, 10.0, 60.0))
ok("G2 any leg on the old clock keeps the usual confirmation", E.live_confirm([True, False], cf) == cf and E.live_confirm([], cf) == cf)
ok("G3 never looser than the usual one", E.live_confirm([True], (2, 5, 20)) == (2, 5, 20))
ok("G4 a junk confirmation falls back, never raises", E.live_confirm([True], None) is None and E.live_confirm([True], "x") == "x")

# ---------------------------------------------------------------- retry spring (H)
ok("H1 the wait scales with the spread", E.retry_backoff_secs(0.02) < E.retry_backoff_secs(0.06) <= E.RETRY["hi"])
ok("H2 never under the floor, never over the cap", E.retry_backoff_secs(0.0) == E.RETRY["lo"] and E.retry_backoff_secs(1.0, 99) == E.RETRY["cap"])
ok("H3 each further try waits longer", E.retry_backoff_secs(0.04, 0) < E.retry_backoff_secs(0.04, 1) < E.retry_backoff_secs(0.04, 2))
ok("H4 an unknown or junk spread uses the default", E.retry_backoff_secs(None) == E.retry_backoff_secs(E.RETRY["default_spread"]) == E.retry_backoff_secs("x") == E.retry_backoff_secs(float("nan")) == E.retry_backoff_secs(-1))
ok("H5 a junk count is the first try", E.retry_backoff_secs(0.04, "x") == E.retry_backoff_secs(0.04, 0) == E.retry_backoff_secs(0.04, -5))
ok("H6 far shorter than the old 5 and 10 minute waits at the start", E.retry_backoff_secs(0.06) < E.LOSSCUT_CLOCK_SECS and E.retry_backoff_secs(0.06) < E.SELL_FAIL_WAITS[0])

E.log_decision = lambda *a, **k: None
E.console_note = lambda *a, **k: None
E.SELL_FAILS.clear()
cool = {"v": 0.0}
E.acct_cooldown_left = lambda now=None: cool["v"]
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK, "spread": 0.03})
reset_flags()
REC = {"ticker": T}
n0 = now
w = [E.sell_backoff_note(T, "yes", 5, REC, "market closed", n0, bid=0.30) for _ in range(3)]
ok("H7 two refusals just count, the third waits (the three-in-a-row limit stays)", w[0] == 0 and w[1] == 0 and w[2] > 0 and E.SELL_FAIL_MAX == 3)
ok("H8 the first wait is short (seconds, not 10 minutes)", 0 < w[2] <= E.RETRY["hi"] + 1e-9 and w[2] < E.SELL_FAIL_WAITS[0])
ok("H9 still waiting a few seconds later with the bid unmoved", E.sell_backoff_left(T, "yes", 5, n0 + 5, bid=0.30) > 0)
ok("H10 the bid moves a little (under the trigger): still waits", E.sell_backoff_left(T, "yes", 5, n0 + 5, bid=0.31) > 0)
cool["v"] = 30.0
ok("H11 a 429 cooldown always holds, even on a big move", E.sell_backoff_left(T, "yes", 5, n0 + 5, bid=0.40) > 0)
cool["v"] = 0.0
ok("H12 a real move in the bid ends the wait early", E.sell_backoff_left(T, "yes", 5, n0 + 5, bid=0.40) == 0)
ok("H13 ...and the move is the new baseline (no instant second release)", E.sell_backoff_note(T, "yes", 5, REC, "x", n0 + 6, bid=0.40) > 0
   and E.sell_backoff_left(T, "yes", 5, n0 + 7, bid=0.40) > 0)
E.SELL_FAILS.clear()
for _ in range(3):
    E.sell_backoff_note(T, "yes", 5, REC, "x", n0, bid=0.30)
for i in range(E.RETRY["move_tries"] + 3):
    E.SELL_FAILS[T]["until"] = n0 + 100
    E.sell_backoff_left(T, "yes", 5, n0 + 1, bid=0.30 + 0.05 * (i + 1) * (1 if i % 2 else -1))
ok("H14 early releases on moves are limited per sale", E.SELL_FAILS[T]["moves"] == E.RETRY["move_tries"])
E.SELL_FAILS.clear()
E.SELL_FAILS.clear()
seq = []
for rnd in range(8):
    for _ in range(3 if rnd == 0 else 1):
        r = E.sell_backoff_note(T, "yes", 5, REC, "x", n0, bid=0.30)
    seq.append(r)
ok("H15 repeated refusals wait longer each round", seq[0] < seq[1] < seq[2], seq)
ok("H16 after many rounds the old hour comes back", seq[-1] == E.SELL_FAIL_WAITS[-1], seq)
ok("H17 a different size starts over", E.sell_backoff_left(T, "yes", 9, n0) == 0 and T not in E.SELL_FAILS)
# switch off: the exact old behaviour
E.SELL_FAILS.clear(); flags["sell_retry_spring_off"] = False; E.LV_FLAGS.clear()
w = [E.sell_backoff_note(T, "yes", 5, REC, "x", n0, bid=0.30) for _ in range(3)]
ok("H18 retry switch off: the old 10 minutes", w[2] == 600)
ok("H19 ...and a big bid move does not release it", E.sell_backoff_left(T, "yes", 5, n0 + 5, bid=0.60) > 0)
w = E.sell_backoff_note(T, "yes", 5, REC, "x", n0 + 700, bid=0.30)
ok("H20 ...then an hour after the next refusal", w == 3600)
reset_flags(); E.SELL_FAILS.clear()
E.kill_allows = lambda k: None; E.LV_FLAGS.clear()
w = [E.sell_backoff_note(T, "yes", 5, REC, "x", n0) for _ in range(3)]
ok("H21 unreadable settings: the old 10 minutes", w[2] == 600)
E.kill_allows = lambda k: flags.get(k, True); reset_flags(); E.SELL_FAILS.clear()

# combos: the loss-cut retry clock
Wt = {"cutting": True, "first": 9.0, "clock_n": 0, "clock_at": now, "spread": 0.03}
E.LV_FLAGS.clear()
real_time = time.time
E.time = types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time) if not k.startswith("__")})
E.time.time = lambda: now + 5
ok("H22 combos: nothing due a few seconds after a failed round", E._clock_due(dict(Wt), "cut loss") == "")
E.time.time = lambda: now + E.retry_backoff_secs(0.03, 0) + 1
ok("H23 combos: due after the short spread-scaled wait", E._clock_due(dict(Wt), "cut loss") == "due")
cool["v"] = 20.0
ok("H24 combos: a 429 cooldown holds the retry", E._clock_due(dict(Wt), "cut loss") == "")
cool["v"] = 0.0
ok("H25 combos: a profit sale never gets the clock", E._clock_due(dict(Wt), "take profit") == "" and E._clock_due(dict(Wt, cutting=False), "cut loss") == "")
ok("H26 combos: the retry cap still applies", E._clock_due(dict(Wt, clock_n=E.RETRY["combo_tries"]), "cut loss") == "cap")
E.time.time = lambda: now + 400
ok("H27 combos: later tries wait longer", E._clock_due(dict(Wt, clock_n=0), "cut loss") == "due" and E.retry_backoff_secs(0.03, 2) > E.retry_backoff_secs(0.03, 0))
ok("H28 combos: a junk wait record means no retry", E._clock_due({"cutting": True, "first": 9.0, "clock_n": 0, "clock_at": "x"}, "cut loss") == "")
flags["sell_retry_spring_off"] = False; E.LV_FLAGS.clear()
E.time.time = lambda: now + 100
ok("H29 retry switch off: the old 5 minute clock (not due at 100 s)", E._clock_due(dict(Wt), "cut loss") == "")
E.time.time = lambda: now + 301
ok("H30 ...due at 5 minutes, and capped at the old 6", E._clock_due(dict(Wt), "cut loss") == "due" and E._clock_due(dict(Wt, clock_n=E.LOSSCUT_CLOCK_MAX), "cut loss") == "cap")
E.time = time
reset_flags()
ok("H31 the spread of the open picks comes from held books only", E.book_spread_mem(T) == 0.03 and E.book_spread_mem("NOPE") is None)
ok("H32 the combo wait remembers the widest spread of its picks", E._need_spread({"need": [(("yes", T), "x"), (("yes", "NOPE"), "y")]}) == 0.03 and E._need_spread({}) is None)

# ---------------------------------------------------------------- review fixes (I)
E.SELL_FAILS.clear(); reset_flags(); cool["v"] = 0.0
E.BOOK_DEPTH[T] = (now, {"bid": 0.30, "ask": 0.33, "spread": 0.03})
for _ in range(3):
    E.sell_backoff_note(T, "yes", 5, REC, "x", n0, bid=0.30)
rel = 0
for i in range(2):                      # fail, bid moves, wait released, fail again: the count must carry over
    b = 0.30 + 0.05 * (i + 1)
    rel += E.sell_backoff_left(T, "yes", 5, n0 + 1, bid=b) == 0
    E.sell_backoff_note(T, "yes", 5, REC, "x", n0 + 1, bid=b)
ok("I1 a move after each refusal counts toward the cap (it is not reset by the next refusal)", E.SELL_FAILS[T]["moves"] == 2 and rel == 2, E.SELL_FAILS[T])
# wobbling market for an hour of 5 s ticks: attempts must stay near the cap
E.SELL_FAILS.clear()
attempts = 0
clock = n0
bid = 0.30
for tick in range(720):
    clock = n0 + 5 * tick
    bid = 0.30 + (0.03 if tick % 2 else 0.0)
    if E.sell_backoff_left(T, "yes", 5, clock, bid=bid):
        continue
    attempts += 1
    E.sell_backoff_note(T, "yes", 5, REC, "x", clock, bid=bid)
ok("I2 an hour of a wobbling 3c market makes only a handful of refused attempts", attempts <= 20, attempts)
E.SELL_FAILS.clear()
attempts = 0
for tick in range(720):
    clock = n0 + 5 * tick
    bid = 0.30 + (0.03 if tick % 2 else 0.0)
    if E.sell_backoff_left(T, "yes", 5, clock, bid=bid):
        continue
    attempts += 1
    E.sell_backoff_note(T, "yes", 5, REC, "x", clock, bid=bid)
    if attempts > 200: break
ok("I3 the same market with the hour wait reached: the hour wait is never released by a move",
   E.SELL_FAILS[T]["level"] > E.RETRY["move_tries"] and E.sell_backoff_left(T, "yes", 5, clock, bid=0.90) > 0)
E.SELL_FAILS[T]["moves"] = 0
ok("I4 ...even with moves left, a wait at the hour level holds", E.SELL_FAILS[T]["until"] - clock > 0 and E.sell_backoff_left(T, "yes", 5, clock, bid=0.05) > 0)
# book age: the live path never rests on a book older than LVP["book_age"]
ok("I5 the live book age is short", E.LVP["book_age"] <= 15)
E.BOOK_DEPTH[T] = (now - 30, {"bid": BID, "ask": ASK}); E.LVP_CACHE.clear()
ok("I6 a 30 s old book is too old for the live posterior", E.live_post_book(T, "yes", now) is None and E.live_posterior(T, "yes", 0.6, SC, now) is None)
E.BOOK_DEPTH[T] = (now - 5, {"bid": BID, "ask": ASK})
ok("I7 a 5 s old book is fine", E.live_post_book(T, "yes", now) is not None)
E.BOOK_DEPTH[T] = (now + 100, {"bid": BID, "ask": ASK})
ok("I8 a book stamped in the future is refused", E.live_post_book(T, "yes", now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": 0.35, "ask": 0.30})
ok("I9 a crossed book is refused", E.live_post_book(T, "yes", now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": None, "ask": 0.33})
ok("I10 a book with no bid is refused", E.live_post_book(T, "yes", now) is None)
E.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": ASK, "spread": 0.03}); E.LVP_CACHE.clear(); E.LVC_HIT.clear()
ok("I11 the old early-cut reader still keeps its own 60 s book age", E._ecs_book(T, "yes", now + 50) == (BID, ASK))
# combo cap: after combo_tries clock tries, no more clock retries however long it waits
E.time = types.SimpleNamespace(**{k: getattr(time, k) for k in dir(time) if not k.startswith("__")})
E.time.time = lambda: now + 10 ** 6
Wc = {"cutting": True, "first": 9.0, "clock_n": 0, "clock_at": now, "spread": 0.03}
tries = 0
while E._clock_due(Wc, "cut loss") == "due" and tries < 100:
    Wc["clock_n"] += 1; tries += 1
ok("I12 combos: exactly combo_tries quick retries, then only a real change", tries == E.RETRY["combo_tries"] and E._clock_due(Wc, "cut loss") == "cap", tries)
E.time = time
