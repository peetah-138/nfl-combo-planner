# CHECK: group=engine
# Profit-harvest self-brake (#1266). The harvest (`harvest_spring`, bars spring) now measures its own finished sales (sell_log.spring = 1) against holding to
# settlement, in log growth, shrunk toward "no evidence", and moves ONLY its required margin: pickier when it leaves money on the table, a little looser on a
# league with strong evidence. Never off (capped), the cost floor / fresh score / in play / two-sided book / Pause / cap / kill switch are untouched, and any
# missing or unreadable data = today's rule exactly. Faked Kalshi/score/settings; no balances. Ends with break-and-run mutants of the engine source.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
SRC = open("wahome/engine.py").read()


def load(src, name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py"); open(p, "w").write(src)
    spec = importlib.util.spec_from_file_location(name, p); M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
    _bd0 = M.book_depth; M.book_depth = lambda tk, max_age=60, _r=_bd0: None if max_age == 0 else _r(tk, max_age)   # (fresh sell) the automatic single sale's fresh book read: unreadable here = the saved price, as before
    M.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); M.HERE = tempfile.mkdtemp(); M.console_note = lambda *a, **k: None
    return M


ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
T = "KXNBAGAME-26NOV19LALBOS-LAL"
SCx = {"state": "in", "frac": 0.6, "me": 3, "opp": 10, "brk": False}
X = {"t": T, "kind": "win", "side": "yes", "n": 10.0, "cost": 4.0, "chance": 0.40, "state": "live", "sport": "nba", "label": "x"}
BID = 0.50


def seed(M, rows):
    """rows: (ticker, offer, cost, pays, frac, outcome, spring, result, done)"""
    M._ledger_table()
    for i, (tk, off, cost, pays, frac, oc, sp, res, done) in enumerate(rows):
        M.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, outcome, done, spring) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (1000.0 + i, tk, res, "smart", "single", "yes", off, cost, pays, frac, oc, done, sp))


def leak(n, tk=T):    # sold at 0.60 a contract, the pick then won: waiting would have paid $1 each
    return [(tk, 6.0, 4.0, 10.0, 1.0, "won", 1, "sold", 5.0) for _ in range(n)]


def good(n, tk=T):    # sold at 0.60, the pick then lost: the harvest saved the stake
    return [(tk, 6.0, 4.0, 10.0, 1.0, "lost", 1, "sold", 5.0) for _ in range(n)]


def battery(M, flags):
    res = []
    A = lambda c: res.append(bool(c))
    SB = M.SB
    # ---------------------------------------------------- per-sale delta (pure)
    row = {"offer": 6.0, "cost": 4.0, "pays": 10.0, "frac": 1.0, "outcome": "won"}
    dw, dl = M.spring_sale_delta(row), M.spring_sale_delta(dict(row, outcome="lost"))
    A(dw is not None and dw < 0 and dl is not None and dl > 0)                       # 1 gave up a win: negative; saved a loss: positive
    net_per = 0.6 - M.single_fee(0.6, 10)
    exp = (10 * net_per - 10.0) / 4.0
    A(abs(dw - exp) < 1e-9)                                                           # 2 exact value, rounded fee taken off the sale
    A(abs(dl - 10 * net_per / 4.0) < 1e-9)                                            # 3 lost: held pays nothing, so the whole net is saved (per dollar of cost)
    A(all(M.spring_sale_delta(dict(row, **k)) is None for k in ({"outcome": "void"}, {"outcome": None}, {"frac": 0.5}, {"cost": 0}, {"cost": -1},
         {"pays": 0.5}, {"offer": 0}, {"offer": None}, {"offer": float("nan")}, {"pays": 5.0, "offer": 6.0})))                    # 4 unscoreable = None (offer/pays >= 1 too)
    A(M.spring_sale_delta({}) is None and M.spring_sale_delta(None) is None)         # 5 junk never raises
    # ---------------------------------------------------- calc (pure)
    A(all(v["extra"] == 0.0 for v in M.spring_brake_calc([("nba", -1.0)] * (SB["min_pool"] - 1))["leagues"].values()))   # 6 too few anywhere: no move
    c = M.spring_brake_calc([("nba", -0.8)] * 20)
    e = c["leagues"]["nba"]["extra"]
    A(0 < e <= SB["max_tight"] and c["leagues"]["nba"]["state"] == "pickier")        # 7 steady losses tighten, capped
    A(M.spring_brake_calc([("nba", -5.0)] * 400)["leagues"]["nba"]["extra"] <= SB["max_tight"] + 1e-12)   # 8 never beyond the cap
    es = [M.spring_brake_calc([("nba", -0.6)] * k)["leagues"]["nba"]["extra"] for k in (5, 10, 20, 40, 80)]
    A(all(b >= a - 1e-12 for a, b in zip(es, es[1:])) and es[0] < es[-1])            # 9 more evidence = a bigger move (shrinkage, smooth)
    ds = [-0.02 * k for k in range(0, 60)]
    ex = [M.spring_brake_calc([("nba", d)] * 30)["leagues"]["nba"]["extra"] for d in sorted(ds, reverse=True)]
    A(all(b >= a - 1e-12 for a, b in zip(ex, ex[1:])))                                # 10 a worse record never tightens less
    A(all(abs(b - a) < 0.02 for a, b in zip(ex, ex[1:])))                              # 11 smooth: no jump between neighbours
    A(M.spring_brake_calc([("nba", 0.8)] * (SB["loose_min_n"] - 1))["leagues"]["nba"]["extra"] == 0.0)   # 12 good but thin: never looser
    cl = M.spring_brake_calc([("nba", 0.8)] * 60)["leagues"]["nba"]
    A(-SB["max_loose"] - 1e-12 <= cl["extra"] < 0 and cl["state"] == "looser")       # 13 strong, steady wins loosen a little, capped
    noisy = [("nba", 4.0)] * 20 + [("nba", -3.6)] * 20                                # mean slightly positive, huge spread
    A(M.spring_brake_calc(noisy)["leagues"]["nba"]["extra"] == 0.0)                  # 14 positive mean but not clearly: lower bound under 0, no loosen
    mix = M.spring_brake_calc([("nba", -0.8)] * 30 + [("nfl", 0.6)] * 30)["leagues"]
    A(mix["nba"]["extra"] > 0 and mix["nfl"]["extra"] <= 0)                           # 15 leagues are separate
    thin = M.spring_brake_calc([("nba", -4.0)] * 2 + [("nfl", 0.4)] * 40)["leagues"]
    A(thin["nba"]["extra"] < M.spring_brake_calc([("nba", -4.0)] * 40 + [("nfl", 0.4)] * 40)["leagues"]["nba"]["extra"])   # 16 a thin league is pulled to the pool
    A(M.spring_brake_calc([("nba", float("nan")), ("nba", None), ("nba", "x")])["pool"]["n"] == 0)   # 17 junk dropped
    A(M.spring_brake_calc([])["leagues"] == {})                                       # 18 empty
    # ---------------------------------------------------- the margin rule
    grid = [(p / 100.0, b / 100.0, e_ / 4.0) for p in range(1, 99, 7) for b in range(5, 96, 9) for e_ in range(5)]
    A(all(M.live_cut_cond(p, b, ev) == M.live_cut_cond(p, b, ev, 0.0) for p, b, ev in grid))   # 19 extra 0 = the old rule exactly
    A(all((not M.live_cut_cond(p, b, ev, 0.05)) or M.live_cut_cond(p, b, ev) for p, b, ev in grid))   # 20 pickier is never more willing
    A(all((not M.live_cut_cond(p, b, ev)) or M.live_cut_cond(p, b, ev, -0.01) for p, b, ev in grid))  # 21 looser is never less willing
    A(M.live_cut_cond(0.3, 0.9, 1.0, -50.0) == M.live_cut_cond(0.3, 0.9, 1.0, -0.5) and not M.live_cut_cond(0.89, 0.9, 1.0, -50.0))   # 22 the margin has a floor
    A(M.live_cut_cond(0.3, 0.9, 1.0, float("nan")) == M.live_cut_cond(0.3, 0.9, 1.0) and M.live_cut_cond(0.3, 0.9, 1.0, "x") == M.live_cut_cond(0.3, 0.9, 1.0))   # 23 junk extra = none
    bid = 0.5; netp = bid - M.FEE_RATE * bid * (1 - bid)
    A(not M.harvest_cond(0.05, bid, 1.0, netp + 0.001, None, -0.01) and M.harvest_cond(0.05, bid, 1.0, netp - 0.001, None, -0.01))   # 24 cost floor holds with a looser margin
    A(M.harvest_cond(0.01, bid, 1.0, 0.40, None, M.SB["max_tight"]))                  # 25 NEVER OFF: at the full tightening a low posterior still sells
    A(not M.harvest_cond(netp - 0.03, bid, 1.0, 0.40, None, M.SB["max_tight"]) and M.harvest_cond(netp - 0.03, bid, 1.0, 0.40, None, 0.0))   # 26 the tightening bites
    return res


def battery_db(M, flags):
    res = []
    A = lambda c: res.append(bool(c))
    SB = M.SB
    def fresh(rows):
        M.store_x("delete from sell_log"); SB_reset(M); seed(M, rows)
    def SB_reset(M_):
        M_.SB_CACHE["at"] = 0.0; M_.SB_CACHE["v"] = None
    M._ledger_table()
    A(M.STORE.get("sell_spring"))                                                    # 1 the column exists
    SB_reset(M)
    A(M.spring_brake_extra("nba") == 0.0 and M.spring_brake_table(force=True)["pool"]["n"] == 0)   # 2 no sales: today's rule
    fresh(leak(20))
    t = M.spring_brake_table(force=True)
    A(t["pool"]["n"] == 20 and t["leagues"]["nba"]["extra"] > 0 and M.spring_brake_extra("nba") > 0)   # 3 leaking harvest tightens, read from the file
    A(M.spring_brake_extra("nfl") == 0.0 and M.spring_brake_extra(None) == 0.0 and M.spring_brake_extra("zzz") == 0.0)   # 4 other leagues untouched
    fresh(good(40))
    A(M.spring_brake_table(force=True)["leagues"]["nba"]["extra"] < 0)               # 5 a harvest that saves losses loosens a little
    fresh(leak(20) + [(T, 6.0, 4.0, 10.0, 1.0, None, 1, "sold", None)] * 50 + [(T, 6.0, 4.0, 10.0, 1.0, "void", 1, "sold", 5.0)] * 50)
    A(M.spring_brake_table(force=True)["pool"]["n"] == 20)                            # 6 open and void sales are never scored
    fresh(leak(20) + [(T, 6.0, 4.0, 10.0, 1.0, "won", 1, "sold", None)] * 50)
    A(M.spring_brake_table(force=True)["pool"]["n"] == 20)                            # 6b a sale not yet marked done is never scored, even when it already has an outcome
    fresh(leak(20) + [(T, 6.0, 4.0, 10.0, 1.0, "won", None, "sold", 5.0)] * 50 + [(T, 6.0, 4.0, 10.0, 1.0, "won", 0, "sold", 5.0)] * 50)
    A(M.spring_brake_table(force=True)["pool"]["n"] == 20)                            # 7 only tagged (spring) sales count
    fresh(leak(20) + [(T, 6.0, 4.0, 10.0, 1.0, "won", 1, "failed", 5.0)] * 50)
    A(M.spring_brake_table(force=True)["pool"]["n"] == 20)                            # 8 a harvest that did not sell is not a sale
    fresh(leak(20) + [("KXNFLGAME-26NOV19KCBUF-KC", 6.0, 4.0, 10.0, 1.0, "lost", 1, "sold", 5.0)] * 6)
    t = M.spring_brake_table(force=True)
    A(t["leagues"]["nba"]["n"] == 20 and t["leagues"]["nfl"]["n"] == 6)               # 9 leagues come from the ticker, as the harvest's own league key does
    fresh(leak(400) + good(400))                                                      # rows is the newest 400: the good ones are newer (ts later)
    A(M.spring_brake_table(force=True)["pool"]["n"] == 400)                           # 10 bounded read
    # cache: reused until the TTL, read again after it
    fresh(leak(20)); M.spring_brake_table(0.0 + 5000.0, force=True)
    M.store_x("delete from sell_log"); seed(M, good(40))
    A(M.spring_brake_table(5000.0 + SB["ttl"] - 5)["leagues"]["nba"]["extra"] > 0)    # 11 inside the TTL: the cached answer
    A(M.spring_brake_table(5000.0 + SB["ttl"] + 5)["leagues"]["nba"]["extra"] < 0)    # 12 after it: re-read
    # fail closed
    fresh(leak(20)); real = M.store_rows_strict
    def boom(*a, **k): raise RuntimeError("busy")
    M.store_rows_strict = boom; SB_reset(M)
    A(M.spring_brake_table(force=True) is None and M.spring_brake_extra("nba") == 0.0)   # 13 unreadable history: today's rule
    M.store_rows_strict = real
    A(M.spring_brake_extra("nba") == 0.0)                                              # 14 the failure is remembered for err_ttl (neutral), no hammering
    SB_reset(M); M.STORE["sell_spring"] = False
    A(M.spring_brake_extra("nba") == 0.0)                                              # 15 no tag column: neutral
    M.STORE["sell_spring"] = True; SB_reset(M)
    A(M.spring_brake_extra("nba") > 0)                                                 # 16 and back when it returns
    # plain words
    for rows in ([], leak(3), leak(20), good(60)):
        fresh(rows); w = M.spring_brake_words(M.spring_brake_table(force=True)); v = M.spring_brake_view()
        A(isinstance(w, str) and w and "$" not in w and v["words"] == w)               # 17-20 plain English, no dollar figures
    fresh(leak(20)); A("pickier" in M.spring_brake_words(M.spring_brake_table(force=True)) or "pickier" in M.spring_brake_words())   # 21 says what it is doing
    fresh(leak(20)); mk = M.spring_brake_table(force=True)
    pw = dict(mk, pool=dict(mk["pool"], mean=-9.0, hat=0.5)); A("better than waiting" in M.spring_brake_words(pw))   # 22a the words use the shrunk value, not the raw mean
    pw = dict(mk, pool=dict(mk["pool"], mean=9.0, hat=-0.5)); A("worse than waiting" in M.spring_brake_words(pw))    # 22b
    real_on = M.bars_spring_on; M.bars_spring_on = lambda: False
    A("switched off" in M.spring_brake_words(mk) and "switched off" in M.spring_brake_view()["words"])                # 22c the kill switch is said plainly
    A(M.spring_brake_view()["off"] is True)                                           # 22d the view says the switch is off (the app drops the subtitle, shows the line)
    M.bars_spring_on = real_on
    A(M.spring_brake_view()["off"] is False)
    fresh(good(60)); gw = M.spring_brake_words(M.spring_brake_table(force=True))
    A(gw.endswith(".") and "no change" not in gw)                                      # 22e plain ending (#1277)
    fresh(good(60)); mk2 = M.spring_brake_table(force=True)
    quiet = dict(mk2, leagues={k: dict(v, state="steady") for k, v in mk2["leagues"].items()})
    A(M.spring_brake_words(quiet).endswith("; nothing is being adjusted."))
    M.store_rows_strict = boom; SB_reset(M)
    A("could not read" in M.spring_brake_view()["words"] and M.spring_brake_view()["n"] == 0)   # 22 unreadable: said plainly
    M.store_rows_strict = real; SB_reset(M)
    return res


def battery_e2e(M, flags):
    res = []
    A = lambda c: res.append(bool(c))
    now = time.time()
    M.kill_allows = lambda k: flags.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    M.BOOK_DEPTH.clear(); M.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53, "spread": 0.03})
    model = {"v": 0.10}
    M._ecs_model = lambda t, pre, sc: model["v"]
    M.chooser_live_fraction = lambda lg, act, n=None: 1.0
    M.chooser_grad_act_ok = lambda *a, **k: (True, "")
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SCx, "")
    M.single_pre = lambda x: 0.55
    M.at_break = lambda sc: False
    M.store_x("delete from sell_log"); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    def hs(mq):
        model["v"] = mq; M.LVP_CACHE.clear(); return M.harvest_spring(X, BID, now)
    A(hs(0.10) and hs(0.40) and not hs(0.60))                                          # 1 no history: the old rule (borderline 0.40 sells, 0.60 does not)
    seed(M, leak(60)); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    ex = M.spring_brake_extra("nba", now)
    A(ex > 0)
    A(hs(0.10) and not hs(0.40))                                                       # 2 leaking: the borderline sale is now declined, a clear one still goes (never off)
    M.store_x("delete from sell_log"); seed(M, good(60)); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    A(M.spring_brake_extra("nba", now) < 0)
    A(hs(0.10) and hs(0.40) and hs(0.455) and not hs(0.60))                            # 3 doing well: a hair looser at the edge, still not a profit-at-any-price
    # the loose side never buys what the cost floor forbids
    model["v"] = 0.01; M.LVP_CACHE.clear()
    A(not M.harvest_spring(dict(X, cost=6.0), BID, now))                               # 4 a loss is never harvested, whatever the record
    A(not M.harvest_spring(dict(X, kind="spread"), BID, now))                          # 5 only game winners
    flags["bars_spring_off"] = False; M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    A(not M.harvest_spring(X, BID, now))                                                # 6 the kill switch still wins
    flags.clear(); M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    M.store_x("delete from sell_log"); seed(M, leak(60)); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    M.chooser_grad_act_ok = lambda *a, **k: (False, "paused")
    A(not hs(0.01))                                                                    # 7 Pause / cap still win
    M.chooser_grad_act_ok = lambda *a, **k: (True, "")
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (None, "stale")
    A(not hs(0.01))                                                                    # 8 a stale score still wins
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SCx, "")
    M.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    A(hs(0.40))                                                                        # 9 history unreadable: the old rule (0.40 sells again)
    # the live cut never reads the brake
    A(M.live_cut_cond(0.3, 0.6, 1.0) == M.live_cut_cond(0.3, 0.6, 1.0, 0.0))           # 10 the loss cut's rule is unchanged
    return res


def battery_part(M, flags):
    """A part fill of a harvest sale is recorded as the part it was (frac, contracts, offer, cost) and never scored as a whole sale."""
    res = []
    A = lambda c: res.append(bool(c))
    now = time.time()
    M.kill_allows = lambda k: flags.get(k, True); M.LV_FLAGS.clear(); M.LVP_CACHE.clear()
    M.BOOK_DEPTH.clear(); M.BOOK_DEPTH[T] = (now, {"bid": BID, "ask": 0.53, "spread": 0.03})
    M._ecs_model = lambda t, pre, sc: 0.10
    M.chooser_live_fraction = lambda lg, act, n=None: 1.0
    M.chooser_grad_act_ok = lambda *a, **k: (True, "")
    M.fresh_live_score = lambda tk, sd, nw=None, loose=False: (SCx, "")
    M.single_pre = lambda x: 0.55
    M.at_break = lambda sc: False
    logs = []; fill = {"n": None}
    M.log_decision = lambda rec: logs.append(rec); M.console_note = lambda m: None
    M.sell_single_now = lambda t, side, n, bid, coid=None: (fill["n"] if fill["n"] is not None else int(n), None)
    M.resting_single_sells = lambda: set(); M.order_unsure = lambda t: False; M.auto_cap_reached = lambda: False
    M.hands_off = lambda t: False; M.sell_held = lambda out: False; M.manual_selling = lambda t: False
    M.sell_backoff_left = lambda *a, **k: 0; M.salebar_blocks = lambda rec: (False, "")
    M.more_settings = lambda: {"a": False, "b": False}; M.more_eval = lambda x, m: {"a": {"would": False}, "b": {"would": False}, "q": 0.4, "age": 0, "bid": None, "ask": None}
    M.more_shadow = lambda *a, **k: None; M.cut_loss_single_check = lambda x, loss: (False, 0)
    M.sell_declined_note = lambda *a, **k: None
    M.ride_lam = lambda *a, **k: 1.0; M.knob_exit_prm = lambda *a, **k: {}
    M.smart_params = lambda *a, **k: {"floor": 1.1, "lam": 0.5, "loss": None}
    M.store_x("delete from sell_log"); M.SB_CACHE["at"] = 0.0; M.SB_CACHE["v"] = None
    def run(n_fill):
        fill["n"] = n_fill; logs.clear(); M.LVP_CACHE.clear(); M.MINE["peak"] = {}; M.SPRING_HIT.clear()
        M.BOOK_DEPTH[T] = (time.time(), {"bid": BID, "ask": 0.53, "spread": 0.03})
        M.SINGLES.update(at=time.time(), items=[dict(X, label="x")], mk={T: {"yes_bid_dollars": "0.50", "yes_ask_dollars": "0.53"}})
        M.smart_sell_singles()
        return [r for r in logs if r.get("result") == "sold"]
    whole = run(None)
    A(len(whole) == 1 and whole[0].get("spring") is True and not whole[0].get("frac") and whole[0]["pays"] == 10.0)       # 1 a whole fill is recorded as before
    part = run(4)
    A(len(part) == 1 and part[0].get("spring") is True and abs(part[0]["frac"] - 0.4) < 1e-9 and part[0]["pays"] == 10.0 and abs(part[0]["offer"] - 2.0) < 1e-9 and abs(part[0]["cost"] - 4.0) < 1e-9)   # 2 the house layout: offer = the part, pays and cost = the full position
    pr = dict(part[0], chance=0.40, ask=0.53)
    ex = M.knob_sale_expect(dict(pr, kind="single"))
    A(abs(pr["pays"] * pr["frac"] - 4.0) < 1e-9 and abs(pr["cost"] * pr["frac"] - 1.6) < 1e-9 and ex is not None and abs(ex[0] - 1.93) < 0.02 and abs(ex[1] - 1.47) < 0.03)   # 2b readers that multiply by frac see the true 4 contracts, not 1.6
    row = dict(offer=part[0]["offer"], cost=part[0]["cost"], pays=part[0]["pays"], frac=part[0]["frac"], outcome="won")
    A(M.spring_sale_delta(row) is None and M.spring_sale_delta(dict(row, frac=1.0)) is not None)                        # 3 and it is never scored as a whole sale
    return res


def both(M, flags):
    M.kill_allows = lambda k: flags.get(k, True)
    return battery(M, flags) + battery_db(M, flags) + battery_e2e(M, flags) + battery_part(M, flags)


flags = {}
E = load(SRC, "E")
base = both(E, flags)
ok("A the real engine passes every check below", all(base), [i + 1 for i, r in enumerate(base) if not r])
print("   %d checks" % len(base))

# static: the app line, the analytics key, and no dollar sign in the new words
_sp = "wtest/spa/scoreboard.js" if os.path.exists("wtest/spa/scoreboard.js") else "watcher/spa/scoreboard.js"
spa = open(_sp).read() if os.path.exists(_sp) else ""
ok("B1 the scoreboard shows the plain-English harvest line", "pbSpring" in spa and "an&&an.spring_brake" in spa and "${pbSpring(an)}" in spa)
ok("B2 analytics() carries it", 'out["spring_brake"] = spring_brake_view()' in SRC)
ok("B3 the harvest asks the brake with its own league and nothing else changed in the call", 'spring_brake_extra(post["league"], now)' in SRC)
ok("B4 the live loss cut does not ask the brake", "live_cut_cond(post[" not in SRC.split("def live_cut_leg")[1].split("\ndef ")[0] or "extra" not in SRC.split("def live_cut_leg")[1].split("\ndef ")[0])

# ---------------------------------------------------------------- mutants
MUT = {
    "brake not passed to the margin rule": ("(live_cut_cond(p, bid, evid, extra) if extra else live_cut_cond(p, bid, evid))", "live_cut_cond(p, bid, evid)"),
    "harvest does not ask the brake": ('single_fee(b, max(1, int(math.floor(n + 1e-6)))), spring_brake_extra(post["league"], now))', 'single_fee(b, max(1, int(math.floor(n + 1e-6)))))'),
    "tightening sign flipped": ('extra = SB["max_tight"] * min(1.0, -hat / SB["scale"])', 'extra = -SB["max_tight"] * min(1.0, -hat / SB["scale"])'),
    "tightening uncapped (could switch the harvest off)": ('extra = SB["max_tight"] * min(1.0, -hat / SB["scale"])', 'extra = SB["max_tight"] * min(100.0, -hat / SB["scale"])'),
    "no shrinkage to the pool": ('hat = (sum(ds) + SB["k_league"] * pool_hat) / (k + SB["k_league"])', 'hat = sum(ds) / k'),
    "no pooled shrinkage": ("pool_hat = tot / (n + SB[\"k_pool\"])", "pool_hat = tot / n"),
    "no minimum evidence": ('    if n < SB["min_pool"]:\n        for lg', '    if False:\n        for lg'),
    "loosens without a lower bound": ("            if lcb > 0:", "            if True:"),
    "loosens on thin evidence": ('elif k >= SB["loose_min_n"]:', "elif k >= 2:"),
    "loosening uncapped": ('extra = -SB["max_loose"] * min(1.0, lcb / SB["scale"])', 'extra = -1.0 * (lcb / SB["scale"])'),
    "margin has no floor": ('edge = max(edge + (float(extra) if _ecg_num(extra) else 0.0), LVP["edge_base"] * 0.5)', 'edge = edge + (float(extra) if _ecg_num(extra) else 0.0)'),
    "junk extra not ignored": ('(float(extra) if _ecg_num(extra) else 0.0)', '(float(extra))'),
    "voids and open sales scored": ('        if r.get("outcome") not in ("won", "lost"):\n            return None\n        offer, cost, pays = r.get("offer")', '        offer, cost, pays = r.get("offer")'),
    "sale fee ignored": ("net = offer - single_fee(bid, n) * pays", "net = offer"),
    "a lost pick counted as paid": ('held = float(pays) if r["outcome"] == "won" else 0.0', 'held = float(pays)'),
    "unfinished (not done) sales scored": ("and outcome in ('won','lost') and done is not null order", "and outcome in ('won','lost') order"),
    "part fill recorded as a whole sale": ('if sold and rec.get("spring") and x.get("n") and sold < x["n"] - 1e-6:', 'if False:'),
    "part row scaled twice (pays and cost cut to the part)": ('"offer": round(sold * bid, 2)}', '"offer": round(sold * bid, 2), "pays": sold, "cost": round((x.get("cost") or 0) * sold / x["n"], 2)}'),
    "words use the raw mean": ('m = t["pool"].get("hat") or 0.0', 'm = t["pool"].get("mean") or 0.0'),
    "words ignore the kill switch": ('        if not bars_spring_on():\n            return "The profit harvest is switched off', '        if False:\n            return "The profit harvest is switched off'),
    "part sales scored as whole": ("or abs(fr - 1.0) > 1e-6 ", " "),
    "untagged sales counted": ("where spring = 1 and result = 'sold' ", "where result = 'sold' "),
    "unsold harvests counted": ("where spring = 1 and result = 'sold' ", "where spring = 1 "),
    "league ignored": ("pairs.append((bet_key([r.get(\"ticker\")]), d))", "pairs.append((\"all\", d))"),
    "cache never expires": ('0 <= now - c["at"] < (SB["ttl"] if c["v"] != "err" else SB["err_ttl"])', '0 <= now - c["at"] < 1e12'),
    "read error becomes a fresh pool": ('        except Exception:\n            out = "err"\n        c["at"], c["v"] = now, out', '        except Exception:\n            out = {"pool": {"n": 0, "mean": None, "hat": 0.0}, "leagues": {"nba": {"n": 1, "hat": -1.0, "extra": SB["max_tight"], "state": "pickier"}}}\n        c["at"], c["v"] = now, out'),
    "view shows dollars": ('s = f"Of {n} finished profit harvests, "', 's = f"Of {n} finished profit harvests ($), "'),
    "analytics line dropped": ('    out["spring_brake"] = spring_brake_view()', '    pass'),
}
for name, (a, b) in MUT.items():
    if SRC.count(a) != 1:
        ok(f"H mutant '{name}' applies", False, SRC.count(a)); continue
    try:
        M = load(SRC.replace(a, b), "M" + str(abs(hash(name))))
        f2 = {}
        r = both(M, f2)
        caught = not all(r)
        if name == "analytics line dropped":
            caught = 'out["spring_brake"] = spring_brake_view()' not in SRC.replace(a, b)
    except Exception:
        caught = True
    ok(f"H mutant '{name}' is caught", caught)
