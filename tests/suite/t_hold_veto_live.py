# CHECK: group=engine
# Hold-veto Stage 2 (LIVE, graduated): the chooser's HOLD may stop a RULE'S smart sell / checkpoint / loss cut when saved evidence says holding wins.
#  A  the lock-in hurdle: pure, graded (rises with the profit a sale banks and with the chance of losing it), unknown = never
#  B  the evidence and the share: per rule, pooled across leagues, 0 without evidence, the chooser's ramp capped at 50%, 100% only on a league's strict
#     gate, back-down from real vetoes, stale / unreadable / switch off = 0, stable nested buckets
#  C  the per-position review: the happy path, then every doubt leaves the rule's sale standing (fail closed)
#  D  isolation: the veto only suppresses (memory only, no fetch, no order, no store call); the loop skips Pete's stop-loss and every non-rule sale
#  E  the veto charges the shared trial budget and the weekly act cap, and is recorded as an acted HOLD row
#  F  the switch is registered everywhere and defaults on
#  G  mutants (no lock-in term, no state floor, stale cache read, chooser sale accepted, no stop-loss skip) are caught
import os, tempfile, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = 1_800_000_000.0
DAY = 86400.0
REAL = {k: getattr(E, k) for k in ("_grad_shrunk", "_chooser_inputs", "_grad_whole_giveup", "chooser_grad_act_ok", "_chooser_full_auto", "_chooser_hedged",
                                   "leg_score", "fresh_live_score", "bet_key", "_chooser_gate_skip", "store_rows_strict", "chooser_grad_budget_ok")}


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset():
    for k, v in REAL.items():
        setattr(E, k, v)
    E.CFG.update(hold_veto=True, hold_veto_live=True, chooser_shadow=True, chooser_graduated=True)
    E.shared_flag = lambda key, default=True, strict=False: bool(E.CFG.get(key, default))
    E.ROLE_BACKUP = False
    E.HV_BUF["rows"].clear(); E.HV_BUF["ddl"] = None
    E.CH_BUF["rows"].clear(); E.CH_BUF["seen"].clear(); E.CH_BUF["ddl"] = None
    E.HOLD_VETO["cache"].clear()
    E.HVL_STATE.update(at=0.0, ran=0.0, fr={}, noted=0.0)
    E.CH_GRAD.update(veto={}, pend=[], spent=0.0, acts=0, limit=100.0)
    E.BOOK_DEPTH.clear()
    for tb in ("hold_veto_shadow", "chooser_shadow"):
        E.store_x("drop table if exists " + tb)
    E.MINE["hold"] = {}


def set_share(smart=0.5, cut=0.5, gate=None, at=None):
    E.HVL_STATE.update(at=NOW if at is None else at, fr={"smart sell": {"frac": smart, "p": 0.8, "n": 40, "back": 0, "gate": dict(gate or {})},
                                                         "loss cut": {"frac": cut, "p": 0.8, "n": 40, "back": 0, "gate": {}}})


# a combo whose HOLD is worth 30c, sale 10c: q .8, risk scale .5, paid 30c, bid 40c
def inp(q=0.8, lam=0.5, cost=30.0, bid=40.0):
    return {"kind": "combo", "league": "nfl", "kinds": ["win"], "q": q, "lam": lam, "cost_c": cost, "bid_c": bid, "slip": 1.0, "hedge_c": None,
            "legs_left": 1, "live": True, "score": "fresh", "score_why": ""}


def setup(i=None, t="CT1", gu=1.0, act_ok=True, live=True, hedged=False):
    """A held combo and every memory read the review makes, stubbed to a clean 'everything passes' state; `i` the chooser inputs."""
    E.MINE["hold"][t] = {"pays": 10.0, "cost": 3.0, "p": 0.8, "need": [(("yes", "KXNFLGAME-A-T"), 1.0)], "legs_left": [("x", True, 1.0)]}
    E._grad_shrunk = lambda t_, h: (dict(h), 4.0)
    E._chooser_inputs = lambda t_, h, now=None, probe_ok=False: i or inp()
    E._grad_whole_giveup = lambda h, whole: gu
    E.chooser_grad_act_ok = lambda t_, v, now=None, budget=True: (True, "") if act_ok else (False, "no")
    E._chooser_full_auto = lambda: True
    E._chooser_hedged = lambda t_: hedged
    E.bet_key = lambda tks: "nfl"
    E.leg_score = lambda l: {"state": "in" if live else "pre"}
    E.fresh_live_score = lambda tk, side, now=None, loose=False: (True, "")
    E.BOOK_DEPTH["KXNFLGAME-A-T"] = (E.time.time(), {"bid": 0.5, "ask": 0.52})
    set_share(1.0, 1.0)
    return E.MINE["hold"][t]


def review(why="smart", t="CT1", **kw):
    return E.hvl_review(t, E.MINE["hold"][t], why, **kw)


def A():
    h = E.hvl_hurdle
    ok("A1 a cut (no profit banked) needs only the margin", h(-10.0, 0.5) == 5.0 and h(0.0, 0.5) == 5.0)
    ok("A2 the hurdle rises with the profit the sale banks", h(10.0, 0.5) < h(20.0, 0.5) < h(40.0, 0.5))
    ok("A3 ...and falls as the bet gets surer (less to lose by holding)", h(20.0, 0.5) > h(20.0, 0.8) > h(20.0, 0.99))
    ok("A4 it is the margin plus lock_w x profit x chance of losing it", abs(h(20.0, 0.5) - (5.0 + E.HVL["lock_w"] * 20.0 * 0.5)) < 1e-9)
    ok("A5 an unknown number is never (inf), not zero", h(None, 0.5) == float("inf") and h(10.0, None) == float("inf") and h(10.0, 1.5) == float("inf"))
    ok("A6 graded, not binary: a sure win adds nothing, a toss-up adds the most", h(30.0, 1.0) == 5.0 and h(30.0, 0.5) > h(30.0, 0.9) > 5.0)


def shadow_row(i, rule="smart sell", gain=10.0, lg="nfl", days=6, rules_did=None):
    return dict(ts=NOW - (i % days) * DAY - i, ticker="HV%d%s" % (i, rule[:2]), kind="combo", league=lg, rule=rule,
                rules_did=rules_did or ("CUT" if rule == "loss cut" else "SELL"), live=1, would_veto=1, scored=1, gain_c=gain, margin_c=9.0)


def put_rows(rows):
    E._hv_table()
    for r in rows:
        cols = list(r)
        E.store_x("insert into hold_veto_shadow(%s) values(%s)" % (",".join(cols), ",".join("?" * len(cols))), tuple(r[c] for c in cols))


def refresh(acted=None, gate_skip=None):
    E._chooser_gate_skip = lambda: gate_skip if gate_skip is not None else set()
    real = E.store_rows_strict

    def sr(q, args=()):
        if "from chooser_shadow" in q:
            return list(acted or [])
        return real(q, args)
    E.store_rows_strict = sr
    E._chooser_table = lambda: True
    try:
        E.hvl_refresh(NOW, force=True)
    finally:
        E.store_rows_strict = real
    return E.HVL_STATE["fr"]


def acted_row(i, gain, act="SELL"):
    return dict(ts=NOW - i * 3600, ticker="AC%d" % i, league="nfl", would_do="HOLD", rules_did=act, gain_c=gain, gain_late_c=None, acted=1, rule_v=1, live=1,
                source="explore")


def B():
    reset()
    fr = refresh()
    ok("B1 no evidence: every rule at 0%", fr.get("smart sell", {}).get("frac") == 0.0 and fr.get("loss cut", {}).get("frac") == 0.0 and E.HVL_STATE["at"] == NOW, fr)
    reset()
    put_rows([shadow_row(i, gain=12.0 + (i % 5)) for i in range(10)])
    ok("B2 10 episodes (under the minimum) stay at 0%", refresh()["smart sell"]["frac"] == 0.0)
    reset()
    put_rows([shadow_row(i, gain=12.0 + (i % 5)) for i in range(25)])
    f = refresh()
    ok("B3 25 episodes where holding won: a share above 0 and at most 50%", 0.0 < f["smart sell"]["frac"] <= E.GRAD["cap_pre"] and f["smart sell"]["n"] == 25, f)
    ok("B4 per rule: smart-sell rows give the loss cut nothing", f["loss cut"]["frac"] == 0.0 and f["loss cut"]["n"] == 0)
    reset()
    put_rows([shadow_row(i, gain=-8.0 - (i % 3)) for i in range(40)])
    ok("B5 holding LOST to the sale in the saved rows: 0%", refresh()["smart sell"]["frac"] == 0.0)
    reset()
    put_rows([shadow_row(i, gain=(15.0 if i % 2 else -14.0)) for i in range(40)])
    ok("B6 a coin flip (mean about zero): 0%", refresh()["smart sell"]["frac"] == 0.0)
    prev, mono = -1.0, True
    for n in (20, 25, 30, 40, 60, 90):
        reset()
        put_rows([shadow_row(i, gain=11.0 + (i % 4), days=9) for i in range(n)])
        v = refresh()["smart sell"]["frac"]
        mono = mono and v >= prev and v <= 0.5 + 1e-9
        prev = v
    ok("B7 the ramp never falls as the evidence grows and never passes 50% below the gate", mono and prev > 0.1, prev)
    reset()
    put_rows([shadow_row(i, rule="loss cut", gain=9.0 + (i % 4), lg=("nfl" if i % 2 else "nba")) for i in range(40)])
    f = refresh()
    ok("B8 pooled across leagues: two leagues' rows together feed ONE per-rule share", f["loss cut"]["n"] == 40 and f["loss cut"]["frac"] > 0 and f["smart sell"]["frac"] == 0.0, f)
    reset()
    rows = [shadow_row(i, gain=11.0 + (i % 4), days=9) for i in range(30)]
    put_rows(rows)
    base = refresh()["smart sell"]["frac"]
    reset()
    put_rows(rows)
    bad = [acted_row(i, -20.0) for i in range(16)]
    f = refresh(acted=bad)
    ok("B9 back-down: real vetoes (acted rows) that lost to the sale halve the share", base > 0 and f["smart sell"]["back"] >= 1 and f["smart sell"]["frac"] < base, (base, f))
    reset()
    put_rows([shadow_row(i, gain=14.0 + (i % 5), days=8, lg="nfl") for i in range(45)])
    f = refresh()
    ok("B10 a league whose own strict gate qualifies gets 100% (the others keep the pooled ramp)", f["smart sell"]["gate"].get("nfl") == 1.0
       and E.hvl_fraction("smart sell", "nfl", NOW) == 1.0 and E.hvl_fraction("smart sell", "nba", NOW) == f["smart sell"]["frac"] <= 0.5, f)
    reset()
    put_rows([shadow_row(i, gain=14.0 + (i % 5), days=8, lg="nfl") for i in range(45)])
    f = refresh(acted=[acted_row(i, -20.0) for i in range(16)])
    ok("B11 back-down halves the gate league too", f["smart sell"]["gate"].get("nfl") == 0.5, f)
    reset()
    put_rows([shadow_row(i, gain=14.0 + (i % 5), days=8, lg="nfl") for i in range(45)])
    f = refresh(gate_skip={"HV%dsm" % i for i in range(45)})
    ok("B12 skipped tickets (full slate, frozen) never count", f["smart sell"]["n"] == 0 and f["smart sell"]["frac"] == 0.0 and not f["smart sell"]["gate"], f)
    reset()
    put_rows([shadow_row(i, gain=12.0, days=9) for i in range(30)])
    f = refresh()
    E.HVL_STATE["at"] = NOW - E.HVL["ttl"] - 1
    ok("B13 a stale read is 0%", E.hvl_fraction("smart sell", "nfl", NOW) == 0.0 and f["smart sell"]["frac"] > 0)
    E.HVL_STATE["at"] = NOW
    ok("B14 an unknown league, mix or other, or an unknown rule: 0%", all(E.hvl_fraction("smart sell", lg, NOW) == 0.0 for lg in ("", "mix", "other", None)) and E.hvl_fraction("take profit", "nfl", NOW) == 0.0)
    E.CFG["hold_veto_live"] = False
    E.hvl_refresh(NOW + 700, force=True)
    ok("B15 switch off: the refresh clears the share to 0", E.HVL_STATE["at"] == 0.0 and E.hvl_fraction("smart sell", "nfl", NOW + 700) == 0.0)
    reset()
    put_rows([shadow_row(i, gain=12.0, days=9) for i in range(30)])
    real = E.hold_veto_live_rows
    E.hold_veto_live_rows = lambda now=None: None
    refresh()
    E.hold_veto_live_rows = real
    ok("B16 unreadable evidence: share cleared to 0, nothing raised", E.HVL_STATE["at"] == 0.0 and E.HVL_STATE["fr"] == {})
    reset()
    put_rows([shadow_row(i, gain=12.0, days=9) for i in range(30)])
    refresh()
    E.CFG["hold_veto"] = False
    ok("B17 each parent switch (hold_veto, chooser_graduated, chooser_shadow) off turns the live veto off",
       not E.hvl_on() and (E.CFG.update(hold_veto=True, chooser_graduated=False) or not E.hvl_on()) and (E.CFG.update(chooser_graduated=True, chooser_shadow=False) or not E.hvl_on()))
    E.CFG.update(hold_veto=True, chooser_graduated=True, chooser_shadow=True)
    ok("B18 ...and all on, it is on", E.hvl_on())
    ts = [f"CT{i}" for i in range(400)]
    set_share(0.1, 0.1)
    m10 = {t for t in ts if E.hvl_member(t, "smart sell", "nfl", NOW)}
    set_share(0.2, 0.2)
    m20 = {t for t in ts if E.hvl_member(t, "smart sell", "nfl", NOW)}
    set_share(0.0, 0.0)
    m0 = {t for t in ts if E.hvl_member(t, "smart sell", "nfl", NOW)}
    ok("B19 stable nested slices: in at 10% stays in at 20%; about the share; 0% takes nobody", m10 <= m20 and 20 <= len(m10) <= 60 and 50 <= len(m20) <= 110 and not m0)
    ok("B20 the bucket is a hash of its own salt, not Python's per-run hash, and unknown ids have none",
       E.hvl_bucket("CT1") == E.hvl_bucket("CT1") and E.hvl_bucket("CT1") != E.chooser_grad_bucket("CT1") and E.hvl_bucket(None) is None and E.hvl_bucket("  ") is None)


def C():
    reset(); setup()
    v = review()
    ok("C1 happy path: HOLD 30c vs sale 10c (hurdle 6) -> a veto with the give-up and the chooser's ev", v and v["mode"] == "veto" and v["act"] == "SELL" and v["giveup"] == 1.0
       and v["ev"]["HOLD"] == 30.0, v)
    reset(); setup(inp(cost=30.0, bid=20.0))
    v = review("cut loss")
    ok("C2 a loss cut (bid under cost) is vetoed as a CUT", v and v["act"] == "CUT", v)
    reset(); setup()
    ok("C3 checkpoint counts as a smart sell", review("checkpoint") is not None)
    for why in ("take profit", "lock in", "plan", "full slate", "chooser sell", "stop loss", None):
        reset(); setup()
        ok("C4 the %s sale is never reviewed (no veto)" % why, review(why) is None)
    reset(); setup(inp(bid=57.0))
    ok("C5 HOLD ahead by under the margin: the rule's sale stands", review() is None)
    reset(); setup(inp(bid=70.0))
    ok("C6 the chooser itself prefers the sale (SELL beats HOLD): no veto", review() is None)
    reset(); setup(inp(bid=34.0))          # HOLD 30 vs sale +4: ahead 26 but the chooser would sell? no: sale < hold. veto stands, hurdle small
    ok("C7 a small banked profit: a veto stands", review() is not None)
    reset(); setup(inp(q=0.5, lam=0.0, cost=20.0, bid=61.0))   # HOLD 30c, sale 41c: sale ahead
    ok("C8 the sale ahead of HOLD: no veto", review() is None)
    reset(); setup(inp(q=0.6, lam=0.0, cost=20.0, bid=40.0))   # HOLD 40c, sale 20c, margin 20; hurdle 5 + .5*20*.4 = 9
    ok("C9 lock-in: the same margin passes where the banked profit is small", review() is not None)
    reset(); setup(inp(q=0.5, lam=0.0, cost=0.0, bid=45.0))    # HOLD 50c, sale 45c: margin 5 (not over the 5c edge) -> HOLD by tie, no
    ok("C10 a margin of exactly the edge is not enough", review() is None)
    reset(); setup(inp(q=0.5, lam=0.0, cost=10.0, bid=45.0))   # HOLD 40c, sale 35c: margin 5 -> no
    reset(); setup(inp(q=0.55, lam=0.0, cost=10.0, bid=38.0))  # HOLD 45c, sale 28c, margin 17, hurdle 5 + .5*28*.45 = 11.3 -> veto
    ok("C11 lock-in hurdle: a 17c margin on a 28c banked profit passes (hurdle ~11)", review() is not None)
    reset(); setup(inp(q=0.55, lam=0.0, cost=10.0, bid=48.0))  # HOLD 45c, sale 38c: margin 7, hurdle 5 + .5*38*.45 = 13.5 -> no
    ok("C12 ...and a 7c margin over a 38c banked profit does NOT (the lock-in is worth more than the sliver)", review() is None)
    # fail closed, one at a time
    cases = {}
    reset(); setup(); E.CFG["hold_veto_live"] = False; cases["switch off"] = review()
    reset(); setup(); E.CFG["chooser_graduated"] = False; cases["graduated off"] = review()
    reset(); setup(); E.ROLE_BACKUP = True; cases["backup role"] = review()
    reset(); setup(); E._chooser_full_auto = lambda: False; cases["full auto off"] = review()
    reset(); setup(hedged=True); cases["hedged"] = review()
    reset(); setup(); set_share(0.0, 0.0); cases["share 0"] = review()
    reset(); setup(); set_share(1.0, 1.0, at=NOW - E.HVL["ttl"] - 10); E.HVL_STATE["at"] = E.time.time() - E.HVL["ttl"] - 10; cases["stale share"] = review()
    reset(); setup(); E.HVL_STATE["fr"] = {}; cases["no evidence"] = review()
    reset(); setup(); set_share(1.0, 0.0); cases["wrong rule's share only (loss cut at 0)"] = review("cut loss")
    reset(); setup(); E.E_ = None; E.leg_score = lambda l: {"state": "pre"}; cases["no game in play"] = review()
    reset(); setup(); E.leg_score = lambda l: {"state": "post"}; cases["a game decided but not settled"] = review()
    reset(); setup(); E.fresh_live_score = lambda tk, side, now=None, loose=False: (False, "old"); cases["stale score"] = review()
    reset(); setup(); E.leg_score = lambda l: None; cases["no score"] = review()
    reset(); setup(); E.BOOK_DEPTH.clear(); cases["no cached book (never fetched here)"] = review()
    reset(); setup(); E.BOOK_DEPTH["KXNFLGAME-A-T"] = (E.time.time() - 120, {"bid": 0.5, "ask": 0.52}); cases["old book"] = review()
    reset(); setup(); E.BOOK_DEPTH["KXNFLGAME-A-T"] = (E.time.time(), {"bid": 0.5, "ask": None}); cases["one-sided book (no ask, thin bid)"] = review()
    reset(); setup(); E.BOOK_DEPTH["KXNFLGAME-A-T"] = (E.time.time(), {"bid": 0, "ask": 0.5}); cases["no bid"] = review()
    reset(); setup(); E.BOOK_DEPTH["KXNFLGAME-A-T"] = (E.time.time(), {"bid": 0.5, "ask": 1.0}); cases["ask at 100"] = review()
    reset(); setup(); E._grad_shrunk = lambda t_, h: (None, None); cases["no real fresh offer"] = review()
    reset(); setup(inp(bid=None)); cases["no bid in the inputs"] = review()
    reset(); setup(inp(lam=None)); cases["ride it out (no risk scale)"] = review()
    reset(); setup(inp(q=None)); cases["no chance"] = review()
    reset(); setup(); E._chooser_inputs = lambda *a, **k: dict(inp(), live=False); cases["not live"] = review()
    reset(); setup(); E._chooser_inputs = lambda *a, **k: dict(inp(), score="no", score_why="stale"); cases["chooser says no fresh score"] = review()
    reset(); setup(); E._chooser_inputs = lambda *a, **k: dict(inp(), kinds=["win", "spread"]); cases["a spread leg"] = review()
    reset(); setup(); E._chooser_inputs = lambda *a, **k: dict(inp(), league="mix"); cases["unknown league"] = review()
    reset(); setup(gu=None); cases["unknown give-up"] = review()
    reset(); setup(act_ok=False); cases["Pause / cap / brake / limit refuses"] = review()
    reset(); setup(); E.chooser_grad_act_ok = lambda *a, **k: 1 / 0; cases["act-time limits unreadable"] = review()
    reset(); setup(); E._grad_shrunk = lambda *a: 1 / 0; cases["an error inside"] = review()
    reset(); setup(); E.CH_GRAD["limit"] = 0.0; cases["no trial budget"] = review()
    reset(); setup(); E.CH_GRAD["acts"] = E.GRAD["max_acts"]; cases["weekly act cap used"] = review()
    reset(); setup(gu=500.0); cases["give-up bigger than the budget"] = review()
    for k, v in cases.items():
        ok("C13 fail closed: %s -> the rule's sale stands" % k, v is None, v)
    ok("C14 junk never raises", E.hvl_review(None, None, "smart") is None and E.hvl_review("x", {}, "smart") is None and E.hvl_review("x", {"need": 5}, "smart") is None)
    reset(); setup()
    E.CH_GRAD["veto"]["CT1"] = E.time.time()
    E.CH_GRAD["limit"] = 0.0
    ok("C15 a veto already charged (within 6h) stands even when the budget is full for NEW ones", review() is not None)


def D():
    a = ENG.index("\n# ---- hold-veto Stage 2")
    b = ENG.index("\ndef chooser_grad_by(")
    blk = ENG[a:b]
    review_fns = ("hvl_review", "_hvl_state_ok", "hvl_fraction", "hvl_member", "hvl_hurdle", "hvl_bucket", "hvl_on")
    bad = []
    for fn in review_fns:
        s0 = ENG.index("\ndef %s(" % fn); s1 = ENG.index("\n\n\n", s0)
        body = ENG[s0:s1]
        for w in ("requests.", "urllib", "socket.", "sleep(", "store_x", "store_rows", "place_order", "get_cash_offer", "book_depth(", "kalshi_req", "api_get", "api_post",
                  "save_json", "open(", "hold_veto_shadow"):
            if w in body:
                bad.append((fn, w))
    ok("D1 the sell-path functions are memory only: no network, sleep, database, file, order, no fetching book read", not bad, bad)
    ok("D2 only the tick's refresh reads the database", "hvl_refresh" in blk and ENG.count("hvl_refresh(") == 2 and ENG.count("hold_veto_live_rows(") == 2)
    ok("D3 the rules reviewed are exactly smart, checkpoint, cut loss", E.HVL["rules"] == {"smart": "smart sell", "checkpoint": "smart sell", "cut loss": "loss cut"})
    k = ENG.index("(Stage 2) the evidence-driven hold")
    loop = ENG[k - 140:k + 900]
    ok("D4 the loop asks only for those rules, never for Pete's stop-loss, and only when no exploration decision was made", 'gd is None and why in HVL["rules"] and not sl_ready.get(t)' in loop)
    ok("D5 a veto is held only if recorded and budgeted (chooser_grad_veto_note), else the rule sells", "chooser_grad_veto_note(t, h, ov_h, hv)" in loop)
    ok("D6 the loop keeps its one hold branch: a veto puts nothing in the sale list (why None -> continue)", 'elif gd and gd["mode"] == "veto":\n                continue' in ENG)
    ok("D7 the block creates no order or sale: no auto_sell_now / place_order / cands in it", all(w not in blk for w in ("auto_sell_now", "place_order", "cands.append", "log_decision(")))
    ok("D8 the loop's exception path leaves the rule's sale in force", "except Exception:\n                    pass                                  # any error: the rule sells exactly as before" in ENG)
    # outer limits untouched: Pete's own settings are not read or written by the block
    ok("D9 Pete's outer limits (auto_cap, stop_loss, take_profit, lock_trail, ride) are not changed by the block", all(w not in blk for w in ('CFG["auto_cap"]', 'CFG["stop_loss"]', 'CFG["take_profit"]', "set_setting", "save_settings")))
    ok("D10 no dollar balance is printed: the console line is percent and counts only", "balance" not in blk and "$" not in blk.split("def hvl_note")[1])


def E_():
    reset(); setup()
    E.CH_GRAD["limit"] = 1.0
    v = review()
    ok("E1 with room in the budget the veto stands", v is not None)
    E.CH_GRAD["pend"] = [(NOW, "OTHER", 0.95)]
    E.CH_GRAD["limit"] = 1.0
    ok("E2 the shared trial budget (explore vetoes and sales) is what it spends: used + give-up over the limit -> the rule's sale stands", review(now=E.time.time()) is None)
    reset(); setup()
    E.CH_GRAD["acts"] = E.GRAD["max_acts"] - 1
    ok("E3 the ninth act this week still stands", review() is not None)
    E.CH_GRAD["acts"] = E.GRAD["max_acts"]
    ok("E4 the tenth is refused (10 acts a week, shared)", review() is None)
    reset(); setup()
    h = E.MINE["hold"]["CT1"]
    v = review()
    got = []
    real_put = E._chooser_put
    E._chooser_put = lambda kind, row, key, now, force=False: got.append((kind, row, key))
    real_row = E._chooser_row
    E._chooser_row = lambda t_, side, i_, rules_did, now, val=None: {"ticker": t_, "rules_did": rules_did}
    try:
        stood = E.chooser_grad_veto_note("CT1", h, "SELL", v)
    finally:
        E._chooser_put, E._chooser_row = real_put, real_row
    r = got[0][1] if got else {}
    ok("E5 a stood veto is recorded as an ACTED HOLD row against the rule's sale, charged to the budget", stood and r.get("would_do") == "HOLD" and r.get("acted") == 1
       and r.get("rules_did") == "SELL" and r.get("source") == "explore" and r.get("giveup") == 1.0 and "CT1" in E.CH_GRAD["veto"] and any(x[1] == "CT1|veto" or x[1] == "CT1" for x in [(0, k) for k in []]) is False)
    ok("E6 ...and its spend is counted at once (before its row is saved)", E.chooser_grad_used(E.time.time()) >= 1.0)


def F():
    wsrc = open(os.path.join(REPO, "watcher", "combo_watcher.py"), encoding="utf-8").read()
    ok("F1 the switch defaults on", E.CFG.get("hold_veto_live") is True)
    ok("F2 registered in SHARED_KEYS and WATCHER_SYNCED", "hold_veto_live" in E.SHARED_KEYS and "hold_veto_live" in E.WATCHER_SYNCED)
    wl = [ln for ln in wsrc.split("\n") if '"slate_manage"' in ln]
    ok("F3 the watcher's two key lists carry it", len(wl) >= 2 and all('"hold_veto_live"' in ln for ln in wl))
    ok("F4 it is a strict read (a malformed value is off)", 'shared_flag("hold_veto_live", strict=True)' in ENG)
    reset()
    ok("F5 hvl_on needs all four switches", E.hvl_on() and all(not (E.CFG.update(hold_veto=True, hold_veto_live=True, chooser_shadow=True, chooser_graduated=True) or E.CFG.update({k: False}) or E.hvl_on())
                                                                for k in ("hold_veto", "hold_veto_live", "chooser_shadow", "chooser_graduated")))
    reset()
    E.CFG["hold_veto_live"] = "off"
    real = E.shared_flag
    E.shared_flag = lambda key, default=True, strict=False: (_ for _ in ()).throw(ValueError("x"))
    ok("F6 an unreadable switch is off", E.hvl_on() is False)
    E.shared_flag = real
    reset(); set_share(0.3, 0.3)
    lines = []
    real_note = E.console_note
    E.console_note = lambda m: lines.append(m)
    try:
        E.hvl_note(NOW + 4000)
        E.hvl_note(NOW + 4001)
    finally:
        E.console_note = real_note
    ok("F7 the hourly console line prints the share in percent and counts only, once an hour", len(lines) == 1 and lines[0].startswith("hold_veto_live:") and "30%" in lines[0], lines)


def G():
    def run_mutant(old, new, fn_name, check):
        i = ENG.index("\ndef %s(" % fn_name) + 1
        j = ENG.index("\n\n\n", i)
        src = ENG[i:j] + "\n"
        if old not in src:
            return None
        saved = getattr(E, fn_name)
        exec(compile(src.replace(old, new, 1), "mutant", "exec"), E.__dict__)
        try:
            return bool(check())
        finally:
            setattr(E, fn_name, saved)

    def lock_in_check():
        reset(); setup(inp(q=0.55, lam=0.0, cost=10.0, bid=48.0))
        return review() is None
    r = run_mutant("HVL[\"lock_w\"] * max(0.0, s) * (1.0 - qq)", "0.0", "hvl_hurdle", lock_in_check)
    ok("G1 mutant: no lock-in term -> C12 is caught", r is False, r)

    def state_check():
        reset(); h = setup()
        h["need"] = [(("yes", "KXNFLGAME-A-T"), 1.0), (("yes", "KXNFLGAME-B-T"), 1.0)]
        E.BOOK_DEPTH["KXNFLGAME-B-T"] = (E.time.time(), {"bid": 0.5, "ask": 0.52})
        E.leg_score = lambda l: {"state": "in" if l["ticker"].endswith("A-T") else "post"}
        return review() is None
    r = run_mutant('elif sc and sc.get("state") == "post":\n                return False', "elif False:\n                return False", "_hvl_state_ok", state_check)
    ok("G2 mutant: a decided-not-settled game ignored -> caught", r is False, r)

    def stale_check():
        reset(); setup(); E.HVL_STATE["at"] = 1.0
        return E.hvl_fraction("smart sell", "nfl", NOW) == 0.0
    r = run_mutant("or now - HVL_STATE[\"at\"] > HVL[\"ttl\"]", "", "hvl_fraction", stale_check)
    ok("G3 mutant: a stale share is read -> caught", r is False, r)

    def margin_check():
        reset(); setup(inp(bid=57.0))
        return review() is None
    r = run_mutant('if not ev["HOLD"] - ev[act] > hvl_hurdle(ev[act], inp.get("q")):', "if False:", "hvl_review", margin_check)
    ok("G4 mutant: no margin / hurdle test -> caught", r is False, r)

    def book_check():
        reset(); setup(); E.BOOK_DEPTH.clear()
        return review() is None
    r = run_mutant('got[1] if got and now - got[0] < 60 else None', 'got[1] if got else {"bid": 0.5, "ask": 0.52}', "_hvl_state_ok", book_check)
    ok("G5 mutant: a missing cached book is accepted -> caught", r is False, r)

    def budget_check():
        reset(); setup(); E.CH_GRAD["limit"] = 0.0
        return review() is None
    r = run_mutant("and not chooser_grad_budget_ok(gu, now=now)", "and False", "hvl_review", budget_check)
    ok("G6 mutant: the shared budget skipped -> caught", r is False, r)
    ok("G7 mutant: the loop without the stop-loss skip is caught by the source scan", 'gd is None and why in HVL["rules"] and not sl_ready.get(t)' in ENG
       and 'gd is None and why in HVL["rules"]:' not in ENG)
    reset()


def H():
    """Review fix: take profit / lock in must never be hidden behind the lowest-bar label (smart, checkpoint, cut loss) and so be held by a veto."""
    reset()
    P, COST = 10.0, 3.0
    disc = E.kalshi_discount(True)
    base = {"kind": "combo", "pays": P, "cost": COST, "live": True, "real": 0.0}
    smart_prm = {"smart": True, "lam": 2.0, "floor": 0.0, "tp": 0, "trail": True, "cut_ok": False}
    # scenario 1: ran well past the lock-in arm, then fell 20%+; smart's bar is met too, so the label is "smart" and lock-in is never looked at
    q1 = 5.0 / (disc * P)
    s1 = dict(base, value=disc * q1 * P, peak=8.0, q=q1)
    d1 = E.exit_policy(s1, smart_prm)
    d1b = E.exit_policy(s1, dict(smart_prm, smart=False))
    ok("H1 setup: lock-in is hidden behind smart's label (the label is smart; with smart off it is lock in)", d1["reason"] in ("smart", "checkpoint") and d1b["reason"] == "lock in", (d1, d1b))
    # scenario 2: take profit (60% of payout) is also met but smart's bar is lower
    q2 = 0.97
    s2 = dict(base, value=disc * q2 * P, peak=disc * q2 * P, q=q2)
    d2 = E.exit_policy(s2, dict(smart_prm, tp=0.3, lam=8.0))
    d2b = E.exit_policy(s2, dict(smart_prm, tp=0.3, smart=False))
    ok("H2 setup: take profit is hidden behind smart's lower bar", d2["reason"] in ("smart", "checkpoint") and d2b["reason"] == "take profit", (d2, d2b))

    def held(q, peak, tp):
        E.CFG.update(take_profit=tp, lock_trail=True)
        E.MINE["peak"] = {"CT1": peak}
        E.MINE["cash"] = {}
        return {"p": q, "pays": P, "cost": COST, "left": 1, "need": [(("yes", "KXNFLGAME-A-T"), 1.0)], "legs_left": [("x", True, 1.0)], "label": "L"}
    E.knob_exit_prm = lambda tks: {}
    h1, h2 = held(q1, 8.0, 0), held(q2, disc * q2 * P, 30)
    ok("H3 the guard sees lock-in hidden behind smart", E.protected_rule_fires("CT1", h1) is True)
    h1c = held(q1, 8.0, 0); E.CFG["lock_trail"] = False
    ok("H3b ...and not when lock in is off", E.protected_rule_fires("CT1", h1c) is False)
    h2 = held(q2, disc * q2 * P, 30)
    ok("H4 the guard sees take profit hidden behind smart", E.protected_rule_fires("CT1", h2) is True)
    h0 = held(0.5, 3.0, 0)
    ok("H5 nothing protected would fire: the guard is False (a veto may go on)", E.protected_rule_fires("CT1", h0) is False)
    ok("H6 fail closed: junk or an error is True", E.protected_rule_fires("CT1", None) is True and E.protected_rule_fires("CT1", {"pays": 1}) is True)
    real_kd = E.kalshi_discount
    E.kalshi_discount = lambda *a: 1 / 0
    ok("H7 an exception inside is True (the rule stands)", E.protected_rule_fires("CT1", h0) is True)
    E.kalshi_discount = real_kd

    # through the real sale loop: both veto sites (Stage 1 overrule, Stage 2 hvl) must stand down
    def run_loop(h, stage, label="smart"):
        E.CFG.update(auto_sell=True, chooser_graduated=True)
        noted, got = [], []
        keep = {k: getattr(E, k) for k in ("can_trade", "trading_paused", "sell_held", "fs_frozen", "stop_loss_check", "take_profit_reason", "chooser_graduated_on",
                                           "chooser_grad_overrule", "hvl_review", "chooser_grad_veto_note", "chooser_ask_run", "hands_off", "break_watch_held",
                                           "chooser_line_prune", "real_ask_prune", "sl_mode", "lcs_review", "sl_allowed", "knob_exit_prm")}
        E.can_trade = lambda: True; E.trading_paused = lambda: False; E.sell_held = lambda out: False
        E.fs_frozen = lambda hold: (set(), set()); E.stop_loss_check = lambda *a, **k: (False, "")
        E.take_profit_reason = lambda t, hh, cut_ok=False: (label, 1.0)
        E.chooser_graduated_on = lambda: True
        E.hands_off = lambda t: False
        E.break_watch_held = lambda: None
        E.chooser_line_prune = lambda live: None; E.real_ask_prune = lambda live: None
        E.sl_mode = lambda: "never"; E.sl_allowed = lambda tks: False
        veto = {"mode": "veto", "act": "SELL", "giveup": 1.0, "ev": {}}
        E.chooser_grad_overrule = lambda t, hh, now=None: veto if stage == 1 else None
        E.hvl_review = lambda t, hh, why, now=None: veto if stage == 2 else None
        E.chooser_grad_veto_note = lambda t, hh, act, v: (noted.append(t), True)[1]
        E.chooser_ask_run = lambda ask_later, cands, asked, began: (got.extend(list(cands)), cands.clear())
        E.MINE["hold"] = {"CT1": dict(h)}; E.MINE["busy"] = False; E.MINE["tp_asked"] = {}
        try:
            with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
                E.auto_sell_now({"acts": {}})
        finally:
            for k, v in keep.items():
                setattr(E, k, v)
        return noted, [c[2] for c in got]
    E.CFG["lock_trail"] = True
    h1, h2, h0 = held(q1, 8.0, 0), held(q2, disc * q2 * P, 30), held(0.5, 3.0, 0)
    for stage in (1, 2):
        for nm, hh, tpv in (("lock in", h1, 0), ("take profit", h2, 30)):
            E.CFG["take_profit"] = tpv; E.MINE["peak"] = {"CT1": hh["pays"] * 0.8 if nm == "lock in" else disc * q2 * P}
            n_, c_ = run_loop(hh, stage)
            ok("H8 stage %d: %s hidden behind the smart label is NOT vetoed (no veto recorded, the rule's sale goes ahead)" % (stage, nm), not n_ and c_ == ["smart"], (n_, c_))
        E.CFG["take_profit"] = 0; E.MINE["peak"] = {"CT1": 3.0}
        n_, c_ = run_loop(h0, stage)
        ok("H9 stage %d control: with no protected rule firing the veto still applies" % stage, n_ == ["CT1"] and c_ == [], (n_, c_))
    # mutants: drop each guard
    for stage, old, new in ((1, 'if gd["mode"] == "veto" and protected_rule_fires(t, h):', 'if False:'),
                            (2, "None if protected_rule_fires(t, h) else hvl_review(t, h, why)", "hvl_review(t, h, why)")):
        src = ENG[ENG.index("\ndef auto_sell_now(") + 1:]
        src = src[:src.index("\n\n\ndef ")] + "\n"
        if old not in src:
            ok("H10 stage %d mutant applies" % stage, False); continue
        saved = E.auto_sell_now
        exec(compile(src.replace(old, new, 1), "mutant", "exec"), E.__dict__)
        E.CFG["take_profit"] = 0; E.MINE["peak"] = {"CT1": 8.0}
        try:
            n_, c_ = run_loop(held(q1, 8.0, 0), stage)
        finally:
            E.auto_sell_now = saved
        ok("H10 stage %d mutant: without the guard the lock-in is held (caught)" % stage, bool(n_) and c_ == [], (n_, c_))
    ok("H11 both veto sites are guarded in the source", ENG.count("protected_rule_fires(t, h)") >= 2 and "def protected_rule_fires(" in ENG)
    reset()


for name, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H)):
    section(name, fn)
