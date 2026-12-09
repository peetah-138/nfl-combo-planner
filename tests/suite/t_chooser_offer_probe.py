# CHECK: group=engine
# The chooser's evidence probe (fix/chooser-offer-deadlock): a held combo in play that never reaches the old smart-sell bar never had a real
# offer asked for, so the chooser's rows had no bid and nothing could be scored. The probe asks Kalshi for ONE price now and then, only so
# the record-only row carries a bid. It must never place or accept anything, never touch another request of yours, never write the offer where
# the sell paths read, never teach the learned discount, always withdraw its own request, stay inside its rate limits and the 429 cooldown,
# skip on Pause/backup/hands-off/tap-in-progress, and leave every live gate exactly as it was. Every Kalshi call is faked.
import os, json, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()

# a clock the test owns: sleeping advances it (the 20 s quote poll costs nothing)
OFF = {"s": 0.0}
_real_time, _real_sleep = time.time, time.sleep
time.time = lambda: _real_time() + OFF["s"]
time.sleep = lambda s: OFF.__setitem__("s", OFF["s"] + s)
def adv(s): OFF["s"] += s
NOW0 = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
T2 = "KXNBAGAME-26NOV19NYKMIA-NYK"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW0, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW0 - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.2}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, chooser_offer_probe=True, auto_sell=True, real_offer_ask=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
H = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.2},
     "legs_left": [(0.2, True, 0)], "cost": 10, "p": 0.2, "pays": 20, "won_some": False, "left": 1}
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
SC["sc"] = live
E.ROLE_BACKUP = False
E.can_trade = lambda: True
PAUSED = {"on": False}
E.trading_paused = lambda: PAUSED["on"]
E.fa_state = lambda: {"on": True}

# ---- the fake Kalshi: every call logged
LOG, PETE, FAIL = [], [], {"post": None}
def fake_send(method, path, body=None, params=None):
    LOG.append((method, path))
    if method == "GET" and path == "/communications/rfqs":
        return {"rfqs": [dict(r) for r in PETE]}
    if method == "POST" and path == "/communications/rfqs":
        if FAIL["post"]:
            raise FAIL["post"]
        return {"id": "R1"}
    if method == "GET" and path == "/communications/quotes":
        return {"quotes": [{"id": "Q1", "status": "open", "yes_bid_dollars": "0.12"}]}
    if method == "DELETE":
        return {}
    raise AssertionError("unexpected Kalshi call %s %s" % (method, path))
REAL_SEND, REAL_RH, REAL_SIGNED = E.kalshi_send, E.restriction_holding, E._signed
E.kalshi_send = fake_send
DISC = []
E.note_discount = lambda *a, **k: DISC.append(a)
E.restriction_holding = lambda scope="buy": None


def fresh_state(held=None):
    LOG.clear(); PETE.clear(); DISC.clear(); FAIL["post"] = None; PAUSED["on"] = False
    E.ROLE_BACKUP = False; E._REFUSAL.scope = None
    E.MINE["hold"] = held if held is not None else {T: dict(H)}
    E.MINE["cash"] = {}; E.MINE["selling"] = set()
    E.MINE.pop("ch_probe", None); E.MINE.pop("real_asks", None)
    E.CH_BUF["seen"].clear()
    for k in ("rows", "edge", "expo"):
        E.CH_BUF[k].clear()
    E.CFG["chooser_offer_probe"] = True
    E.hands_off = lambda t: False
    E.manual_selling = lambda t: False
    E.ACCT_COOL["until"] = 0.0
    adv(5000)


def posts(): return [x for x in LOG if x[0] == "POST"]


# ---- 1. the happy path: what goes out, what is kept, what is not
fresh_state()
n = E.chooser_offer_probe(time.time())
ok("probe: one request goes out for the due combo in play", n == 1 and len(posts()) == 1)
ok("probe: the open-request read comes first, the poll follows, its own request is withdrawn at the end",
   LOG[0] == ("GET", "/communications/rfqs") and LOG[1] == ("POST", "/communications/rfqs") and LOG[-1] == ("DELETE", "/communications/rfqs/R1")
   and any(x == ("GET", "/communications/quotes") for x in LOG))
ok("probe: it never places an order and never accepts a quote (no PUT, no order path, no accept)",
   not any(m == "PUT" or "/orders" in p or "accept" in p or "/confirm" in p for m, p in LOG))
ok("probe: it deletes only its own request", [x for x in LOG if x[0] == "DELETE"] == [("DELETE", "/communications/rfqs/R1")])
ok("probe: the offer is kept apart: nothing in the cash-out store, so no sale path can see it", E.MINE["cash"] == {} and E.fresh_offer(T) is None)
po = E.probe_offer(T, time.time())
ok("probe: ...it sits in the probe store, as a real (not estimated) offer", po is not None and po["rfq"] == "R1" and po["offer"] > 0 and po.get("probe") is True)
ok("probe: it never teaches the learned discount", DISC == [])
ok("probe: plan/acts_price and the other readers of the cash store see nothing", not E.MINE["cash"])

# mutants of the above
m = mutate("get_cash_offer", "    if probe:\n        _REFUSAL", "    if False:\n        _REFUSAL")
fresh_state(); PETE.append({"id": "PETE1", "market_ticker": T})
E.get_cash_offer, real_g = m, E.get_cash_offer
E.get_cash_offer(T, probe=True)
E.get_cash_offer = real_g
ok("mutant: clearing the other open requests again is caught", ("DELETE", "/communications/rfqs/PETE1") in LOG)
m = mutate("_withdraw_probe_rfq", "if probe and rfq:", "if False:")
fresh_state(); real_w = E._withdraw_probe_rfq; E._withdraw_probe_rfq = m
E.chooser_offer_probe(time.time()); E._withdraw_probe_rfq = real_w
ok("mutant: leaving the request open is caught", ("DELETE", "/communications/rfqs/R1") not in LOG)
m = mutate("get_cash_offer", "        price, q = best\n        if probe:", "        price, q = best\n        if False:")
fresh_state(); E.get_cash_offer, real_g = m, E.get_cash_offer
E.get_cash_offer(T, probe=True); E.get_cash_offer = real_g
ok("mutant: probe mode learning the discount again is caught", len(DISC) == 1)

# ---- 2. another request of yours is open: the probe touches nothing
fresh_state(); PETE.append({"id": "PETE1", "market_ticker": T})
n = E.chooser_offer_probe(time.time())
ok("another open request of yours: the probe reads once and sends and deletes nothing", LOG == [("GET", "/communications/rfqs")] and E.probe_offer(T) is None)
fresh_state(); MINE_CASH = {T: {"offer": 3.0, "rfq": "REAL", "at": time.time(), "contracts": 20, "frac": 1.0}}; E.MINE["cash"] = dict(MINE_CASH)
E.chooser_offer_probe(time.time())
ok("a real offer is already held (maybe a tap is confirming it): no request, the offer is untouched", LOG == [] and E.MINE["cash"] == MINE_CASH)
m = mutate("_probe_candidates", "if o and o.get(\"rfq\") and o[\"rfq\"] != \"estimate\":", "if False:")
fresh_state(); E.MINE["cash"] = dict(MINE_CASH); real_c = E._probe_candidates; E._probe_candidates = m
E.chooser_offer_probe(time.time()); E._probe_candidates = real_c
ok("mutant: probing over a held real offer is caught", len(LOG) > 0)
# the normal (non-probe) request still clears and learns exactly as before
fresh_state(); PETE.append({"id": "PETE1", "market_ticker": T})
r = E.get_cash_offer(T)
ok("the normal cash-out request is unchanged: it clears old requests, learns the discount, leaves its request open",
   ("DELETE", "/communications/rfqs/PETE1") in LOG and len(DISC) == 1 and ("DELETE", "/communications/rfqs/R1") not in LOG and r.get("offer") and not r.get("probe"))

# ---- 3. rate limits
fresh_state()
E.chooser_offer_probe(time.time()); n0 = len(posts())
adv(300); E.CH_BUF["seen"].clear()
E.chooser_offer_probe(time.time())
ok("per combo: not again within the gap", n0 == 1 and len(posts()) == 1)
adv(400); E.chooser_offer_probe(time.time())
ok("per combo: again once the gap has passed", len(posts()) == 2)
m = mutate("_probe_candidates", "now - (st.get(\"at\") or {}).get(t, 0) < CH_PROBE[\"gap\"]", "False")
fresh_state(); E.chooser_offer_probe(time.time()); adv(60); E.CH_BUF["seen"].clear(); real_c = E._probe_candidates; E._probe_candidates = m
E.chooser_offer_probe(time.time()); E._probe_candidates = real_c
ok("mutant: no per-combo gap is caught", len(posts()) == 2)
fresh_state({T: dict(H), T2: dict(H, need=[(("yes", T2), "Knicks")], ch_of={T2: 0.2}, pre_of={T2: 0.6})})
E.chooser_offer_probe(time.time())
ok("per pass: two due combos, one request", len(posts()) == 1)
m = mutate("chooser_offer_probe", "if sent >= CH_PROBE[\"per_pass\"]:", "if False:")
fresh_state({T: dict(H), T2: dict(H, need=[(("yes", T2), "Knicks")], ch_of={T2: 0.2}, pre_of={T2: 0.6})})
real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); E.chooser_offer_probe = real_p
ok("mutant: no per-pass cap is caught", len(posts()) == 2)
fresh_state(); E.MINE["ch_probe"] = {"offer": {}, "at": {}, "all": [time.time() - 10 * i for i in range(E.CH_PROBE["hour_all"])]}
E.chooser_offer_probe(time.time())
ok("hourly cap: at the limit, nothing goes out", LOG == [])
m = mutate("chooser_offer_probe", "if len(st[\"all\"]) >= CH_PROBE[\"hour_all\"]:", "if False:")
fresh_state(); E.MINE["ch_probe"] = {"offer": {}, "at": {}, "all": [time.time() - 10 * i for i in range(E.CH_PROBE["hour_all"])]}
real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); E.chooser_offer_probe = real_p
ok("mutant: no hourly cap is caught", len(posts()) == 1)
fresh_state(); E.MINE["real_asks"] = {"by": {}, "all": [time.time() - 5 * i for i in range(E.REAL_ASK_HOUR_ALL - E.CH_PROBE["reserve_all"] + 1)]}
E.chooser_offer_probe(time.time())
ok("shared throttle: when real sale asks have used most of the hour's budget the probe waits (they keep their headroom)", LOG == [])
m = mutate("chooser_offer_probe", "> REAL_ASK_HOUR_ALL - CH_PROBE[\"reserve_all\"]", "> 10 ** 9")
fresh_state(); E.MINE["real_asks"] = {"by": {}, "all": [time.time() - 5 * i for i in range(E.REAL_ASK_HOUR_ALL - E.CH_PROBE["reserve_all"] + 1)]}
real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); E.chooser_offer_probe = real_p
ok("mutant: ignoring the real-ask headroom is caught", len(posts()) == 1)
fresh_state(); E.chooser_offer_probe(time.time())
asks = E.MINE["real_asks"]
ok("the probe counts in the account-wide hourly budget but NOT against the combo's own ask history", len(asks["all"]) == 1 and not asks["by"].get(T))
fresh_state(); E.chooser_offer_probe(time.time()); adv(2)
ok("a stop-loss / lock-in real ask on that combo, right after a probe, is not delayed (exempt gate is open)", E.real_ask_gate(T, time.time(), exempt=True)[0] is True)
ok("...and neither is an ordinary real ask on it", E.real_ask_gate(T, time.time())[0] is True)
m = mutate("chooser_offer_probe", 'MINE.setdefault("real_asks", {"by": {}, "all": []})["all"].append(now)', "real_ask_note(t, now)")
fresh_state(); real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); adv(2); E.chooser_offer_probe = real_p
ok("mutant: the probe writing the combo's own ask history again (delaying a stop-loss ask) is caught", E.real_ask_gate(T, time.time(), exempt=True)[0] is False)
fresh_state(); E.CFG["real_offer_ask"] = False; E.chooser_offer_probe(time.time()); E.CFG["real_offer_ask"] = True
ok("the Settings switch for real-offer requests turns the probe off too", LOG == [])
fresh_state(); E.chooser_offer_probe(time.time(), began=time.time() - 100)
ok("pass budget: with under 40 s of the pass left nothing is asked", LOG == [])
fresh_state(); E.MINE["real_asks"] = {"by": {T: [time.time() - 10]}, "all": [time.time() - 10]}; E.chooser_offer_probe(time.time())
ok("the existing one-a-minute per combo throttle holds", LOG == [])

# ---- 4. cooldown and 429
fresh_state(); E.ACCT_COOL["until"] = time.monotonic() + 100
E.chooser_offer_probe(time.time())
ok("account reads cooling down after a 429: not a single request", LOG == [])
m = mutate("chooser_offer_probe", "if acct_cooldown_left() > 0 or restriction_holding(\"sell\"):", "if restriction_holding(\"sell\"):")
fresh_state(); E.ACCT_COOL["until"] = time.monotonic() + 100
real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); E.chooser_offer_probe = real_p
ok("mutant: ignoring the cooldown is caught", len(LOG) > 0)
E.ACCT_COOL["until"] = 0.0
fresh_state(); FAIL["post"] = E.KalshiRefused("slow down", 429, "too_many")
n = E.chooser_offer_probe(time.time())
ok("a refused request (429) records no offer, deletes nothing of anybody's and does not raise", n == 1 and E.probe_offer(T) is None
   and not any(m == "DELETE" for m, p in LOG))
fresh_state(); E.restriction_holding = lambda scope="buy": {"holding": True}; E.chooser_offer_probe(time.time()); E.restriction_holding = lambda scope="buy": None
ok("a restriction being waited out: no request", LOG == [])

# ---- 4b. the request is withdrawn on EVERY way out; a probe refusal never starts a sell hold
def quotes_raise(exc):
    def f(method, path, body=None, params=None):
        if method == "GET" and path == "/communications/quotes":
            raise exc
        return fake_send(method, path, body, params)
    return f
class _R:
    def __init__(self, st, body): self.status_code, self._b, self.ok, self.content, self.text = st, body, st < 400, b"x", json.dumps(body)
    def json(self): return self._b
for label, exc in (("a missing body (AttributeError)", AttributeError("'NoneType' has no attribute 'get'")), ("a malformed price (ValueError)", ValueError("bad price")),
                   ("an unexpected error", ZeroDivisionError("x"))):
    fresh_state(); E.kalshi_send = quotes_raise(exc)
    try:
        o = E.get_cash_offer(T, probe=True); raised = False
    except Exception:
        o, raised = None, True
    E.kalshi_send = fake_send
    ok("withdraw: %s while polling: no raise, an error answer, and its request is still withdrawn" % label,
       not raised and o and o.get("error") and ("DELETE", "/communications/rfqs/R1") in LOG)
m = mutate("get_cash_offer", "        _withdraw_probe_rfq(probe, rfq)", "        pass")
fresh_state(); E.kalshi_send = quotes_raise(AttributeError("x")); real_g = E.get_cash_offer; E.get_cash_offer = m
E.get_cash_offer(T, probe=True); E.get_cash_offer = real_g; E.kalshi_send = fake_send
ok("mutant: no withdraw in a finally (a failure leaves the request open) is caught", ("DELETE", "/communications/rfqs/R1") not in LOG)
fresh_state(); E.kalshi_send = quotes_raise(AttributeError("x")); E.chooser_offer_probe(time.time()); E.kalshi_send = fake_send
ok("withdraw: the chooser pass survives and records no offer", E.probe_offer(T) is None)
fresh_state(); E.get_cash_offer(T)
ok("the normal request still leaves its offer open for the accept (no finally withdraw outside probe mode)", ("DELETE", "/communications/rfqs/R1") not in LOG)
fresh_state(); E.kalshi_send = quotes_raise(AttributeError("x"))
try:
    E.get_cash_offer(T); nr = False
except AttributeError:
    nr = True
E.kalshi_send = fake_send
ok("the normal request is not softened: an unexpected error still surfaces", nr)

# a probe's refusal (a region-looking 403) must not start the account-wide sell hold
E.RESTRICT_FILE = os.path.join(E.HERE, "block.json"); E.restriction_holding = REAL_RH
def refusing(path_post, st=403, msg="Trading is not allowed from your region"):
    def f(method, path, body=None, params=None):
        LOG.append((method, path))
        return _R(st, {"error": {"code": "forbidden", "message": msg}}) if (method, path) == ("POST", path_post) else _R(200, {"rfqs": [], "quotes": [], "id": "R1"})
    return f
E._signed = lambda method, path, body=None, params=None, timeout=20: refusing("/communications/rfqs")(method, path, body, params)
E.kalshi_send = REAL_SEND
fresh_state(); E.restriction_holding = REAL_RH
o = E.get_cash_offer(T, probe=True)
ok("refusal: a probe's region-looking refusal answers with an error and starts NO sell hold", o.get("error") and not E.restriction_holding("sell") and not E.restriction_holding("buy"))
ok("scope: the refusal scope is put back after a probe (the refusal above)", getattr(E._REFUSAL, "scope", None) in (None, ""))
ok("refusal: ...and leaves no note in the state file", not os.path.exists(E.RESTRICT_FILE) or not (E.load_json(E.RESTRICT_FILE, {}) or {}).get("sell"))
fresh_state(); E.restriction_holding = REAL_RH
o2 = E.get_cash_offer(T)
ok("refusal: the same refusal on a real cash-out request still starts the sell hold (unchanged)", E.restriction_holding("sell") is not None)
os.path.exists(E.RESTRICT_FILE) and os.remove(E.RESTRICT_FILE)
m = mutate("note_refusal", '        if (scope or _say_scope()) == "probe":\n            return False', '        if False:\n            return False')
fresh_state(); E.restriction_holding = REAL_RH; real_n = E.note_refusal; E.note_refusal = m
E.get_cash_offer(T, probe=True); E.note_refusal = real_n
ok("mutant: a probe refusal recorded as a restriction again is caught", bool(E.load_json(E.RESTRICT_FILE, {}).get("probe") or E.restriction_holding("sell")))
os.path.exists(E.RESTRICT_FILE) and os.remove(E.RESTRICT_FILE)
m = mutate("get_cash_offer", '        _REFUSAL.scope = "probe"', '        _REFUSAL.scope = "sell"')
fresh_state(); E.restriction_holding = REAL_RH; real_g = E.get_cash_offer; E.get_cash_offer = m
E.get_cash_offer(T, probe=True); E.get_cash_offer = real_g
ok("mutant: the probe not using its own refusal scope is caught", E.restriction_holding("sell") is not None)
os.path.exists(E.RESTRICT_FILE) and os.remove(E.RESTRICT_FILE)
E._signed = REAL_SIGNED; E.kalshi_send = fake_send; E.restriction_holding = lambda scope="buy": None
E._REFUSAL.scope = None

# a device that routes through the Mac hub (no key of its own) never probes: its refusals would carry the default buy scope here
_hu, _hk = E.hub_up, E.has_kalshi_key
E.hub_up = lambda: True; E.has_kalshi_key = lambda: False
fresh_state(); E.chooser_offer_probe(time.time())
ok("hub: no key of its own and the hub up: no request at all", LOG == [])
E.has_kalshi_key = lambda: True
fresh_state(); E.chooser_offer_probe(time.time())
ok("hub: with a key of its own the probe still runs", len(posts()) == 1)
E.has_kalshi_key = lambda: False
m = mutate("chooser_offer_probe", "if hub_up() and not has_kalshi_key():", "if False:")
fresh_state(); real_p = E.chooser_offer_probe; E.chooser_offer_probe = m; E.chooser_offer_probe(time.time()); E.chooser_offer_probe = real_p
ok("mutant: probing through the hub without a key is caught", len(posts()) == 1)
E.hub_up, E.has_kalshi_key = _hu, _hk

# ---- 5. skips
def skipped(label, setup, mutant=None):
    fresh_state(); setup(); E.chooser_offer_probe(time.time())
    ok("skip: " + label, LOG == [])
def s_pause(): PAUSED["on"] = True
def s_backup(): E.ROLE_BACKUP = True
def s_hands(): E.hands_off = lambda t: True
def s_manual(): E.manual_selling = lambda t: True
def s_selling(): E.MINE["selling"] = {T}
def s_switch(): E.CFG["chooser_offer_probe"] = False
def s_chooser(): E.CFG["chooser_shadow"] = False
def s_notlive(): E.MINE["hold"] = {T: dict(H, legs_left=[(0.2, False, 0)])}
def s_unsure(): E.rfq_unsure = lambda *a, **k: True
skipped("Pause", s_pause); skipped("the backup copy", s_backup); skipped("a bet set to 'I'll sell it'", s_hands)
skipped("Pete's own tap selling it", s_manual); skipped("a sale in progress", s_selling); skipped("the probe switch off", s_switch)
E.CFG["chooser_offer_probe"] = True
skipped("the chooser switch off (no evidence recording)", s_chooser); E.CFG["chooser_shadow"] = True
skipped("a combo not in play", s_notlive)
_ru = E.rfq_unsure; skipped("an unknown earlier outcome on the combo", s_unsure); E.rfq_unsure = _ru
fresh_state(); E.MINE["hold"] = {}
E.chooser_offer_probe(time.time()); ok("skip: nothing held", LOG == [])
for nm, old, new, setup in (
        ("Pause", "or trading_paused() or not can_trade()", "or not can_trade()", s_pause),
        ("hands-off", "or hands_off(t) or manual_selling(t)", "or manual_selling(t)", s_hands),
        ("a tap in progress", "or hands_off(t) or manual_selling(t) or t in selling", "or hands_off(t) or t in selling", s_manual),
        ("the probe switch", "if not chooser_probe_on() or", "if", s_switch)):
    fn = "_probe_candidates" if nm in ("hands-off", "a tap in progress") else "chooser_offer_probe"
    mm = mutate(fn, old, new); fresh_state(); setup(); real_f = getattr(E, fn); setattr(E, fn, mm)
    E.chooser_offer_probe(time.time()); setattr(E, fn, real_f)
    ok("mutant: dropping the %s skip is caught" % nm, len(LOG) > 0)
E.hands_off = lambda t: False; E.manual_selling = lambda t: False; E.CFG["chooser_offer_probe"] = True

# ---- 6. the evidence row: bid, slip, rules_did, scoring
fresh_state(); E.chooser_offer_probe(time.time()); now = time.time()
E.chooser_cycle(now)
row = E.CH_BUF["rows"][0]
ok("row: carries the probe's net bid per contract and the learned slip", row["bid_c"] is not None and 0 < row["bid_c"] <= 12.0 and row["slip"] is not None)
ok("row: it is tagged bid_src=probe", row["bid_src"] == "probe")
_real_fo = E.fresh_offer; fresh_state(); E.fresh_offer = lambda t, *a, **k: {"offer": 3.0, "rfq": "REAL", "at": time.time(), "contracts": 20, "frac": 1.0}
rowr = E._chooser_row(T, "yes", E._chooser_inputs(T, E.MINE["hold"][T], time.time(), probe_ok=True), "HOLD", time.time())
E.fresh_offer = _real_fo
ok("row: a real offer's row is not tagged probe", rowr["bid_src"] is None)
ok("limits: at most 6 probes an hour and an 8 s quote poll", E.CH_PROBE["hour_all"] == 6 and E.CH_PROBE["poll"] == 8)
ok("row: rules_did stays HOLD (the old rules never saw the probe) and would_do is a real action", row["rules_did"] == "HOLD" and row["would_do"] in E.CH_ACTIONS)
fresh_state(); E.chooser_cycle(time.time())
ok("row: without a probe the bid is unknown (None), never zero", E.CH_BUF["rows"][0]["bid_c"] is None)
fresh_state(); E.chooser_offer_probe(time.time()); adv(E.CH_PROBE["life"] + 5)
E.chooser_cycle(time.time())
ok("row: a stale probe offer is not used", E.CH_BUF["rows"][0]["bid_c"] is None)
ok("wiring: the probe runs before chooser_cycle inside auto_sell_now", ENG.index("chooser_offer_probe(began=began)") < ENG.index("chooser_cycle()\n            chooser_cycle_singles()"))

# scoring: a row with a probe bid settles
fresh_state(); E.chooser_offer_probe(time.time()); t_row = time.time()
E.chooser_cycle(t_row); E.chooser_flush(t_row)
E._market_results = lambda want: {t: "no" for t in want}
n_sc = E.chooser_resolve(t_row + 3600)
sc = E.store_rows("select bid_c, scored, would_do, rules_did, gain_c from chooser_shadow where ticker=?", (T,))
ok("resolve: the probe-fed row settles and is scored", n_sc >= 1 and sc and sc[0]["scored"] == 1 and sc[0]["bid_c"] is not None and sc[0]["rules_did"] == "HOLD")

# ---- 7. nothing live changed: decisions never see the probe offer
GATE_OK = {"at": time.time(), "ran": time.time(), "by": {"nba": {"verdict": "QUALIFIES", "n": 30, "need": 20, "hold_n": 9}}}
fresh_state(); E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(GATE_OK)))
E.chooser_offer_probe(time.time())
h = E.MINE["hold"][T]
ok("decisions: the default inputs never use a probe offer", E._chooser_inputs(T, h, time.time())["bid_c"] is None
   and E._chooser_inputs(T, h, time.time(), probe_ok=True)["bid_c"] is not None)
ok("decisions: with the league's gate open and a probe offer, no live sell, cut or hedge pick comes of it",
   E.chooser_live_pick(T, h) is None and E.chooser_cut_pick(T, h) is None and E.chooser_hedge_pick(T, h) is None)
m = mutate("_chooser_inputs", "def _chooser_inputs(t, h, now=None, probe_ok=False):", "def _chooser_inputs(t, h, now=None, probe_ok=True):")
real_i = E._chooser_inputs; E._chooser_inputs = m
ok("mutant: live inputs reading the probe offer is caught", E._chooser_inputs(T, h, time.time())["bid_c"] is not None)
E._chooser_inputs = real_i
ok("the probe offer is only used by the record-only cycle", ENG.count("probe_ok=True") == 1 and "_chooser_inputs(t, h, now, probe_ok=True), \"HOLD\"" in ENG)
GATE_NO = {"at": time.time(), "ran": time.time(), "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}}
E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(GATE_NO)))
ok("gate: a league still collecting stays closed", E.chooser_live_gate("nba")[0] is False)

# ---- 8. the switch is wired like its siblings
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read() if os.path.exists("wtest/combo_watcher.py") else ""
ok("switch: default on, shared, synced to the watcher", E.CFG.get("chooser_offer_probe") is True and "chooser_offer_probe" in E.SHARED_KEYS
   and "chooser_offer_probe" in E.WATCHER_SYNCED and WSRC.count('"chooser_offer_probe"') >= 2)
time.time, time.sleep = _real_time, _real_sleep
