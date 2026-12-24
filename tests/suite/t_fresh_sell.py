# CHECK: group=engine
# Fresh-book automatic single sale (MONEY path; Dec 18: an automatic single sale failed 5 times with "0 sold" because it priced off a saved bid up to 180 s old).
# Kill switch `fresh_sell_off` (default False = on). Before each automatic single sale (smart_sell_singles -> sell_single_now) the book is read ONCE
# (book_depth(max_age=0), the live entry ladder's read) and the IOC reduce-only order is priced from it; a refused try steps the limit down 1c per earlier
# refusal (0-2c in practice: the 3-failure wait resets the count; 4c outer bound), never under the sale's own profit line (the floor single_sell_reason returned) nor, for a spring sale, under what was paid; an
# unreadable book (or an account cooldown) = the saved price exactly as before; Pause / hands-off / manual sale are re-read after the book read.
#  A  switch registered in all six places; default; tri-state reader
#  B  end to end (network faked): fresh price used, one read per attempt, floor, fallback, step-down and its cap, wide/empty book, cooldown, switch off
#  C  money-path guards kept: IOC + reduce_only in the body, 'check:' never resent, Pause / hands-off / manual after the read, no read when nothing is sold
#  D  fresh_single_sale directly (spring cost line)
#  M  mutants (each must be caught)
import os, re, time, tempfile, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
SRC = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read() if os.path.exists("wtest/combo_watcher.py") else open(os.path.join(os.environ.get("REPO", "."), "watcher/combo_watcher.py"), encoding="utf-8").read()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
T = "KXNFLSPREAD-26DEC20ABC-ABC3"


def load(src, name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py")
    open(p, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location(name, p)
    M = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(M)
    M.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
    M.HERE = tempfile.mkdtemp()
    M.SELF_SELL = os.path.join(M.HERE, "ss.json")
    M.SELL_LOG = os.path.join(M.HERE, "sell.log")
    M.console_note = lambda *a, **k: None
    M.leg_score = lambda l: None
    M.CFG.update(smart_sell=True, take_profit=0, lock_trail=True, auto_sell=True, auto_cap=5)
    return M


def item(n=10, cost=5.6):
    return {"t": T, "kind": "spread", "sport": "nfl", "side": "yes", "label": "x", "n": n, "cost": cost, "chance": .9, "state": "live"}


def world(M, flags=None, book="ok", fresh=0.95, ask=None, cached=0.95, fails=0, fill=None, pause_after_read=None, hands=None, manual=None, cooldown=0.0, raise_outcome=None, keep=False, real_bar=None, more_cap=None):
    """One automatic pass over one held single (smart sell fires at the saved 0.95 bid: floor 8.4 for 10 contracts). Returns what happened."""
    f = dict(flags or {})
    M.kill_allows = lambda k: f.get(k) is not True
    M.MINE["peak"] = {}
    M.SPRING_HIT.clear()
    if not keep:
        M.SELL_FAILS.clear()
    if fails:
        M.SELL_FAILS[T] = {"key": ("yes", 10), "n": fails, "level": 0, "until": 0}
    reads, orders, logs = [], [], []
    state = {"read": False}

    def bd(tk, max_age=60):
        if max_age == 0:
            reads.append(tk)
            state["read"] = True
            if book == "none":
                return None
            if book == "empty":
                return {"bid": None, "ask": 0.97, "spread": None, "bid_size": 0, "ask_size": 5}
            return {"bid": fresh, "ask": ask if ask is not None else round(fresh + 0.01, 2), "spread": 0.01, "bid_size": 50, "ask_size": 50}
        return {"bid": cached, "ask": round(cached + 0.01, 2), "spread": 0.01, "bid_size": 50, "ask_size": 50}
    M.book_depth = bd

    def send(method, path, body=None, params=None):
        if method == "GET":
            return {"orders": []}
        orders.append(body)
        if raise_outcome:
            raise raise_outcome
        n = body["count"]
        got = n if fill is None else fill
        return {"order": {"status": "executed" if got else "canceled", "fill_count": got, "remaining_count": n - got}}
    M.kalshi_send = send
    M.log_decision = lambda rec: logs.append(rec)
    M.acct_cooldown_left = lambda now=None: cooldown
    M.trading_paused = (lambda: state["read"]) if pause_after_read else (lambda: False)
    M.hands_off = (lambda t: state["read"]) if hands else (lambda t: False)
    M.manual_selling = (lambda t: state["read"]) if manual else (lambda t: False)
    M.resting_single_sells = lambda: set()
    M.order_unsure = lambda t: False
    M.auto_cap_reached = lambda: False
    M.sell_held = lambda out: False
    M.salebar_blocks = lambda rec: (False, "")
    if real_bar is not None:                              # the REAL salebar_blocks: only its inputs are set (a learned bar of real_bar; the margin = the offer / 10)
        M.salebar_blocks = REAL_SB
        M.SALEBAR_LIVE, M.ROLE_BACKUP = True, False
        M._sbar_damaged = lambda: False
        M._sbar_state = lambda: {"v": {"nfl": real_bar}, "frozen": {}}
        M.league_key = lambda t: "nfl"
        M.knob_sale_expect = lambda rec: (rec["offer"], 10.0)
    M.more_settings = lambda: {"a": False, "b": False}
    M.more_eval = lambda x, m: {"a": {"would": False}, "b": {"would": False}, "q": 0.4, "age": 0, "bid": None, "ask": None}
    if more_cap is not None:                              # smart sell more path (A): the usual rules say no at the saved bid, A says yes; the cap blocks any offer over more_cap dollars
        M.more_settings = lambda: {"a": True, "b": False}
        M.more_eval = lambda x, m: {"a": {"would": True, "why": "smart", "floor": 8.4}, "b": {"would": False}, "q": 0.4, "age": 0, "bid": cached, "ask": round(cached + 0.01, 2)}
        M.can_trade = lambda: True
        M.more_cap_blocks = lambda offer: float(offer) > more_cap + 1e-9
    M.more_shadow = lambda *a, **k: None
    M.sell_declined_note = lambda *a, **k: None
    M.rts_yield = lambda t: None
    M.SINGLES.update(at=time.time(), items=[item()], mk={T: {"yes_bid_dollars": "%.2f" % cached, "yes_ask_dollars": "%.2f" % (cached + 0.01)}})
    out = M.smart_sell_singles()
    return {"reads": len(reads), "orders": orders, "price": (orders[0]["yes_price"] if orders else None), "logs": logs, "out": out,
            "sold": [r for r in logs if r.get("result") == "sold"]}


def scenarios(M):
    global REAL_SB
    REAL_SB = M.salebar_blocks
    r = {}
    base = world(M, fresh=0.92)
    r["fresh_price"] = base["price"] == 92 and base["reads"] == 1 and len(base["orders"]) == 1 and len(base["sold"]) == 1
    r["body"] = bool(base["orders"]) and base["orders"][0].get("time_in_force") == "immediate_or_cancel" and base["orders"][0].get("reduce_only") is True and base["orders"][0].get("action") == "sell"
    r["offer_logged"] = bool(base["sold"]) and abs(base["sold"][0]["offer"] - 9.2) < 1e-6
    up = world(M, fresh=0.97, cached=0.95)
    r["fresh_higher"] = up["price"] == 97
    low = world(M, fresh=0.80)
    r["below_floor"] = low["reads"] == 1 and not low["orders"] and not low["sold"]
    near = world(M, fresh=0.86)
    r["near_floor_ok"] = near["price"] == 86
    nb = world(M, book="none")
    r["unreadable"] = nb["price"] == 95 and nb["reads"] == 1 and len(nb["orders"]) == 1
    em = world(M, book="empty")
    r["empty_book"] = em["reads"] == 1 and not em["orders"]
    wide = world(M, fresh=0.90, ask=0.99)
    r["wide_book"] = not wide["orders"]
    off = world(M, flags={"fresh_sell_off": True}, fresh=0.92)
    r["switch_off"] = off["reads"] == 0 and off["price"] == 95
    cd = world(M, cooldown=30.0, fresh=0.92)
    r["cooldown"] = cd["reads"] == 0 and cd["price"] == 95
    steps = []
    for k in (1, 2, 3, 4, 9):
        w = world(M, fresh=0.95, fails=k)
        steps.append(w["price"])
    r["step_down"] = steps == [94, 93, 92, 91, 91]
    r["step_cap"] = steps[-1] == 91
    sk = world(M, fresh=0.88, fails=4)                    # 0.88 - 4c = 0.84: net 8.3, under the 8.4 floor -> nothing sent
    r["step_floor"] = not sk["orders"] and sk["reads"] == 1
    ref = world(M, fresh=0.92, fill=0)
    r["refused_counts"] = len(ref["orders"]) == 1 and M.SELL_FAILS.get(T, {}).get("n") == 1 and any(l.get("result") == "failed" for l in ref["logs"])
    ck = world(M, fresh=0.92, raise_outcome=TimeoutError("read timed out"))
    r["check_once"] = len(ck["orders"]) == 1 and any(l.get("result") == "check" for l in ck["logs"])
    pz = world(M, fresh=0.92, pause_after_read=True)
    r["pause_after_read"] = pz["reads"] == 1 and not pz["orders"]
    ho = world(M, fresh=0.92, hands=True)
    r["hands_off_after_read"] = ho["reads"] == 1 and not ho["orders"]
    ms = world(M, fresh=0.92, manual=True)
    r["manual_after_read"] = ms["reads"] == 1 and not ms["orders"]
    # nothing to sell (saved bid under the line): no read at all
    nn = world(M, cached=0.70, fresh=0.95)
    r["no_sale_no_read"] = nn["reads"] == 0 and not nn["orders"]
    # B1: the learned sale bar (real salebar_blocks, bar 0.93): the saved 0.95 offer passes it (0.95), the fresh 0.92 one does not (0.92) -> nothing sent, a logged skip
    sbk = world(M, fresh=0.92, real_bar=0.93)
    r["bar_fresh_blocks"] = sbk["reads"] == 1 and not sbk["orders"] and any("bar" in str(l.get("why", "")).lower() or "m=" in str(l.get("why", "")) for l in sbk["logs"] if l.get("result") == "skipped")
    sbp = world(M, fresh=0.94, real_bar=0.93)
    r["bar_fresh_passes"] = sbp["price"] == 94 and len(sbp["orders"]) == 1
    # B3: smart sell more: the cap counts the offer the order is really sent at (the logged one), so a dearer fresh price is re-checked; the logged net follows the fresh price
    mc = world(M, cached=0.80, fresh=0.90, more_cap=9.5)
    r["more_net_fresh"] = len(mc["sold"]) == 1 and mc["sold"][0].get("more") == "A" and abs(mc["sold"][0]["net"] - round(10 * (0.90 - M.single_fee(0.90, 10)), 2)) < 1e-9
    mb = world(M, cached=0.80, fresh=0.97, more_cap=9.5)  # saved offer 8.0 passes the cap, fresh 9.7 does not
    r["more_cap_fresh"] = not mb["orders"] and any("daily cap" in str(l.get("why", "")) for l in mb["logs"] if l.get("result") == "skipped")
    # B4: a skip row logs the fresh price it saw
    sp = world(M, fresh=0.80)
    r["skip_logs_fresh"] = any(l.get("result") == "skipped" and abs(l.get("offer", 0) - 8.0) < 1e-9 for l in sp["logs"])
    # B2: three refusals (fresh 93, 92, 91 books) must leave the wait whole: the bookkeeping bid is the saved one, so no fresh-vs-saved gap ends it early
    M.SELL_FAILS.clear()
    for fr in (0.93, 0.92, 0.91):
        world(M, fresh=fr, fill=0, keep=True)
    left = M.sell_backoff_left(T, "yes", 10, bid=0.95)
    r["backoff_whole"] = left > 15 and abs(left - (M.SELL_FAILS[T]["until"] - time.time())) < 1.0 and M.SELL_FAILS[T].get("moves", 0) == 0   # the full wait (39 s with no spread known here, 21 s with one)
    return r


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


E = load(SRC, "E")


def sec_a():
    ok("A1 default False (on)", E.CFG.get("fresh_sell_off") is False)
    ok("A2 engine SHARED_KEYS", "fresh_sell_off" in E.SHARED_KEYS)
    ok("A3 engine WATCHER_SYNCED", re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*fresh_sell_off", SRC, re.S) is not None)
    ok("A4 watcher SYNCED and SET_KEYS", re.search(r"\nSYNCED\s*=\s*\([^)]*fresh_sell_off", WAT, re.S) is not None and re.search(r"SET_KEYS\s*=\s*\([^)]*fresh_sell_off", WAT, re.S) is not None)
    js = open("wtest/spa/settings.js", encoding="utf-8").read() if os.path.exists("wtest/spa/settings.js") else open(os.path.join(os.environ.get("REPO", "."), "watcher/spa/settings.js"), encoding="utf-8").read()
    ok("A5 settings.js tgl row", "tgl('fresh_sell_off'," in js)
    ok("A6 engine switch row", 'switch("fresh_sell_off"' in SRC)
    vals = {}
    for v in (True, False, None):
        E.kill_allows = (lambda k, v=v: v)
        vals[v] = E.fresh_sell_on()
    ok("A7 reader: on only when kill_allows says True (False/unreadable = off)", vals == {True: True, False: False, None: False}, vals)
    E.kill_allows = lambda k: (_ for _ in ()).throw(OSError("x"))
    ok("A8 a raising reader = off", E.fresh_sell_on() is False)


section("A", sec_a)
E = load(SRC, "E")
R = {}
section("B", lambda: R.update(scenarios(E)))
for k in ("fresh_price", "body", "offer_logged", "fresh_higher", "below_floor", "near_floor_ok", "unreadable", "empty_book", "wide_book", "switch_off", "cooldown",
          "step_down", "step_cap", "step_floor", "refused_counts", "check_once", "pause_after_read", "hands_off_after_read", "manual_after_read", "no_sale_no_read", "bar_fresh_blocks", "bar_fresh_passes", "backoff_whole", "more_net_fresh", "more_cap_fresh", "skip_logs_fresh"):
    ok("B/C " + k, R.get(k) is True, R.get(k))


def sec_d():
    M = load(SRC, "D")
    M.kill_allows = lambda k: True
    M.acct_cooldown_left = lambda now=None: 0.0
    M.book_depth = lambda tk, max_age=60: {"bid": 0.50, "ask": 0.51, "bid_size": 9, "ask_size": 9}
    x = {"t": T, "n": 10, "cost": 5.0}
    ok("D1 spring: net under what was paid = skip", M.fresh_single_sale(x, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] is not None)
    ok("D7 (#1404) a spring skip under what was paid says so", "under what was paid" in (M.fresh_single_sale(x, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] or ""))
    ok("D2 not spring: no cost line, only the floor", M.fresh_single_sale(x, "yes", 0.60, 0.61, 0.0, 0, spring=False)[:2] == (0.50, 0.51))
    M.book_depth = lambda tk, max_age=60: {"bid": 0.60, "ask": 0.61, "bid_size": 9, "ask_size": 9}
    ok("D3 spring with the net over cost sells", M.fresh_single_sale(x, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] is None)
    M.book_depth = lambda tk, max_age=60: {"bid": 0.60, "ask": 0.61, "bid_size": 9, "ask_size": 9}
    ok("D5 spring cost line uses the per-order rounded fee: 1 contract at 60c nets 0.5832 plain but 0.58 rounded, so cost 0.583 is a skip", M.fresh_single_sale({"t": T, "n": 1, "cost": 0.583}, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] is not None)
    ok("D6 ...a lower cost (0.575) still sells, and the floor check stays on the plain fee", M.fresh_single_sale({"t": T, "n": 1, "cost": 0.575}, "yes", 0.60, 0.61, 0.5832, 0, spring=True)[2] is None)
    ok("D8 (#1404) a skip under the sale's own floor still says profit line", "profit line" in (M.fresh_single_sale(x, "yes", 0.60, 0.61, 1000.0, 0, spring=True)[2] or ""))
    M.book_depth = lambda tk, max_age=60: {"bid": 0.35, "ask": 0.40, "bid_size": 9, "ask_size": 9}
    ok("D4 NO side prices from 1 - the YES ask", M.fresh_single_sale(dict(x, cost=1.0), "no", 0.50, 0.55, 0.0, 0)[:2] == (0.60, 0.65))


section("D", sec_d)

MUTANTS = [
    ("step cap 4 -> 9", 'FRESH_SELL = {"step_c": 1, "max_c": 4}', 'FRESH_SELL = {"step_c": 1, "max_c": 9}', ("step_cap", "step_down")),
    ("no step-down", 'FRESH_SELL["step_c"] * max(0, int(fails))', '0', ("step_down",)),
    ("fails never read", '_fails = _fs["n"] if _fs and _fs.get("key") == (side, whole) else 0', '_fails = 0', ("step_down",)),
    ("floor check dropped", 'if net < float(floor or 0) - 1e-9 or', 'if False or', ("below_floor", "step_floor")),
    ("price not used", 'return price, fa, None', 'return bid, ask, None', ("fresh_price", "fresh_higher")),
    ("cooldown ignored", 'if not fresh_sell_on() or acct_cooldown_left() > 0:', 'if not fresh_sell_on():', ("cooldown",)),
    ("wide book allowed", 'if fa and round(fa - fb, 4) > LIVE_SPREAD:', 'if False:', ("wide_book",)),
    ("unreadable = skip", 'FRESH_SELL_STATS["fallback"] += 1\n            return bid, ask, None', 'FRESH_SELL_STATS["fallback"] += 1\n            return bid, ask, "x"', ("unreadable",)),
    ("feature never used", 'if fresh_sell_on():                           # (fresh sell)', 'if False:                           # (fresh sell)', ("fresh_price",)),
    ("pause not re-read", 'if trading_paused() or hands_off(x["t"]) or manual_selling(x["t"]):\n                continue                              # re-read', 'if hands_off(x["t"]) or manual_selling(x["t"]):\n                continue                              # re-read', ("pause_after_read",)),
    ("hands-off not re-read", 'if trading_paused() or hands_off(x["t"]) or manual_selling(x["t"]):\n                continue                              # re-read', 'if trading_paused() or manual_selling(x["t"]):\n                continue                              # re-read', ("hands_off_after_read",)),
    ("manual not re-read", 'if trading_paused() or hands_off(x["t"]) or manual_selling(x["t"]):\n                continue                              # re-read', 'if trading_paused() or hands_off(x["t"]):\n                continue                              # re-read', ("manual_after_read",)),
    ("switch ignored", 'return kill_allows("fresh_sell_off") is True', 'return True', ("switch_off",)),
    ("junk counts as on", 'return kill_allows("fresh_sell_off") is True', 'return kill_allows("fresh_sell_off") is not False', ("A7",)),
    ("limit still the saved price", 'rec.update(offer=round(x["n"] * bid, 2), ask=ask)', 'rec.update(ask=ask)', ("offer_logged",)),
    ("bar not re-checked", '_sb_block, _sb_why = salebar_blocks(rec)  # the learned sale bar again', '_sb_block, _sb_why = False, ""  # the learned sale bar again', ("bar_fresh_blocks",)),
    ("backoff uses the fresh bid", 'sell_backoff_note(x["t"], side, whole, rec, err, bid=_saved_bid)', 'sell_backoff_note(x["t"], side, whole, rec, err, bid=bid)', ("backoff_whole",)),
    ("spring cost line dropped", '(spring and net_order < float(x.get("cost") or 0) - 1e-9)', 'False', ("D1",)),
    ("spring cost line back to the plain fee", '(spring and net_order < float(x.get("cost") or 0) - 1e-9)', '(spring and net < float(x.get("cost") or 0) - 1e-9)', ("D5",)),
    ("more cap not re-checked on the fresh offer", 'if more_cap_blocks(rec["offer"]):     # the cap counts', 'if False:     # the cap counts', ("more_cap_fresh",)),
    ("more net left at the saved price", 'rec["net"] = round(x["n"] * (bid - single_fee(bid, x["n"])), 2)   # the logged net follows', 'pass   # the logged net follows', ("more_net_fresh",)),
    ("skip row logs the saved price", 'log_decision(dict(rec, offer=round(x["n"] * bid, 2), ask=ask, result="skipped", why=f"fresh price check: {_skip}"))', 'log_decision(dict(rec, result="skipped", why=f"fresh price check: {_skip}"))', ("skip_logs_fresh",)),
]
for name, old, new, keys in MUTANTS:
    if SRC.count(old) != 1:
        ok("M " + name + " (mutation target found once)", False, SRC.count(old))
        continue
    try:
        Mm = load(SRC.replace(old, new), "m")
        got = scenarios(Mm)
        caught = [k for k in keys if k in got and got[k] is not True]
        if "A7" in keys:
            Mm.kill_allows = lambda k: None
            caught = ["A7"] if Mm.fresh_sell_on() is True else []
        if "D5" in keys:
            Mm.kill_allows = lambda k: True
            Mm.acct_cooldown_left = lambda now=None: 0.0
            Mm.book_depth = lambda tk, max_age=60: {"bid": 0.60, "ask": 0.61, "bid_size": 9, "ask_size": 9}
            caught = ["D5"] if Mm.fresh_single_sale({"t": T, "n": 1, "cost": 0.583}, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] is None else []
        if "D1" in keys:
            Mm.kill_allows = lambda k: True
            Mm.acct_cooldown_left = lambda now=None: 0.0
            Mm.book_depth = lambda tk, max_age=60: {"bid": 0.50, "ask": 0.51, "bid_size": 9, "ask_size": 9}
            caught = ["D1"] if Mm.fresh_single_sale({"t": T, "n": 10, "cost": 5.0}, "yes", 0.60, 0.61, 0.0, 0, spring=True)[2] is None else []
        ok("M mutant caught: " + name, bool(caught), keys)
    except Exception as e:
        ok("M mutant caught (it breaks the pass): " + name, True, repr(e)[:80])
