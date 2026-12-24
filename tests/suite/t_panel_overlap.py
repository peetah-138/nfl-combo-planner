# CHECK: group=engine
# The panel's own auto-buy respects the overlap guard (issue #374, the other half after standing orders). A real panel
# bet is NOT bought on a game that already has overlap_n open bets or overlap_pct of the sizing base at risk (same
# Settings switch and numbers as killer deals); the bet being checked never counts against itself; unreadable open bets
# or balance = it waits (never bought, tried next pass). Stricter only: switch off, paper mode and a game below the line
# behave as before. Fakes only: no network, no orders.
import os, time, tempfile, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
BOUGHT = []
ACCT = {"bets": [], "pos": [], "bets_err": None, "pos_err": None, "balance": 500.0, "reads": 0}


def fake_cap_bets(now=None):
    if ACCT["bets_err"]:
        raise ACCT["bets_err"]
    return list(ACCT["bets"])


def fake_positions():
    ACCT["reads"] += 1
    if ACCT["pos_err"]:
        raise ACCT["pos_err"]
    return list(ACCT["pos"])




def prep(path):
    """The engine at `path`, loaded and wired to the fakes (the real one, or a mutant of it)."""
    spec = importlib.util.spec_from_file_location("E", path); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    E.injury_note = lambda code, *teams, hours=48: ([], False)
    import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
    E.MAIN_SAVED = os.path.join(E.HERE, "no_shared_settings.json")
    E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
    E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
    E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
    E.account_events = lambda *a, **k: set()
    E.kalshi_send = lambda *a, **k: {}
    E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
    E.buy_single = lambda t, n, px: (BOUGHT.append((t, n, px)) or (n, None))
    E.CFG.update(overlap_guard=True, overlap_n=2, overlap_pct=8)
    E.store_x("create table if not exists killer(ts real, kind text, legs text, picks text, mode text, status text, "
              "stake real, pays real, pct real, why text, outcome text)")
    E.store_x("create table if not exists maker(ts real, ticker text, pick text, mode text, price real, n int, fair real, "
              "status text, order_id text, filled real, outcome text, updated real, kick real, why text)")

    E.cap_bets = fake_cap_bets
    E._positions_strict = fake_positions
    return E


E = prep("wahome/engine.py")
GA, GB = "KXNBAGAME-26NOV23AAABBB", "KXNBAGAME-26NOV23CCCDDD"


def combo(tickers, cost):
    return {"status": "pending", "cost": cost, "legs": [{"ticker": t, "event": t.rsplit("-", 1)[0]} for t in tickers]}


def pos(t, cost):
    return {"ticker": t, "position_fp": "3.00", "market_exposure_dollars": f"{cost:.2f}"}


def mk(t, ev, k):
    l = {"ticker": t, "event": ev, "pick": t, "p": 0.50, "fair": 0.60}
    E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(k))
    return E._cand("single", "nba", [l], 0.60, 0.1, "w", price=0.50)


def setup(cands, bets=(), pos_=(), balance=500.0):
    ACCT.update(bets=list(bets), pos=list(pos_), bets_err=None, pos_err=None, balance=balance, reads=0)
    E.ACCT_CACHE.update(at=time.time(), value=(list(bets), balance, "test"))
    E.store_x("delete from panel", ())
    for t in ("killer", "maker"):
        E.store_x(f"delete from {t}")
    E.PANEL_POOL.clear(); E.PANEL_POOL["nba"] = (time.time(), cands)
    BOUGHT.clear()
    p = E.build_panel(); E.panel_save_draft(p, "real")
    E.panel_approve(None, "all", at=p["at"])


def items():
    return {c["id"]: c for c in E.panel_get("real")["items"]}


def safe(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def t_at_line():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A], bets=[combo([GA + "-AAA", GB + "-CCC"], 4.0), combo([GA + "-BBB"], 3.0)])
    out = E.panel_exec()
    st = items()[A["id"]]
    ok("panel bet on a game with 2 open bets: not bought", not BOUGHT and st["state"] == "skipped")
    ok("...with plain words and no dollar figure on the card or in the message",
       "enough riding on this game" in st["note"] and "$" not in st["note"] and not any("$" in x for x in out))


def t_pct_line():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A])
    base = E._overlap_base()
    setup([A], pos_=[pos(GA + "-BBB", round(base * 0.08 + 0.5, 2))])
    E.panel_exec()
    ok("panel bet on a game with 8%+ of the base at risk: not bought", not BOUGHT and items()[A["id"]]["state"] == "skipped")


def t_unreadable():
    for name, fn in (("combos unreadable", lambda: ACCT.update(bets_err=E.CapUnknown("no read"))),
                     ("positions unreadable", lambda: ACCT.update(pos_err=RuntimeError("429"))),
                     ("no balance", lambda: E.ACCT_CACHE.update(value=([], None, "test")))):
        A = mk(GA + "-AAA", GA, now + 9 * 3600)
        setup([A])
        fn()
        E.panel_exec()
        c = items()[A["id"]]
        ok(f"panel bet, {name}: not bought, waits for the next pass", not BOUGHT and c["state"] == "scheduled" and c.get("hold") in ("bets", "balance"))
    ACCT.update(bets_err=None, pos_err=None)
    E.ACCT_CACHE.update(at=time.time(), value=([], 500.0, "test"))
    E.panel_exec()
    ok("...and is bought on a later pass once the bets read again", len(BOUGHT) == 1 and items()[A["id"]]["state"] == "bought")


def t_one_failed_read_per_pass():
    A = mk(GA + "-AAA", GA, now + 9 * 3600); B = mk(GB + "-CCC", GB, now + 10 * 3600)
    setup([A, B])
    ACCT.update(pos_err=RuntimeError("down"), reads=0)
    E.panel_exec()
    ok("two bets, positions down: both wait and the account was read once, not per bet", not BOUGHT and ACCT["reads"] == 1)


def t_unchanged():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A])
    E.panel_exec()
    ok("clear game: bought as before (the bet doesn't count against itself)", len(BOUGHT) == 1 and items()[A["id"]]["state"] == "bought")
    A = mk(GA + "-AAA", GA, now + 9 * 3600); B = mk(GB + "-CCC", GB, now + 10 * 3600)
    setup([A, B], bets=[combo([GA + "-AAA", GB + "-CCC"], 4.0)])
    E.panel_exec()
    ok("one open bet on the game (under the line), another panel bet waiting: both bought as before", len(BOUGHT) == 2)
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A], bets=[combo([GA + "-AAA", GB + "-CCC"], 4.0), combo([GA + "-BBB"], 3.0)])
    E.CFG["overlap_guard"] = False
    try:
        E.panel_exec()
        ok("switch off: a game at the line is bought as before", len(BOUGHT) == 1)
    finally:
        E.CFG["overlap_guard"] = True
    setup([A], bets=[combo([GA + "-AAA", GB + "-CCC"], 4.0), combo([GA + "-BBB"], 3.0)])
    E.panel_exec()
    ok("at the line with the switch on is still blocked (control)", not BOUGHT)


def t_stays_out():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A], bets=[combo([GA + "-AAA", GB + "-CCC"], 4.0), combo([GA + "-BBB"], 3.0)])
    E.panel_exec()
    real = E.panel_get("real")
    ok("an overlap skip is not offered again as an extra", E._extras_filter([A], real) == [])
    ACCT.update(bets=[])
    E.panel_save_draft(dict(real, items=[A]), "extra")
    E.panel_add([A["id"]], "extra")
    ok("...and can't be added back today", items()[A["id"]]["state"] == "skipped" and not BOUGHT)
    r = E.panel_reprice(A["id"])
    ok("...and a fresh price agrees with the skip", r["ok"] and r["would"] is False and "enough riding on this game" in r["why"])


def t_siblings():
    A = mk(GA + "-AAA", GA, now + 9 * 3600); B = mk(GA + "-BBB", GA, now + 9 * 3600)
    setup([A], bets=[combo([GA + "-CCC"], 2.0)])
    E._set_items(E._panel_day(), "real", {B["id"]: dict(B, state="scheduled", _new=True)})
    E.panel_exec()
    c = items()
    ok("one open bet + two waiting panel bets on a game: the first is bought, the second skipped",
       len(BOUGHT) == 1 and c[A["id"]]["state"] == "bought" and c[B["id"]]["state"] == "skipped")


def t_long_unread():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    setup([A])
    ACCT.update(pos_err=RuntimeError("down"))
    E.PANEL_UNREAD_TOLD["day"] = ""
    first = E.panel_exec()
    E._set_items(E._panel_day(), "real", {A["id"]: {"bets_since": time.time() - E.PANEL_UNREAD_AFTER - 1}})
    second, third = E.panel_exec(), E.panel_exec()
    ok("reads failing for a while: told once, not at first and not again",
       not first and len(second) == 1 and "couldn't be checked" in second[0] and not third)
    E._set_items(E._panel_day(), "real", {A["id"]: {"hold": "bets", "bets_since": None}})
    E.panel_exec()
    ok("...a hold set without a start time gets one", items()[A["id"]].get("bets_since"))
    out = E.panel_exec(paused=True)
    ok("...the unread note goes when the hold changes", items()[A["id"]]["hold"] == "paused" and not items()[A["id"]]["note"])
    E._set_items(E._panel_day(), "real", {A["id"]: {"hold": "bets", "kick": time.time() + 60}})
    keep = E._start_ok
    E._start_ok = lambda *a, **k: False
    try:
        out = E.panel_exec()
    finally:
        E._start_ok = keep
    ok("...and a game starting while unread is skipped with that reason",
       "couldn't be checked" in items()[A["id"]]["note"] and any("couldn't be checked" in x for x in out) and not BOUGHT)


def t_add_anyway():
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    held = [combo([GA + "-CCC"], 4.0), combo([GA + "-DDD"], 3.0)]
    key = E.overlap_key(GA)

    def extras(cands):
        setup([])
        E.PANEL_POOL["nba"] = (time.time(), cands)
        ACCT.update(bets=list(held))
        E.panel_save_draft(dict(E.panel_get("real"), items=[dict(c, stake=5.0) for c in cands]), "extra")

    extras([A])
    E.panel_add([A["id"]], "extra", allow=[key]); E.panel_exec()
    ok("Add anyway on an extra: bought on a game at the line", len(BOUGHT) == 1 and items()[A["id"]]["state"] == "bought")
    extras([A])
    E.panel_add([A["id"]], "extra"); E.panel_exec()
    ok("...without the tap it is skipped", not BOUGHT and items()[A["id"]]["state"] == "skipped")
    extras([A])
    E.panel_add([A["id"]], "extra", allow=[key])
    ACCT.update(bets=held + [combo([GA + "-EEE"], 2.0)]); E.panel_exec()
    ok("...more landing on the game after the tap: skipped", not BOUGHT and items()[A["id"]]["state"] == "skipped")
    T = mk(GA + "TOT-AAA", GA + "TOT", now + 9 * 3600)
    T["legs"][0].update(ticker=GA.replace("GAME", "TOTAL") + "-200", event=GA.replace("GAME", "TOTAL"))
    T["id"] = "single:total"
    E.KICKOFF[T["legs"][0]["event"]] = E.KICKOFF[GA]
    extras([A, T])
    E.panel_add([A["id"], T["id"]], "extra", allow=[key]); E.panel_exec()
    ok("...a winner and a total added on that game in one tap: both bought",
       len(BOUGHT) == 2 and all(c["state"] == "bought" for c in items().values()))
    extras([A, T])
    E.panel_add([A["id"], T["id"]], "extra", allow=[key])
    E._set_items(E._panel_day(), "real", {A["id"]: {"buy_at": now + 999}})
    E.panel_exec()
    E._set_items(E._panel_day(), "real", {A["id"]: {"buy_at": 0}})
    E.panel_exec()
    ok("...and both still go when the later one is bought first",
       len(BOUGHT) == 2 and all(c["state"] == "bought" for c in items().values()))
    a1 = E._over_allowance({"g": [2, 7.0, ["x"]]}, [{"id": "x", "state": "bought", "stake": 100.0, "filled": 20, "paid": 0.5}])
    ok("...a part-filled bet counts at what it cost", a1["g"] == [3, 17.0])
    extras([A, T])
    E.panel_add([A["id"]], "extra", allow=[key])
    E._set_items(E._panel_day(), "real", {A["id"]: {"state": "buying", "buy_started": time.time()}})
    E.panel_save_draft(dict(E.panel_get("real"), items=[dict(T, stake=5.0)]), "extra")
    E.panel_add([T["id"]], "extra", allow=[key])
    ok("...nothing is added on a game while an order on it is out", T["id"] not in items())
    extras([A, T])
    E.panel_add([A["id"], T["id"]], "extra", allow=[key])
    E._set_items(E._panel_day(), "real", {A["id"]: {"state": "scheduled", "buy_at": now + 999}})
    ACCT.update(bets=held + [combo([GA + "-EEE"], 2.0)]); E.panel_exec()
    ok("...one still waiting doesn't make room for something that landed after the tap",
       not BOUGHT and items()[T["id"]]["state"] == "skipped")
    extras([A])
    ACCT.update(pos_err=RuntimeError("down"))
    r = E.panel_add([A["id"]], "extra", allow=[key])
    ok("...bets unreadable at the tap: nothing added, and it says so", r[0] is False and "open bets" in r[1] and A["id"] not in items())
    ACCT.update(pos_err=None)


def t_reads_once_per_pass():
    """Post-release-214 hardening: a pass reads the positions once while the reads succeed (not once per bet), and again
    after it may have placed an order (a bought bet changes what is open)."""
    A = mk(GA + "-AAA", GA, now + 9 * 3600); B = mk(GB + "-CCC", GB, now + 10 * 3600)
    lines = [combo([GA + "-AAA", GB + "-CCC"], 4.0), combo([GA + "-BBB", GB + "-DDD"], 3.0)]
    setup([A, B], bets=lines)
    ACCT["reads"] = 0
    E.panel_exec()
    c = items()
    ok("two bets, both games at the line, reads fine: both skipped on ONE positions read", ACCT["reads"] == 1
       and c[A["id"]]["state"] == "skipped" and c[B["id"]]["state"] == "skipped" and not BOUGHT)
    setup([A, B])
    ACCT["reads"] = 0
    E.panel_exec()
    ok("two clear bets: both bought, and the positions were read again after the first buy (2 reads, not 1)",
       len(BOUGHT) == 2 and ACCT["reads"] == 2)
    E.panel_exec()
    ok("...a later pass reads afresh (the memo never outlives a pass)", ACCT["reads"] == 2)   # nothing left to buy: no read at all
    setup([A, B], bets=lines)
    E.panel_exec()
    ACCT["reads"] = 0
    ACCT.update(bets=[])
    E._set_items(E._panel_day(), "real", {A["id"]: {"state": "scheduled", "overlap": None}})
    E.panel_exec()
    ok("...and a bet put back to waiting is checked on a fresh read next pass (1 read, now clear, bought)",
       ACCT["reads"] == 1 and items()[A["id"]]["state"] == "bought")


def t_widen_only_added_games():
    """#1404 follow-up: a later add's tap never widens an earlier bet's saved Add anyway on a game it did not add a bet on."""
    A = mk(GA + "-AAA", GA, now + 9 * 3600)
    T = mk(GA + "TOT-AAA", GA + "TOT", now + 9 * 3600)
    T["legs"][0].update(ticker=GA.replace("GAME", "TOTAL") + "-200", event=GA.replace("GAME", "TOTAL"))
    T["id"] = "single:total"
    E.KICKOFF[T["legs"][0]["event"]] = E.KICKOFF[GA]
    C = mk(GB + "-CCC", GB, now + 10 * 3600)
    key = E.overlap_key(GA)
    setup([])
    ACCT.update(bets=[combo([GA + "-CCC"], 4.0), combo([GA + "-DDD"], 3.0)])

    def add(c, allow):
        E.panel_save_draft(dict(E.panel_get("real"), items=[dict(c, stake=5.0)]), "extra")
        return E.panel_add([c["id"]], "extra", allow=allow)
    add(A, [key])
    add(T, None)
    add(C, [key])
    it = items()
    ok("a later add on another game, tapping Add anyway for the first game: all three are waiting",
       all(it.get(c["id"], {}).get("state") == "scheduled" for c in (A, T, C)))
    ok("...and the first bet's saved list is not widened with the bet added without a tap", it[A["id"]]["over_ok"][key][2] == [])


for n, f in (("add_anyway", t_add_anyway), ("stays_out", t_stays_out), ("siblings", t_siblings), ("long_unread", t_long_unread), ("at_line", t_at_line), ("pct_line", t_pct_line), ("unreadable", t_unreadable),
             ("one_read", t_one_failed_read_per_pass), ("unchanged", t_unchanged), ("reads_once", t_reads_once_per_pass),
             ("widen", t_widen_only_added_games)):
    safe(n, f)

# ---- mutants: each change above must be caught (a test that still passes with the change undone proves nothing)
SRC = open("wahome/engine.py", encoding="utf-8").read()


def mutant(label, old, new, fn):
    global E
    assert SRC.count(old) == 1, label
    real = E
    d = tempfile.mkdtemp()
    path = os.path.join(d, "mut_engine.py")
    open(path, "w", encoding="utf-8").write(SRC.replace(old, new))
    E = prep(path)
    caught, orig_ok = [], globals()["ok"]
    globals()["ok"] = lambda n, c: caught.append((n, bool(c)))       # collect instead of printing: the mutant must FAIL some check
    try:
        fn()
    except Exception as err:                                        # a crash is not a catch: say so
        globals()["ok"] = orig_ok
        E = real
        ok("MUT " + label + " ran without crashing (" + type(err).__name__ + ")", False)
        return
    finally:
        globals()["ok"] = orig_ok
        E = real
    ok("MUT " + label + " is caught", any(not c for _, c in caught))
    if not any(not c for _, c in caught):
        print("     (checks that still passed:", "; ".join(n for n, _ in caught), ")")


mutant("the positions are read per bet again", "    if hit and time.time() - hit[0] <= POS_MEMO_SECS:", "    if False:", t_reads_once_per_pass)
mutant("no re-read after a buy", "            pass_reads_forget(ov_memo)                      # an order may go out", "            pass                                            # an order may go out", t_reads_once_per_pass)
mutant("widening ignores the games added in this call", "if k not in allowed or k not in added_games:", "if k not in allowed:", t_widen_only_added_games)
