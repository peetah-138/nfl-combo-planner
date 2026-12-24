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
E.CFG["overlap_guard"] = False   # not about the overlap guard (#374), which has its own test, t_panel_overlap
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

# ---- (#1204) the slate feed's feed-off comparison takes the SAME look-ahead share trim as the real pass
ENG_SRC = open("wahome/engine.py", encoding="utf-8").read()


def _src(name):
    i = ENG_SRC.index("\ndef %s(" % name) + 1
    return ENG_SRC[i:ENG_SRC.index("\n\n\n", i)] + "\n"


def _mutant(name, old, new):
    src = _src(name)
    if src.count(old) != 1:
        return None
    real = getattr(E, name)
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def _offpass(fn=None):
    items = [{"id": f"a{i}", "stake": 5.0, "ahead": True, "legs": [{"ticker": f"A{i}"}]} for i in range(3)] + [{"id": "n0", "stake": 5.0, "legs": [{"ticker": "N0"}]}]
    return (fn or E.slate_feed_off_pass)(None, items, {"free": 100.0, "room": 100.0}, {"level": 0}, 1.0, 100.0, 100.0, 0.0, 10, 6.0)


o = _offpass()
ok("feed-off comparison: look-ahead bets stay inside their share (6 left: one 5 bet, the next two would be 1 so are left out)",
   [i for i in o["ids"] if i.startswith("a")] == ["a0"] and "n0" in o["ids"])
ok("feed-off comparison: a bet that is not look-ahead is never trimmed", o["own"].get("n0") is None)
ok("look_ahead_fit: not a look-ahead bet comes back untouched; no room left means zero",
   E.look_ahead_fit({"id": "x"}, 5.0, None, 0.0, 0.0) == (5.0, None) and E.look_ahead_fit({"id": "x", "ahead": True}, 5.0, None, 3.0, 2.0)[0] == 0.0
   and E.look_ahead_fit({"id": "x", "ahead": True}, 5.0, None, 9.0, 2.0)[0] == 5.0)
m = _mutant("slate_feed_off_pass", "        s, wg = look_ahead_fit(c, s, guard, a_left, a_taken, wg)", "        pass")
ok("mutant (feed-off pass without the look-ahead trim) is caught", m is not None and len([i for i in _offpass(m)["ids"] if i.startswith("a")]) > 1)
m = _mutant("slate_feed_off_pass", "        if c.get(\"ahead\"):\n            a_taken += s", "        if False:\n            a_taken += s")
ok("mutant (look-ahead taken never counted in the feed-off pass) is caught", m is not None and len([i for i in _offpass(m)["ids"] if i.startswith("a")]) > 1)
m = _mutant("look_ahead_fit", "    s_a = min(s, max(0.0, a_left - a_taken))", "    s_a = s")
ok("mutant (trim helper never trims) is caught", m is not None and (lambda f: f({"id": "x", "ahead": True}, 5.0, None, 3.0, 2.0)[0] > 0)(m))
ok("the real pass takes the trim from the one shared helper too", "look_ahead_fit(c, s, guard, a_left, a_taken, why_g)" in _src("_full_auto_pass") and "look_ahead_fit(c, s, guard, a_left, a_taken, wg)" in _src("slate_feed_off_pass"))

# ---- (#1204) the 4 AM change: a look-ahead bet left in the old day's row is closed out (state only)
E._panel_table(); E.store_x("delete from panel", ())
OLD = E._panel_day(now)
rows = [{"id": "s1", "ahead": True, "state": "scheduled", "stake": 5.0, "legs": [{"ticker": "S1"}]},
        {"id": "b1", "ahead": True, "state": "buying", "buy_started": now - 900, "stake": 5.0, "legs": [{"ticker": "B1"}]},
        {"id": "b2", "ahead": True, "state": "buying", "buy_started": now + 86400 - 5, "stake": 5.0, "legs": [{"ticker": "B2"}]},
        {"id": "s2", "state": "scheduled", "stake": 5.0, "legs": [{"ticker": "S2"}]},
        {"id": "d1", "ahead": True, "state": "bought", "stake": 5.0, "legs": [{"ticker": "D1"}]}]
E.panel_tx(OLD, "real", lambda cur, st: ({"at": now, "items": [dict(r) for r in rows]}, "approved"))
SENT.clear(); BOUGHT.clear()
same = E.panel_close_stale_ahead(now)
ok("close-out: the same day touches nothing", same == (0, []) and {c["id"]: c["state"] for c in E.panel_get("real", OLD)["items"]}["s1"] == "scheduled")
n_ch, chk = E.panel_close_stale_ahead(now + 86400)
st_ = {c["id"]: c["state"] for c in E.panel_get("real", OLD)["items"]}
ok("close-out: a waiting look-ahead bet of the day that is over becomes skipped", st_["s1"] == "skipped")
ok("close-out: a look-ahead bet stuck buying for over 300 s becomes check (never skipped, never retried); a fresh one is left", st_["b1"] == "check" and st_["b2"] == "buying" and len(chk) == 1)
ok("close-out: non-look-ahead and bought bets are untouched", st_["s2"] == "scheduled" and st_["d1"] == "bought")
ok("close-out: no order, no buy", not SENT and not BOUGHT)
ok("close-out: running it again changes nothing", E.panel_close_stale_ahead(now + 86400)[0] == 0)
ok("close-out: a skipped one no longer counts as open stake in its own day", "skipped" not in E.PANEL_LIVE)
m = _mutant("panel_close_stale_ahead", '                if c.get("state") == "scheduled":', '                if False:')
E.panel_tx(OLD, "real", lambda cur, st: ({"at": now, "items": [dict(r) for r in rows]}, "approved"))
real_c = E.panel_close_stale_ahead; E.panel_close_stale_ahead = m
E.panel_close_stale_ahead(now + 86400)
ok("mutant (the close-out leaves a waiting bet) is caught", m is not None and {c["id"]: c["state"] for c in E.panel_get("real", OLD)["items"]}["s1"] == "scheduled")
E.panel_close_stale_ahead = real_c
ok("panel_exec runs the close-out", "panel_close_stale_ahead(now)" in _src("panel_exec"))

# ---- follow-up test gaps (#1248): share guard re-asked after a trim, close-out leaves non-approved rows, the feed never touches look-ahead bets
from collections import defaultdict


def _guard():
    g = E.FaShareGuard.__new__(E.FaShareGuard)         # a real guard, state set by hand: nba held to 10% of a 100 cap, 6 already spent there
    g.sh, g.ex, g.pb, g.bud, g.total, g.cap, g.spent = {"nba": 0.10}, set(), None, None, 6.0, 100.0, defaultdict(float)
    g.spent["share:nba"] = 6.0
    return g


_c = {"id": "x", "ahead": True, "kind": "single", "legs": [{"ticker": "KXNBAGAME-26DEC01LALBOS-LAL"}]}
_g = _guard()
ok("setup: the guard refuses the full 5 (6+5 is past 10) and allows the trimmed 2 (6+2)", _g.why(_c, 5.0) == "share" and _g.why(_c, 2.0) is None)
_s, _w = E.look_ahead_fit(_c, 5.0, _g, 2.0, 0.0, _g.why(_c, 5.0))
ok("look_ahead_fit asks the share guard AGAIN at the trimmed size (trimmed to 2, now allowed)", _s == 2.0 and _w is None)
_s, _w = E.look_ahead_fit(_c, 5.0, _g, 9.0, 0.0, "share")
ok("look_ahead_fit with room left and no trim leaves the guard's answer as it was", _s == 5.0 and _w == "share")
m = _mutant("look_ahead_fit", "        why_g = guard.why(c, s) if guard else None", "        pass")
ok("mutant (share guard not re-asked after a trim) is caught", m is not None and m(_c, 5.0, _g, 2.0, 0.0, "share")[1] == "share")

# the close-out leaves a row that is not approved (a draft) alone
E._panel_table(); E.store_x("delete from panel", ())
E.panel_tx(OLD, "real", lambda cur, st: ({"at": now, "items": [{"id": "dr1", "ahead": True, "state": "scheduled", "stake": 5.0, "legs": [{"ticker": "D1"}]}]}, "draft"))
E.panel_close_stale_ahead(now + 86400)
ok("close-out: a previous-day row that is not approved is never touched", E.panel_get("real", OLD)["items"][0]["state"] == "scheduled")
for _tag, _pairs in (("the SQL status filter and the row guard", (("and status='approved'", ""), ("if not cur or st != \"approved\":", "if not cur:"))),):
    _src_ = _src("panel_close_stale_ahead")
    if all(_src_.count(o_) == 1 for o_, _ in _pairs):
        for o_, n_ in _pairs:
            _src_ = _src_.replace(o_, n_)
        _real_f = E.panel_close_stale_ahead
        exec(_src_, E.__dict__); _mut = E.panel_close_stale_ahead; E.panel_close_stale_ahead = _real_f
        E.panel_tx(OLD, "real", lambda cur, st: ({"at": now, "items": [{"id": "dr1", "ahead": True, "state": "scheduled", "stake": 5.0, "legs": [{"ticker": "D1"}]}]}, "draft"))
        _mut(now + 86400)
        ok(f"mutant ({_tag} removed) is caught", E.panel_get("real", OLD)["items"][0]["state"] == "skipped")
    else:
        ok(f"mutant ({_tag}) built", False)

# the slate feed never reorders or resizes a look-ahead bet
_tk = lambda n: f"KXNBAGAME-26DEC01LALBOS-T{n}"
_items = [{"id": f"f{i}", "stake": 6.0, "kind": "single", "ahead": (i == 1), "legs": [{"ticker": _tk(i)}]} for i in range(3)]
_rows = {(E.bet_key([_tk(i)]), frozenset([_tk(i)])): {"rank": 3 - i, "league": "nba", "share_pct": 10.0 + i} for i in range(3)}
_orig = (E.slate_feed_refusal, E._slate_feed_picked, E.salloc_gate, E.salloc_share, E.salloc_in_share)
E.slate_feed_refusal = lambda *a, **k: None
E._slate_feed_picked = lambda now_: _rows
E.salloc_gate = lambda lg, now_: {"verdict": "QUALIFIES"}
E.salloc_share = lambda lg, now_: 1.0
E.salloc_in_share = lambda lg, tks, sh: True
try:
    _out, _feed = E.slate_feed_apply({}, {}, _items, {"at": now}, False, True, now, log=lambda *a, **k: None)
    ok("slate feed: a look-ahead bet is never in the feed (no resize) and keeps its place", "f1" not in _feed and set(_feed) == {"f0", "f2"} and _out[1] is _items[1])
    _src_ = _src("slate_feed_apply")
    _old = '            if c.get("ahead"):\n                continue'
    if _src_.count(_old) == 1:
        _real_f = E.slate_feed_apply
        exec(_src_.replace(_old, '            if False:\n                continue'), E.__dict__); _mut = E.slate_feed_apply; E.slate_feed_apply = _real_f
        _o2, _f2 = _mut({}, {}, _items, {"at": now}, False, True, now, log=lambda *a, **k: None)
        ok("mutant (the feed also takes look-ahead bets) is caught", "f1" in _f2)
    else:
        ok("feed mutant built", False)
finally:
    E.slate_feed_refusal, E._slate_feed_picked, E.salloc_gate, E.salloc_share, E.salloc_in_share = _orig
