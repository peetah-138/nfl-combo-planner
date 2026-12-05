# CHECK: group=engine
# Fail closed on combos that allow missed picks (issue #910, Kalshi changes #899/#903). Kalshi's collections, markets, RFQs and
# quotes now carry `allowed_leg_misses` (0 today). The engine prices, buys, values and settles a combo as "every pick must
# hit", so a combo that allows a miss is refused. Fakes use Kalshi's REAL answer shapes: the create-market answer holds only
# `market_ticker` (plus a `market` payload only when asked), the create-RFQ answer is just {id}, quotes lack the field, and
# only GET /markets/{t} carries it. A combo market with no readable field is unknown and refused. No network, no orders.
import os, tempfile, importlib.util, traceback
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
LEGS = [{"ticker": "KXNBAGAME-26NOV23AAABBB-A", "event": "KXNBAGAME-26NOV23AAABBB", "side": "yes"},
        {"ticker": "KXNBAGAME-26NOV23CCCDDD-C", "event": "KXNBAGAME-26NOV23CCCDDD", "side": "yes"}]


class Resp:
    def __init__(self, data): self.data = data; self.ok = True; self.status_code = 200
    def json(self): return self.data
    def raise_for_status(self): pass


def coll(name, **extra):
    d = {"collection_ticker": name, "size_min": 2, "size_max": 5,
         "associated_event_tickers": [l["event"] for l in LEGS]}
    d.update(extra)
    return d


def with_collections(colls):
    E.requests.get = lambda url, **k: Resp({"multivariate_contracts": colls})


def t_leg_misses():
    r = E.leg_misses
    ok("absent = 0", r({}) == 0 and r({"allowed_leg_misses": None}) == 0)
    ok("0 and 0.0 = 0", r({"allowed_leg_misses": 0}) == 0 and r({"allowed_leg_misses": "0"}) == 0)
    ok("a whole number > 0 is read", r({"allowed_leg_misses": 1}) == 1 and r({"allowed_leg_misses": "2"}) == 2)
    ok("nested market / quote objects are read", r({"market": {"allowed_leg_misses": 1}}) == 1
       and r({"quote": {"allowed_leg_misses": 1}}) == 1)
    for bad in ("x", -1, 1.5, True, [], {}, float("nan")):
        ok(f"unreadable value {bad!r} is refused (None), never 0", r({"allowed_leg_misses": bad}) is None)
    ok("allows_misses: 0 / absent no, >0 and junk yes", not E.allows_misses({}) and not E.allows_misses({"allowed_leg_misses": 0})
       and E.allows_misses({"allowed_leg_misses": 1}) and E.allows_misses({"allowed_leg_misses": "x"}))
    m = E.market_misses
    ok("market_misses: absent / null on a combo market is unknown (None)", m({}) is None and m({"allowed_leg_misses": None}) is None
       and m({"market": {}}) is None and m(None) is None)
    ok("market_misses: 0 and >0 read, junk is unknown", m({"allowed_leg_misses": 0}) == 0 and m({"allowed_leg_misses": 2}) == 2
       and m({"allowed_leg_misses": "x"}) is None and m({"market": {"allowed_leg_misses": 1}}) == 1)


def t_find_collection():
    with_collections([coll("GOOD")])
    ok("absent field: collection is used as before", E.find_collection(LEGS) == "GOOD")
    with_collections([coll("GOOD", allowed_leg_misses=0)])
    ok("0: collection is used as before", E.find_collection(LEGS) == "GOOD")
    with_collections([coll("MISS", allowed_leg_misses=1), coll("GOOD")])
    ok("a collection with misses is skipped, the other is picked", E.find_collection(LEGS) == "GOOD")
    with_collections([coll("MISS", allowed_leg_misses=1)])
    try:
        E.find_collection(LEGS); raised = False
    except RuntimeError:
        raised = True
    ok("only a collection with misses: nothing offered (raises)", raised)
    for bad in ("x", -1, 1.5, True):
        with_collections([coll("BAD", allowed_leg_misses=bad)])
        try:
            E.find_collection(LEGS); raised = False
        except RuntimeError:
            raised = True
        ok(f"unparseable collection value {bad!r} is refused", raised)


SENT, BODIES, GETS, UNSURE = [], [], [], []
MKT = {"v": {}, "raise": False}                 # what GET /markets/KXMVE-1 answers


def market_get(url, **k):
    GETS.append(url)
    if "/markets/" in url:
        if MKT["raise"]:
            raise E.requests.RequestException("down")
        return Resp({"market": dict({"mve_collection_ticker": "COLL"}, **MKT["v"])})
    return Resp({})


def fake_send(payload=None, quote_extra=None, quotes_raise=False, delete_fail=0):
    fails = {"n": delete_fail}

    def send(method, path, body=None, params=None):
        SENT.append((method, path))
        if path.startswith("/multivariate_event_collections/"):
            BODIES.append(body or {})
            out = {"market_ticker": "KXMVE-1"}                       # Kalshi's real answer: the ticker only
            if (body or {}).get("with_market_payload") and payload is not None:
                out["market"] = dict({"mve_collection_ticker": "COLL"}, **payload)
            return out
        if method == "POST" and path == "/communications/rfqs":
            return {"id": "rfq1"}                                     # real answer: just the id
        if method == "GET" and path == "/communications/quotes":
            if quotes_raise:
                raise RuntimeError("quote read failed")
            return {"quotes": [dict({"id": "q1", "status": "open", "no_bid_dollars": "0.40"}, **(quote_extra or {}))]}
        if method == "DELETE":
            if fails["n"] > 0:
                fails["n"] -= 1
                raise RuntimeError("delete failed")
        return {}
    return send


def prep(mkt=None):
    del SENT[:], BODIES[:], GETS[:], UNSURE[:]
    E.find_collection = lambda legs: "GOOD"
    E.hold_refusal = lambda *a, **k: (False, "")
    E.rfq_unsure = lambda *a, **k: False
    E.mark_rfq_unsure = lambda *a, **k: UNSURE.append(a)
    E.clear_my_rfqs = lambda *a, **k: None
    E._my_open_rfqs = lambda m: []
    E.week_spend = lambda: 0
    E.time.sleep = lambda s: None
    E.CTX["combos"] = [{"legs": [dict(l, ticker=l["ticker"]) for l in LEGS], "pays": 10, "cost": 5}]
    E.CTX["stake"] = 5.0
    E.LEG_MISSES.clear()
    E.UNKNOWN_MISSES.clear()
    MKT["v"], MKT["raise"] = (mkt if mkt is not None else {}), False
    E.requests.get = market_get


def rfq_posted():
    return any(m == "POST" and p == "/communications/rfqs" for m, p in SENT)


def rfq_deleted():
    return any(m == "DELETE" and p.startswith("/communications/rfqs/") for m, p in SENT)


def refused(out):
    return bool(out.get("misses")) and not out.get("ok")


def offer(**kw):
    """get_offer on the fake; later steps may need a fuller fixture, so a raise is returned as {} (what was SENT is what counts)."""
    E.kalshi_send = fake_send(**kw)
    try:
        return E.get_offer(1) or {}
    except Exception:
        return {}


def t_buy_probe():
    # B1: only the market GET carries the field
    prep({"allowed_leg_misses": 1})
    out = offer()
    ok("get_offer: field only on GET /markets (1): refused, no RFQ", refused(out) and not rfq_posted())
    ok("... the create-market call asked for the payload", bool(BODIES) and BODIES[0].get("with_market_payload") is True)
    ok("... and the combo is remembered as flagged", "KXMVE-1" in E.LEG_MISSES and E.combo_has_misses("KXMVE-1"))
    prep({"allowed_leg_misses": 0})
    out = offer()
    ok("get_offer: field only on GET /markets (0): the RFQ is posted as before", rfq_posted() and not out.get("misses"))
    ok("... not flagged", not E.combo_has_misses("KXMVE-1"))
    # only the market payload of the create answer carries it
    prep({})
    out = offer(payload={"allowed_leg_misses": 2})
    ok("get_offer: field only in the create answer's market payload (2): refused, no RFQ, no extra GET",
       refused(out) and not rfq_posted() and not GETS)
    prep({})
    out = offer(payload={"allowed_leg_misses": 0})
    ok("get_offer: payload says 0: goes on to the RFQ without another GET", rfq_posted() and not GETS)
    # B2: unknown refuses
    prep({})
    out = offer()
    ok("get_offer: combo market with no readable field is unknown: refused, no RFQ", refused(out) and not rfq_posted())
    ok("... flagged unknown but NOT remembered as misses", "KXMVE-1" in E.UNKNOWN_MISSES and "KXMVE-1" not in E.LEG_MISSES
       and E.combo_has_misses("KXMVE-1"))
    MKT["v"] = {"allowed_leg_misses": 0}
    del SENT[:]
    out = offer()
    ok("... re-read next time: a later 0 clears it and the RFQ goes ahead",
       rfq_posted() and "KXMVE-1" not in E.UNKNOWN_MISSES)
    prep({"allowed_leg_misses": None})
    ok("a null field is unknown too", refused(offer()) and not rfq_posted())
    prep({"allowed_leg_misses": "x"})
    ok("an unreadable value is refused", refused(offer()) and not rfq_posted())
    prep({"allowed_leg_misses": 0})
    MKT["raise"] = True
    ok("a failed market GET refuses (no RFQ)", refused(offer()) and not rfq_posted())
    # a quote that carries the field is still caught
    prep({"allowed_leg_misses": 0})
    out = offer(quote_extra={"allowed_leg_misses": 2})
    ok("get_offer: a quote that allows misses is refused, RFQ withdrawn, never offered", refused(out) and rfq_deleted())
    prep({"allowed_leg_misses": 0})
    E.LEG_MISSES["KXMVE-1"] = 1
    ok("get_offer: a combo already known to allow misses is refused before an RFQ", refused(offer()) and not rfq_posted())
    # nit 1: our RFQ is withdrawn if the quote read raises
    prep({"allowed_leg_misses": 0})
    E.kalshi_send = fake_send(quotes_raise=True)
    try:
        E.get_offer(1)
    except Exception:
        pass
    ok("get_offer: the quote read raising withdraws our RFQ (finally)", rfq_posted() and rfq_deleted())
    # price probe
    for label, mk in (("1 on the GET", {"allowed_leg_misses": 1}), ("unknown", {})):
        prep(mk)
        E.kalshi_send = fake_send()
        ok(f"carry_quote ({label}): no price and no RFQ", E.carry_quote(LEGS) is None and not rfq_posted())
    prep({"allowed_leg_misses": 0})
    E.kalshi_send = fake_send()
    E.carry_quote(LEGS)
    ok("carry_quote (0 on the GET): goes on to the RFQ, asking for the payload",
       rfq_posted() and BODIES[0].get("with_market_payload") is True)
    prep({"allowed_leg_misses": 0})
    E.kalshi_send = fake_send(quote_extra={"allowed_leg_misses": 1})
    ok("carry_quote: a quote with misses gives no price and the RFQ is withdrawn", E.carry_quote(LEGS) is None and rfq_deleted())
    # follow-up: an unreadable field (429 / raise / missing) in carry_quote refuses now but never pins the combo
    class R429(Resp):
        def __init__(self): super().__init__({}); self.ok = False; self.status_code = 429
    for label in ("raise", "429", "missing"):
        prep({})
        if label == "raise":
            MKT["raise"] = True
        elif label == "429":
            E.requests.get = lambda url, **k: R429()
        E.kalshi_send = fake_send()
        ok(f"carry_quote ({label}): no price, no RFQ", E.carry_quote(LEGS) is None and not rfq_posted())
        ok(f"carry_quote ({label}): NOT pinned as misses (re-read next time)", "KXMVE-1" not in E.LEG_MISSES
           and "_misses" not in E.load_json(E.LEGS_CACHE, {}))
        MKT["v"], MKT["raise"] = {"allowed_leg_misses": 0}, False
        E.requests.get = market_get
        del SENT[:]
        E.kalshi_send = fake_send()
        E.carry_quote(LEGS)
        ok(f"carry_quote ({label}): a later buy of the same combo with a good read goes to the RFQ", rfq_posted()
           and "KXMVE-1" not in E.UNKNOWN_MISSES)
        out = offer()
        ok(f"get_offer ({label}): the same combo is then offered, not blocked", rfq_posted() and not out.get("misses"))
    # withdraw_rfq: retry once, then mark unsure
    prep()
    E.kalshi_send = fake_send(delete_fail=1)
    ok("withdraw_rfq: one failure is retried and succeeds", E.withdraw_rfq("KXMVE-1", "rfq1") is True
       and sum(1 for m, p in SENT if m == "DELETE") == 2 and not UNSURE)
    prep()
    E.kalshi_send = fake_send(delete_fail=5)
    ok("withdraw_rfq: still failing marks the combo unsure", E.withdraw_rfq("KXMVE-1", "rfq1") is False and len(UNSURE) == 1
       and UNSURE[0][0] == "KXMVE-1" and UNSURE[0][1] == "buy")
    prep({"allowed_leg_misses": 0})
    offer(delete_fail=5, quote_extra={"allowed_leg_misses": 1})
    ok("misses_refusal: a failed withdrawal is not swallowed (marked unsure)", len(UNSURE) >= 1)
    # accept: last line of defence
    prep()
    E.kalshi_send = fake_send()
    E.CTX["offers"] = {1: {"market": "KXMVE-1", "rfq": "rfq1", "quote": "q1", "legs": [l["ticker"] for l in LEGS],
                           "stake": 5.0, "pays": 10.0}}
    E.LEG_MISSES["KXMVE-1"] = 1
    E.trading_paused = lambda: False
    out = E.accept_offer(1, skip_cap=True)
    ok("accept_offer: a flagged combo is never accepted", out.get("misses") and not any(m == "PUT" for m, p in SENT))


def t_held():
    legs = [{"ticker": "T1", "side": "yes"}, {"ticker": "T2", "side": "yes"}]
    b = {"results": {"T1": "no", "T2": "yes"}}
    E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear()
    ok("baseline: a combo with one 'no' pick is lost", E.combo_status(b, {"legs": legs}) == "lost")
    ok("a flagged combo (flag on the combo) is never lost on one 'no' pick",
       E.combo_status(b, {"legs": legs, "allowed_leg_misses": 1}) == "pending")
    E.LEG_MISSES["MVE-X"] = 1
    ok("a flagged combo (ticker known to allow misses) is never lost on one 'no' pick",
       E.combo_status(b, {"legs": legs, "ticker": "MVE-X"}) == "pending")
    E.LEG_MISSES.clear()
    E.UNKNOWN_MISSES.add("MVE-U")
    ok("an unknown-field combo is never lost on one 'no' pick", E.combo_status(b, {"legs": legs, "ticker": "MVE-U"}) == "pending")
    E.UNKNOWN_MISSES.clear()
    ok("baseline: all picks yes is won", E.combo_status({"results": {"T1": "yes", "T2": "yes"}}, {"legs": legs}) == "won")
    a = {"ticker": "MVE-X", "legs": legs, "allowed_leg_misses": 1, "status": "pending", "cost": 5, "pays": 10}
    ok("combo_chance_now: no all-picks valuation for a flagged combo", E.combo_chance_now(a) is None)
    E.LEG_MISSES["MVE-X"] = 1
    ok("combo_chance_now: also by ticker", E.combo_chance_now({"ticker": "MVE-X", "legs": legs}) is None)
    E.LEG_MISSES.clear()

    def mget(extra):
        body = {"mve_selected_legs": [{"market_ticker": "T1", "event_ticker": "E1"}], "mve_collection_ticker": "C"}
        body.update(extra)
        E.requests.get = lambda url, **k: Resp({"market": body})
    mget({"allowed_leg_misses": 1})
    cache = {}
    legs_got = E.combo_legs("MVE-Y", cache)
    ok("combo_legs still returns the legs, flags the combo and caches the flag",
       bool(legs_got) and E.combo_has_misses("MVE-Y") and cache.get("_misses", {}).get("MVE-Y") == 1)
    E.LEG_MISSES.clear()
    E.combo_legs("MVE-Y", cache)
    ok("a cached ticker stays flagged after a restart (read from the saved cache)", E.combo_has_misses("MVE-Y"))
    E.LEG_MISSES.clear()
    mget({})
    cache = {}
    got = E.combo_legs("MVE-Z", cache)
    ok("absent field on a combo market: unknown, flagged, legs returned", bool(got) and "MVE-Z" in E.UNKNOWN_MISSES
       and E.combo_has_misses("MVE-Z"))
    ok("... NOT cached (so it is read again) and not remembered as misses", "MVE-Z" not in cache and "MVE-Z" not in E.LEG_MISSES
       and "_misses" not in cache)
    E.UNKNOWN_READ.clear()                  # (#914) an unknown one is re-read at most once a minute: that minute has passed
    mget({"allowed_leg_misses": 0})
    E.combo_legs("MVE-Z", cache)
    ok("... a later 0 clears the unknown flag and caches", not E.combo_has_misses("MVE-Z") and "MVE-Z" in cache)
    # logged once per ticker
    E.UNKNOWN_MISSES.clear()
    notes = []
    E.console_note = lambda *a, **k: notes.append(a)
    for _ in range(3):
        E.flag_unknown("MVE-LOG")
    E.console_note = lambda *a, **k: None
    ok("the unknown line is logged once per ticker", len(notes) == 1 and "MVE-LOG" in str(notes[0]))
    E.UNKNOWN_MISSES.clear()


for n, f in (("leg_misses", t_leg_misses), ("find_collection", t_find_collection), ("buy_probe", t_buy_probe),
             ("held", t_held)):
    safe(n, f)
