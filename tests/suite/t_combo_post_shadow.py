# CHECK: group=engine
# Combo live-posterior shadow (cps_* in the engine, tools/combo_post_report.py). MEASURE ONLY: no order, no change to any sell decision.
#  A  the pure combine: each live leg's market price swapped for its posterior; clamps; legs left alone; nothing adjusted = None
#  B  the legs: only a live win pick on a fresh score, not at a break, with a model posterior, alone in its game
#  C  the row: exact values, hold/sell next to the fixed bar, throttle, rough and no-posterior skips, not-live = no row
#  D  kill switch combo_post_rec_off (default ON; True/junk/unreadable = no row) and the size guard's pause
#  E  retention (age and row cap), the settle labels (won, lost, cashed by its own picks)
#  F  the sell path: take_profit_reason answers the same with the shadow on, off or raising; nothing here trades; registered in all six places
#  G  tools/combo_post_report.py: agreement, first disagreement per combo and direction, edge sign, lower bound, verdict, read-only, no ticker printed
import os, re, io, sys, json, time, sqlite3, hashlib, tempfile, contextlib, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(REPO, "tools"))
import combo_post_report as CR
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
SJ = open(os.path.join(REPO, "watcher", "spa", "settings.js")).read()
NOW = 1_800_000_000.0
LAL, NYK, MIA = "KXNBAGAME-26NOV23LALBOS-LAL", "KXNBAGAME-26NOV23NYKMIA-NYK", "KXNBAGAME-26NOV23NYKMIA-MIA"
T1 = "KXMVECOMBO-AAA1"
KEY = "combo_post_rec_off"
REAL = {k: getattr(E, k) for k in ("cps_legs", "leg_score", "score_age", "live_posterior", "ticker_sport", "take_profit_reason", "cps_record")}


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def reset(off=None):
    # the engine's background writer may be mid-way through the last test's queued rows; let it finish before the table is
    # dropped, or it can write a stale row into the fresh table (a duplicate row, seen once in CI)
    E.mom_flush()
    for k, v in REAL.items():
        setattr(E, k, v)
    E.STORE["db"].execute("drop table if exists combo_post"); E.STORE["db"].commit()
    E.CPS.update(tbl=None, prune=0.0, max_rows=60000, keep_days=90)
    E.CPS["seen"].clear(); E.CPS["done"].clear()
    E.MOM["ops"] = []; E.MOM["db"] = None
    E.LV_FLAGS.clear(); E.LVP["flag_ttl"] = 0.0
    E.DBG["level"] = 0
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if off is not None:
        open(p, "w").write(off if isinstance(off, str) else json.dumps({KEY: off}))
    E.MAIN_SAVED = p
    E.CFG[KEY] = False


def rows():
    E.mom_flush()
    if not E.store_rows("select name from sqlite_master where name='combo_post'"):
        return []
    return [dict(r) for r in E.store_rows("select * from combo_post order by id")]


def hold(p=0.45, rough=False):
    return {"p": p, "pays": 10.0, "cost": 4.0, "rough": rough, "left": 2,
            "need": [(("yes", LAL), "Lakers"), (("yes", NYK), "Knicks")], "ch_of": {LAL: 0.7, NYK: 0.64}, "pre_of": {LAL: 0.6, NYK: 0.5}}


PRM = {"tp": 0, "trail": True, "cut_ok": False, "smart": True, "lam": 0.5, "floor": 1.0, "loss": None, "checkpoint": False}


def decide(h, real, live=True, prm=PRM):
    est = E.kalshi_discount(live) * h["p"] * h["pays"]
    d = E.exit_policy({"kind": "combo", "value": est, "real": real, "peak": est, "pays": h["pays"], "cost": h["cost"], "q": h["p"], "live": live}, prm)
    return est, d


def a_combine():
    c = E.cps_combine
    q, n = c(0.45, [(0.7, 0.8), (0.64, None)])
    ok("A one leg adjusted: q x posterior / market, the other left alone", n == 1 and abs(q - 0.45 * 0.8 / 0.7) < 1e-9, (q, n))
    q, n = c(0.45, [(0.7, 0.8), (0.5, 0.45)])
    ok("A two legs multiply", n == 2 and abs(q - 0.45 * (0.8 / 0.7) * (0.45 / 0.5)) < 1e-9, (q, n))
    ok("A no posterior on any leg = None", c(0.45, [(0.7, None), (0.5, None)]) == (None, 0) and c(0.45, []) == (None, 0))
    q, n = c(0.1, [(0.2, 0.99)])
    ok("A each ratio is held to the cap (4x): 0.1 x 4 = 0.4", n == 1 and abs(q - 0.4) < 1e-9, (q, n))
    q, n = c(0.4, [(0.9, 0.05)])
    ok("A and to the floor (0.25x)", abs(q - 0.1) < 1e-9, (q, n))
    q, n = c(0.9, [(0.5, 0.9), (0.5, 0.9), (0.5, 0.9)])
    ok("A the combo chance never leaves 0.001..0.999", q == 0.999, q)
    ok("A a market chance outside 2%..98%, a bad posterior or a junk number is skipped",
       c(0.45, [(0.01, 0.5), (0.99, 0.5), (0.5, 0.0), (0.5, 1.0), (None, 0.5), (0.5, float("nan"))]) == (None, 0))
    ok("A a combo chance of 0, 1 or junk = None", c(0.0, [(0.5, 0.6)]) == (None, 0) and c(1.0, [(0.5, 0.6)]) == (None, 0) and c("x", [(0.5, 0.6)]) == (None, 0))
    q, n = c(0.45, [(0.7, 0.7)])
    ok("A a posterior equal to the market changes nothing", n == 1 and abs(q - 0.45) < 1e-12)


def b_legs():
    reset()
    sc = {"state": "in", "frac": 0.5, "me": 60, "opp": 50, "detail": "Q3 5:00"}
    E.leg_score = lambda l: dict(sc)
    E.score_age = lambda sport, now=None: 10
    seen = []
    E.live_posterior = lambda tk, side, pre, s, now=None, **kw: (seen.append((tk, side, pre)), {"p": 0.8 if tk == LAL else 0.7, "mq": 0.8})[1]
    h = hold()
    out = E.cps_legs(h, NOW)
    ok("B a live win pick with a model posterior is adjusted; each leg is asked with its own side and pregame chance",
       out == [(0.7, 0.8), (0.64, 0.7)] and seen == [(LAL, "yes", 0.6), (NYK, "yes", 0.5)], (out, seen))
    E.live_posterior = lambda *a, **k: {"p": 0.8, "mq": None}
    ok("B a posterior with no model in it is not used", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])
    E.live_posterior = lambda *a, **k: None
    ok("B no posterior = left alone", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])
    E.live_posterior = lambda tk, side, pre, s, now=None, **kw: {"p": 0.8, "mq": 0.8}
    E.score_age = lambda sport, now=None: E.SL_FEED_AGE + 1
    ok("B a stale score feed = left alone", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])
    E.score_age = lambda sport, now=None: 10
    sc["state"] = "pre"
    ok("B a game not in play = left alone", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])
    sc.update(state="in", detail="Half")
    ok("B a break (halftime) = left alone", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])
    sc.update(detail="Q3 5:00")
    h2 = hold(); h2["need"] = [(("yes", NYK), "Knicks"), (("no", MIA), "Heat")]; h2["ch_of"] = {NYK: 0.64, MIA: 0.36}; h2["pre_of"] = {NYK: 0.5, MIA: 0.5}
    ok("B two open legs in the same game are correlated: both keep their market price", E.cps_legs(h2, NOW) == [(0.64, None), (0.36, None)])
    h3 = hold(); h3["need"] = [(("yes", "KXNBASPREAD-26NOV23LALBOS-LAL5"), "Lakers -4.5"), (("yes", NYK), "Knicks")]; h3["ch_of"] = {"KXNBASPREAD-26NOV23LALBOS-LAL5": 0.5, NYK: 0.64}
    h3["pre_of"] = {NYK: 0.5}
    ok("B a spread or total leg is not adjusted", E.cps_legs(h3, NOW) == [(0.5, None), (0.64, 0.8)])
    E.ticker_sport = lambda tk: "soccer"
    h4 = hold(); h4["need"] = [(("no", LAL), "Not Lakers")]; h4["ch_of"] = {LAL: 0.4}
    ok("B soccer's 3-way model on a NO pick is left alone (it ignores the draw)", E.cps_legs(h4, NOW) == [(0.4, None)])
    h5 = hold(); h5["pre_of"] = {}
    E.ticker_sport = REAL["ticker_sport"]
    ok("B no pregame chance = left alone", E.cps_legs(h5, NOW) == [(0.7, None), (0.64, None)])
    E.leg_score = lambda l: (_ for _ in ()).throw(RuntimeError("boom"))
    ok("B a feed error on one leg never raises and leaves it alone", E.cps_legs(h, NOW) == [(0.7, None), (0.64, None)])


def c_rows():
    reset()
    h = hold()
    E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
    real = 4.5
    est, d = decide(h, real)
    ok("C setup: the fixed bar holds at 45% (under EXIT_Q_MIN)", d["sell"] is False, d)
    got = E.cps_record(T1, h, True, est, real, est, PRM, d)
    r = rows()
    qp = 0.45 * 0.8 / 0.7
    est_c = E.kalshi_discount(True) * qp * 10.0
    sh = E.exit_policy({"kind": "combo", "value": est_c, "real": real, "peak": est, "pays": 10.0, "cost": 4.0, "q": qp, "live": True}, PRM)
    ok("C a row is queued and written", got is True and len(r) == 1, (got, r))
    x = r[0]
    ok("C the shadow sells where the bar holds, and the row says both", sh["sell"] and x["fix_sell"] == 0 and x["post_sell"] == 1 and x["fix_why"] == "hold" and x["post_why"] == sh["reason"], (sh, x))
    ok("C chances in basis points, values in cents of a $1 payout",
       x["q_fix"] == 4500 and x["q_post"] == int(round(qp * 10000)) and x["sale_c"] == 45 and x["cost_c"] == 40 and x["n_left"] == 2 and x["n_adj"] == 1 and x["skip"] is None, x)
    ok("C the row holds only counts and cents, a ticker, a day and a process name (no dollar, balance or key column)",
       set(x) == {"id", "ts", "ticker", "day", "n_left", "n_adj", "q_fix", "q_post", "sale_c", "cost_c", "fix_sell", "post_sell", "fix_why", "post_why", "skip", "outcome", "sold", "proc"}
       and x["day"] == int(x["ts"] // 86400) and x["proc"] in ("web", "main") and x["outcome"] is None, x)
    ok("C the same answer again within two minutes writes nothing", E.cps_record(T1, h, True, est, real, est, PRM, d) is False and len(rows()) == 1)
    d2 = dict(d, sell=True, reason="smart")
    ok("C a changed answer writes at once", E.cps_record(T1, h, True, est, real, est, PRM, d2) is True and len(rows()) == 2)
    t0 = E.CPS["seen"][T1][0]
    E.CPS["seen"][T1] = (t0 - 121, E.CPS["seen"][T1][1])
    ok("C and the same answer again after two minutes writes again", E.cps_record(T1, h, True, est, real, est, PRM, d2) is True and len(rows()) == 3)
    ok("C a combo with no game in play writes nothing", E.cps_record("KXMVECOMBO-BBB2", h, False, est, 0.0, est, PRM, d) is False and len(rows()) == 3)
    hr = hold(rough=True)
    ok("C a rough combo is recorded as a skip with no posterior", E.cps_record("KXMVECOMBO-CCC3", hr, True, est, real, est, PRM, d) is True
       and rows()[-1]["skip"] == "rough" and rows()[-1]["q_post"] is None and rows()[-1]["post_sell"] is None and rows()[-1]["post_why"] is None)
    E.cps_legs = lambda h, now: [(0.7, None), (0.64, None)]
    ok("C no leg with a posterior is recorded as a skip, throttled to every half hour",
       E.cps_record("KXMVECOMBO-DDD4", h, True, est, real, est, PRM, d) is True and rows()[-1]["skip"] == "no_post"
       and E.cps_record("KXMVECOMBO-DDD4", h, True, est, real, est, PRM, d) is False)
    E.CPS["seen"]["KXMVECOMBO-DDD4"] = (time.time() - 1000, E.CPS["seen"]["KXMVECOMBO-DDD4"][1])
    ok("C (a skip is not repeated at 1000 s)", E.cps_record("KXMVECOMBO-DDD4", h, True, est, real, est, PRM, d) is False)
    E.CPS["seen"]["KXMVECOMBO-DDD4"] = (time.time() - 1801, E.CPS["seen"]["KXMVECOMBO-DDD4"][1])
    ok("C (but at 1801 s)", E.cps_record("KXMVECOMBO-DDD4", h, True, est, real, est, PRM, d) is True)
    E.cps_legs = lambda h, now: (_ for _ in ()).throw(RuntimeError("boom"))
    ok("C an error anywhere returns False and never raises", E.cps_record("KXMVECOMBO-EEE5", h, True, est, real, est, PRM, d) is False)
    # no real offer: the sale is the steady estimate
    reset(); E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
    est, d = decide(h, 0.0)
    E.cps_record(T1, h, True, est, 0.0, est, PRM, d)
    ok("C with no real offer sale_c is the steady estimate", rows()[0]["sale_c"] == int(round(100 * est / 10.0)), rows())
    # it can also disagree the other way: the bar sells, the posterior holds
    reset(); E.cps_legs = lambda h, now: [(0.7, 0.5), (0.64, None)]
    hh = hold(p=0.6)
    est, d = decide(hh, 4.5)
    E.cps_record(T1, hh, True, est, 4.5, est, PRM, d)
    x = rows()[0]
    ok("C the other way: the bar sells and the posterior holds", d["sell"] and x["fix_sell"] == 1 and x["post_sell"] == 0 and x["post_why"] == "hold", (d, x))


def d_switch():
    h = hold(); E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
    est, d = decide(h, 4.5)
    reset()
    ok("D default is ON (CFG False, no settings file)", E.CFG[KEY] is False and E.cps_on() is True and E.cps_record(T1, h, True, est, 4.5, est, PRM, d) is True)
    for body, want, nm in ((False, True, "false"), (True, False, "true"), ("{junk", False, "unreadable"), ('{"%s": "no"}' % KEY, False, "junk value"), ('{"%s": 0}' % KEY, True, "0 clean false"),
                           ('{"%s": "false"}' % KEY, True, "'false' string"), ("[1]", False, "not an object")):
        reset(off=body)
        E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
        r = E.cps_record(T1, h, True, est, 4.5, est, PRM, d)
        ok(f"D switch {nm}: recording {'on' if want else 'off'}", r is want and len(rows()) == (1 if want else 0), (r, rows()))
    reset(off=True)
    E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
    E.cps_settle(T1, "won")
    ok("D switch off: no settle write either", not rows() and T1 not in E.CPS["done"])
    reset()
    E.cps_legs = lambda h, now: [(0.7, 0.8), (0.64, None)]
    E.DBG["level"] = 2
    ok("D the size guard's pause (level 2) stops the writes", E.cps_record(T1, h, True, est, 4.5, est, PRM, d) is False and E.cps_write((NOW, T1, 1, 2, 1, 1, 1, 1, 1, 0, 1, "h", "s", None, "web")) is False and not rows())
    E.DBG["level"] = 1; E.CPS["seen"].clear()
    ok("D level 1 (tight) still writes", E.cps_record(T1, h, True, est, 4.5, est, PRM, d) is True and len(rows()) == 1)
    E.DBG["level"] = 0
    keep = E.STORE["db"]
    E.STORE["db"] = None
    try:
        ok("D no history file: nothing, no error", E.cps_record(T1, h, True, est, 4.5, est, PRM, d) is False and E.cps_write((NOW, T1, 1, 2, 1, 1, 1, 1, 1, 0, 1, "h", "s", None, "web")) is False)
    finally:
        E.STORE["db"] = keep


def e_retention_settle():
    reset()
    def row(ts, t):
        return (ts, t, int(ts // 86400), 2, 1, 4500, 5100, 45, 40, 0, 1, "hold", "smart", None, "web")
    now = time.time()
    E.CPS["prune"] = time.time()
    E.cps_write(row(now - 100 * 86400, "OLD1")); E.cps_write(row(now - 91 * 86400, "OLD2"))
    for i in range(8):
        E.cps_write(row(now - 3600 + i, f"NEW{i}"))
    ok("E before the prune all ten are there", len(rows()) == 10)
    E.CPS["prune"] = 0.0; E.CPS["max_rows"] = 5
    E.cps_write(row(now, "NEW9"))
    left = [r["ticker"] for r in rows()]
    ok("E the prune drops rows older than 90 days, then keeps only the newest max_rows", "OLD1" not in left and "OLD2" not in left and len(left) == 5 and left[-1] == "NEW9", left)
    n = len(left)
    E.CPS["prune"] = time.time()
    E.cps_write(row(now, "NEW10"))
    ok("E the prune runs at most every six hours", len(rows()) == n + 1)
    reset()
    for t in ("W", "L", "C1", "C2", "C3", "P"):
        E.cps_write((NOW, t, 1, 2, 1, 4500, 5100, 45, 40, 0, 1, "hold", "smart", None, "web"))
    E.cps_settle("W", "won"); E.cps_settle("L", "lost")
    E.cps_settle("C1", "cashed", {"preview": "Every pick won"}); E.cps_settle("C2", "cashed", {"preview": "Lost on Lakers"})
    E.cps_settle("C3", "cashed", {"preview": "Needs Knicks"}); E.cps_settle("P", "pending")
    o = {r["ticker"]: (r["outcome"], r["sold"]) for r in rows()}
    ok("E won / lost are labeled, sold = 0", o["W"] == ("won", 0) and o["L"] == ("lost", 0), o)
    ok("E a cashed combo is labeled by how its own picks finished, sold = 1", o["C1"] == ("won", 1) and o["C2"] == ("lost", 1), o)
    ok("E a cashed combo whose picks have not finished, and a pending one, stay unlabeled and are retried", o["C3"] == (None, None) and o["P"] == (None, None) and "C3" not in E.CPS["done"])
    E.cps_settle("C3", "cashed", {"preview": "Every pick won"})
    ok("E (and it is labeled once they have)", {r["ticker"]: r["outcome"] for r in rows()}["C3"] == "won")
    E.cps_settle("W", "lost")
    ok("E a combo is labeled once", {r["ticker"]: r["outcome"] for r in rows()}["W"] == "won")


def f_sellpath():
    reset()
    E.MINE.setdefault("cash", {}); E.MINE.setdefault("peak", {})
    E.MINE["cash"].pop(T1, None); E.MINE["peak"].pop(T1, None)
    h = hold(); h["legs_left"] = [(0.7, True, 0), (0.64, False, 9e12)]
    E.CFG["take_profit"] = 0; E.CFG["smart_sell"] = True
    shadow_calls = []
    def run():
        E.MINE["peak"].pop(T1, None)
        return E.take_profit_reason(T1, dict(h), False)
    E.cps_record = lambda *a, **k: shadow_calls.append(a) or True
    base = run()
    ok("F take_profit_reason calls the shadow with the decision it just made", len(shadow_calls) == 1 and shadow_calls[0][0] == T1 and shadow_calls[0][1]["p"] == 0.45 and shadow_calls[0][2] is True, shadow_calls[:1] and shadow_calls[0][:3])
    E.cps_record = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("shadow broke"))
    ok("F a shadow that raises changes nothing", run() == base)
    E.cps_record = REAL["cps_record"]
    E.cps_legs = lambda h, now: [(0.7, 0.99), (0.64, None)]
    on = run()
    reset(off=True)
    E.cps_legs = lambda h, now: [(0.7, 0.99), (0.64, None)]
    off = run()
    ok("F the answer is the same with the shadow on, off and raising (and the posterior would have sold)", on == off == base, (on, off, base))
    reset()
    E.cps_legs = lambda h, now: [(0.7, 0.99), (0.64, None)]
    run()
    r = rows()
    ok("F through the real sell path a row is written", len(r) == 1 and r[0]["ticker"] == T1 and r[0]["fix_sell"] == 0, r)
    # isolation of the source
    a = ENG.index("# ---- combo live-posterior shadow (MEASURE ONLY)")
    b = ENG.index('SINGLE_RESTING = {"at": 0')
    blk = ENG[a:b]
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    ok("F the block names no order, key, balance, sale or network call",
       not re.search(r"place_order|cancel_order|kalshi_send|accept_offer|buy_single|sell_single|_signed|balance|portfolio|requests\.|urlopen|\.post\(|trading_paused|CFG\[\"(?:take_profit|ride|smart_sell)", code), re.findall(r"place_order|kalshi_send|balance|requests\.", code))
    ok("F it writes only its own table through the momentum shadow's queue", set(re.findall(r"(?:insert into|update|delete from|create table if not exists|create index if not exists \w+ on) (\w+)", code)) == {"combo_post"}
       and not re.search(r"store_x|db\.execute", code))
    ok("F it calls no function that decides or places a sale", not re.search(r"\b(auto_sell_now|sell_combo|cash_out|stop_loss_check|single_sell_reason|protected_rule_fires)\(", code))
    outside = ENG.replace(blk, "")
    lines = [l.strip() for l in outside.split("\n") if re.search(r"\bcps_\w+|\bCPS\b|\bcombo_post\b|combo_post_rec_off", l)]
    ok("F outside the block only the hook, the settle call, the size guard's spec and the six switch places mention it", len(lines) == 7, lines)
    tp = ENG[ENG.index("def take_profit_reason("):ENG.index("def protected_rule_fires(")]
    ok("F the hook sits after the decision, in its own try, and the function still returns the decision's answer",
       tp.index("cps_record(") > tp.index("d = exit_policy(") and tp.rstrip().endswith("return (d[\"reason\"], d[\"threshold\"]) if d[\"sell\"] else (None, 0.0)")
       and re.search(r"try:[^\n]*\n\s+cps_record\([^\n]*\n\s+except Exception:\n\s+pass\n", tp) is not None)
    lv = ENG[ENG.index("def live_view("):]
    lv = lv[:lv.index("\ndef ", 10)]
    ok("F the settle call is in live_view's finished-combo branch only", lv.count("cps_settle(") == 1 and lv.index("cps_settle(") > lv.index("mom_settle("))
    ok("F registered in CFG, SHARED_KEYS, WATCHER_SYNCED, both watcher lists, the settings page, its switch() row and settings.js",
       KEY in E.CFG and E.CFG[KEY] is False and KEY in E.SHARED_KEYS and re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*" + KEY, ENG, re.S) is not None
       and WAT.count('"' + KEY + '"') >= 2 and 'switch("' + KEY + '"' in ENG and "tgl('" + KEY + "'" in SJ)
    ok("F the size guard prunes the table (a spec with its own age and row limit)", any(s[0] == "combo_post" and s[2] == E.CPS["keep_days"] and s[3] == E.CPS["max_rows"] for s in E._dbg_specs()))
    ok("F the table has an integer primary key id (the guard trims by it)", "combo_post(id integer primary key" in E.CPS_DDL[0])


def mkdb(path, rows_):
    db = sqlite3.connect(path)
    for ddl in E.CPS_DDL:
        db.execute(ddl)
    for r in rows_:
        db.execute("insert into combo_post(ts, ticker, day, fix_sell, post_sell, sale_c, outcome, skip) values(?,?,?,?,?,?,?,?)", r)
    db.commit(); db.close()


def g_report():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "h.db")
    rs = []
    def add(day, tk, fx, ps, sale, outc, skip=None, dt=0):
        rs.append((day * 86400.0 + dt, tk, day, fx, ps, sale, outc, skip))
    for i in range(40):                      # A: posterior would sell (sale 60c), bar held; half lost (+60), half won (-40)
        add(100 + i % 8, f"A{i}", 0, 1, 60, "lost" if i % 2 == 0 else "won")
        add(100 + i % 8, f"A{i}", 0, 1, 70, "lost" if i % 2 == 0 else "won", dt=10)       # a second, later disagreement on the same combo: never counted
    for i in range(10):                      # B: posterior would hold, bar sold at 50c; settled won -> edge 100-50 = +50, lost -> -50
        add(100 + i % 4, f"B{i}", 1, 0, 50, "won" if i < 7 else "lost")
    for i in range(20):                      # agree
        add(100 + i % 5, f"G{i}", 1, 1, 80, "won")
    for i in range(5):
        add(100, f"U{i}", 0, 1, 60, None)    # unsettled disagreement
    add(100, "S1", 0, None, 60, None, "rough"); add(100, "S2", 0, None, 60, None, "no_post"); add(100, "S3", 0, None, 60, None, "no_post")
    mkdb(p, rs)
    before = hashlib.sha256(open(p, "rb").read()).hexdigest()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = CR.run(p, boot=400, seed=1)
    out = buf.getvalue()
    ok("G exit 0 and the source file is untouched", code == 0 and hashlib.sha256(open(p, "rb").read()).hexdigest() == before)
    tot = 80 + 20 + 5 + 10
    ok("G agreement counts rows with a posterior only: skips are apart", s["rows_with_posterior"] == tot + 0 and abs(s["agreement_rate"] - 20 / tot) < 1e-4 and s["skipped_rows"] == {"no_post": 2, "rough": 1}, (s["rows_with_posterior"], s["agreement_rate"], s["skipped_rows"]))
    A, B = s["A_posterior_sells_bar_holds"], s["B_posterior_holds_bar_sells"]
    ok("G the first disagreement per combo and direction only, settled only (40 A, 10 B, 5 unsettled)", A["n"] == 40 and B["n"] == 10 and s["disagreements_unsettled"] == 5, (A, B, s["disagreements_unsettled"]))
    ok("G A edge: selling at 60 vs a lost combo +60, vs a won one -40 -> mean +10", A["mean_edge_cents"] == 10.0 and A["better"] == 20, A)
    ok("G B edge: holding vs a bar sale at 50: won +50 (7), lost -50 (3) -> mean +20", B["mean_edge_cents"] == 20.0 and B["better"] == 7, B)
    o = s["overall"]
    ok("G overall mean is the mean over all fifty observations", o["n"] == 50 and abs(o["mean_edge_cents"] - (40 * 10 + 10 * 20) / 50) < 1e-9 and o["days"] == 8, o)
    ok("G the lower bound is below the mean, and computed (3+ days)", o["lcb95_cents"] is not None and o["lcb95_cents"] < o["mean_edge_cents"], o)
    ok("G a mean above zero without a lower bound above zero is KEEP MEASURING", s["verdict"] == "KEEP MEASURING" and "lower bound" in s["reason"] or o["lcb95_cents"] > 0, (s["verdict"], s["reason"]))
    ok("G the closing lines are printed", out.count("RESULT combo_post agreement=") == 1 and re.search(r"^(READY|KEEP MEASURING) \(", out, re.M) is not None)
    ok("G no ticker, no dollar sign, no balance in the output", not re.search(r"KXMVE|balance|\"[AB]\d{1,2}\"", out), re.findall(r"KXMVE|balance", out))
    # READY: lots of consistent wins
    rs2 = []
    for i in range(40):
        rs2.append(((100 + i % 6) * 86400.0, f"R{i}", 100 + i % 6, 0, 1, 50, "lost", None))
    p2 = os.path.join(d, "r.db"); mkdb(p2, rs2)
    with contextlib.redirect_stdout(io.StringIO()):
        c2, s2 = CR.run(p2, boot=400, seed=1)
    ok("G READY needs n>=30, days>=5 and a lower bound above zero", s2["verdict"] == "READY" and s2["overall"]["lcb95_cents"] == 50.0 and s2["overall"]["n"] == 40, s2["overall"])
    rs3 = [(100 * 86400.0, f"F{i}", 100, 0, 1, 50, "lost", None) for i in range(40)]
    p3 = os.path.join(d, "f.db"); mkdb(p3, rs3)
    with contextlib.redirect_stdout(io.StringIO()):
        c3, s3 = CR.run(p3, boot=400, seed=1)
    ok("G one day of data never reaches READY (no lower bound)", s3["verdict"] == "KEEP MEASURING" and s3["overall"]["lcb95_cents"] is None and "days" in s3["reason"], s3["reason"])
    rs4 = [((100 + i % 6) * 86400.0, f"N{i}", 100 + i % 6, 0, 1, 50, "won", None) for i in range(40)]
    p4 = os.path.join(d, "n.db"); mkdb(p4, rs4)
    with contextlib.redirect_stdout(io.StringIO()):
        c4, s4 = CR.run(p4, boot=400, seed=1)
    ok("G a posterior that sold winners is negative and KEEP MEASURING", s4["overall"]["mean_edge_cents"] == -50.0 and s4["verdict"] == "KEEP MEASURING", s4["overall"])
    obs, op = CR.observations([(1, "X", 1, 0, 1, 60, "won"), (2, "X", 1, 0, 1, 60, "lost"), (3, "X", 1, 1, 0, 50, "won")])
    ok("G observations: first per combo and direction, edge sign per direction", obs == [("A", 1, -40.0), ("B", 1, 50.0)] and op == 0, (obs, op))
    ok("G observations ignore agreement and rows with no answer", CR.observations([(1, "Y", 1, 1, 1, 60, "won"), (2, "Y", 1, None, 1, 60, "won"), (3, "Y", 1, 1, None, 60, "won")]) == ([], 0))
    # degraded and missing files
    p5 = os.path.join(d, "e.db"); sqlite3.connect(p5).execute("create table other(x)").connection.commit()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        c5, s5 = CR.run(p5)
    ok("G a file with no combo_post table gives a plain note, KEEP MEASURING, exit 0", c5 == 0 and "MISSING" in buf.getvalue() and s5["verdict"] == "KEEP MEASURING" and s5["rows_with_posterior"] == 0, buf.getvalue()[-200:])
    with contextlib.redirect_stdout(io.StringIO()):
        c6, _ = CR.run(os.path.join(d, "nope.db"))
    ok("G a missing file is exit 2", c6 == 2)
    src = open(os.path.join(REPO, "tools", "combo_post_report.py")).read()
    ok("G the report never imports the engine, makes no network call and writes nothing but its optional --out file",
       not re.search(r"nfl_combo_planner|requests|urllib|socket|insert into|update combo|delete from|drop table", src) and "mode=ro" in open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read())


def h_settle_before_create():
    reset()                                           # fresh history: no combo_post table, nothing written yet this run
    notes = []
    real_note = E.console_note
    E.console_note = lambda m, *a, **k: notes.append(str(m))
    try:
        for i in range(12):
            E.cps_settle("S%d" % i, "won")
        E.mom_flush()
    finally:
        E.console_note = real_note
    have = E.STORE["db"].execute("select 1 from sqlite_master where type='table' and name='combo_post'").fetchone()
    ok("H settle before any row: the table is created first and no 'no such table' line is logged", have and not any("no such table" in m for m in notes), notes[:2])
    reset()
    E.cps_settle("S0", "won"); E.cps_write((NOW, T1, 1, 1, 1, 1, 1, 1, 1, 0, 0, "hold", "hold", None, "main")); E.mom_flush()
    ok("H settle then write on the same file still records the row", E.STORE["db"].execute("select count(*) from combo_post").fetchone()[0] == 1)


for n, f in (("a", a_combine), ("b", b_legs), ("c", c_rows), ("d", d_switch), ("e", e_retention_settle), ("f", f_sellpath), ("g", g_report), ("h", h_settle_before_create)):
    section(n, f)
    for k, v in REAL.items():
        setattr(E, k, v)
