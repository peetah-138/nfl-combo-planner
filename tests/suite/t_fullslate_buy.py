# CHECK: group=engine
# The full-slate combo's BUY side (issue #210): one NFL combo with one leg per game of the week, bought through the same claim-before-buy
# path as every panel bet. Covers the plan (best side per game on the calibrated chance, skip rules, the leg cap and the honest
# "covers N of M games"), the EV gate on Kalshi's real quote (a price that is not worth paying is never bought), and every limit
# (kill switch, the Pi, Pause, daily cap, open-bet count, one per week, an unknown outcome never retried, a restart mid-purchase).
# Kalshi is fake: every call is recorded and nothing is sent.
import os, time, tempfile, json, math, threading, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
E.fetch_account = lambda **k: ([], 300.0, None)
E.ACCT_CACHE.update(at=time.time(), value=([], 300.0, None))
E.SINGLES.update(seen=True, read_at=time.time())
E.account_events = lambda *a, **k: set()
SENT = []
E.kalshi_send = lambda *a, **k: (SENT.append((a, k)) or {})
E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
E.can_trade = lambda: True
E._held_all = lambda: []
E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
NOW = time.time()
KICK = NOW + 4 * 3600

ok("the kill switch exists and is ON by default", E.DEFAULTS.get("fullslate") is True and E.CFG.get("fullslate") is True)
ok("the leg ceiling is a plain number and the minimum is smaller", 6 <= E.FS["min_legs"] < E.FS["max_legs"] <= 20)
ok("the plan is only trusted for a couple of minutes, and kickoffs need a margin", 0 < E.FS["pool_age"] <= 120 and E.FS["kick_margin"] >= 120)


def game(i, fair=0.60, bid=0.55, ask=0.58, src="book", kick=None):
    """One game's two sides: the favourite at `fair` and the other side at 1 - fair."""
    ev = f"KXNFLGAME-26DEC14G{i:02d}AAABBB"
    E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(kick or (KICK + i * 60)))
    mk = lambda side, f, b, a: {"event": ev, "ticker": f"{ev}-{side}", "game": f"G{i} {side}", "fair": f, "p": a, "bid": b, "src": src}
    return ev, [mk("AAA", fair, bid, ask), mk("BBB", round(1 - fair, 4), round(0.95 - bid, 2), round(1.02 - bid, 2))]


def slate(n=12, **kw):
    g = {}
    for i in range(n):
        e, s = game(i, fair=0.55 + i * 0.01, **kw)
        g[e] = s
    return g


# ---- A. the plan
p = E.fullslate_make(slate(12), now=NOW)
ok("A 12 clean games make one plan, all covered", p and p["covers"] == 12 and p["total"] == 12 and not p["capped"] and p["label"] == "covers 12 of 12 games")
ok("A one leg per game, the likelier side of each", p and len({l["event"] for l in p["legs"]}) == 12 and all(l["fair"] >= 0.5 for l in p["legs"]))
ok("A the plan's chance is the product of the legs' calibrated chances", p and abs(p["chance"] - math.prod(l["fair"] for l in p["legs"])) < 1e-12)
ok("A the whole-ticket chance is small (a long shot) and the multiplier is its inverse", p and p["chance"] < 0.02 and abs(p["fair_mult"] * p["chance"] - 1) < 1e-9)
ok("A legs are in kickoff order", p and [E._kick_ts(l) or 0 for l in p["legs"]] == sorted(E._kick_ts(l) or 0 for l in p["legs"]))
ok("A the week key is a Monday date", p and _dt.date.fromisoformat(p["week"]).weekday() == 0, p and p["week"])

g = slate(12)
evs = list(g)
g[evs[0]][0]["src"] = None                                   # a stale line (no sportsbook)
g[evs[1]][0]["p"] = None                                     # unpriced
g[evs[2]][1]["bid"] = None                                   # one-sided book
E.KICKOFF[evs[3]] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 3600))   # already started
g[evs[4]] = g[evs[4]][:1]                                    # only one side listed
p = E.fullslate_make(g, now=NOW, total=12)
why = dict(p["skipped"]) if p else {}
ok("A stale, unpriced, one-sided, started and half-listed games are each left out", p and p["covers"] == 7 and len(p["skipped"]) == 5, p and p["skipped"])
ok("A and the honest label says 7 of 12", p and p["label"] == "covers 7 of 12 games", p and p["label"])
ok("A each skip has a plain reason", set(why.values()) == {"no fresh price or sportsbook line", "one-sided book", "already started", "not a two-sided game"}, why)
ok("A too few clean games: no plan at all", E.fullslate_make(slate(5), now=NOW) is None)
ok("A nothing and junk: no plan, no error", E.fullslate_make({}, now=NOW) is None and E.fullslate_make(None, now=NOW) is None)

g = {}
for i in range(20):
    e, s = game(i, fair=0.52 + i * 0.02); g[e] = s
p = E.fullslate_make(g, now=NOW)
ok("A over the cap: exactly the cap, labelled 'covers 16 of 20 games'", p and p["covers"] == E.FS["max_legs"] and p["total"] == 20 and p["capped"] and p["label"] == "covers 16 of 20 games", p and p["label"])
kept = {l["event"] for l in p["legs"]}
cut = [e for e in g if e not in kept]
ok("A the games left out are the four least likely", len(cut) == 4 and max(max(s["fair"] for s in g[e]) for e in cut) <= min(l["fair"] for l in p["legs"]))
ok("A a smaller cap is honoured", E.fullslate_make(g, now=NOW, cap=8)["covers"] == 8)
fit = E.fs_fit(p, (kept, 10, 2))
ok("A Kalshi's own cap (10) trims to the best 10", fit and fit["covers"] == 10 and fit["label"] == "covers 10 of 20 games" and fit["capped"], fit and fit["label"])
ok("A a game Kalshi doesn't list together is dropped", E.fs_fit(p, (set(list(kept)[:8]), 99, 2))["covers"] == 8)
ok("A fewer than the minimum left after Kalshi's rules: no plan (fail closed)", E.fs_fit(p, (set(list(kept)[:3]), 99, 2)) is None)
ok("A unreadable rules: no plan (fail closed)", E.fs_fit(p, None) is None and E.fs_fit(p, "junk") is None)


# ---- B. the EV gate on the real quote
pl = E.fullslate_make(slate(10), now=NOW)
c = E.fs_item(pl, 2.0, NOW)
fair_pays = 2.0 / pl["chance"]                               # a quote at 100% of fair value
ok("B a quote at 99% of fair is refused with a plain reason", "worth buying" in (E.fs_quote_gate(c, {"pays": fair_pays * 0.99}) or ""))
ok("B a quote at exactly fair (no edge) is refused", E.fs_quote_gate(c, {"pays": fair_pays}) is not None)
ok("B a quote 0.5% over fair (under the minimum edge) is refused", E.fs_quote_gate(c, {"pays": fair_pays * 1.005}) is not None)
ok("B a quote 3% over fair is allowed", E.fs_quote_gate(c, {"pays": fair_pays * 1.03}) is None)
ok("B junk quotes are refused, never raised", all(E.fs_quote_gate(c, q) for q in ({}, {"pays": None}, {"pays": "x"}, {"pays": float("nan")}, {"pays": -5}, {"pays": 0})))
ok("B a zero stake is refused", E.fs_quote_gate(dict(c, stake=0), {"pays": 1e6}))
ok("B no dollar sign in the refusal", "$" not in (E.fs_quote_gate(c, {"pays": fair_pays * 0.9}) or ""))
ok("B the item is a combo with its own origin and a stable id", c["kind"] == "combo" and c["id"] == f"fullslate:nfl:{pl['week']}" and c.get("fullslate") is True and c["origin"] == "fullslate")


# ---- C. the pass: limits, one per week, never retried
BUYS = []
OUTCOME = {"v": (True, "bought", {"market": "KXMVE-FS1", "pct": 1.04, "pays": 400.0})}
def fake_buy(c):
    BUYS.append(c)
    return OUTCOME["v"]
E._buy_panel_bet = fake_buy


def reset():
    for t in ("panel", "fullslate_claim", "fullslate_rec", "fullslate_exit"):
        E.store_x(f"drop table if exists {t}", ())
    E.STORE["panel_ok"] = False; E.STORE["fs_ok"] = False
    E._panel_table()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.TRADING_PAUSED = None
    E.CFG["fullslate"] = True
    E.can_trade = lambda: True
    E.fa_set(True, limits={"cap": 30, "max_open": 10, "day_loss": 100}, override=True)
    SENT.clear(); BUYS.clear()
    OUTCOME["v"] = (True, "bought", {"market": "KXMVE-FS1", "pct": 1.04, "pays": 400.0})
    E._buy_panel_bet = fake_buy
    E.FS_POOL.clear()
    E.FS_POOL["nfl"] = (time.time(), E.fullslate_make(slate(12), now=NOW))
    E.combo_rules = lambda evs: (set(evs), 99, 2)


def later(secs):
    """The same plan, 'secs' from now (the pool is refreshed each minute by the panel, so it is never stale in real life)."""
    E.FS_POOL["nfl"] = (time.time() + secs, E.FS_POOL["nfl"][1])
    return time.time() + secs


def rows(sql, *a):
    return E.store_rows(sql, a)


def fs_items():
    return [i for r in rows("select body from panel where mode='real#fs'") for i in json.loads(r["body"])["items"]]


def states():
    return [r["state"] for r in rows("select state from fullslate_claim")]


reset()
msg = E.fullslate_pass(now=time.time())
ok("C a clean slate buys exactly once, through the buy path", len(BUYS) == 1 and msg and "Full-slate combo bought" in msg and "$" not in msg, msg)
b = BUYS[0] if BUYS else {}
ok("C the bet is the plan: a full-slate combo of 12 legs", b.get("fullslate") and len(b.get("legs", [])) == 12)
base = E.sizing_base()[0]
ok("C its stake is the panel's own smallest bet (the smallest share of all), never more", b.get("stake") == E.PANEL_OWN_MIN, (b.get("stake"), E.PANEL_OWN_MIN))
ok("C it is booked in its own panel row (real#fs), state bought", [i["state"] for i in fs_items()] == ["bought"])
ok("C the claim row says bought, one per week and league", states() == ["bought"])
ok("C full auto's own book holds its stake (so FaShareGuard sees it)", any(k.endswith("|" + b.get("id", "?")) for k in E.fa_state().get("bets", {})))
ok("C plan and bought shadow rows are both written", {r["kind"] for r in rows("select kind from fullslate_rec")} >= {"plan", "bought"})
n = len(BUYS)
for k in range(3):
    E.fullslate_pass(now=later(1000 * (k + 1)))
ok("C one per week: running it again buys nothing more", len(BUYS) == n)
ok("C the Settings line says covers 12 of 12, still alive, no dollars", "covers 12 of 12 games" in E.fullslate_view()["text"] and "$" not in E.fullslate_view()["text"], E.fullslate_view())

reset(); E.CFG["fullslate"] = False
ok("D switch off: nothing bought, nothing recorded", E.fullslate_pass(now=time.time()) is None and not BUYS and not fs_items() and not rows("select * from fullslate_claim") and E.fs_tickers() == set())
ok("D switch off: the Settings line is hidden", E.fullslate_view() == {"on": False, "text": ""})
reset(); E.can_trade = lambda: False
ok("E a computer that cannot trade (the Pi) buys nothing", E.fullslate_pass(now=time.time()) is None and not BUYS)
E.can_trade = lambda: True
ok("E may_trade False buys nothing", E.fullslate_pass(may_trade=False, now=time.time()) is None and not BUYS)
ok("E Pause buys nothing", E.fullslate_pass(paused=True, now=time.time()) is None and not BUYS)
E.fa_set(False)
ok("E full auto off: nothing bought", E.fullslate_pass(now=time.time()) is None and not BUYS)
reset(); E.FS_POOL["nfl"] = (time.time() - 5000, E.FS_POOL["nfl"][1])
ok("E a stale plan (older than the pool age) buys nothing", E.fullslate_pass(now=time.time()) is None and not BUYS)
reset(); E.FS_POOL["nfl"] = (time.time(), None)
ok("E no plan: nothing", E.fullslate_pass(now=time.time()) is None and not BUYS)
reset(); E.combo_rules = lambda evs: None
ok("E Kalshi's rules unreadable: nothing bought (fail closed)", E.fullslate_pass(now=time.time()) is None and not BUYS)
reset(); E.combo_rules = lambda evs: (set(), 99, 2)
ok("E Kalshi lists none of the games together: nothing bought", E.fullslate_pass(now=time.time()) is None and not BUYS)

# the daily cap and the open-bet limit
ok("F the lowest cap Pete can set is exactly the stake: the smallest share fits", E.FA_LIMITS["cap"][0] >= E.PANEL_OWN_MIN)
day = E._panel_day(time.time())
reset(); E.fa_set(True, limits={"cap": 30, "max_open": 1, "day_loss": 100})
E.panel_tx(day, "real", lambda cur, s: ({"at": time.time(), "items": [{"id": "x1", "state": "bought", "stake": 3.0, "legs": [], "kind": "single"}], "budget": 100.0}, "approved"))
ok("F the open-bet limit counts it: one slot, already used, nothing bought", E.fullslate_pass(now=time.time()) is None and not BUYS)
reset()
E.panel_tx(day, "real", lambda cur, s: ({"at": time.time(), "items": [{"id": "x1", "state": "bought", "stake": 29.5, "legs": [], "kind": "single"}], "budget": 100.0}, "approved"))
ok("F other bets already used the day's cap: nothing bought", E.fullslate_pass(now=time.time()) is None and not BUYS)

# outcomes: not bought is retried later (bounded); an unknown outcome never
reset(); OUTCOME["v"] = (False, "Kalshi's price moved", {})
E.fullslate_pass(now=time.time())
ok("G a refused purchase is recorded as skipped, the claim idle with a wait", len(BUYS) == 1 and states() == ["idle"] and [i["state"] for i in fs_items()] == ["skipped"], states())
E.fullslate_pass(now=later(60))
ok("G it waits before trying again (no hammering)", len(BUYS) == 1)
OUTCOME["v"] = (True, "bought", {"market": "KXMVE-FS2", "pct": 1.05, "pays": 300.0})
E.fullslate_pass(now=later(E.FS["retry"] + 10))
ok("G after the wait it tries again and buys", len(BUYS) == 2 and states() == ["bought"])
reset(); OUTCOME["v"] = (None, "Kalshi didn't answer", {})
m = E.fullslate_pass(now=time.time())
ok("H an unknown outcome is marked check and told, with no dollars", states() == ["check"] and m and "check Kalshi" in m and "$" not in m, m)
for k in range(4):
    E.fullslate_pass(now=later(100000 * (k + 1)))
ok("H an unknown outcome is NEVER retried", len(BUYS) == 1)
reset()
def boom(c):
    BUYS.append(c); raise RuntimeError("socket died")
E._buy_panel_bet = boom
E.fullslate_pass(now=time.time())
ok("H an exception BEFORE any market was saved: nothing could have been sent, so the claim is not stuck as check", states() == ["idle"], states())
reset()
def boom2(c):
    BUYS.append(c)
    E.store_x("update fullslate_claim set market='KXMVE-FSX'")
    raise RuntimeError("socket died after the market was saved")
E._buy_panel_bet = boom2
E.fullslate_pass(now=time.time())
ok("H an exception AFTER the market was saved is an unknown outcome: check, never retried", states() == ["check"])
n0 = len(BUYS)
E.fullslate_pass(now=later(5000))
ok("H ...even much later", len(BUYS) == n0)

# a restart mid-purchase
reset()
wk = E.FS_POOL["nfl"][1]["week"]
E._fs_tables(); E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", (wk, "nfl", "buying", f"fullslate:nfl:{wk}", 1, 0, time.time() - 1000, None, 12, 12))
m = E.fullslate_pass(now=time.time())
ok("I a claim left 'buying' by a stopped Mac becomes check and is not bought again", states() == ["check"] and not BUYS and m and "Check Kalshi" in m, m)
reset()
E._fs_tables(); E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", (wk, "nfl", "buying", f"fullslate:nfl:{wk}", 1, 0, time.time() - 10, None, 12, 12))
ok("I a fresh 'buying' claim (another pass running) is left alone", E.fullslate_pass(now=time.time()) is None and not BUYS)

# two passes at the same moment: one purchase
reset()
ths = [threading.Thread(target=lambda: E.fullslate_pass(now=time.time())) for _ in range(6)]
[t.start() for t in ths]; [t.join() for t in ths]
ok("J six passes at the same moment buy once", len(BUYS) == 1, len(BUYS))

# wiring, read from the engine's own text
src = open("wahome/engine.py", encoding="utf-8").read()
ok("K the buy path routes full-slate bets to the EV gate on the real quote", 'fs_quote_gate(c, q) if c.get("fullslate") else chooser_dd_quote_gate(c, q) if c.get("doubledown") else _sb_quote_under_fair' in src)
ok("K the Pi can never reach the buy: needs can_trade and the watcher's may_trade", "if not fs_on() or not may_trade or not can_trade():" in src)
ok("K a plan is only published when the switch is on", "if fs_on() else None)" in src)

# ---- L. the money-review fixes
# a Monday-night slate: the claim key comes from the games' own kickoffs, and a game in the NEXT week is never mixed in
mon = (_dt.datetime.now(E.PACIFIC) + _dt.timedelta(days=(0 - _dt.datetime.now(E.PACIFIC).weekday()) % 7 + 7)).replace(hour=17, minute=0, second=0, microsecond=0)
g = {}
for i in range(10):
    e, s = game(i, fair=0.56 + i * 0.01, kick=(mon - _dt.timedelta(hours=40 - i)).timestamp())
    g[e] = s
e, s = game(10, fair=0.7, kick=(mon + _dt.timedelta(days=3)).timestamp()); g[e] = s          # next Thursday
e, s = game(11, fair=0.6, kick=mon.timestamp()); g[e] = s                                      # Monday night itself
pm = E.fullslate_make(g, now=(mon - _dt.timedelta(days=5)).timestamp())
ok("L Monday cross-week: the key is the Monday the earliest game ends in, and next week's game is dropped",
   pm and pm["week"] == mon.date().isoformat() and pm["covers"] == 11 and any("another week" in w for _, w in pm["skipped"]), pm and (pm["week"], pm["covers"], pm["skipped"]))
ok("L the Monday-night game itself is in this week's slate", pm and any(abs(_k - mon.timestamp()) < 1 for _k in (E._kick_ts(l) for l in pm["legs"])))
ok("L a Monday-night game gets the same key whether the clock reads Monday or the week before",
   pm and E.fullslate_make(g, now=mon.timestamp() - 3600)["week"] == pm["week"])

# a one-sided book (no bid, or an ask of 100c) is not priced
g1 = slate(12); ev1 = list(g1)
g1[ev1[0]][0]["bid"] = 0
g1[ev1[1]][1]["p"] = 1.0
p1 = E.fullslate_make(g1, now=NOW, total=12)
ok("L a side with bid 0 or ask 100c: that game is left out as one-sided", p1 and p1["covers"] == 10 and [w for _, w in p1["skipped"]].count("one-sided book") == 2, p1 and p1["skipped"])

# the kickoff check: right before the claim, and an unknown kickoff is a refusal
reset(); pp = E.FS_POOL["nfl"][1]
ok("L fs_kick_why: all games ahead and known: no reason", E.fs_kick_why(pp["legs"], NOW) is None)
E.KICKOFF[pp["legs"][0]["event"]] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + 30))
ok("L a game about to start (inside the margin): refused", E.fs_kick_why(pp["legs"], NOW) is not None)
E.fullslate_pass(now=time.time())
ok("L the pass buys nothing when a game is about to start, and records why", not BUYS and any(r["kind"] == "skipped" for r in rows("select kind from fullslate_rec")))
E.KICKOFF.pop(pp["legs"][0]["event"], None)
ok("L an unknown kickoff time is a refusal (fail closed)", E.fs_kick_why(pp["legs"], NOW) is not None and E.fs_kick_why([], NOW) is not None)
reset()
ok("L the stake is the panel's own smallest bet", E.fullslate_pass(now=time.time()) and BUYS and BUYS[0]["stake"] == E.PANEL_OWN_MIN)

# identity written BEFORE the order: no market, no order
reset(); wk = E.FS_POOL["nfl"][1]["week"]; E._fs_tables()
E.store_x("insert into fullslate_claim values(?,?,?,?,?,?,?,?,?,?)", (wk, "nfl", "buying", f"fullslate:nfl:{wk}", 1, 0, time.time(), None, 12, 12))
cid = {"id": f"fullslate:nfl:{wk}"}
ok("L no market from Kalshi: refused, nothing written", E.fs_record_identity(cid, None) is not None)
ok("L a market is written to the claim row before the order", E.fs_record_identity(cid, "KXMVE-ZZ") is None and rows("select market from fullslate_claim")[0]["market"] == "KXMVE-ZZ")
ok("L ...and the ticket is then recognised as the full slate's", "KXMVE-ZZ" in E.fs_tickers())
ok("L a junk id is refused, never raised", E.fs_record_identity({"id": "junk"}, "KXMVE-Q") is not None)

# source order: kickoff + identity before accept_offer; the shares are only touched after the claim held
src = open("wahome/engine.py", encoding="utf-8").read()
a_ = src.index("why = fs_kick_why(c[\"legs\"]) or fs_record_identity(c, market)")
ok("L the kickoff check and the identity write sit before accept_offer", a_ < src.index("r = accept_offer(1, skip_cap=True)", a_) and src.index("r = accept_offer(1, skip_cap=True)", a_) - a_ < 1500)
b_ = src.index('panel_tx(day, "real#fs", claim)')
ok("L full auto's share book is updated only after the claim held", b_ < src.index("_fa_update(lambda x: x[\"bets\"].update", b_) and "if not claimed:\n        return None\n    _fa_update" in src)
ok("L the panel refresh helper exists and answers yes/no", E.fs_refresh_due() in (True, False))

# the edge the real quote must show grows with the number of games (model error is about 1% a leg)
ok("L the needed edge is the base edge at the fewest legs and grows per extra leg, capped",
   E.fs_edge_needed(E.FS["min_legs"]) == E.FS["min_edge"] and E.fs_edge_needed(14) > E.fs_edge_needed(8) > E.FS["min_edge"] and E.fs_edge_needed(500) == E.FS["edge_max"])
_pl = E.fullslate_make(slate(14), now=NOW); _c = E.fs_item(_pl, 2.0, NOW); _fp = 2.0 / _pl["chance"]
_need = E.fs_edge_needed(14)
ok("L at 14 games a quote only 1.5% over fair is refused, one over the scaled edge is allowed",
   E.fs_quote_gate(_c, {"pays": _fp * 1.015}) is not None and E.fs_quote_gate(_c, {"pays": _fp * (1 + _need + 0.002)}) is None)
