# CHECK: group=engine
"""Money-path priority on Kalshi's rate limit (#1253, MONEY-GATE). Panel sizing read its balance as the LAST of a four-request account
read and recorders read beside it, so 429s blocked panel bets. A fake Kalshi that answers 429 drives the REAL functions.
  A  the kill switch `balance_prio_off`: default on, True/junk/unreadable = off, registered in the engine, the watcher and the settings page
  B  the sizing balance: ONE request, reused 60 s at most, dropped when money moves, retried with jitter and Retry-After, fail closed
  C  priority: a balance read, an order write and a guard read make recorders skip ticks; a recorder's own 429 backs recorders off and
     never slows the money path; the quick follow-up pass is scheduled
  D  switch off = exactly the old behaviour (old full account read, recorders ignore the money path, nothing noted)
  E  no balance value is ever printed
  F  mutants (each must be caught)
No money figures in any message: the fake balance is an odd number that must never show up in output."""
import os, io, re, json, time, tempfile, contextlib, importlib.util, traceback
import sys, threading
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
sys.argv = ["combo_watcher.py", "--webapp"]
wspec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(wspec); wspec.loader.exec_module(W)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
CENTS = 777777                                         # the fake balance (cents); neither it nor its dollars may ever be printed

E.hub_up = lambda: False
E.CFG["kalshi_key_id"] = "fake-key-id"
E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
E.load_private_key = lambda text: object()
E.note_pots = lambda bal: None
E._read_sleep = lambda s: None
E._cool_rand = lambda: 0.0
E._bal_rand = lambda: 0.0
E._shadow_rand = lambda: 0.0
E._shadow_sleep = lambda s: None
E.SIZING_FILE = os.path.join(tempfile.mkdtemp(), "sizing.json")
SLEEPS = []
E._bal_sleep = SLEEPS.append


def http(code, retry_after=None):
    r = requests.Response(); r.status_code = code
    if retry_after is not None:
        r.headers["Retry-After"] = str(retry_after)
    return requests.HTTPError(f"{code}", response=r)


fake = {"calls": 0, "seq": [], "body": {"balance": CENTS}}


def kalshi_get(key, kid, path, params=None):
    fake["calls"] += 1
    if fake["seq"]:
        step = fake["seq"].pop(0)
        if isinstance(step, Exception):
            raise step
        if callable(step):
            got = step()
            if got is not None:
                return got
    return fake["body"]


E.account_get = kalshi_get
E.account_pages = lambda *a, **k: (fake.__setitem__("calls", fake["calls"] + 1), [])[1]
E.all_positions = lambda *a, **k: (fake.__setitem__("calls", fake["calls"] + 1), [])[1]


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def reset():
    E._GATE_CACHE.clear()
    settings()
    E.acct_cooldown_clear()
    E.ACCT_CACHE.update(at=0, value=None)
    E.BAL_CACHE.update(at=float("-inf"), wall=0.0, v=None)
    E.BAL_COOL.update(until=0.0)
    E.BAL_RETRY.update(due=0.0, n=0)
    E.BAL_FAIL.update(at=float("-inf"), note=None)
    E.PRIO.update(until=0.0)
    E.REC_COOL.update(until=0.0, fails=0, at=0.0)
    fake.update(calls=0, seq=[], body={"balance": CENTS})
    SLEEPS.clear()


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def section(name, fn):
    try:
        return fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def A():
    reset(); ok("A1 default: money-path priority is on", E.balance_prio_on() is True and E.CFG.get("balance_prio_off") is False)
    settings({"balance_prio_off": True}); ok("A2 True = off", E.balance_prio_on() is False)
    settings({"balance_prio_off": "junk"}); ok("A3 junk = off", E.balance_prio_on() is False)
    settings("not json"); ok("A4 an unreadable settings file = off", E.balance_prio_on() is False)
    settings({"balance_prio_off": False}); ok("A5 a clean False = on", E.balance_prio_on() is True)
    ok("A6 registered in the engine (defaults, shared keys, synced list, phone switch)", len(re.findall(r'"balance_prio_off"', ENG)) >= 4)
    ok("A7 in SHARED_KEYS", "balance_prio_off" in E.SHARED_KEYS)
    ok("A8 registered in the watcher", len(re.findall(r'"balance_prio_off"', WAT)) >= 2)
    ok("A9 a toggle on the settings page", "balance_prio_off" in SET)


def B_checks():
    """Returns {name: bool}; used by the real run and by every mutant."""
    r = {}
    reset()
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B1 one request, not four, and the right balance"] = fake["calls"] == 1 and abs(v - CENTS / 100) < 1e-9
    n0 = fake["calls"]
    quiet(E.balance_for_sizing)
    r["B2 reused inside the TTL with no new request"] = fake["calls"] == n0
    E.BAL_CACHE["at"] = time.monotonic() - E.BAL_TTL - 1
    quiet(E.balance_for_sizing)
    r["B3 past the TTL it asks Kalshi again (the cache is never used for sizing past the TTL)"] = fake["calls"] == n0 + 1
    n1 = fake["calls"]
    E.ACCT_CACHE["at"] = 0                                    # money moved (a buy or a sale zeroes the account cache)
    quiet(E.balance_for_sizing)
    r["B4 money moving drops the balance: a fresh request"] = fake["calls"] == n1 + 1
    reset()
    fake["seq"] = [http(429, retry_after=2), http(429)]
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B5 429, 429, then the answer: three requests inside one call, a balance at the end"] = fake["calls"] == 3 and v is not None
    r["B6 waits honour Retry-After (2 s) and double without it (>= 1 s), never under the plain back-off"] = len(SLEEPS) == 2 and SLEEPS[0] >= 2.0 and SLEEPS[1] >= 1.0
    reset(); E._bal_rand = lambda: 1.0
    fake["seq"] = [http(429), http(429)]
    quiet(E.balance_for_sizing)
    E._bal_rand = lambda: 0.0
    r["B7 jitter adds up to 25% (0.5 s becomes 0.625 s)"] = len(SLEEPS) >= 1 and abs(SLEEPS[0] - 0.625) < 1e-9
    reset()
    fake["seq"] = [http(429, retry_after=30)]
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B8 a Retry-After longer than the cap is not slept through: it gives up (fail closed) and retries later"] = v is None and not SLEEPS and E.bal_retry_wait() is not None
    reset()
    fake["seq"] = [http(429)] * 10
    (v, note), out = quiet(E.balance_for_sizing)
    r["B9 a refused read: no balance (fail closed), a bounded number of requests"] = v is None and fake["calls"] <= E.BAL_TRIES
    base, s = quiet(E.sizing_base)[0]
    r["B10 sizing with no balance: base None and guess True (nothing sized or bought)"] = base is None and s.get("guess") is True
    r["B11 a quick follow-up pass is due within the minute (not a whole panel cycle)"] = E.bal_retry_wait() is not None and E.bal_retry_wait() <= 60
    reset()
    E.BAL_CACHE.update(at=time.monotonic() - 300, wall=time.time(), v=123.45)
    fake["seq"] = [http(500)] * 10
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B12 a failed read falls back to a balance no older than the old 10-minute limit"] = v == 123.45
    E.BAL_CACHE["at"] = time.monotonic() - E.BAL_STALE_MAX - 5
    fake["seq"] = [http(500)] * 10
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B13 older than that it is never used: no balance"] = v is None
    reset()
    fake["body"] = {"unrelated": 1}
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B14 an answer with no balance field is never taken for $0"] = v is None
    fake["body"] = {"balance": "junk"}
    reset(); fake["body"] = {"balance": float("nan")}
    r["B15 a NaN balance is no balance"] = quiet(E.balance_for_sizing)[0][0] is None
    reset()
    fake["seq"] = [PermissionError("bad key")]
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B16 an auth error is not retried"] = v is None and fake["calls"] == 1 and not SLEEPS
    reset()
    quiet(E.sizing_base)
    r["B17 sizing_base uses the one-request read (1 request, not 4)"] = fake["calls"] == 1
    reset()
    E.ACCT_CACHE.update(at=time.time() - 10, value=([], 55.5, None))
    (v, note), _ = quiet(E.balance_for_sizing)
    r["B18 a full account read from the last minute is reused (no request)"] = v == 55.5 and fake["calls"] == 0
    return r


def B():
    for k, v in B_checks().items():
        ok(k, v)


class _Rec:
    def __init__(self):
        self.reads = 0


def C_checks():
    r = {}
    reset()
    r["C1 quiet by default: recorders are not asked to yield"] = E.shadow_cooling() is False
    E.money_prio_note(5)
    r["C2 a money-path call makes recorders skip (shadow_cooling)"] = E.shadow_cooling() is True
    E.PRIO["until"] = time.monotonic() - 1
    r["C3 ...and only for its hold time"] = E.shadow_cooling() is False
    # a real recorder pass makes no request while the money path is going out, and does when it is not
    seen = {"n": 0}
    E._c15_on = lambda: True; E.STORE["db"] = object(); E._c15_tables = lambda: True
    E.c15_discover = lambda now=None: (seen.__setitem__("n", seen["n"] + 1), {})[1]
    E.C15["pause_until"] = 0.0
    E.c15_run(); n_free = seen["n"]
    E.money_prio_note(5); seen["n"] = 0
    E.c15_run(); n_busy = seen["n"]
    r["C4 the commodity recorder runs when idle (control) and skips its tick during a money-path call"] = n_free == 1 and n_busy == 0
    reset()
    E._nss_on = lambda: True; E._nss_tables = lambda: True
    got = {"n": 0}
    E.fetch_series_raw = lambda *a, **k: (got.__setitem__("n", got["n"] + 1), [])[1]
    E.NSS["last"].clear(); E.money_prio_note(5)
    E.nss_run()
    r["C5 the nonsports ladder recorder also skips its tick"] = got["n"] == 0
    # a recorder's own 429
    reset()
    real_get = requests.get
    class R429:
        status_code = 429; headers = {"Retry-After": "9"}
    requests.get = lambda *a, **k: R429()
    try:
        E._get_429_paused("http://x", {}, pause=False)
    finally:
        requests.get = real_get
    r["C6 a recorder's public 429 makes recorders back off (Retry-After honoured)"] = E.shadow_cooling() is True and 8.5 < E.REC_COOL["until"] - time.monotonic() <= 9.5
    r["C7 ...but it never starts the account cooldown (the money path is not slowed by a recorder)"] = E.acct_cooldown_left() == 0
    (v, _n), _ = quiet(E.balance_for_sizing)
    r["C8 the sizing read goes straight through while recorders are backed off"] = v is not None and fake["calls"] == 1
    # order write and guard read mark the money path
    reset()
    E.is_order_write = lambda m, p: True
    E._order_create = lambda body: {"order": {}}
    E.confirm_backup_trade = lambda m, p: None
    E.role_backup = lambda: False
    E.note_app_order = lambda m, p, b: None
    E.kalshi_send("POST", "/portfolio/orders", {"ticker": "T"})
    r["C9 an order write makes recorders skip"] = E.shadow_cooling() is True
    reset()
    E._fetch_account = lambda **k: ([], CENTS / 100, None)
    quiet(E.fetch_account, 0, True)
    r["C10 a guard/sell read makes recorders skip"] = E.shadow_cooling() is True
    reset()
    E.fetch_account(60, True)
    r["C11 an ordinary background read does not"] = E.shadow_cooling() is False
    return r


def C():
    real = (E._fetch_account, E.is_order_write, E._order_create, E.fetch_series_raw, E.c15_discover)
    try:
        for k, v in C_checks().items():
            ok(k, v)
    finally:
        E._fetch_account, E.is_order_write, E._order_create, E.fetch_series_raw, E.c15_discover = real


def D():
    reset(); settings({"balance_prio_off": True})
    old = {"n": 0}
    real_fa = E.fetch_account
    E.fetch_account = lambda *a, **k: (old.__setitem__("n", old["n"] + 1), ([], CENTS / 100, None))[1]
    try:
        (base, s), _ = quiet(E.sizing_base)
    finally:
        E.fetch_account = real_fa
    ok("D1 switch off: sizing takes the old full account read", old["n"] == 1 and base is not None and fake["calls"] == 0)
    E.money_prio_note(5); E.rec_backoff_note(http(429, 9).response)
    ok("D2 switch off: nothing is noted, recorders never yield", E.PRIO["until"] == 0.0 and E.REC_COOL["until"] == 0.0 and E.shadow_cooling() is False)
    ok("D3 switch off: no follow-up pass", E.bal_retry_wait() is None)
    E.BAL_RETRY["due"] = time.monotonic() + 5
    ok("D3b ...even with a leftover due time", E.bal_retry_wait() is None)
    ok("D4 only the account cooldown still drives shadow_cooling (the old rule)", (E.acct_cooldown_start(http(429)) > 0) and E.shadow_cooling() is True)
    reset(); settings("not json")
    E.money_prio_note(5)
    ok("D5 an unreadable settings file behaves the same", E.PRIO["until"] == 0.0 and E.shadow_cooling() is False)


def Echeck():
    reset()
    fake["seq"] = [http(429)] * 3
    (_, out1) = quiet(E.balance_for_sizing)
    reset(); fake["seq"] = [http(429)] * 10
    _, out3 = quiet(E.sizing_base)
    E.SIZING_TOLD.clear()
    _, out4 = quiet(E.sizing_base)
    blob = out1 + out3 + out4
    ok("E1 no balance value (cents or dollars) in any output of the sizing read", "777777" not in blob and "7777.77" not in blob and "7777" not in blob)
    ok("E2 the failure is still said plainly", "couldn't be read" in out3 + out4)
    ok("E3 the new code has no print or log of a balance", not re.search(r"print\([^)]*(bal|got)\b", func_src("balance_for_sizing")) and "print(" not in func_src("balance_for_sizing"))


def F():
    def caught(fname, old, new, picker, label):
        m = mutated(fname, old, new)
        if m is None:
            ok("F " + label + " (mutant could not be built)", False); return
        real = getattr(E, fname)
        setattr(E, fname, m)
        try:
            res = picker()
        finally:
            setattr(E, fname, real)
        bad = [k for k, v in res.items() if not v]
        ok("F " + label + ": caught by " + (bad[0][:3] if bad else "nothing"), bool(bad))
    caught("shadow_cooling", " or recorders_should_yield()", "", C_checks, "recorders ignore the money path")
    caught("balance_cached", "0 <= now - BAL_CACHE[\"at\"] < max_age", "0 <= now - BAL_CACHE[\"at\"]", B_checks, "balance reused past its TTL")
    caught("_bal_drop", 'BAL_CACHE["v"] = None', "pass", B_checks, "a balance survives money moving")
    caught("_bal_wait", "wait = max(wait, ra)", "pass", B_checks, "Retry-After ignored")
    caught("_bal_wait", "return min(wait * (1 + BAL_JITTER * _bal_rand()), BAL_WAIT_CAP)", "return min(wait, BAL_WAIT_CAP)", B_checks, "no jitter")
    caught("balance_for_sizing", "_bal_failed(note, err429)\n            return balance_cached(BAL_STALE_MAX), note", "_bal_failed(note, err429)\n            return balance_cached(1e12), note", G_checks, "a stale balance sizes after a failed read")
    caught("balance_for_sizing", "if got is None:                        # an answer with no readable balance is never taken for $0\n                    break", "if got is None:\n                    got = 0.0", B_checks, "a missing balance read as $0")
    caught("balance_for_sizing", "if wait is None or time.monotonic() + wait > deadline or k == BAL_TRIES - 1:", "if False:", B_checks, "unbounded retries / sleeping past the cap")
    G_mutants(caught)
    caught("rec_backoff_note", "REC_COOL.update(until=max(REC_COOL[\"until\"], now + wait), at=now)", "pass", C_checks, "a recorder's 429 does not back recorders off")
    caught("money_prio_note", 'PRIO["until"] = max(PRIO["until"], time.monotonic() + float(hold))', "pass", C_checks, "money-path calls do not note priority")
    caught("balance_prio_on", 'return kill_allows("balance_prio_off") is True', "return True", lambda: D_checks(), "kill switch ignored")


def D_checks():
    r = {}
    reset(); settings({"balance_prio_off": True})
    E.money_prio_note(5)
    r["F-D1 switch off: nothing noted"] = E.PRIO["until"] == 0.0
    r["F-D2 switch off: recorders never yield"] = E.shadow_cooling() is False
    reset(); settings({"balance_prio_off": "junk"})
    E.money_prio_note(5)
    r["F-D3 junk: same"] = E.shadow_cooling() is False
    return r


def _bad_cache(v=None):
    E.BAL_CACHE.update(at=float("-inf"), wall=0.0, v=v)


def G_checks():
    """The sustained-429 bounds (H1), the money-moved-mid-read race (M1) and the surviving-mutant guards (M4)."""
    r = {}
    # H1: always 429, six sizing_base calls: a bounded number of requests and wait, then no requests at all
    reset(); fake["seq"] = [http(429)] * 500
    for _ in range(6):
        quiet(E.sizing_base)
    r["G1 always 429, six sizing calls: at most BAL_TRIES requests in all"] = fake["calls"] <= E.BAL_TRIES
    r["G2 ...and the waiting adds up to no more than one call's budget"] = sum(SLEEPS) <= E.BAL_BUDGET + 1e-9
    r["G3 ...and the shared cooldown was started once, not once per try"] = E.ACCT_COOL["fails"] == 1 and E.acct_cooldown_left() > 0
    # cooldown running: zero requests, the old-limit fallback still served, nothing older than 600 s
    reset(); E.acct_cooldown_start(http(429))
    (v, note), _ = quiet(E.balance_for_sizing)
    r["G4 shared cooldown active: no request, no balance, nothing sized"] = fake["calls"] == 0 and v is None
    E.BAL_CACHE.update(at=time.monotonic() - 300, wall=time.time(), v=88.5)
    (v, note), _ = quiet(E.balance_for_sizing)
    r["G5 shared cooldown active: no request, a balance under 600 s old is the fallback"] = fake["calls"] == 0 and v == 88.5
    E.BAL_CACHE["at"] = time.monotonic() - E.BAL_STALE_MAX - 5
    (v, note), _ = quiet(E.balance_for_sizing)
    r["G6 ...and one over 600 s old is not"] = fake["calls"] == 0 and v is None
    # Retry-After honoured across calls (the full 30 s, not the in-call cap)
    reset(); fake["seq"] = [http(429, retry_after=30)]
    quiet(E.balance_for_sizing)
    n = fake["calls"]
    E.BAL_FAIL.update(at=float("-inf"), note=None); E.acct_cooldown_clear()   # only the read's own Retry-After is left
    quiet(E.balance_for_sizing)
    r["G7 a long Retry-After holds the next call back with no request"] = n == 1 and fake["calls"] == 1 and E.BAL_COOL["until"] - time.monotonic() > 25
    E.BAL_COOL["until"] = time.monotonic() - 1; E.BAL_FAIL.update(at=float("-inf"), note=None)
    (v, _n), _ = quiet(E.balance_for_sizing)
    r["G8 once the Retry-After has passed the read goes out again"] = fake["calls"] == 2 and v is not None
    # a failed read is remembered for the rest of the pass
    reset(); fake["seq"] = [http(500)] * 20
    quiet(E.balance_for_sizing); n = fake["calls"]
    E.acct_cooldown_clear()
    quiet(E.sizing_base); quiet(E.sizing_base)
    r["G9 a failed read is not retried by the next sizing calls of the same pass"] = n >= 1 and fake["calls"] == n
    E.BAL_FAIL["at"] = time.monotonic() - E.BAL_FAIL_TTL - 1
    quiet(E.balance_for_sizing)
    r["G10 ...but is tried again after the memo ends"] = fake["calls"] > n
    # M1: money moves while a read is out: that answer is never stored or used
    reset()
    fake["seq"] = [lambda: (E.ACCT_CACHE.__setitem__("at", 0), {"balance": 11100})[1]]
    (v, _n), _ = quiet(E.balance_for_sizing)
    r["G11 a read begun before a buy or sale is dropped and asked again"] = fake["calls"] == 2 and abs(v - CENTS / 100) < 1e-9
    r["G12 ...and the stored balance is the fresh one"] = abs((E.BAL_CACHE["v"] or 0) - CENTS / 100) < 1e-9
    # M4 guards
    reset()
    E.ACCT_CACHE.update(at=time.time() - 1000, value=([], 42.0, None)); _bad_cache()
    r["G13 the full account read's cache is not used past its age"] = E.balance_cached() is None
    reset(); fake["body"] = {"balance": -500}
    r["G14 a negative balance is no balance"] = quiet(E.balance_for_sizing)[0][0] is None
    reset(); settings({"balance_prio_off": True}); E._SIZING_READ.on = True
    seen = {"n": 0}
    real_fa = E._fetch_account
    E._fetch_account = lambda **k: (seen.__setitem__("n", seen["n"] + 1), ([], 1.0, None))[1]
    try:
        E.fetch_account(max_age=600, every_league=True)
    finally:
        E._fetch_account = real_fa; E._SIZING_READ.on = False
    r["G15 the REAL fetch_account with the switch off ignores the sizing flag (old four-request read)"] = seen["n"] == 1 and fake["calls"] == 0
    reset(); E._SIZING_READ.on = True
    quiet(E.fetch_account, max_age=600, every_league=True)
    r["G16 with the switch on the flag takes the one-request read, and clears itself"] = fake["calls"] == 1 and not getattr(E._SIZING_READ, "on", False)
    reset(); settings({"balance_prio_off": True})
    real_fa = E.fetch_account
    E.fetch_account = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        try:
            E.sizing_base()
        except RuntimeError:
            pass
    finally:
        E.fetch_account = real_fa
    leaked = getattr(E._SIZING_READ, "on", False); E._SIZING_READ.on = False
    r["G17 the sizing flag never leaks past sizing_base (even when the read raises)"] = not leaked
    reset(); fake["seq"] = [http(500)] * 20
    E.BAL_CACHE.update(at=time.monotonic() - E.BAL_STALE_MAX - 100, wall=time.time(), v=66.6)
    (v, _n), _ = quiet(E.balance_for_sizing)
    r["G19 a read that fails after the loop never sizes from a balance over 600 s old"] = v is None
    # invalidation by every write route of the account cache
    routes = {
        "item": lambda: E.ACCT_CACHE.__setitem__("at", 0),
        "update": lambda: E.ACCT_CACHE.update(at=0),
        "clear": lambda: E.ACCT_CACHE.clear(),
        "pop": lambda: E.ACCT_CACHE.pop("at", None),
        "written": lambda: E.ACCT_CACHE._written(),
    }
    for nm, route in routes.items():
        reset(); E.BAL_CACHE.update(at=time.monotonic(), wall=time.time(), v=55.5)
        dict.update(E.ACCT_CACHE, at=time.time(), value=([], 55.5, None))
        route()
        r["G18 money moving (" + nm + ") drops the balance"] = E.BAL_CACHE["v"] is None
        dict.update(E.ACCT_CACHE, at=0, value=None)
    return r


def H_checks():
    """The retry cap: at most BAL_RETRY_MAX quick follow-up passes, counted by the watcher's own round."""
    r = {}
    reset()
    passes = {"n": 0}
    real_pp = getattr(E, "panel_pass", None)
    E.panel_pass = lambda log=None, **k: (passes.__setitem__("n", passes["n"] + 1), E.balance_for_sizing(), [])[2]

    class _Odds:
        lock = threading.RLock()
        def engine(self):
            return E
    try:
        fake["seq"] = [http(429)] * 1000
        quiet(E.balance_for_sizing)
        for _ in range(12):
            if not E.BAL_RETRY["due"]:
                break
            E.BAL_RETRY["due"] = time.monotonic() - 1
            E.BAL_FAIL.update(at=float("-inf"), note=None); E.BAL_COOL["until"] = 0.0; E.acct_cooldown_clear()
            quiet(W.balance_retry_round, _Odds())
    finally:
        if real_pp is not None:
            E.panel_pass = real_pp
        r["H1 the quick follow-up passes stop at BAL_RETRY_MAX"] = passes["n"] == E.BAL_RETRY_MAX and E.BAL_RETRY["due"] == 0.0
    reset(); settings({"balance_prio_off": True}); E.BAL_RETRY["due"] = time.monotonic() - 1
    p2 = {"n": 0}
    E.panel_pass = lambda log=None, **k: (p2.__setitem__("n", p2["n"] + 1), [])[1]
    try:
        quiet(W.balance_retry_round, _Odds())
    finally:
        if real_pp is not None:
            E.panel_pass = real_pp
    reset(); E.BAL_RETRY.update(due=1.0, n=E.BAL_RETRY_MAX - 1)
    E.bal_retry_take()
    r["H3 the last allowed follow-up leaves nothing due"] = E.BAL_RETRY["due"] == 0.0
    r["H2 switch off: the watcher takes no follow-up pass"] = p2["n"] == 0
    return r


def P_checks():
    """Recorders that pause and retry on a 429 do not retry beside a money-path call."""
    r = {}
    reset()
    real_get, real_sleep = requests.get, E._series_sleep
    hits = {"n": 0}
    class R429:
        status_code = 429; headers = {}
    requests.get = lambda *a, **k: (hits.__setitem__("n", hits["n"] + 1), R429())[1]
    E._series_sleep = lambda s: None
    try:
        E.money_prio_note(5)
        E._get_429_paused("http://x", {}, pause=True)
        busy = hits["n"]
        reset(); hits["n"] = 0
        E._get_429_paused("http://x", {}, pause=True)
        idle = hits["n"]
    finally:
        requests.get, E._series_sleep = real_get, real_sleep
    r["P1 a pausing recorder does not retry while a money-path call is going out"] = busy == 1
    r["P2 ...and still retries when none is (control)"] = idle == 1 + E.SERIES_429_TRIES
    return r


def I_checks():
    """Release 200 review follow-ups: the short gate cache, the failed-read memory, the retry wait and the watcher's 0.5 s rule."""
    r = {}
    reset(); E._GATE_CACHE.clear()
    # the gate cache: reused within the TTL, ended at once by a settings change, fail closed
    calls = {"n": 0}
    real_ka = E.kill_allows
    E.kill_allows = lambda key: (calls.__setitem__("n", calls["n"] + 1), real_ka(key))[1]
    try:
        for _ in range(20):
            E.balance_prio_on()
        r["I1 balance_prio_on: 20 asks inside the TTL read the settings once"] = calls["n"] == 1
    finally:
        E.kill_allows = real_ka
    settings({"balance_prio_off": True})
    r["I2 flipping the kill switch is honoured on the very next ask (no waiting for the TTL)"] = E.balance_prio_on() is False
    settings({"balance_prio_off": False})
    r["I3 ...and flipping it back is too"] = E.balance_prio_on() is True
    settings("not json")
    r["I4 an unreadable settings file reads as off at once"] = E.balance_prio_on() is False
    r["I5 GATE_TTL is short (5 s)"] = E.GATE_TTL == 5.0
    reset(); E._GATE_CACHE.clear()
    E.balance_prio_on()
    name, (at, sig, v) = "balance_prio_on", E._GATE_CACHE["balance_prio_on"]
    E._GATE_CACHE[name] = (at - E.GATE_TTL - 1, sig, False)          # an old answer, same files: the TTL ends it
    r["I6 an answer older than the TTL is recomputed"] = E.balance_prio_on() is True
    real_sig = E._stat_sig
    E._stat_sig = lambda p: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        r["I7 an error building the cache key fails closed (off)"] = E.balance_prio_on() is False
        r["I7b ...and the shared pool gate fails closed (blocked)"] = E.fw_pool_blocked() is True
    finally:
        E._stat_sig = real_sig
    # #1257 survivors
    reset()
    r["I8 the failed-read memory (BAL_F*_TTL) is pinned at 15 s"] = E.BAL_FAIL_TTL == 15.0
    fake["seq"] = [http(429)] * 50
    quiet(E.balance_for_sizing)
    n = fake["calls"]
    quiet(E.balance_for_sizing)
    r["I9 inside the failed-read memory a second sizing call sends no request"] = fake["calls"] == n
    E.BAL_COOL["until"] = 0.0; E.acct_cooldown_clear()
    E.BAL_FAIL["at"] = time.monotonic() - E.BAL_FAIL_TTL - 1
    quiet(E.balance_for_sizing)
    r["I10 once the failed-read memory has run out, the read is asked again"] = fake["calls"] > n
    reset()
    E.BAL_FAIL.update(at=time.monotonic(), note="x")
    E.BAL_CACHE.update(at=time.monotonic() - E.BAL_STALE_MAX - 5, wall=time.time(), v=88.5)
    (v, note), _ = quiet(E.balance_for_sizing)
    r["I11 a recent failed read: a balance older than BAL_STALE_MAX is never the fallback"] = v is None and fake["calls"] == 0
    E.BAL_CACHE.update(at=time.monotonic() - 100, wall=time.time(), v=88.5)
    (v, note), _ = quiet(E.balance_for_sizing)
    r["I12 ...a younger one still is"] = v == 88.5 and fake["calls"] == 0
    reset()
    E.acct_cooldown_start(http(429, 90))
    E.BAL_RETRY.update(due=0.0, n=0)
    E.bal_retry_take()
    left = E.BAL_RETRY["due"] - time.monotonic()
    r["I13 a follow-up taken during a cooldown is not due before the cooldown ends"] = left >= E.acct_cooldown_left() - 1 and left > E.BAL_RETRY_GAP
    reset(); E.BAL_RETRY.update(due=0.0, n=0); E.bal_retry_take()
    r["I14 with no cooldown it is due one gap later"] = abs(E.BAL_RETRY["due"] - time.monotonic() - E.BAL_RETRY_GAP) < 1
    # the watcher's 0.5 s rule: due within half a second goes now; later waits (the loop sleeps at least 1 s, so it never spins)
    taken = {"n": 0}
    real_pp, real_w, real_t = E.panel_pass, E.bal_retry_wait, E.bal_retry_take
    E.panel_pass = lambda log=None, **k: []
    E.bal_retry_take = lambda: taken.__setitem__("n", taken["n"] + 1)

    class _Odds:
        lock = threading.RLock()
        def engine(self):
            return E
    try:
        for w, want in ((None, 0), (0.7, 0), (0.5, 1), (0.0, 1)):
            taken["n"] = 0
            E.bal_retry_wait = lambda now=None, w=w: w
            quiet(W.balance_retry_round, _Odds())
            r["I15 balance_retry_round with wait %r takes %d pass(es)" % (w, want)] = taken["n"] == want
    finally:
        E.panel_pass, E.bal_retry_wait, E.bal_retry_take = real_pp, real_w, real_t
    # _stat_sig: a same-size change inside one clock tick, with the mtime forced back, is still seen at once (inode + change time)
    reset(); E._GATE_CACHE.clear()
    sp = settings('{"balance_prio_off": false}')
    st0 = os.stat(sp)
    r["I16 balance_prio_on reads on with the clean False"] = E.balance_prio_on() is True
    open(sp, "w").write('{"balance_prio_off": "yes"}')                  # same size ('false' and '"yes"' are both 5 characters)
    os.utime(sp, ns=(st0.st_atime_ns, st0.st_mtime_ns))                 # ...and the modified time put back
    st1 = os.stat(sp)
    r["I17 the probe is really same size and same mtime"] = st1.st_size == st0.st_size and st1.st_mtime_ns == st0.st_mtime_ns
    r["I18 a same-size, same-mtime settings change is honoured on the very next ask (junk = off)"] = E.balance_prio_on() is False
    base = os.stat(sp)

    class _St:                                                          # one field at a time differs: each must change the fingerprint
        def __init__(self, **kw):
            self.st_mtime_ns, self.st_size, self.st_ino, self.st_ctime_ns = base.st_mtime_ns, base.st_size, base.st_ino, base.st_ctime_ns
            self.__dict__.update(kw)
    real_stat = os.stat
    try:
        os.stat = lambda p, _s=None: _St()
        same = E._stat_sig("x")
        for fld in ("st_mtime_ns", "st_size", "st_ino", "st_ctime_ns"):
            os.stat = lambda p, fld=fld: _St(**{fld: getattr(base, fld) + 1})
            r["I19 _stat_sig changes with " + fld] = E._stat_sig("x") != same
    finally:
        os.stat = real_stat
    r["I20 a missing file has no fingerprint (None)"] = E._stat_sig(os.path.join(tempfile.mkdtemp(), "nope")) is None
    # _kill_sig: the in-memory setting is part of the key, so a change to CFG with the file untouched is honoured at once
    reset(); E._GATE_CACHE.clear()
    sp = settings({"balance_prio_off": False})
    r["I21 starts on"] = E.balance_prio_on() is True
    real_kill = E.kill_allows
    E.kill_allows = lambda key: False                                   # the answer now comes from memory, not the file
    try:
        r["I22 file untouched and the TTL not over: the old answer is still served (control)"] = E.balance_prio_on() is True
        E.CFG["balance_prio_off"] = True
        r["I23 CFG changed in memory with the file untouched: honoured on the very next ask"] = E.balance_prio_on() is False
    finally:
        E.kill_allows = real_kill
        E.CFG["balance_prio_off"] = False
    # sp_on's signature includes the invite file's own stat
    reset(); E._GATE_CACHE.clear()
    real_home, real_blocked = E.HERE, E.fw_pool_blocked
    home = tempfile.mkdtemp()
    E.HERE = home
    invite = os.path.join(home, "combo_friend_invite")
    E.fw_pool_blocked = lambda: os.path.exists(invite)                  # the answer reads only the invite file
    real_fwp = E._fw_path
    E._fw_path = lambda: os.path.join(home, "combo_friend.json")
    try:
        settings({"shared_pool_off": False})
        r["I24 sp_on is on with no invite file"] = E.sp_on() is True
        open(invite, "w").write("x")
        r["I25 an invite file appearing is honoured on the very next sp_on ask"] = E.sp_on() is False
        os.remove(invite)
        r["I26 ...and removing it is too"] = E.sp_on() is True
    finally:
        E.HERE, E.fw_pool_blocked, E._fw_path = real_home, real_blocked, real_fwp
    reset(); E._GATE_CACHE.clear()
    return r


def _cls_mutant(old, new):
    src = ENG[ENG.index("class _AcctCache(dict):"):]
    src = src[:src.index("\n\n\n")] + "\n"
    if src.count(old) != 1:
        return None
    ns = {}
    exec(src.replace(old, new), E.__dict__, ns)
    return ns["_AcctCache"]


def G_mutants(caught):
    G = lambda: G_checks()
    caught("balance_for_sizing", 'if BAL_GEN["n"] != gen:', "if False:", G, "a read begun before money moved is stored")
    caught("balance_for_sizing", "if _bal_cool_left() > 0:", "if False:", G, "a cooldown does not stop the requests")
    caught("balance_for_sizing", 'if now - BAL_FAIL["at"] < BAL_FAIL_TTL:', "if False:", G, "a failed read is retried by every sizing call")
    caught("_bal_failed", "acct_cooldown_start(err429)", "pass", G, "the sizing 429 does not start the shared cooldown")
    caught("_bal_failed", 'BAL_COOL["until"] = max(BAL_COOL["until"], now + min(ra, BAL_COOL_MAX))', "pass", G, "the Retry-After is not carried across calls")
    caught("balance_cached", "and 0 <= age < max_age", "and 0 <= age", G, "the account cache's age is not checked")
    caught("_bal_ok", "math.isfinite(v) and v >= 0", "math.isfinite(v)", G, "a negative balance is accepted")
    caught("fetch_account", 'if getattr(_SIZING_READ, "on", False) and balance_prio_on():', 'if getattr(_SIZING_READ, "on", False):', G, "fetch_account ignores the kill switch")
    caught("sizing_base", "finally:\n            _SIZING_READ.on = False", "finally:\n            pass", G, "the sizing flag leaks")
    caught("_bal_failed", "if BAL_RETRY[\"n\"] < BAL_RETRY_MAX:", "if True:", H_checks, "the retry cap is not kept after a failed pass")
    caught("bal_retry_take", 'BAL_RETRY["due"] = 0.0 if BAL_RETRY["n"] >= BAL_RETRY_MAX else time.monotonic() + max(BAL_RETRY_GAP, _bal_cool_left())', 'BAL_RETRY["due"] = time.monotonic() + max(BAL_RETRY_GAP, _bal_cool_left())', H_checks, "no cap in bal_retry_take")
    caught("bal_retry_take", "max(BAL_RETRY_GAP, _bal_cool_left())", "BAL_RETRY_GAP", I_checks, "a taken follow-up ignores the cooldown")
    caught("_gate_cached", "hit[1] == s", "True", I_checks, "the gate cache ignores a settings change")
    caught("_gate_cached", "        return safe", "        return not safe", I_checks, "the gate cache fails open")
    caught("_stat_sig", "return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)", "return (st.st_mtime_ns, st.st_size, st.st_ino)", I_checks, "_stat_sig drops the change time")
    caught("_stat_sig", "return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)", "return (st.st_mtime_ns, st.st_size, st.st_ctime_ns)", I_checks, "_stat_sig drops the inode")
    caught("_stat_sig", "return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)", "return (st.st_mtime_ns, st.st_ino, st.st_ctime_ns)", I_checks, "_stat_sig drops the size")
    caught("_stat_sig", "return (st.st_mtime_ns, st.st_size, st.st_ino, st.st_ctime_ns)", "return (st.st_size, st.st_ino, st.st_ctime_ns)", I_checks, "_stat_sig drops the modified time")
    caught("_kill_sig", "repr(CFG.get(key, False))", "None", I_checks, "_kill_sig ignores the in-memory setting")
    caught("sp_on", "_stat_sig(os.path.join(HERE, \"combo_friend_invite\")), ", "", I_checks, "sp_on's key ignores the invite file")
    caught("balance_for_sizing", 'return balance_cached(BAL_STALE_MAX), BAL_FAIL["note"]', 'return balance_cached(1e12), BAL_FAIL["note"]', I_checks, "the failed-read answer loses its stale limit")
    caught("_get_429_paused", "if money_prio_active():", "if False:", P_checks, "a pausing recorder retries beside the money path")
    # the watcher's own round must count its passes
    wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
    i = wsrc.index("def balance_retry_round("); j = wsrc.index("\n\n\n", i)
    fsrc = wsrc[i:j] + "\n"
    if fsrc.count("H.bal_retry_take()") != 1:
        ok("F watcher drops bal_retry_take (mutant could not be built)", False)
    else:
        real = W.balance_retry_round
        exec(fsrc.replace("H.bal_retry_take()", "pass"), W.__dict__)
        try:
            res = H_checks()
        finally:
            W.balance_retry_round = real
        ok("F the watcher's round drops bal_retry_take: caught", not all(res.values()))
    for old, new, label in (
            ('        if "at" in d and d["at"] == 0:\n            _bal_drop_safe()', '        if "at" in d and d["at"] == 0:\n            pass', "update(at=0) does not drop the balance"),
            ("        ACCT_WRITES[\"n\"] += 1\n        acct_partial_clear()\n        _bal_drop_safe()", "        ACCT_WRITES[\"n\"] += 1\n        acct_partial_clear()", "clear/pop/_written do not drop the balance"),
            ('        if k == "at" and v == 0:\n            _bal_drop_safe()', '        if k == "at" and v == 0:\n            pass', "item write of at=0 does not drop the balance")):
        cls = _cls_mutant(old, new)
        if cls is None:
            ok("F " + label + " (mutant could not be built)", False); continue
        real_cls = E.ACCT_CACHE.__class__
        E.ACCT_CACHE.__class__ = cls
        try:
            res = G_checks()
        finally:
            E.ACCT_CACHE.__class__ = real_cls
        ok("F " + label + ": caught", not all(res.values()))


for name, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Echeck), ("G", lambda: [ok(k, v) for k, v in G_checks().items()]), ("H", lambda: [ok(k, v) for k, v in {**H_checks(), **P_checks()}.items()]), ("I", lambda: [ok(k, v) for k, v in I_checks().items()]), ("F", F)):
    section(name, fn)
