# CHECK: group=engine
"""PR #919 review nits (stricter only, nothing buys more): a 429 re-read backs off (25 s plus bounded jitter) and still refuses;
a long 429 run on the fallback market read raises one rate-limit note per 6 hours; an unreadable quote price in get_offer and
carry_quote fails closed and withdraws our request once. No network, no orders."""
import os, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.console_note = lambda *a, **k: None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)


class Resp:
    def __init__(self, data, ok_=True, code=200): self.data = data; self.ok = ok_; self.status_code = code
    def json(self): return self.data


state = {"r": None}
E.requests.get = lambda url, **k: state["r"]
real_print = print

# ---- 1. a 429 re-read backs off, with bounded jitter ----
import time
held = [{"ticker": "T1", "event": "E1", "side": "yes"}]
E.ACCT_COOL.update(until=0.0, fails=0)


def age_after_429(rand):
    E._retry_rand = lambda: rand
    E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear(); E.UNKNOWN_MISSES.add("MVE-H")
    state["r"] = Resp({}, ok_=False, code=429)
    got = E.combo_legs("MVE-H", {"MVE-H": held})
    wait_left = E.UNKNOWN_RECHECK - (time.monotonic() - E.UNKNOWN_READ["MVE-H"][0])   # seconds until the next re-read
    return wait_left, got


lo, got = age_after_429(0.0)
hi, _ = age_after_429(1.0)
ok("429 re-read waits at least 20 s (no jitter)", 20 <= lo <= E.UNKNOWN_RECHECK and abs(lo - E.UNKNOWN_RETRY_429) < 1)
ok("jitter only lengthens the wait, bounded by UNKNOWN_RETRY_429_JITTER", lo <= hi <= lo + E.UNKNOWN_RETRY_429_JITTER + 1)
ok("the longest wait never exceeds the normal recheck", hi <= E.UNKNOWN_RECHECK)
ok("the 429 re-read is still refused (flagged unknown, legs not trusted as fine)", "MVE-H" in E.UNKNOWN_MISSES and "MVE-H" not in E.LEG_MISSES)
E._retry_rand = E.random.random
ok("jitter source is random by default and in [0, 1)", 0 <= E._retry_rand() < 1)
# meanwhile (inside the wait) no second request goes out
calls = []
E.requests.get = lambda url, **k: calls.append(url) or Resp({}, ok_=False, code=429)
E.combo_legs("MVE-H", {"MVE-H": held})
ok("inside the wait the combo is not re-read, and stays refused", not calls and "MVE-H" in E.UNKNOWN_MISSES)
# ...and never while Kalshi has us paused
E.UNKNOWN_READ["MVE-H"] = (time.monotonic() - 1000, held)
E.ACCT_COOL.update(until=time.monotonic() + 60, fails=1)
E.combo_legs("MVE-H", {"MVE-H": held})
ok("an account cooldown still blocks the re-read", not calls and "MVE-H" in E.UNKNOWN_MISSES)
E.ACCT_COOL.update(until=0.0, fails=0)
E.UNKNOWN_MISSES.clear(); E.UNKNOWN_READ.clear()

# ---- 2. a long 429 run raises one rate-limit note per 6 hours ----
E.requests.get = lambda url, **k: state["r"]
sent = []
E.RATELIMIT_HOOK = lambda n: sent.append(n)
real_thread = E.threading.Thread


class Inline:
    def __init__(self, target=None, args=(), **k): self.t, self.a = target, args
    def start(self): self.t(*self.a)


E.threading.Thread = Inline
try:
    E.RATE_STREAK.update(n=0, told=None); E.UNKNOWN_STREAK.update(n=0, told=None)
    E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear()
    state["r"] = Resp({}, ok_=False, code=429)
    for i in range(E.RATE_STREAK_N - 1):
        refused = E.combo_market_refused(f"MVE-R{i}")
    ok("below the threshold: refused, no note", refused is True and not sent and E.RATE_STREAK["n"] == E.RATE_STREAK_N - 1)
    ok("429s never feed the unreadable-field banner", E.UNKNOWN_STREAK["n"] == 0)
    E.combo_market_refused("MVE-R-last")
    ok("at the threshold: exactly one note, still refused", len(sent) == 1 and sent[0] == E.RATE_STREAK_N and "MVE-R-last" in E.UNKNOWN_MISSES)
    for i in range(50):
        E.combo_market_refused(f"MVE-S{i}")
    ok("more 429s inside 6 hours: no second note", len(sent) == 1)
    E.RATE_STREAK["told"] -= E.RATE_BANNER_GAP + 1
    E.combo_market_refused("MVE-again")
    ok("after 6 hours the next refusal sends one more note", len(sent) == 2)
    E.combo_market_refused("MVE-again2")
    ok("... and only one", len(sent) == 2)
    ok("the gap is 6 hours", E.RATE_BANNER_GAP == 6 * 3600)
    # a read that works (or a non-429 failure) resets the run
    state["r"] = Resp({"market": {"allowed_leg_misses": 0}})
    ok("a good read is not refused", E.combo_market_refused("MVE-G") is False and E.RATE_STREAK["n"] == 0)
    del sent[:]; E.RATE_STREAK.update(n=0, told=None)
    for i in range(E.RATE_STREAK_N - 1):
        state["r"] = Resp({}, ok_=False, code=429); E.combo_market_refused(f"MVE-X{i}")
    state["r"] = Resp({}, ok_=False, code=500); E.combo_market_refused("MVE-500")
    state["r"] = Resp({}, ok_=False, code=429); E.combo_market_refused("MVE-Y")
    ok("a run broken by a non-429 starts over (no note)", not sent and E.RATE_STREAK["n"] == 1)
    E.RATELIMIT_HOOK = lambda n: (_ for _ in ()).throw(RuntimeError("push down"))
    E.RATE_STREAK.update(n=E.RATE_STREAK_N - 1, told=None)
    state["r"] = Resp({}, ok_=False, code=429)
    ok("a failing hook never breaks the refusal", E.combo_market_refused("MVE-Z") is True)
finally:
    E.threading.Thread = real_thread
src = open("wtest/combo_watcher.py").read()
ok("the watcher wires the note to its push", "E.RATELIMIT_HOOK = ratelimit_alert" in src and "def ratelimit_alert" in src)
ok("the note has no dollar amounts", "$" not in src.split("def ratelimit_alert")[1].split("def auto_updates")[0])

# ---- 3. get_offer / carry_quote: an unreadable quote price fails closed and withdraws once ----
withdrawn, deleted, QUOTE = [], [], {"v": "not-a-number"}
E.can_trade = lambda *a, **k: True
E.clear_my_rfqs = lambda *a, **k: None
E.withdraw_rfq = lambda m, r: withdrawn.append(r) or True
E.time.sleep = lambda s: None
E.hold_refusal = lambda *a, **k: (False, "")
E.rfq_unsure = lambda *a, **k: False
E._my_open_rfqs = lambda *a, **k: []
E.find_collection = lambda legs: "COLL"
E.week_spend = lambda: 0.0
E.set_league("nfl"); E.CFG["budget"] = 500
E.requests.get = lambda url, **k: Resp({"market": {"mve_selected_legs": [], "allowed_leg_misses": 0}})


def send(method, path, body=None, params=None):
    if method == "DELETE":
        deleted.append(path)
        return {}
    if method == "POST" and "multivariate" in path:
        return {"market_ticker": "KXMVE-Q", "market": {"allowed_leg_misses": 0}}
    if method == "POST":
        return {"id": "rfq9"}
    return {"quotes": [{"status": "open", "no_bid_dollars": QUOTE["v"]}]}


E.kalshi_send = send
LEGS = [{"ticker": "KXNFLGAME-26DEC06CINCLE-CIN", "event": "KXNFLGAME-26DEC06CINCLE", "side": "yes"}]
E.CTX.update(combos=[{"legs": LEGS}], stake=5, offers={})
for bad_value in ("not-a-number", ["x"], {"a": 1}):
    QUOTE["v"] = bad_value
    del withdrawn[:], deleted[:]
    out = E.get_offer(1)
    ok(f"get_offer: an unreadable quote price ({type(bad_value).__name__}) refuses with an error and no offer",
       "error" in out and "pays" not in out and "ok" not in out)
    ok("... and our request is withdrawn exactly once, never left open", withdrawn == ["rfq9"] and not deleted)
    del withdrawn[:], deleted[:]
    got = E.carry_quote(LEGS)
    ok(f"carry_quote: an unreadable quote price ({type(bad_value).__name__}) gives no quote", got is None)
    ok("... and its request is withdrawn exactly once", withdrawn == ["rfq9"] and not deleted)
QUOTE["v"] = "0.40"
del withdrawn[:]
ok("carry_quote: a readable price still works (control)", abs(E.carry_quote(LEGS) - 0.6) < 1e-9 and withdrawn == ["rfq9"])
