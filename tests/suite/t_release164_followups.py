# CHECK: group=engine
"""Release 164 review nits (#917 follow-up): a collection's functional_description is a safety signal; check_combo refuses
(and withdraws) on an unreadable quote price; withdraw_rfq waits before its retry; a 429 on the fallback market read refuses
without counting toward the unreadable-field banner and is re-read sooner. No network, no orders."""
import os, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.console_note = lambda *a, **k: None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

# ---- 1. functional_description ----
ALL = "This collection will only resolve to YES if every associated market resolves to YES."
MISS = "Each combo specifies how many selected legs may miss and still resolve to YES."
base = {"collection_ticker": "KXMVECROSSCATEGORY-R", "series_ticker": "KXMVECROSSCATEGORY", "title": "Cross", "description": "Combo"}
ok("collection: all-must-hit rule text is safe", not E.collection_unsafe(dict(base, functional_description=ALL)))
ok("collection: rule text that lets legs miss is unsafe (no name signal)", E.collection_unsafe(dict(base, functional_description=MISS)))
ok("collection: ... even with a safe-looking name and no field", E.collection_describes_misses(dict(base, functional_description=MISS)))
ok("collection: absent description keeps today's behaviour (safe)", not E.collection_unsafe(dict(base)))
ok("collection: null description is absent", not E.collection_unsafe(dict(base, functional_description=None)))
ok("collection: a description with neither wording nor a miss mention is safe", not E.collection_unsafe(dict(base, functional_description="Pays on a combo.")))
ok("collection: all-must-hit wording with extra spacing / case still safe", not E.collection_unsafe(dict(base, functional_description=ALL.upper().replace(" ", "  "))))
ok("collection: Missouri in the text is not a miss signal", not E.collection_unsafe(dict(base, functional_description="Missouri game combos.")))
ok("collection: unreadable (non-text) description fails closed", E.collection_unsafe(dict(base, functional_description=["x"])))
ok("collection: the name and field checks still apply with a safe description",
   E.collection_unsafe(dict(base, collection_ticker="KXMVECROSSCATEGORY-1MISS-R", functional_description=ALL))
   and E.collection_unsafe(dict(base, allowed_leg_misses=1, functional_description=ALL)))

# ---- 4. withdraw_rfq sleeps before its retry ----
sleeps, calls = [], []
real_sleep, real_send, real_unsure = E.time.sleep, E.kalshi_send, E.mark_rfq_unsure
E.time.sleep = lambda s: sleeps.append(s)
unsure = []
E.mark_rfq_unsure = lambda *a, **k: unsure.append(a)
try:
    def flaky(method, path, *a, **k):
        calls.append(method)
        if len(calls) == 1:
            raise RuntimeError("429 slow down")
        return {}
    E.kalshi_send = flaky
    got = E.withdraw_rfq("KXMVE-W", "rfq1")
    ok("withdraw_rfq: a 429 then success withdraws, after waiting once, with no unsure block", got is True and len(calls) == 2 and len(sleeps) == 1 and sleeps[0] > 0 and not unsure)
    del calls[:], sleeps[:]
    E.kalshi_send = lambda *a, **k: (calls.append(1), (_ for _ in ()).throw(RuntimeError("down")))[1]
    got = E.withdraw_rfq("KXMVE-W", "rfq2")
    ok("withdraw_rfq: two failures still mark the combo unsure (one wait, two tries)", got is False and len(calls) == 2 and len(sleeps) == 1 and len(unsure) == 1)
    del calls[:], sleeps[:]
    E.kalshi_send = lambda *a, **k: calls.append(1) or {}
    ok("withdraw_rfq: a first-try success does not wait", E.withdraw_rfq("KXMVE-W", "rfq3") is True and not sleeps)
finally:
    E.time.sleep, E.kalshi_send, E.mark_rfq_unsure = real_sleep, real_send, real_unsure


# ---- 5. a 429 on the fallback market read ----
class Resp:
    def __init__(self, data, ok_=True, code=200): self.data = data; self.ok = ok_; self.status_code = code
    def json(self): return self.data


state = {"r": None}
E.requests.get = lambda url, **k: state["r"]
E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
E.UNKNOWN_STREAK.update(n=0, told=None)
state["r"] = Resp({}, ok_=False, code=429)
for i in range(8):
    refused = E.combo_market_refused(f"MVE-T{i}")
ok("429 market read: refused (fail closed) and flagged unknown, not a real miss",
   refused is True and "MVE-T0" in E.UNKNOWN_MISSES and "MVE-T0" not in E.LEG_MISSES)
ok("429 market read: not counted toward the unreadable-field banner", E.UNKNOWN_STREAK["n"] == 0)
state["r"] = Resp({}, ok_=False, code=500)
E.combo_market_refused("MVE-S0")
ok("a 500 read still counts toward the streak (control)", E.UNKNOWN_STREAK["n"] == 1)
state["r"] = Resp({"market": {}})
E.combo_market_refused("MVE-S1")
ok("a missing field still counts toward the streak (control)", E.UNKNOWN_STREAK["n"] == 2)
E.UNKNOWN_STREAK.update(n=0, told=None)

# held combo re-read: sooner after a 429 than after a missing field
import time
held = [{"ticker": "T1", "event": "E1", "side": "yes"}]
E.ACCT_COOL.update(until=0.0, fails=0)


E._retry_rand = lambda: 0.0                    # no jitter here: t_pr919_nits covers it


def reread_age(resp):
    E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear(); E.UNKNOWN_MISSES.add("MVE-H")
    state["r"] = resp
    E.combo_legs("MVE-H", {"MVE-H": held})
    return time.monotonic() - E.UNKNOWN_READ["MVE-H"][0]


a429 = reread_age(Resp({}, ok_=False, code=429))
amiss = reread_age(Resp({"market": {"mve_selected_legs": [{"market_ticker": "T1", "event_ticker": "E1"}]}}))
ok("a 429 re-read is retried sooner than a missing-field one", a429 >= E.UNKNOWN_RECHECK - E.UNKNOWN_RETRY_429 - 1 and amiss < 5 and E.UNKNOWN_RETRY_429 < E.UNKNOWN_RECHECK)
ok("... and the 429 one is still flagged (refused)", "MVE-H" in E.UNKNOWN_MISSES)
E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear()

# ---- 2. check_combo: an unreadable quote price refuses and withdraws ----
A = "KXNFLGAME-26DEC06CINCLE-CIN"
def fake_get(url, **k):
    if "KXMVE" in url:
        return Resp({"market": {"mve_selected_legs": [{"market_ticker": A, "event_ticker": "KXNFLGAME-26DEC06CINCLE"}],
                                "mve_collection_ticker": "C", "allowed_leg_misses": 0}})
    return Resp({"market": {"yes_ask_dollars": "0.50", "yes_bid_dollars": "0.48"}})


withdrawn, QUOTE = [], {"v": "not-a-number"}
E.requests.get = fake_get
E.can_trade = lambda *a, **k: True
E.clear_my_rfqs = lambda *a, **k: None
E.withdraw_rfq = lambda m, r: withdrawn.append(r) or True
E.time.sleep = lambda s: None
E.load_json = lambda *a, **k: {}
E.save_json = lambda *a, **k: None
E.kalshi_send = lambda method, path, body=None, params=None: (
    {"id": "rfq9"} if method == "POST" else {"quotes": [{"status": "open", "no_bid_dollars": QUOTE["v"]}]})
out = E.check_combo("KXMVE-Q")
ok("check_combo: an unreadable quote price refuses (an error, no price)", "error" in out and "pays" not in out)
ok("... and our request is withdrawn", withdrawn == ["rfq9"])
del withdrawn[:]
QUOTE["v"] = ["x"]
out = E.check_combo("KXMVE-Q")
ok("check_combo: a non-text quote price refuses too", "error" in out and withdrawn == ["rfq9"])
E.time.sleep = real_sleep
