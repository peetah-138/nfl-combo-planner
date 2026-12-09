# CHECK: group=engine
# The chooser's evidence probe keeps its "probe" refusal scope when its request goes through the Mac hub. The hub runs the request on
# its own thread, where the scope defaults to 'buy'; before this fix a restriction-worded refusal on a probe's request wrote a REAL buy
# hold (combo_kalshi_block.json) and a probe's successful request cleared a REAL buy/rfq restriction note. Now the phone sends its scope,
# the hub handler runs the request under it (restored afterwards), and a 'probe' scope never clears a restriction note (and note_refusal never writes one for it).
# Real buy-scope behaviour, a payload with no scope (an older phone), and the existing guard are unchanged. Fakes only: no network, no orders.
import os, sys, tempfile, threading, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
sys.argv = ["combo_watcher.py"]
wspec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(wspec); wspec.loader.exec_module(W)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.RESTRICT_FILE = os.path.join(E.HERE, "combo_kalshi_block.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read()
RFQ = "/communications/rfqs"
WORDS = "Orders are not currently allowed from your region"

SIDE = threading.local()                   # 'hub' on the thread that plays the Mac
SENT, SEEN, PAYLOADS = [], [], []
STATE = {"status": 200}


class Resp:
    def __init__(self, status):
        self.status_code, self.ok, self.content = status, status < 400, b"{}"
        self.text = ""

    def json(self):
        return {"id": "x"} if self.ok else {"error": {"code": "forbidden", "message": WORDS}}


def fake_signed(method, path, body=None, params=None, timeout=20):
    SENT.append((method, path, getattr(SIDE, "hub", False)))
    SEEN.append(E._say_scope())             # the scope the request ran under, on whatever thread sent it
    return Resp(STATE["status"])


def fake_hub_call(op, timeout=10, **kw):
    """The Mac: the same module on a fresh thread (so the scope starts at its default), reached through the real handler code."""
    PAYLOADS.append(dict(kw))
    out = {}

    def run():
        SIDE.hub = True
        try:
            out["r"] = {"json": W.hub_kalshi_send(E, dict(kw, op=op))}
        except PermissionError as err:
            out["r"] = {"err": "perm", "msg": str(err)}
        except (RuntimeError, ValueError, OSError) as err:
            out["r"] = {"err": "kalshi", "msg": str(err)}
    t = threading.Thread(target=run); t.start(); t.join()
    return out["r"]


def fake_order_create(body):
    """The V2 order adapter (orders never go through _signed here): records the scope it ran under; a refusal is noted as the real one is."""
    SEEN.append(E._say_scope())
    if STATE["status"] >= 400:
        E.note_refusal(STATE["status"], "forbidden", WORDS, "order")
        raise E.KalshiRefused("refused", STATE["status"], "forbidden")
    return {}


E._signed = fake_signed
E._order_create = fake_order_create
E.hub_call = fake_hub_call
E.hub_up = lambda: not getattr(SIDE, "hub", False)      # the phone sees the hub; the Mac itself has none
E.role_backup = lambda: False
E.hub_conf = lambda: {"hub": "http://hub.invalid", "secret": "s"}


def reset():
    SENT.clear(); SEEN.clear(); PAYLOADS.clear(); STATE["status"] = 200
    try:
        os.remove(E.RESTRICT_FILE)
    except OSError:
        pass
    E._REFUSAL.scope = None


def block():
    return E.load_json(E.RESTRICT_FILE, None)


def seed_buy_rfq():
    E._restrict_note("buy", 403, "forbidden", WORDS, "rfq")


def send_as(scope, method="POST", path=RFQ):
    E._REFUSAL.scope = scope
    try:
        return E.kalshi_send(method, path, {"x": 1})
    except Exception as err:
        return err
    finally:
        E._REFUSAL.scope = None


def suite(tag):
    R = {}
    # 1. the payload carries the caller's scope
    reset(); send_as("probe")
    R["payload_probe"] = PAYLOADS and PAYLOADS[-1].get("scope") == "probe"
    reset(); send_as(None)
    R["payload_default"] = PAYLOADS and PAYLOADS[-1].get("scope") == "buy"
    # 2. the hub runs the request under the probe scope, and the scope is put back
    reset(); send_as("probe")
    R["hub_ran_probe"] = SEEN == ["probe"] and SENT == [("POST", RFQ, True)]
    # 3. a probe's restriction-worded refusal through the hub writes no hold, on a create and on a delete
    for m, p in (("POST", RFQ), ("DELETE", RFQ + "/abc")):
        reset(); STATE["status"] = 403
        err = send_as("probe", m, p)
        R["probe_refusal_no_block_" + m] = SENT and block() is None and isinstance(err, Exception)
        R["probe_no_buy_hold_" + m] = E.restriction_holding("buy") is None and E.hold_refusal("buy", True) == (None, "")
    # 4. a probe's success does not clear an existing buy/rfq restriction
    reset(); seed_buy_rfq(); send_as("probe")
    R["probe_success_keeps_buy_note"] = (block() or {}).get("buy", {}).get("active") is True
    # 5. real buy-scope refusals still write the hold, and real successes still clear it
    reset(); STATE["status"] = 403
    err = send_as(None)
    R["buy_refusal_writes_block"] = (block() or {}).get("buy", {}).get("active") is True and E.restriction_holding("buy") is not None \
        and SEEN == ["buy"]
    reset(); seed_buy_rfq(); send_as(None)
    R["buy_success_clears"] = (block() or {}).get("buy", {}).get("active") is False
    # 6. a payload with no scope (an older phone) runs exactly as before: buy
    reset(); STATE["status"] = 403
    try:
        W.hub_kalshi_send(E, {"method": "POST", "path": RFQ, "body": {}})
    except Exception:
        pass
    R["no_scope_is_buy"] = (block() or {}).get("buy", {}).get("active") is True
    reset(); seed_buy_rfq()
    W.hub_kalshi_send(E, {"method": "POST", "path": RFQ, "body": {}})
    R["no_scope_success_clears"] = (block() or {}).get("buy", {}).get("active") is False
    # 7. the hub thread's scope is restored after a probe call
    def _hub_restore():
        E._REFUSAL.scope = "sell"
        W.hub_kalshi_send(E, {"method": "POST", "path": RFQ, "body": {}, "scope": "probe"})
        return E._REFUSAL.scope
    reset(); R["scope_restored"] = _hub_restore() == "sell"
    reset(); STATE["status"] = 403
    try:
        E._REFUSAL.scope = None
        W.hub_kalshi_send(E, {"method": "POST", "path": RFQ, "body": {}, "scope": "probe"})
    except Exception:
        pass
    R["scope_restored_after_refusal"] = E._REFUSAL.scope is None
    # 7b. a probe scope is honored only on the rfqs paths: on an order path it runs (and is recorded) as a real buy
    reset(); STATE["status"] = 403
    err = send_as("probe", "POST", "/portfolio/orders")
    R["probe_on_orders_not_honored"] = SEEN == ["buy"] and (block() or {}).get("buy", {}).get("active") is True
    reset(); seed_buy_rfq()
    send_as("probe", "POST", "/portfolio/orders")
    R["probe_on_orders_success_as_buy"] = SEEN == ["buy"]
    # 7c. the probe's quote poll is honored (GET only); the real-trade paths under rfqs never are
    QUOTES = "/communications/quotes"
    ACCEPT = RFQ + "/abc/quotes/def/accept"
    reset(); send_as("probe", "GET", QUOTES)
    R["quotes_get_honored"] = SEEN == ["probe"] and SENT == [("GET", QUOTES, True)]
    reset(); STATE["status"] = 403; send_as("probe", "GET", QUOTES)
    R["quotes_get_refusal_no_block"] = block() is None
    reset(); send_as("probe", "POST", QUOTES)
    R["quotes_post_not_honored"] = SEEN == ["buy"]
    reset(); send_as("probe", "GET", RFQ + "/abc")
    R["rfq_get_by_id_honored"] = SEEN == ["probe"]
    reset(); STATE["status"] = 403
    send_as("probe", "PUT", ACCEPT)
    R["accept_not_honored_refusal"] = SEEN == ["buy"] and (block() or {}).get("buy", {}).get("active") is True
    reset(); seed_buy_rfq(); send_as("probe", "PUT", ACCEPT)
    R["accept_not_honored_success"] = SEEN == ["buy"]
    reset(); send_as("probe", "GET", RFQ + "/abc/quotes")
    R["rfq_subpath_not_honored"] = SEEN == ["buy"]
    reset(); send_as("probe", "DELETE", RFQ)
    R["delete_bare_rfqs_not_honored"] = SEEN == ["buy"]
    reset(); send_as("probe", "GET", RFQ + "/..")
    R["dotdot_id_not_honored"] = SEEN == ["buy"]
    # 8. the direct guards: a probe-scope note or clear never touches the file
    reset(); E._restrict_note("buy", 403, "forbidden", WORDS, "rfq")
    d = block(); d["probe"] = dict(d["buy"]); E.save_json(E.RESTRICT_FILE, d)
    E.restriction_clear("probe", "rfq")
    R["clear_probe_noop"] = block()["probe"]["active"] is True and block()["buy"]["active"] is True
    E.restriction_clear("buy", "rfq")
    R["clear_buy_works"] = block()["buy"]["active"] is False
    # 9. an old hub (payload field ignored): the guard that skips the probe when this device has no key of its own is untouched
    return R


GOOD = suite("real")
for k, v in GOOD.items():
    ok(k, bool(v))
ok("guard hub_up() and not has_kalshi_key() still in the probe", "if hub_up() and not has_kalshi_key():\n            return 0" in ENG)


def func_src(src, name):
    i = src.index("\ndef %s(" % name) + 1
    j = src.index("\n\n\n", i)
    return src[i:j] + "\n"


def mutate(mod, src, name, old, new):
    real = getattr(mod, name)
    code = func_src(src, name)
    assert code.count(old) == 1, (name, old)
    exec(code.replace(old, new), mod.__dict__)
    try:
        return suite("mutant")
    finally:
        setattr(mod, name, real)


MUT = [
    ("phone drops the scope field", E, ENG, "hub_kalshi", ", scope=_say_scope())", ")"),
    ("hub ignores the scope", W, WSRC, "hub_kalshi_send", 'if req.get("scope") == "probe" and', "if False and"),
    ("hub forgets to restore the scope", W, WSRC, "hub_kalshi_send", "send = E.in_scope(\"probe\")(send)",
     "send = (lambda f: (lambda *a: (setattr(E._REFUSAL, 'scope', 'probe'), f(*a))[1]))(send)"),
    ("clear has no probe guard", E, ENG, "restriction_clear", 'if scope == "probe":\n        return', "if False:\n        return"),
    ("hub honors probe on any path", W, WSRC, "hub_kalshi_send", 'rx and rx.fullmatch(path)', "True"),
    ("hub honors probe on any rfqs-prefixed path (accept)", W, WSRC, "hub_kalshi_send", "rx and rx.fullmatch(path)",
     'path.startswith("/communications/rfqs")'),
    ("hub drops the quotes poll", W, WSRC, "hub_kalshi_send", "rx and rx.fullmatch(path)",
     'rx and rx.fullmatch(path) and "quotes" not in path'),
    ("hub honors probe on any method", W, WSRC, "hub_kalshi_send", "rx = PROBE_HUB.get(method)",
     "rx = PROBE_HUB.get('GET')"),
    ("hub always probe (buy refusals lost)", W, WSRC, "hub_kalshi_send", 'if req.get("scope") == "probe" and', "if True or"),
]
for name, mod, src, fn, old, new in MUT:
    bad = [k for k, v in mutate(mod, src, fn, old, new).items() if not v]
    ok("mutant caught: " + name, bool(bad))
    E._REFUSAL.scope = None
