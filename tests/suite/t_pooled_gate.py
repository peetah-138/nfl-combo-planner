# CHECK: group=engine
# The pooled hierarchical gate (MONEY-GATE; issue 1179): ONE shared rule replaces the per-league fixed evidence minimums for how much of a league's
# positions an action may touch. Each league's estimate is shrunk toward the all-leagues estimate by n/(n+k); the live share grows smoothly with the
# pooled chance the edge is positive, from a small day-one share, with a floor on bad evidence, never a binary on/off.
#  A  the kill switch `pooled_gate_off`: default, tri-state, unreadable = old behaviour, registered everywhere the other kill switches are
#  B  the helpers: weight, shrink, need (pure)
#  C  the share: day-one, smooth growth, pool borrowing, floor, cap, junk = 0
#  D  the wiring: share read (kill switch read at use time), double-down gate, refresh, cut-off level, knob minimum, board words
#  E  what is deliberately NOT pooled (loss-guard loosening, the hedge's 10 fills, the strict 100% rung)
#  F  mutants (each must be caught)
import os, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
K = "pooled_gate_off"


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


def sec_a():
    ok("A1 the kill switch defaults to False (it follows its evidence)", E.CFG.get(K) is False and E.DEFAULTS.get(K) is False)
    for body, want in (({}, True), ({K: False}, True), ({K: "false"}, True), ({K: True}, False), ({K: "yes"}, False), ({K: None}, False), ({K: 2}, False)):
        settings(body)
        ok("A2 shared file %s reads %s" % (str(body), "on" if want else "off"), E.pooled_on() is want, E.pooled_on())
    for body in ("{not json", "[1]", "null", '"x"'):
        settings(body)
        ok("A3 unreadable settings %r: the old behaviour" % body, E.pooled_on() is False)
    settings(None)
    wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    ok("A4 shared, watcher-synced (both lists), on the settings page and the phone screen",
       K in E.SHARED_KEYS and E.WATCHER_SYNCED.count(K) == 1 and wsrc.count('"%s"' % K) >= 2 and "tgl('%s'" % K in js and 'switch("%s"' % K in ENG)


def sec_b():
    ok("B1 weight is n/(n+k)", abs(E.pooled_weight(30) - 0.5) < 1e-9 and E.pooled_weight(0) == 0.0 and abs(E.pooled_weight(10, 30) - 0.25) < 1e-9)
    ok("B2 weight junk reads as all pool", E.pooled_weight(None) == 0.0 and E.pooled_weight("x") == 0.0 and E.pooled_weight(-5) == 0.0)
    ok("B3 a league with no results is the pool", abs(E.pooled_shrink(0.9, 0, 0.6) - 0.6) < 1e-9)
    ok("B4 a league with many results is nearly its own", E.pooled_shrink(0.9, 3000, 0.6) > 0.89)
    ok("B5 halfway at n=k", abs(E.pooled_shrink(0.9, 30, 0.5) - 0.7) < 1e-9)
    ok("B6 no pool shrinks toward one half", abs(E.pooled_shrink(0.9, 30, None) - 0.7) < 1e-9)
    ok("B7 no own value is the pool, nothing at all is None", E.pooled_shrink(None, 5, 0.7) == 0.7 and E.pooled_shrink(None, 5, None) is None)
    ok("B8 need never over the old minimum, never under the own floor", E.pooled_need(30, 0) == 30 and E.pooled_need(30, 100000) == E.POOLG["min_own"] and E.pooled_need(20, 5) <= 20)
    ok("B9 need falls as the pool grows", E.pooled_need(30, 30) > E.pooled_need(30, 300) >= E.pooled_need(30, 3000))
    ok("B10 need junk is the old minimum", E.pooled_need(30, None) == 30)


def sec_c():
    f = E.pooled_share_calc
    day1 = f(None, 0, None, 0)[0]
    ok("C1 day one with nothing known is the small nonzero start", 0.05 <= day1 <= 0.15, day1)
    ok("C2 day one: an unknown league borrows a good pool", f(None, 0, 0.9, 200)[0] > day1)
    ok("C3 a thin league with a good pool beats a thin league with a poor pool", f(0.5, 3, 0.9, 200)[0] > f(0.5, 3, 0.3, 200)[0])
    prev, steps = 0.0, []
    for i in range(0, 21):
        pp = i / 20.0
        v = f(pp, 40, pp, 40)[0]
        steps.append(v - prev if i else 0.0)
        ok_mono = v >= prev - 1e-12
        prev = v
        if not ok_mono:
            ok("C4 share never falls as the chance rises", False, (pp, v))
    ok("C4 share never falls as the chance rises (grid)", True)
    ok("C5 smooth: no jump over 6 points between neighbouring chances", max(steps) < 0.06, max(steps))
    ok("C6 refuted evidence (chance under 0.2) gets 0, never more than the old rule", f(0.0, 500, 0.0, 500)[0] == 0.0 and f(0.1, 500, 0.1, 500)[0] == 0.0)
    ok("C6b middling-bad evidence still gets the small floor, not zero", abs(f(0.3, 500, 0.3, 500)[0] - E.POOLG["floor"]) < 1e-9)
    ok("C6c a double down (floor only when the chance is at least a half) has no floor on a bad chance", f(0.3, 500, 0.3, 500, floor_from=0.5)[0] < E.POOLG["floor"])
    ok("C7 great evidence reaches the cap, never over", abs(f(1.0, 500, 1.0, 500)[0] - E.POOLG["cap"]) < 1e-9)
    ok("C8 worse real fills back the share down", f(0.9, 100, 0.9, 100, 0.1, 100)[0] < f(0.9, 100, 0.9, 100)[0])
    ok("C8b a back-down may go under the floor, and under 2% reads as 0", f(0.5, 5, 0.5, 5, 0.0, 120)[0] < E.POOLG["floor"] and f(0.3, 500, 0.3, 500, 0.0, 120)[0] == 0.0)
    ok("C9 an impossible chance reads as 0 (fail closed)", f(5.0, 3, 5.0, 3)[0] == 0.0)
    ok("C10 a big league with bad own record is under a thin league borrowing a good pool", f(0.1, 400, 0.9, 400)[0] < f(0.5, 2, 0.9, 400)[0])


def sec_c2():
    """Borrowing never loosens: a league whose OWN record is against the action is never lifted past what that record alone would give."""
    f = E.pooled_share_calc
    ok("C11 own p=0.3 n=5 against a strong pool 0.9 is not over the old share (10%)", f(0.3, 5, 0.9, 400)[0] <= 0.10 + 1e-9, f(0.3, 5, 0.9, 400))
    ok("C12 own p=0.1 n=29 against a strong pool is not over the old share (10%)", f(0.1, 29, 0.9, 400)[0] <= 0.10 + 1e-9, f(0.1, 29, 0.9, 400))
    bad = []
    for po in (0.05, 0.15, 0.25, 0.35, 0.45):
        for n in (1, 3, 10, 29, 80):
            for pp in (0.6, 0.9):
                new, old = f(po, n, pp, 500)[0], E.chooser_grad_calc(po, n, None, 0, None, 0)[0]
                if new > old + 1e-9:
                    bad.append((po, n, pp, new, old))
    ok("C13 over a grid, an own-against league never gets more than the old rule", not bad, bad[:3])
    ok("C14 a league whose own record is for the action still borrows a strong pool", f(0.7, 5, 0.9, 400)[0] > f(0.7, 5, 0.5, 400)[0])
    m = mutated("pooled_share_calc", 'min(int(_chn(n_pool) or 0), POOLG["borrow"])', "int(_chn(n_pool) or 0)")
    ok("C15 mutant: the borrow limit removed is caught (a thin league would take the whole pool's weight)", m is not None and m(0.7, 5, 0.9, 1000)[0] > f(0.7, 5, 0.9, 1000)[0], (m(0.7, 5, 0.9, 1000) if m else None, f(0.7, 5, 0.9, 1000)))
    m = mutated("pooled_share_calc", "if po is not None and n > 0 and po < 0.5:", "if False:")
    ok("C16 mutant: the own-against cap removed is caught", m is not None and m(0.3, 5, 0.9, 400)[0] > f(0.3, 5, 0.9, 400)[0])


def fr_setup(frac_old, frac_new, dd_new):
    E.CH_GRAD.update(at=NOW, fr={"SELL": {"nfl": {"frac": frac_old}}, "CUT": {}, "HEDGE": {}},
                     frp={"SELL": {"nfl": {"frac": frac_new}}, "CUT": {}, "HEDGE": {}, "DOUBLE_DOWN": {"nfl": {"frac": dd_new}}})


def sec_d():
    real = (E.chooser_graduated_on, E.chooser_live_gate)
    E.chooser_graduated_on = lambda: True
    E.chooser_live_gate = lambda lg, now=None, action="SELL": (False, "no")
    try:
        fr_setup(0.10, 0.30, 0.40)
        settings({})
        ok("D1 pooled on: the sell share is the pooled one", abs(E.chooser_live_fraction("nfl", "SELL", NOW) - 0.30) < 1e-9)
        ok("D2 pooled on: the double-down share exists", abs(E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) - 0.40) < 1e-9)
        settings({K: True})
        ok("D3 killed: the sell share is the old one at once", abs(E.chooser_live_fraction("nfl", "SELL", NOW) - 0.10) < 1e-9)
        ok("D4 killed: no double-down share", E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) == 0.0)
        settings("{bad")
        ok("D5 unreadable settings: old share, no double-down share", abs(E.chooser_live_fraction("nfl", "SELL", NOW) - 0.10) < 1e-9 and E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) == 0.0)
        settings({})
        E.CH_GRAD["at"] = NOW - E.GRAD["ttl"] - 5
        ok("D6 a stale read is 0 (fail closed)", E.chooser_live_fraction("nfl", "SELL", NOW) == 0.0 and E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) == 0.0)
        E.CH_GRAD["at"] = NOW
        ts = ["KX-IN-%d" % i for i in range(60)]
        inn = [t for t in ts if E.chooser_grad_bucket(t) < 0.40]
        out = [t for t in ts if E.chooser_grad_bucket(t) >= 0.40]
        ok("D7 the test has combos on both sides of the share", len(inn) > 3 and len(out) > 3)
        ok("D8 double down: a combo inside the share passes, outside does not", all(E.dd_gate_ok(t, "nfl", NOW) for t in inn) and not any(E.dd_gate_ok(t, "nfl", NOW) for t in out))
        settings({K: True})
        ok("D9 double down killed: nobody passes on the share", not any(E.dd_gate_ok(t, "nfl", NOW) for t in inn))
        settings({})
        E.chooser_live_gate = lambda lg, now=None, action="SELL": (True, "ok")
        ok("D10 the strict gate still passes everyone (the 100% rung)", all(E.dd_gate_ok(t, "nfl", NOW) for t in out) and E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) == 1.0)
        E.chooser_live_gate = lambda lg, now=None, action="SELL": (False, "no")
        ok("D12 dd_gate_src names the rung: explore inside the share, nothing outside", all(E.dd_gate_src(t, "nfl", NOW) == "explore" for t in inn) and not any(E.dd_gate_src(t, "nfl", NOW) for t in out))
        E.chooser_live_gate = lambda lg, now=None, action="SELL": (True, "ok")
        ok("D13 the strict gate is the 'gate' rung", E.dd_gate_src(out[0], "nfl", NOW) == "gate")
        E.chooser_live_gate = lambda lg, now=None, action="SELL": (False, "no")
        E.CH_GRAD["frp"]["DOUBLE_DOWN"] = {"*": {"frac": 0.5}}
        ok("D14 a double down never falls back to the all-leagues entry", E.chooser_live_fraction("nfl", "DOUBLE_DOWN", NOW) == 0.0 and E.chooser_live_fraction("nfl", "SELL", NOW) == 0.30)
        ok("D11 an unknown league and no pool entry: 0", E.chooser_live_fraction("zzz", "DOUBLE_DOWN", NOW) == 0.0 and not E.dd_gate_ok("KX-IN-1", "zzz", NOW))
    finally:
        E.chooser_graduated_on, E.chooser_live_gate = real
        settings(None)


def sec_d2():
    """The refresh: both shares are worked out; the old one is exactly the old rule, the pooled one adds the double down."""
    keep = {n: getattr(E, n) for n in ("chooser_graduated_on", "_chooser_table", "chooser_grad_posts", "store_rows_strict", "_grad_pend_load", "_grad_pend_flushed", "fa_check")}
    post = lambda p, n: {"p": p, "n": n, "fill_gap_c": None, "fill_n": 0}
    posts = {a: {"all": post(0.9, 200), "lg": {"nfl": post(0.5, 4)}, "acted": post(None, 0)} for a in ("SELL", "CUT", "HEDGE", "DOUBLE_DOWN")}
    posts["DOUBLE_DOWN"]["lg"] = {"nfl": post(0.7, 8), "mls": post(0.7, 2)}   # nfl has double-down data of its own; mls has only 2 episodes
    E.chooser_graduated_on = lambda: True
    E._chooser_table = lambda: True
    E.chooser_grad_posts = lambda now=None: posts
    E.store_rows_strict = lambda sql, args=(): [{"n": 12}] if "count(*)" in sql else []
    E._grad_pend_load = lambda now: None
    E._grad_pend_flushed = lambda sx: None
    E.fa_check = lambda paused=False: {"cap": 100.0}
    E.STORE["db"] = E.STORE.get("db") or True
    try:
        E.chooser_grad_refresh(NOW, force=True)
        old = E.CH_GRAD["fr"]["SELL"]["nfl"]["frac"]
        new = E.CH_GRAD["frp"]["SELL"]["nfl"]["frac"]
        want_old = E.chooser_grad_calc(0.5, 4, None, 0, None, 0)[0]
        ok("E1 the old share is exactly the old rule", abs(old - want_old) < 1e-9, (old, want_old))
        ok("E2 the pooled share leans on the good pool for a thin league", new > old, (old, new))
        ok("E3 the double down gets a pooled share and no old one", "DOUBLE_DOWN" in E.CH_GRAD["frp"] and "DOUBLE_DOWN" not in E.CH_GRAD["fr"] and E.CH_GRAD["frp"]["DOUBLE_DOWN"]["nfl"]["frac"] > 0)
        ok("E3b a double down needs its own data: a league with 2 episodes and the all-leagues entry get none", "mls" not in E.CH_GRAD["frp"]["DOUBLE_DOWN"] and "*" not in E.CH_GRAD["frp"]["DOUBLE_DOWN"])
        ok("E4 an unknown league falls to the pool entry", "*" in E.CH_GRAD["frp"]["SELL"])
        ok("E5 a hedge still waits for 10 real fills (12 here, so it has a share)", E.CH_GRAD["frp"]["HEDGE"]["nfl"]["frac"] > 0)
        E.store_rows_strict = lambda sql, args=(): [{"n": 3}] if "count(*)" in sql else []
        E.chooser_grad_refresh(NOW, force=True)
        ok("E6 a hedge with only 3 real fills has no share, old or pooled", E.CH_GRAD["frp"]["HEDGE"]["nfl"]["frac"] == 0.0 and E.CH_GRAD["fr"]["HEDGE"]["nfl"]["frac"] == 0.0)
        E.store_rows_strict = lambda sql, args=(): (_ for _ in ()).throw(RuntimeError("x"))
        E.chooser_grad_refresh(NOW + 99999, force=True)
        ok("E7 an unreadable read leaves nothing live", E.CH_GRAD["at"] == 0.0 and not E.CH_GRAD["frp"])
    finally:
        for n, v in keep.items():
            setattr(E, n, v)


def sec_d3():
    """The cut-off level, the knob minimum, the board's words."""
    settings({})
    d = {"all:2": {"level": 105.0, "n": 10, "why": ""}}
    lv_on = E._cut_level(d, "nfl", 2)[0]
    settings({K: True})
    lv_off = E._cut_level(d, "nfl", 2)[0]
    settings({})
    ok("F1 a thin everyone-record moves the start by n/(n+k) of its way when pooled", abs(lv_on - (95.0 + 10.0 * (10.0 / 40.0))) < 1e-6 and lv_off == 95.0, (lv_on, lv_off))
    d2 = {"all:2": {"level": 105.0, "n": 31, "why": ""}}
    ok("F2 a record with its own 30+ is its own level, either way", E._cut_level(d2, "nfl", 2)[0] == 105.0)
    d3 = {"all:2": {"level": 80.0, "n": 10, "why": ""}}
    ok("F3 a thin record is never taken under the 95% start", E._cut_level(d3, "nfl", 2)[0] >= 95.0)
    rows = [{"few": False, "roi": 0.5, "k": "combo", "n": 15, "z": 8.0, "name": "TeamX"}, {"few": False, "roi": 0.0, "k": "single", "n": 50, "z": 0.1, "name": "Y"}]
    settings({})
    say_on = E._board_say(rows, "bets")
    settings({K: True})
    say_off = E._board_say(rows, "bets")
    settings({})
    ok("F4 board: a 15-bet combo is read at a smaller z when pooled, skipped when killed", "TeamX" in say_on and "TeamX is" not in say_off.split("Nothing")[0], (say_on, say_off))
    thin = [{"few": False, "roi": 0.5, "k": "combo", "n": 2, "z": 3.0, "name": "TeamZ"}, rows[1]]
    ok("F5 board: a 2-bet combo with a middling z is not called luck-proof", "TeamZ is" not in E._board_say(thin, "bets").split("Nothing")[0])
    sp = {"soccer:2": {"level": 92.0, "n": 50, "why": ""}, "epl:2": {"level": 88.0, "n": 12, "why": ""}}
    EPLT = ["KXEPLGAME-26NOV22ARSCHE-ARS", "KXEPLGAME-26NOV22LIVMCI-LIV"]
    ok("F6 a thin league with a lower level than its sport's is never looser than the sport's", E._cut_level(sp, "soccer", 2, EPLT)[0] == 92.0, E._cut_level(sp, "soccer", 2, EPLT))
    sp2 = {"soccer:2": {"level": 92.0, "n": 50, "why": ""}, "epl:2": {"level": 99.0, "n": 12, "why": ""}}
    ok("F7 a thin league with a higher (stricter) level leans toward it", 92.0 < E._cut_level(sp2, "soccer", 2, EPLT)[0] < 99.0)
    m = mutated("_cut_level", "lvl = max(lvl, ", "lvl = (")
    ok("F8 mutant: the never-looser clamp removed is caught", m is not None and m(sp, "soccer", 2, EPLT)[0] < 92.0)


def sec_e():
    # G8 stays a source scan on purpose: chooser_dd_act needs the account, quotes and order calls to run; its pieces are covered behaviourally in sec_h (the share, the explore row)
    dda = func_src("chooser_dd_act")
    ok("G8 a pooled double down is tagged explore, checked against the weekly budget and counted in it",
       'dsrc = dd_gate_src(' in dda and 'dsrc == "explore" and not chooser_grad_budget_ok(' in dda and 'chooser_grad_spend(t, s, now, kind="dd")' in dda and 'chooser_grad_release(t, kind="dd")' in dda and '"source": dsrc' in dda)
    ok("G9 the double-down row is written as an explore row with its stake as the give-up (feeds the budget and the back-down)",
       'row.update(source="explore", giveup=_chn(_dx.get("stake")))' in ENG)
    ok("G10 the double down needs data of its own in the league before any share", 'a == "DOUBLE_DOWN" and (lg == "*" or int(_chn(pst.get("n")) or 0) < POOLG["dd_min"])' in ENG)
    tun = ENG[ENG.index("need_n = globals()[KNOB_MIN_N[jd]]"):][:500]
    ok("G1 only the sale-bar and replay judges are pooled in the tuner", tuple(E.POOLG["knob_jd"]) == ("replay", "sb", "sbev") and not set(E.POOLG["knob_jd"]) & {"brk", "feed", "sl", "hedge"})
    ok("G2 the tuner keeps the 'all' group on its own minimum", 'g != "all"' in tun and "pooled_on()" in tun)
    ok("G3 the old minimums still exist as constants (they are the shrinkage k and the kill-switch path)",
       all(isinstance(getattr(E, n), int) for n in ("CUT_MIN_N", "FEED_MIN_N", "BRK_MIN_N", "HEDGE_MIN_N", "DD_MIN_N", "BOARD_COMBO_MIN")))
    ok("G4 the strict gate still takes the old minimums", 'min_n": HEDGE_MIN_N if a == "HEDGE" else DD_MIN_N' in ENG)
    ok("G5 the hedge waits for 10 real fills in the pooled path too", 'int(fills) < GRAD["hedge_fills"]' in ENG and 'and fills < GRAD["hedge_fills"]' in ENG)
    ok("G6 the new code never buys, sells or sizes", not any(w in "".join(func_src(n) for n in ("pooled_on", "pooled_weight", "pooled_shrink", "pooled_share_calc", "pooled_need", "dd_gate_ok", "dd_gate_src"))
                                                               for w in ("_buy_panel_bet", "auto_sell_now", "place_order", "save_json(", "CFG[")))
    ok("G7 the share can never pass the exploration cap", E.POOLG["cap"] <= E.GRAD["cap_pre"])


def sec_f():
    settings({})
    m = mutated("pooled_share_calc", 'fr = max(POOLG["floor"], fr)', "pass")
    ok("H1 mutant: floor dropped is caught (middling-bad evidence would fall under it)", m is not None and m(0.3, 500, 0.3, 500)[0] < E.POOLG["floor"] and E.pooled_share_calc(0.3, 500, 0.3, 500)[0] == E.POOLG["floor"])
    m = mutated("pooled_share_calc", "ps = pooled_shrink(p_own, n, p_pool, k)", "ps = _chn(p_own)")
    ok("H2 mutant: pooling dropped is caught (a thin league would not borrow)", m is not None and m(0.5, 3, 0.95, 300)[0] < E.pooled_share_calc(0.5, 3, 0.95, 300)[0])
    m = mutated("pooled_share_calc", 'elif fr < GRAD["zero_below"]:', "elif False:")
    ok("H3 mutant: refuted evidence reading as 0 dropped is caught", m is not None and m(0.22, 500, 0.22, 500, floor_from=0.5)[0] > 0 and E.pooled_share_calc(0.22, 500, 0.22, 500, floor_from=0.5)[0] == 0.0)
    m = mutated("pooled_share_calc", "if ps < POOLG[\"bad_hi\"]:", "if False:")
    ok("H4 mutant: no drag on a bad chance is caught", m is not None and m(None, 0, 0.25, 100)[0] > E.pooled_share_calc(None, 0, 0.25, 100)[0])
    fr_setup(0.10, 0.30, 0.40)
    E.chooser_graduated_on, keep_g = (lambda: True), E.chooser_graduated_on
    keep_l = E.chooser_live_gate
    E.chooser_live_gate = lambda lg, now=None, action="SELL": (False, "no")
    try:
        m = mutated("chooser_live_fraction", "if pooled_on():", "if True:")
        settings({K: True})
        ok("H5 mutant: kill switch ignored in the share read is caught", m is not None and m("nfl", "SELL", NOW) == 0.30 and E.chooser_live_fraction("nfl", "SELL", NOW) == 0.10)
        settings({})
        m = mutated("dd_gate_src", 'if pooled_on() and chooser_grad_member(t, league, "DOUBLE_DOWN", now):', "if True:")
        t = next(t for t in ("KX-OUT-%d" % i for i in range(60)) if E.chooser_grad_bucket(t) >= 0.40)
        ok("H6 mutant: every combo let through the double-down share is caught", m is not None and m(t, "nfl", NOW) == "explore" and E.dd_gate_src(t, "nfl", NOW) == "")
        settings({})
        m = mutated("chooser_live_fraction", "if pooled_on():", "if False:")
        ok("H7 mutant: the pooled share never read is caught", m is not None and m("nfl", "SELL", NOW) == 0.10 and E.chooser_live_fraction("nfl", "SELL", NOW) == 0.30)
    finally:
        E.chooser_graduated_on, E.chooser_live_gate = keep_g, keep_l
        settings(None)
    m = mutated("pooled_need", 'int(POOLG["min_own"])', "0")
    ok("H8 mutant: the own-results floor dropped is caught", m is not None and m(30, 100000) < E.pooled_need(30, 100000))
    m = mutated("_cut_level", "if pooled and e and", "if False and e and")
    d = {"all:2": {"level": 105.0, "n": 10, "why": ""}}
    ok("H9 mutant: the cut-off shrink dropped is caught", m is not None and m(d, "nfl", 2)[0] == 95.0 and E._cut_level(d, "nfl", 2)[0] > 95.0)


def sec_h():
    """(#1197 follow-up) behaviour instead of source text: the refresh's floor_from for the double down, the explore row it writes, the n >= dd_min edge."""
    keep = {n: getattr(E, n) for n in ("chooser_graduated_on", "_chooser_table", "chooser_grad_posts", "store_rows_strict", "_grad_pend_load", "_grad_pend_flushed", "fa_check")}
    post = lambda p, n: {"p": p, "n": n, "fill_gap_c": None, "fill_n": 0}
    def run(p_all, p_lg, n_lg):
        posts = {a: {"all": post(p_all, 200), "lg": {"nfl": post(p_lg, n_lg)}, "acted": post(None, 0)} for a in ("SELL", "CUT", "HEDGE", "DOUBLE_DOWN")}
        E.chooser_grad_posts = lambda now=None: posts
        E.chooser_grad_refresh(NOW, force=True)
        return E.CH_GRAD["frp"]
    E.chooser_graduated_on = lambda: True
    E._chooser_table = lambda: True
    E.store_rows_strict = lambda sql, args=(): [{"n": 12}] if "count(*)" in sql else []
    E._grad_pend_load = lambda now: None
    E._grad_pend_flushed = lambda sx: None
    E.fa_check = lambda paused=False: {"cap": 100.0}
    E.STORE["db"] = E.STORE.get("db") or True
    try:
        f = run(0.3, 0.3, 40)
        sell, dd = f["SELL"]["nfl"]["frac"], f["DOUBLE_DOWN"].get("nfl", {}).get("frac", 0.0)
        ok("H1 on a chance under 50% the sell keeps the small floor, the double down (floor_from=0.5) gets less than that floor", sell >= E.POOLG["floor"] - 1e-9 and dd < E.POOLG["floor"] - 1e-9, (sell, dd))
        f = run(0.25, 0.25, 40)
        ok("H2 and at 25% the double down gets no share at all", f["DOUBLE_DOWN"].get("nfl", {}).get("frac", 0.0) == 0.0, f["DOUBLE_DOWN"])
        f = run(0.7, 0.7, 40)
        ok("H3 on a good chance both get a share, the double down never above the cap", f["SELL"]["nfl"]["frac"] > E.POOLG["floor"] and 0 < f["DOUBLE_DOWN"]["nfl"]["frac"] <= E.POOLG["cap"] + 1e-9, (f["SELL"]["nfl"], f["DOUBLE_DOWN"]["nfl"]))
        ok("H4 the 0.5 start is the double down's alone (the share function matches it directly)",
           E.pooled_share_calc(0.3, 40, 0.3, 200, None, 0, None, 0, floor_from=0.5)[0] < E.POOLG["floor"] <= E.pooled_share_calc(0.3, 40, 0.3, 200, None, 0, None, 0)[0])
        f = run(0.8, 0.8, E.POOLG["dd_min"] - 1)
        ok("H5 a league one episode short of dd_min gets no double-down share although the sell has one", "nfl" not in f["DOUBLE_DOWN"] and f["SELL"]["nfl"]["frac"] > 0, f["DOUBLE_DOWN"])
        f = run(0.8, 0.8, E.POOLG["dd_min"])
        ok("H6 at exactly dd_min episodes it does", f["DOUBLE_DOWN"].get("nfl", {}).get("frac", 0.0) > 0, f["DOUBLE_DOWN"])
    finally:
        for n, v in keep.items():
            setattr(E, n, v)
    # the acted row of a pooled double down
    keep = {n: getattr(E, n) for n in ("chooser_on", "_chooser_inputs", "_chooser_row", "_chooser_put")}
    got = []
    E.chooser_on = lambda: True
    E._chooser_inputs = lambda t, h, now: {"kind": "combo"}
    E._chooser_row = lambda t, side, inp, act, now, val: {"t": t, "source": "strict", "giveup": None}
    E._chooser_put = lambda kind, row, key, now, force=False: got.append((kind, row, key, force))
    real_role, real_mine = E.ROLE_BACKUP, E.MINE.get("hold")
    E.ROLE_BACKUP = False
    E.MINE["hold"] = {"TKR": {"pays": 10}}
    try:
        base = {"result": "doubled", "ticker": "TKR", "paid_c": 40.0, "why": "chooser double down", "ev_dd": 1.0}
        E.chooser_did_note(dict(base, chooser={"source": "explore", "stake": 3.5}))
        r = got[-1][1] if got else {}
        ok("H7 a pooled double down writes an explore row whose give-up is its stake", bool(got) and r.get("source") == "explore" and r.get("giveup") == 3.5 and r.get("acted") == 1 and got[-1][3] is True, got)
        n0 = len(got)
        E.chooser_did_note(dict(base, chooser={"source": "gate", "stake": 3.5}))
        r = got[-1][1] if len(got) > n0 else {}
        ok("H8 a strict-gate double down is NOT an explore row and carries no give-up", len(got) == n0 + 1 and r.get("source") != "explore" and r.get("giveup") is None, r)
        n0 = len(got)
        E.chooser_did_note(dict(base, why="something else", chooser={"source": "explore", "stake": 3.5}))
        ok("H9 a double down that was not the chooser's writes nothing", len(got) == n0)
    finally:
        for n, v in keep.items():
            setattr(E, n, v)
        E.ROLE_BACKUP = real_role
        E.MINE["hold"] = real_mine


for n, f in (("A", sec_a), ("B", sec_b), ("C", sec_c), ("C2", sec_c2), ("D", sec_d), ("D2", sec_d2), ("D3", sec_d3), ("E", sec_e), ("H", sec_h), ("F", sec_f)):
    section(n, f)
