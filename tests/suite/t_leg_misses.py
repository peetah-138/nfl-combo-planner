# CHECK: group=engine
# Fail closed on combos that allow missed picks (issue #910, Kalshi changes #899/#903). Kalshi's collections, markets, RFQs and
# quotes now carry `allowed_leg_misses` (0 today). The engine prices, buys, values and settles a combo as "every pick must
# hit", so a combo that allows a miss is refused. Absent / 0 behaves exactly as before. Fakes only: no network, no orders.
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


SENT = []


def fake_send(extra_market=None, extra_rfq=None, extra_quote=None):
    def send(method, path, body=None, params=None):
        SENT.append((method, path))
        if path.startswith("/multivariate_event_collections/"):
            return dict({"market_ticker": "KXMVE-1"}, **(extra_market or {}))
        if method == "POST" and path == "/communications/rfqs":
            return dict({"id": "rfq1"}, **(extra_rfq or {}))
        if method == "GET" and path == "/communications/quotes":
            return {"quotes": [dict({"id": "q1", "status": "open", "no_bid_dollars": "0.40"}, **(extra_quote or {}))]}
        return {}
    return send


def prep():
    del SENT[:]
    E.find_collection = lambda legs: "GOOD"
    E.hold_refusal = lambda *a, **k: (False, "")
    E.rfq_unsure = lambda *a, **k: False
    E.clear_my_rfqs = lambda *a, **k: None
    E._my_open_rfqs = lambda m: []
    E.week_spend = lambda: 0
    E.time.sleep = lambda s: None
    E.CTX["combos"] = [{"legs": [dict(l, ticker=l["ticker"]) for l in LEGS], "pays": 10, "cost": 5}]
    E.CTX["stake"] = 5.0
    E.LEG_MISSES.clear()


def rfq_posted():
    return any(m == "POST" and p == "/communications/rfqs" for m, p in SENT)


def rfq_deleted():
    return any(m == "DELETE" and p.startswith("/communications/rfqs/") for m, p in SENT)


def t_buy_probe():
    prep()
    E.kalshi_send = fake_send(extra_market={"allowed_leg_misses": 1})
    out = E.get_offer(1)
    ok("get_offer: a market that allows misses is refused with a reason", out.get("error") and out.get("misses"))
    ok("... before any RFQ is created", not rfq_posted())
    ok("... and remembered as flagged", E.combo_has_misses("KXMVE-1"))
    prep()
    E.kalshi_send = fake_send(extra_rfq={"allowed_leg_misses": 1})
    out = E.get_offer(1)
    ok("get_offer: an RFQ that allows misses is refused and withdrawn", out.get("misses") and rfq_deleted())
    prep()
    E.kalshi_send = fake_send(extra_quote={"allowed_leg_misses": 2})
    out = E.get_offer(1)
    ok("get_offer: a quote that allows misses is refused, RFQ withdrawn, never offered",
       out.get("misses") and rfq_deleted() and not out.get("ok"))
    prep()
    E.kalshi_send = fake_send(extra_quote={"allowed_leg_misses": "x"})
    out = E.get_offer(1)
    ok("get_offer: an unreadable quote value is refused too", out.get("misses") and rfq_deleted())
    prep()
    E.kalshi_send = fake_send()
    E.LEG_MISSES["KXMVE-1"] = 1
    out = E.get_offer(1)
    ok("get_offer: a combo already known to allow misses is refused before an RFQ", out.get("misses") and not rfq_posted())
    # price probe (carry_quote)
    prep()
    E.kalshi_send = fake_send(extra_market={"allowed_leg_misses": 1})
    ok("carry_quote (price probe): market with misses gives no price and no RFQ", E.carry_quote(LEGS) is None and not rfq_posted())
    prep()
    E.kalshi_send = fake_send(extra_quote={"allowed_leg_misses": 1})
    ok("carry_quote: a quote with misses gives no price and the RFQ is withdrawn", E.carry_quote(LEGS) is None and rfq_deleted())
    prep()
    E.kalshi_send = fake_send(extra_rfq={"allowed_leg_misses": 1})
    ok("carry_quote: an RFQ with misses gives no price and is withdrawn", E.carry_quote(LEGS) is None and rfq_deleted())
    # accept: last line of defence
    prep()
    E.kalshi_send = fake_send()
    E.CTX["offers"] = {1: {"market": "KXMVE-1", "rfq": "rfq1", "quote": "q1", "legs": [l["ticker"] for l in LEGS],
                           "stake": 5.0, "pays": 10.0}}
    E.LEG_MISSES["KXMVE-1"] = 1
    E.trading_paused = lambda: False
    out = E.accept_offer(1, skip_cap=True)
    ok("accept_offer: a flagged combo is never accepted", out.get("misses") and not any(m == "PUT" for m, p in SENT))
    # unflagged baseline: quote reaches the normal path
    prep()
    E.kalshi_send = fake_send()
    out = {}
    try:
        out = E.get_offer(1) or {}
    except Exception:
        out = {}          # later steps may need a fuller fixture; what matters is what was sent
    ok("0 / absent: get_offer still posts an RFQ (the guard does not block)", rfq_posted())
    ok("0 / absent: no misses refusal and the combo is not flagged",
       not out.get("misses") and not E.combo_has_misses("KXMVE-1"))


def t_held():
    legs = [{"ticker": "T1", "side": "yes"}, {"ticker": "T2", "side": "yes"}]
    b = {"results": {"T1": "no", "T2": "yes"}}
    ok("baseline: a combo with one 'no' pick is lost", E.combo_status(b, {"legs": legs}) == "lost")
    ok("a flagged combo (flag on the combo) is never lost on one 'no' pick",
       E.combo_status(b, {"legs": legs, "allowed_leg_misses": 1}) == "pending")
    E.LEG_MISSES["MVE-X"] = 1
    ok("a flagged combo (ticker known to allow misses) is never lost on one 'no' pick",
       E.combo_status(b, {"legs": legs, "ticker": "MVE-X"}) == "pending")
    E.LEG_MISSES.clear()
    ok("baseline: all picks yes is won", E.combo_status({"results": {"T1": "yes", "T2": "yes"}}, {"legs": legs}) == "won")
    a = {"ticker": "MVE-X", "legs": legs, "allowed_leg_misses": 1, "status": "pending", "cost": 5, "pays": 10}
    ok("combo_chance_now: no all-picks valuation for a flagged combo", E.combo_chance_now(a) is None)
    E.LEG_MISSES["MVE-X"] = 1
    ok("combo_chance_now: also by ticker", E.combo_chance_now({"ticker": "MVE-X", "legs": legs}) is None)
    E.LEG_MISSES.clear()
    # combo_legs flags a market that says so, and the flag survives in the cache
    E.requests.get = lambda url, **k: Resp({"market": {"mve_selected_legs": [
        {"market_ticker": "T1", "event_ticker": "E1"}], "allowed_leg_misses": 1}})
    cache = {}
    legs_got = E.combo_legs("MVE-Y", cache)
    ok("combo_legs still returns the legs and flags the combo", legs_got and E.combo_has_misses("MVE-Y")
       and cache.get("_misses", {}).get("MVE-Y") == 1)
    E.LEG_MISSES.clear()
    E.combo_legs("MVE-Y", cache)
    ok("a cached ticker stays flagged after a restart (read from the saved cache)", E.combo_has_misses("MVE-Y"))
    E.LEG_MISSES.clear()
    E.requests.get = lambda url, **k: Resp({"market": {"mve_selected_legs": [
        {"market_ticker": "T1", "event_ticker": "E1"}]}})
    E.combo_legs("MVE-Z", {})
    ok("absent field: not flagged", not E.combo_has_misses("MVE-Z"))


for n, f in (("leg_misses", t_leg_misses), ("find_collection", t_find_collection), ("buy_probe", t_buy_probe),
             ("held", t_held)):
    safe(n, f)
