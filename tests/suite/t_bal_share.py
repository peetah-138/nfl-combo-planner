# CHECK: group=engine
"""(#1287, MONEY reads) One good full account read shared between the watcher's two engine copies, and the strict overlap base falling back to the
sizing read's balance. A fake read drives the REAL fetch_account / acct_share_* / strict_balance / _overlap_base on TWO engine module instances
(as the watcher holds E and H), handed one shared registry by the watcher's own share_account_cooldown.
  A  the kill switch `bal_share_off`: default on, True/junk/unreadable = off, registered in all the places
  B  a background read (max_age > 0) borrows the other copy's read: no second read, the ORIGINAL stamp kept, the positions memory carried
  C  never for a guard / urgent / since / max_age 0 read; never past the caller's own max_age; never after money moved (in-process or the stamp);
     never a read that began before a move; never a copy's own entry; the borrowed list is a private snapshot
  D  the strict overlap base: the account cache's balance as before, else the sizing read's under CAP_READ_AGE, the smallest of what qualifies,
     nothing qualifying (too old, begun before a money move, cleared) = None = fail closed
  E  switch off = exactly the old behaviour; the hourly line carries counts only (no amounts), never the words error/refused
  F  mutants (each must be caught)
The fake balance is an odd number that must never show up in output."""
import os, io, re, json, time, tempfile, contextlib, importlib.util, traceback, sys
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
READS = []
SIZING = os.path.join(tempfile.mkdtemp(), "sizing.json")


def install(Em, tag):
    Em.hub_up = lambda: False
    Em.MONEY_FLAG = MONEY
    Em.SIZING_FILE = SIZING
    Em.CFG["kalshi_key_id"] = "fake-key-id"

    def fake_fetch(fresh=False, urgent=False):
        READS.append(tag)
        now = time.time()
        Em.ACCT_POS.update(at=now, items=[{"ticker": "T"}], seen=True, read_at=now)
        return ([{"ticker": "KXMVE-A", "cost": 1.0}], BAL, "From your Kalshi account")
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
    for m in (E1, E2):
        m._GATE_CACHE.clear()
        m.ACCT_CACHE.update(at=0, value=None)
        m.ACCT_POS.update(at=0, items=[], seen=False, read_at=0)
        m.BAL_CACHE.update(at=float("-inf"), wall=0.0, v=None)
        m.ACCT_STATS["told"] = time.time()                  # the hourly line must not fire (and zero the counts) in the middle of a scenario
        for k in m.BAL_SHARE_STATS:
            m.BAL_SHARE_STATS[k] = 0
        m.BAL_SHARE_CALLERS.clear()
    E1.ACCT_SHARE.update(full=None)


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


def scenario():
    """{check name: bool}; the real run wants all True, every mutant must turn one False."""
    c = {}
    # B: borrow
    reset()
    a = E1.fetch_account(max_age=60, every_league=True)
    at1 = E1.ACCT_CACHE["at"]
    time.sleep(0.02)
    b = E2.fetch_account(max_age=60, every_league=True)
    c["B1 second copy sends no read of its own"] = READS == ["E"]
    c["B2 same answer"] = a[1] == b[1] and b[0] and b[0][0]["ticker"] == "KXMVE-A"
    c["B3 original stamp kept, never re-stamped"] = E2.ACCT_CACHE["at"] == at1
    c["B4 positions memory carried with its own stamp"] = E2.ACCT_POS["seen"] and E2.ACCT_POS["read_at"] <= at1 + 5 and E2.ACCT_POS["read_at"] > 0
    c["B5 counted as borrowed"] = E2.BAL_SHARE_STATS["borrow"] == 1
    a[0][0]["cost"] = 99.0
    c["B6 private snapshot: the first copy's later change never reaches the other"] = E2.ACCT_CACHE["value"][0][0]["cost"] == 1.0 and E1.ACCT_SHARE["full"]["value"][0][0]["cost"] == 1.0
    b[0][0]["cost"] = 77.0
    c["B6b the borrower's later change never reaches the offer"] = E1.ACCT_SHARE["full"]["value"][0][0]["cost"] == 1.0
    # own entry never borrowed
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E1.ACCT_CACHE.update(at=time.time() - 100, value=E1.ACCT_CACHE["value"])
    E1.fetch_account(max_age=60, every_league=True)
    c["B7 a copy never borrows its own entry"] = READS == ["E", "E"] and E1.BAL_SHARE_STATS["borrow"] == 0
    # C: who may not borrow
    for label, kw in (("guard max_age 0", {"max_age": 0}), ("urgent", {"urgent": True, "max_age": 60}), ("since", {"max_age": 0, "since": time.time() - 5})):
        reset()
        E1.fetch_account(max_age=60, every_league=True)
        E2.fetch_account(every_league=True, **kw)
        c["C1 %s never borrows" % label] = READS == ["E", "H"] and E2.BAL_SHARE_STATS["borrow"] == 0
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E1.ACCT_SHARE["full"]["at"] = time.time() - 40
    E2.fetch_account(max_age=30, every_league=True)
    c["C2 never older than the caller's own max_age"] = READS == ["E", "H"]
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E2.ACCT_CACHE.update(at=time.time() + 5, value=([], 1.0, "n"))
    E2.fetch_account(max_age=60, every_league=True)
    c["C3 never over a newer cache of its own"] = E2.BAL_SHARE_STATS["borrow"] == 0 and E2.ACCT_CACHE["value"][1] == 1.0
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E2.ACCT_CACHE["at"] = 0                                 # money moved in the other copy (a buy or sale zeroes its cache)
    E1.fetch_account(max_age=60, every_league=True)         # first copy's cache is still fresh: nothing to do
    E2.ACCT_CACHE["at"] = 0
    c["C4 a zeroed cache anywhere kills the shared read"] = E1.ACCT_SHARE["full"] is None
    E2.fetch_account(max_age=60, every_league=True)
    c["C4b so the next copy reads for itself"] = READS == ["E", "H"]
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    set_money(time.time() + 0)                              # the money stamp moved after the read began (another process, a sale)
    E2.fetch_account(max_age=60, every_league=True)
    c["C5 the money stamp moving kills a borrow"] = READS == ["E", "H"] and E2.BAL_SHARE_STATS["borrow"] == 0
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E1.ACCT_SHARE["gen"] += 1                               # money moved in a copy: an offer from before it is dead even if still sitting there
    E2.fetch_account(max_age=60, every_league=True)
    c["C4c an offer from before a money move (generation) is never borrowed"] = READS == ["E", "H"] and E2.BAL_SHARE_STATS["borrow"] == 0
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E2.fetch_account(max_age=60, every_league=True, since=time.time() - 120)
    c["C1b a since read (even with a max_age) never borrows"] = READS == ["E", "H"] and E2.BAL_SHARE_STATS["borrow"] == 0
    # a sale lands between the borrow's last check and its writes: nothing pre-sale may survive in the borrower
    reset()
    E1.fetch_account(max_age=60, every_league=True)
    E2.SINGLES["at"] = time.time()
    orig_up = E2.ACCT_CACHE.update

    def racing(*a, **k):
        r = orig_up(*a, **k)
        E2.ACCT_SHARE["gen"] += 1                           # the sale's zeroing, right after the cache write
        return r
    E2.ACCT_CACHE.update = racing
    got = E2.acct_share_borrow(60)
    del E2.ACCT_CACHE.update
    c["C9 a sale during the borrow's writes: no borrow, cache, positions memory and singles memory all dropped"] = (
        got is None and E2.ACCT_POS["at"] == 0 and E2.ACCT_CACHE["at"] == 0 and E2.SINGLES["at"] == 0 and E2.BAL_SHARE_STATS["borrow"] == 0)
    # a guard read never pays for the offer's copy (nothing offered), a background one does
    reset()
    E1.fetch_account(max_age=0, every_league=True)
    c["C10 a guard read offers nothing"] = E1.ACCT_SHARE["full"] is None
    reset(); settings({"bal_share_off": True})
    pings = []
    E1.hub_up = lambda: pings.append(1) or False
    E1.fetch_account(max_age=60, every_league=True)
    E1.hub_up = lambda: False
    c["E1b switch off never pings the hub for the offer"] = not pings
    # a read that began before a money move is never offered
    reset()
    real = E1._fetch_account

    def mid(fresh=False, urgent=False):
        v = real(fresh, urgent)
        E2.ACCT_CACHE["at"] = 0                              # a buy lands in the other copy while this read is out
        return v
    E1._fetch_account = mid
    E1.fetch_account(max_age=60, every_league=True)
    E1._fetch_account = real
    c["C6 a read begun before a move is never offered"] = E1.ACCT_SHARE["full"] is None
    reset()

    def mid2(fresh=False, urgent=False):
        v = real(fresh, urgent)
        set_money(time.time() + 3)
        return v
    E1._fetch_account = mid2
    E1.fetch_account(max_age=60, every_league=True)
    E1._fetch_account = real
    c["C7 a read the money stamp moved during is never offered"] = E1.ACCT_SHARE["full"] is None
    # a failed read is never offered
    reset()
    E1._fetch_account = lambda fresh=False, urgent=False: (None, None, "Couldn't reach")
    E1.fetch_account(max_age=60, every_league=True)
    E1._fetch_account = real
    c["C8 a failed read is never offered"] = E1.ACCT_SHARE["full"] is None
    # E: switch off = old behaviour
    reset(); settings({"bal_share_off": True})
    E1.fetch_account(max_age=60, every_league=True)
    E2.fetch_account(max_age=60, every_league=True)
    c["E1 switch off: each copy reads for itself, nothing offered"] = READS == ["E", "H"] and E1.ACCT_SHARE["full"] is None
    # D: the strict overlap base

    def base(acct_bal, acct_age, bal, bal_age, wall_back=0.0):
        reset()
        E1.ACCT_CACHE.update(at=time.time() - acct_age if acct_bal != "none" else 0, value=([], None if acct_bal in (None, "none") else acct_bal, "n"))
        if bal is not None:
            E1.BAL_CACHE.update(at=time.monotonic() - bal_age, wall=time.time() - bal_age - wall_back, v=bal)
        return E1.strict_balance()
    c["D1 the account cache's balance as before"] = base(5000.0, 10, None, 0) == 5000.0
    c["D2 partial read (no balance) + a fresh sizing read: the sizing balance"] = base(None, 10, 3000.0, 20) == 3000.0
    c["D3 several qualify: the smallest (sizing smaller)"] = base(5000.0, 10, 3000.0, 20) == 3000.0
    c["D4 several qualify: the smallest (account smaller)"] = base(2000.0, 10, 3000.0, 20) == 2000.0
    c["D5 too old (past CAP_READ_AGE) = None, fail closed"] = base(None, 10, 3000.0, E1.CAP_READ_AGE + 5) is None
    c["D6 account cache too old and sizing read too old = None"] = base(5000.0, E1.CAP_READ_AGE + 5, 3000.0, E1.CAP_READ_AGE + 5) is None
    reset()
    E1.ACCT_CACHE.update(at=time.time() - 10, value=([], None, "n"))
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 200, v=3000.0)
    set_money(time.time() - 50)
    c["D7 a sizing read begun before the last money stamp is not used"] = E1.strict_balance() is None
    reset()
    E1.ACCT_CACHE.update(at=0, value=None)
    c["D8 nothing known = None"] = E1.strict_balance() is None
    reset()
    E1.ACCT_CACHE.update(at=time.time() - E1.CAP_READ_AGE - 5, value=([{"ticker": "KXMVE-OLD"}], None, "n"))
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 10, v=3000.0)
    c["D10 a stale combo list never gets a base from the sizing read (fail closed)"] = E1.strict_balance() is None and E1._overlap_base(strict=True) is None
    reset()
    E1.ACCT_CACHE.update(at=0, value=([{"ticker": "KXMVE-PREBUY"}], 5000.0, "n"))          # a buy zeroed `at` but left the pre-buy list behind
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 10, v=3000.0)
    c["D11 a zeroed (pre-buy) combo list never gets a base from the sizing read"] = E1.strict_balance() is None
    reset(); settings({"bal_share_off": True})
    E1.ACCT_CACHE.update(at=time.time() - 10, value=([], None, "n"))
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 10, v=3000.0)
    c["E2 switch off: the sizing balance is not used (old behaviour)"] = E1.strict_balance() is None
    # the real _overlap_base with a partial read and a fresh sizing read
    reset()
    E1.ACCT_CACHE.update(at=time.time() - 10, value=([], None, "n"))
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 10, v=3000.0)
    ob = E1._overlap_base(strict=True)
    c["D9 _overlap_base(strict) answers from the sizing read instead of raising later"] = ob is not None and ob > 0
    reset(); settings({"bal_share_off": True})
    E1.ACCT_CACHE.update(at=time.time() - 10, value=([], None, "n"))
    E1.BAL_CACHE.update(at=time.monotonic() - 10, wall=time.time() - 10, v=3000.0)
    c["E3 switch off: _overlap_base(strict) None as before"] = E1._overlap_base(strict=True) is None
    return c


def A():
    reset()
    ok("A1 default: sharing is on", E1.bal_share_on() is True and E1.CFG.get("bal_share_off") is False)
    settings({"bal_share_off": True}); E1._GATE_CACHE.clear(); ok("A2 True = off", E1.bal_share_on() is False)
    settings({"bal_share_off": "junk"}); E1._GATE_CACHE.clear(); ok("A3 junk = off", E1.bal_share_on() is False)
    settings("{not json"); E1._GATE_CACHE.clear(); ok("A4 unreadable settings = off", E1.bal_share_on() is False)
    settings({"bal_share_off": False}); E1._GATE_CACHE.clear(); ok("A5 a clean False = on", E1.bal_share_on() is True)
    ok("A6 in SHARED_KEYS", "bal_share_off" in E1.SHARED_KEYS)
    ok("A7 in WATCHER_SYNCED and the defaults and the phone switch",
       "bal_share_off" in E1.WATCHER_SYNCED and '"bal_share_off": False' in ENG and 'switch("bal_share_off"' in ENG)
    ok("A8 in the watcher's SYNCED and SET_KEYS", len(re.findall(r'"bal_share_off"', WAT)) >= 2)
    ok("A9 a toggle on the settings page", "bal_share_off" in SET)
    ok("A10 the watcher hands every copy the same registry", E1.ACCT_SHARE is E2.ACCT_SHARE)


def run_real():
    c = scenario()
    for k, v in c.items():
        ok(k, v)
    return c


def hourly():
    reset()
    E1.ACCT_STATS.update(sent=1, cache=0, waited=0, guard=0, since=0.0, told=100.0)
    E1.BAL_SHARE_STATS.update(guard=3, since=1, bg=7, borrow=5, overlap_fb=2, overlap_none=1)
    E1.BAL_SHARE_CALLERS.update({"cap_bets<maker_pass": 4, "api_results_work<x": 3})
    _, out = quiet(E1.acct_stats_note, "sent", now=100.0 + E1.ACCT_STATS_EVERY + 1)
    line = [l for l in out.splitlines() if l.startswith("full account reads this hour")]
    ok("E4 hourly line carries the new counts", len(line) == 1 and "guard 3, since 1, background 7" in line[0] and "shared from the other copy 5" in line[0]
       and "overlap base from the sizing read 2, none in bounds 1" in line[0] and "cap_bets<maker_pass 4" in line[0], out)
    ok("E5 counts reset after the line", not any(E1.BAL_SHARE_STATS.values()) and not E1.BAL_SHARE_CALLERS)
    ok("E6 no amounts and no error/refused words", str(BAL).split(".")[0] not in out and not re.search(r"error|refused", line[0] if line else "x", re.I))
    new_logs = re.findall(r'print\("full account reads this hour[^\n]*', ENG)
    ok("E7 the new log text avoids error/refused", bool(new_logs) and not re.search(r"error|refused", " ".join(new_logs), re.I))
    # real reads print nothing with amounts
    reset()
    _, out = quiet(lambda: (E1.fetch_account(max_age=60, every_league=True), E2.fetch_account(max_age=60, every_league=True)))
    ok("E8 reading and borrowing print no amount", str(BAL).split(".")[0] not in out)


MUTANTS = [
    ("max instead of min in the strict balance", "strict_balance", "min(float(c) for c in cands)", "max(float(c) for c in cands)"),
    ("age bound dropped (stale sizing balance used, fail-closed lost)", "strict_balance", "0 <= now - BAL_CACHE[\"at\"] <= max_age and", "True and"),
    ("money-stamp check dropped from the sizing candidate", "strict_balance", " and BAL_CACHE[\"wall\"] >= money_seen()", ""),
    ("sizing balance used beside a stale combo list", "strict_balance", "if bal_share_on() and combos_fresh:", "if bal_share_on():"),
    ("account-cache age bound dropped", "strict_balance", "if at and time.time() - at <= max_age:", "if at:"),
    ("borrow ignores the money stamp", "acct_share_borrow",
     [("< max_age) or money_seen() != e[\"money\"]:", "< max_age):"), ("e[\"gen\"] or money_seen() != e[\"money\"]:", "e[\"gen\"]:")], None),
    ("borrow ignores the generation (money moved in a copy), before and after adopting", "acct_share_borrow",
     [(" or e[\"gen\"] != ACCT_SHARE[\"gen\"]", ""), ("if ACCT_SHARE[\"gen\"] != e[\"gen\"]:", "if False:")], None),
    ("borrow ignores the caller's max_age", "acct_share_borrow", "if not (0 <= now - e[\"at\"] < max_age)", "if not (0 <= now - e[\"at\"])"),
    ("borrowed read re-stamped with now", "acct_share_borrow", "ACCT_CACHE.update(at=e[\"at\"], value=value)", "ACCT_CACHE.update(at=time.time(), value=value)"),
    ("borrow shares the other copy's list (no snapshot)", "acct_share_borrow", "value = copy.deepcopy(e[\"value\"])", "value = e[\"value\"]"),
    ("publish shares its own list (no snapshot)", "acct_share_publish", "\"value\": copy.deepcopy(value)", "\"value\": value"),
    ("publish ignores a move during the read", "acct_share_publish", "if ACCT_SHARE[\"gen\"] != gen0 or money_seen() != money0:", "if False:"),
    ("a copy borrows its own entry", "acct_share_borrow", "e[\"owner\"] is _SHARE_ME or ", ""),
    ("a guard read may borrow", "fetch_account", "can_borrow = not guard and max_age > 0 and since is None", "can_borrow = max_age >= 0"),
    ("a sale during the writes leaves the positions memory", "acct_share_borrow", "ACCT_POS[\"at\"] = 0 ", "pass "),
    ("a sale during the writes leaves the singles memory", "acct_share_borrow", "SINGLES[\"at\"] = 0\n", "pass\n"),
    ("a guard read offers its read", "fetch_account", "(not guard or (live_urgent and guard_share_on()))", "True"),
    ("a since read may borrow", "fetch_account", "can_borrow = not guard and max_age > 0 and since is None", "can_borrow = not guard and max_age > 0"),
    ("switch off does not turn sharing off", "bal_share_on", "return kill_allows(\"bal_share_off\") is True", "return True"),
    ("the money move does not drop the shared read", "_bal_drop", "    ACCT_SHARE[\"full\"] = None\n", ""),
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
