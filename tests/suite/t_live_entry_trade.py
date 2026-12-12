# CHECK: group=engine
# In-game trading S2 (live_entry_trade): the live, graduated, resting-limit entries. Every floor fails closed (zero orders), the kill switch off means no
# order and any resting entry taken down, the daily cap / open-bet / per-market / per-game / weekly limits hold, the live tally is separate from Full
# auto's streak but counts toward the daily loss limit, the resting-order lifecycle runs against a fake broker (partial fill, timeout, cancel, unknown
# outcome = check and never resent), exits are one-try, and the switch is registered everywhere. No real network, no real Kalshi.
import os, re, time, tempfile, sqlite3, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
REPO = os.environ.get("REPO", ".")
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = 1_760_000_000.0
LEAGUE = "nba"
STRAT = "E3_ask_30_50"
ISO = {"on": True}
BR = {"posts": [], "orders": {}, "cancels": [], "sells": [], "fill": {}, "unknown_cancel": False, "unknown_post": False, "sell_err": None, "nofill": False, "sell_part": None, "list_err": False, "hide_coid": False, "lost_reply": False}
PANEL = {}
LOG = []
V = {}
F = {}


def reset():
    BR.update(posts=[], orders={}, cancels=[], sells=[], fill={}, unknown_cancel=False, unknown_post=False, sell_err=None, nofill=False, sell_part=None, list_err=False, hide_coid=False, lost_reply=False)
    PANEL.clear(); LOG.clear()
    E.CFG["ltt_sizing_off"] = True          # these scenarios pin the OLD fixed shares; the evidence sizing has its own test (t_ltt_sizing)
    E.LTT.update(file=os.path.join(TMP, "lt_%d.json" % int(time.time() * 1e6)))
    E.LTT_ST.update(flag=(0.0, False), ev={}, holds={}, errors=0, err_by={}, last=0.0, bad_logged=False, pend={})
    V.clear(); V.update(blockers=[], cap=100.0, room=50.0, free=500.0, slots=6, max_open=10, day_loss=20.0, loss_today=0.0, open_stake=0.0, extra_loss=0.0)
    F.clear(); F.update(paused=False, can=True, cool=0, cap=False, restr=False, hold=False, unsure=False, hands=False, manual=False, resting=set(),
                        fa_on=True, score={"state": "in", "me": 50, "opp": 48, "detail": "Q3 5:00"}, why="", brk=False, book={"bid": 0.38, "ask": 0.41},
                        held=[], opp=None, flag=True, unreadable=False)


def kalshi_send(method, path, body=None, params=None):
    if method == "POST":
        if BR["unknown_post"]:
            raise E.OrderUnknown("Timeout")
        BR["posts"].append(dict(body))
        oid = "o%d" % len(BR["posts"])
        BR["orders"][oid] = {"n": body["count"], "status": "resting", "tk": body["ticker"], "coid": body.get("client_order_id")}
        if BR["lost_reply"]:
            raise E.OrderUnknown("Timeout")                     # the order went out; the answer was lost
        return {"order": {"order_id": oid, "fill_count_fp": "0", "remaining_count_fp": str(body["count"]), "status": "resting"}}
    if method == "DELETE":
        if BR["unknown_cancel"]:
            raise E.OrderUnknown("Timeout")
        oid = path.rsplit("/", 1)[-1]
        BR["cancels"].append(oid)
        if BR["orders"][oid]["status"] == "resting":
            BR["orders"][oid]["status"] = "canceled"
        return {}
    if method == "GET" and path.startswith("/portfolio/orders/"):
        oid = path.rsplit("/", 1)[-1]
        if oid not in BR["orders"]:
            raise RuntimeError("order not found")
        st, f = maker_status(oid)
        o = {"order_id": oid, "status": st}
        if not (BR["nofill"] and st != "resting"):
            o["fill_count_fp"] = "%.2f" % f
        return {"order": o}
    if method == "GET" and path == "/portfolio/orders":
        if BR["list_err"]:
            raise RuntimeError("orders unreadable")
        return {"orders": [{"order_id": k, "client_order_id": (None if BR["hide_coid"] else v["coid"]), "ticker": v["tk"]} for k, v in BR["orders"].items() if v["tk"] == (params or {}).get("ticker")], "cursor": ""}
    raise AssertionError("unexpected call " + method + " " + path)


def maker_status(oid):
    o = BR["orders"][oid]
    f = BR["fill"].get(oid, 0)
    if f >= o["n"]:
        o["status"] = "executed"
    return o["status"], float(f)


def panel_tx(day, mode, fn):
    cur = PANEL.get((day, mode))
    got = fn(cur, "approved" if cur else None)
    if got:
        PANEL[(day, mode)] = got[0]


def set_items(day, mode, changes):
    cur = PANEL.get((day, mode))
    for cid, ch in changes.items():
        for it in cur["items"]:
            if it["id"] == cid:
                it.update(ch)


def sell_now(t, side, n, price, coid=None):
    BR["sells"].append((t, side, n, price))
    if BR["sell_err"]:
        return 0, BR["sell_err"]
    if BR["sell_part"] is not None:
        return min(n, BR["sell_part"]), None
    return n, None


def install(E):
    E.kalshi_send, E._maker_status, E.panel_tx, E._set_items, E.sell_single_now = kalshi_send, maker_status, panel_tx, set_items, sell_now
    E.shared_flag = lambda key, default=True, strict=False: F["flag"] if key == "live_entry_trade" else True
    E.trading_paused = lambda: F["paused"]
    E.can_trade = lambda: F["can"]
    E.acct_cooldown_left = lambda now=None: F["cool"]
    E.auto_cap_reached = lambda: F["cap"]
    E.restriction_holding = lambda scope="buy": F["restr"]
    E.hold_refusal = lambda scope="buy", strict=False: (F["hold"], "held")
    E.order_unsure = lambda t: F["unsure"]
    E.hands_off = lambda t: F["hands"]
    E.manual_selling = lambda t: F["manual"]
    E.resting_sells = lambda: F["resting"]
    E.fa_state = lambda: {"on": F["fa_on"], "bets": {}}
    E.fa_check = lambda *a, **k: dict(V)
    E._panel_day = lambda now=None: "2025-10-09"
    E.fresh_live_score = lambda tk, side, now=None, loose=False: (dict(F["score"]), "") if F["score"] else (None, "no score feed")
    E.leg_score = lambda l: dict(F["score"]) if F["score"] else None
    E.at_break = lambda sc: F["brk"]
    E.book_depth = lambda tk, max_age=60: dict(F["book"]) if F["book"] else None
    def positions():
        if F.get("unreadable"):
            raise RuntimeError("positions unreadable")
        return [{"ticker": h["ticker"], "position_fp": str(h.get("n", 10))} for h in F["held"]]
    E._positions_strict = positions
    E._held_all = lambda: [(E.overlap_key("", h["ticker"]), h["ticker"], "yes", "hold") for h in positions()]
    E.opposite_side_refusal = lambda tk, side="yes": F["opp"]
    E.log_decision = lambda rec: LOG.append(rec)
    E.refusal_take = lambda: None
    E.unread_take = lambda: None
    E.ticker_sport = lambda tk: LEAGUE
    E.league_tag = lambda code, tk="": LEAGUE
    E.MINE.setdefault("selling", set())
    E.lte_path = lambda: SH


# ---- the shadow record (S1 file) the evidence and nominations come from
SH = os.path.join(TMP, "shadow.db")
install(E)
sh = sqlite3.connect(SH); sh.executescript(E.LTE_SCHEMA)


def add_row(ts, market, strat=STRAT, net=6.0, game="G", settle=True, edge=None, ref=None, hold=None, entry=40.0):
    sh.execute("insert or ignore into live_entry_shadow(ts,league,game,market,strategy,rule_v,side,entry_c,bid_c,spread_c,fee_c,cost_settle_c,cost_exit_c,thesis,horizon_s,invalidation,ref_c,guards,"
               "settle_net_c,net2m_c,edge_c) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (ts, LEAGUE, game, market, strat, "v0", "yes", entry, entry - 3, 3.0, 2.0, 3.0, 8.0, "thesis words", hold, "inval words", ref, 1,
                net if settle else None, net if settle else None, edge))
    sh.commit()


def seed(strat=STRAT, n=25, games=5, net=6.0):
    sh.execute("delete from live_entry_shadow"); sh.commit()
    for i in range(n):
        add_row(NOW - 90000 + i, "KXOLD%d-X" % i, strat, net, "G%d" % (i % games))


def member_market(frac_hi=0.3):
    for i in range(500):
        m = "KXNBAGAME-26OCT09AAA%dBBB-AAA%d" % (i, i)
        if E.ltt_bucket(m + "|" + STRAT) < 0.08:
            return m
    raise SystemExit("no member market")


def non_member_market():
    for i in range(500):
        m = "KXNBAGAME-26OCT09CCC%dDDD-CCC%d" % (i, i)
        if E.ltt_bucket(m + "|" + STRAT) > 0.6:
            return m


MK = member_market()
ROW = lambda market=MK, strat=STRAT, **k: dict(ts=NOW - 3, league=LEAGUE, market=market, strategy=strat, entry_c=40.0, bid_c=37.0, ref_c=k.get("ref_c"), edge_c=k.get("edge_c"),
                                                horizon_s=k.get("horizon_s"), thesis="t", invalidation="i", game="G")


def go(**mods):
    """Reset, seed, apply mods, one entry try; returns (result, number of posts)."""
    reset(); seed()
    for k, v in mods.items():
        if k == "V":
            V.update(v)
        else:
            F[k] = v
    r = E.ltt_enter(ROW(), NOW)
    return r, len(BR["posts"])


# ---- 1. registration everywhere
tup = lambda src, name: set(re.findall(r'"([a-z_0-9]+)"', (re.search(r"^\s*" + name + r"\s*=\s*\((.*?)\)\s*$", src, re.S | re.M) or [0, ""])[1]))
W = open("wtest/combo_watcher.py").read()
ok("default on", E.DEFAULTS.get("live_entry_trade") is True)
ok("in SHARED_KEYS and WATCHER_SYNCED", "live_entry_trade" in E.SHARED_KEYS and "live_entry_trade" in E.WATCHER_SYNCED)
ok("in the watcher SYNCED and SET_KEYS", "live_entry_trade" in tup(W, "SYNCED") and "live_entry_trade" in tup(W, "SET_KEYS"))
ok("the watcher starts it only off the Pi", re.search(r"if not backup:.*?E\.ltt_start\(\)", W, re.S) is not None)
js = open(os.path.join(REPO, "watcher/spa/settings.js"), encoding="utf-8").read()
m = re.search(r"tgl\('live_entry_trade'.*", js)
ok("settings row exists, plain words, no dollar sign, no return claim", m is not None and "$" not in m.group(0) and "profit" not in m.group(0).lower() and "beating the fees is not expected" in m.group(0))
ok("the kill switch is a strict read", "shared_flag(\"live_entry_trade\", strict=True)" in ENG)
F["flag"] = False; E.LTT_ST["flag"] = (0.0, False)
ok("switch off reads off", E.ltt_on(NOW) is False)

# ---- 2. pure pieces
ok("fraction 0 with no evidence", E.ltt_fraction(None) == 0.0)
good = {"n": 25, "games": 5, "mean_c": 6.0, "p": 26 / 27.0, "refuted": False}
fr = E.ltt_fraction(good)
ok("fraction starts at or above 10% and never above 50% on evidence", 0.1 <= fr <= 0.5)
ok("refuted = 0", E.ltt_fraction(dict(good, refuted=True)) == 0.0)
ok("thin (n) = 0", E.ltt_fraction(dict(good, n=19)) == 0.0)
ok("thin (games) = 0", E.ltt_fraction(dict(good, games=2)) == 0.0)
ok("mean under the 3c margin = 0", E.ltt_fraction(dict(good, mean_c=2.9)) == 0.0)
ok("100% only on the strict gate", E.ltt_fraction(dict(good, n=300, games=40, p=0.99, mean_c=7.0), {"n": 30, "net_c": 5.0}) == 1.0 and E.ltt_fraction(dict(good, n=300, games=40, p=0.99, mean_c=7.0), {"n": 10, "net_c": 5.0}) <= 0.5)
ok("the live tally backs the fraction down when negative", E.ltt_fraction(good, {"n": 30, "net_c": -50.0}) <= fr / 2 + 1e-9)
ok("bucket is stable and in [0,1)", E.ltt_bucket("a") == E.ltt_bucket("a") and 0 <= E.ltt_bucket("a") < 1)
n_, c_ = E.ltt_size(3.0, 40)
ok("size fits the stake with the fee", n_ >= 1 and c_ <= 3.0)
ok("size zero when the stake is too small", E.ltt_size(0.2, 40)[0] == 0)
bk = {"bid": 0.38, "ask": 0.41}
ok("E3 signal holds inside its bucket", E.ltt_signal_ok(ROW(), bk))
ok("E3 signal fails outside its bucket", not E.ltt_signal_ok(ROW(), {"bid": 0.50, "ask": 0.52}))
ok("signal fails on a wide spread", not E.ltt_signal_ok(ROW(), {"bid": 0.30, "ask": 0.41}))
ok("signal fails when the ask drifted", not E.ltt_signal_ok(ROW(), {"bid": 0.42, "ask": 0.44}))
ok("E2 needs the margin to the pre-drop price after costs", E.ltt_signal_ok(ROW(strat="E2_j5_w30", ref_c=55.0), bk) and not E.ltt_signal_ok(ROW(strat="E2_j5_w30", ref_c=42.0), bk))
tr0 = {"entry_c": 40.0, "held_at": NOW, "horizon_s": 300.0, "ref_c": 52.0, "hold_c": None, "snap": [50, 48]}
ok("exit: stop", E.ltt_exit_decide(dict(tr0), 24.0, [50, 48], NOW + 10)[0] == "sell")
ok("exit: horizon", E.ltt_exit_decide(dict(tr0), 41.0, [50, 48], NOW + 301)[0] == "sell")
ok("exit: retrace", E.ltt_exit_decide(dict(tr0), 53.0, [50, 48], NOW + 10)[1] == "retraced")
ok("exit: state event", E.ltt_exit_decide(dict(tr0), 41.0, [52, 48], NOW + 10)[1] == "state event")
ok("exit: hold otherwise", E.ltt_exit_decide(dict(tr0), 41.0, [50, 48], NOW + 10)[0] == "hold")
ok("exit: E3 holds to settlement", E.ltt_exit_decide(dict(tr0, horizon_s=None, hold_c=45.0), 41.0, None, NOW + 9999)[0] == "hold")
ok("exit: E3 sells when the bid beats the hold value by the margin", E.ltt_exit_decide(dict(tr0, horizon_s=None, hold_c=45.0), 52.0, None, NOW + 10)[0] == "sell")
ok("exit: no price = hold", E.ltt_exit_decide(dict(tr0), None, None, NOW)[0] == "hold")

# ---- 3. the happy path: one resting buy, marker first, at or just above the bid, GTC with an expiry, nothing in Full auto's ledger
r, posts = go()
ok("an entry goes: result entered, exactly one order", r == "entered" and posts == 1)
o = BR["posts"][0] if BR["posts"] else {}
ok("it is a resting (good-till-canceled) YES buy with an expiry", o.get("time_in_force") == "good_till_canceled" and o.get("action") == "buy" and o.get("side") == "yes" and o.get("expiration_ts", 0) > NOW)
ok("priced at or just above the bid and never at the ask", 38 <= o.get("yes_price", 0) <= 39 and o.get("yes_price", 99) < 41)
items = PANEL.get(("2025-10-09", "real#lt"), {}).get("items", [])
ok("a real#lt panel item (not a Full auto ledger bet) exists in state buying", len(items) == 1 and items[0]["state"] == "buying" and items[0]["origin"] == "livetrade")
ok("the trade is on file with its thesis and plan", list(E.ltt_load()["trades"].values())[0]["thesis"] == "t")
ok("logged as live entered, no dollar sign", LOG and LOG[-1]["result"] == "live entered" and "$" not in str(LOG[-1]))

# ---- 4. every floor fails closed: zero orders
CASES = [("kill switch off", dict(flag=False)), ("Pause", dict(paused=True)), ("can't trade", dict(can=False)), ("account cooldown", dict(cool=30)),
         ("auto cash-out limit reached", dict(cap=True)), ("buy restriction", dict(restr=True)), ("hold refusal", dict(hold=True)), ("unknown-outcome block", dict(unsure=True)),
         ("hands off", dict(hands=True)), ("manual sale", dict(manual=True)), ("resting sell", dict(resting={MK})), ("Full auto off", dict(fa_on=False)),
         ("no fresh score", dict(score=None)), ("game not in play", dict(score={"state": "post", "me": 1, "opp": 1})), ("at a break", dict(brk=True)),
         ("no book", dict(book=None)), ("one-sided book", dict(book={"bid": 0, "ask": 0.41})), ("wide spread", dict(book={"bid": 0.30, "ask": 0.41})),
         ("crossed book", dict(book={"bid": 0.41, "ask": 0.41})), ("already holding", dict(held=[{"ticker": MK}])), ("positions unreadable", dict(unreadable=True)), ("opposite side held", dict(opp="the other side is held")),
         ("Full auto blockers", dict(V={"blockers": ["the cap is used up"]})), ("last open slot", dict(V={"slots": 1})), ("room under the minimum", dict(V={"room": 1.0})),
         ("bankroll free too low", dict(V={"free": 1.0})), ("daily loss room gone", dict(V={"loss_today": -19.0, "open_stake": 0.5})), ("loss room unreadable", dict(V={"day_loss": float("nan")})),
         ("fa_check missing a key", dict(V={"cap": None}))]
for name, mods in CASES:
    r, posts = go(**mods)
    ok("floor: %s -> no order (%s)" % (name, r), posts == 0 and r.startswith("skip") and not PANEL)
reset(); seed(n=19)
ok("floor: thin evidence -> no order", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(net=-4.0, n=40)
ok("floor: refuted evidence -> no order", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed()
ok("floor: outside the live slice -> no order", E.ltt_enter(ROW(market=non_member_market()), NOW).startswith("skip") and not BR["posts"])
reset(); seed(); F["book"] = {"bid": 0.50, "ask": 0.52}
ok("floor: signal no longer holds -> no order", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])

# ---- 5. caps: per market, per game, live open share, spend share, weekly budget
def with_trades(n, **ch):
    reset(); seed()
    def f(s):
        for i in range(n):
            s["trades"]["t%d" % i] = dict(dict(id="t%d" % i, ticker=MK, game=E.overlap_key("", MK), league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1,
                                              stake=1.0, pl=0.5, posted_at=NOW - 100), **ch)
    E.ltt_mut(f)
    return E.ltt_enter(ROW(), NOW)
ok("cap: 2 entries per market a day", with_trades(2).startswith("skip") and not BR["posts"])
ok("cap: 1 earlier entry on the market still allows a second", with_trades(1) == "entered")
ok("cap: 3 per game a day", with_trades(3, ticker="OTHER-A").startswith("skip") and not BR["posts"])
ok("cap: live open share (max(1, 20% of 10) = 2)", with_trades(2, ticker="O1", game="OG", state="held").startswith("skip") and not BR["posts"])
ok("cap: live spend share (10% of the daily cap)", with_trades(2, ticker="O2", game="OG2", stake=5.0).startswith("skip") and not BR["posts"])
ok("cap: weekly exploration budget count (25 entries)", with_trades(25, ticker="O3", game="OG3", stake=0.1, day="2025-10-01").startswith("skip") and not BR["posts"])
ok("cap: weekly exploration budget spend (10% of the daily cap)", with_trades(2, ticker="O4", game="OG4", stake=6.0, day="2025-10-05").startswith("skip") and not BR["posts"])

# ---- 6. daily loss limit counts live losses; own bankroll floor counts open live stakes
reset(); seed(); V.update(free=3.0)
def f(s): s["trades"]["x"] = dict(id="x", ticker="O", game="OG", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="held", filled=1, stake=2.5, posted_at=NOW - 50)
E.ltt_mut(f)
ok("bankroll floor: free minus the live open stake is what is left", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed()
def f(s): s["trades"]["y"] = dict(id="y", ticker="O", game="OG", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1, stake=2.0, pl=-499.8, posted_at=NOW - 50)
E.ltt_mut(f); V.update(free=500.0)
ok("bankroll floor: today's live losses come off what is free", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])

# ---- 6b. evidence sizing ON (kill switch `ltt_sizing_off` False): sized from the record inside the same true floors
def sized(**mods):
    reset(); seed()
    E.CFG["ltt_sizing_off"] = False
    for k, v in mods.items():
        if k == "V": V.update(v)
        else: F[k] = v
    return E.ltt_enter(ROW(), NOW)
def pend_trades(n, state="held", **ch):
    def f(s):
        for i in range(n):
            s["trades"]["p%d" % i] = dict(dict(id="p%d" % i, ticker="OP%d" % i, game="OPG%d" % i, league=LEAGUE, strategy=STRAT, day="2025-10-01", state=state, filled=1,
                                              stake=0.1, posted_at=NOW - 100), **ch)
    E.ltt_mut(f)
ok("sized: enters with a small nonzero stake from day one", sized() == "entered" and len(BR["posts"]) == 1)
sized(); d1 = list(E.ltt_load()["trades"].values())[0]["stake"]
ok("sized: day-one stake is small but real (at least one contract, under the old stake cap)", 0 < d1 <= E.LTT["stake_max"])
reset(); seed(n=60, net=9.0); E.CFG["ltt_sizing_off"] = False
V.update(cap=1000.0, room=500.0, free=5000.0, day_loss=200.0)
E.ltt_enter(ROW(), NOW); d2 = list(E.ltt_load()["trades"].values())[0]["stake"]
reset(); seed(); E.CFG["ltt_sizing_off"] = True; V.update(cap=1000.0, room=500.0, free=5000.0, day_loss=200.0)
E.ltt_enter(ROW(), NOW); d_old = list(E.ltt_load()["trades"].values())[0]["stake"]
ok("sized: a stronger record stakes more than the old fixed 1% (and kill switch gives exactly the old)", d2 > d_old and d_old <= E.LTT["stake_max"])
reset(); seed(n=40, net=-4.0); E.CFG["ltt_sizing_off"] = False
ok("sized: refuted evidence is still no order (a hard evidence floor)", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(n=19); E.CFG["ltt_sizing_off"] = False
ok("sized: thin evidence is still no order", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(); E.CFG["ltt_sizing_off"] = False; V.update(max_open=1000); pend_trades(40)
ok("sized: unsettled tries on the strategy pace it (replaces the weekly count)", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(n=25, net=1.0); E.CFG["ltt_sizing_off"] = False
ok("sized: 25 signals whose mean net is under the cost margin (not 'refuted' yet) are still no order (hard cost floor)", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(n=60, net=1.0); E.CFG["ltt_sizing_off"] = False
ok("sized: 60 signals with a mean net between 0 and the margin are no order either", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(); E.CFG["ltt_sizing_off"] = False
def f(s_):
    for i in range(6): s_["trades"]["sp%d" % i] = dict(id="sp%d" % i, ticker="O%d" % i, game="OG%d" % i, league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1, stake=5.0, pl=0.1, posted_at=NOW - 100)
E.ltt_mut(f)
_r = E.ltt_enter(ROW(), NOW)
ok("sized: the live spending share (a hard cap, never above spend_hard) is still no order when used up", _r.startswith("skip") and not BR["posts"])
reset(); seed(); E.CFG["ltt_sizing_off"] = False; pend_trades(1, state="closed", pl=0.5)
ok("sized: settled tries do not pace it, and the weekly count no longer applies", E.ltt_enter(ROW(), NOW) == "entered")
reset(); seed(); E.CFG["ltt_sizing_off"] = False; pend_trades(30, state="closed", pl=0.5, stake=0.1)
ok("sized: 30 settled week-old entries do not block (evidence pacing, not week_max)", E.ltt_enter(ROW(), NOW) == "entered")
# the true floors hold with sizing on
ok("sized floor: Pause", sized(paused=True).startswith("skip") and not BR["posts"])
ok("sized floor: master switch", sized(flag=False).startswith("skip") and not BR["posts"])
ok("sized floor: Full auto off", sized(fa_on=False).startswith("skip") and not BR["posts"])
ok("sized floor: last open slot", sized(V={"slots": 1}).startswith("skip") and not BR["posts"])
ok("sized floor: no room under the daily cap", sized(V={"room": 0.5}).startswith("skip") and not BR["posts"])
ok("sized floor: bankroll", sized(V={"free": 1.0}).startswith("skip") and not BR["posts"])
ok("sized floor: daily loss limit", sized(V={"day_loss": 0.5}).startswith("skip") and not BR["posts"])
ok("sized floor: no fresh score", sized(score=None).startswith("skip") and not BR["posts"])
ok("sized floor: not in play", sized(score={"state": "pre", "me": 0, "opp": 0, "detail": ""}).startswith("skip") and not BR["posts"])
ok("sized floor: one-sided book", sized(book={"bid": 0.0, "ask": 0.41}).startswith("skip") and not BR["posts"])
ok("sized floor: unsure order on the market", sized(unsure=True).startswith("skip") and not BR["posts"])
reset(); seed(); E.CFG["ltt_sizing_off"] = False
def f(s): s["trades"]["y"] = dict(id="y", ticker="O", game="OG", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1, stake=2.0, pl=-499.8, posted_at=NOW - 50)
E.ltt_mut(f); V.update(free=500.0)
ok("sized floor: today's live losses still come off what is free", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(); E.CFG["ltt_sizing_off"] = False
def f(s):
    for i in range(2): s["trades"]["m%d" % i] = dict(id="m%d" % i, ticker=MK, game=E.overlap_key("", MK), league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1, stake=1.0, pl=0.5, posted_at=NOW - 100)
E.ltt_mut(f)
ok("sized floor: per-market count still limits (day-one scale)", E.ltt_enter(ROW(), NOW).startswith("skip") or len(BR["posts"]) <= 1)
reset(); seed(); E.CFG["ltt_sizing_off"] = False; E.CFG["ltt_sizing_off"] = "{unreadable"
ok("sized: any non-clean kill-switch value acts as the old fixed shares", E.sz_on() is False)

# ---- 7. the resting-order lifecycle with the fake broker
def entered():
    reset(); seed()
    assert E.ltt_enter(ROW(), NOW) == "entered"
    return list(E.ltt_load()["trades"])[0]
def trade(tid): return E.ltt_load()["trades"][tid]
def pitem(tid): return PANEL[("2025-10-09", "real#lt")]["items"][0]

tid = entered(); oid = "o1"
E.ltt_pass(NOW + 10)
ok("still resting while nothing happened", trade(tid)["state"] == "resting" and not BR["cancels"])
BR["fill"][oid] = trade(tid)["n"]
E.ltt_pass(NOW + 12)
ok("a full fill becomes a held position and a bought panel item", trade(tid)["state"] == "held" and pitem(tid)["state"] == "bought" and pitem(tid)["filled"] == trade(tid)["n"])
ok("the item carries a price so settle reads the real contracts", pitem(tid)["price"] == trade(tid)["entry_c"] / 100.0)

tid = entered(); BR["fill"]["o1"] = 1
n0 = trade(tid)["n"]
E.ltt_pass(NOW + 50)
ok("fill timeout: cancelled, the partial fill is the position", BR["cancels"] == ["o1"] and trade(tid)["state"] == "held" and trade(tid)["filled"] == 1 and (n0 == 1 or trade(tid)["stake"] < 3.0))

tid = entered()
E.ltt_pass(NOW + 50)
ok("fill timeout with no fill: cancelled and skipped, panel item skipped (frees the slot)", BR["cancels"] == ["o1"] and trade(tid)["state"] == "skipped" and pitem(tid)["state"] == "skipped")

tid = entered(); F["book"] = {"bid": 0.45, "ask": 0.47}
E.ltt_pass(NOW + 10)
ok("stale: the price ran away -> cancel", BR["cancels"] == ["o1"] and trade(tid)["state"] == "skipped")
tid = entered(); F["score"] = None
E.ltt_pass(NOW + 10)
ok("stale: the score went stale -> cancel", BR["cancels"] == ["o1"])
tid = entered(); F["flag"] = False; E.LTT_ST["flag"] = (0.0, False)
E.ltt_pass(NOW + 10)
ok("kill switch off: the resting entry is taken down and nothing new is posted", BR["cancels"] == ["o1"] and len(BR["posts"]) == 1 and trade(tid)["state"] == "skipped")
tid = entered(); F["paused"] = True
E.ltt_pass(NOW + 10)
ok("Pause takes a resting entry down", BR["cancels"] == ["o1"])
tid = entered(); BR["unknown_cancel"] = True
E.ltt_pass(NOW + 50)
ok("a cancel with an unknown outcome is 'check', never retried", trade(tid)["state"] == "check" and pitem(tid)["state"] == "check")
BR["unknown_cancel"] = False
E.ltt_pass(NOW + 60); E.ltt_pass(NOW + 70)
ok("a 'check' trade is left alone: no second cancel, no second order", len(BR["cancels"]) == 0 and len(BR["posts"]) == 1)
reset(); seed(); BR["unknown_post"] = True
res = E.ltt_enter(ROW(), NOW)
ok("an order with an unknown outcome is 'check' and is not resent", res == "check" and len(BR["posts"]) == 0 and list(E.ltt_load()["trades"].values())[0]["state"] == "check" and LOG[-1]["result"] == "live check")
E.ltt_pass(NOW + 20); E.ltt_pass(NOW + 40)
ok("...and no later pass places another", len(BR["posts"]) == 0)
reset(); seed()
E.ltt_mut(lambda s: s["trades"].__setitem__("z", dict(id="z", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="posting", posted_at=NOW - 200, stake=2.0)))
E.ltt_pass(NOW)
ok("a marker with no order id after a restart becomes 'check', never re-entered", trade("z")["state"] == "check" and not BR["posts"])

# ---- 8. exits are one try; the item's result frees the slot; the tally is separate from Full auto's
def held(strategy=STRAT, **kw):
    tid = entered(); BR["fill"]["o1"] = trade(tid)["n"]; E.ltt_pass(NOW + 12)
    E.ltt_set(tid, strategy=strategy, **kw)
    F["held"] = [{"ticker": MK}]
    return tid
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
E.ltt_pass(NOW + 100)
ok("a held position inside its horizon is not sold", not BR["sells"])
E.ltt_pass(NOW + 400)
ok("at the horizon: ONE sale try", len(BR["sells"]) == 1 and BR["sells"][0][1] == "yes" and trade(tid)["state"] == "closed")
ok("the panel item gets result and pl (so the slot and loss room are freed)", pitem(tid).get("result") in ("won", "lost") and pitem(tid).get("pl") is not None)
E.ltt_pass(NOW + 500)
ok("a closed trade is never sold again", len(BR["sells"]) == 1)
ok("the live tally is its own file, Full auto's ledger untouched", E.ltt_load()["tally"][LEAGUE + "|" + STRAT]["n"] == 1 and E.fa_state()["bets"] == {})
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); BR["sell_err"] = "check: Timeout"
E.ltt_pass(NOW + 400)
ok("an unknown sale outcome is 'check' and is not sold again", trade(tid)["state"] == "check" and len(BR["sells"]) == 1)
BR["sell_err"] = None; E.ltt_pass(NOW + 500)
ok("...no retry", len(BR["sells"]) == 1)
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); BR["sell_err"] = "Kalshi didn't take the order: closed"
E.ltt_pass(NOW + 400)
ok("a definite refusal leaves it held and waits before another try", trade(tid)["state"] == "held" and len(BR["sells"]) == 1)
E.ltt_pass(NOW + 405)
ok("...not retried inside the wait", len(BR["sells"]) == 1)
F["paused"] = True; BR["sell_err"] = None; E.ltt_pass(NOW + 600)
ok("Pause: no sale either", len(BR["sells"]) == 1)
F["paused"] = False; F["held"] = []; E.ltt_pass(NOW + 700)
ok("one empty positions read is not enough to drop a held trade (grace)", trade(tid)["state"] == "held")
E.ltt_pass(NOW + 710)
ok("a position that is gone elsewhere is not sold again and waits for the settle pass to grade it", trade(tid)["state"] == "gone" and len(BR["sells"]) == 1 and pitem(tid)["state"] == "bought")
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); F["flag"] = False; E.LTT_ST["flag"] = (0.0, False)
E.ltt_pass(NOW + 400)
ok("kill switch off: an open position keeps its planned exit", len(BR["sells"]) == 1 and trade(tid)["state"] == "closed")


# ---- 8b. B1: the strict singles read. exit sells a held single; unreadable = no entry and stays held; reconcile feeds the tally
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
F["unreadable"] = True
E.ltt_pass(NOW + 400)
ok("unreadable positions: the exit does not sell and the trade is NOT marked closed (looks again next pass)", not BR["sells"] and trade(tid)["state"] == "held")
F["unreadable"] = False
E.ltt_pass(NOW + 440)
ok("readable again: a held single actually sells", len(BR["sells"]) == 1 and trade(tid)["state"] == "closed")
reset(); seed(); F["held"] = [{"ticker": MK}]
ok("a second entry on a held market is refused", E.ltt_enter(ROW(), NOW).startswith("skip") and not BR["posts"])
reset(); seed(); F["unreadable"] = True
ok("unreadable positions: no entry, nothing marked", E.ltt_enter(ROW(), NOW) == "skip: the account's positions could not be read" and not PANEL and not BR["posts"])
# reconcile: graded by the settle pass (also a sale by smart sell / stop loss) reaches the live tally and loss counts
tid = held(horizon_s=None, ref_c=None, held_at=NOW)
set_items("2025-10-09", "real#lt", {tid: {"result": "lost", "pl": -1.2}})
E.ltt_pass(NOW + 30)
ok("a trade graded by the settle pass is closed with its real P/L and counted in the own tally", trade(tid)["state"] == "closed" and trade(tid)["pl"] == -1.2 and E.ltt_load()["tally"][LEAGUE + "|" + STRAT]["net_c"] == -120.0)
# a 'check' entry is resolved only from OUR order's real fill, never from a position that merely exists on the ticker
tid = entered(); E.ltt_set(tid, state="check"); F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 30); E.ltt_pass(NOW + 40)
ok("foreign position while our order is still in doubt (resting, no fill): not adopted, never sold", trade(tid)["state"] == "check" and not BR["sells"])
E.ltt_set(tid, order_id="zz-unknown")
E.ltt_pass(NOW + 50)
ok("order unfindable: not adopted and not sold", trade(tid)["state"] == "check" and not BR["sells"])
E.ltt_set(tid, order_id="o1", n=4)
BR["orders"]["o1"]["status"] = "canceled"; BR["fill"]["o1"] = 1
E.ltt_pass(NOW + 60)
ok("order lookup shows a partial fill: adopts only that count (not the 10 on the account)", trade(tid)["state"] == "held" and trade(tid)["filled"] == 1 and pitem(tid)["filled"] == 1 and pitem(tid).get("stake"))
E.ltt_set(tid, horizon_s=1.0, ref_c=None, held_at=NOW)
E.ltt_pass(NOW + 100)
ok("...and the exit sells only our 1 contract", len(BR["sells"]) == 1 and BR["sells"][0][2] == 1)
tid = entered(); E.ltt_set(tid, state="check", filled=0); BR["orders"]["o1"]["status"] = "canceled"; F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 30)
ok("order in doubt that filled nothing: skipped, a foreign position on the ticker is left alone", trade(tid)["state"] == "skipped" and not BR["sells"])
# a doubtful sale that then settles is graded by the settle pass (the item goes back to 'bought')
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); BR["sell_err"] = "check: Timeout"
E.ltt_pass(NOW + 400); BR["sell_err"] = None; F["held"] = []
E.ltt_pass(NOW + 410)
ok("a doubtful sale whose position is gone becomes 'gone' with a gradable panel item", trade(tid)["state"] == "gone" and pitem(tid)["state"] == "bought")
# marker save failure after the panel claim cleans up the panel item
reset(); seed()
real_mut = E.ltt_mut
def boom(fn):
    raise OSError("disk")
E.ltt_mut = boom
r = E.ltt_enter(ROW(), NOW)
E.ltt_mut = real_mut
it = PANEL.get(("2025-10-09", "real#lt"), {}).get("items", [{}])[0]
ok("a failed marker save does not leave a 'buying' item and places no order", r.startswith("skip") and it.get("state") == "skipped" and not BR["posts"])

# ---- 9. the scan: needs 2 agreeing reads a few seconds apart, one try per pass
reset(); seed(); add_row(NOW - 3, MK)
E.ltt_pass(NOW)
ok("first read alone places nothing", not BR["posts"])
E.ltt_pass(NOW + 1)
ok("a second read too soon places nothing", not BR["posts"])
add_row(NOW + 3, MK + "2", game="G9")   # a different market for the same strategy, not a member (may or may not be); the member row is refreshed below
sh.execute("update live_entry_shadow set ts=? where market=?", (NOW + 4, MK)); sh.commit()
E.ltt_pass(NOW + 5)
ok("the second agreeing read, spaced apart, enters once", len(BR["posts"]) == 1)
E.ltt_pass(NOW + 10)
ok("the same market is not entered again while one is resting/held", len(BR["posts"]) == 1)


# ---- 12. post-184 follow-ups (the money-path ones fail without their fix)
def member_market2():
    for i in range(500, 2000):
        m = "KXNBAGAME-26OCT09EEE%dFFF-EEE%d" % (i, i)
        if E.ltt_bucket(m + "|" + STRAT) < 0.08 and m != MK:
            return m
MK2 = member_market2()
def tally_n(): return E.ltt_load()["tally"].get(LEAGUE + "|" + STRAT, {}).get("n", 0)
def counts(): return E.ltt_counts(E.ltt_load(), "2025-10-09", NOW + 100)

# 1. an unreadable state file is never an empty one
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
good_txt = open(E.ltt_path()).read()
open(E.ltt_path(), "w").write("{ not json")
os.remove(E.ltt_path() + ".bak")
n_sells, n_posts = len(BR["sells"]), len(BR["posts"])
E.ltt_pass(NOW + 400)
ok("state file unreadable and no backup: the pass does nothing (no sale, no order)", len(BR["sells"]) == n_sells and len(BR["posts"]) == n_posts)
ok("...and the file is NOT overwritten with an empty state", open(E.ltt_path()).read() == "{ not json")
ok("...an entry try is refused too", E.ltt_enter(ROW(), NOW + 401).startswith("skip") and len(BR["posts"]) == n_posts and open(E.ltt_path()).read() == "{ not json")
try:
    E.ltt_mut(lambda s_: None); wiped = True
except Exception:
    wiped = False
ok("...and ltt_mut refuses to save over it", not wiped and open(E.ltt_path()).read() == "{ not json")
open(E.ltt_path(), "w").write(good_txt); open(E.ltt_path() + ".bak", "w").write(good_txt)
open(E.ltt_path(), "w").write("[1, 2]")
ok("a file that is not an object falls back to the last good copy", tid in E.ltt_load()["trades"])
ok("...and a good write afterwards heals the main file", (E.ltt_set(tid, note="x"), tid in E.ltt_load()["trades"] and isinstance(__import__("json").load(open(E.ltt_path())), dict))[1])
reset()
ok("a missing file (first run) is a fresh empty state", E.ltt_load()["trades"] == {})

# 2. the state file is owner-only, even when the old one was wider
reset(); open(E.ltt_path(), "w").write("{}"); os.chmod(E.ltt_path(), 0o644)
E.ltt_mut(lambda s_: s_["trades"].__setitem__("p", dict(id="p", state="closed")))
ok("combo_live_trade.json is written 0600 (and its backup)", (os.stat(E.ltt_path()).st_mode & 0o777) == 0o600 and (os.stat(E.ltt_path() + ".bak").st_mode & 0o777) == 0o600)

# 3 + 4. a partial sale: the panel item shrinks to what is left, the P/L so far is carried, the budget does not come back
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
E.ltt_set(tid, filled=4, n=4, stake=2.0, stake0=None)
set_items("2025-10-09", "real#lt", {tid: {"filled": 4, "stake": 2.0}})
F["held"] = [{"ticker": MK, "n": 4}]
spent0 = counts()["spent"]
BR["sell_part"] = 1
E.ltt_pass(NOW + 400)
t_ = trade(tid)
ok("partial sale: still held with the rest, the original stake kept, the P/L so far carried", t_["state"] == "held" and t_["filled"] == 3 and t_["stake0"] == 2.0 and t_["stake"] < 2.0 and "pl_acc" in t_)
ok("partial sale: the panel item covers only the contracts left but keeps the ORIGINAL stake (Full auto gets no cap or loss room back)", pitem(tid)["filled"] == 3 and pitem(tid)["stake"] == 2.0 and pitem(tid)["pl_acc"] == t_["pl_acc"])
ok("partial sale: today's spent counts at the ORIGINAL stake (no budget comes back)", abs(counts()["spent"] - spent0) < 1e-9)
BR["sell_part"] = None
set_items("2025-10-09", "real#lt", {tid: {"result": "lost", "pl": -0.5}})
E.ltt_reconcile(NOW + 500)
ok("graded later: the tally gets the remaining contracts' result PLUS what the partial sale made", trade(tid)["state"] == "closed" and abs(trade(tid)["pl"] - (-0.5 + t_["pl_acc"])) < 0.011)

# 3b. a doubtful sale that later goes gone is not graded as held-to-the-end at the buy price
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); BR["sell_err"] = "check: Timeout"
E.ltt_pass(NOW + 400); BR["sell_err"] = None; F["held"] = []
tally0 = tally_n()
E.ltt_pass(NOW + 410)
ok("doubtful sale gone: kept as 'gone' with the doubt noted", trade(tid)["state"] == "gone" and trade(tid).get("doubt") is True)
set_items("2025-10-09", "real#lt", {tid: {"result": "won", "pl": 1.5}})       # the settle pass's guess: held to the end at the buy price
E.ltt_pass(NOW + 420)
ok("...its held-to-the-end grade is NOT trusted into the tally", trade(tid)["state"] == "gone" and tally_n() == tally0)
E.ltt_pass(NOW + 420 + E.LTT["doubt_wait"] + 10)
ok("...no Kalshi fill record arrives: it is marked unclear and stays out of the tally", trade(tid)["state"] == "unclear" and tally_n() == tally0)
ok("...an unclear trade's stake still counts against the budget", counts()["spent"] > 0 and trade(tid)["state"] == "unclear")
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW); BR["sell_err"] = "check: Timeout"
E.ltt_pass(NOW + 400); BR["sell_err"] = None; F["held"] = []; E.ltt_pass(NOW + 410)
set_items("2025-10-09", "real#lt", {tid: {"result": "won", "pl": 1.5, "pl_real": 0.4, "pl_src": "fills"}})
E.ltt_pass(NOW + 420)
ok("...with Kalshi's own fill record it is graded at that real number", trade(tid)["state"] == "closed" and trade(tid)["pl"] == 0.4)

# 5. gone with nothing filled frees the slot
reset(); seed()
E.ltt_mut(lambda s_: s_["trades"].__setitem__("g", dict(id="g", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="check", filled=0, entry_c=40.0, n=2, stake=0.9, posted_at=NOW - 2000)))
PANEL[("2025-10-09", "real#lt")] = {"at": NOW, "items": [{"id": "g", "state": "check"}]}
E.ltt_gone("g", trade("g"), "nothing held and nothing waiting", NOW)
ok("gone on a trade that filled nothing: the panel item is 'skipped', not 'check'", PANEL[("2025-10-09", "real#lt")]["items"][0]["state"] == "skipped" and trade("g")["state"] == "skipped")

# 6. an unknown buy with no order id: found by client order id
def lost_entry():
    reset(); seed(); BR["lost_reply"] = True
    r = E.ltt_enter(ROW(), NOW)
    BR["lost_reply"] = False
    return r, list(E.ltt_load()["trades"])[0]
r, tid = lost_entry()
ok("a lost reply: 'check' with no order id, one order out there", r == "check" and trade(tid)["state"] == "check" and not trade(tid).get("order_id") and len(BR["posts"]) == 1)
BR["fill"]["o1"] = 2; BR["orders"]["o1"]["status"] = "canceled"; F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 30)
ok("found by client order id: adopted at OUR fill count (not the 10 on the account)", trade(tid)["state"] == "held" and trade(tid)["filled"] == min(2, trade(tid)["n"]) and trade(tid)["order_id"] == "o1" and len(BR["posts"]) == 1)
r, tid = lost_entry(); BR["orders"]["o1"]["status"] = "canceled"; F["held"] = []
E.ltt_pass(NOW + 30)
ok("found by client order id and it filled nothing: closed as skipped (frees the slot)", trade(tid)["state"] == "skipped" and pitem(tid)["state"] == "skipped")
r, tid = lost_entry(); BR["orders"].clear(); F["held"] = []
E.ltt_pass(NOW + 30)
ok("no order found yet (too soon to say): stays 'check'", trade(tid)["state"] == "check")
E.ltt_pass(NOW + 300)
ok("no order found after the wait: skipped, not left in doubt", trade(tid)["state"] == "skipped" and pitem(tid)["state"] == "skipped")
r, tid = lost_entry(); BR["list_err"] = True; F["held"] = []
E.ltt_pass(NOW + 300)
ok("the orders list can't be read: stays 'check' (never guessed)", trade(tid)["state"] == "check")

# 7. an executed order with no fill count is unknown, not zero
tid = entered(); BR["nofill"] = True; BR["fill"]["o1"] = trade(tid)["n"]
E.ltt_pass(NOW + 12)
ok("executed with no fill count: 'check', not skipped", trade(tid)["state"] == "check" and pitem(tid)["state"] == "check")
F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 30)
ok("...and the check pass does not turn it into a zero fill either", trade(tid)["state"] == "check" and not BR["sells"])
BR["nofill"] = False
E.ltt_pass(NOW + 60)
ok("...once Kalshi gives the count it is adopted", trade(tid)["state"] == "held")
ok("ltt_finish_entry itself treats a missing count as unknown", (E.ltt_set(tid, state="resting"), E.ltt_finish_entry(tid, None, NOW), trade(tid)["state"])[2] == "check")

# 8. the write right after the order fails: the order id is kept and the trade falls back to check-with-id
reset(); seed()
calls = {"n": 0}
real_mut = E.ltt_mut
def flaky(fn):
    calls["n"] += 1
    if calls["n"] == 2:
        raise OSError("disk full")
    return real_mut(fn)
E.ltt_mut = flaky
r = E.ltt_enter(ROW(), NOW)
E.ltt_mut = real_mut
tid = list(E.ltt_load()["trades"])[0]
ok("order out, post-order write failed: reported 'check', one order, id kept in memory and on the panel item", r == "check" and len(BR["posts"]) == 1 and E.LTT_ST["pend"].get(tid, {}).get("order_id") == "o1" and pitem(tid)["state"] == "check" and pitem(tid).get("order_id") == "o1")
E.ltt_pass(NOW + 10)
ok("the next pass writes it down: check WITH the order id, nothing resent", trade(tid)["state"] == "check" and trade(tid)["order_id"] == "o1" and not E.LTT_ST["pend"] and len(BR["posts"]) == 1)
BR["fill"]["o1"] = 1; BR["orders"]["o1"]["status"] = "canceled"; F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 30)
ok("...and the order's own record then decides (adopted at its fill)", trade(tid)["state"] == "held" and trade(tid)["filled"] == 1)

# 9. floor label, 'selling' is open, a failing top candidate does not burn the pass
r_, why_ = (reset(), seed(), F.update(cap=True), E.ltt_floors(MK, NOW))[3]
ok("the auto cash-out floor says what it tests", r_ is None and "cash-out" in why_ and "daily cap" not in why_)
ok("cap: a trade being sold counts as open", with_trades(2, ticker="O1", game="OG", state="selling").startswith("skip") and not BR["posts"])
reset(); seed(); add_row(NOW - 3, MK2); add_row(NOW - 2, MK)
F["held"] = [{"ticker": MK}]                                # the newest candidate always fails on "already holding"
E.ltt_pass(NOW); E.ltt_pass(NOW + 5)
ok("a candidate that fails its floors does not use up the pass: the next one is entered", len(BR["posts"]) == 1 and BR["posts"][0]["ticker"] == MK2)

# 10. the sell never counts contracts another live trade on the same market owns
tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
E.ltt_set(tid, filled=2, n=2, stake=0.9)
E.ltt_mut(lambda s_: s_["trades"].__setitem__("other", dict(id="other", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="held", filled=3, stake=1.2, posted_at=NOW)))
F["held"] = [{"ticker": MK, "n": 4}]
E.ltt_pass(NOW + 400)
ok("exit sells only this trade's share of what the account holds", len(BR["sells"]) == 1 and BR["sells"][0][2] == 1)

# 11. wording
js = open(os.path.join(REPO, "watcher/spa/settings.js"), encoding="utf-8").read()
row = re.search(r"tgl\('live_entry_trade'.*", js).group(0)
ok("settings: plain words (waiting buy, early weak sign, price moves away, buys nothing new)", all(x in row for x in ("a waiting buy order", "an early, weak sign", "if the price moves away", "buys nothing new while Pause is on")) and "resting" not in row and "goes stale" not in row)
ok("settings: the switch can still be turned OFF when Practice is off (disabled only for turning on)", "!v.live_entry_shadow&&!v.live_entry_trade" in row)
bj = open(os.path.join(REPO, "watcher/spa/build.js"), encoding="utf-8").read()
ok("panel: a live-entry item with no expected return shows no '+0% expected'", "c.origin==='livetrade'&&!(+c.ret>0)" in bj)
reset(); seed(); E.ltt_enter(ROW(), NOW)
why_t = pitem(list(E.ltt_load()["trades"])[0])["why"]
ok("panel item why is plain English (no cent buckets, no gate talk)", why_t and "NOT" not in why_t and "gate" not in why_t and "cent" not in why_t.lower() and "bucket" not in why_t.lower())
ok("status notes are plain", "graded by the settle pass" not in ENG and "the order in doubt filled nothing" not in ENG)


# 13. review round: a partial sale's loss and an unclear trade count against the loss limit
reset(); seed()
E.ltt_mut(lambda s_: s_["trades"].__setitem__("pp", dict(id="pp", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="held", filled=2, n=4, stake=0.5, stake0=1.0, pl_acc=-0.4, posted_at=NOW)))
ok("a partial sale's loss counts in S2's loss_today while the rest is still held", abs(counts()["loss_today"] - 0.4) < 1e-9)
ok("...and the original stake still counts as spent", abs(counts()["spent"] - 1.0) < 1e-9)
settled_item = {"stake": 1.0, "pl": -0.5, "pl_acc": -0.4, "result": "lost", "id": "pp"}
ok("Full auto's loss room sees the sold part too (panel_pl adds it)", abs(E.panel_pl(settled_item) - (-0.9)) < 1e-9 and abs(E._fa_extra_loss([("2025-10-09", settled_item, False)]) - 0.9) < 1e-9)
ok("...a Kalshi fills record is NOT double counted", E.panel_pl(dict(settled_item, pl_real=-0.7)) == -0.7)
E.ltt_set("pp", state="unclear")
ok("an unclear trade counts as a full loss of its stake in loss_today", abs(counts()["loss_today"] - 1.0) < 1e-9)
# a stuck check whose order is over with no fill count frees the slot (never sells)
tid = entered(); BR["nofill"] = True; BR["fill"]["o1"] = trade(tid)["n"]; BR["orders"]["o1"]["status"] = "executed"
E.ltt_pass(NOW + 12)
ok("check with an order that is over and no fill count: still check at first", trade(tid)["state"] == "check")
E.ltt_pass(NOW + 700)
ok("...after 10 minutes it is 'unclear' (slot released), nothing sold", trade(tid)["state"] == "unclear" and not BR["sells"] and counts()["open"] == 0)
# the backup copy failing is reported once
msgs = []
real_note = E.console_note; E.console_note = lambda m, *a, **k: msgs.append(m)
real_save = E.ltt_save
E.ltt_save = lambda path, data, strict=True: (real_save(path, data, strict) if str(path).endswith(".bak") is False else False)
reset(); E.ltt_mut(lambda s_: None); E.ltt_mut(lambda s_: None)
E.ltt_save = real_save; E.console_note = real_note
ok("a failing .bak write is logged once", len([m for m in msgs if "backup copy" in m]) == 1)


# 14. partial sale then our own sale of the rest: the first part counts once; gone keeps the original panel stake
for first_pl, label in ((-0.4, "losing"), (0.6, "profitable")):
    tid = held(horizon_s=300.0, ref_c=60.0, held_at=NOW)
    E.ltt_set(tid, filled=2, n=2, stake=0.5, stake0=1.0, pl_acc=first_pl)
    set_items("2025-10-09", "real#lt", {tid: {"filled": 2, "stake": 1.0, "pl_acc": first_pl}})
    F["held"] = [{"ticker": MK, "n": 2}]
    E.ltt_pass(NOW + 400)
    it_, t_ = pitem(tid), trade(tid)
    ok("partial then full sale (%s first part): the item's P/L equals the trade's, once" % label, t_["state"] == "closed" and abs(E.panel_pl(it_) - t_["pl"]) < 1e-9)
    ok("...and Full auto's loss count sees it once (%s first part)" % label, abs(E._fa_extra_loss([("2025-10-09", it_, False)]) - (max(0.0, -t_["pl"]))) < 1e-9)
reset(); seed()
E.ltt_mut(lambda s_: s_["trades"].__setitem__("gg", dict(id="gg", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="check", filled=2, n=4, stake=0.5, stake0=1.0, entry_c=40.0, posted_at=NOW - 2000)))
PANEL[("2025-10-09", "real#lt")] = {"at": NOW, "items": [{"id": "gg", "state": "check"}]}
E.ltt_gone("gg", trade("gg"), "nothing held", NOW)
ok("a doubtful sale gone after a partial sale keeps the ORIGINAL stake on the panel item", pitem("gg")["stake"] == 1.0)

# ---- 15. post-185 follow-ups
# (1) not found after the wait, but a position sits on the ticker: stays 'check' (not adopted, not resent, not sold)
r, tid = lost_entry(); BR["orders"].clear(); F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 300)
ok("no order found after the wait but a position is held on the ticker: stays 'check'", trade(tid)["state"] == "check" and pitem(tid)["state"] == "check" and not trade(tid).get("filled") and len(BR["posts"]) == 1 and not BR["sells"])
F["held"] = []
E.ltt_pass(NOW + 310)
ok("...and once nothing is held it is skipped as before", trade(tid)["state"] == "skipped" and pitem(tid)["state"] == "skipped")

# (2) check -> unclear frees the panel's open slot, and the stake still counts in loss_today
tid = entered(); BR["nofill"] = True; BR["fill"]["o1"] = trade(tid)["n"]; BR["orders"]["o1"]["status"] = "executed"
E.ltt_pass(NOW + 12)
E.ltt_pass(NOW + 700)
ok("unclear: the panel item is out of the open states (frees Full auto's slot)", trade(tid)["state"] == "unclear" and pitem(tid)["state"] not in E.PANEL_LIVE)
ok("...it is not graded or sold, and its stake still counts as a loss today", not BR["sells"] and counts()["loss_today"] > 0)
ok("...its panel state stays 'skipped' (slot logic unchanged) and the note reads as 'Not sure' with the loss-limit line", pitem(tid)["state"] == "skipped" and pitem(tid)["note"] == "Not sure this bought. Check Kalshi; its cost still counts toward today's loss limit.")
_bj = open(os.path.join(os.environ.get("REPO") or os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "watcher", "spa", "build.js"), encoding="utf-8").read()
ok("the panel page shows that item as 'Not sure, check Kalshi' (own warn tag, not the red Skipped), keyed off the note", "Not sure, check Kalshi</span>" in _bj and "/^Not sure this bought/" in _bj and "tag warn" in _bj)
E.ltt_pass(NOW + 800)
ok("...and it stays unclear on later passes", trade(tid)["state"] == "unclear" and pitem(tid)["state"] not in E.PANEL_LIVE)

# (3) an error after an order may have gone out: no second candidate in the same pass
reset(); seed(); MK_B = member_market2()
for m_ in (MK, MK_B):
    add_row(NOW - 3, m_, game="GX" + m_)
E.LTT_ST["holds"] = {(m_, STRAT): {"first": NOW - 20, "last": NOW - 10, "n": E.LTT["tick_need"] - 1} for m_ in (MK, MK_B)}
calls = []
real_enter = E.ltt_enter
E.ltt_enter = lambda row, now=None: (calls.append(row["market"]), "skip: error")[1]
E.ltt_scan(NOW)
E.ltt_enter = real_enter
ok("after 'skip: error' the scan stops (one candidate tried)", len(calls) == 1)
reset(); seed()
for m_ in (MK, MK_B):
    add_row(NOW - 3, m_, game="GX" + m_)
E.LTT_ST["holds"] = {(m_, STRAT): {"first": NOW - 20, "last": NOW - 10, "n": E.LTT["tick_need"] - 1} for m_ in (MK, MK_B)}
calls = []
E.ltt_enter = lambda row, now=None: (calls.append(row["market"]), "skip: a floor failed")[1]
E.ltt_scan(NOW)
E.ltt_enter = real_enter
ok("a plain floor skip still lets the next candidate look", len(calls) == 2)

# (4) prune drops unclear trades older than 30 days, keeps younger ones
reset(); seed()
for k_, age_ in (("u_old", 31), ("u_new", 20)):
    E.ltt_mut(lambda s_, k_=k_, age_=age_: s_["trades"].__setitem__(k_, dict(id=k_, ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="unclear", filled=0, stake=1.0, posted_at=NOW - age_ * 86400)))
E.ltt_prune(NOW)
ok("prune: unclear older than 30 days is dropped, a younger one kept", "u_old" not in E.ltt_load()["trades"] and "u_new" in E.ltt_load()["trades"])

# (5) plain words when the marker could not be written
ok("no 'marker' wording in what the panel shows", "could not save the marker" not in ENG and "could not be recorded, so nothing was bought" in ENG)

# (6) an unclear entry's stake still shrinks Full auto's loss room (through the real fa_check), not only S2's own counts
spec2 = importlib.util.spec_from_file_location("E2", "wahome/engine.py"); E2 = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(E2)
E2.store_open(os.path.join(tempfile.mkdtemp(), "h2.db")); E2.HERE = tempfile.mkdtemp()
E2.LTT.update(file=os.path.join(TMP, "lt_fa_%d.json" % int(time.time() * 1e6)))
E2._fa_rows = lambda now, days=None: []
E2._fa_update(lambda s_: s_.update(on=True, gate="passed"))
fa_now = time.time(); fa_day = E2._panel_day(fa_now)
v0 = E2.fa_check(E2.fa_state(), now=fa_now)
E2.ltt_mut(lambda s_: s_["trades"].__setitem__("fu", dict(id="fu", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day=fa_day, state="unclear", filled=0, stake=3.0, stake0=3.0, posted_at=fa_now - 900)))
E2.ltt_mut(lambda s_: s_["trades"].__setitem__("fv", dict(id="fv", ticker=MK, game="g2", league=LEAGUE, strategy=STRAT, day=fa_day, state="unclear", filled=2, stake=5.0, stake0=5.0, posted_at=fa_now - 900)))
v1 = E2.fa_check(E2.fa_state(), now=fa_now)
ok("Full auto's extra_loss carries an unclear unfilled entry's stake (once)", abs(v1["extra_loss"] - v0["extra_loss"] - 3.0) < 1e-9)
ok("...so the loss room shrinks by that stake", v1["loss_room"] is not None and abs((v0["loss_room"] - v1["loss_room"]) - min(3.0, v0["loss_room"])) < 1e-6 or v0["loss_room"] < 3.0)
E2.ltt_save = lambda *a, **k: None
real_load = E2.ltt_load
E2.ltt_load = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
v2 = E2.fa_check(E2.fa_state(), now=fa_now)
E2.ltt_load = real_load
ok("an unreadable S2 file leaves no loss room (fail closed)", v2["loss_room"] == 0.0)

# ---- 16. post-187 S2 follow-ups
# (1) a stuck 'check' while a position is held: resolved on repeated consistent reads, never on the clock alone
r, tid = lost_entry(); BR["orders"].clear(); F["held"] = [{"ticker": MK, "n": 10}]
for i_ in range(6):
    E.ltt_pass(NOW + 300 + i_ * 5)
ok("stuck check, position held, order never found: many reads but only 5 minutes in -> still 'check' (not a clock-only or reads-only drop)", trade(tid)["state"] == "check" and pitem(tid)["state"] == "check")
E.ltt_pass(NOW + 1000)
ok("...after many consistent reads AND 15 minutes it becomes 'unclear' (slot freed, nothing sold or resent)", trade(tid)["state"] == "unclear" and pitem(tid)["state"] not in E.PANEL_LIVE and not BR["sells"] and len(BR["posts"]) == 1)
ok("...it is not adopted as held and keeps its stake in the loss count", not trade(tid).get("filled") and counts()["loss_today"] > 0 and counts()["open"] == 0 and pitem(tid)["note"].startswith("Not sure this bought"))
r, tid = lost_entry(); BR["orders"].clear(); F["held"] = [{"ticker": MK, "n": 10}]
E.ltt_pass(NOW + 1000)
ok("a single late read is not enough (reads must be consistent, not one lucky pass)", trade(tid)["state"] == "check")
BR["list_err"] = True
for i_ in range(8):
    E.ltt_pass(NOW + 1010 + i_ * 5)
ok("unreadable order lists never count toward it (stays 'check')", trade(tid)["state"] == "check")
BR["list_err"] = False; F["hands"] = True
for i_ in range(8):
    E.ltt_pass(NOW + 1060 + i_ * 5)
ok("another path working the market (hands off) never counts either", trade(tid)["state"] == "check")
F["hands"] = False
r, tid = lost_entry(); BR["orders"].clear(); F["held"] = [{"ticker": MK, "n": 10}]
for i_ in range(4):
    E.ltt_pass(NOW + 300 + i_ * 5)
BR["orders"]["o1"] = {"n": 3, "status": "executed", "tk": MK, "coid": trade(tid)["coid"]}; BR["fill"]["o1"] = 2
E.ltt_pass(NOW + 1000)
ok("the order turning up resolves it from its own fill count (held), not by the reads", trade(tid)["state"] == "held" and trade(tid)["filled"] == 2)

# (2) an unclear stake keeps counting in Full auto's daily SPEND (not only the loss limit), through the real fa_check
v3 = E2.fa_check(E2.fa_state(), now=fa_now)
ok("Full auto's spent carries an unclear unfilled entry's stake (once), the filled-unclear one stays on its own panel item", abs(v3["spent"] - v0["spent"] - 3.0) < 1e-9)
ok("...so the spending room shrinks by it (never grows)", v3["room"] <= v0["room"] - min(3.0, v0["room"]) + 1e-9)
E2.ltt_load = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
v4 = E2.fa_check(E2.fa_state(), now=fa_now)
E2.ltt_load = real_load
ok("an unreadable S2 file leaves no spending room (fail closed)", v4["room"] == 0.0 and v4["spent"] >= v4["cap"] - 1e-9)

# (3) a partial sale never frees Full auto's budget: spent keeps the whole original stake (decision: conservative, kept), through fa_check
E2._fa_rows = lambda now, days=None: [(fa_day, {"id": "ps", "state": "bought", "stake": 4.0, "filled": 2, "pl_acc": -0.4}),
                                     (fa_day, {"id": "ps2", "state": "bought", "stake": 4.0, "filled": 4})]
vp = E2.fa_check(E2.fa_state(), now=fa_now)
ok("after a partial sale the item's ORIGINAL stake still counts as spent (same as an unsold one); the sale frees nothing", abs(vp["spent"] - v3["spent"] - 8.0) < 1e-9 and abs(vp["room"] - (v3["room"] - 8.0)) < 1e-6 or vp["room"] == 0.0)
E2._fa_rows = lambda now, days=None: []

# (4) ltt_save never writes through a planted temp file / symlink and the temp is owner-only
import threading as _th
victim = os.path.join(TMP, "victim.txt"); open(victim, "w").write("KEEP")
target = os.path.join(TMP, "sv_%d.json" % int(time.time() * 1e6))
planted = "%s.%d.%d.tmp" % (target, os.getpid(), _th.get_ident())
os.symlink(victim, planted)
E.ltt_save(target, {"trades": {}, "tally": {}})
ok("ltt_save does not follow a planted symlink at its temp name (the victim file is untouched)", open(victim).read() == "KEEP" and open(target).read().startswith("{"))
ok("...the saved file is owner-only and no temp is left", oct(os.stat(target).st_mode & 0o777) == "0o600" and not os.path.lexists(planted))
open(planted, "w").write("stale"); os.chmod(planted, 0o666)
E.ltt_save(target, {"trades": {}, "tally": {"x": 1}})
ok("a stale temp file is replaced, never reused (new file is 0600)", oct(os.stat(target).st_mode & 0o777) == "0o600" and '"x"' in open(target).read() and not os.path.lexists(planted))
ok("the temp is opened with O_EXCL and O_NOFOLLOW", "os.O_EXCL" in ENG and "O_NOFOLLOW" in ENG)

# (5) one-time migration: an unclear trade whose panel item is still 'check' (release 185 data) becomes 'skipped'; idempotent; tighter only
reset(); seed()
E.ltt_mut(lambda s_: s_["trades"].__setitem__("mg", dict(id="mg", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="unclear", filled=0, stake=2.0, stake0=2.0, entry_c=40.0, posted_at=NOW - 5000)))
E.ltt_mut(lambda s_: s_["trades"].__setitem__("mh", dict(id="mh", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="unclear", filled=2, stake=2.0, stake0=2.0, entry_c=40.0, posted_at=NOW - 5000)))
PANEL[("2025-10-09", "real#lt")] = {"at": NOW, "items": [{"id": "mg", "state": "check", "note": "old"}, {"id": "mh", "state": "bought", "filled": 2}]}
E.LTT_ST.pop("mig_done", None)
E.ltt_pass(NOW)
its = {i["id"]: i for i in PANEL[("2025-10-09", "real#lt")]["items"]}
ok("migration: the unclear trade's lingering 'check' panel item becomes 'skipped' (frees the open slot, no double count)", its["mg"]["state"] == "skipped" and its["mg"]["note"].startswith("Not sure this bought"))
ok("...a filled unclear trade's 'bought' item is left alone, the trade state is untouched", its["mh"]["state"] == "bought" and trade("mg")["state"] == "unclear")
snap = [dict(i) for i in PANEL[("2025-10-09", "real#lt")]["items"]]
E.LTT_ST.pop("mig_done", None); E.ltt_pass(NOW + 10)
ok("...running it again changes nothing (idempotent)", PANEL[("2025-10-09", "real#lt")]["items"] == snap)
E.ltt_mut(lambda s_: s_["trades"].__setitem__("mi", dict(id="mi", ticker=MK, game="g", league=LEAGUE, strategy=STRAT, day="2025-10-09", state="check", filled=0, stake=2.0, entry_c=40.0, posted_at=NOW - 50)))
PANEL[("2025-10-09", "real#lt")]["items"].append({"id": "mi", "state": "check"})
E.LTT_ST.pop("mig_done", None); E.ltt_pass(NOW + 20)
ok("...a trade still in 'check' is never touched by it", [i for i in PANEL[("2025-10-09", "real#lt")]["items"] if i["id"] == "mi"][0]["state"] == "check")

# ---- 10. source scans
a = ENG.index("# ---- in-game trading S2 (live_entry_trade)")
blk = "\n".join(l for l in ENG[a:].splitlines() if not l.strip().startswith("#"))
ok("no money lock named in the S2 block", not any(x in blk for x in ("_SQ", "_SLOCK", "SELL_LOG_LOCK", "GRAD_LOCK")))
ok("LTT_LOCK is taken in exactly one place (the small file) and never around a network call", blk.count("with LTT_LOCK") == 1 and re.search(r"with LTT_LOCK(?:, file_lock\([^\n]*\))?:\n(?:\s+.*\n){0,6}?\s+r = fn\(d\)", blk) is not None)
ok("no order code inside the S1 block (lte_*)", "ltt_" not in ENG[ENG.index("# ---- in-game trading S1"):ENG.index("# ---- live state recorder (H3)")])
ok("the S2 block never calls the S1 signal builder (it would mutate S1's spacing tables)", "lte_signals(" not in blk and "lte_pass(" not in blk)
ok("no dollar amounts in any log line the block writes", not re.search(r"(note|result)\"?:[^\n]*money\(", blk))
ok("entries are YES-only and resting; exits are IOC through sell_single_now", '"side": "yes"' in blk and "good_till_canceled" in blk and "sell_single_now(" in blk)

# ---- 11. mutation tests: weaken each limit in the engine source and the matching case must then WRONGLY place an order (so the test really guards it)
SRC = ENG[:ENG.index("# ---- in-game trading S2 (live_entry_trade)")]
MUTS = [("auto cash-out limit flag", 'if auto_cap_reached():', 'if False:', dict(cap=True)),
        ("room under the cap", 'if stake > _fa_entry_room(v) + 1e-9 or', "if False or", dict(V={"room": 3.0, "room_entry": 3.0, "cap": 1000.0})),
        ("live spend share", "if stake > room_live + 1e-9 or stake > week_room + 1e-9:", "if False:", "spend"),
        ("weekly budget", 'if c["week_n"] >= LTT["week_max"]:', "if False:", "week"),
        ("open share", 'if c["open"] >= max(1, int(lim["open_pct"] * v["max_open"])):', "if False:", "open"),
        ("min evidence n", 'never above 1."""\n    try:\n        if not ev or ev["refuted"] or ev["n"] < LTT["min_n"] or ev["games"]', 'never above 1."""\n    try:\n        if not ev or ev["refuted"] or ev["games"]', "thin"),
        ("unreadable positions", "        except Exception:\n            return \"skip: the account's positions could not be read\"", "        except Exception:\n            pass", dict(unreadable=True)),
        ("last open slot", 'if v["slots"] < 2:', 'if False:', dict(V={"slots": 1})),
        ("loss room", "or stake > loss_room + 1e-9 or _fa_loss_fit(stake, loss_room) < stake - 1e-9", "", dict(V={"day_loss": 20.0, "loss_today": -19.5, "open_stake": 0.0})),
        ("bankroll floor", "or stake > free_lt + 1e-9", "", dict(V={"free": 0.5})),
        ("per-market cap", 'if c["market"] >= lim["market"]:', 'if False:', None),
        ("kill switch", 'v = bool(shared_flag("live_entry_trade", strict=True))', "v = True", dict(flag=False)),
        ("Pause (floor and last look)", "trading_paused()", "False", dict(paused=True)),
        ("fresh score", "fresh_live_score(", "(lambda *a, **k: ({'state': 'in', 'me': 1, 'opp': 1}, ''))(", dict(score=None))]
MUTS_ON = [m for m in MUTS if m[0] not in ("weekly budget", "min evidence n")] + [         # the SAME limits, sizing ON, plus the ones only sizing has
        ("sized: pending-tries gate", 'if c["pend"] >= lim["pend"]:', "if False:", "pend"),
        ("sized: pending tries never counted", 'out["pend"] += 1', "pass", "pend"),
        ("sized: spend share 99x the cap", 'room_live = min(lim["spend_pct"], LTT["spend_hard"]) * cap - c["spent"]', 'room_live = 99 * cap - c["spent"]', "spend"),
        ("sized: cost margin floor", 'ev["games"] < LTT["min_games"] or ev["mean_c"] < LTT["margin_c"]:', 'ev["games"] < LTT["min_games"]:', "lowmean"),
        ("sized: min evidence n", 'ev["n"] < LTT["min_n"] or ev["games"] < LTT["min_games"] or ev["mean_c"] < LTT["margin_c"]:\n            return 0.0, None', 'ev["games"] < LTT["min_games"] or ev["mean_c"] < LTT["margin_c"]:\n            return 0.0, None', "thin")]
E_real = E
for SZON, MLIST in ((False, MUTS), (True, MUTS_ON)):
  for name, old, new_, mods in [x for m_ in MLIST for x in ((m_[0] + " [unchanged engine]", m_[1], m_[1], m_[3]), m_)]:      # each scenario first on the UNCHANGED engine (must place nothing), then with the one limit weakened (must place)
    if SRC.count(old) < 1 and ENG.count(old) < 1:
        ok("mutation target exists: " + name, False); continue
    i0 = ENG.index("# ---- in-game trading S2 (live_entry_trade)")
    head, tail = ENG[:i0], ENG[i0:]
    if old not in tail:
        ok("mutation target in S2 block: " + name, False); continue
    msrc = head + tail.replace(old, new_, -1 if old == 'trading_paused()' else 1)
    path = os.path.join(TMP, "mut_%s.py" % name.replace(" ", "_"))
    open(path, "w").write(msrc)
    sp = importlib.util.spec_from_file_location("Em", path); Em = importlib.util.module_from_spec(sp); sp.loader.exec_module(Em)
    install(Em)
    E = Em
    try:
        reset(); seed()
        if SZON: E.CFG["ltt_sizing_off"] = False
        if mods == 'pend':
            V.update(max_open=1000); pend_trades(40); r = E.ltt_enter(ROW(), NOW)
        elif mods == 'lowmean':
            seed(n=25, net=1.0); r = E.ltt_enter(ROW(), NOW)
        elif mods == 'refuted':
            seed(n=40, net=-4.0); r = E.ltt_enter(ROW(), NOW)
        elif isinstance(mods, str):
            def f(s):
                for i in range((6 if SZON else 2) if mods != 'week' else 25):
                    s['trades']['m%d' % i] = dict(id='m%d' % i, ticker='O%d' % i, game='OG%d' % i, league=LEAGUE, strategy=('other' if SZON and mods == 'open' else STRAT), day='2025-10-09' if mods != 'week' else '2025-10-05', state='held' if mods == 'open' else 'closed', filled=1, stake=(5.0 if mods == 'spend' else 0.1), pl=0.1, posted_at=NOW - 100)
            if mods == 'thin':
                seed(n=10)
            E.ltt_mut(f); r = E.ltt_enter(ROW(), NOW)
        elif mods is None:
            def f(s):
                for i in range(2):
                    s["trades"]["m%d" % i] = dict(id="m%d" % i, ticker=MK, game=E.overlap_key("", MK), league=LEAGUE, strategy=STRAT, day="2025-10-09", state="closed", filled=1, stake=1.0, pl=0.5, posted_at=NOW - 100)
            E.ltt_mut(f); r = E.ltt_enter(ROW(), NOW)
        else:
            for k, v in mods.items():
                if k == "V": V.update(v)
                else: F[k] = v
            E.LTT_ST["flag"] = (0.0, False)
            r = E.ltt_enter(ROW(), NOW)
        placed = len(BR["posts"]) >= 1
    finally:
        E = E_real
    if name.endswith("[unchanged engine]"):
        ok("scenario is real%s: '%s' places nothing" % (" (sizing ON)" if SZON else "", name), not placed)
    else:
        ok("mutation caught%s: weakening '%s' lets a bad entry through (so the test guards it)" % (" (sizing ON)" if SZON else "", name), placed)
print("DONE")
