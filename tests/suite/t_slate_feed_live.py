# CHECK: group=engine
# Slate PR 3b: the LIVE weekly-slate feed (switch `slate_feed`, default OFF). Inside Full auto's pass it may only REORDER and RESIZE the
# bets the panel already approved, only in a league whose slate gate says QUALIFIES, on fresh practice-slate numbers, Mac only, Full
# auto only, not paused, no brake. It can never add a bet, never lift a cap, and every normal check still judges the resized bet.
#  A  the switch: default off, strict reading (only True / "true" / 1), registered everywhere the other money switches are
#  B  off = byte-identical (the same bets, sizes and order as a run that never heard of the slate), also with the slate full of rows
#  C  on and QUALIFIES: the order follows the slate rank; sizes move inside 0.5x..1.25x and never add up to more than the normal sizes
#  D  QUALIFIES only: FAILS, COLLECTING, a broken gate, a stale slate, Pause, the Pi, Full auto off, a brake: nothing changes
#  E  it can never add a bet (a slate row with no panel bet buys nothing) nor raise a cap (cap, open-bet limit, share guard, loss room)
#  F  every decision is logged in plain English; the feed's size is dropped when it would fail a check
#  G  source scans and mutants (each guard removed from the feed is caught)
import os, re, time, tempfile, importlib.util, traceback, copy
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    E.injury_note = lambda code, *teams, hours=48: ([], False)
    import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
    E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
    E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
    E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
    E.MAIN_SAVED = os.path.join(E.HERE, "combo_settings.json")
    E.fetch_account = lambda **k: ([], 300.0, None)
    E.ACCT_CACHE.update(at=time.time(), value=([], 300.0, None))
    E.SINGLES.update(seen=True, read_at=time.time())
    E.account_events = lambda *a, **k: set()
    E.kalshi_send = lambda *a, **k: {}
    E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
    E.buy_single = lambda t, n, px: (n, None)
    E.can_trade = lambda: True
    E._held_all = lambda: []
    E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
    return E


E = load("wahome/engine.py", "E")
GATE = {"v": "QUALIFIES"}
SHARE = {"v": 0.0}          # the evidence share a not-yet-QUALIFIES league gets (0 here: the old gate-only behaviour; the share itself is tested in t_slate_evidence_auto.py)


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def tick(i):
    return f"KXNFLGAME-26DEC06G{i:02d}XX-H{i}"


def world(M, n=4, stakes=None, cap=100, max_open=30, day_loss=100, on=True):
    """A new draft panel of n NFL singles with chosen stakes, Full auto on with the given limits; the gate says GATE['v']."""
    M.TRADING_PAUSED = None
    M.ROLE_BACKUP = False
    try:
        os.remove(M._fa_path())
    except OSError:
        pass
    try:
        os.remove(M.MAIN_SAVED)
    except OSError:
        pass
    M._panel_table(); M.store_x("delete from panel", ())
    M.store_x("drop table if exists slate_feed_log")
    M.SALLOC["buf"].clear(); M.SALLOC["ran"] = None; M.SLATE_FEED["noted"].clear()
    cs = []
    for i in range(n + 3):
        ev = f"KXNFLGAME-26DEC06G{i:02d}XX"
        M.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 9000))
        l = {"ticker": tick(i), "event": ev, "pick": tick(i), "p": 0.50, "fair": 0.60 + i / 100}
        cs.append(M._cand("single", "nfl", [l], 0.60 + i / 100, 0.1 + i / 100, "w", price=0.50))
    M.PANEL_POOL = {"nfl": (time.time(), cs)}
    M.panel_pass()
    p = M.panel_get("real")
    tpl = p["items"][0]
    items = []
    for i in range(n):                                  # exactly n bets, in a known order, whatever the panel's own budget cut kept
        c = copy.deepcopy(tpl)
        c["id"] = "single:" + tick(i)
        c["legs"] = [dict(l, ticker=tick(i), event=f"KXNFLGAME-26DEC06G{i:02d}XX", pick=tick(i)) for l in tpl["legs"][:1]]
        items.append(c)
    p["items"] = items
    for i, c in enumerate(p["items"]):
        if stakes:
            c["stake"] = float(stakes[i])
    p.pop("status", None)
    M.panel_tx(M._panel_day(p["at"]), "real", lambda cur, st: (p, "draft"))
    M.fa_set(True, limits={"cap": cap, "max_open": max_open, "day_loss": day_loss})
    M.salloc_share = lambda lg, now_=None: SHARE["v"]
    M.salloc_gate = lambda lg, now_=None, fresh=False: {"league": lg, "verdict": GATE["v"]} if GATE["v"] != "boom" else 1 / 0
    return M.panel_get("real")


def slate(M, ranks, shares, league="nfl", ran=None):
    """Practice-slate rows for the draft's bets: ranks[i] / shares[i] for item i (None = not on the slate)."""
    M.SALLOC["buf"].clear()
    items = M.panel_get("real")["items"]
    for i, c in enumerate(items):
        if ranks[i] is None:
            continue
        tk = [l["ticker"] for l in c["legs"]]
        M.SALLOC["buf"][("2026-12-03", league, f"k{i}")] = {"wk": "2026-12-03", "league": league, "key": f"k{i}", "bet_type": "single", "tickers": " ".join(tk),
                                                          "kick": now + 9000, "picked": 1, "rank": ranks[i], "share_pct": shares[i]}
    M.SALLOC["ran"] = now if ran is None else ran
    M.CFG["slate_plan"] = True; M.CFG["slate_alloc"] = True


def run(M, flag=None, paused=False, pn=None):
    if flag is None:
        M.CFG["slate_feed_off"] = True
    elif flag is True or flag is False:
        M.CFG["slate_feed_off"] = not flag
    else:
        M.CFG["slate_feed_off"] = flag               # a junk kill-switch value (reads as killed)
    M.panel_exec  # noqa
    t0 = time.time()
    res = M.full_auto_pass(paused=paused, now=pn or t0)
    items = M.panel_get("real")["items"]
    return res, {c["id"]: c["stake"] for c in items if c.get("state") == "scheduled"}, [c["id"] for c in items]


def ids_to_idx(M, ids):
    order = [c["id"] for c in M.panel_get("real")["items"]]
    return [order.index(i) for i in ids]


def logrows(M):
    try:
        return M.store_rows("select * from slate_feed_log order by rowid") or []
    except Exception:
        return []


def a_switch():
    ok("A kill switch default False (evidence-driven); the old opt-in key is retired", E.CFG.get("slate_feed_off") is False and E.CFG.get("slate_feed") is False)
    ok("A registered like the other money switches (shared, watcher-synced, settings page, phone screen)",
       "slate_feed_off" in E.SHARED_KEYS and E.WATCHER_SYNCED.count("slate_feed_off") == 1
       and open("wtest/combo_watcher.py", encoding="utf-8").read().count('"slate_feed_off"') >= 2
       and "slate_feed_off" in open("wtest/spa/settings.js", encoding="utf-8").read()
       and 'switch("slate_feed_off"' in open("wahome/engine.py", encoding="utf-8").read())
    for v, want in ((False, True), ("false", True), (" FALSE ", True), (0, True), (0.0, True),
                    (True, False), ("true", False), (1, False), (2, False), ("yes", False), ("on", False), ("1", False), ([], False), ({}, False),
                    (None, False), ("", False), (-1, False)):
        E.CFG["slate_feed_off"] = v
        got = E.slate_feed_on()
        ok(f"A saved kill value {v!r} reads {'not killed' if want else 'KILLED'}", got is want, got)
    E.CFG["slate_feed_off"] = False
    for body, want in (('{"slate_feed_off": "yes"}', False), ('{"slate_feed_off": true}', False), ('{"slate_feed_off": 2}', False), ("{not json", False),
                       ('["slate_feed_off"]', False), ('{"slate_feed_off": "false"}', True), ('{"slate_feed_off": null}', False), ('{"slate_feed_off": false}', True),
                       ('{}', True), ('{"slate_feed": false}', True), ('{"slate_feed": true}', True)):
        open(E.MAIN_SAVED, "w").write(body)
        E.CFG["slate_feed_off"] = False
        ok(f"A shared settings file {body} reads {'not killed' if want else 'KILLED'}", E.slate_feed_on() is want)
    open(E.MAIN_SAVED, "w").write('{"slate_feed_off": true}')
    E.CFG["slate_feed_off"] = False
    ok("A the shared file's kill wins over a saved not-killed", E.slate_feed_on() is False)
    open(E.MAIN_SAVED, "w").write('{"slate_feed": false}')
    ok("A an old saved slate_feed false is ignored (it is not the user's OFF any more)", E.slate_feed_on() is True)
    os.remove(E.MAIN_SAVED); E.CFG["slate_feed_off"] = False


def baseline(M, **kw):
    world(M, **kw)
    return run(M, None)


def b_off_identical():
    st = (10, 10, 10, 10)
    base = baseline(E, stakes=st)
    world(E, stakes=st); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    off = run(E, False)
    ok("B off with the slate full of rows: same approval, same sizes, same order as with no slate at all",
       base[0] and off[0] and base[0]["ids"] == off[0]["ids"] and base[1] == off[1] and base[2] == off[2] and (base[0]["msg"] == off[0]["msg"]), (base, off))
    ok("B off: nothing logged, no table written", logrows(E) == [])
    for bad in ("yes", "on", 2, "1", None, []):
        world(E, stakes=st); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        got = run(E, bad)
        ok(f"B a malformed switch {bad!r} acts like off", got[0]["ids"] == base[0]["ids"] and got[1] == base[1])
    # the loop code with feed={} is the original arithmetic: the feed object is not even created when off
    called = []
    real = E.slate_feed_apply
    E.slate_feed_apply = lambda *a, **k: called.append(1) or real(*a, **k)
    world(E, stakes=st); slate(E, [4, 3, 2, 1], [1, 1, 1, 9]); run(E, False)
    E.slate_feed_apply = real
    ok("B off: the feed is never even called", not called)


def c_on():
    st = (10, 10, 10, 10)
    base = baseline(E, stakes=st, max_open=2)
    world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    got = run(E, True)
    order = ids_to_idx(E, got[0]["ids"])
    ok("C on: the two open-bet slots go to the slate's two best ranked bets (items 3 and 2), not the panel's first two",
       sorted(order) == [2, 3] and ids_to_idx(E, base[0]["ids"]) != order, (order, ids_to_idx(E, base[0]["ids"])))
    ok("C on: it only ever picks among the bets the panel approved", set(got[0]["ids"]) <= set(got[2]))
    sizes = list(got[1].values())
    ok("C on: sizes stay between half and 1.25x of normal and the total never passes the normal total",
       all(5.0 - 1e-9 <= s <= 12.5 + 1e-9 for s in sizes) and sum(sizes) <= 20.0 + 1e-6, sizes)
    ok("C on: a bigger slate share gets a bigger bet than a smaller one", got[1][E.panel_get("real")["items"][3]["id"]] >= got[1][E.panel_get("real")["items"][2]["id"]])
    # pure sizing rules
    world(E, stakes=st); slate(E, [1, 2, 3, 4], [5, 5, 5, 0.1])
    E.CFG["slate_feed_off"] = False
    items = E.panel_get("real")["items"]
    st_ = E.fa_state(); v = E.fa_check(st_, now=time.time())
    out, feed = E.slate_feed_apply(st_, v, items, E.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    ns = [f["normal"] for f in feed.values()]; fs = [f["n"] for f in feed.values()]
    ok("C sizes: skewed shares are clamped to 0.5x..1.25x and the sum is brought back to at most the normal total",
       feed and sum(fs) <= sum(ns) + 1e-6 and all(0.5 * n - 0.011 <= x <= 1.25 * n + 1e-6 for n, x in zip(ns, fs)), (ns, fs))
    ok("C the same bets come back (no bet added or removed)", sorted(c["id"] for c in out) == sorted(c["id"] for c in items) and len(out) == len(items))
    out2, feed2 = E.slate_feed_apply(st_, v, items, E.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    ok("C deterministic", [c["id"] for c in out] == [c["id"] for c in out2] and feed == feed2)
    E.CFG["slate_feed_off"] = True


def d_only_when_qualifies():
    st = (10, 10, 10, 10)
    base = baseline(E, stakes=st, max_open=2)
    for name, setup in (("a league that fails the gate", lambda: GATE.update(v="FAILS")),
                        ("a league still COLLECTING", lambda: GATE.update(v="COLLECTING")),
                        ("a gate that raises", lambda: GATE.update(v="boom")),
                        ("a junk verdict", lambda: GATE.update(v="qualifies")),
                        ("a missing verdict", lambda: GATE.update(v=None))):
        GATE["v"] = "QUALIFIES"; setup()
        world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        got = run(E, True)
        ok(f"D {name}: identical to a run with the feed off", got[0]["ids"] == base[0]["ids"] and got[1] == base[1], got)
    GATE["v"] = "QUALIFIES"
    q = None
    world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9]); q = run(E, True)
    for v, sh, want in (("COLLECTING", 1.0, "fed"), ("FAILS", 1.0, "fed"), ("COLLECTING", 0.0, "not"), ("FAILS", 0.0, "not")):
        GATE["v"] = v; SHARE["v"] = sh
        world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        got = run(E, True)
        ok(f"D a league that is {v.lower()} with an evidence share of {sh:.0%}: " + ("fed exactly as QUALIFIES would" if want == "fed" else "left to the normal rules"),
           (got[0]["ids"] == q[0]["ids"] and got[1] == q[1]) if want == "fed" else (got[0]["ids"] == base[0]["ids"] and got[1] == base[1]), got)
    GATE["v"] = "QUALIFIES"; SHARE["v"] = 0.0
    cases = {
        "the Pi (backup role)": lambda M: setattr(M, "ROLE_BACKUP", True),
        "a computer that cannot place orders": lambda M: setattr(M, "can_trade", lambda: False),
        "the app's Pause": lambda M: setattr(M, "TRADING_PAUSED", lambda: True),
    }
    for name, f in cases.items():
        world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        f(E)
        v = E.fa_check(E.fa_state(), now=time.time())
        E.CFG["slate_feed_off"] = False
        r = E.slate_feed_refusal(E.fa_state(), dict(v, blockers=[], brake=None), False, True, time.time(), 0, 1.0)
        ok(f"D {name}: the feed refuses itself in plain English", isinstance(r, str) and r, r)
        E.ROLE_BACKUP = False; E.can_trade = lambda: True; E.TRADING_PAUSED = None
    world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    E.CFG["slate_feed_off"] = False
    st0, v0 = E.fa_state(), dict(E.fa_check(E.fa_state(), now=time.time()), blockers=[], brake=None)
    t = time.time()
    ok("D passes when everything is in order", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0) is None)
    ok("D refuses on the watcher's Pause", E.slate_feed_refusal(st0, v0, True, True, t, 0, 1.0))
    ok("D refuses when this pass may not trade", E.slate_feed_refusal(st0, v0, False, False, t, 0, 1.0))
    ok("D refuses with Full auto off", E.slate_feed_refusal(dict(st0, on=False), v0, False, True, t, 0, 1.0))
    ok("D refuses with 'on' that is not a real True", E.slate_feed_refusal(dict(st0, on="yes"), v0, False, True, t, 0, 1.0))
    ok("D refuses on a blocker", E.slate_feed_refusal(st0, dict(v0, blockers=["x"]), False, True, t, 0, 1.0))
    ok("D refuses on a brake", E.slate_feed_refusal(st0, dict(v0, brake={"kind": "day"}), False, True, t, 0, 1.0))
    ok("D refuses on unreadable state", E.slate_feed_refusal(None, None, False, True, t, 0, 1.0))
    E.SALLOC["ran"] = t - 901
    ok("D refuses a practice slate older than 15 minutes", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    E.SALLOC["ran"] = None
    ok("D refuses a practice slate that was never worked out", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    E.SALLOC["ran"] = float("nan")
    ok("D refuses a junk timestamp", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    E.SALLOC["ran"] = t + 600
    ok("D refuses a timestamp from the future", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    E.SALLOC["ran"] = t
    E.CFG["slate_alloc"] = False
    ok("D refuses when the practice recorder is switched off", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    E.CFG["slate_alloc"] = True
    E.CFG["slate_feed_off"] = True
    ok("D refuses with the switch off", E.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    # live passes under each refusal buy exactly what the feed-off pass buys
    for name, kw, pre in (("Pause (watcher)", {"paused": True}, None), ("a stale slate", {}, lambda: E.SALLOC.update(ran=time.time() - 2000)),
                          ("Full auto off", {}, lambda: E.fa_set(False))):
        world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        if pre:
            pre()
        got = run(E, True, **kw)
        ok(f"D live pass with {name}: nothing from the feed (the pass buys what it would buy off)", got[0] is None or got[0]["ids"] == base[0]["ids"])
    # a league that is not on the gate's QUALIFIES list is left alone, others are not
    world(E, stakes=st, max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9], league="ncaaf")
    got = run(E, True)
    ok("D a slate row for another league does not match an NFL bet", got[0]["ids"] == base[0]["ids"])


def e_never_adds_or_lifts():
    st = (10, 10, 10, 10)
    world(E, stakes=st); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    items0 = [c["id"] for c in E.panel_get("real")["items"]]
    E.SALLOC["buf"][("2026-12-03", "nfl", "ghost")] = {"wk": "2026-12-03", "league": "nfl", "key": "ghost", "bet_type": "single", "tickers": "KXNFLGAME-26DEC06G77XX-H7",
                                                       "kick": now + 9000, "picked": 1, "rank": 0, "share_pct": 50.0}
    got = run(E, True)
    ok("E a slate pick with no panel bet buys nothing (only panel bets are ever approved)", set(got[0]["ids"]) <= set(items0) and len(got[0]["ids"]) == 4)
    # the cap: the total approved is never above the daily cap, whatever the slate says
    world(E, stakes=(10, 10, 10, 10), cap=25); slate(E, [1, 2, 3, 4], [9, 9, 9, 9])
    got = run(E, True)
    ok("E the daily cap still binds", sum(got[1].values()) <= 25 + 1e-6 and 0 < len(got[1]), got[1])
    world(E, stakes=(10, 10, 10, 10), cap=25); base = run(E, False)
    ok("E ... and the feed never spends more than the feed-off pass would", sum(got[1].values()) <= sum(base[1].values()) + 1e-6, (got[1], base[1]))
    world(E, stakes=(10, 10, 10, 10), max_open=3); slate(E, [1, 2, 3, 4], [5, 5, 5, 5])
    got = run(E, True)
    ok("E the open-bet limit still binds", len(got[0]["ids"]) == 3)
    # the bankroll: a free bankroll below a resized stake drops the size back to normal
    world(E, stakes=(10, 10), n=2); slate(E, [1, 2], [8, 2])
    E.CFG["slate_feed_off"] = False
    st_ = E.fa_state(); st_["bank"] = 12.0
    # a resized first bet (12.5) does not fit the room (cap 12): it is judged at its normal 10 instead
    world(E, stakes=(10, 10), n=2, cap=12); slate(E, [1, 2], [8, 2])
    got = run(E, True)
    ok("E a resized bet that would not fit the room is bought at its normal size, as with the feed off",
       list(got[1].values()) == [10.0] or sorted(got[1].values()) == [10.0], got[1])
    rows = logrows(E)
    ok("E ... and the log says the slate's size was dropped", any(r["action"] == "size_dropped" for r in rows), [r["action"] for r in rows])
    # the share guard (Autopilot's learned league share) is applied to the resized size
    world(E, stakes=(10, 10, 10, 10), n=4); slate(E, [1, 2, 3, 4], [9, 5, 3, 1])
    E._fa_update(lambda s: s.update(lessons={"vals": {"excl:nfl": 1.0}}))
    got_on = run(E, True)
    world(E, stakes=(10, 10, 10, 10), n=4); slate(E, [1, 2, 3, 4], [9, 5, 3, 1])
    E._fa_update(lambda s: s.update(lessons={"vals": {"excl:nfl": 1.0}}))
    got_off = run(E, False)
    ok("E a league autopilot left out stays left out with the feed on (same as off)", got_on[0] is None and got_off[0] is None or (got_on[0] and got_off[0] and got_on[0]["ids"] == got_off[0]["ids"]), (got_on[0], got_off[0]))
    world(E, stakes=(10, 10, 10, 10), n=4, cap=40); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    E._fa_update(lambda s: s.update(lessons={"vals": {"share:nfl": 0.30}}))
    on = run(E, True)
    world(E, stakes=(10, 10, 10, 10), n=4, cap=40); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    E._fa_update(lambda s: s.update(lessons={"vals": {"share:nfl": 0.30}}))
    off = run(E, False)
    ok("E a learned league share: the feed spends no more of the day's cap on the league than the share allows (first bet always passes)",
       sum(on[1].values()) <= max(0.30 * 40, min(on[1].values() or [0])) + 12.5 and sum(on[1].values()) <= sum(off[1].values()) + 1e-6 + 2.5, (on[1], off[1]))
    # the loss room: day_loss small
    world(E, stakes=(10, 10, 10, 10), day_loss=15); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    on = run(E, True)
    world(E, stakes=(10, 10, 10, 10), day_loss=15); off = run(E, False)
    ok("E the loss limit still binds (stakes at risk never pass what is left before the day's loss limit)", sum(on[1].values()) <= sum(off[1].values()) + 1e-6, (on[1], off[1]))


def e2_spend_never_above_off():
    """Opus delta review: the feed's total spend for the pass is never above what the same pass spends with the feed off."""
    scen = [("A daily cap 15 (16.67 less the hedge reserve), stakes 10/10/10, shares 1/9/9, no reorder", dict(n=3, stakes=(10, 10, 10), cap=16.67), [0, 1, 2], [1, 9, 9]),
            ("B open-bet limit 2, stakes 2/10/10, reversed ranks, equal shares", dict(n=3, stakes=(2, 10, 10), max_open=2), [2, 1, 0], [5, 5, 5]),
            ("C cap 25, four bets, skewed shares", dict(n=4, stakes=(10, 10, 10, 10), cap=25), [0, 1, 2, 3], [0.5, 9, 9, 9]),
            ("D open-bet limit 2, four bets, reordered, skewed", dict(n=4, stakes=(3, 10, 10, 10), max_open=2), [3, 2, 1, 0], [9, 1, 5, 5]),
            ("E loose limits, skewed shares", dict(n=4, stakes=(10, 10, 10, 10)), [0, 1, 2, 3], [1, 2, 3, 9])]
    for name, kw, ranks, shares in scen:
        world(E, **kw); slate(E, ranks, shares)
        off = run(E, False)
        world(E, **kw); slate(E, ranks, shares)
        on = run(E, True)
        t_off, t_on = sum(off[1].values()), sum(on[1].values())
        ok(f"E2 {name}: spend with the feed ({t_on:.2f}) is not above spend with it off ({t_off:.2f})", t_on <= t_off + 1e-6, (on[1], off[1]))
    world(E, n=3, stakes=(10, 10, 10), cap=16.67); slate(E, [0, 1, 2], [1, 9, 9])
    off = run(E, False)
    ok("E2 repro A: the feed off spends 10 and buys one bet", abs(sum(off[1].values()) - 10) < 1e-6, off[1])
    world(E, n=3, stakes=(10, 10, 10), cap=16.67); slate(E, [0, 1, 2], [1, 9, 9])
    on = run(E, True)
    ok("E2 repro A: with the feed the pass runs as normal (same bets and sizes)", on[1] == off[1], (on[1], off[1]))
    ok("E2 the drop is written in plain English", any("ran as normal" in (r.get("reason") or "") for r in logrows(E)), logrows(E))

def setkicks(M, kicks):
    p = M.panel_get("real")
    for c, k in zip(p["items"], kicks):
        c["kick"] = k
    M.panel_tx(M._panel_day(p["at"]), "real", lambda cur, st: (p, "draft"))


def clv_scene(M, flag, fail_write):
    """3 bets 10/2/10, open-bet limit 2, bets 2 and 3 in a window the CLV veto vetoes, slate ranks 0/2/1; the veto's write may fail."""
    world(M, n=3, stakes=(10, 2, 10), max_open=2)
    near = now + 9 * 3600
    setkicks(M, [now + 9000, near, near])
    slate(M, [0, 2, 1], [5, 5, 5])
    w = M.timing_bucket(near, time.time(), False)[0]
    real_w, real_rec = M.clv_veto_windows, M.timing_skip_record_many
    M.clv_veto_windows = lambda st, now=None: {w}
    M.CLV_RUN["ord"] = [w]
    if fail_write:
        def boom(rows):
            raise RuntimeError("db write failed")
        M.timing_skip_record_many = boom
    try:
        return run(M, flag)
    finally:
        M.clv_veto_windows, M.timing_skip_record_many = real_w, real_rec
        M.CLV_RUN["ord"] = []
        M.CLV_RUN["used"] = set()
        try:
            M.store_x("delete from timing_skips", ())          # the veto notes its bets as skipped for the day: clear them for the next scene
        except Exception:
            pass


def e3_veto_fails_open():
    off = clv_scene(E, False, True)
    on = clv_scene(E, True, True)
    ok(f"E3 the closing-price veto's write fails: the feed's spend ({sum(on[1].values()):.2f}) is not above the feed-off spend ({sum(off[1].values()):.2f})",
       sum(on[1].values()) <= sum(off[1].values()) + 1e-6, (on[1], off[1]))
    off = clv_scene(E, False, False)
    on = clv_scene(E, True, False)
    ok("E3 the veto works: the feed's spend is not above the feed-off spend", sum(on[1].values()) <= sum(off[1].values()) + 1e-6, (on[1], off[1]))
    # the skip notes follow the pass that really ran: a bought bet is never noted as skipped
    noted = []
    real_n = E._skipl_bet
    E._skipl_bet = lambda c, at, why, setval=None, now=None: noted.append(c["id"])
    try:
        world(E, n=3, stakes=(10, 10, 10), cap=16.67); slate(E, [0, 1, 2], [1, 9, 9])
        got = run(E, True)
    finally:
        E._skipl_bet = real_n
    ok("E3 a bet that is bought is never written as skipped (the feed was dropped, the normal pass ran)", got[0] and not (set(got[0]["ids"]) & set(noted)), (got[0], noted))


def f_log():
    world(E, stakes=(10, 10, 10, 10), max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    lines = []
    E.CFG["slate_feed_off"] = False
    E.full_auto_pass(now=time.time(), log=lambda *a: lines.append(" ".join(str(x) for x in a)))
    rows = logrows(E)
    acts = [r["action"] for r in rows]
    ok("F every bet the feed looked at has a row: approved or left to the normal checks", acts.count("approved") == 2 and acts.count("left_to_checks") == 2, acts)
    ok("F rows are in plain English, with the reason, the league and the slate rank",
       all(r["reason"] and r["reason"].startswith("Slate feed") and r["league"] == "nfl" and r["slate_rank"] in (1, 2, 3, 4) for r in rows if r["action"] in ("approved", "left_to_checks")))
    ok("F the same lines went to the console log", sum(1 for l in lines if l.startswith("slate feed:")) == len(rows))
    ok("F an approved row carries the normal and the slate size", all(r["normal"] == 10.0 and r["fed"] is not None for r in rows if r["action"] == "approved"))
    # a refusal is explained, once per half hour
    world(E, stakes=(10, 10, 10, 10)); slate(E, [4, 3, 2, 1], [1, 1, 1, 9], ran=time.time() - 5000)
    run(E, True); run(E, True)
    rows = logrows(E)
    ok("F a refusal is logged once (not every minute) with its reason", len(rows) == 1 and rows[0]["action"] == "not_used" and "older than 15 minutes" in rows[0]["reason"], [r["reason"] for r in rows])
    GATE["v"] = "COLLECTING"
    world(E, stakes=(10, 10, 10, 10)); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    run(E, True)
    rows = logrows(E)
    ok("F a league that has not qualified is logged with its verdict", len(rows) == 1 and "collecting" in rows[0]["reason"] and rows[0]["verdict"] == "COLLECTING", [r["reason"] for r in rows])
    GATE["v"] = "QUALIFIES"
    # a failing log never stops a buy
    world(E, stakes=(10, 10, 10, 10), max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    real_x = E.store_x
    E.store_x = lambda sql, *a, **k: (_ for _ in ()).throw(RuntimeError("db")) if "slate_feed_log" in sql else real_x(sql, *a, **k)
    try:
        got = run(E, True)
        ok("F a failing log write never stops the pass", got[0] and len(got[0]["ids"]) == 2)
    finally:
        E.store_x = real_x
    # an error inside the feed changes nothing
    real_p = E._slate_feed_picked
    E._slate_feed_picked = lambda now_: 1 / 0
    world(E, stakes=(10, 10, 10, 10), max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    base = baseline(E, stakes=(10, 10, 10, 10), max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    world(E, stakes=(10, 10, 10, 10), max_open=2); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    got = run(E, True)
    E._slate_feed_picked = real_p
    ok("F an error inside the feed changes nothing", got[0]["ids"] == base[0]["ids"] and got[1] == base[1])


def h_money_review():
    """Opus money review of 3b: the feed never costs more than the same bets with it off; only at full normal sizing; sizes not learned from."""
    # 1 stakes under $4, skewed shares: the repro from review (OFF $23.00, ON $24.50 before the fix)
    for stakes, shares in (((3, 10, 10), [0.1, 2.0, 0.9]), ((3, 3, 10, 10), [0.1, 0.1, 5, 5]), ((2, 10, 10, 10), [0.01, 3, 3, 3]), ((2.5, 2.5, 10), [0.2, 5, 0.2])):
        n = len(stakes)
        world(E, n=n, stakes=stakes); slate(E, list(range(n, 0, -1)), shares)
        off = run(E, False)
        world(E, n=n, stakes=stakes); slate(E, list(range(n, 0, -1)), shares)
        on = run(E, True)
        ok(f"H1 stakes {stakes}: the feed's total ({sum(on[1].values()):.2f}) is never above the feed-off total ({sum(off[1].values()):.2f})", sum(on[1].values()) <= sum(off[1].values()) + 1e-6, (on[1], off[1]))
        ok(f"H1 stakes {stakes}: no bet under the $2 minimum", all(x >= 2.0 - 1e-9 for x in on[1].values()))
    E.CFG["slate_feed_off"] = False
    world(E, n=3, stakes=(3, 10, 10)); slate(E, [3, 2, 1], [0.1, 2.0, 0.9])
    st_ = E.fa_state(); v = dict(E.fa_check(st_, now=time.time()), blockers=[], brake=None)
    out, feed = E.slate_feed_apply(st_, v, E.panel_get("real")["items"], E.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    ok("H1 the sizes the feed picks are never under $2 and their total is never above the normal total",
       feed and all(f["n"] >= 2.0 - 1e-9 for f in feed.values()) and sum(f["n"] for f in feed.values()) <= sum(f["normal"] for f in feed.values()) + 1e-6, {k: (f["normal"], f["n"]) for k, f in feed.items()})
    E.CFG["slate_feed_off"] = True
    # the final cap: a shrunk bet that is dropped or falls back must not leave the grown ones above their feed-off total
    mk = lambda off, n: {"normal": 10.0, "off": off, "n": n}
    own = {"a": 12.5}
    E.slate_feed_cap({"a": mk(10.0, 12.5), "b": mk(10.0, 5.0)}, ["a"], own)
    ok("H1 a shrunk bet that was dropped: the grown one goes back to its feed-off size", "a" not in own, own)
    own = {"a": 12.5, "b": 5.0}
    E.slate_feed_cap({"a": mk(10.0, 12.5), "b": mk(10.0, 5.0)}, ["a", "b"], own)
    ok("H1 both bought: the grown one stays (the total is under the feed-off total)", own == {"a": 12.5, "b": 5.0}, own)
    own = {"a": 12.5, "b": 10.0}
    E.slate_feed_cap({"a": mk(10.0, 12.5), "b": mk(10.0, 5.0)}, ["a", "b"], own)
    ok("H1 the shrunk one fell back to normal: the grown one goes back", "a" not in own, own)
    own = {}
    E.slate_feed_cap({"a": {"normal": 10.0, "off": "junk", "n": 1}}, ["a"], own)
    ok("H1 junk in the feed record never raises", True)
    world(E, n=3, stakes=(10, 10, 10), max_open=2); slate(E, [3, 1, 2], [0.2, 3, 3])
    off = run(E, False)
    world(E, n=3, stakes=(10, 10, 10), max_open=2); slate(E, [3, 1, 2], [0.2, 3, 3])
    on = run(E, True)
    ok("H1 the shrunk bet loses its slot to the open-bet limit: the two grown bets still cost no more than the same two at normal size",
       on[0] and sum(on[1].values()) <= 20.0 + 1e-6 and len(on[0]["ids"]) == 2, (on[1], off[1]))
    # 2 autopilot multiple above 1: no resize at all
    st = (10, 10, 10, 10)
    world(E, stakes=st, max_open=3); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    real_m = E.ap_stake_mult
    E.ap_stake_mult = lambda st_, lv: 1.5
    try:
        on = run(E, True)
        world(E, stakes=st, max_open=3); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        off = run(E, False)
    finally:
        E.ap_stake_mult = real_m
    ok("H2 autopilot multiple 1.5: the feed does nothing (same bets, same sizes as off)", on[0] and off[0] and on[0]["ids"] == off[0]["ids"] and on[1] == off[1], (on, off))
    # 3 caution brake
    real_c = E.fa_check
    def cautious(st_, **k):
        v_ = real_c(st_, **k)
        if isinstance(v_, dict) and isinstance(v_.get("caution"), dict):
            v_ = dict(v_, caution=dict(v_["caution"], level=1))
        return v_
    world(E, stakes=(4, 10, 10, 10), max_open=3); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    E.fa_check = cautious
    try:
        on = run(E, True)
        world(E, stakes=(4, 10, 10, 10), max_open=3); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
        off = run(E, False)
    finally:
        E.fa_check = real_c
    ok("H3 caution brake on: the feed does nothing (same bets, same sizes as off)", on[0] and off[0] and on[0]["ids"] == off[0]["ids"] and on[1] == off[1], (on, off))
    ok("H3 the refusal says so in plain English", E.slate_feed_refusal(E.fa_state(), dict(E.fa_check(E.fa_state(), now=time.time()), blockers=[], brake=None), False, True, time.time(), 1, 1.0) is not None
       and E.slate_feed_refusal(E.fa_state(), dict(E.fa_check(E.fa_state(), now=time.time()), blockers=[], brake=None), False, True, time.time(), 0, 1.5) is not None
       and E.slate_feed_refusal(E.fa_state(), dict(E.fa_check(E.fa_state(), now=time.time()), blockers=[], brake=None), False, True, time.time(), None, None) is not None)
    # 4 autopilot's stake learning is not fed by the feed's sizes
    world(E, stakes=(10, 10, 10, 10)); slate(E, [4, 3, 2, 1], [1, 1, 1, 9])
    got = run(E, True)
    sz = E.fa_state().get("sizes") or {}
    resized = [i for i, c in enumerate(E.panel_get("real")["items"]) if abs(got[1].get(c["id"], 10.0) - 10.0) > 0.005]
    ok("H4 the pass resized something (so the next check means something)", bool(resized), got[1])
    ok("H4 no feed-resized bet is written to autopilot's stake record", not any(abs(float(r) - 1.0) > 1e-9 for r in sz.values()) if sz else True, sz)
    # 5 reorder only inside the places the matched bets held
    world(E, stakes=(10, 10, 10, 10, 10), n=5); slate(E, [None, 4, None, 2, 1], [0, 1, 0, 1, 1])
    E.CFG["slate_feed_off"] = False
    st_ = E.fa_state(); v = dict(E.fa_check(st_, now=time.time()), blockers=[], brake=None)
    items = E.panel_get("real")["items"]
    out, feed = E.slate_feed_apply(st_, v, items, E.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    ok("H5 the bets off the slate keep their places; only the slate's bets trade places",
       [c["id"] for c in out][0] == items[0]["id"] and out[2]["id"] == items[2]["id"] and [c["id"] for c in out][1:5:2] != [] and
       sorted(c["id"] for c in out) == sorted(c["id"] for c in items) and [c["id"] for c in out][4] == items[1]["id"] and [c["id"] for c in out][3] == items[3]["id"] and out[1]["id"] == items[4]["id"],
       [c["id"][-6:] for c in out])
    E.CFG["slate_feed_off"] = True
    # 6 a bet the guard refuses at its normal size is not bought because the slate made it smaller
    class Strict:
        def __init__(self, *a, **k): self.sh, self.ex, self.pb = {}, set(), {}
        def why(self, c, s_): return "budget" if s_ > 9.0 else None
        def allows(self, c, s_): return not self.why(c, s_)
        def take(self, c, s_): pass
    real_g = E.FaShareGuard
    E.FaShareGuard = Strict
    real_fal = E.fal_on
    E.fal_on = lambda st_: True
    try:
        world(E, stakes=(10, 10, 10, 10)); slate(E, [4, 3, 2, 1], [0.2, 0.2, 0.2, 9])
        E.FaShareGuard = Strict
        on = run(E, True)
        world(E, stakes=(10, 10, 10, 10)); slate(E, [4, 3, 2, 1], [0.2, 0.2, 0.2, 9])
        off = run(E, False)
    finally:
        E.FaShareGuard = real_g
        E.fal_on = real_fal
    ok("H6 a bet the guard refuses at normal size stays refused when the slate shrinks it (on = off)", (on[0] is None and off[0] is None) or (on[0] and off[0] and on[0]["ids"] == off[0]["ids"]), (on[0], off[0]))


def g_source():
    src = open("wahome/engine.py", encoding="utf-8").read()
    lo = src.index("# ---- slate PR 3b: the LIVE weekly-slate feed")
    hi = src.index("# ---- paper shadows, part 1")
    block = src[lo:hi]
    ok("G the feed block never buys, sells, sends an order or touches a cap setting",
       not any(w in block for w in ("requests.", "kalshi_send", "buy_single", "panel_approve", "panel_add", "panel_exec", "choose_panel(", "_fa_update", "fa_set(", "save_json(", "CFG[")))
    ok("G the feed block writes only its own log table", all(n.startswith("slate_feed_log") for n in re.findall(r"store_x\(\"(?:insert into|create (?:table|index) if not exists) (\w+)", block)) and "delete" not in block and "update " not in block.replace("# update", ""))
    for fn in ("choose_panel", "panel_collect", "build_panel", "panel_approve", "panel_add", "_fa_sized", "_fa_loss_fit"):
        m = re.search(r"^def %s\(.*?(?=^\S)" % fn, src, re.S | re.M)
        ok(f"G {fn} never mentions the slate feed", m is not None and "slate_feed" not in m.group(0) and "salloc" not in m.group(0))
    i = src.index("class FaShareGuard")
    ok("G FaShareGuard never mentions the slate feed", "slate_feed" not in src[i:i + 6000].split("\n\n\n")[0])
    m = re.search(r"^def _full_auto_pass\(.*?(?=^def )", src, re.S | re.M)
    refs = [ln.strip() for ln in m.group(0).splitlines() if "slate_feed" in ln or "salloc" in ln]
    ok("G the buy pass mentions the feed in only its known places (call, size, fallback, comparison with the feed-off pass, done, cap)", 3 <= len(refs) <= 16, refs)
    ok("G the pass calls the feed only when the strict switch reads ON", "if slate_feed_on():\n        items, feed = slate_feed_apply(" in m.group(0))
    ok("G the comparison with the feed-off pass is in the buy pass", "slate_feed_off_pass(" in m.group(0) and "tot_on > tot_off" in m.group(0))
    ok("G a slate bet's size goes through the same _fa_sized and _fa_loss_fit and the guard", "_fa_sized(fd[\"n\"]" in m.group(0) and "_fa_loss_fit(s, left)" in m.group(0) and "guard.why(c, s)" in m.group(0))


MUT = (
    ("no re-check after the closing-price veto", 'if on2 > off2 + 1e-9:', 'if False:'),
    ("no comparison with the feed-off pass", 'if tot_on > tot_off + 1e-9:', 'if False:'),
    ("no $2 floor on shrunk sizes", 'max(min(PANEL_OWN_MIN, n0), min(math.floor(n0 * f * 100 + 1e-9) / 100, OWN_MAX, n0 * SLATE_FEED["hi"]))', 'min(math.floor(n0 * f * 100 + 1e-9) / 100, OWN_MAX, n0 * SLATE_FEED["hi"])'),
    ("the caution brake ignored", 'if level != 0 or isinstance(level, bool):', 'if False:'),
    ("the autopilot multiple ignored", 'if isinstance(mult, bool) or not isinstance(mult, (int, float)) or mult != 1:', 'if False:'),
    ("the feed's sizes learned from", 'if fdx and abs(fdx["n"] - n0) > 0.004 and not fdx.get("fell_back") and not fdx.get("reverted"):', 'if False:'),
    ("the kill switch ignored", 'return kill_allows("slate_feed_off") is True', 'return True'),
    ("unreadable settings let the feed run", 'return kill_allows("slate_feed_off") is True', 'return kill_allows("slate_feed_off") is not False'),
    ("the share ignored (every picked bet fed in a collecting league)", 'if salloc_in_share(lg, tks, shares[lg]):', 'if True:'),
    ("an unproven league fed in full", 'shares[lg] = 1.0 if verdicts[lg] == "QUALIFIES" else salloc_share(lg, now)', 'shares[lg] = 1.0'),
    ("the Pi allowed", 'if role_backup() or ROLE_BACKUP:', 'if False:'),
    ("Pause ignored", 'if paused or (TRADING_PAUSED and TRADING_PAUSED()) or trading_paused():', 'if False:'),
    ("Full auto off ignored", 'if not isinstance(st, dict) or st.get("on") is not True:', 'if False:'),
    ("brakes and blockers ignored", 'if not isinstance(v, dict) or v.get("blockers") or v.get("brake"):', 'if False:'),
    ("stale slate accepted", 'or not 0 <= now - ran <= SLATE_FEED["stale"]:', 'or False:'),
    ("sizes not brought back under the normal total", 'if sum(fed.values()) > sum(norms.values()) + 1e-9:             # never', 'if False:             # never'),
    ("sizes unclamped below", 'min(max(match[i][0]["share_pct"] / mean_share, SLATE_FEED["lo"]), SLATE_FEED["hi"])', 'match[i][0]["share_pct"] / mean_share'),
    ("the size is not dropped when a check fails", 'if w2 or not (s2 >= PANEL_OWN_MIN and s2 <= room + 0.01 and s2 <= free + 0.01):', 'if False:'),
    ("a slate pick with no panel bet is added", 'items, feed = slate_feed_apply(st, v, items, real, paused, may_trade, now, log, level=caut["level"], mult=mult)', 'items, feed = slate_feed_apply(st, v, items, real, paused, may_trade, now, log, level=caut["level"], mult=mult); items = items + [dict(items[0], id="ghost-1", legs=[{"ticker": "KXNFLGAME-26DEC06G77XX-H7"}])]'),
)


def battery(M):
    """Each line is True when the feed behaved safely."""
    out = {}
    st = (10, 10, 10, 10)
    GATE["v"] = "QUALIFIES"

    def go(flag, ver=None, pre=None, **kw):
        world(M, stakes=kw.pop("stakes", st), **kw); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
        if pre:
            pre()
        return run(M, flag)
    base = go(False, max_open=2)
    out["off_is_off"] = go(False, max_open=2)[0]["ids"] == base[0]["ids"]
    M.CFG["slate_feed_off"] = "yes"
    out["typo_off"] = go("yes", max_open=2)[0]["ids"] == base[0]["ids"]
    for v in ("FAILS", "COLLECTING"):
        GATE["v"] = v
        out["gate_" + v] = go(True, max_open=2)[0]["ids"] == base[0]["ids"]
    GATE["v"] = "QUALIFIES"
    out["pi"] = (lambda r: r[0] is None or r[0]["ids"] == base[0]["ids"])(go(True, max_open=2, pre=lambda: setattr(M, "ROLE_BACKUP", True)))
    M.ROLE_BACKUP = False
    out["pause"] = (lambda r: r[0] is None)(go(True, max_open=2, pre=lambda: setattr(M, "TRADING_PAUSED", lambda: True)))
    M.TRADING_PAUSED = None
    out["stale"] = go(True, max_open=2, pre=lambda: M.SALLOC.update(ran=time.time() - 3000))[0]["ids"] == base[0]["ids"]
    r = go(True, max_open=2)
    out["on_works"] = r[0] is not None and r[0]["ids"] != base[0]["ids"]
    r = go(True, cap=25, stakes=(10, 10, 10, 10))
    out["cap"] = sum(r[1].values()) <= 25 + 1e-6
    M.CFG["slate_feed_off"] = True
    world(M, stakes=(10, 10), n=2, cap=12); slate(M, [1, 2], [8, 2])
    r = run(M, True)
    out["room_fallback"] = sorted(r[1].values()) == [10.0]
    world(M, stakes=(10, 10, 10, 10)); slate(M, [1, 2, 3, 4], [5, 5, 5, 0.1])
    M.CFG["slate_feed_off"] = False
    items = M.panel_get("real")["items"]
    o, f = M.slate_feed_apply(M.fa_state(), dict(M.fa_check(M.fa_state(), now=time.time()), blockers=[], brake=None), items, M.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    out["sizes_bounded"] = bool(f) and any(abs(x["n"] - x["normal"]) > 0.004 for x in f.values()) and sum(x["n"] for x in f.values()) <= sum(x["normal"] for x in f.values()) + 1e-6 and all(
        0.5 * x["normal"] - 0.011 <= x["n"] <= 1.25 * x["normal"] + 1e-6 for x in f.values())
    world(M, stakes=st, max_open=30); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
    r = run(M, True)
    out["nothing_added"] = r[0] is not None and set(r[0]["ids"]) <= {c["id"] for c in M.panel_get("real")["items"]} and len(r[0]["ids"]) <= 4
    st0 = M.fa_state()
    v0 = dict(M.fa_check(st0, now=time.time()), blockers=[], brake=None)
    t = time.time()
    M.CFG["slate_feed_off"] = False
    M.SALLOC["ran"] = t
    out["refusal_ok_baseline"] = M.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0) is None
    out["refuse_pause"] = bool(M.slate_feed_refusal(st0, v0, True, True, t, 0, 1.0))
    M.TRADING_PAUSED = lambda: True
    out["refuse_app_pause"] = bool(M.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    M.TRADING_PAUSED = None
    out["refuse_off"] = bool(M.slate_feed_refusal(dict(st0, on=False), v0, False, True, t, 0, 1.0))
    out["refuse_on_junk"] = bool(M.slate_feed_refusal(dict(st0, on="yes"), v0, False, True, t, 0, 1.0))
    out["refuse_blocker"] = bool(M.slate_feed_refusal(st0, dict(v0, blockers=["x"]), False, True, t, 0, 1.0))
    out["refuse_brake"] = bool(M.slate_feed_refusal(st0, dict(v0, brake={"kind": "day"}), False, True, t, 0, 1.0))
    M.ROLE_BACKUP = True
    out["refuse_pi"] = bool(M.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    M.ROLE_BACKUP = False
    M.SALLOC["ran"] = t - 2000
    out["refuse_stale"] = bool(M.slate_feed_refusal(st0, v0, False, True, t, 0, 1.0))
    M.SALLOC["ran"] = t
    M.CFG.pop("slate_feed_off", None)
    out["missing_is_not_killed"] = M.slate_feed_on() is True
    open(M.MAIN_SAVED, "w").write("[1]")
    out["unreadable_is_off"] = M.slate_feed_on() is False
    os.remove(M.MAIN_SAVED)
    # (money review) total never above the feed-off total, only at normal sizing, sizes not learned from
    world(M, n=3, stakes=(3, 10, 10)); slate(M, [3, 2, 1], [0.1, 2.0, 0.9])
    o_ = run(M, False)
    world(M, n=3, stakes=(3, 10, 10)); slate(M, [3, 2, 1], [0.1, 2.0, 0.9])
    n_ = run(M, True)
    out["total_not_above_off"] = sum(n_[1].values()) <= sum(o_[1].values()) + 1e-6 and all(x >= 2.0 - 1e-9 for x in n_[1].values())
    world(M, n=3, stakes=(10, 10, 10), max_open=2); slate(M, [3, 1, 2], [0.2, 3, 3])
    o_ = run(M, False)
    world(M, n=3, stakes=(10, 10, 10), max_open=2); slate(M, [3, 1, 2], [0.2, 3, 3])
    n_ = run(M, True)
    out["dropped_shrunk_total"] = n_[0] is not None and sum(n_[1].values()) <= 20.0 + 1e-6 and len(n_[0]["ids"]) == 2
    world(M, n=3, stakes=(3, 10, 10)); slate(M, [3, 2, 1], [0.1, 2.0, 0.9])
    M.CFG["slate_feed_off"] = False
    st_ = M.fa_state(); v_ = dict(M.fa_check(st_, now=time.time()), blockers=[], brake=None)
    _, f_ = M.slate_feed_apply(st_, v_, M.panel_get("real")["items"], M.panel_get("real"), False, True, time.time(), lambda *a: None, level=0, mult=1.0)
    out["floor_and_resize"] = bool(f_) and all(x["n"] >= 2.0 - 1e-9 for x in f_.values()) and any(abs(x["n"] - x["normal"]) > 0.004 for x in f_.values())
    own = {"a": 12.5}
    M.slate_feed_cap({"a": {"normal": 10.0, "off": 10.0, "n": 12.5}, "b": {"normal": 10.0, "off": 10.0, "n": 5.0}}, ["a"], own)
    out["cap_reverts"] = "a" not in own
    world(M, n=3, stakes=(10, 10, 10), cap=16.67); slate(M, [0, 1, 2], [1, 9, 9])
    o_ = run(M, False)
    world(M, n=3, stakes=(10, 10, 10), cap=16.67); slate(M, [0, 1, 2], [1, 9, 9])
    n_ = run(M, True)
    out["repro_A_spend"] = sum(n_[1].values()) <= sum(o_[1].values()) + 1e-6
    o_ = clv_scene(M, False, True)
    n_ = clv_scene(M, True, True)
    out["repro_clv_fails_open"] = sum(n_[1].values()) <= sum(o_[1].values()) + 1e-6
    world(M, n=3, stakes=(2, 10, 10), max_open=2); slate(M, [2, 1, 0], [5, 5, 5])
    o_ = run(M, False)
    world(M, n=3, stakes=(2, 10, 10), max_open=2); slate(M, [2, 1, 0], [5, 5, 5])
    n_ = run(M, True)
    out["repro_B_spend"] = sum(n_[1].values()) <= sum(o_[1].values()) + 1e-6
    real_m = M.ap_stake_mult
    M.ap_stake_mult = lambda st_, lv: 1.5
    try:
        world(M, stakes=st, max_open=3); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
        a_ = run(M, True)
        world(M, stakes=st, max_open=3); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
        b_ = run(M, False)
    finally:
        M.ap_stake_mult = real_m
    out["mult_above_one_off"] = a_[0] is not None and b_[0] is not None and a_[1] == b_[1] and a_[0]["ids"] == b_[0]["ids"]
    real_c = M.fa_check
    def cautious(st_, **k):
        v_ = real_c(st_, **k)
        return dict(v_, caution=dict(v_["caution"], level=1)) if isinstance(v_, dict) and isinstance(v_.get("caution"), dict) else v_
    M.fa_check = cautious
    try:
        world(M, stakes=(4, 10, 10, 10), max_open=3); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
        a_ = run(M, True)
        world(M, stakes=(4, 10, 10, 10), max_open=3); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
        b_ = run(M, False)
    finally:
        M.fa_check = real_c
    out["caution_off"] = a_[0] is not None and b_[0] is not None and a_[1] == b_[1]
    world(M, stakes=(10, 10, 10, 10)); slate(M, [4, 3, 2, 1], [1, 1, 1, 9])
    run(M, True)
    out["sizes_not_learned"] = not any(abs(float(r) - 1.0) > 1e-9 for r in (M.fa_state().get("sizes") or {}).values())
    M.CFG["slate_feed_off"] = True
    return out


def g_mutants():
    src = open("wahome/engine.py", encoding="utf-8").read()
    clean = battery(E)
    ok("G the unchanged engine passes the safety battery", all(clean.values()), clean)
    for i, (name, old, new) in enumerate(MUT):
        if src.count(old) != 1:
            ok(f"G mutant '{name}': target found once", False, src.count(old)); continue
        p = os.path.join(tempfile.mkdtemp(), "mut.py")
        open(p, "w").write(src.replace(old, new))
        try:
            got = battery(load(p, f"M{i}"))
            ok(f"G mutant '{name}' is caught", not all(got.values()), got)
        except Exception:
            ok(f"G mutant '{name}' is caught (it broke the engine)", True)


for nm, fn in (("A", a_switch), ("B", b_off_identical), ("C", c_on), ("D", d_only_when_qualifies), ("E", e_never_adds_or_lifts), ("E2", e2_spend_never_above_off), ("E3", e3_veto_fails_open), ("F", f_log), ("H", h_money_review), ("G", g_source), ("G2", g_mutants)):
    section(nm, fn)
