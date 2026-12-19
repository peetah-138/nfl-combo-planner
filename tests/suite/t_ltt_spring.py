# CHECK: group=engine
# The live entry trade "spring" (MONEY): the per-trade brake, the smarter stop, the per-market cooldown and the stop-regret record.
#  A  the kill switch `ltt_spring_off`: default, tri-state, registered in all six places, off = the old behaviour
#  B  the brake (`ltt_brake_k`, `ltt_scale`, `ltt_fraction`): every close counts at once, pooled across leagues, recovers, never zero
#  C  the stop gate (`ltt_stop_gate`): confirmation, wide quote waits a bounded time, deep drop sells at once, stale = hold
#  D  the exit ladder (`ltt_exit_ladder`): IOC-only steps, passive first, aborts when the bid climbs back, refusal handling
#  E  the cooldown (`ltt_cooldown_left`): after a stop-out (scaled with the loss) and after an unfilled takedown
#  F  the stop regret record (`ltt_regret_pass`): saved vs hold-to-settlement, once, no dollar amounts in the log
#  H  end-to-end `ltt_manage_held` (network stubbed): unreadable stretches, deep drop, refused ladder, check:, recovered bid, switch off
#  J  the total-time cap under the stop line (`ltt_maxhold_off`, `ltt_under_add`, `ltt_manage_held`): flapping bid, unreadable, restart, switch
#  I  the sized (non-floored) path's brake, numerically
#  G  mutants (each must be caught, including the wiring mutants run through H's scenarios)
import os, re, json, tempfile, traceback, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_760_000_000.0
STRAT = "E3_ask_30_50"
HANDS = {"off": False}


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    """The function with one change compiled into the engine; returns it and puts the real one back."""
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def recent(*pls, t0=NOW - 3600):
    """A tally with these closes (cents per trade), oldest first, one minute apart."""
    return {"n": len(pls), "wins": sum(1 for p in pls if p > 0), "net_c": float(sum(pls)), "recent": [[t0 + 60 * i, float(p)] for i, p in enumerate(pls)]}


def A():
    settings()
    E.CFG.pop("ltt_spring_off", None)
    E.LV_FLAGS.clear()
    ok("A default is spring ON (switch False)", E.DEFAULTS.get("ltt_spring_off") is False and E.ltt_spring_on() is True)
    for body, want, name in (({"ltt_spring_off": True}, False, "True = off"), ({"ltt_spring_off": "true"}, False, "'true' = off"), ({"ltt_spring_off": "false"}, True, "'false' = on"),
                             ({"ltt_spring_off": "garbage"}, False, "junk = off"), ("{not json", False, "unreadable = off"), ("[1,2]", False, "not an object = off")):
        settings(body); E.LV_FLAGS.clear()
        ok("A switch " + name, E.ltt_spring_on() is want)
    settings(); E.LV_FLAGS.clear()
    ok("A in SHARED_KEYS", "ltt_spring_off" in E.SHARED_KEYS)
    ok("A in the engine WATCHER_SYNCED", "ltt_spring_off" in E.WATCHER_SYNCED)
    ok("A engine switch() row", 'switch("ltt_spring_off"' in ENG)
    W = open("wtest/combo_watcher.py", encoding="utf-8").read()
    ok("A in the watcher lists (SYNCED and SET_KEYS)", W.count('"ltt_spring_off"') >= 2)
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    m = re.search(r"tgl\('ltt_spring_off'.*", js)
    ok("A settings row exists, plain words, no dollar sign", m is not None and "$" not in m.group(0))
    ok("A the backup copy never runs it", "not ROLE_BACKUP" in func_src("ltt_spring_on"))


def B():
    now = NOW
    eight_losses = recent(*([-34.0] * 8))
    k8 = E.ltt_brake_k(eight_losses, now)
    ok("B 8 straight stop-outs already brake about 2.7 halvings", 2.5 < k8 <= 3.0, k8)
    ok("B the first loss barely moves it", E.ltt_brake_k(recent(-34.0), now) == 0.0 or E.ltt_brake_k(recent(-34.0), now) < 0.4)
    ok("B every close counts at once (k grows trade by trade)", E.ltt_brake_k(recent(*([-34.0] * 3)), now) < E.ltt_brake_k(recent(*([-34.0] * 6)), now) < k8)
    ok("B capped at brake_max", E.ltt_brake_k(recent(*([-30.0] * 12)), now) <= E.LTT["brake_max"] + 1e-9)
    ok("B wins win it back", E.ltt_brake_k(recent(*([-34.0] * 8 + [40.0] * 4)), now) < k8)
    ok("B a net-positive record has no brake whatever the loss count", E.ltt_brake_k(recent(*([-5.0] * 6 + [80.0] * 2)), now) == 0.0)
    old = recent(*([-34.0] * 8), t0=now - 5 * 86400)
    ok("B old closes fall out (the brake relaxes by itself)", E.ltt_brake_k(old, now) == 0.0)
    pool = recent(*([-34.0] * 8))
    ok("B the pooled record brakes a league with no closes of its own", E.ltt_brake_k({"n": 0, "wins": 0, "net_c": 0.0, "recent": []}, now, pool) > 2.0)
    ok("B a tally from before the spring is read as its totals (losing record brakes)", E.ltt_brake_k({"n": 8, "wins": 0, "net_c": -272.0}, now) > 2.0)
    ok("B ...a winning old tally does not", E.ltt_brake_k({"n": 20, "wins": 12, "net_c": 90.0}, now) == 0.0)
    ok("B junk never raises", E.ltt_brake_k("x", now) == 0.0 and E.ltt_brake_k(None, None) == 0.0)
    # the sizing-off path: the fraction shrinks but never reaches zero
    ok("B ltt_fraction and ltt_scale take the spring args", "spring" in E.ltt_fraction.__code__.co_varnames and "spring" in E.ltt_scale.__code__.co_varnames)
    ok("B explore floor is positive", E.LTT["explore_frac"] > 0)


def C():
    g = E.ltt_stop_gate
    L = E.LTT
    st = {}
    ok("C a deep drop sells at once", g({}, 20, 22, 60.0, NOW)[0] is True)
    ok("C no price = no sale", g({}, None, None, 60.0, NOW)[0] is False)
    st = {}
    ok("C the first confirming read waits", g(st, 44, 46, 60.0, NOW)[0] is False)
    ok("C a second read too soon does not count", g(st, 44, 46, 60.0, NOW + 1)[0] is False)
    ok("C a second read a few seconds later confirms", g(st, 44, 46, 60.0, NOW + L["stop_gap"] + 0.1)[0] is True)
    st = {}
    g(st, 44, 46, 60.0, NOW)
    g(st, 44, 52, 60.0, NOW + 5)          # wide quote: resets the count
    ok("C a wide quote resets the confirmation", st.get("reads") == 0 and g(st, 44, 46, 60.0, NOW + 10)[0] is False)
    st = {}
    r = [g(st, 44, 54, 60.0, NOW + s)[0] for s in (0, 5, 10, 15)]
    ok("C a wide quote waits...", not any(r))
    ok("C ...but never past stop_wait_s", g(st, 44, 54, 60.0, NOW + L["stop_wait_s"] + 1)[0] is True)
    st = {}
    ok("C a one-sided quote (ask at or under bid) is not a confirmation", g(st, 44, 44, 60.0, NOW)[0] is False and st.get("reads", 0) == 0)


class Sells:
    def __init__(self, plan):
        self.plan, self.calls = list(plan), []

    def __call__(self, tk, side, n, price, coid=None):
        self.calls.append((tk, side, n, round(price, 4)))
        r = self.plan.pop(0) if self.plan else ("fill", None)
        if r[0] == "fill":
            return n, None
        if r[0] == "none":
            return 0, r[1]
        return r[1], None


def D():
    real = (E.sell_single_now, E.refusal_take, E.unread_take, E.book_depth, E.trading_paused, E.hands_off, E.manual_selling)
    E.hands_off = lambda t: HANDS["off"]
    E.manual_selling = lambda t: False
    HANDS["off"] = False
    E.refusal_take = lambda: None
    E.unread_take = lambda: None
    E.trading_paused = lambda: False
    E.LTT["step_wait"] = 0
    try:
        bk = {"bid": 0.44, "ask": 0.47}
        E.book_depth = lambda tk, max_age=5: dict(bk)
        s = Sells([("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a wide gap tries the middle first, IOC through sell_single_now, and a fill ends it", sold == 10 and err is None and len(s.calls) == 1 and s.calls[0][3] == 0.47)
        ok("D the proceeds are priced at the limit, after fees", 4.5 < proc < 4.71, proc)
        s = Sells([("none", "Kalshi didn't take the order"), ("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a refused passive step falls back to the fresh bid", sold == 10 and len(s.calls) == 2 and s.calls[1][3] == 0.44)
        s = Sells([("none", "no"), ("none", "no")]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D two refusals sell nothing and report it", sold == 0 and err and proc == 0.0)
        s = Sells([("none", "no"), ("fill", None)]); E.sell_single_now = s
        E.ltt_exit_ladder("T", 10, 44, 46, 60.0, 5)
        ok("D tight gap: no passive step; repeated refusals step down at most step_max_c", len(s.calls) == 1 and s.calls[0][3] == round((44 - E.LTT["step_max_c"]) / 100.0, 4))
        s = Sells([("part", 4), ("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a partial passive fill sells only the remainder next", sold == 10 and s.calls[1][2] == 6)
        s = Sells([("none", "check: Timeout")]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D an unknown outcome stops the ladder at once (never resent)", len(s.calls) == 1 and str(err).startswith("check:"))
        bk.update(bid=0.50, ask=0.52)           # the bid climbs back over the stop line during the wait
        s = Sells([("none", "no")]); E.sell_single_now = s
        sold, err, proc, avg, info = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D if the bid climbs back over the stop line the rest is NOT sold", sold == 0 and len(s.calls) == 1 and info["recovered"] is True)
        bk.update(bid=0.44, ask=0.47)
        E.trading_paused = lambda: True
        s = Sells([("none", "no")]); E.sell_single_now = s
        E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D Pause between steps stops the ladder", len(s.calls) == 1)
        E.trading_paused = lambda: False
        HANDS["off"] = True
        s = Sells([("none", "no")]); E.sell_single_now = s
        E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a hands-off marker between steps stops the ladder", len(s.calls) == 1)
        HANDS["off"] = False
        ok("D only IOC sells: the ladder never posts a resting order", "kalshi_send" not in func_src("ltt_exit_ladder") and "good_till_canceled" not in func_src("ltt_exit_ladder"))
    finally:
        E.sell_single_now, E.refusal_take, E.unread_take, E.book_depth, E.trading_paused, E.hands_off, E.manual_selling = real
        E.LTT["step_wait"] = 2.0


def E_():
    now = NOW
    base = {"ticker": "KXT-A", "league": "nhl", "strategy": STRAT}
    d = {"trades": {"a": dict(base, state="closed", exit_why="stop", exit_at=now - 60, pl=-1.0, stake=3.0)}, "tally": {}}
    left, why = E.ltt_cooldown_left(d, "KXT-A", now)
    ok("E a stop-out rests the market", left > 0 and why)
    ok("E other markets are free", E.ltt_cooldown_left(d, "KXT-B", now) == (0.0, ""))
    d2 = {"trades": {"a": dict(base, state="closed", exit_why="stop", exit_at=now - 60, pl=-3.0, stake=3.0)}, "tally": {}}
    ok("E a bigger loss rests longer", E.ltt_cooldown_left(d2, "KXT-A", now)[0] > left)
    d3 = {"trades": {"a": dict(base, state="closed", exit_why="stop", exit_at=now - 60, pl=-3.0, stake=3.0), "b": dict(base, state="closed", exit_why="stop", exit_at=now - 30, pl=-3.0, stake=3.0)}, "tally": {}}
    ok("E a second stop-out the same day rests longer still, within the day cap", E.ltt_cooldown_left(d3, "KXT-A", now)[0] > E.ltt_cooldown_left(d2, "KXT-A", now)[0])
    ok("E the rest ends", E.ltt_cooldown_left(d, "KXT-A", now + E.LTT["cd_day_cap"] + 10) == (0.0, ""))
    ok("E a stop that SAVED nothing (profit) does not rest it", E.ltt_cooldown_left({"trades": {"a": dict(base, state="closed", exit_why="stop", exit_at=now - 5, pl=0.5, stake=3.0)}}, "KXT-A", now) == (0.0, ""))
    du = {"trades": {"u": dict(base, state="skipped", note="not filled", done_at=now - 10)}, "tally": {}}
    lu, wu = E.ltt_cooldown_left(du, "KXT-A", now)
    ok("E an unfilled takedown rests the market briefly", 0 < lu <= E.LTT["unf_base"] and wu)
    du["trades"]["v"] = dict(base, state="skipped", note="not filled", done_at=now - 5)
    ok("E repeated unfilled takedowns back off, never over unf_cap", lu < E.ltt_cooldown_left(du, "KXT-A", now)[0] <= E.LTT["unf_cap"])
    ok("E junk never raises", E.ltt_cooldown_left(None, "x", now) == (0.0, ""))
    ok("E the scan and the floors read it", "ltt_cooldown_left" in func_src("ltt_scan") and "ltt_cooldown_left" in func_src("ltt_floors"))


def F_():
    real = (E.ltt_load, E.ltt_mut, E._market_results, E.log_decision)
    state = {"trades": {}, "tally": {"nhl|" + STRAT: {"n": 2, "net_c": -60.0, "wins": 0}}}
    LOG = []
    E.ltt_load = lambda: json.loads(json.dumps(state))

    def mut(f):
        f(state)
    E.ltt_mut = mut
    E.log_decision = lambda rec: LOG.append(rec)
    now = NOW
    mk = lambda tid, tk, pl, ex=None: dict(id=tid, ticker=tk, league="nhl", strategy=STRAT, state="closed", exit_why="stop", exit_at=now - 3600, pl=pl, stake=3.0, stake0=3.0, n0=5, filled=5)
    state["trades"].update(a=mk("a", "KXA", -1.5), b=mk("b", "KXB", -1.5), c=mk("c", "KXC", -1.5))
    state["trades"]["h"] = dict(mk("h", "KXH", -1.5), exit_why="horizon")
    E._market_results = lambda tks: {"KXA": "yes", "KXB": "no"}
    try:
        n = E.ltt_regret_pass(now, force=True)
        a, b = state["trades"]["a"], state["trades"]["b"]
        ok("F two settled stops are recorded, the unsettled one waits", n == 2 and state["trades"]["c"].get("held_result") is None)
        ok("F pick WON after the stop: the stop cost money (negative saved)", a["held_result"] == "yes" and a["stop_saved_c"] < 0)
        ok("F pick LOST: the stop saved money (positive saved)", b["held_result"] == "no" and b["stop_saved_c"] > 0)
        ok("F a non-stop exit is never touched", state["trades"]["h"].get("held_result") is None)
        t = state["tally"]["nhl|" + STRAT]
        ok("F the tally counts stops, those that won after, and the running saved", t.get("stops_n") == 2 and t.get("stops_won") == 1 and "stops_saved_c" in t)
        ok("F no dollar amounts in the decision log", len(LOG) == 2 and not any("$" in json.dumps(r) for r in LOG))
        n2 = E.ltt_regret_pass(now, force=True)
        ok("F recorded once only", n2 == 0 and state["tally"]["nhl|" + STRAT]["stops_n"] == 2)
        ok("F throttled", E.ltt_regret_pass(now + 1) == 0)
        summ = E.ltt_regret_summary(state)
        ok("F the audit summary reads the tally", summ["nhl|" + STRAT]["stops"] == 2 and summ["nhl|" + STRAT]["won_after"] == 1)
        E._market_results = lambda tks: (_ for _ in ()).throw(RuntimeError("x"))
        state["trades"]["c"]["exit_at"] = now - 100
        ok("F a failed read never raises and records nothing", E.ltt_regret_pass(now + 1000, force=True) == 0)
        ok("F it is record-only: the entry path never reads the stop_saved record", "stop_saved_c" not in func_src("ltt_enter") and "stop_saved_c" not in func_src("ltt_scale"))
    finally:
        E.ltt_load, E.ltt_mut, E._market_results, E.log_decision = real


# ---- end-to-end wiring of ltt_manage_held (the network stubbed): the real gate, ladder and state file together
WIRE = {"tk": "KXWIRE-A", "book": None, "sells": None, "pos": 10}


def wire_setup(plan=None, extra_trades=None):
    settings(); E.LV_FLAGS.clear(); E.CFG.pop("ltt_spring_off", None)
    E.LTT.update(file=os.path.join(tempfile.mkdtemp(), "lt.json"), step_wait=0)
    E.LTT_ST["stops"].clear()
    E.trading_paused = lambda: False
    E.can_trade = lambda: True
    E.acct_cooldown_left = lambda now=None: 0
    E.hands_off = lambda t: False
    E.manual_selling = lambda t: False
    E.order_unsure = lambda t: False
    E.resting_sells = lambda: set()
    E.MINE.setdefault("selling", set()).clear()
    E.leg_score = lambda l: {"me": 50, "opp": 48}
    E.live_posterior = lambda *a, **k: None
    E.refusal_take = lambda: None
    E.unread_take = lambda: None
    E.log_decision = lambda rec: None
    E._set_items = lambda *a, **k: None
    E.ltt_positions = lambda: {WIRE["tk"]: WIRE["pos"]}
    E.book_depth = lambda tk, max_age=5: (dict(WIRE["book"]) if WIRE["book"] else None)
    WIRE["sells"] = Sells(plan or [])
    E.sell_single_now = WIRE["sells"]
    tr = dict(id="w1", ticker=WIRE["tk"], game="G", league="nhl", strategy=STRAT, day="2025-10-09", state="held", filled=10, stake=6.9, entry_c=66.0,
              held_at=NOW - 100, horizon_s=None, ref_c=None, hold_c=None, snap=[50, 48], posted_at=NOW - 200)
    E.ltt_mut(lambda st: st["trades"].update(w1=tr, **(extra_trades or {})))


def wtrade():
    return E.ltt_load()["trades"]["w1"]


def drive(fn, reads, step=5.0):
    """One look every `step` seconds; `reads` is [(bid, ask) or None] per look. Returns the seconds after the first look at which the first sale went out (None = never)."""
    t = NOW
    for i, rd in enumerate(reads):
        WIRE["book"] = None if rd is None else {"bid": rd[0] / 100.0, "ask": rd[1] / 100.0}
        n0 = len(WIRE["sells"].calls)
        fn("w1", t)
        if len(WIRE["sells"].calls) > n0:
            return t - NOW
        t += step
    return None


def H():
    fn = E.ltt_manage_held
    WIDE = (48, 56)           # 8c apart: wide; the stop line is 66 - 15 = 51
    wire_setup()
    got = drive(fn, [WIDE, None, WIDE, None, WIDE, WIDE, WIDE])
    ok("H a wide quote with unreadable reads between still sells within 25 s of the first stop read", got is not None and got <= 25, got)
    ok("H ...and the trade is closed with the stop recorded", wtrade()["state"] == "closed" and str(wtrade().get("exit_why", "")).startswith("stop"))
    wire_setup()
    got = drive(fn, [WIDE, None, None, None, None, None, None, None])
    ok("H unreadable from the second look on: the stop still sells blind at the last bid once it has stood 20 s", got is not None and 20 <= got <= 25 and WIRE["sells"].calls[0][3] <= 0.48, got)
    wire_setup()
    got = drive(fn, [WIDE, WIDE, WIDE])
    ok("H a wide quote is NOT sold in the first seconds", got is None)
    wire_setup()
    got = drive(fn, [(30, 33)])
    ok("H a 30c+ drop sells at once", got == 0.0)
    wire_setup()
    got = drive(fn, [(48, 50), (48, 50), (48, 50)], step=4.0)
    ok("H two tight confirming reads sell", got is not None and got <= 8.0, got)
    # a refused ladder looks again after 6 s, not before
    wire_setup(plan=[("none", "refused"), ("none", "refused"), ("none", "refused"), ("none", "refused"), ("fill", None)])
    t = NOW
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", t); c1 = len(WIRE["sells"].calls)
    fn("w1", t + 3); c2 = len(WIRE["sells"].calls)
    fn("w1", t + 6.5); c3 = len(WIRE["sells"].calls)
    ok("H a refused stop is not retried inside 6 s and is looked at again after it", c1 >= 1 and c2 == c1 and c3 > c2 and wtrade()["state"] in ("held", "closed"))
    wire_setup(plan=[("none", "refused"), ("none", "refused")])
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW)
    ok("H a refusal counts a stop try", int(wtrade().get("stop_tries") or 0) == 1 and wtrade()["state"] == "held")
    # an unknown outcome is never resent
    wire_setup(plan=[("none", "check: Timeout")])
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW)
    n1 = len(WIRE["sells"].calls)
    for k in range(1, 6):
        fn("w1", NOW + 10 * k)
    ok("H a check: outcome goes to 'check' and is never resent", wtrade()["state"] == "check" and len(WIRE["sells"].calls) == n1)
    # the bid recovers during the ladder: nothing more is sold, no try is counted, the memory starts over
    wire_setup(plan=[("none", "no")])
    WIRE["book"] = {"bid": 0.44, "ask": 0.50}
    real_bd = E.book_depth
    calls = {"n": 0}

    def bd(tk, max_age=5):
        calls["n"] += 1
        return {"bid": 0.44, "ask": 0.48} if calls["n"] <= 2 else {"bid": 0.60, "ask": 0.62}
    E.book_depth = bd
    fn("w1", NOW)               # a deep-ish 22c drop: sells at once on the first read? bid 44 is 22c under, not deep (30c), so it waits for a second read
    fn("w1", NOW + 4)
    E.book_depth = real_bd
    ok("H a recovered bid above the stop line re-holds with no stop try counted", len(WIRE["sells"].calls) == 1 and wtrade()["state"] == "held" and int(wtrade().get("stop_tries") or 0) == 0 and "w1" not in E.LTT_ST["stops"])
    # (a) the ladder ended because the bid climbed back; a deep drop a few seconds later is still sold at the fast retry, not 30 s later
    wire_setup(plan=[("none", "no"), ("fill", None)])
    calls2 = {"n": 0}

    def bd2(tk, max_age=5):
        calls2["n"] += 1
        return {"bid": 0.44, "ask": 0.48} if calls2["n"] <= 2 else {"bid": 0.60, "ask": 0.62}
    E.book_depth = bd2
    fn("w1", NOW); fn("w1", NOW + 4)
    E.book_depth = real_bd
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    n_before = len(WIRE["sells"].calls)
    for dt in (7, 8, 9, 10):
        fn("w1", NOW + 4 + dt)
        if len(WIRE["sells"].calls) > n_before:
            break
    ok("H after a recovered ladder a 30c deep drop sells within 10 s of the last try", len(WIRE["sells"].calls) > n_before and wtrade()["state"] == "closed", dt)
    # (b) a refused stop, then a readable bid above the line (memory cleared), then a deep drop: sold at the fast retry
    wire_setup(plan=[("none", "no"), ("fill", None)])
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW)
    c_ref = len(WIRE["sells"].calls)
    WIRE["book"] = {"bid": 0.60, "ask": 0.62}
    fn("w1", NOW + 6.5)
    cleared = "w1" not in E.LTT_ST["stops"]
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW + 10)
    ok("H a refused stop, an above-line read, then a deep drop sells at the fast retry", c_ref == 1 and cleared and len(WIRE["sells"].calls) == 2 and wtrade()["state"] == "closed")
    # an exit that is not a stop keeps the slow retry (the fast one belongs to stops only)
    wire_setup(plan=[("none", "no")])
    E.ltt_mut(lambda st: st["trades"]["w1"].update(exit_why="horizon", exit_at=NOW))
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW + 10)
    ok("H a non-stop try is not retried at the 6 s stop rhythm", len(WIRE["sells"].calls) == 0)
    # a two-step ladder: the closed trade records the FRESH bid it sold at
    wire_setup(plan=[("none", "no"), ("fill", None)])
    calls3 = {"n": 0}

    def bd3(tk, max_age=5):
        calls3["n"] += 1
        return {"bid": 0.44, "ask": 0.48} if calls3["n"] <= 2 else {"bid": 0.46, "ask": 0.48}
    E.book_depth = bd3
    fn("w1", NOW); fn("w1", NOW + 4)
    E.book_depth = real_bd
    ok("H a two-step ladder closes at the fresh bid it sold at", wtrade()["state"] == "closed" and wtrade().get("exit_c") == 46 and len(WIRE["sells"].calls) == 2, wtrade().get("exit_c"))
    # a readable bid above the line clears the stop memory; an unreadable read does not
    wire_setup()
    drive(fn, [WIDE])
    ok("H the stop memory exists after a wide read", "w1" in E.LTT_ST["stops"])
    drive(fn, [None])
    ok("H an unreadable read keeps the stop's clock", "first" in E.LTT_ST["stops"].get("w1", {}))
    WIRE["book"] = {"bid": 0.60, "ask": 0.62}
    fn("w1", NOW + 50)
    ok("H a readable bid above the stop line clears it", "w1" not in E.LTT_ST["stops"])
    # the cooldown never blocks an exit
    wire_setup(extra_trades={"o": dict(id="o", ticker=WIRE["tk"], league="nhl", strategy=STRAT, state="closed", exit_why="stop", exit_at=NOW - 30, pl=-3.0, stake=3.0)})
    got = drive(fn, [(30, 33)])
    ok("H a recent stop-out cooldown on the market never blocks an exit", got == 0.0)
    # the exit price recorded is the ladder's fresh bid, and exit_why does not keep a stale 'stop' that shortens a later non-stop retry
    wire_setup()
    drive(fn, [(30, 33)])
    ok("H the closed stop records its bid and the stop details", wtrade().get("exit_c") == 30 and wtrade().get("stop_level_c") == 51.0)
    # the spring off = exactly the old one-try stop: first look sells at the bid with one IOC and no gate
    settings({"ltt_spring_off": True}); E.LV_FLAGS.clear()
    wire_setup()
    settings({"ltt_spring_off": True}); E.LV_FLAGS.clear()
    got = drive(fn, [WIDE])
    ok("H switch off: the old one-try stop sells at the first look, one order, no gate", got == 0.0 and len(WIRE["sells"].calls) == 1 and WIRE["sells"].calls[0][3] == 0.48)
    # switch off: a stop retry waits the old 30 s, not the 6 s of the spring
    wire_setup(plan=[("fill", None)])
    settings({"ltt_spring_off": True}); E.LV_FLAGS.clear()
    E.ltt_mut(lambda st: st["trades"]["w1"].update(exit_why="stop", exit_at=NOW))
    WIRE["book"] = {"bid": 0.30, "ask": 0.33}
    fn("w1", NOW + 10)
    waited = len(WIRE["sells"].calls) == 0
    fn("w1", NOW + 31)
    ok("H switch off: a stop retry waits 30 s, not 6 s", waited and len(WIRE["sells"].calls) == 1)
    settings(); E.LV_FLAGS.clear()


def I_():
    """The sized (non-floored) path's use of the brake, numerically."""
    ev = {"n": 40, "p": 0.6, "mean_c": 6.0, "games": 20, "refuted": False}
    now = NOW
    t8 = recent(*([-34.0] * 8))
    s_old, k_old = E.ltt_scale(ev, t8, False, None, now)
    s_new, k_new = E.ltt_scale(ev, t8, True, None, now)
    ok("I with 8 stop-outs the old rule has not braked at all", k_old == 0)
    ok("I with 8 stop-outs the spring brake is on, matching ltt_brake_k", abs(k_new - E.ltt_brake_k(t8, now)) < 1e-9 and k_new > 2.0)
    ok("I the sized scale shrinks by about 2**k and never under hard_min", s_new < s_old and s_new >= E.SZ["hard_min"] - 1e-9)
    s0, k0 = E.ltt_scale(ev, None, True, None, now)
    ok("I no losses = no brake, same scale as without the spring", k0 == 0 and abs(s0 - E.ltt_scale(ev, None, False, None, now)[0]) < 1e-9)
    f_new = E.ltt_slice(ev, t8, True, None, now)[0]
    f_old = E.ltt_slice(ev, t8, False, None, now)[0]
    ok("I the live share is smaller under the brake and still above zero", 0 < f_new < f_old)
    big = recent(*([-34.0] * 12))
    ok("I the sized share never reaches zero even at the cap", E.ltt_slice(ev, big, True, None, now)[0] >= E.SZ["slice_lo"] - 1e-9 or E.ltt_slice(ev, big, True, None, now)[0] > 0)
    f_floor = E.ltt_fraction(ev, big, True, None, now)
    ok("I the sizing-off share floors at explore_frac, not zero", f_floor >= E.LTT["explore_frac"] - 1e-9)
    rec = recent(*([-34.0] * 8 + [60.0] * 6))
    ok("I a recovering record relaxes the brake", E.ltt_scale(ev, rec, True, None, now)[1] < k_new)
    pool = recent(*([-34.0] * 8))
    ok("I a league with no losses of its own is braked by the pool on the sized path", E.ltt_scale(ev, {"n": 0, "wins": 0, "net_c": 0.0, "recent": []}, True, pool, now)[1] > 2.0)


def G():
    now = NOW
    eight = recent(*([-34.0] * 8))
    ok("G mutant: brake needs 30 trades (the old rule) is caught", (lambda m: m is not None and m(eight, now) < 1.0)(mutated("ltt_brake_k", "(loss - wins) / LTT[\"brake_per\"]", "((loss - wins) // 30)")))
    ok("G mutant: brake ignores the pool is caught", (lambda m: m is not None and m({"n": 0, "wins": 0, "net_c": 0.0, "recent": []}, now, eight) == 0.0)(mutated("ltt_brake_k", "for src in (tally, pool):", "for src in (tally,):")))
    ok("G mutant: no cap on the brake is caught", (lambda m: m is not None and m(recent(*([-30.0] * 40)), now) > E.LTT["brake_max"])(mutated("ltt_brake_k", "min(LTT[\"brake_max\"], max(ks))", "max(ks)")))
    ok("G mutant: deep stop waits is caught", (lambda m: m is not None and m({}, 20, 22, 60.0, NOW)[0] is False)(mutated("ltt_stop_gate", "if bid_c <= float(entry_c) - LTT[\"stop_deep_c\"]:", "if False:")))
    ok("G mutant: wide quote never times out is caught", (lambda m: m is not None and m({"first": NOW - 100}, 44, 54, 60.0, NOW)[0] is False)(mutated("ltt_stop_gate", "if now - first >= LTT[\"stop_wait_s\"]:", "if False:")))
    ok("G mutant: one read is enough is caught", (lambda m: m is not None and m({}, 44, 46, 60.0, NOW)[0] is True)(mutated("ltt_stop_gate", "st[\"reads\"] >= LTT[\"stop_need\"]", "st[\"reads\"] >= 1")))
    ok("G mutant: wide quote counts as a read is caught", (lambda m: m is not None and (m({}, 44, 56, 60.0, NOW), m({"first": NOW, "reads": 1, "last": NOW}, 44, 56, 60.0, NOW + 4))[1][0] is True)(mutated("ltt_stop_gate", "or (ask_c - bid_c) > LTT[\"stop_spread_c\"] + 1e-9 or ask_c <= bid_c:", "or False:")))
    ok("G mutant: cooldown scaled flat is caught", (lambda m: m is not None and m({"trades": {"a": {"ticker": "K", "state": "closed", "exit_why": "stop", "exit_at": NOW - 60, "pl": -3.0, "stake": 3.0}}}, "K", NOW)[0] == m({"trades": {"a": {"ticker": "K", "state": "closed", "exit_why": "stop", "exit_at": NOW - 60, "pl": -0.3, "stake": 3.0}}}, "K", NOW)[0])(mutated("ltt_cooldown_left", "LTT[\"cd_per_loss\"] * share", "0")))
    ok("G mutant: unfilled takedown ignored is caught", (lambda m: m is not None and m({"trades": {"u": {"ticker": "K", "state": "skipped", "note": "not filled", "done_at": NOW - 5}}}, "K", NOW)[0] == 0.0)(mutated("ltt_cooldown_left", "elif st == \"skipped\" and", "elif False and")))

    # the wiring mutants run the mutated function through the same scenarios
    def run_wire(m, reads, **kw):
        wire_setup(**kw)
        return drive(m, reads)
    WIDE = (48, 56)
    m = mutated("ltt_manage_held", 'if spring and why == "stop":', "if False:")
    ok("G mutant: the stop is not gated in manage_held is caught", m is not None and run_wire(m, [WIDE, WIDE, WIDE]) == 0.0)
    m = mutated("ltt_manage_held", 'if spring and bid_c is not None and not (act == "sell" and why == "stop"):', 'if spring and not (act == "sell" and why == "stop"):')
    ok("G mutant: an unreadable read wipes the stop memory is caught (the stop is held past 25 s)", m is not None and (run_wire(m, [WIDE, None, WIDE, None, None, None, None, None, None, None, None]) or 99) > 25)
    m = mutated("ltt_manage_held", 'if now - float(mem.get("first", now)) >= LTT["stop_wait_s"] and mem.get("bid") is not None:', "if False:")
    ok("G mutant: no blind sale after 20 s is caught", m is not None and run_wire(m, [WIDE, None, None, None, None, None, None, None, None]) is None)
    m = mutated("ltt_manage_held", "int(ladder and not info.get(\"recovered\"))", "int(ladder)")
    def recov(mm):
        wire_setup(plan=[("none", "no")])
        calls = {"n": 0}

        def bd(tk, max_age=5):
            calls["n"] += 1
            return {"bid": 0.44, "ask": 0.48} if calls["n"] <= 2 else {"bid": 0.60, "ask": 0.62}
        E.book_depth = bd
        mm("w1", NOW); mm("w1", NOW + 4)
        return int(wtrade().get("stop_tries") or 0)
    ok("G mutant: a recovered ladder counts as a refusal is caught", m is not None and recov(E.ltt_manage_held) == 0 and recov(m) == 1)
    m = mutated("ltt_manage_held", "LTT[\"stop_retry_s\"] if stopped else LTT[\"retry_s\"]", "LTT[\"retry_s\"]")
    def retry6(mm):
        wire_setup(plan=[("none", "r"), ("none", "r"), ("none", "r"), ("none", "r"), ("fill", None)])
        WIRE["book"] = {"bid": 0.30, "ask": 0.33}
        mm("w1", NOW); c1 = len(WIRE["sells"].calls); mm("w1", NOW + 7)
        return len(WIRE["sells"].calls) > c1
    ok("G mutant: the 6 s stop retry is replaced by 30 s is caught", m is not None and retry6(E.ltt_manage_held) and not retry6(m))
    m = mutated("ltt_exit_ladder", "if bid_c > float(entry_c) - LTT[\"stop_c\"]:", "if False:")
    def climb(mm):
        wire_setup(plan=[("none", "no"), ("fill", None)])
        E.book_depth = lambda tk, max_age=5: {"bid": 0.60, "ask": 0.62}
        sold, err, pr, av, info = mm("T", 10, 44, 50, 60.0, 0)
        return len(WIRE["sells"].calls)
    ok("G mutant: the ladder does not re-check the bid is caught", m is not None and climb(E.ltt_exit_ladder) == 1 and climb(m) == 2)
    m = mutated("ltt_manage_held", 'stopped = spring and str(tr.get("exit_why") or "").startswith("stop")', 'stopped = bool(mem) and str(tr.get("exit_why") or "").startswith("stop")')

    def fastretry(mm):
        wire_setup(plan=[("none", "no"), ("fill", None)])
        WIRE["book"] = {"bid": 0.30, "ask": 0.33}
        mm("w1", NOW)
        WIRE["book"] = {"bid": 0.60, "ask": 0.62}
        mm("w1", NOW + 6.5)
        WIRE["book"] = {"bid": 0.30, "ask": 0.33}
        mm("w1", NOW + 10)
        return len(WIRE["sells"].calls) == 2
    ok("G mutant: the fast retry only while the stop memory lives is caught", m is not None and fastretry(E.ltt_manage_held) and not fastretry(m))
    m = mutated("ltt_manage_held", '        mem["reads"] = 0 ', '        pass ')

    def unread_reset(mm):
        wire_setup()
        return drive(mm, [(48, 50), None, (48, 50)], step=4.0)
    ok("G mutant: an unreadable read does not reset the confirmations is caught", m is not None and unread_reset(E.ltt_manage_held) is None and unread_reset(m) is not None)
    m = mutated("ltt_manage_held", 'exit_c=info.get("bid_c") or bid_c', 'exit_c=bid_c')

    def two_step(mm):
        wire_setup(plan=[("none", "no"), ("fill", None)])
        k = {"n": 0}

        def bdx(tk, max_age=5):
            k["n"] += 1
            return {"bid": 0.44, "ask": 0.48} if k["n"] <= 2 else {"bid": 0.46, "ask": 0.48}
        E.book_depth = bdx
        mm("w1", NOW); mm("w1", NOW + 4)
        return wtrade().get("exit_c")
    ok("G mutant: exit_c is the first bid, not the ladder's fresh one is caught", m is not None and two_step(E.ltt_manage_held) == 46 and two_step(m) == 44)
    m = mutated("ltt_exit_ladder", 'if (b.get("bid") or 0) > 0 and b.get("ask") is not None and b["ask"] < 1:', 'if (b.get("bid") or 0) > 0:')

    def onesided(mm):
        wire_setup(plan=[("none", "no"), ("fill", None)])
        E.book_depth = lambda tk, max_age=5: {"bid": 0.60, "ask": None}
        sold, err, pr, av, info = mm("T", 10, 44, 48, 66.0, 0)
        return len(WIRE["sells"].calls), info["recovered"]
    ok("G mutant: the ladder trusts a one-sided fresh book is caught", m is not None and onesided(E.ltt_exit_ladder) == (2, False) and onesided(m) == (1, True))
    # regret recorded twice
    m = mutated("ltt_regret_pass", 'and t.get("held_result") is None', "")
    real = (E.ltt_load, E.ltt_mut, E._market_results, E.log_decision)
    try:
        st = {"trades": {"a": dict(id="a", ticker="KXA", league="nhl", strategy=STRAT, state="closed", exit_why="stop", exit_at=NOW - 3600, pl=-1.5, stake=3.0, stake0=3.0, n0=5, filled=5)},
              "tally": {}}
        E.ltt_load = lambda: json.loads(json.dumps(st))
        E.ltt_mut = lambda f: f(st)
        E._market_results = lambda tks: {"KXA": "no"}
        E.log_decision = lambda rec: None
        r1 = m(NOW, force=True) if m else None
        r2 = m(NOW, force=True) if m else None
        st["trades"]["a"].pop("held_result"); st["trades"]["a"].pop("stop_saved_c", None); st["tally"].clear()
        E.ltt_regret_pass(NOW, force=True)
        r3 = E.ltt_regret_pass(NOW, force=True)
        ok("G mutant: regret recorded twice is caught", m is not None and r1 == 1 and r2 == 1 and r3 == 0)
    finally:
        E.ltt_load, E.ltt_mut, E._market_results, E.log_decision = real


def J():
    fn = E.ltt_manage_held
    # the switch: default on, tri-state, registered in all six places
    settings(); E.LV_FLAGS.clear(); E.CFG.pop("ltt_maxhold_off", None)
    ok("J default is the cap ON", E.DEFAULTS.get("ltt_maxhold_off") is False and E.ltt_maxhold_on() is True)
    for body, want, name in (({"ltt_maxhold_off": True}, False, "True = off"), ({"ltt_maxhold_off": "garbage"}, False, "junk = off"), ({"ltt_maxhold_off": "false"}, True, "'false' = on"),
                             ("{not json", False, "unreadable = off")):
        settings(body); E.LV_FLAGS.clear()
        ok("J switch " + name, E.ltt_maxhold_on() is want)
    settings()
    ok("J in SHARED_KEYS and WATCHER_SYNCED", "ltt_maxhold_off" in E.SHARED_KEYS and "ltt_maxhold_off" in E.WATCHER_SYNCED)
    ok("J engine switch() row", 'switch("ltt_maxhold_off"' in ENG)
    W = open("wtest/combo_watcher.py", encoding="utf-8").read()
    ok("J in the watcher lists (SYNCED and SET_KEYS)", W.count('"ltt_maxhold_off"') >= 2)
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    m = re.search(r"tgl\('ltt_maxhold_off'.*", js)
    ok("J settings row exists, plain words, no dollar sign", m is not None and "$" not in m.group(0))
    ok("J the backup copy never runs it", "not ROLE_BACKUP" in func_src("ltt_maxhold_on"))
    ok("J the cap is 3x the stop wait", E.LTT["stop_max_s"] == 3 * E.LTT["stop_wait_s"])
    # the pure accounting
    u = {}
    E.ltt_under_add(u, True, 100.0); E.ltt_under_add(u, True, 105.0)
    ok("J two looks under bill 5 s", u["acc"] == 5.0)
    E.ltt_under_add(u, False, 110.0)
    ok("J the gap after an under look is billed even when the next look is over", u["acc"] == 10.0 and u["last"] is None)
    E.ltt_under_add(u, False, 115.0)
    ok("J an over look after an over look bills nothing", u["acc"] == 10.0)
    E.ltt_under_add(u, True, 120.0); E.ltt_under_add(u, None, 130.0); E.ltt_under_add(u, True, 135.0)
    ok("J an unreadable look changes nothing and the open gap is billed at the next readable look", u["acc"] == 10.0 + 15.0, u)
    E.ltt_under_add(u, True, 1000.0)
    ok("J one gap is capped", u["acc"] == 25.0 + E.LTT["stop_step_cap_s"], u)
    # end to end: a bid that flaps over the line forever (every bounce clears the stop memory, so the old 20 s clock never runs out)
    LOW, HIGH = (48, 56), (60, 62)             # the stop line is 66 - 15 = 51; LOW is wide so the confirmation never fires
    flap = [LOW, HIGH] * 40
    wire_setup()
    got = drive(fn, flap)
    ok("J a flapping bid sells once it has spent 60 s in total under the line", got is not None and 55 <= got <= 130, got)
    ok("J ...as a stop, the reason names the total", str(wtrade().get("exit_why", "")).startswith("stop (under the line for 60 s") and wtrade()["state"] == "closed", wtrade().get("exit_why"))
    ok("J ...and the position's account is dropped on close", "w1" not in E.LTT_ST["under"])
    wire_setup()
    got = drive(fn, [HIGH] * 40)
    ok("J a bid that never goes under the line is never capped", got is None)
    wire_setup()
    got = drive(fn, [LOW, HIGH, HIGH, HIGH, HIGH, HIGH] * 10)
    ok("J a brief dip every 30 s (5 s of 30) is never sold in 300 s of looks, and each dip billed exactly 5 s (10 dips = 50 s, under the 60 s cap)", got is None and E.LTT_ST["under"]["w1"]["acc"] == 50.0, (got, E.LTT_ST["under"].get("w1")))
    # unreadable looks neither reset nor bill
    wire_setup()
    got = drive(fn, [LOW, HIGH, None, None, LOW, HIGH] * 6)
    ok("J unreadable looks do not erase the total", got is not None, got)
    # a restart (memory gone) falls back to the 20 s rule: the next stop read starts fresh and a steady wide quote still sells at 20 s
    wire_setup()
    drive(fn, [LOW, HIGH] * 5)
    E.LTT_ST["under"].clear(); E.LTT_ST["stops"].clear()
    ok("J after a restart the total starts again", E.ltt_under_add(E.LTT_ST["under"].setdefault("w1", {}), True, NOW + 100) == 0.0)
    wire_setup()
    got = drive(fn, [LOW] * 10)
    ok("J a steady wide quote still sells at the 20 s rule, before the cap", got is not None and 20 <= got <= 25, got)
    wire_setup()
    got = drive(fn, [(30, 33)])
    ok("J the deep stop still sells at once", got == 0.0)
    # switch off = the old behaviour: the flapping bid is never sold
    wire_setup()
    settings({"ltt_maxhold_off": True}); E.LV_FLAGS.clear()
    got = drive(fn, flap)
    ok("J switch off: the flapping bid is not capped (the old rule)", got is None and not E.LTT_ST["under"].get("w1"), got)
    settings(); E.LV_FLAGS.clear()
    # spring off: no cap either (the old plain stop has no memory at all)
    wire_setup()
    settings({"ltt_spring_off": True}); E.LV_FLAGS.clear()
    drive(fn, [HIGH, HIGH])
    ok("J spring off: no total is kept", not E.LTT_ST["under"].get("w1"))
    settings(); E.LV_FLAGS.clear()

    # mutants
    def flapper(m, body=None):
        wire_setup()
        if body is not None:
            settings(body); E.LV_FLAGS.clear()
        return drive(m, flap)
    ok("J baseline: the real function sells the flapper", flapper(E.ltt_manage_held) is not None)
    for label, old, new in (("the cap never fires", ">= LTT[\"stop_max_s\"] and under:", ">= 10 ** 9 and under:"),
                            ("the cap is skipped when the switch is off check removed (always off)", "if spring and ltt_maxhold_on():", "if False:"),
                            ("the capped result is not applied", "        if capped:\n            go, why =", "        if False:\n            go, why =")):
        m = mutated("ltt_manage_held", old, new)
        ok("J mutant: " + label + " is caught", m is not None and flapper(m) is None)
    m = mutated("ltt_manage_held", "if spring and ltt_maxhold_on():", "if spring:")
    ok("J mutant: the switch is ignored is caught", m is not None and flapper(m, {"ltt_maxhold_off": True}) is not None)
    ok("J ...while the real function does not sell the flapper with the switch off", flapper(E.ltt_manage_held, {"ltt_maxhold_off": True}) is None)
    settings(); E.LV_FLAGS.clear()
    for label, old, new in (("a bounce wipes the total", 'u["last"] = now if under else None', 'u["last"] = now if under else None\n        if not under:\n            u["acc"] = 0.0'),
                            ("the open gap is not billed on an over look", 'if u.get("last") is not None:', 'if under and u.get("last") is not None:'),
                            ("no cap on one gap", "min(now - float(u[\"last\"]), LTT[\"stop_step_cap_s\"])", "(now - float(u[\"last\"]))"),
                            ("an unreadable look closes the gap", "if under is None:\n            return", "if under is None:\n            u[\"last\"] = None\n            return")):
        m = mutated("ltt_under_add", old, new)
        def probe(f):
            a = {}
            f(a, True, 100.0); f(a, False, 105.0); f(a, True, 110.0); f(a, None, 115.0); f(a, True, 120.0); f(a, True, 1000.0)
            return round(a["acc"], 1)
        ok("J mutant: " + label + " is caught", m is not None and probe(E.ltt_under_add) == 5.0 + 10.0 + E.LTT["stop_step_cap_s"] and probe(m) != probe(E.ltt_under_add))
    m = mutated("ltt_manage_held", 'LTT_ST["under"].pop(tid, None)\n        return', 'return')
    def closed_left(f):
        wire_setup()
        E.LTT_ST["under"]["w1"] = {"acc": 12.0, "last": NOW}
        E.ltt_set("w1", state="closed")
        f("w1", NOW + 5)
        return "w1" in E.LTT_ST["under"]
    ok("J mutant: the account is kept for a position that is no longer held is caught", m is not None and closed_left(E.ltt_manage_held) is False and closed_left(m) is True)
    # ltt_prune drops the account of a trade closed by reconcile / check / settle (never seen by ltt_manage_held again); memory only
    wire_setup()
    E.LTT_ST["under"].update({"w1": {"acc": 7.0, "last": NOW}, "ghost": {"acc": 3.0, "last": None}})
    E.ltt_prune(NOW)
    ok("J prune keeps the account of a held trade and drops one with no trade", "w1" in E.LTT_ST["under"] and "ghost" not in E.LTT_ST["under"], E.LTT_ST["under"])
    E.ltt_set("w1", state="closed")
    E.ltt_prune(NOW)
    ok("J prune drops the account once the trade is closed outside ltt_manage_held", "w1" not in E.LTT_ST["under"] and wtrade()["state"] == "closed", E.LTT_ST["under"])
    m = mutated("ltt_prune", 'for tid in [k for k in LTT_ST["under"] if (d["trades"].get(k) or {}).get("state") != "held"]:', 'for tid in []:')
    def prune_left(f):
        wire_setup()
        E.LTT_ST["under"]["w1"] = {"acc": 7.0, "last": NOW}
        E.ltt_set("w1", state="closed")
        f(NOW)
        return "w1" in E.LTT_ST["under"]
    ok("J mutant: prune leaves the closed trade's account is caught", m is not None and prune_left(E.ltt_prune) is False and prune_left(m) is True)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F_), ("H", H), ("J", J), ("I", I_), ("G", G)):
    section(nm, fn)
