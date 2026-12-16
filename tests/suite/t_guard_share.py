# CHECK: group=engine
"""(#1334, MONEY reads) The live loop's urgent full account read is offered to the other engine copy, which borrows it for its background cap reads and
for panel sizing's balance, instead of sending its own requests. A fake read drives the REAL fetch_account / acct_share_publish / acct_share_borrow /
balance_for_sizing on TWO engine module instances (as the watcher holds E and H), handed one shared registry by the watcher's own share_account_cooldown.
  A  the kill switch `guard_share_off`: default on, True/junk/unreadable = off, registered in all the places
  B  the live loop's urgent read is borrowed: by a background cap read (no second read) and by panel sizing (no balance request), with the original stamp
  C  never stale or across a money move: a generation bump, a money-stamp move, an offer older than the sizing reuse (BAL_TTL), a sell-confirm
     (max_age 0) read never publishes, a failed or held-back read never publishes, no re-stamping
  D  switch off (or bal_share_off) = exactly the old behaviour: nothing offered, sizing sends its own request
  E  the answer in a cooldown or after a failed read comes from the offer; no amounts in the output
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


REQ = []                                               # every balance request the sizing read would have sent
_KEY = os.path.join(tempfile.mkdtemp(), "k.pem"); open(_KEY, "w").write("x")
for _m in (E1, E2):
    _m.KEYFILE = _KEY
    _m.load_private_key = lambda s: None
    _m.account_get = lambda key, key_id, path, *a, **k: (REQ.append(path) or {"balance": 1234567})
    _m.money_prio_note = lambda *a, **k: None


GU = dict(max_age=60, every_league=True, urgent=True)      # the live loop's read (mine_page, urgent while auto sell is on)
G0 = dict(max_age=0, every_league=True)                    # a sell-confirm read
BG = dict(max_age=60, every_league=True)                   # a cap check


def reset2():
    reset()
    REQ.clear()
    for m in (E1, E2):
        m.BAL_FAIL.update(at=float("-inf"), note=None)
        m.BAL_COOL["until"] = 0.0
        m.BAL_RETRY.update(due=0.0, n=0)
        m.BAL_GEN["n"] = 0


def offer_at():
    e = E1.ACCT_SHARE.get("full")
    return e["at"] if e else None


def scenario():
    c = {}
    # B: borrowed by a background cap read
    reset2()
    E1.fetch_account(**GU)
    c["B1 the live loop's urgent read is offered to the other copy"] = len(READS) == 1 and E1.ACCT_SHARE["full"] is not None
    r = E2.fetch_account(**BG)
    c["B2 the other copy's cap read uses it: no second read, the same answer"] = len(READS) == 1 and r[0] and r[0][0]["cost"] == 1.0
    c["B3 counted as a borrow, not re-stamped"] = E2.BAL_SHARE_STATS["borrow"] == 1 and E2.ACCT_CACHE["at"] == offer_at()
    # B: borrowed by panel sizing
    reset2()
    E1.fetch_account(**GU)
    bal, note = E2.balance_for_sizing()
    c["B4 panel sizing takes the balance from the offer: no balance request, no read"] = bal == BAL and note is None and not REQ and len(READS) == 1
    c["B5 the borrow keeps the original stamp"] = E2.ACCT_CACHE["at"] == offer_at()
    # B6: in a cooldown / right after a failed read it still answers from the offer instead of going quiet
    reset2()
    E1.fetch_account(**GU)
    E2.BAL_FAIL.update(at=time.monotonic(), note="slow down")
    bal, note = E2.balance_for_sizing()
    c["B6 after a failed sizing read the offer still answers (no request)"] = bal == BAL and not REQ
    reset2()
    bal, note = E2.balance_for_sizing()
    c["B7 no offer: sizing asks Kalshi itself, exactly as before"] = len(REQ) == 1
    # C: never stale
    reset2()
    E1.fetch_account(**GU)
    E1.ACCT_SHARE["gen"] += 1
    E2.balance_for_sizing()
    c["C1 a buy or sale (generation bump) kills the offer: sizing asks Kalshi"] = len(REQ) == 1
    reset2()
    E1.fetch_account(**GU)
    set_money(time.time() + 5)
    E2.balance_for_sizing()
    r = E2.fetch_account(**BG)
    c["C2 a money-stamp move kills the offer: sizing asks, the cap read reads"] = len(REQ) == 1 and len(READS) == 2
    reset2()
    E1.fetch_account(**GU)
    E1.ACCT_SHARE["full"]["at"] -= (E1.BAL_TTL + 1)
    E2.balance_for_sizing()
    c["C3 an offer older than the sizing reuse (BAL_TTL) is not used by sizing"] = len(REQ) == 1
    reset2()
    E1.fetch_account(**G0)
    c["C4 a sell-confirm (max_age 0) read never publishes"] = E1.ACCT_SHARE["full"] is None
    reset2()
    E1.fetch_account(max_age=0, every_league=True, urgent=True)
    c["C5 an urgent read with max_age 0 is a sell-confirm read: it never publishes"] = E1.ACCT_SHARE["full"] is None
    reset2()
    BEH["failidx"] = {1}
    E1.fetch_account(**GU)
    c["C6 a failed read is never offered"] = E1.ACCT_SHARE["full"] is None
    reset2()
    BEH["stale"] = True
    E1.fetch_account(**GU)
    c["C7 a read the hub held back is never offered"] = E1.ACCT_SHARE["full"] is None
    reset2()
    E1.fetch_account(**GU)
    E1.ACCT_SHARE["full"]["at"] -= 70
    r = E2.fetch_account(**BG)
    c["C8 a cap read never takes an offer older than its own max_age"] = len(READS) == 2
    reset2()
    E1.fetch_account(**GU)
    E2.balance_for_sizing()
    c["C9 the other copy's own state is untouched when the offer is refused later"] = E1.ACCT_SHARE["full"] is not None
    reset2()
    E1.fetch_account(**GU)
    began = E1.ACCT_SHARE["full"]["at"]
    E1.ACCT_SHARE["full"] = None
    E1.acct_share_publish((None, None, "x"), began, E1.ACCT_SHARE["gen"], E1.money_seen())
    c["C10 a failed value is never offered"] = E1.ACCT_SHARE["full"] is None
    E1.acct_share_publish(([{"ticker": "T"}], BAL, "x"), began, E1.ACCT_SHARE["gen"] - 1, E1.money_seen())
    c["C11 a read that began before a money move is never offered"] = E1.ACCT_SHARE["full"] is None
    # D: switches
    reset2()
    settings({"guard_share_off": True})
    E1.fetch_account(**GU)
    c["D1 switch off: the urgent read is not offered"] = E1.ACCT_SHARE["full"] is None
    E2.balance_for_sizing()
    c["D2 switch off: sizing sends its own request"] = len(REQ) == 1
    reset2()
    E1.fetch_account(**BG)                                # a BACKGROUND read still offers (the older, separate switch) ...
    settings({"guard_share_off": True}); E1._GATE_CACHE.clear(); E2._GATE_CACHE.clear()
    E2.balance_for_sizing()
    c["D3 switch off: sizing never borrows even a background offer"] = len(REQ) == 1
    reset2()
    settings({"bal_share_off": True})
    E1.fetch_account(**GU)
    c["D4 bal_share_off also stops the offer"] = E1.ACCT_SHARE["full"] is None
    reset2()
    settings({"guard_share_off": "junk"})
    E1.fetch_account(**GU)
    c["D5 a junk switch = off"] = E1.ACCT_SHARE["full"] is None
    return c


def A():
    reset2()
    ok("A1 default: sharing is on", E1.guard_share_on() is True and E1.CFG.get("guard_share_off") is False)
    settings({"guard_share_off": True}); E1._GATE_CACHE.clear(); ok("A2 True = off", E1.guard_share_on() is False)
    settings({"guard_share_off": "junk"}); E1._GATE_CACHE.clear(); ok("A3 junk = off", E1.guard_share_on() is False)
    p = settings(); open(p, "w").write("{not json"); E1._GATE_CACHE.clear(); ok("A4 unreadable settings = off", E1.guard_share_on() is False)
    settings({"guard_share_off": False}); E1._GATE_CACHE.clear(); ok("A5 a clean False = on", E1.guard_share_on() is True)
    ok("A6 in SHARED_KEYS", "guard_share_off" in E1.SHARED_KEYS)
    ok("A7 in WATCHER_SYNCED, the defaults and the engine's settings toggle",
       "guard_share_off" in E1.WATCHER_SYNCED and '"guard_share_off": False' in ENG and 'switch("guard_share_off"' in ENG)
    ok("A8 in the watcher's SYNCED and SET_KEYS", len(re.findall(r'"guard_share_off"', WAT)) >= 2)
    ok("A9 a toggle on the settings page", "guard_share_off" in SET)
    ok("A10 both copies share one offer slot", E1.ACCT_SHARE is E2.ACCT_SHARE)


def run_real():
    c = scenario()
    for k, v in c.items():
        ok(k, v)


def output():
    reset2()
    _, out = quiet(lambda: (E1.fetch_account(**GU), E2.balance_for_sizing(), E2.fetch_account(**BG)))
    ok("E1 no amount in anything printed while sharing", str(BAL).split(".")[0] not in out)


MUTANTS = [
    ("a sell-confirm read publishes too", "fetch_account", "(not guard or (live_urgent and guard_share_on()))", "True"),
    ("the offer ignores the switch", "fetch_account", "(live_urgent and guard_share_on())", "live_urgent"),
    ("every urgent read publishes (max_age 0 included)", "fetch_account", "live_urgent = bool(urgent) and max_age > 0 and since is None", "live_urgent = bool(urgent)"),
    ("sizing borrow ignores the switch", "bal_borrow_for_sizing", "if not guard_share_on() or hub_up():", "if hub_up():"),
    ("sizing never borrows", "bal_borrow_for_sizing", "if acct_share_borrow(BAL_TTL) is None:", "if True:"),
    ("the borrow ignores a generation bump", "acct_share_borrow",
     [("e[\"gen\"] != ACCT_SHARE[\"gen\"] or not e.get(\"pos\")", "not e.get(\"pos\")"),
      ("if ACCT_SHARE[\"gen\"] != e[\"gen\"] or money_seen() != e[\"money\"]:", "if money_seen() != e[\"money\"]:"),
      ("if ACCT_SHARE[\"gen\"] != e[\"gen\"]:  ", "if False:  ")], None),
    ("the borrow ignores a money-stamp move", "acct_share_borrow",
     [("if not (0 <= now - e[\"at\"] < max_age) or money_seen() != e[\"money\"]:", "if not (0 <= now - e[\"at\"] < max_age):"),
      ("if ACCT_SHARE[\"gen\"] != e[\"gen\"] or money_seen() != e[\"money\"]:", "if ACCT_SHARE[\"gen\"] != e[\"gen\"]:")], None),
    ("the borrow ignores the caller's age bound",
     "acct_share_borrow", "if not (0 <= now - e[\"at\"] < max_age) or money_seen() != e[\"money\"]:", "if money_seen() != e[\"money\"]:"),
    ("the borrow re-stamps the read with now", "acct_share_borrow", "ACCT_CACHE.update(at=e[\"at\"], value=value)", "ACCT_CACHE.update(at=time.time(), value=value)"),
    ("a failed read is offered", "acct_share_publish", "if not bal_share_on() or not value or value[0] is None:", "if not bal_share_on() or not value:"),
    ("the offer ignores a money move that began during the read", "acct_share_publish", "if ACCT_SHARE[\"gen\"] != gen0 or money_seen() != money0:", "if False:"),
    ("the switch reads True always", "guard_share_on", "return kill_allows(\"guard_share_off\") is True", "return True"),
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


for sec in (A, run_real, output, F):
    try:
        sec()
    except Exception:
        print("FAIL " + sec.__name__ + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))
