# CHECK: group=engine
"""(#1303, MONEY reads) Guard/sell/urgent account reads that start at the same moment share ONE in-flight read. A fake read (that can be held open,
fail, raise or be stamped held-back) drives the REAL fetch_account / gf_enter / gf_finish / gf_take on TWO engine module instances (as the watcher
holds E and H), handed one shared registry by the watcher's own share_account_cooldown.
  A  the kill switch `guard_merge_off`: default on, True/junk/unreadable = off, registered in all the places
  B  a second guard read asked while one is in flight (same mode) waits for it and uses its answer: one request, a private copy, also across the
     two copies (the other copy adopts it with the original stamp); fresh and urgent never share
  C  never stale or across a money move: a leader that began longer ago than the slack, a move before the join, a move while waiting, a move during
     the adoption writes; a since read and a background read never join; a finished read is never reused
  D  failure: a failed read is the joiner's failed read; a raising leader raises for the joiner; a hung leader times out into the joiner's own read;
     a held-back or unshareable read is never handed over
  E  switch off = every read goes out by itself; the hourly line carries the new count only (no amounts)
  F  mutants (each must be caught)
The fake balance is an odd number that must never show up in output."""
import os, io, re, json, time, tempfile, contextlib, importlib.util, traceback, sys, threading
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")


def load(name):
    spec = importlib.util.spec_from_file_location(name, "wahome/engine.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


E1, E2 = load("E1"), load("E2")
sys.argv = ["combo_watcher.py", "--webapp"]
wspec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(wspec); wspec.loader.exec_module(W)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
BAL = 4321.57                                          # never printed
MONEY = os.path.join(tempfile.mkdtemp(), "money.json")
SIZING = os.path.join(tempfile.mkdtemp(), "sizing.json")
READS = []
BEH = {"before": 0, "gate": None, "raise": None, "failidx": set(), "stale": False}


def install(Em, tag):
    Em.hub_up = lambda: False
    Em.MONEY_FLAG = MONEY
    Em.SIZING_FILE = SIZING
    Em.CFG["kalshi_key_id"] = "fake-key-id"

    def fake_fetch(fresh=False, urgent=False):
        READS.append(tag)
        idx = len(READS)
        gate = BEH["gate"]
        if gate is not None:
            gate.wait(10)
        if BEH["raise"] is not None and idx == 1:
            raise BEH["raise"]
        if idx in BEH["failidx"]:
            return (None, None, "Couldn't reach your Kalshi account just now.")
        if BEH["stale"] and idx == 1:
            Em.ACCT_HUB_STALE["v"] = True
        now = time.time()
        Em.ACCT_POS.update(at=now, items=[{"ticker": "T%d" % idx}], seen=True, read_at=now)
        return ([{"ticker": "KXMVE-A", "cost": float(idx)}], BAL, "From your Kalshi account")
    Em._fetch_account = fake_fetch


W._COOL_SHARED.clear()
for _m, _t in ((E1, "E"), (E2, "H")):
    install(_m, _t)
    W.share_account_cooldown(_m)


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    for m in (E1, E2):
        m.MAIN_SAVED = p
    return p


def set_money(t):
    open(MONEY, "w").write("{}")
    os.utime(MONEY, (t, t))


def reset():
    settings()
    set_money(time.time() - 1000)
    READS.clear()
    BEH.update(gate=None, raise_=None, stale=False, failidx=set())
    BEH["raise"] = None
    for m in (E1, E2):
        m._GATE_CACHE.clear()
        m.ACCT_CACHE.update(at=0, value=None)
        m.ACCT_POS.update(at=0, items=[], seen=False, read_at=0)
        m.BAL_CACHE.update(at=float("-inf"), wall=0.0, v=None)
        m.ACCT_STATS["told"] = time.time()                  # the hourly line must not fire (and zero the counts) in the middle of a scenario
        m.ACCT_HUB_STALE["v"] = False
        m.GF_SLACK, m.GF_WAIT = 3.0, 3.0
        for k in m.BAL_SHARE_STATS:
            m.BAL_SHARE_STATS[k] = 0
        m.BAL_SHARE_CALLERS.clear()
        for k in ("update",):
            m.ACCT_CACHE.__dict__.pop(k, None)
    E1.ACCT_SHARE.update(full=None)
    E1.ACCT_SHARE["gf"].clear()


def quiet(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = fn(*a, **k)
    return r, buf.getvalue()


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    """Rebuild `name` with one edit in BOTH copies; returns the restore function (None when the edit does not apply)."""
    src = func_src(name)
    pairs = old if isinstance(old, list) else [(old, new)]
    if any(src.count(o) != 1 for o, _ in pairs):
        return None
    for o, n in pairs:
        src = src.replace(o, n)
    real = [getattr(m, name) for m in (E1, E2)]
    for m in (E1, E2):
        exec(src, m.__dict__)

    def restore():
        for m, r in zip((E1, E2), real):
            setattr(m, name, r)
    return restore


class T(threading.Thread):
    def __init__(self, fn):
        super().__init__(daemon=True)
        self.fn, self.res, self.exc = fn, None, None

    def run(self):
        try:
            self.res = self.fn()
        except BaseException as e:
            self.exc = e


def wait_until(cond, secs=3.0):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


def pair(Ea, ka, Eb, kb, between=None, after_join=None, expect_join=True, hold=True):
    """Leader (Ea, ka) is held open; the second caller (Eb, kb) asks while it is in flight; then the gate opens. Returns (leader, joiner) threads."""
    BEH["gate"] = threading.Event() if hold else None
    ta = T(lambda: Ea.fetch_account(**ka)); ta.start()
    wait_until(lambda: len(READS) >= 1)
    if between:
        between()
    tb = T(lambda: Eb.fetch_account(**kb)); tb.start()
    if expect_join:
        wait_until(lambda: any(r["joiners"] for r in E1.ACCT_SHARE["gf"].values()) or len(READS) >= 2)
    else:
        wait_until(lambda: len(READS) >= 2 or tb.exc is not None or tb.res is not None, 1.0)
    if after_join:
        after_join()
    BEH["before"] = len(READS)                           # requests already sent while the leader was still held open
    if BEH["gate"] is not None:
        BEH["gate"].set()
    ta.join(8); tb.join(8)
    return ta, tb


G0 = dict(max_age=0, every_league=True)
GU = dict(max_age=60, every_league=True, urgent=True)


def cost(t):
    try:
        return t.res[0][0]["cost"]
    except Exception:
        return None


def scenario():
    """{check name: bool}; the real run wants all True, every mutant must turn one False."""
    c = {}
    # B: same copy, both fresh
    reset()
    ta, tb = pair(E1, G0, E1, G0)
    c["B1 a second guard read in flight shares the first: one request, same answer"] = (
        len(READS) == 1 and cost(ta) == 1.0 and cost(tb) == 1.0 and ta.exc is None and tb.exc is None)
    c["B2 counted as merged, once"] = E1.BAL_SHARE_STATS["merged"] == 1 and E1.BAL_SHARE_STATS["guard"] == 1
    c["B3 the joiner's answer is a private copy"] = ta.res is not None and tb.res is not None and ta.res[0] is not tb.res[0] and ta.res[0][0] is not tb.res[0][0]
    c["B4 the registry is empty afterwards"] = not E1.ACCT_SHARE["gf"]
    reset()
    BEH["gate"] = threading.Event()
    tl = T(lambda: E1.fetch_account(**G0)); tl.start()
    wait_until(lambda: len(READS) >= 1)
    j1 = T(lambda: E2.fetch_account(**G0)); j2 = T(lambda: E1.fetch_account(**G0)); j1.start(); j2.start()
    wait_until(lambda: any(r["joiners"] >= 2 for r in E1.ACCT_SHARE["gf"].values()))
    BEH["gate"].set()
    for t in (tl, j1, j2):
        t.join(8)
    c["B3b three callers at once: one request, three separate answers"] = (
        len(READS) == 1 and E1.BAL_SHARE_STATS["merged"] + E2.BAL_SHARE_STATS["merged"] == 2
        and len({id(t.res[0]) for t in (tl, j1, j2)}) == 3 and len({id(t.res[0][0]) for t in (tl, j1, j2)}) == 3)
    # B across the copies
    reset()
    ta, tb = pair(E1, G0, E2, G0)
    c["B5 the other copy joins too: one request"] = len(READS) == 1 and cost(tb) == 1.0
    c["B6 the other copy adopted the read with the leader's original stamp"] = (
        E2.ACCT_CACHE["at"] == E1.ACCT_CACHE["at"] > 0 and E2.ACCT_POS["items"] == [{"ticker": "T1"}] and E2.BAL_SHARE_STATS["merged"] == 1)
    # B9 the positions-memory recency guard: the other copy's own NEWER positions read is never overwritten by the leader's older one
    reset()
    newer = time.time() + 500
    E2.ACCT_POS.update(at=newer, items=[{"ticker": "OWN-NEWER"}], seen=True, read_at=newer)
    ta, tb = pair(E1, G0, E2, G0)
    c["B9 the joiner keeps its own newer positions memory (recency guard)"] = (
        len(READS) == 1 and cost(tb) == 1.0 and E2.ACCT_POS["items"] == [{"ticker": "OWN-NEWER"}] and float(E2.ACCT_POS["read_at"]) == newer)
    # urgent with a max_age shares with urgent only
    reset()
    ta, tb = pair(E1, GU, E2, GU)
    c["B7 two urgent reads share one request"] = len(READS) == 1
    reset()
    ta, tb = pair(E1, G0, E2, GU, expect_join=False)
    c["B8 a fresh read and an urgent read never share"] = len(READS) == 2 and cost(tb) == 2.0
    # C: stale / money moves
    reset()
    for m in (E1, E2):
        m.GF_SLACK = 0.05
    ta, tb = pair(E1, G0, E1, G0, between=lambda: time.sleep(0.2), expect_join=False)
    c["C1 a read that began before the slack is never joined"] = len(READS) == 2 and cost(tb) == 2.0 and BEH["before"] == 2
    reset()
    seen = []
    ta, tb = pair(E1, G0, E1, G0, between=lambda: (seen.append(E1.ACCT_SHARE["gf"].get("fresh")), E2._bal_drop()), expect_join=False)
    c["C2b the late caller never even registered as a joiner"] = bool(seen) and seen[0] is not None and seen[0]["joiners"] == 0
    c["C2 a money move (generation, either copy) before the ask: own read at once"] = len(READS) == 2 and cost(tb) == 2.0 and BEH["before"] == 2
    reset()
    seen = []
    ta, tb = pair(E1, G0, E1, G0, between=lambda: (seen.append(E1.ACCT_SHARE["gf"].get("fresh")), set_money(time.time())), expect_join=False)
    c["C3b the late caller never even registered as a joiner"] = bool(seen) and seen[0] is not None and seen[0]["joiners"] == 0
    c["C3 a money move (stamp) before the ask: own read at once"] = len(READS) == 2 and cost(tb) == 2.0 and BEH["before"] == 2
    reset()
    ta, tb = pair(E1, G0, E2, G0, after_join=lambda: E1._bal_drop())
    c["C4 a money move while the joiner waits: its own read, never the old answer"] = len(READS) == 2 and cost(tb) == 2.0
    reset()
    ta, tb = pair(E1, G0, E2, G0, after_join=lambda: set_money(time.time()))
    c["C5 a money stamp while the joiner waits: its own read"] = len(READS) == 2 and cost(tb) == 2.0
    reset()
    real_upd = E2.ACCT_CACHE.update

    def upd_then_move(*a, **k):
        real_upd(*a, **k)
        E1._bal_drop()                                    # a sale zeroes every cache while the other copy is adopting the answer
    E2.ACCT_CACHE.update = upd_then_move
    BEH["failidx"] = {2}                                   # the joiner's own read then fails, so only a take-back can leave the caches zeroed
    E2.SINGLES["at"] = 123.0
    ta, tb = pair(E1, G0, E2, G0)
    E2.ACCT_CACHE.__dict__.pop("update", None)
    c["C6 a move during the adoption writes: own read, not the adopted answer"] = len(READS) == 2 and tb.res is not None and tb.res[0] is None
    c["C6b the adopted cache and positions memory were taken back"] = E2.ACCT_CACHE["at"] == 0 and E2.ACCT_POS["at"] == 0
    c["C6c ... and the single-position memory too"] = E2.SINGLES["at"] == 0
    # a money STAMP (not the generation) moving during the adoption writes is taken back too
    reset()
    real_upd = E2.ACCT_CACHE.update

    def upd_then_stamp(*a, **k):
        real_upd(*a, **k)
        set_money(time.time() + 5)
    E2.ACCT_CACHE.update = upd_then_stamp
    BEH["failidx"] = {2}
    E2.SINGLES["at"] = 123.0
    ta, tb = pair(E1, G0, E2, G0)
    E2.ACCT_CACHE.__dict__.pop("update", None)
    c["C6d a stamp move during the adoption writes: own read, everything adopted taken back"] = (
        len(READS) == 2 and tb.res is not None and tb.res[0] is None and E2.ACCT_CACHE["at"] == 0 and E2.ACCT_POS["at"] == 0 and E2.SINGLES["at"] == 0)
    # an error while adopting: take it all back, send its own read, never raise
    reset()
    real_upd = E2.ACCT_CACHE.update
    nupd = [0]

    def upd_boom(*a, **k):
        nupd[0] += 1
        if nupd[0] == 1:
            real_upd(*a, **k)
            raise RuntimeError("adopt boom")
        return real_upd(*a, **k)
    E2.ACCT_CACHE.update = upd_boom
    E2.SINGLES["at"] = 123.0
    ta, tb = pair(E1, G0, E2, G0)
    E2.ACCT_CACHE.__dict__.pop("update", None)
    c["C6e an error while adopting: its own read, nothing raised"] = len(READS) == 2 and tb.exc is None and cost(tb) == 2.0
    c["C6f ... and the half-adopted pieces were taken back first"] = E2.SINGLES["at"] == 0
    reset()
    ta, tb = pair(E1, G0, E1, dict(max_age=0, every_league=True, since=time.time() - 5), expect_join=False)
    c["C7 a since read never joins"] = len(READS) == 2
    reset()
    ta, tb = pair(E1, G0, E2, dict(max_age=60, every_league=True), expect_join=False)
    c["C8 a background read never joins a guard read"] = len(READS) == 2
    c["C8b ... and no merge was counted"] = E1.BAL_SHARE_STATS["merged"] == 0 and E2.BAL_SHARE_STATS["merged"] == 0
    reset()
    E1.fetch_account(**G0)
    E1.fetch_account(**G0)
    c["C9 a finished read is never reused (two sequential reads, two requests)"] = len(READS) == 2 and E1.BAL_SHARE_STATS["merged"] == 0
    # D: failure
    reset()
    BEH["failidx"] = {1}
    ta, tb = pair(E1, G0, E2, G0)
    c["D1 a failed leader read is the joiner's failed read (one request, no bets)"] = len(READS) == 1 and ta.res[0] is None and tb.res is not None and tb.res[0] is None
    reset()
    BEH["raise"] = RuntimeError("boom")
    t0 = time.time()
    ta, tb = pair(E1, G0, E2, G0)
    c["D2 a raising leader raises the same error for the joiner, fail closed"] = (
        len(READS) == 1 and isinstance(ta.exc, RuntimeError) and isinstance(tb.exc, RuntimeError) and tb.res is None and time.time() - t0 < 4)
    c["D3 and leaves nothing registered"] = not E1.ACCT_SHARE["gf"]
    reset()
    for m in (E1, E2):
        m.GF_WAIT = 0.2
    BEH["gate"] = threading.Event()
    ta = T(lambda: E1.fetch_account(**G0)); ta.start()
    wait_until(lambda: len(READS) >= 1)
    BEH["gate"] = None                                    # the second read (the joiner's own) answers at once; the first stays hung
    gate_hung = threading.Event()
    t0 = time.time()
    tb = T(lambda: E2.fetch_account(**G0)); tb.start()
    tb.join(3)
    took = time.time() - t0
    c["D4 a hung leader: the joiner times out into its own read"] = tb.res is not None and cost(tb) == 2.0 and len(READS) == 2 and took < 1.5
    gate_hung.set()
    ta.join(0.1)
    reset()                                               # (the hung leader thread is a daemon; it dies with the test)
    BEH["stale"] = True
    ta, tb = pair(E1, G0, E2, G0)
    c["D5 a held-back (unshareable) leader read is never handed over: own read"] = len(READS) == 2 and cost(tb) == 2.0
    # D: the joiner never waits longer than its own read would take
    reset()
    ta = T(lambda: E1.fetch_account(**G0)); BEH["gate"] = threading.Event(); ta.start()
    wait_until(lambda: len(READS) >= 1)
    tb = T(lambda: E2.fetch_account(**G0)); tb.start()
    wait_until(lambda: any(r["joiners"] for r in E1.ACCT_SHARE["gf"].values()))
    t0 = time.time()
    E1._bal_drop()
    got = wait_until(lambda: len(READS) >= 2, 1.0)
    took = time.time() - t0
    BEH["gate"].set(); ta.join(8); tb.join(8)
    c["D6 a generation move while waiting: the joiner sends its own read AT ONCE (leader still held open)"] = got and took < 0.4 and cost(tb) == 2.0
    reset()
    ta = T(lambda: E1.fetch_account(**G0)); BEH["gate"] = threading.Event(); ta.start()
    wait_until(lambda: len(READS) >= 1)
    tb = T(lambda: E2.fetch_account(**G0)); tb.start()
    wait_until(lambda: any(r["joiners"] for r in E1.ACCT_SHARE["gf"].values()))
    t0 = time.time()
    set_money(time.time() + 5)
    got = wait_until(lambda: len(READS) >= 2, 1.0)
    took = time.time() - t0
    BEH["gate"].set(); ta.join(8); tb.join(8)
    c["D7 a money-stamp move while waiting: the joiner sends its own read AT ONCE"] = got and took < 0.4 and cost(tb) == 2.0
    reset()
    for m in (E1, E2):
        m.GF_WAIT = 0.8
    BEH["gate"] = threading.Event()
    ta = T(lambda: E1.fetch_account(**G0)); ta.start()
    wait_until(lambda: len(READS) >= 1)
    time.sleep(0.5)                                       # the leader began 0.5 s ago; the wait is counted from ITS start
    tb = T(lambda: E2.fetch_account(**G0)); tb.start()
    wait_until(lambda: any(r["joiners"] for r in E1.ACCT_SHARE["gf"].values()))
    t0 = time.time()
    got = wait_until(lambda: READS.count('H') >= 1, 2.0)
    took = time.time() - t0
    BEH["gate"].set(); ta.join(8); tb.join(8)
    c["D8 the joiner's wait ends GF_WAIT after the LEADER began, not after it joined"] = got and took < 0.6 and cost(tb) == 2.0
    # a non-Exception BaseException in the leader is never re-raised in a joiner
    class Stop(BaseException):
        pass
    reset()
    BEH["raise"] = Stop("stop")
    ta, tb = pair(E1, G0, E2, G0)
    c["D9 a BaseException (not Exception) in the leader: the joiner is not given it, sends its own read"] = (
        isinstance(ta.exc, Stop) and tb.exc is None and len(READS) == 2 and cost(tb) == 2.0)
    # anything that stops the leader between registering and reading still wakes the joiner at once
    reset()
    for m in (E1, E2):
        m.GF_WAIT = 1.0
    go = threading.Event()
    real_note = E1.acct_stats_note

    def note_boom(*a, **k):
        go.wait(5)
        raise RuntimeError("stats boom")
    E1.acct_stats_note = note_boom
    try:
        ta = T(lambda: E1.fetch_account(**G0)); ta.start()
        wait_until(lambda: E1.ACCT_SHARE["gf"])
        tb = T(lambda: E2.fetch_account(**G0)); tb.start()
        wait_until(lambda: any(r["joiners"] for r in E1.ACCT_SHARE["gf"].values()))
        t0 = time.time()
        go.set()
        ta.join(5); tb.join(5)
        took = time.time() - t0
    finally:
        E1.acct_stats_note = real_note
    c["D10 a leader that dies before its read wakes the joiner at once (within GF_WAIT), which sends its own read"] = (
        ta.exc is not None and tb.exc is None and cost(tb) == 1.0 and took < 0.7 and not E1.ACCT_SHARE["gf"])
    # E: switch off
    reset()
    settings({"guard_merge_off": True})
    ta, tb = pair(E1, G0, E2, G0, expect_join=False)
    c["E1 switch off: two requests, nothing merged"] = len(READS) == 2 and E2.BAL_SHARE_STATS["merged"] == 0 and E1.BAL_SHARE_STATS["merged"] == 0
    return c


def A():
    reset()
    ok("A1 default: merging is on", E1.guard_merge_on() is True and E1.CFG.get("guard_merge_off") is False)
    settings({"guard_merge_off": True}); E1._GATE_CACHE.clear(); ok("A2 True = off", E1.guard_merge_on() is False)
    settings({"guard_merge_off": "junk"}); E1._GATE_CACHE.clear(); ok("A3 junk = off", E1.guard_merge_on() is False)
    p = settings(); open(p, "w").write("{not json"); E1._GATE_CACHE.clear(); ok("A4 unreadable settings = off", E1.guard_merge_on() is False)
    settings({"guard_merge_off": False}); E1._GATE_CACHE.clear(); ok("A5 a clean False = on", E1.guard_merge_on() is True)
    ok("A6 in SHARED_KEYS", "guard_merge_off" in E1.SHARED_KEYS)
    ok("A7 in WATCHER_SYNCED, the defaults and the engine's settings toggle",
       "guard_merge_off" in E1.WATCHER_SYNCED and '"guard_merge_off": False' in ENG and 'switch("guard_merge_off"' in ENG)
    ok("A8 in the watcher's SYNCED and SET_KEYS", len(re.findall(r'"guard_merge_off"', WAT)) >= 2)
    ok("A9 a toggle on the settings page", "guard_merge_off" in SET)
    ok("A10 both copies share the registry and its lock", E1.ACCT_SHARE is E2.ACCT_SHARE and "gf_lock" in E1.ACCT_SHARE)


def run_real():
    c = scenario()
    for k, v in c.items():
        ok(k, v)
    return c


def hourly():
    reset()
    E1.ACCT_STATS.update(sent=1, cache=0, waited=0, guard=0, since=0.0, told=100.0)
    E1.BAL_SHARE_STATS.update(guard=3, since=1, bg=7, borrow=5, overlap_fb=2, overlap_none=1, merged=6)
    _, out = quiet(E1.acct_stats_note, "sent", now=100.0 + E1.ACCT_STATS_EVERY + 1)
    line = [l for l in out.splitlines() if l.startswith("full account reads this hour")]
    ok("E2 hourly line says how many guard reads merged into an in-flight read",
       len(line) == 1 and "guard reads merged into an in-flight read 6" in line[0] and "guard 3, since 1, background 7" in line[0], out)
    ok("E3 the count resets after the line", E1.BAL_SHARE_STATS["merged"] == 0)
    ok("E4 no amounts and no error/refused words", str(BAL).split(".")[0] not in out and not re.search(r"error|refused", line[0] if line else "x", re.I))
    reset()
    _, out = quiet(lambda: pair(E1, G0, E2, G0))
    ok("E5 merging prints no amount", str(BAL).split(".")[0] not in out)


MUTANTS = [
    ("stale-serving: the slack check is gone", "gf_enter", " and call_at - GF_SLACK <= cur[\"began\"]", ""),
    ("stale-serving: slack bound flipped (joins reads that began later only)", "gf_enter", "call_at - GF_SLACK <= cur[\"began\"]", "call_at - GF_SLACK >= cur[\"began\"]"),
    ("cross-money-move: join ignores the generation and the stamp", "gf_enter", "cur[\"gen\"] == gen and cur[\"money\"] == money", "True"),
    ("cross-money-move: join ignores only the stamp", "gf_enter", " and cur[\"money\"] == money", ""),
    ("cross-money-move: wake-up never looks at the generation or the stamp (nor does the wait)", "gf_take",
     [("time.monotonic() >= end or ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]", "time.monotonic() >= end"),
      ("if not rec[\"ok\"] or ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]:", "if not rec[\"ok\"]:"),
      ("            if ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]:\n                return None\n            if rec[\"at\"]", "            if rec[\"at\"]"),
      ("    if ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]:\n        return None\n    bal_share_note", "    bal_share_note")], None),
    ("cross-money-move: adoption writes not taken back", "gf_take", "(as acct_share_borrow does)\n                ACCT_CACHE[\"at\"] = 0\n", "(as acct_share_borrow does)\n                pass\n"),
    ("cross-money-move: positions memory not taken back", "gf_take", "                ACCT_POS[\"at\"] = 0\n                SINGLES[\"at\"] = 0\n                return None", "                SINGLES[\"at\"] = 0\n                return None"),
    ("the finished read stays registered and open", "gf_finish", [("            rec[\"closed\"] = True\n", "            pass\n"), ("if ACCT_SHARE[\"gf\"].get(rec[\"mode\"]) is rec:", "if False:")], None),
    ("deadlock: joiners are never woken", "gf_finish", "            rec[\"done\"].set()\n", "            pass\n"),
    ("deadlock: the wait has no bound", "gf_take", "            return None\n    if rec[\"err\"]", "            pass\n    if rec[\"err\"]"),
    ("the wait is counted from the join, not the leader's start", "gf_take", "end = rec.get(\"began\", time.monotonic()) + GF_WAIT", "end = time.monotonic() + GF_WAIT"),
    ("no early give-up on a generation move", "gf_take", "time.monotonic() >= end or ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]", "time.monotonic() >= end or money_seen() != rec[\"money\"]"),
    ("no early give-up on a money-stamp move", "gf_take", "time.monotonic() >= end or ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]", "time.monotonic() >= end or ACCT_SHARE[\"gen\"] != rec[\"gen\"]"),
    ("a BaseException is re-raised in the joiner", "fetch_account", "err=exc if isinstance(exc, Exception) else None", "err=exc"),
    ("a leader that dies before its read never wakes the joiner", "fetch_account", "gf_finish(gf_rec)                                # no-op", "pass                                # no-op"),
    ("take-back looks at the generation only", "gf_take", "if ACCT_SHARE[\"gen\"] != rec[\"gen\"] or money_seen() != rec[\"money\"]:   # money moved DURING", "if ACCT_SHARE[\"gen\"] != rec[\"gen\"]:   # money moved DURING"),
    ("take-back forgets the single-position memory", "gf_take", "                SINGLES[\"at\"] = 0\n                return None", "                return None"),
    ("an error while adopting is not caught", "gf_take", "        except Exception:                                                    # any trouble while adopting", "        except KeyError:                                                    # any trouble while adopting"),
    ("leader exception swallowed (joiner told nothing, sends its own)", "fetch_account", "gf_finish(gf_rec, err=exc if isinstance(exc, Exception) else None)", "gf_finish(gf_rec)"),
    ("leader exception: joiner returns instead of raising", "gf_take", "        raise rec[\"err\"]", "        return None"),
    ("a failed read is not carried to the joiner", "gf_take", "    if rec[\"fail\"]:", "    if False:"),
    ("the joiner gets the leader's own list (no snapshot)", "gf_take", "    value = copy.deepcopy(rec[\"res\"])", "    value = rec[\"res\"]"),
    ("positions memory recency guard dropped (older read overwrites a newer one)", "gf_take", "if pos and float(ACCT_POS.get(\"read_at\") or 0) < float(pos.get(\"read_at\") or 0):", "if pos:"),
    ("the other copy does not adopt the read", "gf_take", "    if rec[\"owner\"] is not _SHARE_ME:", "    if False:"),
    ("adopted read re-stamped with now", "gf_take", "ACCT_CACHE.update(at=rec[\"at\"], value=copy.deepcopy(value))", "ACCT_CACHE.update(at=time.time(), value=copy.deepcopy(value))"),
    ("fresh and urgent reads share", "fetch_account", "gf_mode = \"fresh\" if max_age <= 0 else \"urgent\"", "gf_mode = \"fresh\""),
    ("a since read may join", "fetch_account", "if guard and guard_merge_on() and not hub_up():", "if (guard or since is not None) and guard_merge_on() and not hub_up():"),
    ("a background read may join", "fetch_account", "if guard and guard_merge_on() and not hub_up():", "if guard_merge_on() and not hub_up():"),
    ("switch off does not turn merging off", "guard_merge_on", "return kill_allows(\"guard_merge_off\") is True", "return True"),
]


def F():
    for label, name, old, new in MUTANTS:
        restore = mutate(name, old, new)
        if restore is None:
            ok("F " + label + " (mutant could not be built)", False); continue
        try:
            got = scenario()
        except Exception:
            got = {"raised": False}
        finally:
            restore()
        ok("F caught: " + label, not all(got.values()))


for sec in (A, run_real, hourly, F):
    try:
        sec()
    except Exception:
        print("FAIL " + sec.__name__ + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))
