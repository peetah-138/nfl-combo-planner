# CHECK: group=engine
"""Kalshi rate limit, the real paths (review of PR #863). A fake Kalshi that answers 429 drives the REAL read path
(fetch_account -> _fetch_account -> read_with_retry), mine_page's live read, the watcher's own engine loader and its
retry scheduler (quick_rounds -> maker_retry_round -> maker_pass). On develop the request counts are 30 (10 background
reads after a 429) and 24 (6 callers at once); here they are 0 and 4.
Proves: background reads send nothing during the cooldown; callers at once share one read; the live loop's read for
auto cash-out ignores the cooldown and the shared-read lock (its own 429 still slows everyone else); the cooldown runs
on the monotonic clock (a wall clock set back an hour changes nothing); a cooldown never passes 60 s; the standing
orders retry runs after the backoff, at most 5 times, then gives up, and is dropped when standing orders are off; the
watcher's two engine copies share one cooldown. No money figures anywhere."""
import os, io, sys, time, threading, tempfile, contextlib, importlib.util
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
sys.argv = ["combo_watcher.py", "--webapp"]
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return fn(*a, **k)


E = quiet(W.load_engine)
E.hub_up = lambda: False
E.CFG["kalshi_key_id"] = "fake-key-id"
E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
E.load_private_key = lambda text: object()
E.note_pots = lambda bal: None
E._read_sleep = lambda s: None
E._cool_rand = lambda: 0.0


def http(code, retry_after=None):
    r = requests.Response(); r.status_code = code
    if retry_after is not None:
        r.headers["Retry-After"] = str(retry_after)
    return requests.HTTPError(f"{code}", response=r)


fake = {"calls": 0, "err": None, "delay": 0.0}


def kalshi_step():
    fake["calls"] += 1
    if fake["delay"]:
        time.sleep(fake["delay"])
    if fake["err"] is not None:
        raise fake["err"]


E.account_pages = lambda key, kid, path, field, params=None: (kalshi_step(), [])[1]
E.all_positions = lambda key, kid, strict=False: (kalshi_step(), [])[1]
E.account_get = lambda key, kid, path, params=None: (kalshi_step(), {"balance": 5000})[1]


def reset():
    if hasattr(E, "acct_cooldown_clear"):           # (develop has no cooldown at all: the counts below then FAIL, not crash)
        E.acct_cooldown_clear()
    E.ACCT_CACHE.update(at=0, value=None)
    getattr(E, "MAKER_RETRY", {}).clear()
    fake.update(calls=0, err=None, delay=0.0)


def mine(live=True):
    try:
        quiet(E.mine_page, live)                      # the page build after the read is not what is tested here
    except Exception:
        pass


# 1) after a 429, 10 background reads send nothing (develop: 30)
reset(); fake["err"] = http(429)
quiet(E.fetch_account, 60, True); c0 = fake["calls"]
for _ in range(10):
    quiet(E.fetch_account, 60, True)
ok("after a 429, 10 background reads send 0 requests (develop sent 30)", fake["calls"] - c0 == 0)

# 2) six simultaneous callers: one read of 4 requests (develop: 24)
reset(); fake["delay"] = 0.05
ts = [threading.Thread(target=lambda: E.fetch_account(60, True)) for _ in range(6)]
[t.start() for t in ts]; [t.join() for t in ts]
ok("6 simultaneous callers send 4 requests (develop sent 24)", fake["calls"] == 4)

# 3) the live loop's read for auto cash-out ignores the cooldown and the shared-read lock
E.can_trade = lambda: True
E.CFG["auto_sell"] = True
E.MINE.update(all_games={}, book={}, notes=[])
reset(); fake["err"] = http(429, retry_after=30)
quiet(E.fetch_account, 60, True)                  # the cooldown is now on
fake["err"] = None; c0 = fake["calls"]
quiet(E.fetch_account, 60, True)
ok("cooldown on: a background read sends nothing", fake["calls"] == c0)
mine()
ok("auto cash-out on: the live loop's read goes out during the cooldown (4 requests)", fake["calls"] - c0 == 4)
ok("...and (r160 follow-up) its good answer does NOT end the cooldown for the other callers", E.acct_cooldown_left() > 0)

E.CFG["auto_sell"] = False
reset(); fake["err"] = http(429, retry_after=30); quiet(E.fetch_account, 60, True); fake["err"] = None; c0 = fake["calls"]
E.ACCT_LIVE_BYPASS["at"] = float("-inf")
mine()
ok("auto cash-out OFF: (r160) the live loop's read still goes out once during a cooldown, so alerts are not dropped", fake["calls"] - c0 == 4)
E.CFG["auto_sell"] = True

reset(); fake["delay"] = 1.5
t = threading.Thread(target=lambda: E.fetch_account(60, True)); t.start(); time.sleep(0.2)
fake["delay"] = 0.0
t0 = time.time(); mine(); took = time.time() - t0
ok("a web-app read in flight: the live loop's read does not queue behind it", took < 1.0)
t.join()

reset(); fake["err"] = http(429, retry_after=30)
mine()
fake["err"] = None; c0 = fake["calls"]
quiet(E.fetch_account, 60, True)
ok("a 429 on the live loop's read still starts the cooldown for background callers", fake["calls"] == c0)
r = quiet(E.fetch_account, 0, True)
ok("the pre-sale read still goes out during the cooldown", fake["calls"] - c0 == 4 and r[0] is not None)
reset(); fake["err"] = http(429)
r = quiet(E.fetch_account, 0, True)
ok("the pre-sale read fails closed on a 429 (no bets)", r[0] is None)

# 4) the cooldown runs on the monotonic clock: a wall clock set back an hour changes nothing
reset(); fake["err"] = http(429, retry_after=10)
quiet(E.fetch_account, 60, True)
real = time.time
time.time = lambda: real() - 3600
try:
    left = E.acct_cooldown_left()
    fake["err"] = None; c0 = fake["calls"]
    quiet(E.fetch_account, 60, True)
    sent = fake["calls"] - c0
finally:
    time.time = real
ok("wall clock set back 1 hour: the cooldown is still about 10 s, not 3610 s", 5 < left <= 11)
ok("wall clock set back 1 hour: reads are held for the real 10 s", sent == 0)
reset(); fake["err"] = http(429, retry_after="1000000")
quiet(E.fetch_account, 60, True)
ok("a huge Retry-After never pushes a cooldown past 60 s", E.acct_cooldown_left() <= 60.0)
E._cool_rand = lambda: 1.0
E.acct_cooldown_clear()
for _ in range(8):
    w = E.acct_cooldown_start(http(429))
ok("full jitter on the longest backoff stays within 60 s in total", w <= 60.0)
E._cool_rand = lambda: 0.0
E.ACCT_COOL["until"] = time.monotonic() + 10000
ok("defensive clamp: a corrupt value is never reported over 75 s", E.acct_cooldown_left() <= 75.0)
reset()

# 5) the standing-orders retry scheduler, through the watcher's own quick_rounds / maker_retry_round
E.CFG["maker_mode"] = "on"
E.trading_paused = lambda: False
E.role_backup = lambda: False
E.maker_open = lambda mode=None: []
E.store_rows = lambda *a, **k: []
posted = []
E._maker_post = lambda *a, **k: posted.append(a)
E.STORE["db"] = object()
E.load_book_state = lambda snap: {}
E.week_games = lambda m: ({}, None, None)
E.fetch_markets = lambda: {}
E.attach_fair = lambda games, book: None


class FakeOdds:
    lock = threading.RLock()

    def engine(self):
        return E

    def get(self, code, kind=""):
        return {}


W.log = lambda *a, **k: None
odds = FakeOdds()
code = E.LEAGUE["code"]
reset(); fake["err"] = http(429, retry_after=5)
quiet(E.maker_pass, {}, {}, None, lambda m: None)
ok("a failed spend check books one retry and posts nothing", not posted and code in E.MAKER_RETRY)
E.MAKER_RETRY[code]["at"] = time.monotonic() + 1.2
E.ACCT_COOL["until"] = 0
n0 = fake["calls"]
quiet(W.quick_rounds, odds, None, time.time() + 4, 1000)     # gap 1000: no full quick round, only the retry scheduler
ok("quick_rounds runs the retry after the backoff", fake["calls"] > n0 and E.MAKER_RETRY[code]["n"] >= 2)
ok("...and the retry posts nothing while Kalshi says 429", not posted)
tries = 0
for _ in range(10):
    if E.maker_retry_due()[1] is None and not E.maker_retry_due()[0]:
        break
    E.MAKER_RETRY[code]["at"] = 0
    E.ACCT_COOL["until"] = 0
    quiet(W.maker_retry_round, odds, None)
    tries += 1
ok("it tries at most 5 times in all, then gives up", E.MAKER_RETRY[code]["n"] == E.MAKER_RETRY_MAX == 5)
ok("given up: nothing is due and nothing is waited for", E.maker_retry_due() == ([], None))
n1 = fake["calls"]
quiet(W.maker_retry_round, odds, None)
ok("given up: the scheduler sends nothing more", fake["calls"] == n1 and not posted)

reset(); fake["err"] = http(429, retry_after=5)
quiet(E.maker_pass, {}, {}, None, lambda m: None)
fake["err"] = None; E.MAKER_RETRY[code]["at"] = 0; E.ACCT_COOL["until"] = 0
quiet(W.maker_retry_round, odds, None)
ok("a retry that reads fine runs the check and clears itself", code not in E.MAKER_RETRY)

reset(); fake["err"] = http(429, retry_after=5)
quiet(E.maker_pass, {}, {}, None, lambda m: None)
ok("(setup) a retry is booked", code in E.MAKER_RETRY)
E.CFG["maker_mode"] = "off"
n1 = fake["calls"]
quiet(E.maker_pass, {}, {}, None, lambda m: None)
ok("standing orders off: the retry entry is cleared (it stayed due forever)", code not in E.MAKER_RETRY)
ok("standing orders off: no account read, nothing posted", fake["calls"] == n1 and not posted)
E.CFG["maker_mode"] = "on"

# 6) the retry clock is monotonic too: a due retry stays due when the wall clock is set back
reset()
E.maker_retry_note(code)
E.MAKER_RETRY[code]["at"] = time.monotonic() - 1
time.time = lambda: real() - 3600
try:
    due = E.maker_retry_due()[0]
finally:
    time.time = real
ok("a due retry stays due when the wall clock is set back", due == [code])
E.maker_retry_note(code)
E.MAKER_RETRY[code]["n"] = 1
E.MAKER_RETRY.pop(code, None)
time.time = lambda: real() - 3600
try:
    E.maker_retry_note(code)
    wait = E.maker_retry_due()[1]
finally:
    time.time = real
ok("a new retry's wait is its real backoff when the wall clock is set back", wait is not None and 0 <= wait <= 75)

# 7) the watcher's two engine copies share ONE cooldown and ONE read lock
E2 = quiet(W.load_engine)
ok("a second engine copy shares the cooldown and the read lock", E2.ACCT_COOL is E.ACCT_COOL and E2._ACCT_FLIGHT is E._ACCT_FLIGHT)
reset(); fake["err"] = http(429, retry_after=20)
quiet(E.fetch_account, 60, True)
ok("a 429 seen by one copy slows the other", E2.acct_cooldown_left() > 15)
reset()

# ---- r160 nits (post-Release-160 review of #863) ----
real_fa = E.fetch_account
E.CFG["maker_mode"] = "on"

# n1) one good read does not reset the escalation: the cooldown ends, the step only decays by one
reset()
E.ACCT_COOL.update(until=time.monotonic() + 30, fails=4)
r = quiet(E.fetch_account, 0, True)
ok("n1 a good urgent read leaves the cooldown for the others (r160 follow-up)", r[0] is not None and E.acct_cooldown_left() > 0)
E.ACCT_COOL["until"] = 0.0
E.ACCT_COOL["fails"] = 4
r = quiet(E.fetch_account, 0, True)
ok("n1 a genuine good read (no cooldown on) keeps the cooldown off", r[0] is not None and E.acct_cooldown_left() == 0)
ok("n1 ...and the back-off escalation only steps down by one (4 -> 3), not back to 0", E.ACCT_COOL["fails"] == 3)
fake["err"] = http(429)
quiet(E.fetch_account, 0, True)
ok("n1 the next 429 climbs from the kept step (40 s, not the 5 s start)", E.acct_cooldown_left() > 30)
reset()

# n2) auto sell OFF: the live loop's read is exempt from a cooldown (throttled), so alerts are not dropped
E.CFG["auto_sell"] = False
E.MINE.update(all_games={}, book={}, notes=[])
reset(); fake["err"] = http(429, retry_after=30); quiet(E.fetch_account, 60, True)
fake["err"] = None; E.ACCT_LIVE_BYPASS["at"] = float("-inf"); c0 = fake["calls"]
mine()
ok("n2 auto sell off, cooldown on: the live loop's read goes out (4 requests)", fake["calls"] - c0 == 4)
reset(); fake["err"] = http(429, retry_after=30); quiet(E.fetch_account, 60, True)
fake["err"] = None; E.ACCT_LIVE_BYPASS["at"] = time.monotonic(); c0 = fake["calls"]
mine()
ok("n2 ...but not more than one bypassing read per 5 s (no hammering)", fake["calls"] == c0)
reset(); E.ACCT_LIVE_BYPASS["at"] = float("-inf")
ok("n2 no cooldown: an ordinary background read, not urgent", E.live_read_urgent() is False)
E.CFG["auto_sell"] = True

# n3) urgent travels through hub_call; the hub's lock wait is under the web app's 30 s
seen = []
E.hub_up = lambda: True
E.hub_call = lambda op, timeout=0, **kw: (seen.append((op, timeout, dict(kw))), {"value": [[], 7.0, "n"]})[1]
reset()
quiet(real_fa, 60, True, urgent=True)
ok("n3 an urgent read asks the hub urgently", seen and seen[-1][2] == {"urgent": True})
reset(); seen.clear()
quiet(real_fa, 60, True)
ok("n3 an ordinary read sends no flags", seen and seen[-1][2] == {})
reset(); seen.clear()
quiet(real_fa, 0, True)
ok("n3 a guard read still sends fresh only", seen and seen[-1][2] == {"fresh": True})
E.hub_up = lambda: False
ok("n3 the hub's wait for the read lock is under the app's 30 s hub timeout", 0 < E.HUB_FLIGHT_WAIT < 30)
wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
hubsrc = wsrc.split('if op == "account":')[1].split('if op == "pots":')[0]
ok("n3 the hub passes urgent through and the shorter lock wait to fetch_account",
   'req.get("urgent")' in hubsrc and "HUB_FLIGHT_WAIT" in hubsrc and "acct_moved" in hubsrc)
reset(); fake["delay"] = 0.0
E._ACCT_FLIGHT.acquire()
t0 = time.time()
try:
    quiet(E.fetch_account, 60, True, False, 0.3)
finally:
    E._ACCT_FLIGHT.release()
ok("n3 a short flight_wait gives up waiting on the lock quickly (and still reads)", time.time() - t0 < 5 and fake["calls"] == 4)

# n4) the retry's account read happens BEFORE odds.lock is taken (it can wait up to 45 s for the shared-read lock)
reset()
held_during = []
E.fetch_account = lambda *a, **k: (held_during.append(FakeOdds.lock._is_owned()), (None, None, "x"))[1]
E.MAKER_RETRY[code] = {"at": 0, "n": 1}
quiet(W.maker_retry_round, odds, None)
E.fetch_account = real_fa
ok("n4 maker_retry_round makes its first (possibly slow) account read without holding odds.lock", bool(held_during) and held_during[0] is False)

# n5) a maker pass that raises before its spend check backs the entry off (still capped at 5), buys nothing
reset(); posted.clear()
real_mrp = E.maker_retry_pass


def boom(*a, **k):
    raise RuntimeError("boom")


E.maker_retry_pass = boom
E.MAKER_RETRY[code] = {"at": 0, "n": 1}
quiet(W.maker_retry_round, odds, None)
ok("n5 a raising pass is backed off, not left due", E.MAKER_RETRY[code]["n"] == 2 and E.MAKER_RETRY[code]["at"] > time.monotonic())
ok("n5 ...so it is not due on the next quick round", E.maker_retry_due()[0] == [])
for _ in range(10):
    E.MAKER_RETRY[code]["at"] = 0
    quiet(W.maker_retry_round, odds, None)
ok("n5 it gives up after 5 tries even if it keeps raising", E.MAKER_RETRY[code]["n"] == E.MAKER_RETRY_MAX and E.maker_retry_due()[0] == [])
ok("n5 nothing was posted on an exception (fail closed)", not posted)
E.MAKER_RETRY.pop(code, None)


def late(*a, **k):
    E.MAKER_RETRY.pop(code, None)
    raise RuntimeError("late")


E.maker_retry_pass = late
E.MAKER_RETRY[code] = {"at": 0, "n": 1}
quiet(W.maker_retry_round, odds, None)
ok("n5 a pass that raised AFTER its check ran does not book a new retry", code not in E.MAKER_RETRY)
E.maker_retry_pass = real_mrp

# n6) autosell_pass reads the account uncached (max_age=0, a guard read that skips the cooldown) while auto cash-out is on (take-profit orders are not skipped)
reset(); calls6 = []
E.fetch_account = lambda *a, **k: (calls6.append(dict(k)), (None, None, "x"))[1]
E.AUTOSELL = True
E.CFG["tp_auto"] = True; E.CFG["auto_sell"] = True
E.can_trade = lambda: True
E.MINE["busy"] = False
E.resting_sells = lambda *a, **k: {}
try:
    quiet(E.autosell_pass)
except Exception:
    pass
ok("n6 autosell_pass asks for an urgent, fresh guard read (urgent and max_age=0) while auto sell is on", calls6 and calls6[0].get("max_age") == 0 and calls6[0].get("urgent") is True)
E.fetch_account = real_fa

# n7) a plain poll during a cooldown is not "money moved"; buy-safety (fresh) and sell (urgent) reads still are
newer = time.time()
real_ms = E.money_seen
E.money_seen = lambda: newer
reset()
ok("n7 no cooldown: money newer than the cache counts as moved", E.acct_moved(newer - 100) is True)
E.ACCT_COOL["until"] = time.monotonic() + 30
ok("n7 cooldown on: a plain poll is NOT moved (no max_age=0 bypass)", E.acct_moved(newer - 100) is False)
ok("n7 cooldown on: a buy-safety (fresh) read still is", E.acct_moved(newer - 100, fresh=True) is True)
ok("n7 cooldown on: a sell (urgent) read still is", E.acct_moved(newer - 100, urgent=True) is True)
E.money_seen = real_ms
reset()

# ---- r160 follow-up (Opus review of #869) ----
# f1) a 429 on a bypass read restarts the cooldown
reset(); fake["err"] = http(429); quiet(E.fetch_account, 60, True)
E.ACCT_COOL["until"] = time.monotonic() + 0.5; f0 = E.ACCT_COOL["fails"]
fake["err"] = http(429); c0 = fake["calls"]
quiet(E.fetch_account, 0, True)
ok("f1 a bypass read really went out and got the 429", fake["calls"] > c0)
ok("f1 a 429 on a bypass read restarts the cooldown (longer than the 0.5 s left) and climbs the step",
   E.acct_cooldown_left() > 2 and E.ACCT_COOL["fails"] == f0 + 1)

# f2) a bypass read does not clear `until` for other callers; no step decay either
reset(); E.ACCT_COOL.update(until=time.monotonic() + 30, fails=3); fake["err"] = None; c0 = fake["calls"]
r = quiet(E.fetch_account, 0, True)
ok("f2 a good bypass read answered", r[0] is not None and fake["calls"] > c0)
ok("f2 ...but the shared cooldown and step are untouched for everyone else", E.acct_cooldown_left() > 25 and E.ACCT_COOL["fails"] == 3)
c0 = fake["calls"]; quiet(E.fetch_account, 60, True)
ok("f2 ...so a background caller still sends nothing", fake["calls"] == c0)
E.acct_cooldown_good(bypass=True)
ok("f2 acct_cooldown_good(bypass=True) is a no-op", E.acct_cooldown_left() > 25 and E.ACCT_COOL["fails"] == 3)
E.ACCT_COOL["until"] = 0.0
E.acct_cooldown_good()
ok("f2 only a genuine good read (acct_cooldown_good) clears it and steps down", E.acct_cooldown_left() == 0 and E.ACCT_COOL["fails"] == 2)

# f3) the bypass throttle grows with the cooldown step (and never drops under the 5 s base)
E.CFG["auto_sell"] = False
secs = []
for fails in (1, 2, 3, 4, 5, 8):
    reset(); E.ACCT_COOL.update(until=time.monotonic() + 600, fails=fails)
    secs.append(E.acct_step_secs())
    E.ACCT_LIVE_BYPASS["at"] = time.monotonic() - 6.0       # 6 s ago
    short = E.live_read_urgent()
    E.ACCT_LIVE_BYPASS["at"] = float("-inf")
    ok(f"f3 step {fails}: a bypass 6 s after the last is {'allowed' if fails == 1 else 'throttled'}", short is (fails == 1))
    E.ACCT_LIVE_BYPASS["at"] = time.monotonic() - (secs[-1] + 1.0)
    ok(f"f3 step {fails}: once the step ({secs[-1]:.0f} s) has passed it is allowed", E.live_read_urgent() is True)
ok("f3 throttle steps 5, 10, 20, 40, 60, 60 s", secs == [5.0, 10.0, 20.0, 40.0, 60.0, 60.0])
E.CFG["auto_sell"] = True
reset()

# f4) the watcher's two engine copies share the bypass state
E3 = quiet(W.load_engine)
ok("f4 a third engine copy shares the live-loop bypass state", E3.ACCT_LIVE_BYPASS is E.ACCT_LIVE_BYPASS and E2.ACCT_LIVE_BYPASS is E.ACCT_LIVE_BYPASS)
E.CFG["auto_sell"] = False; E3.CFG["auto_sell"] = False
E3.sell_read_urgent = lambda: False; E.sell_read_urgent = lambda: False
reset(); E.ACCT_COOL.update(until=time.monotonic() + 30, fails=1); E.ACCT_LIVE_BYPASS["at"] = float("-inf")
first = E.live_read_urgent(); second = E3.live_read_urgent()
ok("f4 one copy's bypass throttles the other (not one per copy)", first is True and second is False)
reset(); E.ACCT_LIVE_BYPASS["at"] = float("-inf")

# f5) an engine copy lacking ACCT_COOL never raises when another copy's bypass state was shared first
import types
_saved = dict(W._COOL_SHARED)
W._COOL_SHARED.clear()
try:
    _a = types.SimpleNamespace(ACCT_LIVE_BYPASS={"at": float("-inf")}); _b = types.SimpleNamespace(ACCT_LIVE_BYPASS={"at": float("-inf")})
    W.share_account_cooldown(_a)                   # no ACCT_COOL: the bypass state is shared, the cooldown is not
    try:
        W.share_account_cooldown(_b); raised = False
    except (AttributeError, KeyError):
        raised = True
    ok("f5 an engine copy without ACCT_COOL does not raise (no KeyError)", not raised and _b.ACCT_LIVE_BYPASS is _a.ACCT_LIVE_BYPASS)
finally:
    W._COOL_SHARED.clear(); W._COOL_SHARED.update(_saved)

# g) (r161 nits)
# g1) the bypass clock starts at -inf, so the first bypass read is never throttled even when the monotonic clock is tiny
_saved_mono = E.time.monotonic
try:
    reset(); E.ACCT_LIVE_BYPASS["at"] = float("-inf")
    E.time.monotonic = lambda: 1.0      # a freshly started process: tiny clock
    E.ACCT_COOL.update(until=31.0, fails=1)
    ok("g1 first bypass read goes out with a tiny monotonic clock", quiet(E.live_read_urgent) is True)
    ok("g1 ...and the next one inside the same step is throttled", quiet(E.live_read_urgent) is False)
finally:
    E.time.monotonic = _saved_mono

# g2) a good read that began before another thread's 429 must not wipe that cooldown
reset()
_orig_pages = E.account_pages
_fired = []
def _race_pages(key, kid, path, field, params=None):
    if not _fired:
        _fired.append(1)
        E.acct_cooldown_start(http(429, retry_after=30))       # another thread's 429 lands while this read is in flight
    return []
E.account_pages = _race_pages
quiet(E.fetch_account, 60, True)
E.account_pages = _orig_pages
ok("g2 a read that started outside a cooldown does not wipe one started while it ran", E.acct_cooldown_left() > 0 and E.ACCT_COOL["fails"] >= 1)
reset()
quiet(E.fetch_account, 60, True)
ok("g2 an ordinary good read outside a cooldown still ends it", E.acct_cooldown_left() <= 0)
reset(); E.ACCT_COOL.update(until=time.monotonic() - 1, fails=2)
E.acct_cooldown_good(False, time.monotonic())
ok("g2 an already-expired cooldown is cleared by a later good read", E.ACCT_COOL["until"] == 0.0 and E.ACCT_COOL["fails"] == 1)
