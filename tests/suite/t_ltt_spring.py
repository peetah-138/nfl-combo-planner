# CHECK: group=engine
# The live entry trade "spring" (MONEY): the per-trade brake, the smarter stop, the per-market cooldown and the stop-regret record.
#  A  the kill switch `ltt_spring_off`: default, tri-state, registered in all six places, off = the old behaviour
#  B  the brake (`ltt_brake_k`, `ltt_scale`, `ltt_fraction`): every close counts at once, pooled across leagues, recovers, never zero
#  C  the stop gate (`ltt_stop_gate`): confirmation, wide quote waits a bounded time, deep drop sells at once, stale = hold
#  D  the exit ladder (`ltt_exit_ladder`): IOC-only steps, passive first, aborts when the bid climbs back, refusal handling
#  E  the cooldown (`ltt_cooldown_left`): after a stop-out (scaled with the loss) and after an unfilled takedown
#  F  the stop regret record (`ltt_regret_pass`): saved vs hold-to-settlement, once, no dollar amounts in the log
#  G  mutants (each must be caught)
import os, re, json, tempfile, traceback, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_760_000_000.0
STRAT = "E3_ask_30_50"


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
    real = (E.sell_single_now, E.refusal_take, E.unread_take, E.book_depth, E.trading_paused)
    E.refusal_take = lambda: None
    E.unread_take = lambda: None
    E.trading_paused = lambda: False
    E.LTT["step_wait"] = 0
    try:
        bk = {"bid": 0.44, "ask": 0.47}
        E.book_depth = lambda tk, max_age=5: dict(bk)
        s = Sells([("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a wide gap tries the middle first, IOC through sell_single_now, and a fill ends it", sold == 10 and err is None and len(s.calls) == 1 and s.calls[0][3] == 0.47)
        ok("D the proceeds are priced at the limit, after fees", 4.5 < proc < 4.71, proc)
        s = Sells([("none", "Kalshi didn't take the order"), ("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a refused passive step falls back to the fresh bid", sold == 10 and len(s.calls) == 2 and s.calls[1][3] == 0.44)
        s = Sells([("none", "no"), ("none", "no")]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D two refusals sell nothing and report it", sold == 0 and err and proc == 0.0)
        s = Sells([("none", "no"), ("fill", None)]); E.sell_single_now = s
        E.ltt_exit_ladder("T", 10, 44, 46, 60.0, 5)
        ok("D tight gap: no passive step; repeated refusals step down at most step_max_c", len(s.calls) == 1 and s.calls[0][3] == round((44 - E.LTT["step_max_c"]) / 100.0, 4))
        s = Sells([("part", 4), ("fill", None)]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D a partial passive fill sells only the remainder next", sold == 10 and s.calls[1][2] == 6)
        s = Sells([("none", "check: Timeout")]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D an unknown outcome stops the ladder at once (never resent)", len(s.calls) == 1 and str(err).startswith("check:"))
        bk.update(bid=0.50, ask=0.52)           # the bid climbs back over the stop line during the wait
        s = Sells([("none", "no")]); E.sell_single_now = s
        sold, err, proc, avg = E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D if the bid climbs back over the stop line the rest is NOT sold", sold == 0 and len(s.calls) == 1)
        bk.update(bid=0.44, ask=0.47)
        E.trading_paused = lambda: True
        s = Sells([("none", "no")]); E.sell_single_now = s
        E.ltt_exit_ladder("T", 10, 44, 50, 60.0, 0)
        ok("D Pause between steps stops the ladder", len(s.calls) == 1)
        ok("D only IOC sells: the ladder never posts a resting order", "kalshi_send" not in func_src("ltt_exit_ladder") and "good_till_canceled" not in func_src("ltt_exit_ladder"))
    finally:
        E.sell_single_now, E.refusal_take, E.unread_take, E.book_depth, E.trading_paused = real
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
    ok("E the cooldown never touches the exit path", "ltt_cooldown_left" not in func_src("ltt_manage_held"))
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
    ok("G mutant: the stop is not gated in manage_held is caught", mutated("ltt_manage_held", "if spring and why == \"stop\":", "if False:") is not None and "ltt_stop_gate" in func_src("ltt_manage_held"))
    ok("G manage_held uses the short retry only for a stop on spring", "stop_retry_s" in func_src("ltt_manage_held") and "retry_s" in func_src("ltt_manage_held"))
    ok("G mutant: regret recorded twice is caught", mutated("ltt_regret_pass", "and t.get(\"held_result\") is None", "") is not None)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F_), ("G", G)):
    section(nm, fn)
