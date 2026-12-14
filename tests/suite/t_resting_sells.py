# CHECK: group=engine
# Resting take-profit sells on singles (switch `resting_take_profit`, module rts_*). A resting sell is a plain ASK (Kalshi only allows reduce-only on fill-at-once
# orders), so a bug could OPEN the opposite bet; this checks every fence against a fake broker: one waiting ask per held single, size never above the whole
# contracts held, a fresh positions + waiting-orders read before every placement, price above cost and fees, post_only / expiry / cancel_on_pause on the wire,
# the legacy "buy NO" fallback blocked, Pause / the switch / stale score / position gone / expiry all take it down, another seller cancels it first, a restart
# adopts or cancels orphans, an unclear order is "check" and never resent, a NO position trips the module, fills are counted once, and the combo probe is ONE
# fail-closed try that records Kalshi's exact answer. Then MUTANTS: the engine source is broken one guard at a time and the same scenarios must FAIL.
# No real network, no real Kalshi.
import os, re, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG_PATH = "wahome/engine.py"
ENG = open(ENG_PATH, encoding="utf-8").read()
TMP = tempfile.mkdtemp()
T = "KXNBAGAME-26NOV19NYKMIN-NYK"
T2 = "KXNBAGAME-26NOV19BOSMIA-BOS"
COMBO = "KXMVECROSSCATEGORY-26NOV19ABC"
_n = [0]


def load(src, tag):
    p = os.path.join(TMP, "eng_%s.py" % tag)
    open(p, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location("E_" + tag, p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def build(E):
    """A fresh fake world on engine module E. Returns (BR broker state, F knobs, LOG list, reset fn)."""
    BR, F, LOG = {}, {}, []
    REAL_LOG, REAL_SOLD, REAL_LIM = E.log_decision, E.sold_today, E.auto_cap_limit
    REALS_BOX = [(REAL_LOG, REAL_SOLD, REAL_LIM)]

    def reset():
        _n[0] += 1
        BR.clear(); BR.update(_real=REALS_BOX[0], orders={}, posts=[], cancels=[], sells=[], post_err=None, cancel_err=None, list_err=False, fill={}, list_hide=False)
        F.clear(); F.update(flag=True, paused=False, can=True, cool=0, lim=5, sold=0, restr=False, hold=False, unsure=False, hands=False, manual=False, own=False,
                            selfsell=set(), iced=False, score={"state": "in"}, book={"bid": 0.50, "ask": 0.52}, brk=False, pos_err=False,
                            held=[{"ticker": T, "position_fp": "5.00", "market_exposure_dollars": "2.00"}])
        LOG.clear()
        E.RTS.update(file=os.path.join(TMP, "rts_%d.json" % _n[0]), share=1.1, place_gap=0.0, size=1, max_live=3, retry_s=0.0, probe=False, scan_every=0.0)
        E.LTT.update(file=os.path.join(TMP, "ltt_%d.json" % _n[0]))
        E.RTS_ST.update(flag=(0.0, False), errors=0, err_by={}, last=0.0, last_scan=0.0, last_place=0.0, last_recon=0.0, booted=False, tried={}, yielded={},
                        logged={}, pos_ok=time.time(), bad_logged=False, last_probe=0.0, last_trip=0.0)
        E.SINGLE_RESTING.update(at=0, t=set())
        E.CFG["resting_all_off"] = True; E.RTS_ST["all_flag"] = (0.0, False)     # these scenarios pin the OLD behaviour (switch resting_all_off OFF = byte-identical); the new path is t_resting_all
        E.CFG["auto_sell"] = True                                            # Auto cash-out on (the waiting sells need it)
        E.CFG["ltt_sizing_off"] = True; E.SZ_ST["rts"] = (0.0, None)          # these scenarios pin the OLD fixed shares; the evidence sizing has its own test (t_ltt_sizing)
    reset.__doc__ = None

    def kalshi_send(method, path, body=None, params=None):
        params = params or {}
        if method == "POST":
            assert path == E.ORDERS_V2, path
            if BR["post_err"]:
                raise BR["post_err"]
            BR["posts"].append(dict(body))
            oid = "o%d" % len(BR["posts"])
            BR["orders"][oid] = {"n": float(body["count"]), "status": "resting", "tk": body["ticker"], "coid": body.get("client_order_id"), "px": body.get("price")}
            return {"order": {"order_id": oid, "fill_count_fp": "0.00", "remaining_count_fp": body["count"], "status": "resting"}}
        if method == "DELETE":
            if BR["cancel_err"]:
                raise BR["cancel_err"]
            oid = path.rsplit("/", 1)[-1]
            BR["cancels"].append(oid)
            if BR["orders"][oid]["status"] == "resting":
                BR["orders"][oid]["status"] = "canceled"
            return {}
        if method == "GET" and re.fullmatch(r"/portfolio/orders/[^/]+", path):
            oid = path.rsplit("/", 1)[-1]
            o = BR["orders"][oid]
            f = BR["fill"].get(oid, 0)
            if f >= o["n"]:
                o["status"] = "executed"
            r = {"order_id": oid, "status": o["status"], "fill_count_fp": "%.2f" % f}
            if o.get("px") and not BR.get("no_price"):
                r["yes_price_dollars"] = o["px"]
            return {"order": r}
        if method == "GET" and path == "/portfolio/orders":
            if BR["list_err"]:
                raise RuntimeError("orders unreadable")
            rows = []
            for k, v in BR["orders"].items():
                if params.get("ticker") and v["tk"] != params["ticker"]:
                    continue
                if params.get("status") == "resting" and v["status"] != "resting":
                    continue
                rows.append({"order_id": k, "ticker": v["tk"], "status": v["status"], "client_order_id": None if BR["list_hide"] else v["coid"],
                             "fill_count_fp": "%.2f" % BR["fill"].get(k, 0),
                             **({"yes_price_dollars": v["px"]} if v.get("px") and not BR.get("no_price") and not BR.get("no_list_price") else {})})
            return {"orders": rows, "cursor": ""}
        raise AssertionError("unexpected call %s %s" % (method, path))

    def positions():
        if F["pos_err"]:
            raise RuntimeError("positions unreadable")
        return [dict(h) for h in F["held"]]

    E.kalshi_send = kalshi_send
    E._positions_strict = positions
    E.shared_flag = lambda key, default=True, strict=False: F["flag"] if key == "resting_take_profit" else True
    E.trading_paused = lambda: F["paused"]
    E.can_trade = lambda: F["can"]
    E.acct_cooldown_left = lambda now=None: F["cool"]
    E.auto_cap_limit = lambda v=None: F["lim"]
    E.sold_today = lambda: F["sold"]
    E.restriction_holding = lambda scope="buy": F["restr"]
    E.hold_refusal = lambda scope="buy", strict=False: (F["hold"], "held")
    E.order_unsure = lambda t: F["unsure"]
    E.hands_off = lambda t: F["hands"]
    E.manual_selling = lambda t: F["manual"]
    E.self_sell_set = lambda: set(F["selfsell"])
    E.is_own = lambda t: F["own"]
    E.fs_iced = lambda t, hold=None: F["iced"]
    E.resting_sells = lambda: set()
    E.fresh_live_score = lambda tk, side, now=None, loose=False: (dict(F["score"]), "") if F["score"] else (None, "no score feed")
    E.at_break = lambda sc: F["brk"]
    E.book_depth = lambda tk, max_age=60: dict(F["book"]) if F["book"] else None
    E.log_decision = lambda rec: LOG.append(dict(rec))
    E.console_note = lambda msg: None
    E.MINE.setdefault("selling", set())
    BR["_real"] = (REAL_LOG, REAL_SOLD, REAL_LIM)
    return BR, F, LOG, reset


def sold_logs(LOG):
    return [r for r in LOG if r.get("result") == "sold"]


def scenarios(E, label, real):
    """Runs every scenario on engine E; returns {property: bool}. `real` only changes how a failure prints (mutants are expected to fail)."""
    BR, F, LOG, reset = build(E)
    REALS = BR["_real"]
    E.store_open(os.path.join(TMP, "h_%s.db" % label))
    R = {}

    # ---- the happy path: one ask, right shape, marker, no reduce_only, V2 body
    reset()
    got = E.rts_place(T, time.time())
    R["place_ok"] = got == "placed" and len(BR["posts"]) == 1
    b = BR["posts"][0] if BR["posts"] else {}
    R["body_shape"] = (b.get("side") == "ask" and b.get("count") == "1.00" and b.get("price") == "0.5200" and b.get("post_only") is True
                       and b.get("time_in_force") == "good_till_canceled" and b.get("cancel_order_on_pause") is True and "reduce_only" not in b
                       and str(b.get("client_order_id", "")).startswith("rts-") and b.get("expiration_time", 0) > time.time())
    st = E.rts_load()
    R["marker_state"] = len(st["orders"]) == 1 and list(st["orders"].values())[0]["state"] == "resting" and list(st["orders"].values())[0]["oid"] == "o1"
    wire = E.order_v2_body(E.order_intent(dict(b)))
    R["wire_body"] = wire.get("side") == "ask" and wire.get("post_only") is True and wire.get("cancel_order_on_pause") is True and "reduce_only" not in wire
    R["legacy_blocked"] = E.order_legacy_body(E.order_intent(dict(b))) is None
    R["old_body_same"] = "cancel_order_on_pause" not in E.order_v2_body(E.order_intent({"ticker": T, "side": "bid", "price": "0.4000", "count": "1.00"}))

    # ---- double-sell guard: ANY waiting order on the market (even Pete's own) stops us; a second ask on the same market is never sent
    reset()
    BR["orders"]["x1"] = {"n": 2.0, "status": "resting", "tk": T, "coid": "pete-own"}
    E.rts_place(T, time.time())
    R["dbl_other"] = len(BR["posts"]) == 0
    reset()
    E.rts_place(T, time.time())
    E.RTS_ST["last_place"] = 0.0
    E.rts_place(T, time.time())
    R["dbl_ours"] = len(BR["posts"]) == 1
    reset()
    BR["list_err"] = True
    E.rts_place(T, time.time())
    R["orders_unreadable"] = len(BR["posts"]) == 0

    # ---- size never above the whole contracts held; a NO holding or fractional/zero holding places nothing
    reset()
    E.RTS["size"] = 3
    F["held"][0]["position_fp"] = "2.00"
    F["held"][0]["market_exposure_dollars"] = "0.80"
    E.rts_place(T, time.time())
    R["size_cap"] = len(BR["posts"]) == 1 and BR["posts"][0]["count"] == "2.00"
    reset()
    F["held"][0]["position_fp"] = "0.60"
    E.rts_place(T, time.time())
    R["size_frac"] = len(BR["posts"]) == 0
    reset()
    F["held"][0]["position_fp"] = "-4.00"
    E.rts_place(T, time.time())
    R["size_no_side"] = len(BR["posts"]) == 0
    reset()
    F["pos_err"] = True
    E.rts_place(T, time.time())
    R["pos_unreadable"] = len(BR["posts"]) == 0
    reset()
    F["held"][0]["market_exposure_dollars"] = "0"
    E.rts_place(T, time.time())
    R["cost_unknown"] = len(BR["posts"]) == 0

    # ---- price: above cost + both fees + margin (never at a loss); too-high cost = nothing
    reset()
    F["held"][0]["market_exposure_dollars"] = "4.50"      # 90c each
    F["book"] = {"bid": 0.88, "ask": 0.90}
    E.rts_place(T, time.time())
    p = float(BR["posts"][0]["price"]) if BR["posts"] else 0
    R["price_clears_cost"] = bool(BR["posts"]) and p - E.single_fee(p, 1) >= 0.90 + E.single_fee(0.90, 1) + 0.03 - 1e-9
    reset()
    F["held"][0]["market_exposure_dollars"] = "4.95"      # 99c each: nothing under 99c can clear it
    F["book"] = {"bid": 0.97, "ask": 0.98}
    E.rts_place(T, time.time())
    R["price_none"] = len(BR["posts"]) == 0

    # ---- every floor
    for name, knob, val in (("floor_paused", "paused", True), ("floor_cant", "can", False), ("floor_cool", "cool", 30), ("floor_restr", "restr", True),
                            ("floor_hold", "hold", True), ("floor_unsure", "unsure", True), ("floor_hands", "hands", True), ("floor_manual", "manual", True),
                            ("floor_own", "own", True), ("floor_iced", "iced", True), ("floor_flag", "flag", False), ("floor_nofeed", "score", None),
                            ("floor_break_state", "score", {"state": "post"})):
        reset()
        E.RTS_ST["flag"] = (0.0, False)
        F[knob] = val
        E.rts_place(T, time.time())
        R[name] = len(BR["posts"]) == 0
    # ---- sizing ON: the floors are read AGAIN under the placement lock (something flips between the first look and the lock)
    reset(); E.CFG["ltt_sizing_off"] = False; E.SZ_ST["rts"] = (0.0, None)
    real_bucket = E.rts_bucket; E.rts_bucket = lambda tk_: 0.0       # in the day-one share
    real_floors, seen = E.rts_floors, [0]
    def flip(tk_, now_, d_):
        seen[0] += 1
        if seen[0] >= 2:
            F["paused"] = True                              # Pause lands right after the first look
        return real_floors(tk_, now_, d_)
    E.rts_floors = flip
    try:
        E.rts_place(T, time.time())
    finally:
        E.rts_floors = real_floors
    R["sized_floor_recheck"] = len(BR["posts"]) == 0
    reset(); E.CFG["ltt_sizing_off"] = False; E.SZ_ST["rts"] = (0.0, None)
    R["sized_day_one_places"] = E.rts_place(T, time.time()) == "placed" and len(BR["posts"]) == 1 and BR["posts"][0].get("count") == "1.00"
    E.rts_bucket = real_bucket
    reset()
    F["selfsell"] = {T}
    E.rts_place(T, time.time())
    R["floor_selfsell"] = len(BR["posts"]) == 0
    reset()
    F["book"] = {"bid": 0.50, "ask": None}
    E.rts_place(T, time.time())
    R["floor_onesided"] = len(BR["posts"]) == 0
    reset()
    E.rts_place(COMBO, time.time())
    R["floor_combo"] = len(BR["posts"]) == 0
    reset()
    E.RTS["share"] = 0.0
    E.rts_place(T, time.time())
    R["floor_share"] = len(BR["posts"]) == 0
    reset()
    F["lim"], F["sold"] = 5, 5
    E.rts_place(T, time.time())
    R["cap_used"] = len(BR["posts"]) == 0
    reset()
    F["lim"], F["sold"] = 6, 3          # room for one waiting ask (a third of the cap stays free for protective sells): ours uses it
    E.rts_place(T, time.time())
    E.RTS_ST["last_place"] = 0.0
    F["held"].append({"ticker": T2, "position_fp": "3.00", "market_exposure_dollars": "1.00"})
    E.rts_place(T2, time.time())
    R["cap_counts_waiting"] = len(BR["posts"]) == 1
    reset()
    F["lim"], F["sold"] = 5, 4          # only the protective sells' share is left: nothing waits
    E.rts_place(T, time.time())
    R["headroom_kept"] = len(BR["posts"]) == 0
    reset()
    F["lim"], F["sold"] = 3, 1          # a small cap: still one slot kept free (max(1, ceil(cap / 3)))
    E.rts_place(T, time.time())
    E.RTS_ST["last_place"] = 0.0
    F["held"].append({"ticker": T2, "position_fp": "3.00", "market_exposure_dollars": "1.00"})
    E.rts_place(T2, time.time())
    R["headroom_small_cap"] = len(BR["posts"]) == 1
    reset()
    F["lim"], F["sold"] = None, 500     # Unlimited is unaffected
    E.rts_place(T, time.time())
    R["headroom_unlimited"] = len(BR["posts"]) == 1
    reset()
    E.CFG["auto_sell"] = False          # Auto cash-out off: no waiting sell is placed
    E.rts_place(T, time.time())
    R["auto_sell_off_blocks"] = len(BR["posts"]) == 0
    E.CFG["auto_sell"] = True
    reset()
    E.RTS["max_live"] = 1
    F["held"].append({"ticker": T2, "position_fp": "3.00", "market_exposure_dollars": "1.00"})
    E.rts_place(T, time.time())
    E.RTS_ST["last_place"] = 0.0
    E.rts_place(T2, time.time())
    R["max_live"] = len(BR["posts"]) == 1
    reset()
    E.rts_mut(lambda d: d.__setitem__("tripped", "test"))
    E.rts_place(T, time.time())
    R["tripped_blocks"] = len(BR["posts"]) == 0

    # ---- outcomes: refused = nothing placed; unclear = check, never resent, counted
    reset()
    BR["post_err"] = E.KalshiRefused("no", 400, "x")
    got = E.rts_place(T, time.time())
    st = E.rts_load()
    R["refused_clean"] = "refused" in got and list(st["orders"].values())[0]["state"] == "none" and not E.rts_state_live(st)
    reset()
    BR["post_err"] = E.OrderUnknown("Timeout")
    E.rts_place(T, time.time())
    st = E.rts_load()
    cs = [r for r in LOG if r.get("result") == "check"]
    R["unknown_check"] = list(st["orders"].values())[0]["state"] == "check" and len(cs) == 1
    BR["post_err"] = None
    E.RTS_ST["last_place"] = 0.0
    n_before = len(BR["posts"])
    E.rts_pass(time.time())
    R["unknown_not_resent"] = len(BR["posts"]) == n_before

    # ---- lifecycle through the loop: place, Pause cancels, kill switch cancels, expiry, stale score, position gone
    def live_one():
        reset()
        E.rts_pass(time.time())
        return list(E.rts_state_live(E.rts_load()).items())

    lv = live_one()
    R["pass_places"] = len(lv) == 1 and len(BR["posts"]) == 1
    F["paused"] = True
    E.rts_pass(time.time())
    R["pause_cancels"] = BR["cancels"] == ["o1"] and not E.rts_state_live(E.rts_load())
    live_one()
    E.RTS_ST["flag"] = (0.0, False)
    F["flag"] = False
    E.rts_pass(time.time())
    R["kill_cancels"] = BR["cancels"] == ["o1"] and not E.rts_state_live(E.rts_load())
    R["kill_no_new"] = len(BR["posts"]) == 1
    live_one()
    E.rts_pass(time.time() + 5000)
    R["expiry_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    F["score"] = None
    E.rts_pass(time.time())
    R["stale_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    F["score"] = {"state": "post"}
    E.rts_pass(time.time())
    R["gameover_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    F["held"] = []
    E.rts_pass(time.time())
    R["posgone_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    F["held"][0]["position_fp"] = "0.00"
    F["held"] = [{"ticker": T, "position_fp": "0.50", "market_exposure_dollars": "0.20"}]
    E.rts_pass(time.time())
    R["possmall_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    F["pos_err"] = True
    E.rts_pass(time.time())
    R["posunread_fresh_keeps"] = BR["cancels"] == []
    E.RTS_ST["pos_ok"] = time.time() - 600
    E.rts_pass(time.time())
    R["posunread_stale_cancels"] = BR["cancels"] == ["o1"]

    # ---- the opposite-bet alarm
    live_one()
    F["held"] = [{"ticker": T, "position_fp": "-1.00", "market_exposure_dollars": "0.50"}]
    E.rts_pass(time.time())
    st = E.rts_load()
    R["trip_no_position"] = bool(st.get("tripped")) and BR["cancels"] == ["o1"]
    F["held"] = [{"ticker": T, "position_fp": "5.00", "market_exposure_dollars": "2.00"}]
    E.RTS_ST["last_place"] = 0.0
    n = len(BR["posts"])
    E.rts_pass(time.time())
    R["trip_stays"] = len(BR["posts"]) == n

    # ---- fills are counted once (and partial fills as they come)
    live_one()
    BR["fill"]["o1"] = 1.0
    E.rts_pass(time.time())
    E.rts_pass(time.time())
    s = sold_logs(LOG)
    R["fill_logged_once"] = len(s) == 1 and s[0].get("by") == "resting" and E.rts_load()["orders"][list(E.rts_load()["orders"])[0]]["state"] == "filled"
    rows = E.store_rows("select event from resting_sell_log where event='fill'")
    R["fill_recorded"] = len(rows) == 1
    reset()
    E.RTS["size"] = 4
    E.rts_pass(time.time())
    BR["fill"]["o1"] = 1.0
    E.rts_pass(time.time())
    BR["fill"]["o1"] = 3.0
    E.rts_pass(time.time())
    R["partial_counts"] = len(sold_logs(LOG)) == 2 and abs(sum(r["offer"] for r in sold_logs(LOG)) - 3 * 0.52) < 1e-6

    # ---- the cap from the other side: other sellers use it up while ours waits -> ours comes down; and a real fill row feeds the real daily-cap counter
    live_one()
    F["lim"], F["sold"] = 6, 3
    E.rts_pass(time.time())
    R["cap_ok_keeps"] = BR["cancels"] == []
    F["sold"] = 4                        # the protective sells' share is being used: ours comes down
    E.rts_pass(time.time())
    R["cap_overrun_cancels"] = BR["cancels"] == ["o1"]
    live_one()
    E.CFG["auto_sell"] = False           # Auto cash-out turned off while ours waits: it comes down
    E.rts_pass(time.time())
    R["auto_sell_off_cancels"] = BR["cancels"] == ["o1"]
    E.CFG["auto_sell"] = True
    live_one()
    rl, rs, rlim = REALS
    E.log_decision, E.sold_today, E.auto_cap_limit = rl, rs, rlim
    E.SELL_LOG = os.path.join(TMP, "sells_%s.jsonl" % label)
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    before = E.sold_today()
    BR["fill"]["o1"] = 1.0
    E.rts_pass(time.time())
    R["real_cap_counts_fill"] = E.sold_today() == before + 1
    E.log_decision = lambda rec: LOG.append(dict(rec))
    E.sold_today = lambda: F["sold"]
    E.auto_cap_limit = lambda v=None: F["lim"]

    # ---- restart reconcile: an order of ours the state does not know is cancelled; one it does know is adopted; Pete's own order is never touched
    reset()
    BR["orders"]["z1"] = {"n": 1.0, "status": "resting", "tk": T, "coid": "rts-111-orphan"}
    BR["orders"]["z2"] = {"n": 1.0, "status": "resting", "tk": T2, "coid": "pete-hand-order"}
    E.RTS["share"] = 0.0
    E.rts_pass(time.time())
    R["recon_orphan_cancel"] = "z1" in BR["cancels"]
    R["recon_leaves_pete"] = "z2" not in BR["cancels"] and BR["orders"]["z2"]["status"] == "resting"
    reset()
    now = time.time()
    BR["orders"]["a1"] = {"n": 1.0, "status": "resting", "tk": T, "coid": "rts-222-known"}
    E.rts_mut(lambda d: d["orders"].__setitem__("rts-222-known", {"tk": T, "state": "posting", "n": 1, "price": 0.52, "posted_at": now, "exp": now + 900, "filled": 0.0, "oid": "", "cost_each": 0.4}))
    E.RTS["share"] = 0.0
    E.rts_pass(now)
    tr = E.rts_load()["orders"]["rts-222-known"]
    R["recon_adopts"] = tr["state"] == "resting" and tr["oid"] == "a1" and BR["cancels"] == []
    reset()                                  # a state entry Kalshi no longer lists, filled meanwhile (lost while the app was down)
    BR["orders"]["b1"] = {"n": 1.0, "status": "executed", "tk": T, "coid": "rts-333-gone"}
    BR["fill"]["b1"] = 1.0
    E.rts_mut(lambda d: d["orders"].__setitem__("rts-333-gone", {"tk": T, "state": "resting", "n": 1, "price": 0.52, "posted_at": now, "exp": now + 900, "filled": 0.0, "oid": "b1", "cost_each": 0.4}))
    E.RTS["share"] = 0.0
    E.rts_pass(now)
    R["recon_fill_found"] = len(sold_logs(LOG)) == 1 and E.rts_load()["orders"]["rts-333-gone"]["state"] == "filled"

    # ---- another seller cancels ours first (sell_single_now); an unconfirmed cancel blocks the sale
    live_one()
    sells = []
    orig = E.kalshi_send

    def ks(method, path, body=None, params=None):
        if method == "POST" and path == "/portfolio/orders":
            sells.append((len(BR["cancels"]), dict(body)))
            return {"order": {"fill_count_fp": "1", "status": "executed"}}
        return orig(method, path, body, params)
    E.kalshi_send = ks
    got, err = E.sell_single_now(T, "yes", 1, 0.55)
    R["yield_cancels_first"] = got == 1 and err is None and len(sells) == 1 and sells[0][0] == 1 and BR["orders"]["o1"]["status"] == "canceled"
    E.kalshi_send = orig
    live_one()
    BR["cancel_err"] = E.OrderUnknown("Timeout")
    BR["orders"]["o1"]["status"] = "resting"
    E.kalshi_send = ks
    sells.clear()
    got, err = E.sell_single_now(T, "yes", 1, 0.55)
    R["yield_blocks_unconfirmed"] = got == 0 and bool(err) and not sells
    E.kalshi_send = orig
    E.RTS_ST["yielded"].clear()

    # ---- smart sell's own view: our asks do not hide the market from it
    reset()
    BR["orders"]["s1"] = {"n": 1.0, "status": "resting", "tk": T, "coid": "rts-1-x"}
    orig_send = E.kalshi_send
    E.kalshi_send = lambda m, p, body=None, params=None: {"orders": [{"ticker": T, "client_order_id": "rts-1-x", "action": "sell"}, {"ticker": T2, "client_order_id": "pete", "action": "sell"}]} if m == "GET" and p == "/portfolio/orders" else orig_send(m, p, body, params)
    E.SINGLE_RESTING["at"] = 0
    seen = E.resting_single_sells()
    E.kalshi_send = orig_send
    R["smart_sell_sees_only_others"] = seen == {T2}

    # ---- yield asks KALSHI, not just the state file (the state may live on another device); a read failure holds the sale; a cross-process lock
    reset()
    BR["orders"]["y1"] = {"n": 1.0, "status": "resting", "tk": T, "coid": "rts-999-elsewhere", "px": "0.5500"}
    orig = E.kalshi_send
    sells2 = []

    def ks2(method, path, body=None, params=None):
        if method == "POST" and path == "/portfolio/orders":
            sells2.append(len(BR["cancels"]))
            return {"order": {"fill_count_fp": "1", "status": "executed"}}
        return orig(method, path, body, params)
    E.kalshi_send = ks2
    got, err = E.sell_single_now(T, "yes", 1, 0.55)
    R["yield_state_elsewhere"] = got == 1 and sells2 == [1] and BR["orders"]["y1"]["status"] == "canceled"
    reset()
    BR["list_err"] = True
    sells2.clear()
    got, err = E.sell_single_now(T, "yes", 1, 0.55)
    R["yield_read_fails_closed"] = got == 0 and bool(err) and not sells2
    reset()
    BR["orders"]["y2"] = {"n": 1.0, "status": "resting", "tk": T, "coid": "pete-own-order"}
    sells2.clear()
    got, err = E.sell_single_now(T, "yes", 1, 0.55)
    R["yield_leaves_others"] = got == 1 and BR["cancels"] == [] and len(sells2) == 1
    E.kalshi_send = orig
    reset()
    import threading
    done = []
    held = E.file_lock(E.rts_path())
    held.__enter__()
    th = threading.Thread(target=lambda: (E.rts_yield(T), done.append(1)))
    th.start()
    time.sleep(0.6)
    blocked = not done
    held.__exit__(None, None, None)
    th.join(5)
    R["lock_is_cross_process"] = blocked and bool(done)

    # ---- an unclear ("check") order is treated as waiting: the reconcile runs at once and takes it down
    reset()
    E.RTS_ST["booted"], E.RTS_ST["last_recon"] = True, time.time()
    BR["post_err"] = E.OrderUnknown("Timeout")
    E.rts_place(T, time.time())
    BR["post_err"] = None
    coid = list(E.rts_load()["orders"])[0]
    BR["orders"]["k1"] = {"n": 1.0, "status": "resting", "tk": T, "coid": coid, "px": "0.5200"}
    E.rts_pass(time.time())
    R["check_reconciles_now"] = "k1" in BR["cancels"]

    # ---- an adopted (orphan) order's fill carries Kalshi's real price; unknown price is flagged but still counted by the cap
    def orphan_fill(no_price):
        nlp = BR.get("no_list_price")
        reset()
        BR["no_list_price"] = nlp
        BR["no_price"] = no_price
        BR["orders"]["f1"] = {"n": 2.0, "status": "resting", "tk": T, "coid": "rts-555-orphan", "px": "0.6100"}
        BR["fill"]["f1"] = 1.0
        E.RTS["share"] = 0.0
        E.rts_pass(time.time())
        return sold_logs(LOG)
    sl = orphan_fill(False)
    R["orphan_fill_price"] = len(sl) >= 1 and abs(sl[0]["offer"] - 0.61) < 1e-6 and not sl[0].get("price_unknown")
    BR["no_list_price"] = True
    sl = orphan_fill(False)
    R["orphan_fill_price_from_order_read"] = len(sl) >= 1 and abs(sl[0]["offer"] - 0.61) < 1e-6
    sl = orphan_fill(True)
    R["orphan_fill_unknown_counted"] = len(sl) >= 1 and sl[0].get("price_unknown") is True and sl[0]["result"] == "sold"

    # ---- the combo probe: ONE tiny try, the exact answer recorded, fail closed, never again
    def probe_world():
        reset()
        E.RTS["probe"] = True
        F["held"] = [{"ticker": COMBO, "position_fp": "3.00", "market_exposure_dollars": "0.60"}]
        E.RTS_ST["flag"] = (0.0, False)
    probe_world()
    E.rts_pass(time.time())
    pr = E.store_rows("select step, ok from resting_sell_probe order by id")
    R["probe_once_accepted"] = len(BR["posts"]) == 1 and BR["posts"][0]["ticker"] == COMBO and BR["posts"][0]["price"] == "0.9900" and BR["posts"][0]["count"] == "1.00" \
        and [x["step"] for x in pr][-2:] == ["place", "cancel"] and BR["cancels"] == ["o1"]
    n = len(BR["posts"])
    E.RTS_ST["last_probe"] = 0.0
    E.rts_pass(time.time())
    E.rts_pass(time.time() + 100)
    R["probe_never_again"] = len(BR["posts"]) == n and E.rts_load()["probe"]["state"] == "done"
    E.store_x("delete from resting_sell_probe")
    probe_world()
    err = E.KalshiRefused("Kalshi said no", 400, "invalid_order")
    err.raw = "reduce_only is required for resting asks"
    BR["post_err"] = err
    E.rts_pass(time.time())
    row = E.store_rows("select * from resting_sell_probe")
    R["probe_refused_recorded"] = len(row) == 1 and row[0]["ok"] == 0 and row[0]["status"] == 400 and row[0]["code"] == "invalid_order" and "reduce_only is required" in row[0]["message"]
    BR["post_err"] = None
    E.RTS_ST["last_probe"] = 0.0
    E.rts_pass(time.time())
    R["probe_no_retry"] = len(BR["posts"]) == 0
    E.store_x("delete from resting_sell_probe")
    probe_world()
    BR["post_err"] = E.OrderUnknown("Timeout")
    E.rts_pass(time.time())
    R["probe_unknown_fail_closed"] = E.rts_load()["probe"]["state"] == "check"
    BR["post_err"] = None
    E.RTS_ST["last_probe"] = 0.0
    E.rts_pass(time.time())
    R["probe_unknown_no_retry"] = len(BR["posts"]) == 0
    probe_world()
    E.RTS["probe"] = False
    E.rts_pass(time.time())
    R["probe_off"] = len(BR["posts"]) == 0
    probe_world()
    F["held"] = [{"ticker": COMBO, "position_fp": "3.00", "market_exposure_dollars": "0.60"}]
    BR["orders"]["c1"] = {"n": 1.0, "status": "resting", "tk": COMBO, "coid": "someone"}
    E.rts_pass(time.time())
    R["probe_needs_empty_market"] = len(BR["posts"]) == 0

    # ---- the whole module is one thread behind the kill switch
    R["start_stop"] = E.rts_start() is True and E.rts_stop(2.0) is True
    return R


# ---------------------------------------------------------------- run on the real engine
spec = importlib.util.spec_from_file_location("E", ENG_PATH)
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)
SHIPPED = dict(E.RTS)
REAL = scenarios(E, "real", True)
for k, v in REAL.items():
    ok("rts: " + k, v is True)

# ---- registration everywhere the other switches are
ok("rts: default ON", E.DEFAULTS.get("resting_take_profit") is True)
ok("rts: shared key", "resting_take_profit" in E.SHARED_KEYS)
ok("rts: watcher-synced (engine)", "resting_take_profit" in ENG.split("WATCHER_SYNCED", 1)[1][:3000] or "resting_take_profit" in ENG.split("WATCHER_SYNCED", 2)[2][:3000])
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read() if os.path.exists("wtest/combo_watcher.py") else open(os.path.join(os.environ.get("REPO", "."), "watcher/combo_watcher.py"), encoding="utf-8").read()
ok("rts: watcher SYNCED and SET_KEYS", WAT.count('"resting_take_profit"') >= 2)
ok("rts: watcher starts it off the Pi", re.search(r"if not backup:.*?E\.rts_start\(\)", WAT, re.S) is not None)
JS = open("wtest/spa/settings.js", encoding="utf-8").read() if os.path.exists("wtest/spa/settings.js") else open(os.path.join(os.environ.get("REPO", "."), "watcher/spa/settings.js"), encoding="utf-8").read()
row = re.search(r"tgl\('resting_take_profit'.*", JS)
ok("rts: settings row exists", row is not None)
ok("rts: settings row has no dollar sign", row is not None and "$" not in row.group(0))
ok("rts: shipped share is tiny and limits are small", 0 < SHIPPED["share"] <= 0.1 and SHIPPED["max_live"] <= 3 and SHIPPED["size"] == 1)
ok("rts: old ladder constant stays off", E.RESTING_SELLS_OK is False)
ok("rts: the ask body never sets reduce_only and always blocks the legacy form", '"reduce_only"' not in ENG.split("def rts_send_ask", 1)[1].split("def rts_set", 1)[0] and '"no_legacy": True' in ENG)
ok("rts: pi never starts it", (lambda: (setattr(E, "ROLE_BACKUP", True), E.rts_start() is False)[1])())
E.ROLE_BACKUP = False

# ---- MUTANTS: break one guard in the engine source; the same scenarios must now FAIL on exactly that property
MUT = [
    ("double-sell guard removed", "            if rts_open_orders(tk):                                        # (1)", "            if False:                                        # (1)", ("dbl_other", "dbl_ours")),
    ("sized: floors not re-checked under the placement lock", "            why = floors(rts_load())                       # (0)", "            why = None                       # (0)", ("sized_floor_recheck",)),
    ("size cap removed", "        n = min(1 if rts_all_on(now) else int(rts_limits(now)[\"size_max\"]), held)", "        n = 1 if rts_all_on(now) else int(rts_limits(now)[\"size_max\"])", ("size_cap",)),
    ("no-whole-contract check removed", [("        if not p or p[\"n\"] < 1:\n            return \"no whole YES contract held\"", "        if not p:\n            return \"no whole YES contract held\""), ("        if n < 1 or not p[\"cost\"] or p[\"cost\"] <= 0:", "        if not p[\"cost\"] or p[\"cost\"] <= 0:")], None, ("size_frac", "size_no_side")),
    ("Pause does not cancel", "    elif trading_paused():\n        reason = \"Pause is on\"", "    elif False:\n        reason = \"Pause is on\"", ("pause_cancels",)),
    ("kill switch does not cancel", "    if not rts_on(now):\n        reason = \"the switch is off\"", "    if False:\n        reason = \"the switch is off\"", ("kill_cancels",)),
    ("restart orphan not cancelled", "        if not rts_cancel_one(c, \"an order of ours the state did not know\", now):", "        if False:", ("recon_orphan_cancel",)),
    ("other sellers do not yield", "    held_up = rts_yield(t) ", "    held_up = None ", ("yield_cancels_first",)),
    ("legacy buy-NO fallback allowed", "    if o.get(\"no_legacy\"):\n        return None", "    if False:\n        return None", ("legacy_blocked",)),
    ("position-gone check removed", "            if not p or p[\"n\"] < remaining - 1e-9:", "            if False:", ("posgone_cancels", "possmall_cancels")),
    ("kill switch ignored on placement", "        if not rts_on(now):\n            return \"the switch is off\"", "        if False:\n            return \"the switch is off\"", ("floor_flag",)),
    ("cap ignores waiting orders", "sold_today() + len(rts_state_live(d)) + 1 + rts_cap_reserve(lim) > lim", "sold_today() + 1 + rts_cap_reserve(lim) > lim", ("cap_counts_waiting",)),
    ("no headroom kept for protective sells", "sold_today() + len(rts_state_live(d)) + 1 + rts_cap_reserve(lim) > lim", "sold_today() + len(rts_state_live(d)) + 1 > lim", ("headroom_kept", "headroom_small_cap")),
    ("headroom helper returns nothing", "    return max(1, -(-int(lim) // 3))", "    return 0", ("headroom_kept", "headroom_small_cap")),
    ("take-down ignores the headroom", "> lim - rts_cap_reserve(lim):", "> lim:", ("cap_overrun_cancels",)),
    ("Auto cash-out off does not block", '        if not CFG.get("auto_sell"):\n            return "Auto cash-out is off"', "        if False:\n            return \"Auto cash-out is off\"", ("auto_sell_off_blocks",)),
    ("Auto cash-out off does not take down", '    elif not CFG.get("auto_sell"):\n        reason = "Auto cash-out is off"', "    elif False:\n        reason = \"Auto cash-out is off\"", ("auto_sell_off_cancels",)),
    ("cap overrun not cancelled", "            if lim is not None and sold_today() + len(rts_state_live(rts_load())) > lim - rts_cap_reserve(lim):", "            if False:", ("cap_overrun_cancels",)),
    ("yield ignores Kalshi's list", "            for o in rts_open_orders(t):                                   # strict", "            for o in []:                                   # strict", ("yield_state_elsewhere",)),
    ("yield does not fail closed on unreadable orders", "            for o in rts_open_orders(t):                                   # strict", "            for o in (rts_open_orders(t) if False else []):                                   # strict", ("yield_read_fails_closed", "yield_state_elsewhere")),
    ("lock is in-process only", "            fl = file_lock(rts_path(), timeout=None if timeout is None or timeout < 0 else timeout)\n            fl.__enter__()", "            fl = type(\"N\", (), {\"__enter__\": lambda s: s, \"__exit__\": lambda s, *a: None})()\n            fl.__enter__()", ("lock_is_cross_process",)),
    ("check order does not trigger reconcile", " or rts_check_recent(d, now) or now", " or now", ("check_reconciles_now",)),
    ("orphan price not looked up", "        if price <= 0 and tr.get(\"oid\"):", "        if False:", ("orphan_fill_price_from_order_read",)),
    ("a fill is not counted", "            log_decision({\"ticker\": tk, \"result\": \"sold\", \"why\": \"a waiting take-profit sell filled on Kalshi\"", "            (lambda r: None)({\"ticker\": tk, \"result\": \"sold\", \"why\": \"a waiting take-profit sell filled on Kalshi\"", ("fill_logged_once",)),
    ("probe may repeat", [("    if not RTS[\"probe\"] or d.get(\"probe\"):", "    if not RTS[\"probe\"]:"), ("            if not d.get(\"probe\") and now - RTS_ST", "            if now - RTS_ST")], None, ("probe_never_again",)),
    ("unclear sell may be resent", "        if any(t.get(\"tk\") == tk and t.get(\"state\") == \"check\"", "        if False and any(t.get(\"tk\") == tk and t.get(\"state\") == \"check\"", ("unknown_not_resent",)),
]
for i, (name, a, b, props) in enumerate(MUT):
    pairs = a if isinstance(a, list) else [(a, b)]
    if any(ENG.count(x) != 1 for x, _y in pairs):
        ok("mutant applies once: " + name, False)
        continue
    src = ENG
    for x, y in pairs:
        src = src.replace(x, y)
    try:
        M = load(src, "m%d" % i)
        got = scenarios(M, "m%d" % i, False)
    except Exception as err:
        got = {p: False for p in props}
        print("note: mutant %s raised %s" % (name, type(err).__name__))
    ok("mutant caught: " + name, all(REAL.get(p) is True for p in props) and any(got.get(p) is not True for p in props))
