# CHECK: group=engine
"""(#1190) Fewer account reads without any money decision acting on an older answer. A fake Kalshi counts requests through
the REAL read path (fetch_account -> _fetch_account). Proves: a burst of the hub's "money moved" reads shares ONE read
(`since`), a cache a buy zeroed is never reused by them, guard reads (max_age=0) and urgent sell reads still send their own
every time, the hub passes `since` only on its plain moved read (never fresh or urgent) and reuses its cache for HUB_READ_AGE
while nothing moved, the hourly counts line prints and never raises, and mutants of each piece are caught. Counts only."""
import os, io, sys, time, threading, tempfile, contextlib, importlib.util, re
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
sys.argv = ["combo_watcher.py", "--webapp"]
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return fn(*a, **k)


SRC = open("wahome/engine.py", encoding="utf-8").read()
fake = {"calls": 0, "delay": 0.0}


def kalshi_step():
    fake["calls"] += 1
    if fake["delay"]:
        time.sleep(fake["delay"])


def fresh_engine(src=None):
    """The real engine, or a mutated copy of its source, wired to the fake Kalshi."""
    if src is None:
        E = quiet(W.load_engine)
    else:
        path = os.path.join(tempfile.mkdtemp(), "engine_mut.py"); open(path, "w", encoding="utf-8").write(src)
        sp = importlib.util.spec_from_file_location("combo_engine_mut", path); E = importlib.util.module_from_spec(sp)
        sys.argv = [path]; quiet(sp.loader.exec_module, E)
    E.hub_up = lambda: False
    E.CFG["kalshi_key_id"] = "fake-key-id"
    E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
    E.load_private_key = lambda text: object()
    E.note_pots = lambda bal: None
    E._read_sleep = lambda s: None
    E.account_pages = lambda key, kid, path, field, params=None: (kalshi_step(), [])[1]
    E.all_positions = lambda key, kid, strict=False: (kalshi_step(), [])[1]
    E.account_get = lambda key, kid, path, params=None: (kalshi_step(), {"balance": 5000})[1]
    return E


def reset(E):
    E.acct_cooldown_clear(); E.ACCT_CACHE.update(at=0, value=None); fake.update(calls=0, delay=0.0)


def burst(E, n, **kw):
    ts = [threading.Thread(target=lambda: E.fetch_account(0, True, **kw)) for _ in range(n)]
    [t.start() for t in ts]; [t.join() for t in ts]


def run_all(E, label=""):
    """Returns the numbers each claim needs."""
    r = {}
    # a burst of moved reads, money stamped before the burst began: ONE read
    reset(E); fake["delay"] = 0.05
    stamp = time.time() - 1
    burst(E, 6, since=stamp)
    r["moved_burst"] = fake["calls"]
    # the cache a buy zeroed (at = 0) is never "after" the stamp: the next moved read goes out
    E.ACCT_CACHE["at"] = 0
    c0 = fake["calls"]; quiet(E.fetch_account, 0, True, since=time.time() - 1)
    r["after_buy"] = fake["calls"] - c0
    # a guard read (no `since`) never shares, never uses the cache: every one sends its own 4
    reset(E); fake["delay"] = 0.0
    quiet(E.fetch_account, 60, True)
    c0 = fake["calls"]
    for _ in range(3):
        quiet(E.fetch_account, 0, True)
    r["guard"] = fake["calls"] - c0
    # an urgent (sell) read the same
    c0 = fake["calls"]
    for _ in range(2):
        quiet(E.fetch_account, 0, True, urgent=True)
    r["urgent"] = fake["calls"] - c0
    # a plain background read within its max_age is one read
    reset(E)
    for _ in range(5):
        quiet(E.fetch_account, 60, True)
    r["bg"] = fake["calls"]
    return r


E = fresh_engine()
r = run_all(E)
ok("A1 six hub 'moved' reads at once send one read (4 requests)", r["moved_burst"] == 4)
ok("A2 a buy zeroed the cache: the next moved read goes out again", r["after_buy"] == 4)
ok("A3 guard reads (max_age=0) each send their own 4 requests, three in a row", r["guard"] == 12)
ok("A4 urgent sell-path reads each send their own 4 requests", r["urgent"] == 8)
ok("A5 background reads inside max_age: one read for five calls", r["bg"] == 4)

# the money stamp: a moved read whose cache is OLDER than the stamp must read
reset(E); quiet(E.fetch_account, 60, True); c0 = fake["calls"]
time.sleep(0.02)
quiet(E.fetch_account, 0, True, since=time.time())          # stamp is newer than the cached read
ok("A6 a cache older than the money stamp is not reused", fake["calls"] - c0 == 4)

# hub wiring
wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
hub = wsrc[wsrc.index('if op == "account":'):wsrc.index('if op == "pots":')]
ok("A7 the hub passes since only when moved, not held, not fresh, not urgent", 'if moved and not held and not fresh and not urgent' in hub and 'kw["since"]' in hub)
ok("A8 the hub's not-moved reuse is HUB_READ_AGE and the engine names it", "HUB_READ_AGE" in hub and re.search(r"^HUB_READ_AGE = (\d+)", SRC, re.M) and int(re.search(r"^HUB_READ_AGE = (\d+)", SRC, re.M).group(1)) <= 30)
ok("A9 the hub's forced fresh and urgent paths are unchanged (fresh stays max_age 0, urgent stays urgent)", "max_age=getattr(E, \"HUB_READ_AGE\", 15) if held or not moved else 0" in hub and 'kw = {"urgent": True} if urgent' in hub)

# every guard/sell caller keeps its fresh read: source pins
guards = [m.start() for m in re.finditer(r"fetch_account\(max_age=0, every_league=True\)", SRC)]
ok("A10 the four engine guard reads still say max_age=0", len(guards) >= 4)
ok("A11 no guard read in the engine passes since (it would let one reuse a shared read)", not re.search(r"fetch_account\([^)]*max_age=0[^)]*since", SRC))
ok("A12 watcher start-up check and the hub's fresh path still read fresh", "E.fetch_account(max_age=0, every_league=True)" in wsrc)

# stats line
E.ACCT_STATS.update(sent=0, cache=0, waited=0, guard=0, since=time.time() - 3700, told=time.time() - 3700)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E.acct_stats_note("sent")
txt = buf.getvalue()
ok("A13 the hourly line prints counts only", "account reads in the last" in txt and "sent to Kalshi" in txt and "$" not in txt and "key" not in txt.lower())
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E.acct_stats_note("cache")
ok("A14 and not twice within the hour", buf.getvalue() == "")
E.ACCT_STATS = None
ok("A15 a broken stats table never raises", E.acct_stats_note("sent") is None)

# ---- mutants: each must be caught
def mutant(old, new, check, name):
    assert old in SRC, name
    M = fresh_engine(SRC.replace(old, new, 1))
    got = check(M)
    ok(name, got)


def moved_burst(M):
    reset(M); fake["delay"] = 0.05; burst(M, 6, since=time.time() - 1); return fake["calls"]


mutant("or (since is not None and ACCT_CACHE[\"at\"] > since)", "or False", lambda M: moved_burst(M) > 4, "M1 mutant: `since` reuse removed is caught (the burst sends many reads)")
mutant("ACCT_CACHE[\"at\"] > since)", "ACCT_CACHE[\"at\"] > 0)", lambda M: (lambda: (reset(M), quiet(M.fetch_account, 60, True), time.sleep(0.02), fake.update(calls=0), quiet(M.fetch_account, 0, True, since=time.time()), fake["calls"] == 0)[-1])(), "M2 mutant: reuse of a cache older than the stamp is caught (it would skip the read)")
mutant("guard = urgent or (max_age <= 0 and since is None)", "guard = urgent or max_age <= 0", lambda M: (setattr(M, "guard_merge_on", lambda: False), moved_burst(M) > 4)[1], "M3 mutant: `since` ignored (always a guard read) is caught")
def guard_while_lock_held(M):
    """A guard read must never queue behind another read: with the shared lock held it still goes straight out."""
    reset(M); M._ACCT_FLIGHT.acquire()
    try:
        t0 = time.time(); quiet(M.fetch_account, 0, True, flight_wait=1)
        return time.time() - t0, fake["calls"]
    finally:
        M._ACCT_FLIGHT.release()


took, calls = guard_while_lock_held(E)
ok("A16 a guard read does not wait for the shared lock and sends 4 requests", took < 0.5 and calls == 4)
mutant("guard = urgent or (max_age <= 0 and since is None)", "guard = urgent", lambda M: guard_while_lock_held(M)[0] >= 0.9, "M4 mutant: a guard read treated as background is caught (it would queue behind the lock)")

# ---- follow-ups (Opus review): a sell-path (urgent) read at the DEFAULT max_age is a real guard read; the cache is stamped at the read's START
def urgent_default(M):
    """urgent=True with the default max_age (60), a fresh cache, the lock held and a cooldown on: must still send its own read at once."""
    reset(M); M.ACCT_CACHE.update(at=time.time(), value=([], 5000, ""))
    M.ACCT_COOL.update(until=time.monotonic() + 30, fails=1)
    M._ACCT_FLIGHT.acquire()
    try:
        t0 = time.time(); quiet(M.fetch_account, every_league=True, urgent=True, flight_wait=1)
        return time.time() - t0, fake["calls"]
    finally:
        M._ACCT_FLIGHT.release()


def sell_read(M):
    """What autosell_pass sends (max_age=0): a fresh cache, the lock held and a cooldown on must still send its own read at once."""
    reset(M); M.ACCT_CACHE.update(at=time.time(), value=([], 5000, ""))
    M.ACCT_COOL.update(until=time.monotonic() + 30, fails=1)
    M._ACCT_FLIGHT.acquire()
    try:
        t0 = time.time(); quiet(M.fetch_account, every_league=True, max_age=0, flight_wait=1)
        return time.time() - t0, fake["calls"]
    finally:
        M._ACCT_FLIGHT.release()


def urgent_stale(M):
    """urgent=True at the default max_age with a STALE cache, the lock held and a cooldown on: skips the wait and the cooldown, sends at once."""
    reset(M); M.ACCT_CACHE.update(at=time.time() - 120, value=([], 5000, ""))
    M.ACCT_COOL.update(until=time.monotonic() + 30, fails=1)
    M._ACCT_FLIGHT.acquire()
    try:
        t0 = time.time(); quiet(M.fetch_account, every_league=True, urgent=True, flight_wait=1)
        return time.time() - t0, fake["calls"]
    finally:
        M._ACCT_FLIGHT.release()


def live_rebuilds(M, n=12):
    """The Live rebuild's read (urgent at the default max_age) every 5 s for a minute (n calls): the 60 s cache must serve them."""
    reset(M)
    for _ in range(n):
        quiet(M.fetch_account, every_league=True, urgent=True)
    return fake["calls"]


took, calls = sell_read(E)
ok("A17 a sell decision's read (max_age=0) skips the cache, the lock and the cooldown (4 requests, no wait)", took < 0.5 and calls == 4)
took, calls = urgent_stale(E)
ok("A17b an urgent read with a stale cache skips the lock and the cooldown (4 requests, no wait)", took < 0.5 and calls == 4)
ok("A17c twelve Live rebuilds (urgent, default max_age) in a minute send ONE read (4 requests), not one each", live_rebuilds(E) == 4)
ok("A17d autosell_pass asks for the uncached read; the Live rebuild does not", 'fetch_account(every_league=True, **({"urgent": True, "max_age": 0} if sell_read_urgent() else {}))' in SRC
   and 'fetch_account(every_league=True, **({"urgent": True} if live and live_read_urgent() else {}))' in SRC)
mutant("guard = urgent or (max_age <= 0 and since is None)", "guard = max_age <= 0 and since is None", lambda M: urgent_stale(M)[1] != 4 or urgent_stale(M)[0] >= 0.9, "M6 mutant: urgent no longer a guard read is caught")
mutant('if ACCT_CACHE["value"] and time.time() - ACCT_CACHE["at"] < max_age:', 'if not urgent and ACCT_CACHE["value"] and time.time() - ACCT_CACHE["at"] < max_age:', lambda M: live_rebuilds(M) > 4, "M7 mutant: urgent skipping the cache (the blanket skip, 48 requests a minute) is caught")

def stamp_is_start(M):
    """A read that begins before the money stamp but ends after it must not be reusable by a `since` caller."""
    reset(M); fake["delay"] = 0.3
    stamp = {}
    th = threading.Thread(target=lambda: quiet(M.fetch_account, 60, True)); th.start()
    time.sleep(0.1); stamp["t"] = time.time(); th.join()      # the "trade" happens mid-read
    fake["delay"] = 0.0; fake["calls"] = 0
    quiet(M.fetch_account, 0, True, since=stamp["t"])
    return fake["calls"]


ok("A18 a read that began before the trade is not served to a read after it (4 new requests)", stamp_is_start(E) == 4)
mutant('else read_began, value=value)', 'else time.time(), value=value)', lambda M: stamp_is_start(M) == 0, "M9 mutant: cache stamped at the finish is caught (it would serve the pre-trade read)")
