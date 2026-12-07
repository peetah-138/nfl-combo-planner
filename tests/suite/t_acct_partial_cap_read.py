# CHECK: group=engine
"""(#168 MONEY-GATE) A balance request that 429s after fills, settlements and positions were read no longer throws the
fresh combo record away FOR THE SPENDING-CAP CHECK ONLY. Proves, through the REAL read path (fetch_account ->
_fetch_account -> read_with_retry -> cap_bets):
  - fetch_account itself is unchanged (still no bets, no balance, the slow-down note, the shared cooldown starts);
  - the cap check reuses the record while <= ACCT_PARTIAL_AGE old (also inside the cooldown, with 0 new requests);
  - it expires past that age, on a negative age (clock oddity), for another key ID, and after any money move
    (ACCT_CACHE["at"] zeroed or a read stamped);
  - it is never used when a combo's legs could not be read (a combo left out would under-count spend);
  - the cap is never satisfied by anything older than a fresh read would allow (the old 120 s fallback is unchanged,
    the partial only wins when it is the fresher of the two);
  - no balance consumer ever sees it (sizing_base still fails closed on a failed balance);
  - kill switch off = the old behaviour exactly (cap raises CapUnknown);
  - a non-transient balance error (auth) is not treated as partial.
No money figures anywhere (the fake balance is never printed)."""
import os, io, sys, time, tempfile, contextlib, importlib.util, json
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
E.CFG.pop("acct_partial_cap_read", None)
E.MAIN_SAVED = os.path.join(tempfile.mkdtemp(), "none.json")      # no shared settings file: the flag's default applies
E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
E.load_private_key = lambda text: object()
E.note_pots = lambda bal: None
E._read_sleep = lambda s: None
E._cool_rand = lambda: 0.0
E.save_json = lambda *a, **k: None
E.ledger_note = lambda *a, **k: None
E.money_note = lambda *a, **k: None


def http(code, retry_after=None):
    r = requests.Response(); r.status_code = code
    if retry_after is not None:
        r.headers["Retry-After"] = str(retry_after)
    return requests.HTTPError(f"{code}", response=r)


TICK = "KXMVECROSSCATEGORY-TESTCOMBO"
LEGS = [{"ticker": "KXNFLGAME-26DEC07AAABBB-AAA", "side": "yes"}, {"ticker": "KXNFLGAME-26DEC07CCCDDD-CCC", "side": "yes"}]
fake = {"calls": 0, "bal_err": None, "legs": True, "auth": False}
FILLS = [{"ticker": TICK, "action": "buy", "side": "yes", "count": 2, "yes_price_dollars": "0.50", "created_time": "2026-12-05T12:00:00Z"}]


def step(name):
    fake["calls"] += 1


E.account_pages = lambda key, kid, path, field, params=None: (step(path), FILLS if field == "fills" else [])[1]
E.all_positions = lambda key, kid, strict=False: (step("pos"), [])[1]


def bal_get(key, kid, path, params=None):
    step("bal")
    if fake["auth"]:
        raise PermissionError("no")
    if fake["bal_err"] is not None:
        raise fake["bal_err"]
    return {"balance": 5000}


E.account_get = bal_get
E.is_combo = lambda t: str(t).startswith("KXMVE")
E.fetch_legs_parallel = lambda tickers, cache: None
E.combo_legs = lambda t, cache: LEGS if fake["legs"] else None
E.combo_league = lambda legs: "nfl"
E.combo_leagues = lambda legs: ["nfl"]
import datetime as _dt
E.week_of = lambda t: _dt.date(2026, 12, 6)
E.winners_only = lambda legs: []
E.combo_has_misses = lambda t: False
E.in_cap_window = lambda *a, **k: True


def reset():
    E.acct_cooldown_clear()
    E.ACCT_CACHE.update(at=0, value=None)
    E.acct_partial_clear()
    E._log_once = lambda key, line: None
    fake.update(calls=0, bal_err=None, legs=True, auth=False)
    E.CFG["kalshi_key_id"] = "fake-key-id"
    E.CFG.pop("acct_partial_cap_read", None)


def cap(now=None):
    try:
        b = quiet(E.cap_bets, now)
        return round(sum(float(a["cost"]) for a in b), 2)
    except E.CapUnknown:
        return "unknown"


def spent_ok(v):
    return v != "unknown" and v > 0


# 1) the read itself is unchanged: a 429 on the balance step fails for everybody, starts the cooldown, and keeps the record aside
reset(); fake["bal_err"] = http(429, retry_after=30)
r = quiet(E.fetch_account, 60, True)
ok("1a fetch_account on a balance 429: still no bets, no balance, the slow-down note", r[0] is None and r[1] is None and "slow down" in (r[2] or ""))
ok("1b the shared cooldown still starts", E.acct_cooldown_left() > 0)
ok("1c ACCT_CACHE holds no value (no balance consumer can see the record)", E.ACCT_CACHE["value"] is None)
ok("1d the failing step is still reported as balance", E.ACCT_FAIL.get("step") == "balance")
ok("1e the combo record was kept aside", E.ACCT_PARTIAL["bets"] is not None and len(E.ACCT_PARTIAL["bets"]) == 1)

# 2) cache hit inside the age, also inside the cooldown with zero new requests
c0 = fake["calls"]
v = cap()
ok("2a cap check inside the age uses the kept record (not CapUnknown)", spent_ok(v))
ok("2b ...with 0 new Kalshi requests during the cooldown", fake["calls"] == c0)
ok("2c the same combo cost a fresh read would show", v == 1.0)

# 3) expiry
# Fixed, exactly representable clock values on BOTH clocks: no real time, no float rounding at the limit.
T0, W0, LIM = 1000.0, 2000000000.0, E.ACCT_PARTIAL_AGE
E.ACCT_PARTIAL.update(at=T0, wall=W0)
usable = lambda dm, dw: E.acct_partial_bets(now=T0 + dm, wall=W0 + dw) is not None
ok("3a still usable at 19 s", usable(19.0, 19.0))
ok("3b usable exactly at the limit", usable(LIM, LIM))
ok("3c expired just past the limit (either clock)", not usable(LIM + 0.25, LIM) and not usable(LIM, LIM + 0.25))
ok("3d the limit is at most 20 s", E.ACCT_PARTIAL_AGE <= 20.0)
ok("3e a negative age (clock oddity) is refused", not usable(-1.0, 0.0) and not usable(0.0, -1.0))
E.ACCT_PARTIAL["at"] = time.monotonic() - 25
ok("3f aged 25 s: the cap check fails closed (CapUnknown)", cap() == "unknown")

# 3g) the wall clock jumped (Mac slept: monotonic stopped) -> refused, even though the monotonic age is small
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
ok("3g (setup) kept", E.acct_partial_bets() is not None)
ok("3h wall clock 60 s ahead, monotonic unchanged: refused", E.acct_partial_bets(wall=time.time() + 60) is None)
ok("3i wall clock behind the read start: refused", E.acct_partial_bets(wall=E.ACCT_PARTIAL["wall"] - 1) is None)
ok("3j NaN ages are refused", E.acct_partial_bets(now=float("nan")) is None and E.acct_partial_bets(wall=float("nan")) is None)
E.ACCT_PARTIAL["wall"] = time.time() - 60
ok("3k through cap_bets: a slept-through record fails the cap closed", cap() == "unknown")

# 3l) the age handed back is the LARGER of the two clocks (a slept-through wall clock must not look young)
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
t0, w0 = E.ACCT_PARTIAL["at"], E.ACCT_PARTIAL["wall"]
got = E.acct_partial_bets(now=t0 + 2.0, wall=w0 + 7.0)
ok("3l wall age 7 s, monotonic age 2 s: the returned age is 7 s", got is not None and abs(got[1] - 7.0) < 1e-6)
got = E.acct_partial_bets(now=t0 + 9.0, wall=w0 + 3.0)
ok("3m monotonic age 9 s, wall age 3 s: the returned age is 9 s", got is not None and abs(got[1] - 9.0) < 1e-6)

# 4) invalidation: money moved, a read stamped, another key ID
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
ok("4a (setup) kept", E.acct_partial_bets() is not None)
E.ACCT_CACHE["at"] = 0                                   # what every buy / sale / hedge does
ok("4b a buy or sale zeroing the cache drops the record", E.acct_partial_bets() is None and cap() == "unknown")
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.ACCT_CACHE.update(at=0)
ok("4c update(at=0) drops it too", E.acct_partial_bets() is None)
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.ACCT_CACHE.update(at=time.time(), value=([], 1.0, "x"))
ok("4d a newer good read replaces it", E.acct_partial_bets() is None)
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.CFG["kalshi_key_id"] = "another-key-id"
ok("4e a changed account (key ID) is refused", E.acct_partial_bets() is None and cap() == "unknown")
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.CFG["kalshi_key_id"] = ""
ok("4f no key ID is refused", E.acct_partial_bets() is None)

# 5) a combo whose legs could not be read: never kept (it would under-count the spend)
reset(); fake["bal_err"] = http(429); fake["legs"] = False
quiet(E.fetch_account, 60, True)
ok("5 unread combo: nothing kept, the cap check fails closed", E.ACCT_PARTIAL["bets"] is None and cap() == "unknown")

# 6) the cap is never satisfied by something older than a fresher alternative: the old 120 s fallback is unchanged
reset()
old_bets = [{"cost": 7.0, "lgs": ["nfl"], "lg": "nfl", "week": None}]
E.ACCT_CACHE.update(at=time.time() - 100, value=(old_bets, 1.0, "x"))
fake["bal_err"] = http(429); quiet(E.fetch_account, 5, True)     # cache 100 s old > max_age 5: re-read, balance 429
ok("6a (setup) kept", E.acct_partial_bets() is not None)
ok("6b the partial (a few seconds old) wins over the 100 s old cache", cap() == 1.0)
E.ACCT_CACHE["at"] = time.time() - 1.0                  # (stamping 'at' drops the record, as designed)
E.ACCT_CACHE["value"] = (old_bets, 1.0, "x")
E.acct_cooldown_start(http(429, 30))
ok("6c with only the old good read (<= 120 s) the old fallback still works", cap() == 7.0)
E.ACCT_CACHE["at"] = time.time() - 200
ok("6d ...and past 120 s it still fails closed", cap() == "unknown")

# 6e) a cached good read FRESHER than the kept record wins (the fresher-only rule)
reset()
E.acct_cooldown_start(http(429, 30))
E.ACCT_PARTIAL.update(bets=[{"cost": 3.0, "lgs": ["nfl"], "lg": "nfl", "week": None}], key="fake-key-id",
                      at=time.monotonic() - 10, wall=time.time() - 10)
dict.update(E.ACCT_CACHE, at=time.time() - 70, value=([{"cost": 5.0, "lgs": ["nfl"], "lg": "nfl", "week": None}], 1.0, "x"))
ok("6e (setup) cache 70 s old, partial 10 s old: the partial is fresher and is used", cap() == 3.0)
dict.update(E.ACCT_CACHE, at=time.time() - 65)
E.ACCT_PARTIAL.update(at=time.monotonic() - 12, wall=time.time() - 12)
ok("6f the partial 12 s old still beats a 65 s old cache", cap() == 3.0)
E.ACCT_PARTIAL.update(at=time.monotonic() - 19, wall=time.time() - 19)
dict.update(E.ACCT_CACHE, at=time.time() - 65)       # a re-read is due (so it fails) ...
ok("6g ... but judged at a time when the good read is 5 s old (fresher than the 19 s partial): the good read is used",
   cap(now=time.time() - 60) == 5.0)

# 6h) the key ID recorded is the one the read used, not whatever the settings say at the end
reset()
def _swap_key(*a, **k):
    E.CFG["kalshi_key_id"] = "swapped-key-id"
    raise http(429)
E.account_get = _swap_key
quiet(E.fetch_account, 60, True)
ok("6h the record carries the key ID the read used", E.ACCT_PARTIAL["key"] == "fake-key-id" and E.acct_partial_bets() is None)
E.account_get = bal_get

# 6i) the cooldown starts before the combo record is assembled; an error while assembling is still the usual failed read
reset(); fake["bal_err"] = http(429, retry_after=30)
seen = {}
def _boom(tickers, cache):
    seen["cool"] = E.acct_cooldown_left()
    raise RuntimeError("legs exploded")
E.fetch_legs_parallel = _boom
r = quiet(E.fetch_account, 60, True)
ok("6i cooldown already on when the combo record is assembled", seen.get("cool", 0) > 0)
ok("6j an error while assembling: the usual failed read, nothing raised, nothing kept",
   r[0] is None and r[1] is None and "slow down" in (r[2] or "") and E.ACCT_PARTIAL["bets"] is None)
E.fetch_legs_parallel = lambda tickers, cache: None
reset(); fake["bal_err"] = None
E.fetch_legs_parallel = _boom
try:
    quiet(E.fetch_account, 60, True); raised = False
except RuntimeError:
    raised = True
ok("6k an error with a good balance still raises as before (unchanged)", raised)
E.fetch_legs_parallel = lambda tickers, cache: None

# 6l) money moved while the read ran: nothing kept
reset(); fake["bal_err"] = http(429)
def _buy_mid_read(tickers, cache):
    E.ACCT_CACHE["at"] = 0                                # a buy finishing while the read is assembling
E.fetch_legs_parallel = _buy_mid_read
quiet(E.fetch_account, 60, True)
ok("6l a buy finishing mid-read: nothing kept", E.ACCT_PARTIAL["bets"] is None)
E.fetch_legs_parallel = lambda tickers, cache: None
reset()
fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.ACCT_CACHE["value"] = None
ok("6n (via __setitem__) value write drops it", E.ACCT_PARTIAL["bets"] is None)

# 6o) (#178) clearing the whole cache drops the record too, and counts as a write
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
ok("6o (setup) kept", E.acct_partial_bets() is not None)
w0 = E.ACCT_WRITES["n"]
E.ACCT_CACHE.clear()
ok("6p ACCT_CACHE.clear() drops the record and counts a write", E.ACCT_PARTIAL["bets"] is None and E.acct_partial_bets() is None
   and E.ACCT_WRITES["n"] == w0 + 1 and cap() == "unknown")
E.ACCT_CACHE.update(at=0, value=None)

# 6q) (#960 N1, #178) a buy stamps the cache in the gap between the check and the record: the record is dropped again.
# The write lands BEFORE the record is saved (so the write's own clear has nothing to drop); only the second counter
# check inside _fetch_account can catch it.
reset(); fake["bal_err"] = http(429)
_real_record = E.acct_partial_record
def _record_after_buy(*a, **k):
    E.ACCT_CACHE["at"] = 0                                # money moved in the gap
    return _real_record(*a, **k)                          # ...then the (now stale) record is saved
E.acct_partial_record = _record_after_buy
try:
    r = quiet(E.fetch_account, 60, True)
finally:
    E.acct_partial_record = _real_record
ok("6q a buy in the check-to-record gap: nothing kept, the read still fails, the cap fails closed",
   E.ACCT_PARTIAL["bets"] is None and E.acct_partial_bets() is None and r[0] is None and cap() == "unknown")

# 7) never used by a balance consumer: sizing still fails closed when the balance is unreadable
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.SIZING_FILE = os.path.join(tempfile.mkdtemp(), "sizing.json")
base, st = quiet(E.sizing_base)
ok("7 panel sizing is not helped by the kept record (base None, guess)", base is None and st.get("guess") is True)

# 8) kill switch off = old behaviour
reset(); E.CFG["acct_partial_cap_read"] = False
fake["bal_err"] = http(429); r = quiet(E.fetch_account, 60, True)
ok("8a switch off: nothing kept", E.ACCT_PARTIAL["bets"] is None)
ok("8b switch off: the cap check fails closed as before", cap() == "unknown")
ok("8c switch off: the failed read is the same", r[0] is None and "slow down" in (r[2] or "") and E.acct_cooldown_left() > 0)
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
E.CFG["acct_partial_cap_read"] = False
ok("8d switching off after a record was kept refuses it at once", E.acct_partial_bets() is None and cap() == "unknown")
reset()
with open(E.MAIN_SAVED, "w") as f:
    json.dump({"acct_partial_cap_read": False}, f)
fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
ok("8e the shared settings file switch works too", E.ACCT_PARTIAL["bets"] is None)
os.remove(E.MAIN_SAVED)
reset()
ok("8f default is on", E.acct_partial_on() is True)

# 9) other failures are not partial
reset(); fake["auth"] = True
r = quiet(E.fetch_account, 60, True)
ok("9a an auth error on the balance step is a plain failure (nothing kept)", r[0] is None and E.ACCT_PARTIAL["bets"] is None)
reset(); fake["bal_err"] = http(404)
r = quiet(E.fetch_account, 60, True)
ok("9b a non-transient 4xx is a plain failure (nothing kept)", r[0] is None and E.ACCT_PARTIAL["bets"] is None)
reset(); fake["bal_err"] = http(503)
r = quiet(E.fetch_account, 60, True)
ok("9c a 5xx balance failure keeps the record and fails the read", r[0] is None and E.ACCT_PARTIAL["bets"] is not None and E.acct_cooldown_left() <= 0)

# 10) a full success never leaves a record and is unaffected
reset()
r = quiet(E.fetch_account, 60, True)
ok("10 a good read returns bets and balance and keeps nothing aside", r[0] is not None and r[1] is not None and E.ACCT_PARTIAL["bets"] is None)

# 11) the log line names no figures
reset(); fake["bal_err"] = http(429); quiet(E.fetch_account, 60, True)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E.cap_bets()
ok("11 nothing printed carries a dollar sign", "$" not in buf.getvalue())
