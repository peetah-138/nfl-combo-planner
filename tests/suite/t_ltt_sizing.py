# CHECK: group=engine
# Evidence-scaled sizing for live entries (LTT) and resting take-profit sells (RTS) (MONEY): the scale, the limits it sets, the kill switch, the lock timeout.
#  A  the kill switch `ltt_sizing_off`: default, tri-state, unreadable = the old fixed shares, registered everywhere the other kill switches are
#  B  the scale (`sz_scale`): day-one size, monotone, continuous at 0.5, never zero, shrinks on bad evidence, junk safe
#  C  the live-entry scale and share (`ltt_scale`, `ltt_slice`): live trades outweigh the shadow, a negative live average halves, never a zero-lock
#  D  the limits and stake (`ltt_limits`, `ltt_stake`): grow with the scale, old constants when the scale is None, never under the smallest bet
#  E  the resting-sell limits (`rts_limits`): day-one small, killed / unreadable = old constants, never zero
#  F  `file_lock` gives up after its timeout instead of waiting forever; the state writes take their own cross-process lock
#  G  mutants (each must be caught)
import os, re, json, time, tempfile, traceback, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
SZ0 = dict(E.SZ)
REAL_EV = E.rts_evidence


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


def A():
    settings()
    E.CFG.pop("ltt_sizing_off", None)
    ok("A default is sizing ON (switch False)", E.DEFAULTS.get("ltt_sizing_off") is False and E.sz_on() is True)
    settings({"ltt_sizing_off": True}); ok("A switch True = off", E.sz_on() is False and E.kill_allows("ltt_sizing_off") is False)
    settings({"ltt_sizing_off": "true"}); ok("A switch 'true' = off", E.sz_on() is False)
    settings({"ltt_sizing_off": "false"}); ok("A switch 'false' = on", E.sz_on() is True)
    settings({"ltt_sizing_off": "garbage"}); ok("A junk value = off (old shares)", E.sz_on() is False)
    settings("{not json"); ok("A unreadable settings = off (old shares)", E.sz_on() is False and E.kill_allows("ltt_sizing_off") is None)
    settings("[1,2]"); ok("A settings that is not an object = off", E.sz_on() is False)
    settings()
    ok("A in SHARED_KEYS", "ltt_sizing_off" in E.SHARED_KEYS)
    ok("A in the engine WATCHER_SYNCED", '"ltt_sizing_off"' in ENG.split("WATCHER_SYNCED", 1)[1][:4000] or '"ltt_sizing_off"' in ENG.split("WATCHER_SYNCED", 2)[2][:4000])
    W = open("wtest/combo_watcher.py", encoding="utf-8").read()
    ok("A in the watcher lists (SYNCED and the second list)", W.count('"ltt_sizing_off"') >= 2)
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    m = re.search(r"tgl\('ltt_sizing_off'.*", js)
    ok("A settings row exists, plain words, no dollar sign", m is not None and "$" not in m.group(0))
    ok("A the sizing reads the strict tri-state", "kill_allows(\"ltt_sizing_off\") is True" in func_src("sz_on"))


def B():
    f = E.SZ["floor"]; hm = E.SZ["hard_min"]
    ok("B day one (no trials) = the floor", abs(E.sz_scale(0, 0) - f) < 1e-9)
    ok("B day one is small but never zero", 0 < E.sz_scale(0, 0) < 0.5)
    ok("B junk = the floor", all(abs(E.sz_scale(a, b) - f) < 1e-9 for a, b in ((None, 3), (5, 3), (-1, 4), (float("nan"), 5), (1, -2), ("x", 1))))
    xs = [E.sz_scale(w, 40) for w in range(0, 41)]
    ok("B monotone in the win count", all(b >= a - 1e-12 for a, b in zip(xs, xs[1:])))
    ok("B never zero, never above 1", all(hm - 1e-12 <= x <= 1.0 for x in xs))
    ok("B all losses shrink under the day-one size but stay above zero", hm <= E.sz_scale(0, 40) < f and E.sz_scale(0, 40) > 0)
    ok("B 40 clean wins reach near 1", E.sz_scale(40, 40) > 0.85)
    ok("B continuous at 0.5 (20 of 40)", abs(E.sz_scale(20, 40) - f) < 1e-9 and abs(E.sz_scale(19.9, 40) - E.sz_scale(20.1, 40)) < 0.02)
    ok("B more trials at the same good rate = a bigger scale", E.sz_scale(6, 10) < E.sz_scale(24, 40))
    ok("B shrunk: a 3-for-3 start is not full size", E.sz_scale(3, 3) < 0.5)
    ok("B smooth: adding one win never jumps the scale by more than 0.1", all(abs(E.sz_scale(w + 1, 40) - E.sz_scale(w, 40)) < 0.1 for w in range(0, 40)))


def C():
    ev = lambda n=40, p=0.7, mean=6.0, games=10: {"n": n, "p": p, "mean_c": mean, "games": games, "refuted": False}
    ok("C no record = no scale", E.ltt_scale(None) is None and E.ltt_slice(None) == (0.0, None))
    ok("C junk record = no scale, never raises", E.ltt_scale({"n": "x"}) is None)
    good, bad = E.ltt_scale(ev(p=0.75))[0], E.ltt_scale(ev(p=0.3))[0]
    ok("C a good record scales higher than a bad one", good > bad > 0)
    ok("C a mean net under the margin shrinks it", E.ltt_scale(ev(mean=-1.0))[0] < E.ltt_scale(ev(mean=6.0))[0])
    ok("C a losing live tally halves it", E.ltt_scale(ev(), {"n": E.LTT["back_n"], "wins": 0, "net_c": -50.0})[1] >= 1
       and E.ltt_scale(ev(), {"n": E.LTT["back_n"], "wins": 0, "net_c": -50.0})[0] < E.ltt_scale(ev(), {"n": E.LTT["back_n"], "wins": 0, "net_c": 5.0})[0])
    ok("C halvings are capped at 3 and never reach zero", E.ltt_scale(ev(), {"n": 10 * E.LTT["back_n"], "wins": 0, "net_c": -999.0}) is not None
       and E.ltt_scale(ev(), {"n": 10 * E.LTT["back_n"], "wins": 0, "net_c": -999.0})[1] == 3 and E.ltt_scale(ev(), {"n": 10 * E.LTT["back_n"], "wins": 0, "net_c": -999.0})[0] >= E.SZ["hard_min"])
    ok("C live wins outweigh the shadow's", E.ltt_scale(ev(n=10, p=0.5), {"n": 10, "wins": 10, "net_c": 30.0})[0] > E.ltt_scale(ev(n=10, p=0.5))[0])
    fr, sc = E.ltt_slice(ev(n=25, p=0.6, mean=3.5))
    ok("C the share of nominations is small from day one but not zero", 0.05 <= fr <= 0.5 and sc > 0)
    ok("C a bad record still has a small share (never a zero-lock)", E.ltt_slice(ev(p=0.4, mean=3.5))[0] > 0)
    ok("C a mean net under the cost margin = no entry share (a hard cost floor, any sample size)", E.ltt_slice(ev(n=25, mean=E.LTT["margin_c"] - 0.01)) == (0.0, None)
       and E.ltt_slice(ev(n=60, mean=0.5)) == (0.0, None) and E.ltt_slice(ev(n=25, mean=-5.0)) == (0.0, None) and E.ltt_slice(ev(n=25, mean=E.LTT["margin_c"]))[0] > 0)
    ok("C the share grows with the scale", E.ltt_slice(ev(p=0.8))[0] > E.ltt_slice(ev(p=0.4))[0])
    ok("C thin evidence = no entry share (a hard evidence floor, not a small size)", E.ltt_slice(ev(n=E.LTT["min_n"] - 1)) == (0.0, None))
    ok("C refuted evidence = no entry share", E.ltt_slice(dict(ev(n=40, mean=-2.0), refuted=True)) == (0.0, None))
    ok("C too few games = no entry share", E.ltt_slice(ev(games=E.LTT["min_games"] - 1)) == (0.0, None))
    ok("C the share never reaches 1.0 without the strict gate", E.ltt_slice(ev(n=E.LTT["strict_n"], games=E.LTT["strict_games"], p=0.99, mean=99.0))[0] <= 0.5)


def D():
    sc = [0.05, 0.25, 0.5, 0.75, 1.0]
    L = [E.ltt_limits(s) for s in sc]
    for k in ("spend_pct", "open_pct", "pend", "market", "game"):
        ok("D %s grows (never shrinks) with the scale" % k, all(b[k] >= a[k] for a, b in zip(L, L[1:])) and L[-1][k] > L[0][k])
    ok("D every limit is at least 1 / above zero at the lowest scale", all(L[0][k] > 0 for k in L[0] if L[0][k] is not None) and L[0]["market"] >= 1 and L[0]["game"] >= 1 and L[0]["pend"] >= 1)
    ok("D the spend share never passes the hard cap", all(l["spend_pct"] <= E.LTT["spend_hard"] + 1e-12 for l in L))
    old = E.ltt_limits(None)
    ok("D scale None = the old constants and no pending cap", old == {"market": E.LTT["market_max"], "game": E.LTT["game_max"], "spend_pct": E.LTT["spend_pct"], "open_pct": E.LTT["open_pct"], "pend": None})
    cap = 200.0
    S = [E.ltt_stake(cap, s) for s in sc]
    ok("D the stake grows with the scale", all(b >= a for a, b in zip(S, S[1:])) and S[-1] > S[0])
    ok("D the stake is never under the smallest bet", all(x >= E.PANEL_OWN_MIN for x in S) and E.ltt_stake(1.0, 0.05) >= E.PANEL_OWN_MIN)
    ok("D the stake never passes the cap on stakes", all(x <= E.LTT["stake_max"] * max(1.0, E.SZ["stake_mult"]) + 1e-9 for x in S) and E.ltt_stake(1e9, 1.0) <= E.LTT["stake_max"] * E.SZ["stake_mult"] + 1e-9)
    ok("D scale None = the old 1% stake", E.ltt_stake(cap, None) == min(max(E.PANEL_OWN_MIN, round(E.LTT["stake_pct"] * cap, 2)), E.LTT["stake_max"]))
    ok("D a wild scale is clamped, never raises", E.ltt_stake(cap, 50.0) == E.ltt_stake(cap, 1.0) and E.ltt_stake(cap, -3.0) == E.ltt_stake(cap, 0.05))


def E_():
    E.SZ_ST["rts"] = (0.0, None); settings(); E.CFG.pop("ltt_sizing_off", None)
    E.RTS["max_live"], E.RTS["share"], E.RTS["size"] = 3, 0.05, 1
    old = {"max_live": 3, "share": 0.05, "size_max": 1, "scale": None}
    E.rts_evidence = lambda: (0.0, 0.0)
    r = E.rts_limits(1000.0)
    ok("E day one is small but not zero", 0 < r["share"] <= 0.5 and r["max_live"] >= 1 and r["size_max"] >= 1 and r["scale"] == E.SZ["floor"], r)
    ok("E day one is NO bigger than the old constants (3 waiting, 5% share, 1 contract)", r["max_live"] <= 3 and r["share"] <= 0.05 + 1e-9 and r["size_max"] <= 1, r)
    E.SZ_ST["rts"] = (0.0, None); E.rts_evidence = lambda: (30.0, 32.0)
    warm = E.rts_limits(1500.0); settings({"ltt_sizing_off": True})
    ok("E the kill switch beats a warm cache at once (no 60s wait)", warm["scale"] is not None and E.rts_limits(1501.0) == old); settings()
    E.SZ_ST["rts"] = (0.0, None); E.rts_evidence = lambda: (30.0, 32.0)
    g = E.rts_limits(2000.0)
    ok("E good evidence grows all three", g["max_live"] > r["max_live"] and g["share"] > r["share"] and g["size_max"] > r["size_max"])
    E.SZ_ST["rts"] = (0.0, None); E.rts_evidence = lambda: (0.0, 40.0)
    b = E.rts_limits(3000.0)
    ok("E bad evidence shrinks them but never to zero", b["share"] < r["share"] and b["max_live"] >= 1 and b["size_max"] >= 1 and b["share"] > 0)
    E.SZ_ST["rts"] = (0.0, None); E.rts_evidence = lambda: (30.0, 32.0)
    first = E.rts_limits(4000.0); E.rts_evidence = lambda: (0.0, 40.0)
    ok("E cached for the ttl", E.rts_limits(4000.0 + 5) == first)
    ok("E refreshed after the ttl", E.rts_limits(4000.0 + E.SZ["rts_ttl"] + 1) != first)
    E.rts_evidence = REAL_EV
    try:
        E.rts_tables(); E.store_x("delete from resting_sell_log")
        for coid, ev_, n_ in (("a", "fill", 1), ("a", "fill", 1), ("a", "fill", 1), ("a", "canceled", 0), ("b", "fill", 1), ("c", "canceled", 0), ("c", "canceled", 0)):
            E.rts_note(ev_, "T", coid, "o" + coid, n=n_, price=0.5)
        w_, n_ = E.rts_evidence()
        ok("E evidence counts DISTINCT orders: 3 partial fills + a cancel on one order = one win; 2 cancel rows on one order = one quiet expiry", (w_, n_) == (2.0, 3.0), (w_, n_))
        E.store_x("delete from resting_sell_log")
        # (#1194 follow-up) a canceled row with an empty or NULL coid has no fill to pair with: it is its own quiet expiry, never dropped
        E.store_x("insert into resting_sell_log(ts, ticker, event, coid, order_id, n, price, note) values(1,'T','canceled',NULL,'o1',0,0.5,'')")
        E.store_x("insert into resting_sell_log(ts, ticker, event, coid, order_id, n, price, note) values(2,'T','canceled','','o2',0,0.5,'')")
        E.store_x("insert into resting_sell_log(ts, ticker, event, coid, order_id, n, price, note) values(3,'T','fill','',  'o3',1,0.5,'')")
        E.rts_note("fill", "T", "f1", "of1", n=1, price=0.5); E.rts_note("canceled", "T", "f1", "of1", n=1, price=0.5)    # one paired cancel: not a loss
        E.rts_note("canceled", "T", "q1", "oq1", n=0, price=0.5)                                                       # a normal quiet expiry
        w_, n_ = E.rts_evidence()
        ok("E canceled rows with a NULL or empty coid count as quiet expiries (2 + 1 normal = 3 losses; 2 fills: win count 2); a paired cancel does not",
           (w_, n_) == (2.0, 5.0), (w_, n_))
        E.store_x("delete from resting_sell_log")
        for ev_, c_ in (("canceled", None), ("canceled", None)):
            E.store_x("insert into resting_sell_log(ts, ticker, event, coid, order_id, n, price, note) values(1,'T',?,?,'o',0,0.5,'')", (ev_, c_))
        ok("E ...and only NULL-coid cancels: both are counted (with no fill rows at all the old NOT IN subquery was empty, so this alone did not catch the old code)", E.rts_evidence() == (0.0, 2.0), E.rts_evidence())
        E.rts_note("fill", "T", "z", "oz", n=1, price=0.5)
        ok("E ...and with a fill row on another order too (the case that undercounted: NULL NOT IN (non-empty list) is never true, so the NULL-coid cancels were dropped): 1 win, 3 trials",
           E.rts_evidence() == (1.0, 3.0), E.rts_evidence())
        E.store_x("delete from resting_sell_log")
    except Exception:
        ok("E distinct-order evidence raised: " + traceback.format_exc().strip().splitlines()[-1], False)
    E.rts_evidence = lambda: (0.0, 0.0)
    E.SZ_ST["rts"] = (0.0, None); settings({"ltt_sizing_off": True})
    ok("E killed = the old constants", E.rts_limits(5000.0) == old)
    E.SZ_ST["rts"] = (0.0, None); settings("{bad")
    ok("E unreadable settings = the old constants", E.rts_limits(6000.0) == old)
    settings(); E.SZ_ST["rts"] = (0.0, None); E.rts_evidence = lambda: None
    ok("E unreadable log = the old constants", E.rts_limits(7000.0) == old)
    E.SZ_ST["rts"] = (0.0, None)
    def boom(): raise RuntimeError("x")
    E.rts_evidence = boom
    ok("E a crash inside = the old constants, never raises", E.rts_limits(8000.0) == old)


def F():
    p = os.path.join(tempfile.mkdtemp(), "x.json")
    with E.file_lock(p):
        t0 = time.monotonic(); got = None
        try:
            with E.file_lock(p, timeout=0.3):
                got = "entered"
        except E.FileLockTimeout:
            got = "timeout"
        dt = time.monotonic() - t0
    ok("F a held lock makes the second give up after its timeout", got == "timeout" and 0.25 <= dt < 5.0, got, dt)
    with E.file_lock(p, timeout=0.3):
        got = "free"
    ok("F released lock is free again", got == "free")
    ok("F FileLockTimeout is a TimeoutError", issubclass(E.FileLockTimeout, TimeoutError))
    # mark_unsure_key: a busy ledger lock must NOT leave the block in this process's memory only (a second process could not see it)
    old_led, old_wait = E.ORDER_LEDGER, E.FILE_LOCK_WAIT
    E.ORDER_LEDGER = os.path.join(tempfile.mkdtemp(), "led.json"); E.FILE_LOCK_WAIT = 0.3
    try:
        E._ORDER_SHARED.unsure.clear()
        with E.file_lock(E.ORDER_LEDGER, timeout=5.0):
            E.mark_unsure_key("k|busy", "test", coid="c1")
        on_disk = json.load(open(E.ORDER_LEDGER)) if os.path.exists(E.ORDER_LEDGER) else {}
        ok("F mark_unsure_key under a stuck ledger lock still writes the block to the file (a second process sees it)", "k|busy" in on_disk and on_disk["k|busy"].get("coid") == "c1", on_disk)
        E.mark_unsure_key("k|free", "test", coid="c2")
        on_disk = json.load(open(E.ORDER_LEDGER))
        ok("F ...and a normal write keeps earlier entries", "k|busy" in on_disk and "k|free" in on_disk)
        # (#1194 follow-up) the lock-free write is read back: another process rewriting the file in between can drop our entry, so it is put in again
        real_save, calls = E.save_json, []
        def clobber_once(path, data, strict=False):
            r = real_save(path, data, strict=strict)
            calls.append(1)
            if len(calls) == 1:                       # a neighbour process rewrites the file from its own older copy, without our entry
                real_save(path, {k: v for k, v in data.items() if k != "k|race"}, strict=True)
            return r
        E.save_json = clobber_once
        try:
            with E.file_lock(E.ORDER_LEDGER, timeout=5.0):
                E.mark_unsure_key("k|race", "test", coid="c3")
        finally:
            E.save_json = real_save
        on_disk = json.load(open(E.ORDER_LEDGER))
        ok("F a lock-free write that another process overwrote is written again (read back, then re-put), neighbours kept",
           "k|race" in on_disk and "k|busy" in on_disk and "k|free" in on_disk and len(calls) == 2, (sorted(on_disk), len(calls)))
        def clobber_always(path, data, strict=False):
            r = real_save(path, data, strict=strict)
            real_save(path, {k: v for k, v in data.items() if k != "k|lost"}, strict=True)
            return r
        E.save_json = clobber_always
        E._ORDER_SHARED.unsure.pop("k|lost", None)
        try:
            raised = False
            try:
                with E.file_lock(E.ORDER_LEDGER, timeout=5.0):
                    E.mark_unsure_key("k|lost", "test", coid="c4")
            except OSError:
                raised = True
        finally:
            E.save_json = real_save
        ok("F an entry that keeps being overwritten raises and stays in this process's memory (it still blocks a resend here)",
           raised and "k|lost" in E.ledger(), (raised, sorted(E.ledger())))
    except Exception:
        ok("F mark_unsure_key raised: " + traceback.format_exc().strip().splitlines()[-1], False)
    finally:
        E.ORDER_LEDGER, E.FILE_LOCK_WAIT = old_led, old_wait
        E._ORDER_SHARED.unsure.clear()
    ok("F the default wait is bounded", 0 < E.FILE_LOCK_WAIT <= 300)
    E.RTS["file"] = os.path.join(tempfile.mkdtemp(), "rts.json")
    with E.file_lock(E.rts_path() + ".state", timeout=0.3):
        pass
    held = E.file_lock(E.rts_path() + ".state", timeout=5.0); held.__enter__()
    import threading
    res = {}
    def other():
        t = time.monotonic()
        try:
            E.FILE_LOCK_WAIT, old = 0.3, E.FILE_LOCK_WAIT
            try:
                E.rts_mut(lambda d: None); res["r"] = "ran"
            finally:
                E.FILE_LOCK_WAIT = old
        except E.FileLockTimeout:
            res["r"] = "timeout"
        res["dt"] = time.monotonic() - t
    th = threading.Thread(target=other); th.start(); th.join(10)
    held.__exit__(None, None, None)
    ok("F rts_mut waits on the cross-process state lock (and gives up, never writes)", res.get("r") == "timeout")
    E.rts_mut(lambda d: d.update(zz=1))
    ok("F rts_mut works once the lock is free", E.rts_load().get("zz") == 1)
    ok("F placement lock and state lock are different files", E.rts_path() + ".state" != E.rts_path() and "file_lock(rts_path() + \".state\")" in func_src("rts_mut"))
    ok("F ltt_mut also takes its own file lock", "file_lock(ltt_path() + \".state\")" in func_src("ltt_mut"))
    ok("F a placement that cannot get the lock returns False (not entered)", "FileLockTimeout" in func_src("rts_place") and "FileLockTimeout" in ENG.split("class _RtsPlaceLock", 1)[1][:2500])


def G():
    def caught(name, m, fn):
        ok("mutant caught: " + name, m is not None and fn(m) is False)
    # kill switch ignored
    m = mutated("sz_on", 'return kill_allows("ltt_sizing_off") is True', "return True")
    def f(m):
        settings({"ltt_sizing_off": True}); r = m()
        settings(); return r is False
    caught("the kill switch is ignored", m, f)
    m = mutated("sz_on", 'return kill_allows("ltt_sizing_off") is True', 'return kill_allows("ltt_sizing_off") is not False')
    def f(m):
        settings("{bad"); r = m(); settings(); return r is False
    caught("unreadable settings count as sizing allowed", m, f)
    # zero-lock / binary
    m = mutated("sz_scale", "return max(SZ[\"hard_min\"], min(1.0, sc))", "return 0.0 if sc < SZ[\"floor\"] else min(1.0, sc)")
    caught("a bad record locks to zero", m, lambda m: m(0, 40) > 0)
    m = mutated("sz_scale", "sc = SZ[\"floor\"] * ps / 0.5", "sc = SZ[\"floor\"]")
    caught("bad evidence no longer shrinks", m, lambda m: m(0, 40) < m(20, 40))
    m = mutated("sz_scale", "min(1.0, k / SZ[\"n_full\"])", "1.0")
    caught("sample size ignored", m, lambda m: m(10, 10) < 0.5)
    # drop caps
    m = mutated("ltt_stake", "min(max(PANEL_OWN_MIN, round(base * m, 2)), LTT[\"stake_max\"] * max(1.0, m))", "max(PANEL_OWN_MIN, round(base * m, 2))")
    caught("the stake cap is dropped", m, lambda m: m(1e9, 1.0) <= E.LTT["stake_max"] * E.SZ["stake_mult"] + 1e-9)
    m = mutated("ltt_stake", "max(PANEL_OWN_MIN, round(base * m, 2))", "round(base * m, 2)")
    caught("the smallest-bet floor is dropped", m, lambda m: m(1.0, 0.05) >= E.PANEL_OWN_MIN)
    m = mutated("ltt_limits", "min(LTT[\"spend_hard\"], sz_lerp(SZ[\"spend_lo\"], SZ[\"spend_span\"], scale))", "sz_lerp(SZ[\"spend_lo\"], SZ[\"spend_span\"] * 10, scale)")
    caught("the hard spend cap is dropped", m, lambda m: m(1.0)["spend_pct"] <= E.LTT["spend_hard"] + 1e-12)
    m = mutated("ltt_limits", "\"pend\": SZ[\"pend_base\"] + int(round(SZ[\"pend_span\"] * scale))", "\"pend\": 10 ** 6")
    caught("the pending-count cap is dropped", m, lambda m: m(0.25)["pend"] < 100)
    m = mutated("ltt_limits", "\"pend\": SZ[\"pend_base\"] + int(round(SZ[\"pend_span\"] * scale))", "\"pend\": None")
    caught("evidence pacing replaced by nothing", m, lambda m: m(0.25)["pend"] is not None)
    m = mutated("ltt_slice", "return min(0.5, sz_lerp(SZ[\"slice_lo\"], SZ[\"slice_span\"], scale)), scale", "return 1.0, scale")
    caught("the share of nominations is not capped", m, lambda m: m({"n": 25, "p": 0.6, "mean_c": 3.5, "games": 5, "refuted": False})[0] <= 0.5)
    m = mutated("rts_limits", "if not on:", "if False:")
    def f(m):
        E.SZ_ST["rts"] = (0.0, None); settings({"ltt_sizing_off": True}); E.rts_evidence = lambda: (30.0, 32.0)
        old = E.rts_limits; E.rts_limits = m
        try:
            r = m(9000.0)
        finally:
            E.rts_limits = old; settings()
        return r["scale"] is None
    caught("the resting-sell limits ignore the kill switch", m, f)
    m = mutated("rts_limits", "sc = sz_scale(*ev)", "sc = 1.0")
    def f(m):
        E.SZ_ST["rts"] = (0.0, None); settings(); E.rts_evidence = lambda: (0.0, 40.0)
        r = m(9100.0); return r["share"] < 0.1
    caught("the resting-sell limits ignore bad evidence", m, f)
    # drop floors / lock
    m = mutated("ltt_slice", "if not ev or ev[\"refuted\"] or ev[\"n\"] < LTT[\"min_n\"] or ev[\"games\"] < LTT[\"min_games\"]", "if not ev")
    caught("thin / refuted evidence are no longer a floor", m, lambda m: m({"n": 5, "p": 0.9, "mean_c": 9.0, "games": 1, "refuted": False}) == (0.0, None))
    m = mutated("ltt_slice", " or ev[\"mean_c\"] < LTT[\"margin_c\"]:", ":")
    caught("the cost margin is no longer a floor", m, lambda m: m({"n": 25, "p": 0.6, "mean_c": 0.5, "games": 5, "refuted": False}) == (0.0, None))
    # the true floors themselves are proved by BEHAVIOUR with sizing ON in t_live_entry_trade.py (6b + the sizing-on MUTS loop) and t_resting_sells.py
    ok("mutant caught: rts_mut without the file lock (F proves it waits)", "file_lock(rts_path() + \".state\")" in func_src("rts_mut"))


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G)):
    section(nm, fn)
print("DONE")
