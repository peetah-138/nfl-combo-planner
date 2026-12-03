# CHECK: group=engine
"""Kalshi rate limit (release 159 logs: "Kalshi asked us to slow down", standing orders left unchecked for ~10 min).
A fake Kalshi that answers 429 drives the REAL read path (fetch_account -> _fetch_account -> read_with_retry, cap_bets,
week_spend, maker_pass). Proves: a 429 starts one shared cooldown that honours Retry-After; during it background reads
send NOTHING (old code re-sent the whole burst every time); concurrent background callers share one read; a guard read
(max_age=0, the sell path) is never held back; the cap check still fails closed (CapUnknown, nothing posted); and a
failed standing-orders check is looked at again after the cooldown instead of at the next 10-minute round."""
import os, io, time, threading, tempfile, contextlib, importlib.util
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

E.hub_up = lambda: False
E.CFG["kalshi_key_id"] = "fake-key-id"
E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
E.load_private_key = lambda text: object()
E.note_pots = lambda bal: None
E._read_sleep = lambda s: None
E._cool_rand = lambda: 0.0                      # no jitter, so the numbers are exact (jitter has its own check below)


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
    E.acct_cooldown_clear()
    E.ACCT_CACHE.update(at=0, value=None)
    E.MAKER_RETRY.clear()
    fake.update(calls=0, err=None, delay=0.0)


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return fn(*a, **k)


# 1) a 429 that survives the retries starts the shared cooldown and honours Retry-After
reset()
fake["err"] = http(429, retry_after=7)
r = quiet(E.fetch_account, 60, True)
left = E.acct_cooldown_left()
ok("429: the read fails with the slow-down note (nothing guessed)", r[0] is None and "slow down" in (r[2] or ""))
ok("429: cooldown honours Retry-After (7 s)", 6.5 < left <= 7.5)

# 2) during the cooldown background reads send nothing at all
before = fake["calls"]
for _ in range(10):
    r = quiet(E.fetch_account, 60, True)
ok("cooldown: 10 background reads send zero requests to Kalshi", fake["calls"] == before)
ok("cooldown: they still fail like a failed read (no value, same note)", r[0] is None and "slow down" in (r[2] or ""))

# 3) fail closed: the cap check cannot be answered from a failed read with no fresh copy
try:
    E.cap_bets(); capped = False
except E.CapUnknown:
    capped = True
ok("cap check during cooldown with no fresh read: CapUnknown (never $0)", capped)

# 4) a guard read (max_age=0, the sell path) is never held back by the cooldown
fake["err"] = None
before = fake["calls"]
r = quiet(E.fetch_account, 0, True)
ok("guard read during cooldown still tries and succeeds", r[0] is not None and fake["calls"] - before == 4)
ok("(r160 follow-up) a good guard read sent through the cooldown leaves it on for the other callers", E.acct_cooldown_left() > 0)
E.acct_cooldown_good()
ok("a genuine good read (acct_cooldown_good) ends the cooldown", E.acct_cooldown_left() == 0)

# 5) repeated 429s back off (doubling) and cap
reset()
fake["err"] = http(429)
waits = []
for _ in range(6):
    E.ACCT_COOL["until"] = 0                    # let the next read through
    quiet(E.fetch_account, 60, True)
    waits.append(round(E.acct_cooldown_left()))
ok("no Retry-After: 5 s doubling, never over 60 s", waits[0] == 5 and waits[1] == 10 and waits[2] == 20 and max(waits) <= 60)
E._cool_rand = lambda: 1.0
E.acct_cooldown_clear()
w = E.acct_cooldown_start(http(429))
E._cool_rand = lambda: 0.0
ok("jitter adds up to 25%", 6.2 < w <= 6.3)

# 6) concurrent background callers share one read
reset()
fake["delay"] = 0.05
out = []
ts = [threading.Thread(target=lambda: out.append(E.fetch_account(60, True))) for _ in range(6)]
[t.start() for t in ts]; [t.join() for t in ts]
ok("6 callers at once: one 4-request read, everyone gets the answer", fake["calls"] == 4 and all(o[0] is not None for o in out))

# 7) standing orders: the real maker_pass path. A failed spend check posts nothing and is retried after the cooldown.
reset()
E.CFG["maker_mode"] = "on"
E.can_trade = lambda: True
E.trading_paused = lambda: False
E.role_backup = lambda: False
E.maker_open = lambda mode=None: []
E.store_rows = lambda *a, **k: []
posted = []
E._maker_post = lambda *a, **k: posted.append(a)
fake["err"] = http(429, retry_after=7)
logs = []
quiet(E.maker_pass, {}, {}, None, logs.append)
code = E.LEAGUE["code"]
due, wait = E.maker_retry_due()
ok("failed spend check: nothing posted, a retry is scheduled after the cooldown",
   not posted and code in E.MAKER_RETRY and not due and wait is not None and 5 < wait <= 9)
ok("failed spend check is still said plainly in the log", any("none posted until it can be" in m for m in logs))

# 8) the retry runs the same check; when Kalshi answers it clears, and a failure again stays closed
E.STORE["db"] = object()
E.load_book_state = lambda snap: {}
E.week_games = lambda m: ({}, None, None)
E.fetch_markets = lambda: {}
E.attach_fair = lambda games, book: None
E.MAKER_RETRY[code]["at"] = 0
ok("retry is due once its time comes", E.maker_retry_due()[0] == [code])
E.ACCT_COOL["until"] = 0
quiet(E.maker_retry_pass, {}, None, logs.append)
ok("retry while Kalshi still says 429: still nothing posted, tries again later",
   not posted and code in E.MAKER_RETRY and E.MAKER_RETRY[code]["n"] == 2)
fake["err"] = None
E.ACCT_COOL["until"] = 0
E.MAKER_RETRY[code]["at"] = 0
quiet(E.maker_retry_pass, {}, None, logs.append)
ok("retry after Kalshi recovers: the check runs and the retry is cleared", code not in E.MAKER_RETRY)

# 9) retries are limited (the normal 10-minute round carries on after that)
reset()
for _ in range(E.MAKER_RETRY_MAX + 3):
    E.maker_retry_note(code)
ok("retries stop after the limit", E.maker_retry_due()[1] is None and E.MAKER_RETRY[code]["n"] == E.MAKER_RETRY_MAX)
