# CHECK: group=engine
# Look-ahead through the real full-auto loop (money-gate): extras tagged and inside their share of the cap, the master switch, Pause, the kill
# switch (not added, an old one skipped), the paper copy unchanged, and the 4 AM rollover counting them in their own day.
import os, time, tempfile, json, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
E.fetch_account = lambda **k: ([], 300.0, None)
E.ACCT_CACHE.update(at=time.time(), value=([], 300.0, None))   # (#880) the overlap check needs the balance the real read caches; (r163) read within CAP_READ_AGE, as cap_bets' fresh read leaves it
E.SINGLES.update(seen=True, read_at=time.time())   # (#883) the open singles count as read from the account
E.account_events = lambda *a, **k: set()
SENT = []
E.kalshi_send = lambda *a, **k: (SENT.append((a, k)) or {})          # every Kalshi call is recorded, none leaves
E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
BOUGHT = []
BUY_REAL = E.buy_single
E.buy_single = lambda t, n, px: (BOUGHT.append((t, n, px)) or (n, None))
E.can_trade = lambda: True
HELD_REAL = E._held_all
E._held_all = lambda: []
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()


def mk(t, ev, f, p, k):
    l = {"ticker": t, "event": ev, "pick": t, "p": p, "fair": f}; E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(k))
    return E._cand("single", "nba", [l], f, (f - p - E.single_fee(p)) / (p + E.single_fee(p)), "w", price=p)


def fresh(n=5):
    """A new draft panel of n different games (a clean slate for each case)."""
    E._panel_table()
    E.store_x("delete from panel", ())
    cs = [mk(f"T{i}", f"KXNBAGAME-G{i}", .60 + i / 100, .50, now + 9000) for i in range(n)]
    E.PANEL_POOL = {"nba": (time.time(), cs)}
    E.panel_pass()
    return E.panel_get("real")


def reset_state():
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.TRADING_PAUSED = None
    BOUGHT.clear(); SENT.clear()


def day_items():
    return E.panel_get("real")["items"]

E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
E.CFG["panel_budget"] = 200
KEY = "look_ahead_off"
TOMORROW = E._panel_day(now + 30 * 3600)


def amk(n, f=.72, p=.50):
    c = mk(f"A{n}", f"KXNBAGAME-AH{n}", f, p, now + 30 * 3600)
    c["ahead"], c["ahead_day"] = True, TOMORROW
    return c


def settings(body=None):
    pth = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(pth, "w").write(json.dumps(body))
    E.MAIN_SAVED = pth


def extras_with(cs):
    E.PANEL_POOL["nba"] = (time.time(), E.PANEL_POOL["nba"][1] + cs)
    E.panel_pass()


def live_ahead():
    return [c for c in day_items() if c.get("ahead") and c["state"] in E.PANEL_LIVE]


# ---- on: an approved panel, room under the cap: look-ahead bets arrive as extras, tagged, inside their share
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
n1 = len(BOUGHT)
A = [amk(i) for i in range(5)]
extras_with(A)
ex = E.panel_get("extra") or {}
ok("the extras row offers look-ahead bets, tagged", any(c.get("ahead") for c in ex.get("items", [])))
r = E.full_auto_pass(now=time.time())
mine = live_ahead()
ok("full auto adds some through panel_add, each tagged with its own day", mine and all(c["ahead_day"] == TOMORROW for c in mine))
share = E.look_ahead_budget(100)
ok("together they stay inside the share of the cap", sum(c["stake"] for c in mine) <= share + 0.01)
ok("and inside the max_items", len(mine) <= E.LOOK_AHEAD["max_items"])
chk = E.fa_check(E.fa_state())
ok("they count in today's spend (the real daily cap)", chk["spent"] >= sum(c["stake"] for c in day_items() if c["state"] in E.PANEL_LIVE) - 0.01)
open_n = len([c for c in day_items() if c["state"] in E.PANEL_LIVE])
ok("they count in the open-bet number", chk["open"] >= open_n)

# ---- the cap: a tight cap leaves less room, never more than the share
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 12, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
extras_with([amk(i + 10) for i in range(4)])
E.full_auto_pass(now=time.time())
live = [c for c in day_items() if c["state"] in E.PANEL_LIVE]
ok("a small cap: everything together stays inside the cap", sum(c["stake"] for c in live) <= 12 + 0.01)
ok("a small cap: look-ahead alone is held to its share of it", sum(c["stake"] for c in live_ahead()) <= E.look_ahead_budget(12) + 0.01)

# ---- the master switch and Pause
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
extras_with([amk(i + 20) for i in range(3)])
E.fa_set(False)
E.full_auto_pass(now=time.time())
ok("full auto off: no look-ahead bet is added", not live_ahead())
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.TRADING_PAUSED = lambda: True
E.full_auto_pass(paused=True, now=time.time())
ok("Pause on: no look-ahead bet is added", not live_ahead())
E.TRADING_PAUSED = None

# ---- the kill switch: not offered, not added, an old one is skipped at the buying step
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
settings({KEY: True})
extras_with([amk(i + 30) for i in range(3)])
ok("switch off: the extras hold no look-ahead bet", not any(c.get("ahead") for c in (E.panel_get("extra") or {}).get("items", [])))
E.full_auto_pass(now=time.time())
ok("switch off: full auto adds none", not live_ahead())
settings(None)
extras_with([amk(i + 40) for i in range(3)])
E.full_auto_pass(now=time.time())
had = live_ahead()
ok("switch back on: they come", bool(had))
settings({KEY: True})
n_b = len(BOUGHT)
E.panel_exec()
ok("switch turned off while one waits: it is skipped, never bought", not [c for c in day_items() if c.get("ahead") and c["state"] in ("scheduled", "buying", "bought")]
   or len(BOUGHT) == n_b)
sk = [c for c in day_items() if c.get("ahead") and c["state"] == "skipped" and "turned off" in str(c.get("note"))]
ok("switch turned off while one waits: its note says why", sk or all(c["state"] != "scheduled" for c in had))
settings(None)

# ---- a real draft path: the paper copy still starts and carries no look-ahead bet
settings(None); reset_state()
E._panel_table(); E.store_x("delete from panel", ())
E.PANEL_POOL = {"nba": (time.time(), [mk(f"T{i}", f"KXNBAGAME-G{i}", .60 + i / 100, .50, now + 9000) for i in range(3)] + [amk(50)])}
E.panel_pass()
paper = E.panel_get("paper")
ok("the paper copy starts as before", paper and len(paper["items"]) >= 1)
ok("it carries no look-ahead bet, and neither does the draft", not any(c.get("ahead") for c in paper["items"]) and not any(c.get("ahead") for c in E.panel_get("real")["items"]))

# ---- 4 AM rollover: a look-ahead bet counts in its own new day
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
extras_with([amk(i + 60) for i in range(3)])
E.full_auto_pass(now=time.time())
held = live_ahead()
tomorrow_5am = E.dt.datetime.fromtimestamp(now, E.PACIFIC).replace(hour=5, minute=0, second=0) + E.dt.timedelta(days=1)
chk2 = E.fa_check(E.fa_state(), now=tomorrow_5am.timestamp())
need = sum(c["stake"] for c in held)
ok("after the 4 AM change: the new day's spend, open stake and open count include them", held and chk2["day"] == TOMORROW and chk2["spent"] >= need - 0.01
   and chk2["open_stake"] >= need - 0.01 and chk2["open"] >= len(held))

# ---- Smart Buy and the low-credit filter stay in the look-ahead path (they may only drop bets)
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
E.PANEL_POOL["nba"] = (time.time(), E.PANEL_POOL["nba"][1] + [amk(70 + i) for i in range(3)])
ok("setup: look-ahead bets are offered when Smart Buy lets them through", E.build_panel(budget=100.0, want_ahead=True).get("ahead"))
real_sb, real_lc = E.smart_buy_filter, E.low_credit_filter
E.smart_buy_filter = lambda picked, now: ([], [])
ok("Smart Buy dropping them leaves no look-ahead bet", not E.build_panel(budget=100.0, want_ahead=True).get("ahead"))
E.smart_buy_filter = real_sb
E.low_credit_filter = lambda picked, now: ([], [])
ok("the low-credit filter dropping them leaves none either", not E.build_panel(budget=100.0, want_ahead=True).get("ahead"))
E.low_credit_filter = real_lc

# ---- extras only carry look-ahead bets while full auto is on
settings(None); reset_state()
p = fresh(2)
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.full_auto_pass(now=time.time()); E.panel_exec()
E.fa_set(False)
extras_with([amk(i + 80) for i in range(3)])
ok("full auto off: the extras row holds no look-ahead bet", not any(c.get("ahead") for c in (E.panel_get("extra") or {}).get("items", [])))
E.fa_set(True, limits={"cap": 100, "max_open": 30, "day_loss": 100})
E.panel_pass()
ok("full auto on: the same pool puts them in the extras", any(c.get("ahead") for c in (E.panel_get("extra") or {}).get("items", [])))
