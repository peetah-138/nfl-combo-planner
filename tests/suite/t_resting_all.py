# CHECK: group=engine
# Resting sells on ALL eligible singles (switch `resting_all_off`, default False = on; module rts_*). MONEY-GATE. A resting sell is a plain ASK, so a bug could
# double-sell or OPEN the opposite bet. Checks against a fake broker: every held single in play gets ONE waiting ask priced from the live win chance (not a fixed
# bar), never below cost + fees; it is re-priced when the game moves (hysteresis: evidence-derived minimum move and wait, a cap per position, a cap per pass,
# the old order confirmed down before the new one goes out); the switch OFF is the old behaviour (old tiny share, fixed price, no re-pricing, posterior orders
# taken down); Pause / game over / position gone / another seller still cancel; combos are never rested; the daily cash-out limit counts waiting orders.
# Then MUTANTS: the engine source is broken one guard at a time and the same scenarios must FAIL. No real network, no real Kalshi.
import os, re, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG_PATH = "wahome/engine.py"
ENG = open(ENG_PATH, encoding="utf-8").read()
TMP = tempfile.mkdtemp()
T, T2, T3 = "KXNBAGAME-26NOV19NYKMIN-NYK", "KXNBAGAME-26NOV19BOSMIA-BOS", "KXNBAGAME-26NOV19LALDEN-LAL"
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
    BR, F, LOG = {}, {}, []

    def held(*tks, cost="2.00", n="5.00"):
        return [{"ticker": t, "position_fp": n, "market_exposure_dollars": cost} for t in tks]

    def reset():
        _n[0] += 1
        BR.clear(); BR.update(orders={}, posts=[], cancels=[], post_err=None, cancel_err=None, list_err=False, fill={}, conflicts=0, fill_on_cancel=None, state_err=0, state_err_skip=0, fill_none=False, cancel_tried=[], calls=0, place_calls=0)
        F.clear(); F.update(flag=True, allflag=True, paused=False, can=True, cool=0, lim=50, sold=0, restr=False, hold=False, unsure=False, hands=False, manual=False,
                            own=False, selfsell=set(), iced=False, score={"state": "in"}, sides=[], book={"bid": 0.50, "ask": 0.52}, pos_err=False, post={"p": 0.70, "evid": 0.0},
                            held=held(T))
        LOG.clear()
        E.RTS.update(file=os.path.join(TMP, "rta_%d.json" % _n[0]), share=0.0, place_gap=0.0, all_gap=0.0, all_scan_every=0.0, scan_every=0.0, size=1, max_live=3,
                     all_live_cap=30, retry_s=0.0, probe=False, poll_every=0.0, rp_per_pass=2)
        E.LTT.update(file=os.path.join(TMP, "lta_%d.json" % _n[0]))
        E.RTS_ST.update(flag=(0.0, False), all_flag=(0.0, False), errors=0, err_by={}, last=0.0, last_scan=0.0, last_place=0.0, last_recon=0.0, booted=False, tried={},
                        yielded={}, logged={}, pos_ok=time.time() + 10000, bad_logged=False, last_probe=0.0, last_trip=0.0, polled={}, fill_at={}, cancel_fail={}, pass_429=False, rot=0)
        E.SINGLE_RESTING.update(at=0, t=set())
        E.CFG["auto_sell"] = True
        E.CFG["ltt_sizing_off"] = True; E.SZ_ST["rts"] = (0.0, None)

    def kalshi_send(method, path, body=None, params=None):
        params = params or {}
        BR["calls"] += 1
        if method == "POST":
            assert path == E.ORDERS_V2, path
            if BR["post_err"]:
                raise BR["post_err"]
            if any(v["tk"] == body["ticker"] and v["status"] == "resting" for v in BR["orders"].values()):
                BR["conflicts"] += 1                                       # an order went out while another still waited on the same market
            BR["posts"].append(dict(body))
            oid = "o%d" % len(BR["posts"])
            BR["orders"][oid] = {"n": float(body["count"]), "status": "resting", "tk": body["ticker"], "coid": body.get("client_order_id"), "px": body.get("price")}
            return {"order": {"order_id": oid, "fill_count_fp": "0.00", "remaining_count_fp": body["count"], "status": "resting"}}
        if method == "DELETE":
            BR["cancel_tried"].append(path.rsplit("/", 1)[-1])
            if BR["cancel_err"]:
                raise BR["cancel_err"]
            if BR.get("cancel_resp") is not None:
                E._order_fail(BR["cancel_resp"], "cancel")                  # a real response through the real failure path
            oid = path.rsplit("/", 1)[-1]
            BR["cancels"].append(oid)
            if BR["fill_on_cancel"] and BR["orders"][oid]["status"] == "resting":          # the order filled just as we asked to cancel it
                if BR["fill_on_cancel"] != "nocount":
                    BR["fill"][oid] = BR["orders"][oid]["n"] if BR["fill_on_cancel"] == "full" else 0.5
                BR["orders"][oid]["status"] = "executed" if BR["fill_on_cancel"] in ("full", "nocount") else "canceled"
            elif BR["orders"][oid]["status"] == "resting":
                BR["orders"][oid]["status"] = "canceled"
            return {}
        if method == "GET" and re.fullmatch(r"/portfolio/orders/[^/]+", path):
            if BR["state_err_skip"] > 0:
                BR["state_err_skip"] -= 1
            elif BR["state_err"] > 0:
                BR["state_err"] -= 1
                raise RuntimeError("429 rate limited")
            oid = path.rsplit("/", 1)[-1]
            o = BR["orders"][oid]
            f = BR["fill"].get(oid, 0)
            if f >= o["n"] and o["status"] != "executed":
                o["status"] = "executed"
            if BR["fill_none"]:
                return {"order": {"order_id": oid, "status": o["status"], "yes_price_dollars": o["px"]}}      # Kalshi gave no fill count
            return {"order": {"order_id": oid, "status": o["status"], "fill_count_fp": "%.2f" % f, "yes_price_dollars": o["px"]}}
        if method == "GET" and path == "/portfolio/orders":
            if BR["list_err"]:
                raise RuntimeError("orders unreadable")
            rows = []
            for k, v in BR["orders"].items():
                if params.get("ticker") and v["tk"] != params["ticker"]:
                    continue
                if params.get("status") == "resting" and v["status"] != "resting":
                    continue
                rows.append({"order_id": k, "ticker": v["tk"], "status": v["status"], "client_order_id": v["coid"], "fill_count_fp": "%.2f" % BR["fill"].get(k, 0),
                             "yes_price_dollars": v["px"]})
            return {"orders": rows, "cursor": ""}
        raise AssertionError("unexpected call %s %s" % (method, path))

    def positions():
        if F["pos_err"]:
            raise RuntimeError("positions unreadable")
        return [dict(h) for h in F["held"]]

    E._real_ks = E.kalshi_send
    E.kalshi_send = kalshi_send
    E._positions_strict = positions
    E.shared_flag = lambda key, default=True, strict=False: F["flag"] if key == "resting_take_profit" else True
    real_ka = E.kill_allows
    E.kill_allows = lambda key: (F["allflag"] if key == "resting_all_off" else real_ka(key))
    def live_post(tk, side, pre, sc, now=None):
        F["sides"].append(side)
        return dict(F["post"]) if (F["post"] and side == "yes") else None                      # a NO-side ask would be a different bet: the fake answers only for YES
    E.live_posterior = live_post
    real_place = E.rts_place

    def counting_place(tk, now, reprice=0):
        if reprice:
            BR["place_calls"] += 1                                         # only the re-price's own replacement counts (the scan may try and be refused by the floors)
        return real_place(tk, now, reprice)
    E.rts_place = counting_place
    E.pregame_fair = lambda tk: 0.5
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
    E.at_break = lambda sc: False
    E.book_depth = lambda tk, max_age=60: dict(F["book"]) if F["book"] else None
    E.log_decision = lambda rec: LOG.append(dict(rec))
    E.console_note = lambda msg: None
    E.MINE.setdefault("selling", set())
    return BR, F, LOG, reset, held


def live(E):
    return {c: t for c, t in E.rts_state_live(E.rts_load()).items()}


def net_ok(E, price, cost_each):
    return price - E.single_fee(price, 1) >= cost_each + E.single_fee(cost_each, 1) - 1e-9


def scenarios(E, label):
    BR, F, LOG, reset, held = build(E)
    E.store_open(os.path.join(TMP, "h_%s.db" % label))
    R = {}
    now = time.time()
    cost_each = 0.40
    reset()
    move_c, wait_s, cap = E.rts_hyst(0.02, 0.0)

    # ---- switch ON: every held single in play gets ONE ask though the old share is 0 (the old path would place nothing)
    reset(); F["held"] = held(T, T2, T3)
    for i in range(5):
        E.rts_pass(now + i)
    tks = sorted(b["ticker"] for b in BR["posts"])
    R["all_placed_one_each"] = tks == sorted([T, T2, T3]) and len(BR["posts"]) == 3 and len(live(E)) == 3 and BR["conflicts"] == 0
    R["all_wire_shape"] = all(b["side"] == "ask" and b["post_only"] is True and b["cancel_order_on_pause"] is True and "reduce_only" not in b and b["count"] == "1.00"
                              and b["client_order_id"].startswith("rts-") for b in BR["posts"])
    # ---- the price follows the live win chance: p 0.70 vs 0.80 give different, higher prices; never a fixed bar
    reset(); E.rts_pass(now)
    lo = float(BR["posts"][0]["price"]) if BR["posts"] else 0
    exp_lo = max(E.rts_reserve(0.70, 0.0) or 9, 0.52)
    R["price_from_posterior"] = bool(BR["posts"]) and abs(lo - exp_lo) < 1e-6
    reset(); F["post"] = {"p": 0.80, "evid": 0.0}; E.rts_pass(now)
    hi = float(BR["posts"][0]["price"]) if BR["posts"] else 0
    R["price_follows_chance"] = hi > lo + 0.05 and abs(hi - (E.rts_reserve(0.80, 0.0) or 9)) < 1e-6
    # ---- never below cost + fees: a losing position (cost 0.60, book 0.50/0.52, a low chance) rests at the cost floor, never at the ask
    reset(); F["held"] = held(T, cost="3.00"); F["post"] = {"p": 0.30, "evid": 0.0}; E.rts_pass(now)
    p0 = float(BR["posts"][0]["price"]) if BR["posts"] else 0
    R["low_post_rests_at_floor"] = bool(BR["posts"]) and abs(p0 - E.rts_price(0.60, E.RTS["floor_c"])) < 1e-6 and net_ok(E, p0, 0.60) and p0 > 0.60
    # ---- no live chance: not in the old share = nothing; in the old share = the old fixed price
    reset(); F["post"] = None; E.rts_pass(now)
    R["no_post_no_share_no_order"] = len(BR["posts"]) == 0
    reset(); F["post"] = None; E.RTS["share"] = 1.1; E.rts_pass(now)
    R["no_post_share_old_price"] = len(BR["posts"]) == 1 and abs(float(BR["posts"][0]["price"]) - max(E.rts_price(cost_each), 0.52)) < 1e-6
    # ---- a game not in play / combos are never rested
    reset(); F["score"] = {"state": "pre"}; E.rts_pass(now)
    R["pre_game_nothing"] = len(BR["posts"]) == 0
    reset(); F["held"] = held(COMBO); E.rts_pass(now)
    R["combo_never"] = len(BR["posts"]) == 0
    # ---- the live-order ceiling and the daily cash-out limit (waiting orders count) are respected
    reset(); F["held"] = held(T, T2, T3); E.RTS["all_live_cap"] = 2
    for i in range(6):
        E.rts_pass(now + i)
    R["all_cap"] = len(BR["posts"]) == 2
    reset(); F["held"] = held(T, T2, T3); F["lim"] = 3        # cap 3 keeps 1 free for protective sells: 2 may wait
    for i in range(6):
        E.rts_pass(now + i)
    R["daily_limit_counts_waiting"] = len(BR["posts"]) == 2
    # ---- double-sell guards: any order of Pete's on the market stops us; Pause / switch / game over / position gone take ours down
    reset(); BR["orders"]["x1"] = {"n": 2.0, "status": "resting", "tk": T, "coid": "pete-own"}; E.rts_pass(now)
    R["dbl_other"] = len(BR["posts"]) == 0
    reset(); E.rts_pass(now)
    F["paused"] = True; E.rts_pass(now + 1)
    R["pause_cancels"] = len(live(E)) == 0 and BR["cancels"] == ["o1"]
    reset(); E.rts_pass(now)
    F["score"] = {"state": "post"}; E.rts_pass(now + 1)
    R["game_over_cancels"] = len(live(E)) == 0 and len(BR["posts"]) == 1
    reset(); E.rts_pass(now)
    F["held"] = []; E.rts_pass(now + 1)
    R["position_gone_cancels"] = len(live(E)) == 0
    # ---- the active seller takes ours down FIRST and nothing is re-placed straight after
    reset(); E.rts_pass(now)
    y = E.rts_yield(T)
    E.rts_pass(now + 1)
    R["yield_cancels"] = y is None and len(BR["cancels"]) == 1
    R["no_replace_after_yield"] = len(BR["posts"]) == 1
    # ---- re-pricing: a big move re-prices (old confirmed down first, ONE order stays), a small one or a quick one does not
    reset(); E.rts_pass(now)
    c0 = list(live(E).values())[0]
    F["post"] = {"p": 0.80, "evid": 0.0}
    E.rts_pass(now + wait_s + 5)
    ls = live(E)
    R["reprice_moves"] = len(BR["posts"]) == 2 and BR["cancels"] == ["o1"] and len(ls) == 1 and float(BR["posts"][1]["price"]) > c0["price"] + move_c / 100.0 - 1e-9
    R["one_at_a_time"] = BR["conflicts"] == 0 and sum(1 for o in BR["orders"].values() if o["status"] == "resting") == 1
    R["reprice_clears_cost"] = all(net_ok(E, float(b["price"]), cost_each) for b in BR["posts"])
    R["reprice_not_a_loss_event"] = E.rts_evidence() is not None and E.store_rows("select count(*) c from resting_sell_log where event='canceled' and note like 're-price%'")[0]["c"] == 0 \
        and E.store_rows("select count(*) c from resting_sell_log where event='repriced'")[0]["c"] >= 1
    reset(); E.rts_pass(now)
    F["post"] = {"p": 0.71, "evid": 0.0}                                 # a one-cent move is inside the hysteresis
    E.rts_pass(now + wait_s + 5)
    R["small_move_no_churn"] = len(BR["posts"]) == 1 and BR["cancels"] == []
    reset(); E.rts_pass(now)
    F["post"] = {"p": 0.80, "evid": 0.0}                                 # a big move but far too soon after placing
    E.rts_pass(now + 2)
    R["too_soon_no_reprice"] = len(BR["posts"]) == 1 and BR["cancels"] == []
    # ---- churn cap per position: alternating big moves stop at the cap
    reset(); E.rts_pass(now)
    t = now
    for i in range(cap + 6):
        t += wait_s + 5
        F["post"] = {"p": 0.85 if i % 2 == 0 else 0.60, "evid": 0.0}
        E.rts_pass(t)
    R["churn_cap"] = len(BR["posts"]) == 1 + cap and len(BR["cancels"]) == cap and len(live(E)) == 1
    # ---- a falling chance never takes the re-priced ask below the cost floor
    reset(); F["held"] = held(T, cost="3.00"); F["post"] = {"p": 0.80, "evid": 0.0}; E.rts_pass(now)
    F["post"] = {"p": 0.05, "evid": 0.0}; E.rts_pass(now + wait_s + 5)
    R["reprice_floor"] = len(BR["posts"]) == 2 and all(net_ok(E, float(b["price"]), 0.60) and float(b["price"]) > 0.60 for b in BR["posts"])
    # ---- per pass limit (rate limits): three orders all due, at most `rp_per_pass` re-prices in one pass
    reset(); F["held"] = held(T, T2, T3)
    for i in range(5):
        E.rts_pass(now + i)
    F["post"] = {"p": 0.85, "evid": 0.0}
    n0 = len(BR["posts"])
    E.rts_pass(now + wait_s + 10)
    R["per_pass_cap"] = 0 < len(BR["cancels"]) <= E.RTS["rp_per_pass"] and len(BR["posts"]) - n0 <= E.RTS["rp_per_pass"]
    # ---- fail closed: the cancel is not confirmed (no new order, trips), positions unreadable (no re-price), no live chance (left as it is)
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("cancel failed"); F["post"] = {"p": 0.85, "evid": 0.0}
    E.rts_pass(now + wait_s + 5)
    R["cancel_unconfirmed_fail_closed"] = len(BR["posts"]) == 1 and BR["conflicts"] == 0
    reset(); E.rts_pass(now)
    F["pos_err"] = True; F["post"] = {"p": 0.85, "evid": 0.0}
    E.rts_pass(now + wait_s + 5)
    R["positions_unreadable_no_reprice"] = len(BR["posts"]) == 1 and BR["conflicts"] == 0      # (positions unreadable for long takes the order DOWN, never a new one out)
    reset(); E.rts_pass(now)
    F["post"] = None
    E.rts_pass(now + wait_s + 5)
    R["no_chance_leaves_order"] = len(BR["posts"]) == 1 and BR["cancels"] == [] and len(live(E)) == 1
    reset(); E.rts_pass(now)
    BR["list_err"] = True; F["post"] = {"p": 0.85, "evid": 0.0}
    E.rts_pass(now + wait_s + 5)
    R["orders_unreadable_no_new"] = len(BR["posts"]) == 1 and BR["conflicts"] == 0
    # ---- A: the old order FILLED while we cancelled it: nothing new goes out (the position may be gone and the positions read lag), and no retry before the grace
    reset(); E.rts_pass(now)
    BR["fill_on_cancel"] = "full"; F["post"] = {"p": 0.80, "evid": 0.0}
    n_pc = BR["place_calls"]
    E.rts_pass(now + wait_s + 5)
    R["filled_at_cancel_no_new_order"] = len(BR["posts"]) == 1 and BR["place_calls"] == n_pc and BR["conflicts"] == 0
    E.rts_pass(now + wait_s + 6)
    R["filled_no_scan_replace_in_grace"] = len(BR["posts"]) == 1
    E.rts_pass(now + wait_s + 5 + E.RTS["fill_grace"] + 5)
    R["after_grace_scan_may_rest_again"] = len(BR["posts"]) == 2
    reset(); E.rts_pass(now)
    BR["fill_on_cancel"] = "part"; F["post"] = {"p": 0.80, "evid": 0.0}
    n_pc = BR["place_calls"]
    E.rts_pass(now + wait_s + 5)
    R["partial_fill_at_cancel_no_new_order"] = len(BR["posts"]) == 1 and BR["place_calls"] == n_pc
    reset(); E.rts_pass(now)                                           # a fill seen on a normal poll starts the grace: no ask on that market for fill_grace
    BR["fill"]["o1"] = 5.0
    E.rts_pass(now + 40)
    F["held"] = held(T)                                                # the positions read still shows the contracts (it lags)
    E.rts_pass(now + 50)
    R["fill_seen_then_lagging_positions_no_ask"] = len(BR["posts"]) == 1
    # ---- an unconfirmed cancel never leads to a new order (the placement itself is not even tried)
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("cancel failed"); F["post"] = {"p": 0.85, "evid": 0.0}
    n_pc = BR["place_calls"]
    E.rts_pass(now + wait_s + 5)
    R["unconfirmed_cancel_no_place_call"] = BR["place_calls"] == n_pc and len(BR["posts"]) == 1
    # ---- B: one 429 on the confirm read after a good DELETE does NOT trip the module; the next pass settles it; three in a row trip
    reset(); E.rts_pass(now)
    BR["state_err"] = 1; F["post"] = {"p": 0.85, "evid": 0.0}; BR["state_err_skip"] = 1      # the normal poll answers, so the 429 lands on the cancel's confirm read
    E.rts_pass(now + wait_s + 5)
    R["one_429_on_confirm_no_trip"] = not E.rts_load().get("tripped") and len(BR["posts"]) <= 2 and BR["conflicts"] == 0      # (the reconcile in the same pass sees Kalshi no longer lists the order and settles it)
    E.rts_pass(now + wait_s + 6)
    R["transient_then_settles"] = not E.rts_load().get("tripped") and len(live(E)) <= 1 and BR["conflicts"] == 0
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("down"); BR["state_err"] = 99; F["post"] = {"p": 0.85, "evid": 0.0}; F["paused"] = True
    for i in range(E.RTS["cancel_fail_max"] + 1):
        E.rts_pass(now + 10 + i)
    R["repeated_unconfirmed_trips"] = bool(E.rts_load().get("tripped"))
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("down"); BR["state_err"] = 99; F["paused"] = True; E.RTS_ST["all_flag"] = (0.0, False)
    F["allflag"] = False
    E.rts_pass(now + 1)
    R["off_trips_at_once_old_rule"] = bool(E.rts_load().get("tripped"))
    # ---- C: Kalshi's account cooldown (a 429): nothing that can wait is sent (no state reads, re-prices, list or new asks), but TAKE-DOWNS and the opposite-bet check still run
    reset(); E.rts_pass(now)
    F["cool"] = 30; c0 = BR["calls"]; F["post"] = {"p": 0.90, "evid": 0.0}
    E.rts_pass(now + wait_s + 50)
    R["cooldown_skips_tick"] = BR["calls"] == c0 and len(BR["posts"]) == 1 and BR["cancels"] == []
    reset(); F["held"] = held(T, T2); F["cool"] = 30
    for i in range(4):
        E.rts_pass(now + i)
    R["cooldown_no_new_asks"] = len(BR["posts"]) == 0
    reset(); E.rts_pass(now)
    F["cool"] = 30; F["paused"] = True; E.rts_pass(now + 1)
    R["cooldown_pause_still_cancels"] = BR["cancels"] == ["o1"] and len(live(E)) == 0
    reset(); E.rts_pass(now)
    F["cool"] = 30; F["held"] = []; E.rts_pass(now + 1)
    R["cooldown_position_gone_cancels"] = BR["cancels"] == ["o1"] and len(live(E)) == 0
    reset(); E.rts_pass(now)
    F["cool"] = 30; F["held"] = held(T, cost="2.00", n="-3.00"); E.rts_pass(now + 1)
    R["cooldown_opposite_position_trips"] = bool(E.rts_load().get("tripped")) and BR["cancels"] == ["o1"]
    reset(); E.rts_pass(now)
    F["cool"] = 30; F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False); c0 = BR["calls"]; E.rts_pass(now + 1)
    R["off_ignores_cooldown_like_old"] = BR["calls"] > c0                   # switch OFF: the old behaviour, the cooldown never skips anything here
    # a cancel that fails while Kalshi is rate-limiting is the cooldown, not a stuck order: it never counts toward tripping
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("down"); BR["state_err"] = 99; F["paused"] = True; F["cool"] = 30
    for i in range(E.RTS["cancel_fail_max"] + 2):
        E.rts_pass(now + 10 + i)
    R["cooldown_failures_do_not_trip"] = not E.rts_load().get("tripped")
    # at most down_per_pass take-downs per pass: a Pause with many orders does not send them all at once
    reset(); F["held"] = held(T, T2, T3); E.RTS["down_per_pass"] = 2
    for i in range(4):
        E.rts_pass(now + i)
    F["paused"] = True; E.rts_pass(now + 10)
    R["take_downs_capped_per_pass"] = len(BR["cancels"]) == 2 and len(live(E)) == 1
    E.rts_pass(now + 11)
    R["capped_take_downs_finish_next_pass"] = len(BR["cancels"]) == 3 and len(live(E)) == 0
    E.RTS["down_per_pass"] = 10
    # an executed order with NO fill count is a full fill: a sold row is written, the grace starts, nothing new goes out
    reset(); E.rts_pass(now)
    BR["fill_on_cancel"] = "nocount"; F["post"] = {"p": 0.90, "evid": 0.0}; n_pc = BR["place_calls"]
    E.rts_pass(now + wait_s + 5)
    E.rts_pass(now + wait_s + 6)
    R["executed_no_count_is_a_fill"] = (len(BR["posts"]) == 1 and BR["place_calls"] == n_pc and any(r.get("result") == "sold" for r in LOG)
                                        and bool(E.RTS_ST["fill_at"].get(T)))
    # an unknown fill count on the confirm read: nothing new goes out and the grace starts
    reset(); E.rts_pass(now)
    BR["fill_none"] = True; F["post"] = {"p": 0.90, "evid": 0.0}; n_pc = BR["place_calls"]
    E.rts_pass(now + wait_s + 5)
    R["unknown_fill_count_no_new_order"] = len(BR["posts"]) == 1 and BR["place_calls"] == n_pc and bool(E.RTS_ST["fill_at"].get(T))
    # the module's own 429 on a cancel starts the shared cooldown WITH Kalshi's Retry-After (a real cancel 429 arrives as KalshiRefused: .status, no .response)
    class E429(Exception):
        status = 429
        retry_after = "30"
    started = []
    real_start = E.acct_cooldown_start
    E.acct_cooldown_start = lambda err, now_=None: started.append(str(err.response.headers.get("Retry-After")) if getattr(err, "response", None) else None) or 5.0
    reset(); E.rts_pass(now)
    BR["cancel_err"] = E429("slow down"); F["paused"] = True; E.rts_pass(now + 1)
    R["own_429_starts_cooldown"] = started == ["30"]
    # with the switch OFF nothing of this applies: no cooldown from this module, as before
    del started[:]
    reset(); E.rts_pass(now)
    F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False); BR["cancel_err"] = E429("slow down"); F["paused"] = True; E.rts_pass(now + 1)
    R["off_own_429_no_cooldown"] = started == []
    # after a 429 on a take-down no more go out in that pass; the next pass starts where this one stopped (the cap must not always spare the same orders)
    reset(); F["held"] = held(T, T2, T3)
    for i in range(4):
        E.rts_pass(now + i)
    BR["cancel_err"] = E429("slow down"); F["paused"] = True; BR["cancel_tried"] = []
    E.rts_pass(now + 10)
    R["stop_take_downs_after_429"] = len(BR["cancel_tried"]) == 1
    # the 429 flag is per pass: after a 429 pass, the next pass (no error now) takes down every remaining order
    reset(); F["held"] = held(T, T2, T3)
    for i in range(4):
        E.rts_pass(now + i)
    BR["cancel_err"] = E429("slow down"); F["paused"] = True
    E.rts_pass(now + 10)
    BR["cancel_err"] = None
    E.rts_pass(now + 11)
    R["pass_429_resets_each_pass"] = len(BR["cancels"]) == 3 and len(live(E)) == 0 and not E.RTS_ST["pass_429"]
    # a REAL 429 response (Retry-After header) through _order_fail starts the shared cooldown with that Retry-After
    import requests
    def resp429(ra=None):
        r = requests.Response(); r.status_code = 429; r._content = b'{"error":{"code":"too_many_requests","message":"slow"}}'
        if ra is not None:
            r.headers["Retry-After"] = ra
        return r
    try:
        E._order_fail(resp429("7"), "cancel")
        got = None
    except Exception as err:
        got = getattr(err, "retry_after", "missing")
    try:
        E._order_fail(resp429(), "cancel")
        got0 = "none-raised"
    except Exception as err:
        got0 = getattr(err, "retry_after", "missing")
    R["order_fail_captures_retry_after"] = got == "7" and got0 is None
    del started[:]
    reset(); E.rts_pass(now)
    BR["cancel_resp"] = resp429("45"); F["paused"] = True; E.rts_pass(now + 1)
    R["real_429_response_carries_retry_after"] = started == ["45"]
    E.acct_cooldown_start = real_start
    # when only one take-down goes out, an order with a hazard comes before one whose time is merely up
    reset(); F["held"] = held(T, T2); E.RTS["down_per_pass"] = 1
    for i in range(3):
        E.rts_pass(now + i)
    ords = E.rts_load()["orders"]
    first, second = list(ords)[:2]
    ords_tk = {k: v["tk"] for k, v in ords.items()}
    def exp_first(d):
        d["orders"][first]["exp"] = 1.0                         # the first one's time is up (long ago)
    E.rts_mut(exp_first)
    F["held"] = [h for h in F["held"] if h["ticker"] == ords_tk[first]]         # the second one's position is gone: a hazard
    BR["cancels"].clear(); BR["cancel_tried"] = []
    E.rts_pass(now + 20)
    byoid = {v["oid"]: k for k, v in E.rts_load()["orders"].items()}
    R["hazard_before_time_up"] = len(BR["cancel_tried"]) == 1 and byoid.get(BR["cancel_tried"][0]) == second
    # rts_down_rank on an order whose time is up: 1 only when nothing else is a reason (position still there and big enough, no cap hit)
    reset(); E.rts_pass(now)
    xtr = {"exp": 1.0, "tk": "XTK", "n": 2, "filled": 0.5}
    xd = {"orders": {}}
    R["down_rank_time_up_only_is_1"] = E.rts_down_rank(xtr, xd, {"XTK": {"n": 5}}, now, False) == 1
    R["down_rank_time_not_up_is_0"] = E.rts_down_rank(dict(xtr, exp=now + 999), xd, {"XTK": {"n": 5}}, now, False) == 0
    R["down_rank_position_gone_is_0"] = E.rts_down_rank(xtr, xd, {}, now, False) == 0 and E.rts_down_rank(xtr, xd, {"OTHER": {"n": 5}}, now, False) == 0
    R["down_rank_position_smaller_is_0"] = E.rts_down_rank(xtr, xd, {"XTK": {"n": 1.0}}, now, False) == 0
    R["down_rank_position_exactly_enough_is_1"] = E.rts_down_rank(xtr, xd, {"XTK": {"n": 1.5}}, now, False) == 1 and E.rts_down_rank(xtr, xd, None, now, False) == 1
    R["down_rank_cap_hit_is_0"] = E.rts_down_rank(xtr, xd, {"XTK": {"n": 5}}, now, True) == 0
    R["down_rank_tripped_is_0"] = E.rts_down_rank(xtr, {"tripped": True}, {"XTK": {"n": 5}}, now, False) == 0
    # the quiet passes are counted by cause
    reset(); E.rts_pass(now)
    E.RTS_ST["quiet_by"] = {}
    F["cool"] = 30; E.rts_pass(now + 1); F["cool"] = 0
    E.money_prio_note(30); E.rts_pass(now + 2)
    qb = E.RTS_ST.get("quiet_by", {})
    R["quiet_passes_counted_by_cause"] = qb.get("cooldown") == 1 and qb.get("money_prio") == 1
    E.PRIO["until"] = 0.0
    reset(); F["held"] = held(T, T2, T3, "KXNBAGAME-26NOV19AAABBB-AAA"); E.RTS["down_per_pass"] = 2
    for i in range(5):
        E.rts_pass(now + i)
    BR["cancel_err"] = RuntimeError("down"); F["paused"] = True; BR["cancel_tried"] = []; BR["state_err"] = 99
    E.rts_pass(now + 10); E.rts_pass(now + 11)
    R["take_down_start_rotates"] = len(set(BR["cancel_tried"])) == 4 and len(BR["cancel_tried"]) == 4
    E.RTS["down_per_pass"] = 10
    # with the switch OFF the old rules: no per-pass cap, no stop after a 429 (all the orders it placed come down in one pass)
    reset(); F["held"] = held(T, T2, T3)
    for i in range(4):
        E.rts_pass(now + i)
    E.RTS["down_per_pass"] = 1; F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False); F["paused"] = True
    E.rts_pass(now + 10)
    R["off_has_no_take_down_cap"] = len(BR["cancels"]) == 3
    E.RTS["down_per_pass"] = 10
    # a failed take-down during a cooldown with the switch OFF still trips at once (the old rule)
    reset(); E.rts_pass(now)
    BR["cancel_err"] = RuntimeError("down"); BR["state_err"] = 99; F["paused"] = True; F["cool"] = 30
    F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False)
    E.rts_pass(now + 1)
    R["off_failed_take_down_in_cooldown_trips"] = bool(E.rts_load().get("tripped"))
    # the other reasons to stay quiet: the sizing read cooling or in flight, any money-path call going out
    reset(); F["held"] = held(T, T2); E.BAL_COOL["until"] = time.monotonic() + 100
    for i in range(3):
        E.rts_pass(now + i)
    R["bal_cool_no_new_asks"] = len(BR["posts"]) == 0
    E.BAL_COOL["until"] = 0.0
    reset(); F["held"] = held(T, T2)
    E._BAL_FLIGHT.acquire()
    try:
        for i in range(3):
            E.rts_pass(now + i)
        R["bal_flight_no_new_asks"] = len(BR["posts"]) == 0
    finally:
        E._BAL_FLIGHT.release()
    reset(); F["held"] = held(T, T2)
    real_mpa = E.money_prio_active
    E.money_prio_active = lambda: True
    try:
        for i in range(3):
            E.rts_pass(now + i)
        R["money_prio_no_new_asks"] = len(BR["posts"]) == 0
        reset(); E.money_prio_active = real_mpa; E.rts_pass(now)
        E.money_prio_active = lambda: True
        F["paused"] = True; E.rts_pass(now + 1)
        R["money_prio_pause_still_cancels"] = BR["cancels"] == ["o1"]
    finally:
        E.money_prio_active = real_mpa
    # this module's own writes do not keep the recorders yielding, but only with the switch ON
    saved = (E.kalshi_send, E.role_backup, E.hub_up, E.confirm_backup_trade, E.note_app_order, E._order_create, E.balance_prio_on)
    E.kalshi_send = E._real_ks
    E.role_backup = lambda: False; E.hub_up = lambda: False; E.confirm_backup_trade = lambda *a, **k: None; E.note_app_order = lambda *a, **k: None
    E._order_create = lambda body: {}; E.balance_prio_on = lambda: True
    try:
        reset(); E.PRIO["until"] = 0.0; E._RTS_QUIET.on = True
        E.kalshi_send("POST", E.ORDERS_V2, {"ticker": T})
        R["rts_write_does_not_hold_recorders"] = E.PRIO["until"] == 0.0
        F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False)
        E.kalshi_send("POST", E.ORDERS_V2, {"ticker": T})
        R["off_rts_write_holds_recorders_as_before"] = E.PRIO["until"] > 0.0
        reset(); E.PRIO["until"] = 0.0; E._RTS_QUIET.on = False
        E.kalshi_send("POST", E.ORDERS_V2, {"ticker": T})
        R["other_threads_write_holds_recorders"] = E.PRIO["until"] > 0.0
    finally:
        E._RTS_QUIET.on = False
        (E.kalshi_send, E.role_backup, E.hub_up, E.confirm_backup_trade, E.note_app_order, E._order_create, E.balance_prio_on) = saved
        E.PRIO["until"] = 0.0
    reset(); F["held"] = held(T, T2, T3, "KXNBAGAME-26NOV19AAABBB-AAA", "KXNBAGAME-26NOV19CCCDDD-CCC", "KXNBAGAME-26NOV19EEEFFF-EEE", "KXNBAGAME-26NOV19GGGHHH-GGG")
    E.RTS["poll_every"] = 0.0
    for i in range(10):
        E.rts_pass(now + i)
    gets0 = BR["calls"]
    E.rts_pass(now + 11)
    R["polls_per_pass_cap"] = BR["calls"] - gets0 <= E.RTS["polls_per_pass"] + 1        # <= the capped state reads + the list + positions + score-free reads
    # ---- D/E: size stays 1 even when sizing evidence would scale it; a 1-contract position works; only YES is asked about; the 1c margin is pinned
    reset(); real_lim = E.rts_limits
    E.rts_limits = lambda now_=None: {"max_live": 8, "share": 1.0, "size_max": 5, "scale": 1.0}
    try:
        E.rts_pass(now)
    finally:
        E.rts_limits = real_lim
    R["size_stays_one"] = len(BR["posts"]) == 1 and BR["posts"][0]["count"] == "1.00"
    reset(); F["held"] = held(T, cost="0.40", n="1.00"); E.rts_pass(now)
    R["one_contract_position"] = len(BR["posts"]) == 1 and BR["posts"][0]["count"] == "1.00"
    R["posterior_yes_only"] = bool(F["sides"]) and set(F["sides"]) == {"yes"}
    R["floor_margin_pinned"] = E.RTS["floor_c"] == 1.0 and abs(E.rts_price(0.60, E.RTS["floor_c"]) - 0.65) < 1e-9
    # ---- switch OFF (the old behaviour): old share only (0 = nothing), old fixed price, never a re-price, orders from the new path taken down
    reset(); F["allflag"] = False; F["held"] = held(T, T2, T3)
    for i in range(5):
        E.rts_pass(now + i)
    R["off_old_share_nothing"] = len(BR["posts"]) == 0
    reset(); F["allflag"] = False; E.RTS["share"] = 1.1; E.rts_pass(now)
    R["off_old_price"] = len(BR["posts"]) == 1 and abs(float(BR["posts"][0]["price"]) - max(E.rts_price(cost_each), 0.52)) < 1e-6
    F["post"] = {"p": 0.95, "evid": 0.0}; E.rts_pass(now + wait_s + 5)
    R["off_never_reprices"] = len(BR["posts"]) == 1 and BR["cancels"] == []
    reset(); E.rts_pass(now)
    F["allflag"] = False; E.RTS_ST["all_flag"] = (0.0, False); E.rts_pass(now + 1)
    R["off_takes_down_new_orders"] = len(live(E)) == 0 and BR["cancels"] == ["o1"]
    reset(); F["flag"] = False; E.rts_pass(now)
    R["master_switch_off_nothing"] = len(BR["posts"]) == 0
    reset(); F["allflag"] = None; E.rts_pass(now)                          # an unreadable settings file reads OFF
    R["unreadable_reads_off"] = len(BR["posts"]) == 0 and E.rts_all_on(now) is False
    # ---- pure pieces
    mv0, w0, c0_ = E.rts_hyst(0.02, 0.0)
    mv1, w1, c1_ = E.rts_hyst(0.02, 1.0)
    mv2, w2, c2_ = E.rts_hyst(0.06, 0.0)
    R["hyst_scales"] = mv1 < mv0 and w1 < w0 and c1_ > c0_ and mv2 > mv0 and w2 > w0 and E.rts_hyst(float("nan"), None)[0] >= mv0
    R["reserve_nets_hold_value"] = all((lambda a: a is not None and a - E.single_fee(a, 1) >= p + 0.05 - 1e-9 and (a - 0.01) - E.single_fee(a - 0.01, 1) < p + 0.05)(E.rts_reserve(p, 0.0))
                                       for p in (0.2, 0.5, 0.7, 0.9)) and E.rts_reserve(0.99, 0.0) is None and E.rts_reserve(None, 0.0) is None
    return R


spec = importlib.util.spec_from_file_location("E", ENG_PATH)
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)
REAL = scenarios(E, "real")
for k, v in REAL.items():
    ok("rts-all: " + k, v is True)

# ---- registration everywhere the other kill switches are
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read() if os.path.exists("wtest/combo_watcher.py") else open(os.path.join(os.environ.get("REPO", "."), "watcher/combo_watcher.py"), encoding="utf-8").read()
JS = open("wtest/spa/settings.js", encoding="utf-8").read() if os.path.exists("wtest/spa/settings.js") else open(os.path.join(os.environ.get("REPO", "."), "watcher/spa/settings.js"), encoding="utf-8").read()
ok("rts-all: default False (= on) in CFG", E.DEFAULTS.get("resting_all_off") is False)
ok("rts-all: shared key", "resting_all_off" in E.SHARED_KEYS)
ok("rts-all: engine registers it in CFG, SHARED_KEYS, WATCHER_SYNCED and switch()", len(re.findall(r'"resting_all_off"', ENG)) >= 4)
ok("rts-all: watcher SYNCED and SET_KEYS", WAT.count('"resting_all_off"') >= 2)
row = re.search(r"tgl\('resting_all_off'.*", JS)
ok("rts-all: settings row exists, plain words, no dollar sign", row is not None and "$" not in row.group(0))
ok("rts-all: no balance is logged by the new code", "balance" not in ENG.split("def rts_reserve", 1)[1].split("def rts_check_recent", 1)[0].lower())
ok("rts-all: the ask body is still the one builder (no second path posts an ask)", ENG.count('"post_only": True') == 1)

# ---- the real switch reader on a real settings file (tri-state, strict)
import json
real_ka = importlib.util.module_from_spec(importlib.util.spec_from_file_location("E2", ENG_PATH)); real_ka.__spec__.loader.exec_module(real_ka)
sp = os.path.join(TMP, "settings.json")
real_ka.MAIN_SAVED = sp
real_ka.RTS_ST["flag"] = (time.time() + 1e6, True)
def sw(v):
    real_ka.RTS_ST["all_flag"] = (0.0, False)
    if v == "bad":
        open(sp, "w").write("not json")
    else:
        open(sp, "w").write(json.dumps(v))
    return real_ka.rts_all_on(1.0e9 if False else time.time())
real_ka.RTS_ST["flag"] = (time.time(), True)
ok("rts-all: default key missing = ON", sw({}) is True)
ok("rts-all: clean False = ON", sw({"resting_all_off": False}) is True)
ok("rts-all: True = OFF", sw({"resting_all_off": True}) is False)
ok("rts-all: junk string = OFF", sw({"resting_all_off": "junk"}) is False)
ok("rts-all: unreadable file = OFF", sw("bad") is False)

# ---- MUTANTS
MUT = [
    ("double-sell: open-orders guard removed and a re-price places after an unconfirmed cancel", [("            if rts_open_orders(tk):                                        # (1)", "            if False:  # (1)"),
      ("    if not ok:\n        rts_cancel_fail(", "    if False:\n        rts_cancel_fail("),
      ("    if st not in (\"canceled\", \"cancelled\", \"expired\") or filled is None or filled > float(tr.get(\"filled\") or 0) + 1e-9:", "    if False:")], ("unconfirmed_cancel_no_place_call", "one_at_a_time")),
    ("re-price places even when the old order filled (and no fill grace)", [("    if st not in (\"canceled\", \"cancelled\", \"expired\") or filled is None or filled > float(tr.get(\"filled\") or 0) + 1e-9:", "    if False:"),
      ("        if all_on and now - (RTS_ST.get(\"fill_at\") or {}).get(tk, 0) < RTS[\"fill_grace\"]:", "        if False:")], ("filled_at_cancel_no_new_order", "partial_fill_at_cancel_no_new_order")),
    ("no fill grace after a fill (a lagging positions read can re-sell)", "        if all_on and now - (RTS_ST.get(\"fill_at\") or {}).get(tk, 0) < RTS[\"fill_grace\"]:", "        if False:", ("filled_no_scan_replace_in_grace", "fill_seen_then_lagging_positions_no_ask")),
    ("one transient 429 trips the module", "        if c[coid] >= RTS[\"cancel_fail_max\"]:", "        if True:", ("one_429_on_confirm_no_trip",)),
    ("an unconfirmed cancel never trips", "        if c[coid] >= RTS[\"cancel_fail_max\"]:", "        if False:", ("repeated_unconfirmed_trips",)),
    ("switch off no longer trips at once", "        if not rts_all_on(now):\n            rts_trip(what, now)\n            return", "        if False:\n            return", ("off_trips_at_once_old_rule",)),
    ("account cooldown never quiets the module", "        return acct_cooldown_left() > 0 or BAL_COOL[\"until\"] > time.monotonic() or _BAL_FLIGHT.locked() or money_prio_active()", "        return False", ("cooldown_skips_tick", "cooldown_no_new_asks")),
    ("the sizing read cooling is ignored", "BAL_COOL[\"until\"] > time.monotonic() or ", "", ("bal_cool_no_new_asks",)),
    ("the sizing read in flight is ignored", " or _BAL_FLIGHT.locked()", "", ("bal_flight_no_new_asks",)),
    ("money-path priority is ignored", " or money_prio_active()", "", ("money_prio_no_new_asks",)),
    ("scan and probe run while quiet", "        if rts_on(now) and not d.get(\"tripped\") and not quiet:", "        if rts_on(now) and not d.get(\"tripped\"):", ("cooldown_no_new_asks", "bal_cool_no_new_asks")),
    ("this module's writes keep recorders yielding", "    if method != \"GET\" and not (getattr(_RTS_QUIET, \"on\", False) and rts_all_on(time.time())):", "    if method != \"GET\":", ("rts_write_does_not_hold_recorders",)),
    ("the quiet writes ignore the switch", "(getattr(_RTS_QUIET, \"on\", False) and rts_all_on(time.time()))", "getattr(_RTS_QUIET, \"on\", False)", ("off_rts_write_holds_recorders_as_before",)),
    ("a cooldown check ahead of the switch-off trip", "        if not rts_all_on(now):\n            rts_trip(what, now)\n            return\n        if acct_cooldown_left() > 0:", "        if acct_cooldown_left() > 0:\n            return\n        if not rts_all_on(now):\n            rts_trip(what, now)\n            return\n        if False:", ("off_failed_take_down_in_cooldown_trips",)),
    ("take-downs keep going after a 429", "RTS_ST.get(\"pass_429\") or ", "", ("stop_take_downs_after_429",)),
    ("the 429 flag is never reset per pass", "        RTS_ST[\"pass_429\"] = False\n        ctx = ", "        ctx = ", ("pass_429_resets_each_pass",)),
    ("no Retry-After captured from a 429 response", "            err.retry_after = (getattr(r, \"headers\", None) or {}).get(\"Retry-After\")", "            err.retry_after = None", ("order_fail_captures_retry_after", "real_429_response_carries_retry_after")),
    ("time-is-up orders are not put last", "            items.sort(key=lambda it: rts_down_rank(it[1], d, pos, now, cap_hit))", "            pass", ("hazard_before_time_up",)),
    ("time-up rank ignores a position that is gone or smaller", "        if pos is not None:\n            p = pos.get(tr[\"tk\"])\n            if not p or p[\"n\"] < float(tr.get(\"n\") or 0) - float(tr.get(\"filled\") or 0) - 1e-9:\n                return 0\n        return 1", "        return 1", ("down_rank_position_gone_is_0", "down_rank_position_smaller_is_0")),
    ("time-up rank ignores a hit per-pass cap", "or not CFG.get(\"auto_sell\") or cap_hit:\n            return 0", "or not CFG.get(\"auto_sell\"):\n            return 0", ("down_rank_cap_hit_is_0",)),
    ("time-up rank is always 0", "                return 0\n        return 1\n    except Exception:\n        return 0", "                return 0\n        return 0\n    except Exception:\n        return 0", ("down_rank_time_up_only_is_1",)),
    ("quiet passes are not counted", "            rts_quiet_count(rts_quiet_cause(now))", "            pass", ("quiet_passes_counted_by_cause",)),
    ("take-down start never rotates", "            RTS_ST[\"rot\"] = int(RTS_ST.get(\"rot\", 0)) + int(ctx.get(\"down_tried\", 0))", "            pass", ("take_down_start_rotates",)),
    ("the take-down cap applies with the switch off", "\"down_left\": RTS[\"down_per_pass\"] if all_on else 10 ** 9}", "\"down_left\": RTS[\"down_per_pass\"]}", ("off_has_no_take_down_cap",)),
    ("own 429 starts a cooldown with the switch off", "if rts_all_on(now) and (getattr(err, \"status\", None) == 429", "if (getattr(err, \"status\", None) == 429", ("off_own_429_no_cooldown",)),
    ("account cooldown skips the take-downs too", "        reason = \"Pause is on\"", "        reason = \"Pause is on\" if not rts_quiet(now) else None", ("cooldown_pause_still_cancels",)),
    ("cooldown skips the opposite-bet check", "                pos = rts_trip_check(d, now)", "                pos = None if quiet else rts_trip_check(d, now)", ("cooldown_opposite_position_trips",)),
    ("no cap on take-downs per pass", "RTS_ST.get(\"pass_429\") or ctx.get(\"down_left\", 1) <= 0", "RTS_ST.get(\"pass_429\")", ("take_downs_capped_per_pass",)),
    ("cancel failures during a cooldown count toward the trip", "        if acct_cooldown_left() > 0:                                       # Kalshi is rate-limiting: that failure", "        if False:                                       # Kalshi is rate-limiting: that failure", ("cooldown_failures_do_not_trip",)),
    ("executed without a count is not treated as a fill", "            filled = max(float(filled or 0), float(tr.get(\"n\") or 0))", "            pass", ("executed_no_count_is_a_fill",)),
    ("an unknown fill count is treated as unchanged", "or filled is None or filled > float(tr.get(\"filled\") or 0) + 1e-9:", "or filled > float(tr.get(\"filled\") or 0) + 1e-9:", ("unknown_fill_count_no_new_order",)),
    ("own 429 does not start the cooldown", "                    acct_cooldown_start(cool_err) ", "                    pass ", ("own_429_starts_cooldown",)),
    ("the cooldown ignores Kalshi's Retry-After", "                        cool_err = RuntimeError(\"429\")", "                        cool_err = err; ra = None; _ = RuntimeError(\"429\")", ("own_429_starts_cooldown",)),
    ("size scales up with the biased evidence", "min(1 if rts_all_on(now) else int(rts_limits(now)[\"size_max\"]), held)", "min(int(rts_limits(now)[\"size_max\"]), held)", ("size_stays_one",)),
    ("below-cost rest: floor dropped from the target and the final guard", [("price = min(0.99, math.ceil(max(floor_p, res, float(book[\"ask\"])) * 100 - 1e-9) / 100.0)", "price = min(0.99, math.ceil(max(res, float(book[\"ask\"])) * 100 - 1e-9) / 100.0)"),
      ("        if price < floor_p - 1e-9:\n            return None, floor_p, \"no price under 99c clears cost and fees\"\n        return price, floor_p, None", "        return price, floor_p, None"),
      ("        if price <= float(book[\"bid\"]) or price < floor_p - 1e-9 or price - single_fee(price, n) < cost_each + single_fee(cost_each) - 1e-9:", "        if price <= float(book[\"bid\"]):")], ("low_post_rests_at_floor", "reprice_floor")),
    ("churn cap removed", " or done >= cap:", ":", ("churn_cap",)),
    ("minimum move removed", "abs(price - float(tr[\"price\"])) * 100.0 < move_c - 1e-9 or ", "", ("small_move_no_churn",)),
    ("minimum wait removed", " or now - float(tr.get(\"posted_at\") or 0) < wait_s", "", ("too_soon_no_reprice",)),
    ("per-pass re-price cap removed", "ctx.get(\"rp_left\", 0) > 0", "True", ("per_pass_cap",)),
    ("switch ignored (always on)", "        v = kill_allows(\"resting_all_off\") is True", "        v = True", ("off_old_share_nothing", "off_never_reprices", "unreadable_reads_off")),
    ("an unreadable switch reads ON", "        v = kill_allows(\"resting_all_off\") is True", "        v = kill_allows(\"resting_all_off\") is not False", ("unreadable_reads_off",)),
    ("a re-price is logged as an expiry (pollutes the evidence)", "\"repriced\" if str(note).startswith(\"re-price\") else \"canceled\"", "\"canceled\"", ("reprice_not_a_loss_event",)),
    ("switch off does not take down the new orders", "    elif tr.get(\"src\") == \"posterior\" and not rts_all_on(now):", "    elif False:", ("off_takes_down_new_orders",)),
    ("combos may be rested", [("        cands = sorted((t for t, p in pos.items() if p[\"n\"] >= 1 and not is_combo(t) and t not in have", "        cands = sorted((t for t, p in pos.items() if p[\"n\"] >= 1 and t not in have"),
      ("        if is_combo(tk) or fs_iced(tk):", "        if fs_iced(tk):")], ("combo_never",)),
    ("another seller's yield is not respected", "        if now - RTS_ST[\"yielded\"].get(tk, 0) < RTS[\"yield_wait\"]:", "        if False:", ("no_replace_after_yield",)),
    ("price ignores the live chance", "    need = float(p) + LVP[\"edge_base\"]", "    need = 0.5 + LVP[\"edge_base\"]", ("price_follows_chance", "price_from_posterior")),
    ("live-order ceiling ignored", [("        if len(rts_state_live(d)) >= (RTS[\"all_live_cap\"] if all_on else lim[\"max_live\"]):\n            return \"the waiting-order limit", "        if False:\n            return \"the waiting-order limit"),
      ("    if len(rts_state_live(d)) >= (RTS[\"all_live_cap\"] if all_on else lim[\"max_live\"]) or not rts_on(now)", "    if not rts_on(now)")], ("all_cap",)),
    ("daily cash-out limit ignores waiting orders", "sold_today() + len(rts_state_live(d)) + 1 + rts_cap_reserve(lim) > lim", "sold_today() + 1 + rts_cap_reserve(lim) > lim", ("daily_limit_counts_waiting",)),
]
for i, m in enumerate(MUT):
    if isinstance(m[1], list):
        name, pairs, props = m
    else:
        name, a, b, props = m
        pairs = [(a, b)]
    if any(ENG.count(x) != 1 for x, _y in pairs):
        ok("mutant applies once: " + name, False)
        continue
    src = ENG
    for x, y in pairs:
        src = src.replace(x, y)
    try:
        M = load(src, "m%d" % i)
        got = scenarios(M, "m%d" % i)
    except Exception as err:
        got = {p: False for p in props}
        print("note: mutant %s raised %s" % (name, type(err).__name__))
    ok("mutant caught: " + name, all(REAL.get(p) is True for p in props) and any(got.get(p) is not True for p in props))
