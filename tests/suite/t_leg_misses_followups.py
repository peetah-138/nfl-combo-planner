# CHECK: group=engine
# Follow-ups to the #910 allowed_leg_misses guard (#914): on 2026-12-04 Kalshi opened KXMVECROSSCATEGORY-1MISS-R ("a combo in
# which one leg may miss", size 3-8) with the same games as the all-picks-must-hit collections and no allowed_leg_misses on the
# collection object yet (the field shows from Dec 10), so find_collection kept it as the first of the ties. Checks, with the real
# answer shape of those collections: a collection whose NAME says a leg may miss is never used (find_collection, combo_rules,
# combo_probe), nothing safe left = refuse; a held combo flagged unknown is re-read (bounded, paused on a 429 cooldown) and
# returns to normal after a good read, stays refused while unreadable; separate words for "couldn't read" vs "lets it miss"
# and a loud once-an-hour banner after 5 unreadable refusals in a row; check_combo withdraws its request when a read raises.
# No network, no orders.
import os, sys, tempfile, importlib.util, traceback, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)


def safe(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


E.console_note = lambda *a, **k: None
REAL_WITHDRAW = E.withdraw_rfq
EV = ["KXNFLGAME-26DEC06CINCLE", "KXNFLSPREAD-26DEC06CINCLE", "KXNFLTOTAL-26DEC06CINCLE"]
LEGS = [{"ticker": e + "-X", "event": e, "side": "yes"} for e in EV]


class Resp:
    def __init__(self, data, ok_=True): self.data = data; self.ok = ok_; self.status_code = 200 if ok_ else 429
    def json(self): return self.data
    def raise_for_status(self): pass


def real(ticker, series, title, desc, lo, hi, opened):
    """One of the collections Kalshi answered with for KXNFLGAME-26DEC06CINCLE on 2026-12-04 (fields kept as served)."""
    return {"collection_ticker": ticker, "series_ticker": series, "title": title, "description": desc, "size_min": lo,
            "size_max": hi, "open_date": opened, "close_date": "2026-12-18T07:30:00Z", "is_all_yes": False, "is_ordered": False,
            "is_single_market_per_event": False, "exchange_index": 1, "associated_event_tickers": list(EV) + ["KXNFLTD-26DEC06CINCLE"]}


ALL_YES = "Choose any combination of game stats and props."
TWO = real("KXMVECROSSCATEGORY-2MISS-R", "KXMVECROSSCATEGORY-2MISS", "Two-leg-miss combo",
           "Choose game outcomes for a combo in which two legs may miss.", 4, 8, "2027-01-01T00:00:00Z")
ONE = real("KXMVECROSSCATEGORY-1MISS-R", "KXMVECROSSCATEGORY-1MISS", "One-leg-miss combo",
           "Choose game outcomes for a combo in which one leg may miss.", 3, 8, "2026-12-04T21:45:00Z")
MULTI = real("KXMVESPORTSMULTIGAMEEXTENDED-R", "KXMVESPORTSMULTIGAMEEXTENDED", "What will happen across all games?", ALL_YES, 2, 0, "2026-12-04T17:28:20Z")
SHARD = real("KXMVECROSSCATEGORY-SHARD1-R", "KXMVECROSSCATEGORY-SHARD1", "Will multiple conditions be met?", ALL_YES, 2, 0, "2026-12-04T17:28:20Z")
CROSS = real("KXMVECROSSCATEGORY-R", "KXMVECROSSCATEGORY", "Will multiple conditions be met?", ALL_YES, 2, 0, "2026-12-04T17:28:20Z")
SAFE = {"KXMVESPORTSMULTIGAMEEXTENDED-R", "KXMVECROSSCATEGORY-SHARD1-R", "KXMVECROSSCATEGORY-R"}


def with_collections(colls):
    E.requests.get = lambda url, **k: Resp({"multivariate_contracts": colls})


def finds(colls, legs=LEGS):
    with_collections(colls)
    try:
        return E.find_collection(legs)
    except RuntimeError:
        return None


def t_collections():
    ok("the real 1MISS-R collection carries no allowed_leg_misses (the whole point: the field alone can't catch it)",
       "allowed_leg_misses" not in ONE and not E.allows_misses(ONE))
    for order in ([TWO, ONE, MULTI, SHARD, CROSS], [ONE, TWO, MULTI, SHARD, CROSS], [ONE, CROSS, SHARD, MULTI, TWO], [ONE, CROSS]):
        got = finds(order)
        ok(f"find_collection {[c['collection_ticker'][-12:] for c in order][:2]}...: 3 picks never resolve to a MISS collection",
           got in SAFE and "MISS" not in (got or "MISS"))
    four = LEGS + [{"ticker": "KXNFLTD-26DEC06CINCLE-X", "event": "KXNFLTD-26DEC06CINCLE", "side": "yes"}]
    ok("4 picks (2MISS-R also fits the size): still never a MISS collection",
       finds([TWO, ONE, MULTI, SHARD, CROSS], four) in SAFE and finds([TWO, ONE], four) is None)
    ok("1MISS-R first, CROSSCATEGORY-R second: picks CROSSCATEGORY-R", finds([ONE, CROSS]) == "KXMVECROSSCATEGORY-R")
    ok("prior behaviour among the safe ones: the first of the ties", finds([ONE, MULTI, SHARD, CROSS]) == "KXMVESPORTSMULTIGAMEEXTENDED-R")
    ok("only miss collections left: nothing offered (refuse)", finds([ONE, TWO]) is None and finds([ONE]) is None)
    ok("a collection that says misses only in its title / description is skipped",
       finds([dict(CROSS, collection_ticker="KXMVEX-R", series_ticker="KXMVEX", title="One-leg-miss combo")]) is None
       and finds([dict(CROSS, collection_ticker="KXMVEX-R", series_ticker="KXMVEX", description="a combo in which a leg may miss")]) is None)
    ok("a miss in the ticker only is skipped (any case)", finds([dict(CROSS, title="Plain", description="Plain", collection_ticker="KXMVE-1miss-R")]) is None)
    ok("an ordinary word that merely contains 'miss' (Missouri) is NOT treated as a miss collection",
       finds([dict(CROSS, title="Missouri games", description="Missouri and Mississippi games")]) == "KXMVECROSSCATEGORY-R")
    ok("absent field, no miss in the name: used as before (absent = 0)", finds([CROSS]) == "KXMVECROSSCATEGORY-R")
    ok("a non-zero field still skips it, whatever the name", finds([dict(CROSS, allowed_leg_misses=1)]) is None)
    ok("an unreadable value still skips it", finds([dict(CROSS, allowed_leg_misses="x")]) is None)
    ok("a malformed collection never raises (counts as naming misses)", E.collection_names_misses("junk") is True)

    # MUTATION: without the name skip the same input picks 1MISS-R, so the checks above really depend on it
    real_fn = E.collection_names_misses
    E.collection_names_misses = lambda c: False
    try:
        mutated = finds([ONE, MULTI, SHARD, CROSS])
    finally:
        E.collection_names_misses = real_fn
    ok("MUTATION: with the name skip removed, 1MISS-R is picked (the test would fail)", mutated == "KXMVECROSSCATEGORY-1MISS-R")

    # combo_rules: a 3-8 pick window from the miss collection must not widen the answer
    with_collections([ONE, CROSS])
    got = E.combo_rules(set(EV))
    ok("combo_rules: the miss collection's size window (8) is not used; the safe one's (99) is", got and got[1] == 99 and got[2] == 2)
    with_collections([ONE])
    ok("combo_rules: only a miss collection: nothing allowed", E.combo_rules(set(EV)) == (set(), 0, 2))
    E.collection_names_misses = lambda c: False
    try:
        with_collections([ONE, CROSS])
        mut = E.combo_rules(set(EV))
    finally:
        E.collection_names_misses = real_fn
    ok("MUTATION: combo_rules would take the miss collection's window", mut and mut[1] == 8)

    # combo_probe
    E.line_markets = lambda code: [{"kind": "total", "event_ticker": "KXNFLTOTAL-26DEC06CINCLE"},
                                   {"kind": "spread", "event_ticker": "KXNFLSPREAD-26DEC06CINCLE"}]
    for colls, want in (([ONE], False), ([ONE, CROSS], True)):
        E.PROBE.clear()
        with_collections([dict(c, associated_event_tickers=["KXNFLGAME-26DEC06CINCLE", "KXNFLTOTAL-26DEC06CINCLE",
                                                            "KXNFLSPREAD-26DEC06CINCLE"]) for c in colls])
        got = E.combo_probe("nfl")
        ok(f"combo_probe with {[c['collection_ticker'][-8:] for c in colls]}: total={want}", got["total"] is want and got["spread"] is want)
    E.PROBE.clear()


def t_held():
    # a held combo (cached legs) flagged unknown by a failed buy probe's read
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear(); E.UNKNOWN_READ.clear(); E.ACCT_COOL.update(until=0.0, fails=0)
    held = [{"ticker": "T1", "event": "E1", "side": "yes"}]
    cache = {"MVE-H": held}
    gets = []
    body = {"v": None}                                # None = a 429 (not ok); else the market payload

    def mget(url, **k):
        gets.append(url)
        if body["v"] is None:
            return Resp({}, ok_=False)
        return Resp({"market": dict({"mve_selected_legs": [{"market_ticker": "T1", "event_ticker": "E1"}], "mve_collection_ticker": "C"}, **body["v"])})
    E.requests.get = mget
    E.flag_unknown("MVE-H")
    ok("setup: flagged unknown, so it is refused and a Needs review card", E.combo_has_misses("MVE-H"))
    E.UNKNOWN_RECHECK = 0.0
    got = E.combo_legs("MVE-H", cache)
    ok("a cached held combo is re-read; a 429 leaves it flagged (still refused) and keeps its legs", E.combo_has_misses("MVE-H") and got == held and len(gets) == 1)
    body["v"] = {}
    E.combo_legs("MVE-H", cache)
    ok("a read without the field leaves it flagged (persistent unknown stays refused)", E.combo_has_misses("MVE-H") and "MVE-H" not in E.LEG_MISSES)
    for _ in range(3):
        E.combo_legs("MVE-H", cache)
    ok("... however many times it is read", E.combo_has_misses("MVE-H") and "MVE-H" in E.UNKNOWN_MISSES)
    body["v"] = {"allowed_leg_misses": 0}
    got = E.combo_legs("MVE-H", cache)
    ok("a good read (0) restores it: flag cleared, legs kept, back to normal (hold entry / sell)",
       not E.combo_has_misses("MVE-H") and got == held and "MVE-H" not in E.UNKNOWN_READ)
    n = len(gets)
    E.combo_legs("MVE-H", cache)
    ok("... and a cached, clean combo is not read again", len(gets) == n)
    # a good read that says 1 flags it for real
    E.flag_unknown("MVE-H")
    body["v"] = {"allowed_leg_misses": 1}
    E.combo_legs("MVE-H", cache)
    ok("a good read of 1 turns the unknown flag into a real one (remembered)", "MVE-H" in E.LEG_MISSES and "MVE-H" not in E.UNKNOWN_MISSES
       and cache.get("_misses", {}).get("MVE-H") == 1)
    # bounded: no re-read inside the window, none during a 429 cooldown
    E.LEG_MISSES.clear(); cache.pop("_misses", None); E.UNKNOWN_READ.clear()
    E.UNKNOWN_RECHECK = 60.0
    body["v"] = {}
    E.flag_unknown("MVE-H")
    del gets[:]
    E.combo_legs("MVE-H", cache); E.combo_legs("MVE-H", cache); E.combo_legs("MVE-H", cache)
    ok("re-reads are bounded: one read inside the window, the rest wait", len(gets) == 1 and E.combo_has_misses("MVE-H"))
    E.UNKNOWN_READ.clear(); del gets[:]
    E.ACCT_COOL["until"] = time.monotonic() + 30
    got = E.combo_legs("MVE-H", cache)
    ok("no read at all during Kalshi's slow-down pause; still flagged, legs kept", not gets and got == held and E.combo_has_misses("MVE-H"))
    E.ACCT_COOL.update(until=0.0, fails=0)
    # uncached unknown: a short negative cache instead of a re-fetch on every account refresh
    E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear(); del gets[:]
    fresh = {}
    got1 = E.combo_legs("MVE-N", fresh)
    got2 = E.combo_legs("MVE-N", fresh)
    ok("a combo with the field missing is read once per window, not every refresh; still unknown, legs returned both times",
       len(gets) == 1 and got1 and got1 == got2 and "MVE-N" in E.UNKNOWN_MISSES and "MVE-N" not in fresh)
    E.UNKNOWN_RECHECK = 0.0
    E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear()


def t_words_and_banner():
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
    E.withdraw_rfq = lambda *a, **k: True
    E.UNKNOWN_MISSES.add("MVE-U")
    unk = E.misses_refusal("MVE-U")
    mis = E.misses_refusal("MVE-M")
    ok("an unreadable field and a real 'lets it miss' have different refusal text", unk["error"] != mis["error"]
       and "couldn't read" in unk["error"].lower() and "lets this combo miss" in mis["error"])
    ok("... both still carry misses=True (callers refuse), and unknown says so", unk["misses"] and mis["misses"] and unk.get("unknown") and not mis.get("unknown"))
    ok("an unreadable one is not pinned as a real miss", "MVE-U" not in E.LEG_MISSES and "MVE-M" in E.LEG_MISSES)
    ok("Needs review words differ and both say the Kalshi app can still sell it",
       E.misses_words("MVE-U") == E.UNKNOWN_WORDS and E.misses_words("MVE-M") == E.MISSES_WORDS
       and E.UNKNOWN_WORDS != E.MISSES_WORDS and "You can still sell it in the Kalshi app" in E.UNKNOWN_WORDS
       and "You can still sell it in the Kalshi app" in E.MISSES_WORDS)
    ok("the account's copy of an unreadable one carries a flag too: it still gets the 'couldn't read' words",
       E.misses_words("MVE-U", True) == E.UNKNOWN_WORDS)
    ok("a bet flagged by the account for a real miss (or one not in either set) gets the 'lets it miss' words",
       E.misses_words("MVE-M", True) == E.MISSES_WORDS and E.misses_words("MVE-Z", True) == E.MISSES_WORDS)

    # banner after 5 unreadable refusals in a row, once an hour
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
    told = []
    E.MISSES_HOOK = told.append
    E.UNKNOWN_STREAK.update(n=0, told=None)
    prints = []
    real_print = print
    import builtins
    def grab(*a, **k): prints.append(" ".join(str(x) for x in a))
    state = {"v": None}                                # None = the market read raises

    def mget(url, **k):
        if state["v"] is None:
            raise E.requests.RequestException("down")
        return Resp({"market": {"allowed_leg_misses": state["v"]}})
    E.requests.get = mget
    builtins.print = grab
    try:
        for i in range(4):
            E.combo_market_refused(f"MVE-B{i}")
        no_banner_yet = not told and not any(p.startswith("!!") for p in prints)
        E.combo_market_refused("MVE-B4")
        for i in range(5, 12):
            E.combo_market_refused(f"MVE-B{i}")
    finally:
        builtins.print = real_print
    for _ in range(50):
        if told: break
        time.sleep(0.05)
    ok("4 unreadable refusals: no banner yet", no_banner_yet)
    ok("the 5th raises one console line and one push, and no more inside the hour",
       len(told) == 1 and told[0] == 5 and sum(p.startswith("!!") for p in prints) == 1)
    state["v"] = 0
    ok("a good read resets the streak", E.combo_market_refused("MVE-OK") is False and E.UNKNOWN_STREAK["n"] == 0)
    state["v"] = None
    E.UNKNOWN_STREAK["told"] -= 3601
    builtins.print = grab
    try:
        for i in range(5):
            E.combo_market_refused(f"MVE-C{i}")
    finally:
        builtins.print = real_print
    for _ in range(50):
        if len(told) > 1: break
        time.sleep(0.05)
    ok("an hour later the banner can go again", len(told) == 2)
    E.MISSES_HOOK = None
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()

    # the watcher's push: wired to the engine hook, plain words, no dollar amounts
    src = open("wtest/combo_watcher.py").read()
    ok("the watcher wires every engine copy to the hook", "E.MISSES_HOOK = misses_alert" in src)
    tmp = tempfile.mkdtemp()
    os.environ["COMBOWATCH_HOME"] = tmp
    sys.argv = ["combo_watcher.py"]
    wspec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
    W = importlib.util.module_from_spec(wspec); wspec.loader.exec_module(W)
    pushed = []
    W.push = lambda conf, msg, **k: pushed.append(msg)
    W.log = lambda *a: None
    ok("misses_alert: a push when a topic is set", W.misses_alert(5, {"topic": "t", "secret": "s"}) and len(pushed) == 1
       and "5 times" in pushed[0] and "$" not in pushed[0])
    ok("misses_alert: no topic (the web app's copy) = logged only", not W.misses_alert(5, None) and len(pushed) == 1)


def t_check_combo_withdraws():
    E.withdraw_rfq = REAL_WITHDRAW
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
    E.requests.get = lambda url, **k: Resp({"market": {"mve_selected_legs": [{"market_ticker": "T1", "event_ticker": "E1"}],
                                                       "mve_collection_ticker": "C", "allowed_leg_misses": 0,
                                                       "yes_ask_dollars": "0.50", "yes_bid_dollars": "0.48"}})
    E.can_trade = lambda: True
    E.clear_my_rfqs = lambda *a, **k: None
    E.time.sleep = lambda s: None
    sent = []

    def send(method, path, body=None, params=None):
        sent.append((method, path))
        if method == "POST" and path == "/communications/rfqs":
            return {"id": "rfqX"}
        if method == "GET" and path == "/communications/quotes":
            raise RuntimeError("quote read failed")
        return {}
    E.kalshi_send = send
    out = E.check_combo("KXMVE-W")
    ok("check_combo: a raised quote read still withdraws our request", ("DELETE", "/communications/rfqs/rfqX") in sent)
    ok("... and the page still gets a plain answer (quote_error), nothing priced", "quote_error" in out and not out.get("pays"))
    del sent[:]

    def send_ok(method, path, body=None, params=None):
        sent.append((method, path))
        if method == "POST" and path == "/communications/rfqs":
            return {"id": "rfqY"}
        if method == "GET" and path == "/communications/quotes":
            return {"quotes": [{"id": "q", "status": "open", "no_bid_dollars": "0.40"}]}
        return {}
    E.kalshi_send = send_ok
    E.check_combo("KXMVE-W2")
    ok("check_combo: a normal read withdraws exactly once", sent.count(("DELETE", "/communications/rfqs/rfqY")) == 1)


for n, f in (("collections", t_collections), ("held", t_held), ("words_and_banner", t_words_and_banner),
             ("check_combo_withdraws", t_check_combo_withdraws)):
    safe(n, f)
