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
ok("...and its good answer ends the cooldown", E.acct_cooldown_left() == 0)

E.CFG["auto_sell"] = False
reset(); fake["err"] = http(429, retry_after=30); quiet(E.fetch_account, 60, True); fake["err"] = None; c0 = fake["calls"]
mine()
ok("auto cash-out OFF: the live loop's read waits out the cooldown like any background read", fake["calls"] == c0)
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
