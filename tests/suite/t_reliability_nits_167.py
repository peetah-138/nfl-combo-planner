# CHECK: group=engine
"""Reliability nits (#167): (1) a 429 on a market page read pauses briefly and retries a bounded number of times, then fails
closed as before; (2) RATE_STREAK is guarded by a lock and still counts exactly under threads; (3) pm_shadow's row cap drops
the oldest rows and keeps the newest; (4) carry_quote returns the lowest YES price among open, sane quotes and always
withdraws its own request. No network, no orders."""
import os, tempfile, importlib.util
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
E.store_open(os.path.join(tempfile.mkdtemp(), "n.db")); E.HERE = tempfile.mkdtemp()


class Resp:
    def __init__(self, code=200, body=None, headers=None):
        self.status_code, self._b, self.headers = code, body or {}, headers or {}
        self.ok = code < 400
    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)
    def json(self):
        return self._b


# ---- 1. 429 pause and bounded retry on the market page read ----
seq, slept, calls = [], [], []
E._series_sleep = slept.append
def get(url, **k):
    calls.append(url)
    return seq.pop(0) if len(seq) > 1 else seq[0]
E.requests.get = get
GOOD = Resp(200, {"markets": [{"ticker": "A"}]})

seq[:] = [Resp(429, headers={"Retry-After": "2"}), GOOD]; del calls[:], slept[:]
ok("a 429 then a good page: the markets come back", E.fetch_series_raw("S", pause_429=True) == [{"ticker": "A"}] and len(calls) == 2)
ok("... after one pause that honours Retry-After", slept == [2.0], slept)

seq[:] = [Resp(429, headers={"Retry-After": "600"}), GOOD]; del calls[:], slept[:]
E.fetch_series_raw("S", pause_429=True)
ok("a huge Retry-After is capped", slept == [E.SERIES_429_CAP], slept)

seq[:] = [Resp(429, headers={"Retry-After": "soon"}), GOOD]; del calls[:], slept[:]
E.fetch_series_raw("S", pause_429=True)
ok("an unreadable Retry-After uses the short default", slept == [E.SERIES_429_WAIT], slept)

seq[:] = [Resp(429)]; del calls[:], slept[:]
try:
    E.fetch_series_raw("S", pause_429=True); raised = False
except requests.HTTPError:
    raised = True
ok("a 429 that never clears fails closed (raises as before)", raised)
ok("... after a bounded number of tries and pauses (never a spin)", len(calls) == E.SERIES_429_TRIES + 1 and len(slept) == E.SERIES_429_TRIES, (calls, slept))
ok("... and the total pause is small", sum(slept) <= E.SERIES_429_CAP * E.SERIES_429_TRIES)

# the default path (callers that hold odds.lock: fetch_series / fetch_markets) never sleeps and fails closed on a 429
seq[:] = [Resp(429, headers={"Retry-After": "2"}), GOOD]; del calls[:], slept[:]
try:
    E.fetch_series_raw("S"); raised = False
except requests.HTTPError:
    raised = True
ok("default path: a 429 raises at once, no sleep, one request", raised and not slept and len(calls) == 1, (calls, slept))
for fn, arg in ((E.fetch_series, "S"), (E.fetch_markets, None)):
    seq[:] = [Resp(429)]; del calls[:], slept[:]
    try:
        fn(arg) if arg else fn(); raised = False
    except requests.HTTPError:
        raised = True
    ok(f"{fn.__name__} (lock-holding callers) fails fast on a 429 with no sleep", raised and not slept and len(calls) == 1, (calls, slept))
ok("the watcher's lock-free pm_shadow pass is the opt-in caller", 'fetch_series_raw(ser, pause_429=True)' in open(os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "watcher", "combo_watcher.py")).read())

seq[:] = [Resp(500)]; del calls[:], slept[:]
try:
    E.fetch_series_raw("S", pause_429=True); raised = False
except requests.HTTPError:
    raised = True
ok("a 500 is not retried or paused (behaviour unchanged)", raised and len(calls) == 1 and not slept)

# ---- 2. RATE_STREAK lock ----
ok("RATE_STREAK has a lock", hasattr(E.RATE_STREAK_LOCK, "acquire"))
class Guarded(dict):              # every read/write of the streak must happen with the lock held
    bad = 0
    def __getitem__(self, k):
        if not E.RATE_STREAK_LOCK.locked(): Guarded.bad += 1
        return super().__getitem__(k)
    def __setitem__(self, k, v):
        if not E.RATE_STREAK_LOCK.locked(): Guarded.bad += 1
        super().__setitem__(k, v)
real_streak = E.RATE_STREAK
E.RATE_STREAK = Guarded(n=0, told=None)
E.RATE_STREAK_N = 10 ** 9
E.rate_limited_refused()
ok("rate_limited_refused touches RATE_STREAK only with the lock held", Guarded.bad == 0, Guarded.bad)
# both resets in combo_market_refused: a good read, and a non-429 failure
E.UNKNOWN_MISSES.clear(); E.LEG_MISSES.clear() if hasattr(E.LEG_MISSES, "clear") else None
E.requests.get = lambda url, **k: Resp(200, {"market": {"allowed_leg_misses": 0}})
E.combo_market_refused("MVE-OK")
ok("the reset after a good market read is under the lock", Guarded.bad == 0, Guarded.bad)
E.requests.get = lambda url, **k: Resp(500)
E.unknown_refused = lambda *a, **k: None
E.combo_market_refused("MVE-BAD")
ok("the reset after a failed (non-429) read is under the lock", Guarded.bad == 0, Guarded.bad)
E.RATE_STREAK = real_streak
ok("the lock is free again afterwards (no deadlock)", E.RATE_STREAK_LOCK.acquire(False) and not E.RATE_STREAK_LOCK.release())

# ---- 3. pm_shadow row cap: oldest go, newest stay ----
E.CFG["polymarket_shadow"] = True
ok("pm_shadow tables created", bool(E._pms_tables()))
E.PMS["tbl"] = E.STORE["db"]
E.store_x("delete from pm_shadow")
NOW = 1_800_000_000.0
E.PMS["max_rows"] = 5
plan = [{"league": "nba", "event": "EV", "ticker": f"T{i}", "team": "Lakers", "opp": "Celtics", "kalshi": 0.5, "sharp": 0.5, "mins": 60.0}
        for i in range(3)]
poly = [("Lakers", "Celtics", 0.6)]
for k in range(4):                                     # 12 rows written in 4 passes, cap 5
    E.pm_shadow_write(plan, poly, NOW + k)
got = [r["ts"] for r in E.store_rows("select ts from pm_shadow order by id")]
ok("over the cap: exactly max_rows remain", len(got) == 5, got)
ok("... and they are the newest ones (oldest pruned)", min(got) >= NOW + 2, got)
ok("the newest pass is whole", sum(1 for t in got if t == NOW + 3) == 3, got)
E.PMS["max_rows"] = 200_000
n0 = len(E.store_rows("select 1 from pm_shadow"))
E.pm_shadow_write(plan, poly, NOW + 4)
ok("under the cap: nothing is pruned", len(E.store_rows("select 1 from pm_shadow")) == n0 + 3)
stmts = []
E.STORE["db"].set_trace_callback(stmts.append)
E.pm_shadow_write(plan, poly, NOW + 5)
E.STORE["db"].set_trace_callback(None)
cap_sql = [x for x in stmts if x.lower().startswith("delete from pm_shadow where id")]
ok("the real cap statement was captured", len(cap_sql) == 1, stmts)
detail = " ".join(str(tuple(dict(r).values())) for r in E.store_rows("explain query plan " + cap_sql[0])) if cap_sql else ""
ok("the real cap delete searches by the primary key, not a full table scan", "SEARCH" in detail and "SCAN pm_shadow" not in detail, detail)

# ---- 4. carry_quote: real behaviour ----
withdrawn, sent = [], []
state = {"quotes": []}
E.can_trade = lambda *a, **k: True
E.withdraw_rfq = lambda m, r: withdrawn.append((m, r)) or True
import time as _t, types
_clock = {"off": 0.0}
E.time = types.SimpleNamespace(**{k: getattr(_t, k) for k in dir(_t) if not k.startswith("_")})   # E's own clock: a sleep moves it, no real waiting
E.time.time = lambda: _t.time() + _clock["off"]
E.time.sleep = lambda s: _clock.__setitem__("off", _clock["off"] + s)
E.hold_refusal = lambda *a, **k: (False, "")
E.rfq_unsure = lambda *a, **k: False
E._my_open_rfqs = lambda *a, **k: []
E.find_collection = lambda legs: "COLL"
def send(method, path, body=None, params=None):
    sent.append((method, path))
    if method == "POST" and "multivariate" in path:
        return {"market_ticker": "KXMVE-Q", "market": {"allowed_leg_misses": 0}}
    if method == "POST":
        return {"id": "rfq9"}
    return {"quotes": state["quotes"]}
E.kalshi_send = send
E.combo_market_refused = lambda *a, **k: False
LEGS = [{"ticker": "KXNFLGAME-26DEC06CINCLE-CIN", "event": "KXNFLGAME-26DEC06CINCLE", "side": "yes"}]
def q(no, status="open"): return {"status": status, "no_bid_dollars": no}

def run(quotes):
    state["quotes"] = quotes; del withdrawn[:], sent[:]
    return E.carry_quote(LEGS)

r = run([q("0.30"), q("0.45"), q("0.38")])
ok("the best (lowest) YES price wins: 1 - 0.45 = 0.55", r is not None and abs(r - 0.55) < 1e-9, r)
ok("... our request is withdrawn exactly once", withdrawn == [("KXMVE-Q", "rfq9")], withdrawn)
r = run([q("0.45", "closed"), q("0.30")])
ok("a quote that is not open is ignored", r is not None and abs(r - 0.70) < 1e-9, r)
r = run([q("0"), q("1.0"), q("")])
ok("out-of-range or empty prices give no quote", r is None and withdrawn == [("KXMVE-Q", "rfq9")], r)
r = run([])
ok("no quotes at all: None, still withdrawn once", r is None and withdrawn == [("KXMVE-Q", "rfq9")], r)
E.hold_refusal = lambda *a, **k: (True, "paused")
r = run([q("0.30")])
ok("trading held: no quote and no request made at all", r is None and not sent and not withdrawn, sent)
E.hold_refusal = lambda *a, **k: (False, "")
E._my_open_rfqs = lambda *a, **k: [{"id": "petes"}]
r = run([q("0.30")])
ok("someone's request already open: no quote, nothing created, nothing withdrawn", r is None and not withdrawn and ("POST", "/communications/rfqs") not in sent, sent)
