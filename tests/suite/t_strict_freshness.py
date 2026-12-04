# CHECK: group=engine
# (r163) Strict overlap reads (full auto's extras, killer deals) fail closed on OLD data, not only on missing data.
# Before: a SINGLES/ACCT_POS memory filled once counted as a clean read forever, and `_overlap_base` trusted any cached
# balance however old. Now a strict read needs the singles read (`read_at`) and the balance read (`ACCT_CACHE["at"]`)
# within CAP_READ_AGE (120 s, the bound every cap check uses). Lenient callers (display lists) are unchanged.
# Also the hub-path one-time warning in its urgent and fresh variants. Fakes only; balances here are made-up test
# numbers and are never printed.
import os, tempfile, time, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

BOUND = E.CAP_READ_AGE
ok("the bound is the existing cap-check bound, 120 s", BOUND == 120)
E.overlap_settings = lambda: (True, 2, 8)
E.sizing_base = lambda balance=None, save=False: (50.0, None)         # fixed fake base: no account, nothing saved
hot = {"t": "KXNBAGAME-26NOV23CCCDDD-CCC", "event": "KXNBAGAME-26NOV23CCCDDD", "cost": 5.0, "state": "live"}
hot2 = dict(hot, t="KXNBAGAME-26NOV23CCCDDD-DDD")
KEY = E.overlap_key(hot["event"], hot["t"])
clear_extra = {"legs": [{"ticker": "KXNBAGAME-26NOV24EEEFFF-EEE", "event": "KXNBAGAME-26NOV24EEEFFF"}]}
hot_extra = {"legs": [{"ticker": hot["t"], "event": hot["event"]}]}


def state(singles_age, base_age, items=(hot, hot2), pos_age=None):
    now = time.time()
    E.SINGLES.clear(); E.SINGLES.update(at=0, items=list(items), mk={}, mk_at={}, seen=True)
    if singles_age is not None:
        E.SINGLES["read_at"] = now - singles_age
    E.ACCT_POS.clear(); E.ACCT_POS.update(at=0, items=[], seen=pos_age is not None)
    if pos_age is not None:
        E.ACCT_POS["read_at"] = now - pos_age
    E.ACCT_CACHE.update(at=(now - base_age) if base_age is not None else 0, value=([], 100.0, "test"))


def raises(f, *a, **k):
    try:
        f(*a, **k); return False
    except Exception:
        return True


# 1. stale singles under strict
state(60, 60)
ok("fresh singles (60 s old): strict read unchanged, 2 singles", len(E._overlap_singles(strict=True)) == 2)
state(BOUND + 1, 60)
ok("stale singles (121 s old): strict read raises", raises(E._overlap_singles, strict=True))
ok("stale singles: the lenient read is unchanged, still 2 singles", len(E._overlap_singles()) == 2)
state(None, 60)
ok("seen but no read stamp: strict raises", raises(E._overlap_singles, strict=True))
state(BOUND + 1, 60, items=(), pos_age=30)
ok("empty singles, positions read 30 s ago: strict reads empty", E._overlap_singles(strict=True) == [])
state(BOUND + 1, 60, items=(), pos_age=BOUND + 1)
ok("empty singles, both memories 121 s old: strict raises", raises(E._overlap_singles, strict=True))
state(BOUND + 1, 60, pos_age=30)
ok("stale SINGLES items + fresh positions stamp: strict refuses (never returns the stale items)", raises(E._overlap_singles, strict=True))
state(BOUND + 1, 60, pos_age=BOUND + 1)
ok("items and positions both 121 s old: strict raises", raises(E._overlap_singles, strict=True))
state(60, 60, pos_age=30)
ok("both fresh: strict passes with 2 singles", len(E._overlap_singles(strict=True)) == 2)
state(60, 60, pos_age=BOUND + 1)
ok("SINGLES fresh + positions stale: strict passes with 2 singles", len(E._overlap_singles(strict=True)) == 2)
state(60, 60)
E.SINGLES.update(at=0)
ok("a buy zeroing the 'at' stamp does not make a fresh read stale", len(E._overlap_singles(strict=True)) == 2)

# 2. _overlap_base age
state(60, 60)
ok("fresh balance (60 s): strict base 50.0, lenient 50.0", E._overlap_base(strict=True) == 50.0 and E._overlap_base() == 50.0)
state(60, BOUND + 1)
ok("stale balance (121 s): strict base None, lenient still 50.0", E._overlap_base(strict=True) is None and E._overlap_base() == 50.0)
state(60, None)
ok("balance stamp cleared (at 0): strict base None, lenient still 50.0", E._overlap_base(strict=True) is None and E._overlap_base() == 50.0)

# 3. the callers: exposure, overlap_games, full auto's read and ok
state(60, 60)
ok("game_exposure strict fresh: 2 bets on the game", E.game_exposure(strict=True, panel_items=[])[KEY]["n"] == 2)
state(BOUND + 1, 60)
ok("game_exposure strict stale singles: raises", raises(E.game_exposure, strict=True, panel_items=[]))
ok("game_exposure lenient stale: unchanged (2 bets)", E.game_exposure(panel_items=[])[KEY]["n"] == 2)
state(60, 60)
over = E._fa_overlap_read(panel_items=[])
ok("fresh: the hot game is over the line, as before", isinstance(over, dict) and KEY in over)
ok("fresh: a clear extra is ok, a hot extra refused, as before", E._fa_overlap_ok(clear_extra, over) is True and E._fa_overlap_ok(hot_extra, over) is False)
state(BOUND + 1, 60)
ok("stale singles: _fa_overlap_read None, even a clear extra refused", E._fa_overlap_read(panel_items=[]) is None and E._fa_overlap_ok(clear_extra, None) is False)
state(60, BOUND + 1)
lines = []
ok("stale balance: _fa_overlap_read None and logs one plain line", E._fa_overlap_read(lambda *a: lines.append(a), panel_items=[]) is None and len(lines) == 1)
ok("stale balance: overlap_games strict raises, lenient answers", raises(E.overlap_games, strict=True, panel_items=[]) and isinstance(E.overlap_games(), dict))

# 4. the hub-path warning (r162 nit): urgent and fresh variants, and silence once something was read
_cn, _hu, _hc = E.console_note, E.hub_up, E.hub_call
notes, calls = [], []
E.console_note = lambda m: notes.append(m)
E.hub_up = lambda: True
E.hub_call = lambda op, **k: (calls.append(k) or {"value": [[], 1.0, None]})
for label, kw, flag in (("urgent", {"urgent": True}, "urgent"), ("fresh", {"fresh": True}, "fresh")):
    notes.clear(); calls.clear(); E.HUB_SEEN_WARNED["done"] = False
    E.SINGLES.clear(); E.ACCT_POS.clear()
    r1 = E._fetch_account(**kw); r2 = E._fetch_account(**kw)
    ok(f"hub path, {label} read: answer unchanged", r1 == ([], 1.0, None) and r2 == r1)
    ok(f"hub path, {label} read: flag goes to the hub, one warning only", len(calls) == 2 and all(c.get(flag) is True for c in calls) and sum("hub_conf" in n for n in notes) == 1)
notes.clear(); E.HUB_SEEN_WARNED["done"] = False
E.SINGLES.update(seen=True, read_at=time.time())
E._fetch_account(urgent=True)
ok("hub path with the singles already read: no warning", not notes and E.HUB_SEEN_WARNED["done"] is False)
E.console_note, E.hub_up, E.hub_call = _cn, _hu, _hc

# 5. open_singles stamps the positions' REAL read time: a reused saved copy keeps its old stamp
for age in (200, 100):
    now = time.time()
    E.SINGLES.clear(); E.SINGLES.update(at=0, items=[], mk={}, mk_at={}, seen=False)
    E.ACCT_POS.clear(); E.ACCT_POS.update(at=now - age, items=[], seen=True, read_at=now - age)
    E.open_singles(max_age=0)
    ok(f"{age} s old positions copy reused: stamp keeps its age, strict {'raises' if age > BOUND else 'reads'}",
       abs((time.time() - E.SINGLES["read_at"]) - age) < 5 and raises(E._overlap_singles, strict=True) == (age > BOUND))
E.SINGLES.clear(); E.SINGLES.update(at=0, items=[], mk={}, mk_at={}, seen=False)
E.ACCT_POS.clear(); E.ACCT_POS.update(at=time.time() - 200, items=[], seen=True)
E.open_singles(max_age=0)
ok("a reused copy with no stamp stays unstamped: strict raises", not E.SINGLES.get("read_at") and raises(E._overlap_singles, strict=True))

# 6. killer_overlap with a stale balance fails closed (the exposure itself reads fine)
_ke = E.killer_exposure
E.killer_exposure = lambda now=None: {KEY: {"n": 0, "risk": 0.0}}
leg = [{"ticker": hot["t"], "event": hot["event"]}]
state(60, 60)
ok("killer_overlap fresh balance (60 s): clear", E.killer_overlap(leg) is None)
state(60, BOUND + 1)
ok("killer_overlap stale balance (121 s): refuses as unreadable", E.killer_overlap(leg) == E.KILLER_OVERLAP_UNREAD)
state(60, None)
ok("killer_overlap balance stamp cleared: refuses as unreadable", E.killer_overlap(leg) == E.KILLER_OVERLAP_UNREAD)
E.killer_exposure = _ke
