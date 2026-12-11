# CHECK: group=engine
# The per-game action chooser, PR D (DOUBLE DOWN): buy MORE of a combo already held, as one more per-combo chooser action. OFF BY DEFAULT behind
# its OWN switch (`chooser_doubledown`) and its own strict per-league evidence gate (30+ settled episodes, t >= 3, 3+ days, train AND holdout
# gaining, bootstrap low end over zero, read under 6 hours old, fail closed, live=1 rows of THIS action only). Counts toward every Full-auto
# limit, one try, never above the original stake, never twice on one combo (an unreadable marker means "done"), never on a hedged, full-slate,
# frozen or pending-sell combo, and its own value must beat HOLD by the margin on Kalshi's REAL quote. No dollar amounts anywhere. Kalshi is fake.
import os, io, json, time, tempfile, importlib.util, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
E.DOUBLED = os.path.join(E.HERE, "combo_doubled.json")
E.BUY_RATIO = os.path.join(E.HERE, "combo_buy_ratio.json")
E.save_json(E.BUY_RATIO, {str(k): [1.0] * 10 for k in range(1, 9)})      # learned: quote payout equals board payout, so the fixtures below price at the board plus the fee
E.HEDGES = os.path.join(E.HERE, "hedges.json")
SF = os.path.join(E.HERE, "saved.json")
E.MAIN_SAVED = SF
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXMVE-DD1"
L1, L2 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19NYKMIA-NYK"


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return changed


# ---- 0. registration: off by default, registered everywhere, no dollar text in the Settings line
ok("the switch is OFF by default", E.CFG.get("chooser_doubledown") is False and E.DEFAULTS.get("chooser_doubledown") is False)
ok("the switch is a shared setting", "chooser_doubledown" in E.SHARED_KEYS)
WSRC = open("wtest/combo_watcher.py", encoding="utf-8").read()
ok("the watcher syncs it and accepts it as a setting (and shows its line)", WSRC.count('"chooser_doubledown"') >= 3 and "chooser_dd_view" in WSRC, WSRC.count('"chooser_doubledown"'))
JS = open("wtest/spa/settings.js", encoding="utf-8").read()
ok("the settings page has its own row naming Full auto and Auto cash-out", JS.count("chooser_doubledown") >= 2 and "Full auto" in JS[JS.rindex("chooser_doubledown"):JS.rindex("chooser_doubledown") + 700])
ok("with nothing set it reads off and says so in plain words", E.chooser_dd_on() is False and "off" in E.chooser_dd_view()["text"] and "$" not in E.chooser_dd_view()["text"])

# ---- 1. the strict switch
E.CFG.update(chooser_shadow=True, chooser_doubledown=True)
E.DDH.update(at=NOW, h={"*": 0.0})                  # the split-record veto (hold-back only) has refreshed and holds nothing back here; it has its own tests in t_slate_evidence_auto.py


def flag(val, missing=False):
    E.save_json(SF, {} if missing else {"chooser_doubledown": val})
    return E.chooser_dd_on()


bad = [b for b in ("false", "False", "", "0", "no", 0, 2, None, [], {}, [True], "off", 0.5) if flag(b)]
ok("strict switch: malformed values (text 'false', 0, empty, None, lists) read OFF", not bad, bad)
ok("strict switch: True, 'true', 1 read ON", flag(True) and flag("true") and flag("TRUE") and flag(1))
E.CFG["chooser_doubledown"] = False
ok("strict switch: a missing key falls back to the saved default, which is OFF", flag(None, missing=True) is False)
E.CFG["chooser_doubledown"] = True
ok("strict switch: a missing key with the default on is ON", flag(None, missing=True) is True)
E.save_json(SF, {"chooser_doubledown": True, "chooser_shadow": False})
ok("record-only rows off turns it off too (they are its evidence)", E.chooser_dd_on() is False)
os.remove(SF)

# ---- 2. the pure decision
H_INP = {"kind": "combo", "league": "nba", "kinds": ["win", "win"], "q": 0.6, "lam": 0.2, "cost_c": 50.0, "bid_c": None, "slip": None,
         "hedge_c": None, "legs_left": 2, "live": True, "score": "fresh", "score_why": ""}
H0 = dict(H_INP, lam=0.0)                                       # no risk haircut: the value of one more contract is exactly 100 x q
d = E.chooser_dd_decide(dict(H_INP, ask_c=40.0))
ok("decide: a price well under the value: DOUBLE_DOWN, and the value is the gain over not buying", d["action"] == "DOUBLE_DOWN" and d["ev"]["DOUBLE_DOWN"] > 5)
ok("decide: the reason is plain words with no dollar sign", "$" not in d["reason"] and "cents" in d["reason"])
ok("decide: exactly the 5-cent margin is a tie and a tie holds", E.chooser_dd_decide(dict(H0, ask_c=55.0))["action"] == "HOLD")
ok("decide: just over the margin acts", E.chooser_dd_decide(dict(H0, ask_c=54.9))["action"] == "DOUBLE_DOWN")
ok("decide: the price went UP since the buy but one more is still worth it: DOUBLE_DOWN", E.chooser_dd_decide(dict(H0, cost_c=30.0, ask_c=40.0))["action"] == "DOUBLE_DOWN")
ok("decide: the price is far BELOW what was paid but one more is worth no more than the margin: HOLD (no averaging down on sunk cost)",
   E.chooser_dd_decide(dict(H0, cost_c=90.0, ask_c=57.0))["action"] == "HOLD" and E.chooser_dd_decide(dict(H0, cost_c=90.0, ask_c=55.0))["action"] == "HOLD")
ok("decide: what was paid never changes the decision", len({E.chooser_dd_decide(dict(H0, cost_c=c, ask_c=40.0))["action"] for c in (5.0, 30.0, 50.0, 90.0)}) == 1
   and len({E.chooser_dd_decide(dict(H0, cost_c=c, ask_c=40.0))["ev"]["DOUBLE_DOWN"] for c in (5.0, 30.0, 50.0, 90.0)}) == 1)
ok("decide: a chance under the floor holds even when the price is tiny", E.chooser_dd_decide(dict(H0, q=0.08, ask_c=1.0))["action"] == "HOLD" and E.chooser_dd_decide(dict(H0, q=0.10, ask_c=1.0))["action"] == "DOUBLE_DOWN")
dn = E.chooser_dd_decide(dict(H_INP, q=0.3, cost_c=90.0, ask_c=60.0))
ok("decide: a price over the value holds", dn["action"] == "HOLD" and dn["ev"]["DOUBLE_DOWN"] is not None and dn["ev"]["DOUBLE_DOWN"] <= 0)
ok("decide: a value of exactly zero after fees holds", E.chooser_dd_decide(dict(H0, q=0.5, ask_c=50.0))["action"] == "HOLD")
ok("decide: the value is the risk-adjusted chance less the price", abs(E.chooser_dd_decide(dict(H_INP, ask_c=40.0))["ev"]["DOUBLE_DOWN"] - (100 * (0.6 - 0.2 * (0.24 ** 0.5)) - 40.0)) < 0.01)
for nm, kw in (("no price", {"ask_c": None}), ("a price of zero", {"ask_c": 0.0}), ("a price of a hundred", {"ask_c": 100.0}), ("a text price", {"ask_c": "x"}),
               ("no chance", {"q": None}), ("no risk scale", {"lam": None}), ("no cost", {"cost_c": None}), ("a stale score", {"score": "no", "score_why": "stale"}),
               ("a spread leg", {"kinds": ["win", "spread"]}), ("an unknown league", {"league": None}), ("a negative scale", {"lam": -1.0})):
    ok("decide: %s holds" % nm, E.chooser_dd_decide(dict(H_INP, **dict({"ask_c": 40.0}, **kw)))["action"] == "HOLD")
ok("decide: another action beating HOLD (a real sale offer far above the value) leaves it to that action",
   E.chooser_dd_decide(dict(H_INP, ask_c=40.0, bid_c=95.0, slip=1.0))["action"] == "HOLD")
ok("decide: junk never raises", all(E.chooser_dd_decide(x)["action"] == "HOLD" for x in (None, {}, [], "x", 5)) and E.chooser_dd_decide(H_INP, "junk")["action"] == "HOLD")
ok("decide: a doubled chance (q over 1) holds", E.chooser_dd_decide(dict(H_INP, q=1.5, ask_c=40.0))["action"] == "HOLD")

# ---- 3. the evidence gate: only this action's own rows, strict bar
def mk(i, g, act="DOUBLE_DOWN", acted=0, tk=None, lg="nba", day=None, rv=None, live=1):
    return {"ts": 1000.0 + (i * 40000.0 if day is None else day * 86400 + i), "ticker": tk or "G%d" % i, "league": lg, "would_do": act, "rules_did": "HOLD", "gain_c": g, "acted": acted, "live": live,
            "rule_v": E.DD["rule_v"] if rv is None else rv or None}


STRICT = dict(t_bar=E.KNOB_EVIDENCE_STRICT["se"], min_n=E.DD_MIN_N)
good = [mk(i, 10.0 + (1 if i % 2 else -1), day=i % 12) for i in range(30)]
ok("gate rows: 30 clear double-down episodes pass the strict bar", E.chooser_gate_rows(good, group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] == "QUALIFIES")
ok("gate rows: 29 do not (30 settled episodes minimum)", E.chooser_gate_rows(good[:29], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES")
ok("gate rows: the bar is thirty and strict", E.DD_MIN_N == 30 and E.KNOB_EVIDENCE_STRICT["se"] >= 3.0)
ok("gate rows: without the action filter double-down rows count for nothing (the SELL gate never sees them)", E.chooser_gate_rows(good, group="nba")["verdict"] != "QUALIFIES" and E.chooser_gate_rows(good, group="nba").get("n", 0) == 0)
ok("gate rows: other actions' rows never count toward double down", E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), act="CUT", day=i % 4) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES")
ok("gate rows: only one day of episodes is not enough (3 different days)", E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=0) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES")
thin = [mk(i, 10.0 + (13 if i % 2 else -13), day=i % 4) for i in range(40)]
ok("gate rows: a thin edge (t under 3) passes the plain bar but not the strict one", E.chooser_gate_rows(thin, group="nba", action="DOUBLE_DOWN", min_days=3)["verdict"] == "QUALIFIES"
   and E.chooser_gate_rows(thin, group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES")
real_acted = [mk(100 + i, -12.0 + (1 if i % 2 else -1), acted=1, tk="G%d" % i, day=i % 12) for i in range(30)]
ok("gate rows: real double downs that lost to not buying pull a good record back under the bar", E.chooser_gate_rows(good + real_acted, group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES")

E._chooser_table()
E.store_x("delete from chooser_shadow")
INSR = "insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, live, scored, q, rule_v) values (?,?,?,?,?,?,?,?,?,1,0.5,%d)" % E.DD["rule_v"]
for i in range(30):
    day = 86400.0 * (i % 12)
    E.store_x(INSR, (1000.0 + day + i, "D%d" % i, "combo", "yes", "nba", "DOUBLE_DOWN", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))     # live=1: counts
    E.store_x(INSR, (1000.0 + day + i, "P%d" % i, "combo", "yes", "nfl", "DOUBLE_DOWN", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 0))     # pregame: never
    E.store_x(INSR, (1000.0 + day + i, "S%d" % i, "combo", "yes", "mls", "SELL", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))            # sell rows: not DD
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("refresh: a league with a clear live double-down record is live for DOUBLE_DOWN", E.chooser_live_gate("nba", NOW, "DOUBLE_DOWN")[0])
ok("refresh: pregame rows never count", not E.chooser_live_gate("nfl", NOW, "DOUBLE_DOWN")[0])
ok("refresh: sell rows never make a league live for double down", not E.chooser_live_gate("mls", NOW, "DOUBLE_DOWN")[0])
ok("refresh: double-down rows never make a league live for SELL, CUT or HEDGE", not any(E.chooser_live_gate("nba", NOW, a)[0] for a in ("SELL", "CUT", "HEDGE")))
ok("refresh: a stale read is not live", not E.chooser_live_gate("nba", NOW + 7 * 3600, "DOUBLE_DOWN")[0])
ok("refresh: no league or an unknown league fails closed", not E.chooser_live_gate("", NOW, "DOUBLE_DOWN")[0] and not E.chooser_live_gate(None, NOW, "DOUBLE_DOWN")[0] and not E.chooser_live_gate("xx", NOW, "DOUBLE_DOWN")[0])
real_rows = E.store_rows
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
E.chooser_live_refresh(NOW + 9000, force=True)
E.store_rows = real_rows
ok("refresh: a failed read clears the double-down gate too (fails closed)", not E.chooser_live_gate("nba", NOW + 9000, "DOUBLE_DOWN")[0])
E.store_x("delete from chooser_shadow")
for i in range(40):                                             # a thin but real-looking live edge (t about 2.6): passes the plain bar, not the strict one
    E.store_x(INSR, (1000.0 + 86400.0 * ((i // 2) % 12) + i, "T%d" % i, "combo", "yes", "nhl", "DOUBLE_DOWN", "HOLD", 10.0 + (14.0 if i % 2 else -14.0), 1))   # both signs on every day: the by-day train t is about 2.8, over the plain bar (2) and under the strict one (3)
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("refresh: a thin edge (t under 3) is not live for double down", not E.chooser_live_gate("nhl", NOW, "DOUBLE_DOWN")[0])
E.store_x("delete from chooser_shadow")
for i in range(40):                                             # a clear record recorded under the OLD rule (no version) or an older one: never evidence
    for lg, rv in (("old", "null"), ("v1", "1")):
        E.store_x(INSR.replace("q, rule_v) values (?,?,?,?,?,?,?,?,?,1,0.5,%d)" % E.DD["rule_v"], "q, rule_v) values (?,?,?,?,?,?,?,?,?,1,0.5,%s)" % rv),
                  (1000.0 + 86400.0 * (i % 12) + i, "O%s%d" % (lg, i), "combo", "yes", lg, "DOUBLE_DOWN", "HOLD", 10.0 + (1.0 if i % 2 else -1.0), 1))
E.CH_LIVE.update(at=0.0, by={}, act={}, ran=0.0)
E.chooser_live_refresh(NOW, force=True)
ok("refresh: a clear record under the old rule (no version, or version 1) is not live", not E.chooser_live_gate("old", NOW, "DOUBLE_DOWN")[0] and not E.chooser_live_gate("v1", NOW, "DOUBLE_DOWN")[0])
ok("gate rows: only rows of the current rule version count", E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=i % 4, rv=1) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES"
   and E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=i % 4, rv=0) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES"
   and E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=i % 4) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] == "QUALIFIES")
E.store_x("delete from chooser_shadow")
SKIP = {"on": False}
E.chooser_live_refresh(NOW, force=True)
ok("refresh: nothing recorded: nothing live", not E.chooser_live_gate("nba", NOW, "DOUBLE_DOWN")[0])

# ---- the scoring of a double-down row: one more contract at the price, against not buying
E.store_x("delete from chooser_shadow")
E._market_results = lambda want: {"W1": "yes", "L1": "no", "A1": "yes", "A2": "no"}
INS2 = ("insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, rules_val_c, live, acted, ev_dd, cost_c, q) "
        "values (?,?,?,?,?,?,?,?,1,?,?,50.0,0.6)")
for tk, ask, acted in (("W1", 40.0, 0), ("L1", 40.0, 0), ("A1", 38.0, 1), ("A2", 38.0, 1)):
    E.store_x(INS2, (NOW - 7200, tk, "combo", "yes", "nba", "DOUBLE_DOWN", "HOLD", ask, acted, 9.0))
E.store_x(INS2.replace("rules_val_c", "bid_c"), (NOW - 7200, "U1", "combo", "yes", "nba", "DOUBLE_DOWN", "HOLD", 40.0, 0, 9.0))
E._market_results = lambda want: {"W1": "yes", "L1": "no", "A1": "yes", "A2": "no", "U1": "yes"}
E.chooser_resolve(NOW)
sc = {r["ticker"]: r for r in E.store_rows("select * from chooser_shadow")}
ok("scoring: a win pays 100 minus the price", abs(sc["W1"]["gain_c"] - 60.0) < 1e-6 and abs(sc["W1"]["chooser_c"] - 60.0) < 1e-6 and sc["W1"]["rules_c"] == 0.0)
ok("scoring: a loss costs the price", abs(sc["L1"]["gain_c"] + 40.0) < 1e-6)
ok("scoring: a real double down is scored on the real price paid", abs(sc["A1"]["gain_c"] - 62.0) < 1e-6 and abs(sc["A2"]["gain_c"] + 38.0) < 1e-6)
ok("scoring: a row with no known price is left unscored, never zero", sc["U1"]["gain_c"] is None)
E.store_x("delete from chooser_shadow")

# ---- the world for the live path
os.makedirs(os.path.join(E.HERE, "x"), exist_ok=True)
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.6}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, chooser_cuthedge=True, chooser_doubledown=True, auto_sell=True, panel_budget=100.0)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 0.2, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
E.save_json(E.LCS_FILE, {"v": {}})
h = {"label": "Lakers and Knicks", "need": [(("yes", L1), "Lakers"), (("yes", L2), "Knicks")], "pre_of": {L1: 0.6, L2: 0.6}, "ch_of": {L1: 0.77, L2: 0.78},
     "legs_left": [(0.77, True, 0), (0.78, True, 0)], "cost": 10.0, "p": 0.6, "pays": 20.0, "won_some": False, "left": 2}
BOOK = {"bid": 0.60, "ask": 0.62}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
E.ROLE_BACKUP = False
E.MINE["all_games"] = {"g1": [{"ticker": L1, "p": 0.62}], "g2": [{"ticker": L2, "p": 0.63}]}
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.MINE["hold"] = {T: dict(h)}
E.manual_selling = lambda t: False
E.trading_paused = lambda: False
E.restriction_holding = lambda *a, **k: False
E.hold_refusal = lambda *a, **k: (False, "")
E.can_trade = lambda: True
E.hands_off = lambda t: False
E.rfq_unsure = lambda *a, **k: False
E.hedge_unsure = lambda t: False
E.resting_sells = lambda: set()
E.fs_frozen = lambda hold=None: (set(), set())
E.fresh_offer = lambda t: None
E.sold_today = lambda: 0
E.auto_cap_reached = lambda: False
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.combo_contradiction = lambda legs: None
E.combo_cutoff = lambda code, n, legs: 0.5
ACCT = {"rows": [{"ticker": T, "status": "pending", "pays": 20.0}]}
E.fetch_account = lambda **k: (list(ACCT["rows"]), 300.0, None)
FAIR = {"v": (0.77, 0.78), "why": None, "nolive": False, "badpays": False}


def fake_live_fair(legs, now=None):
    if FAIR["why"]:
        return None, FAIR["why"]
    return [dict(l, fair=f, p=0.5, bid=0.49, live=not FAIR["nolive"], live_how="x") for l, f in zip(legs, FAIR["v"])], None


E.combo_live_fair = fake_live_fair
E._held_all = lambda *a, **k: {}
day = E._panel_day(NOW)
GATE_OK = {"at": NOW, "ran": NOW, "by": {}, "act": {"CUT": {}, "HEDGE": {}, "DOUBLE_DOWN": {"nba": {"verdict": "QUALIFIES", "n": 40, "need": 30, "hold_n": 9}}}}
GATE_NO = {"at": NOW, "ran": NOW, "by": {}, "act": {"CUT": {}, "HEDGE": {}, "DOUBLE_DOWN": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 30, "hold_n": 1}}}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


SENT, QUOTES, ACCEPTS, CLOCK = [], [], [], {"q": 40.0}     # the fake Kalshi: price in cents per contract


def fake_get_offer(i, amount=None, check_cap=True):
    stake = float(amount)
    pays = round(stake / (CLOCK["q"] / 100.0), 2)
    if FAIR["badpays"]:
        pays = "unreadable"
    QUOTES.append(stake)
    SENT.append(("quote", stake))
    E.CTX["offers"][1] = {"rfq": "R1", "quote": "Q1", "pays": pays, "market": QUOTE_MARKET["m"], "price": CLOCK["q"] / 100.0, "stake": stake, "p": 0.6,
                          "legs": [l["ticker"] for l in E.CTX["combos"][0]["legs"]]}
    return {"ok": True, "pays": pays, "pct": 1.02, "offer": E.CTX["offers"][1]}


QUOTE_MARKET = {"m": T}
ACC_RES = {"v": {"ok": True}}


def fake_accept_offer(i, skip_cap=False, **k):
    SENT.append(("order", E.CTX["offers"][1]["stake"]))
    ACCEPTS.append(E.CTX["offers"][1]["stake"])
    return dict(ACC_RES["v"])


E.get_offer = fake_get_offer
E.accept_offer = fake_accept_offer
E.kalshi_send = lambda m, p, b=None, params=None: (SENT.append((m, p)), {})[1]


def src_item(state="bought", **kw):
    it = {"id": "src1", "kind": "combo", "code": "nba", "state": state, "market": T, "stake": 10.0, "at": int(NOW - 7200), "fair_mult": 1.6,
          "legs": [{"ticker": L1, "event": "KXNBAGAME-26NOV19LALBOS", "pick": "Lakers", "p": 0.55, "fair": 0.6, "game": "g1"},
                   {"ticker": L2, "event": "KXNBAGAME-26NOV19NYKMIA", "pick": "Knicks", "p": 0.55, "fair": 0.6, "game": "g2"}]}
    it.update(kw)
    return it


def world(item=None, ledger=True, hedged=False, picks_gate=GATE_OK, fa_on=True):
    """Reset everything: panel and Full auto's book hold one bought combo, the marker is empty, nothing has been sent."""
    for t_ in ("panel",):
        E.store_x(f"drop table if exists {t_}", ())
    E.STORE["panel_ok"] = False
    E._panel_table()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.TRADING_PAUSED = None
    E.fa_set(fa_on, limits={"cap": 50, "max_open": 10, "day_loss": 100}, override=True)
    it = item if item is not None else src_item()
    if it:
        E.panel_tx(day, "real", lambda cur, s: ({"at": NOW, "items": [it], "budget": 100.0}, "approved"))
        if ledger:
            E._fa_update(lambda x: x["bets"].update({f"{day}|{it['id']}": float(it["stake"])}))
    for p in (E.DOUBLED, E.HEDGES):
        try:
            os.remove(p)
        except OSError:
            pass
    E._DOUBLED_MEM.clear(); E._HEDGE_UNSURE_MEM.clear()
    if hedged:
        E.save_json(E.HEDGES, {T: {"n": 5.0}})
    SENT.clear(); QUOTES.clear(); ACCEPTS.clear()
    if os.path.exists(E.SELL_LOG):
        os.remove(E.SELL_LOG)
    E.CH_BUF["rows"].clear(); E.CH_BUF["seen"].clear()
    CLOCK["q"] = 40.0; QUOTE_MARKET["m"] = T; ACC_RES["v"] = {"ok": True}; FAIR.update(why=None, v=(0.77, 0.78), nolive=False, badpays=False)
    ACCT["rows"] = [{"ticker": T, "status": "pending", "pays": 20.0}]
    SC["sc"] = live; BOOK.clear(); BOOK.update(bid=0.60, ask=0.62)
    E.MINE["hold"] = {T: dict(h)}
    E.CFG.update(chooser_doubledown=True, chooser_shadow=True, auto_sell=True)
    E.MINE["all_games"] = {"g1": [{"ticker": L1, "p": 0.62}], "g2": [{"ticker": L2, "p": 0.63}]}
    E.save_json(SF, {})
    gate(picks_gate)
    E.refusal_take(); E.unread_take()


def attempt():
    out = []
    pick = E.chooser_dd_pick(T, E.MINE["hold"][T], NOW)
    r = E.chooser_dd_act(T, E.MINE["hold"][T], pick or {"league": "nba", "gain_c": 9.0}, out) if True else None
    return pick, r, out


def orders():
    return [s for s in SENT if s[0] in ("order",)]


def log_text():
    return open(E.SELL_LOG, encoding="utf-8").read() if os.path.exists(E.SELL_LOG) else ""


# ---- 4. the shadow rows (record-only, behind the evidence switch alone)
world()
E.CFG["chooser_doubledown"] = False
ok("shadow: the estimated ask is the open picks' board prices multiplied plus a pad", abs(E._chooser_dd_ask(h) - (100 * 0.62 * 0.63 * 1.0 + 100 * E.single_fee(0.62 * 0.63) + 1.0)) < 1e-6)
ok("shadow: an unknown board price means no estimate", E._chooser_dd_ask(dict(h, need=[(("yes", "KXNBAGAME-26NOV19ZZZYYY-ZZZ"), "x")])) is None)
n_ = E.chooser_dd_shadow(T, h, NOW)
rows = [r for r in E.CH_BUF["rows"] if r.get("would_do") == "DOUBLE_DOWN"]
ok("shadow: with the double-down switch OFF a would-have row is still recorded (it is how the evidence builds)", n_ == 1 and len(rows) == 1)
ok("shadow: the row says it was an estimate of the ask, a hold by the rules, not acted", rows and rows[0]["rules_did"] == "HOLD" and rows[0]["acted"] == 0 and abs(rows[0]["rules_val_c"] - E._chooser_dd_ask(h)) < 1e-6 and rows[0]["ev_dd"] > 0)
ok("shadow: once per gap per combo", E.chooser_dd_shadow(T, h, NOW + 30) == 0)
ok("shadow: a row's reason has no dollar sign", rows and "$" not in rows[0]["reason"])
E.CH_BUF["seen"].clear(); E.CH_BUF["rows"].clear()
E.save_json(E.HEDGES, {T: {"n": 5.0}})
ok("shadow: a hedged combo records nothing", E.chooser_dd_shadow(T, h, NOW) == 0)
E.save_json(E.HEDGES, {})
BOOK_P = E.MINE["all_games"]
E.MINE["all_games"] = {}
ok("shadow: an unknown board price records nothing, never a made-up one", E.chooser_dd_shadow(T, h, NOW) == 0 and not E.CH_BUF["rows"])
E.MINE["all_games"] = {"g1": [{"ticker": L1, "p": 0.99}], "g2": [{"ticker": L2, "p": 0.99}]}
ok("shadow: when buying more would not beat holding nothing is recorded", E.chooser_dd_shadow(T, h, NOW) == 0)
E.MINE["all_games"] = BOOK_P
ok("shadow: bad input never raises", E.chooser_dd_shadow(None, None, NOW) == 0 and E.chooser_dd_shadow(T, {}, NOW) == 0)
E.CH_BUF["seen"].clear(); E.CH_BUF["rows"].clear()
with contextlib.redirect_stdout(io.StringIO()):
    E.chooser_cycle([(T, dict(h))], NOW) if "def chooser_cycle(" in ENG and E.chooser_cycle.__code__.co_argcount >= 2 else None
ok("shadow: chooser_cycle calls it behind record-only rows alone", "n += chooser_dd_shadow(t, h, now)" in func_src("chooser_cycle"))

# ---- 5. the pick (memory only)
world()
pk = E.chooser_dd_pick(T, h, NOW)
ok("pick: switch on, gate passed, full auto on, nothing else: a pick with the league and the gain in cents", pk is not None and pk["league"] == "nba" and pk["gain_c"] > 5)
for nm, setup in (("switch off", lambda: E.CFG.update(chooser_doubledown=False)),
                  ("malformed switch", lambda: E.save_json(SF, {"chooser_doubledown": "false"})),
                  ("record-only rows off", lambda: E.CFG.update(chooser_shadow=False)),
                  ("auto cash-out off", lambda: E.CFG.update(auto_sell=False)),
                  ("gate not passed", lambda: gate(GATE_NO)),
                  ("gate read too old", lambda: gate(dict(GATE_OK, at=NOW - 7 * 3600))),
                  ("another league", lambda: gate({"at": NOW, "ran": NOW, "by": {}, "act": {"DOUBLE_DOWN": {"nfl": {"verdict": "QUALIFIES"}}}})),
                  ("the SELL gate alone", lambda: gate({"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "QUALIFIES"}}, "act": {"CUT": {"nba": {"verdict": "QUALIFIES"}}, "HEDGE": {"nba": {"verdict": "QUALIFIES"}}}})),
                  ("full auto off", lambda: E.fa_set(False)),
                  ("hedged", lambda: E.save_json(E.HEDGES, {T: {"n": 5.0}})),
                  ("a hedge marked for a look", lambda: E.save_json(E.HEDGES, {T: {"check": True}})),
                  ("already doubled", lambda: E.doubled_claim(T)),
                  ("no score", lambda: SC.update(sc=None)),
                  ):
    world(); setup()
    E.fa_state = E.fa_state
    ok("pick: %s gives nothing" % nm, E.chooser_dd_pick(T, h, NOW) is None)
world(); SC["sc"] = dict(live, state="pre")
ok("pick: no pick in play gives nothing", E.chooser_dd_pick(T, dict(h, legs_left=[(0.77, False, 0), (0.78, False, 0)]), NOW) is None)
world(); E.ROLE_BACKUP = True
ok("pick: the backup copy gives nothing", E.chooser_dd_pick(T, h, NOW) is None)
E.ROLE_BACKUP = False
world(); E.MINE["all_games"] = {"g1": [{"ticker": L1, "p": 0.99}], "g2": [{"ticker": L2, "p": 0.99}]}
ok("pick: a price too near what was paid gives nothing", E.chooser_dd_pick(T, h, NOW) is None)
E.MINE["all_games"] = BOOK_P
ok("pick: bad input never raises", E.chooser_dd_pick(T, None, NOW) is None and E.chooser_dd_pick(T, {}, NOW) is None)
world(); E.chooser_dd_pick(T, h, NOW)
ok("pick: reads memory only: no order and no quote", not SENT)

# ---- 6. the marker
world()
ok("marker: a new combo is not doubled", E.doubled_seen(T) is False)
ok("marker: the first claim wins", E.doubled_claim(T) is True and E.doubled_seen(T) is True)
ok("marker: the second claim loses", E.doubled_claim(T) is False)
ok("marker: written to disk with the state 'trying' before anything else", E.load_json(E.DOUBLED, {}).get(T, {}).get("state") == "trying")
E._DOUBLED_MEM.clear()
ok("marker: and read back from the file after a restart", E.doubled_seen(T) is True and E.doubled_claim(T) is False)
E.doubled_set(T, "bought")
ok("marker: the state is updated, the key never removed", E.load_json(E.DOUBLED, {})[T]["state"] == "bought" and E.doubled_seen(T))
world(); open(E.DOUBLED, "w").write("{not json")
ok("marker: an unreadable file means already doubled (fail closed), and no claim", E.doubled_seen(T) is True and E.doubled_claim(T) is False)
open(E.DOUBLED, "w").write("[1, 2]")
ok("marker: a file that is not a dict also fails closed", E.doubled_seen("X") is True and E.doubled_claim("X") is False)
world()
real_save = E.save_json
E.save_json = lambda *a, **k: (_ for _ in ()).throw(OSError("disk full"))
ok("marker: a claim that cannot be written is refused", E.doubled_claim(T) is False)
E.save_json = real_save
ok("marker: ... and the memory copy still blocks a second try in this process", E.doubled_seen(T) is True)

# ---- 7. the live act: the whole path, one order, every guard
world()
pick, res, out = attempt()
ok("act: everything holds: exactly one order goes out", res is True and len(orders()) == 1 and len(QUOTES) == 1)
ok("act: the stake is never above the original stake", ACCEPTS and ACCEPTS[0] <= 10.0 + 1e-9 and ACCEPTS[0] >= E.PANEL_OWN_MIN)
ok("act: the marker says bought", E.load_json(E.DOUBLED, {}).get(T, {}).get("state") == "bought")
items = E.day_items(day)
dd_items = [c for c in items if c.get("origin") == "doubledown"]
ok("act: it is a real#dd panel bet, bought, with its own id", len(dd_items) == 1 and dd_items[0]["state"] == "bought" and dd_items[0]["id"] == f"dd:{T}:{day}" and dd_items[0].get("market") == T)
ok("act: Full auto's own book holds the new stake", f"{day}|dd:{T}:{day}" in (E.fa_state().get("bets") or {}))
lg = log_text()
ok("act: logged as a per-game double down with the price and no dollar text", '"why": "chooser double down"' in lg and '"result": "doubled"' in lg and "$" not in lg and '"paid_c"' in lg)
ok("act: the phone line is plain words with no dollar sign or digits for money", out and all("$" not in o_ and not any(c.isdigit() for c in o_) for o_ in out), out)
ok("act: its evidence row is recorded as acted on the real price paid", any(r.get("would_do") == "DOUBLE_DOWN" and r.get("acted") == 1 and abs(r["rules_val_c"] - (40.0 + 100.0 * E.single_fee(0.40))) < 0.01 and r.get("rule_v") == E.DD["rule_v"] for r in E.CH_BUF["rows"]), E.CH_BUF["rows"])
ok("act: the result strings are not sale results (no sale log, no daily sale count)", "doubled" not in E.SALE_RESULTS and "double check" not in E.SALE_RESULTS and "double failed" not in E.SALE_RESULTS)
E.sold_today = REAL_ST = E.sold_today
pick2, res2, out2 = attempt()
ok("act: asked again: nothing, never more than once per combo", res2 is False and len(orders()) == 1)
E._DOUBLED_MEM.clear()
pick2, res2, out2 = attempt()
ok("act: even after a restart (marker on disk) it is never doubled twice", len(orders()) == 1)

# every guard: no quote and no order at all
GUARDS = [
    ("switch off", lambda: E.CFG.update(chooser_doubledown=False)),
    ("malformed switch", lambda: E.save_json(SF, {"chooser_doubledown": "false"})),
    ("record-only rows off", lambda: E.CFG.update(chooser_shadow=False)),
    ("auto cash-out off", lambda: E.CFG.update(auto_sell=False)),
    ("full auto off", lambda: E.fa_set(False)),
    ("gate not passed", lambda: gate(GATE_NO)),
    ("gate stale", lambda: gate(dict(GATE_OK, at=NOW - 7 * 3600))),
    ("hands off", lambda: setattr(E, "hands_off", lambda t: True)),
    ("paused", lambda: setattr(E, "trading_paused", lambda: True)),
    ("cannot trade", lambda: setattr(E, "can_trade", lambda: False)),
    ("daily cap", lambda: setattr(E, "auto_cap_reached", lambda: True)),
    ("manual selling", lambda: setattr(E, "manual_selling", lambda t: True)),
    ("sell unsure", lambda: setattr(E, "rfq_unsure", lambda ticker=None, kind="buy", legs=None: kind == "sell")),
    ("buy unsure", lambda: setattr(E, "rfq_unsure", lambda ticker=None, kind="buy", legs=None: kind == "buy")),
    ("hedge unsure", lambda: setattr(E, "hedge_unsure", lambda t: True)),
    ("being sold now", lambda: E.MINE["selling"].add(T)),
    ("hedged", lambda: E.save_json(E.HEDGES, {T: {"n": 5.0}})),
    ("kalshi refusing orders", lambda: setattr(E, "restriction_holding", lambda *a, **k: True)),
    ("kalshi refusal on record", lambda: setattr(E, "hold_refusal", lambda *a, **k: (True, "refused"))),
    ("frozen full slate", lambda: setattr(E, "fs_frozen", lambda hold=None: (set(), {T}))),
    ("known full slate", lambda: setattr(E, "fs_frozen", lambda hold=None: ({T}, set()))),
    ("a sell order resting", lambda: setattr(E, "resting_sells", lambda: {T})),
    ("a part of the position only", lambda: ACCT.update(rows=[{"ticker": T, "status": "pending", "pays": 10.0}])),
    ("not in the account", lambda: ACCT.update(rows=[])),
    ("no score", lambda: SC.update(sc=None)),
    ("game not in play", lambda: SC.update(sc=dict(live, state="pre"))),
    ("one-sided book", lambda: BOOK.update(bid=0.0)),
    ("no fresh live price", lambda: FAIR.update(why="jumpy")),
    ("not a full auto bet (no ledger entry)", lambda: E._fa_update(lambda x: x["bets"].clear())),
    ("the source is a full-slate item", lambda: E.panel_tx(day, "real", lambda cur, s: (dict(cur, items=[dict(cur["items"][0], fullslate=True)]), "approved"))),
    ("the source is not a combo", lambda: E.panel_tx(day, "real", lambda cur, s: (dict(cur, items=[dict(cur["items"][0], kind="single")]), "approved"))),
    ("a pick already won (fewer legs open)", lambda: E.MINE["hold"].update({T: dict(h, need=h["need"][:1], left=1)})),
    ("two bought items for the market", lambda: E.panel_tx(day, "real", lambda cur, s: (dict(cur, items=cur["items"] + [dict(cur["items"][0], id="src2")]), "approved"))),
    ("the source is itself a double down", lambda: E.panel_tx(day, "real", lambda cur, s: (dict(cur, items=[dict(cur["items"][0], origin="doubledown")]), "approved"))),
    ("the source picks are not the ones open", lambda: E.panel_tx(day, "real", lambda cur, s: (dict(cur, items=[dict(cur["items"][0], legs=[cur["items"][0]["legs"][0], dict(cur["items"][0]["legs"][1], ticker="KXNBAGAME-26NOV19DENPHX-DEN")])]), "approved"))),
    ("the board price moved up so it no longer beats holding", lambda: E.MINE.update(all_games={"g1": [{"ticker": L1, "p": 0.99}], "g2": [{"ticker": L2, "p": 0.99}]})),
    ("a pick not priced on its live chance", lambda: FAIR.update(nolive=True)),
    ("a fresh chance of one", lambda: FAIR.update(v=(1.0, 1.0))),
    ("a share limit refuses", lambda: setattr(E, "FaShareGuard", type("G", (), {"__init__": lambda self, *a, **k: None, "why": lambda self, item, s: "game"}))),
    ("the share guard cannot be read", lambda: setattr(E, "FaShareGuard", type("G", (), {"__init__": lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError("x"))}))),
    ("the quote cannot be read", lambda: FAIR.update(badpays=True)),
    ("the quote is for a different market", lambda: QUOTE_MARKET.update(m="KXMVE-OTHER")),
]
for nm, setup in GUARDS:
    saved = {k: getattr(E, k) for k in ("hands_off", "trading_paused", "can_trade", "auto_cap_reached", "manual_selling", "rfq_unsure", "hedge_unsure",
                                         "restriction_holding", "hold_refusal", "fs_frozen", "resting_sells", "rfq_unsure", "FaShareGuard")}
    world(); setup()
    pick, res, out = attempt()
    quiet = nm in ("quote for a different market",)
    if nm in ("the quote is for a different market", "the quote cannot be read"):
        ok("guard: %s: the quote is refused and nothing is bought" % nm, not orders() and E.load_json(E.DOUBLED, {}).get(T, {}).get("state") in ("refused", "trying"))
    else:
        ok("guard: %s: no quote and no order" % nm, not orders() and not QUOTES and not SENT, SENT)
    for k, v in saved.items():
        setattr(E, k, v)
    E.MINE["selling"].discard(T)

# the score guard on its own: even when the decision and the inputs would say yes, a game not in play on a fresh score stops the act (D37)
world(); SC["sc"] = dict(live, state="pre")
R_DEC, R_INP = E.chooser_dd_decide, E._chooser_inputs
E.chooser_dd_decide = lambda c, ctx=None: {"action": "DOUBLE_DOWN", "ev": {"HOLD": 0.0, "DOUBLE_DOWN": 50.0}, "reason": "x", "inputs": {}}
E._chooser_inputs = lambda t_, h_, now_: dict(R_INP(t_, h_, now_), live=True)
pick, res, out = attempt()
E.chooser_dd_decide, E._chooser_inputs = R_DEC, R_INP
ok("guard: a game not in play stops the act on its own, whatever the decision says", not orders() and not QUOTES, SENT)
world()

# the quote gate
world(); CLOCK["q"] = 47.0                  # the real price is now close to what was paid: buying more no longer beats holding
pick, res, out = attempt()
ok("quote gate: a real price that no longer beats holding by the margin buys nothing and the quote is dropped", not orders() and len(QUOTES) == 1 and ("DELETE", "/communications/rfqs/R1") in SENT)
ok("quote gate: ... and it still counts as the one try (the marker stays, no retry)", E.doubled_seen(T) is True and E.load_json(E.DOUBLED, {}).get(T, {}).get("state") == "refused")
ok("quote gate: a refusal leaves a plain 'double failed' line with no dollars", '"result": "double failed"' in log_text() and "$" not in log_text())
pick, res, out = attempt()
ok("quote gate: asked again: nothing at all", len(QUOTES) == 1 and not orders())
# the quote is priced BEFORE Kalshi's fee: the gate adds it. Find the dearest quote that still buys, and one that clears the margin only without the fee.
best = None
for q10 in range(400, 480, 2):
    world(); CLOCK["q"] = q10 / 10.0
    attempt()
    if orders():
        best = q10 / 10.0
ok("quote gate: some quotes buy (the sweep found a boundary)", best is not None and best < 47.0, best)
world(); CLOCK["q"] = best
attempt()
ok("quote gate: the price kept for the evidence row is the all-in price (quote + Kalshi's fee)", any(r.get("acted") == 1 and abs(r["rules_val_c"] - (best + 100.0 * E.single_fee(best / 100.0, round(float(QUOTES[-1]) / (best / 100.0), 2)))) < 0.01 for r in E.CH_BUF["rows"]), E.CH_BUF["rows"][-1:])
inp_ = dict(E._chooser_inputs(T, E.MINE["hold"][T], NOW), q=0.77 * 0.78)
edge_only = [q10 / 10.0 for q10 in range(int(best * 10) + 1, 480)
             if E.chooser_dd_decide(dict(inp_, ask_c=q10 / 10.0), {"edge_c": E.CHOOSER["edge_c"]})["action"] == "DOUBLE_DOWN"
             and E.chooser_dd_decide(dict(inp_, ask_c=q10 / 10.0 + 100.0 * E.single_fee(q10 / 1000.0)), {"edge_c": E.CHOOSER["edge_c"]})["action"] != "DOUBLE_DOWN"]
ok("quote gate: there are quotes that clear the margin only WITHOUT the fee", bool(edge_only), best)
world(); CLOCK["q"] = edge_only[0]
attempt()
ok("quote gate: a quote that clears the margin only without the fee buys nothing", not orders() and E.load_json(E.DOUBLED, {}).get(T, {}).get("state") == "refused", edge_only[:2])
world(); CLOCK["q"] = 95.0
attempt()
ok("quote gate: a price over what holding is worth buys nothing", not orders())
world(); FAIR["v"] = (0.3, 0.3)
attempt()
ok("quote gate: a fresh chance far lower than expected buys nothing", not orders())

# an outcome that is not known
world(); ACC_RES["v"] = {"check": True, "error": "unknown outcome"}
pick, res, out = attempt()
ok("unknown outcome: one order was tried, marked check, never retried", len(orders()) == 1 and E.load_json(E.DOUBLED, {}).get(T, {}).get("state") == "check")
ok("unknown outcome: logged 'double check', and the phone line says to look in Kalshi with no dollars", '"result": "double check"' in log_text() and out and "$" not in out[0] and "Kalshi" in out[0])
ok("unknown outcome: the panel item is marked check", any(c.get("state") == "check" and c.get("origin") == "doubledown" for c in E.day_items(day)))
pick, res, out = attempt()
ok("unknown outcome: never tried again", len(orders()) == 1)
world(); ACC_RES["v"] = {"error": "Kalshi said no"}
attempt()
ok("a refused order: no retry and the marker stays", len(orders()) == 1 and E.doubled_seen(T) and "double failed" in log_text())
attempt()
ok("a refused order: asked again, nothing", len(orders()) == 1)
world()
E.get_offer = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Kalshi down"))
pick, res, out = attempt()
E.get_offer = fake_get_offer
ok("a quote that cannot be had: nothing bought, and still the one try", not orders() and E.doubled_seen(T))

# the marker is written BEFORE the order
world()
SEEN = {}
real_acc = E.accept_offer
def peek(i, skip_cap=False, **k):
    SEEN["state"] = E.load_json(E.DOUBLED, {}).get(T, {}).get("state")
    SEEN["claimed"] = any(c.get("id") == f"dd:{T}:{day}" and c.get("state") == "buying" for c in E.day_items(day))
    SEEN["ledger"] = f"{day}|dd:{T}:{day}" in (E.fa_state().get("bets") or {})
    return real_acc(i, skip_cap=skip_cap)
E.accept_offer = peek
attempt()
E.accept_offer = real_acc
ok("order of events: the marker, the panel claim and Full auto's book are all written BEFORE the order goes out", SEEN == {"state": "trying", "claimed": True, "ledger": True}, SEEN)

# it counts toward Full auto's limits
E.fa_set(True, limits={"cap": 50, "max_open": 10, "day_loss": 100}, override=True)
world(); E.fa_set(True, limits={"cap": 50, "max_open": 1, "day_loss": 100}, override=True)
attempt()
ok("limits: with Full auto's open-bet count full, no double down", not orders() and not QUOTES)
world(); E.fa_set(True, limits={"cap": 10, "max_open": 10, "day_loss": 100}, override=True)
attempt()
ok("limits: with the daily cap already used by the first bet, no double down", not orders() and not QUOTES)
world(); E.CFG["panel_budget"] = 10.0
attempt()
E.CFG["panel_budget"] = 100.0
ok("limits: with the panel budget already spent, no double down", not orders() and not QUOTES)
world(); E.fa_set(True, limits={"cap": 12, "max_open": 10, "day_loss": 100}, override=True)
attempt()
ok("limits: a smaller room than the original stake buys a smaller stake, never more than the room", (not ACCEPTS) or (ACCEPTS[0] <= 2.0 + 0.01))
E.CFG["panel_budget"] = 100.0
world(); E.fa_set(True, limits={"cap": 500, "max_open": 10, "day_loss": 1000}, override=True)
attempt()
ok("limits: a huge room still buys at most the original stake", ACCEPTS and max(ACCEPTS) <= 10.0 + 1e-9, ACCEPTS)

# ---- 8. the wiring: the sell chain, switch OFF means nothing, and the earlier picks are unchanged
SRC = func_src("auto_sell_now")
ok("wiring: the sell chain asks for a double down only when no hedge was picked", "dd = chooser_dd_pick(t, h)" in SRC and "chooser_dd_act(t, h, dd, out)" in SRC)
ok("wiring: the quote gate for a double down sits in the panel buy", "chooser_dd_quote_gate(c, q) if c.get(\"doubledown\")" in func_src("_buy_panel_bet"))
ok("wiring: the shared automatic-sale cap does NOT count double-down results; the double down has its own small cap", '"doubled"' not in func_src("sold_today") and '"double check"' not in func_src("sold_today")
   and '"result": "doubled"' in func_src("dd_today") and "dd_today() >= DD[\"day_cap\"]" in func_src("chooser_dd_act"))
ok("wiring: a hedged, frozen, backup-copy or pending-sell combo is also skipped inside the act", all(x in func_src("chooser_dd_act") for x in ("_chooser_hedged(t)", "_chooser_gate_skip()", "resting_sells()", "ROLE_BACKUP")))

# the whole chain, switch OFF vs a passing gate and a double-down winner: no extra order, and the same result as with the gate failing
REAL_ACCEPT = E.accept_cash
CALLS = []
E.accept_cash = lambda t, floor=None: (CALLS.append(("accept", t, floor)), "ok sold")[1]
E.smart_sell_singles = lambda: []
plan = {"acts": {}}
real_tt = time.time


def chain(tag, setup=None, passes=1):
    world()
    if setup:
        setup()
    CALLS.clear()
    for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told", "ch_line", "ch_pick"):
        E.MINE[k_] = {}
    E.COMBO_WAIT.clear()
    E.MINE["cash"] = {T: {"offer": 0.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": NOW}}
    outs = []
    with contextlib.redirect_stdout(io.StringIO()):
        for _ in range(passes):
            outs.append(E.auto_sell_now(plan))
    return [s for s in SENT if s[0] == "order"], CALLS[:], outs


o_on, c_on, outs_on = chain("on")
ok("chain: switch ON with everything passing: one double-down order", len(o_on) == 1)
o_off, c_off, outs_off = chain("off", lambda: E.CFG.update(chooser_doubledown=False))
ok("chain: switch OFF with a passing gate and a winning double down: ZERO orders", o_off == [])
o_no, c_no, outs_no = chain("gate no", lambda: gate(GATE_NO))
ok("chain: with the switch off the outcome is identical to the gate failing (no sales either)", c_off == c_no and json.dumps(outs_off, default=str) == json.dumps(outs_no, default=str))
o_tw, _, _ = chain("twice", passes=2)
ok("chain: two passes in a row: still exactly one double down", len(o_tw) == 1)
# D87: the asked stamp: a second pass inside the throttle never even asks the act again
ACT_CALLS = []
ACCT_ROWS0 = list(ACCT["rows"])
REAL_ACT = E.chooser_dd_act
E.chooser_dd_act = lambda *a_, **k_: (ACT_CALLS.append(1), REAL_ACT(*a_, **k_))[1]
chain("stamp", lambda: ACCT.update(rows=[]), passes=2)
ACCT.update(rows=ACCT_ROWS0)
E.chooser_dd_act = REAL_ACT
ok("chain: the asked stamp keeps a second pass inside the throttle from asking the double down again", len(ACT_CALLS) == 1, ACT_CALLS)

# the new pieces of the review fixes
BR = E.BUY_RATIO
def br_set(vals, n=2):
    E.save_json(BR, {str(n): vals})
br_set([])
ok("buy ratio: the default markup is a real markup over the board product", E.DD["ratio_default"] >= 1.05)
ok("buy ratio: with no quotes learned the conservative default markup is used and it is not learned", E.dd_buy_ratio(2) == (E.DD["ratio_default"], False))
br_set([0.8] * (E.DD["ratio_min_n"] - 1))
ok("buy ratio: one quote short of the minimum is still the default", E.dd_buy_ratio(2) == (E.DD["ratio_default"], False))
br_set([0.5] * 4 + [0.8] * 4)
ok("buy ratio: an even count takes the CHEAPER payout (the dearer price multiple), the conservative middle", E.dd_buy_ratio(2) == (2.0, True), E.dd_buy_ratio(2))
br_set([0.8] * E.DD["ratio_min_n"])
ok("buy ratio: at the minimum the median of the real quotes is used, as a price multiple (the inverse of payout over board payout)", E.dd_buy_ratio(2) == (1.25, True), E.dd_buy_ratio(2))
br_set([0.5, 0.6, 0.7, 0.8, 0.9, 0.2, 0.2, 0.2, 0.2])
ok("buy ratio: it is the median, not the mean or the extremes", E.dd_buy_ratio(2) == (2.0, True), E.dd_buy_ratio(2))
br_set([1.3] * 10)
ok("buy ratio: quotes cheaper than the board are floored at a multiple of 1.0", E.dd_buy_ratio(2) == (1.0, True))
br_set(["x", None, -1, 0, -2] + [0.8] * 6)
ok("buy ratio: junk entries are ignored (and three real quotes are too few)", E.dd_buy_ratio(2) == (E.DD["ratio_default"], False))
br_set([0.8] * 10, n=3)
ok("buy ratio: it is kept per number of picks, and never pooled", E.dd_buy_ratio(2) == (E.DD["ratio_default"], False) and E.dd_buy_ratio(3) == (1.25, True) and E.dd_buy_ratio(30) == (E.DD["ratio_default"], False))
open(BR, "w").write("not json")
ok("buy ratio: an unreadable file is the default, never an error", E.dd_buy_ratio(2) == (E.DD["ratio_default"], False))
os.remove(BR)
ok("buy ratio: the old method's file is never read", "combo_buyratio" not in ENG and "dd_note_buy_ratio" not in ENG and "BUYRATIO_FILE" not in ENG)
GO_ = func_src("get_offer")
ok("buy ratio: get_offer learns from EVERY readable quote, before the cut-off or fair price is looked at", "note_buy_ratio(len(c[\"legs\"]), pays / (c[\"kalshi\"] * scale))" in GO_
   and GO_.index("note_buy_ratio(") < GO_.index("ok = fair_pay is not None and pays >= minimum") and GO_.index("note_buy_ratio(") < GO_.index('why = "under"') and '    if c.get("kalshi"):\n        note_buy_ratio(' in GO_)
ok("buy ratio: nothing the panel buy does after the quote can stop it being learned", "note_buy_ratio" not in func_src("_buy_panel_bet") and "note_buy_ratio" not in func_src("chooser_dd_act"))
# a quote Kalshi priced far over the board (refused at the cut-off) still moves the learned ratio: the real function, fed a refused-sized quote
E.save_json(BR, {})
for _ in range(E.DD["ratio_min_n"]):
    E.note_buy_ratio(2, 0.70)                                   # what get_offer stores for a quote whose payout is 70 percent of the board's: far under any cut-off
ok("buy ratio: quotes that would be refused at the cut-off are what the ratio is made of", E.dd_buy_ratio(2)[1] and E.dd_buy_ratio(2)[0] > 1.4, E.dd_buy_ratio(2))
# the same base on both sides: learned from payout over (stake / product of the legs' board prices), applied to the product of the board prices
stake_, prods_ = 10.0, 0.62 * 0.63
E.save_json(BR, {})
for _ in range(E.DD["ratio_min_n"]):
    pays_q = stake_ / (prods_ * 1.3)                            # Kalshi's quote: 1.3 times the board product
    E.note_buy_ratio(2, pays_q / (stake_ / prods_))             # exactly what get_offer computes
world()
ok("ask: learning and applying share a base: a quote 1.3 times the board product gives an ask of the board product x 1.3 + the fee + the pad",
   abs(E._chooser_dd_ask(h) - (100 * prods_ * 1.3 + 100 * E.single_fee(prods_ * 1.3) + E.DD["pad_c"])) < 0.05, E._chooser_dd_ask(h))
br_set([], 2)
pr_ = prods_
base_ = min(0.99, pr_ * E.DD["ratio_default"])
ok("ask: unlearned = board product x default markup + fee + pad", abs(E._chooser_dd_ask(h) - (100 * base_ + 100 * E.single_fee(base_) + E.DD["pad_c"])) < 1e-6, E._chooser_dd_ask(h))
E.save_json(BR, {str(k): [1.0] * 10 for k in range(1, 9)})

# a combo already doubled is not even recorded as a would-have row
E.CFG["chooser_doubledown"] = False
E.CH_BUF["seen"].clear(); E.CH_BUF["rows"].clear()
E.doubled_claim(T)
ok("shadow: a combo that was already doubled records nothing", E.chooser_dd_shadow(T, h, NOW) == 0 and not E.CH_BUF["rows"])
E._DOUBLED_MEM.clear()
try:
    os.remove(E.DOUBLED)
except OSError:
    pass
E.CH_BUF["seen"].clear(); E.CH_BUF["rows"].clear()
ok("shadow: the rows carry the rule version", E.chooser_dd_shadow(T, h, NOW) == 1 and all(r.get("rule_v") == E.DD["rule_v"] for r in E.CH_BUF["rows"] if r.get("would_do") == "DOUBLE_DOWN"), E.CH_BUF["rows"])
_ri = E._chooser_inputs
E._chooser_inputs = lambda t_, h_, now_: dict(_ri(t_, h_, now_), live=False)
E.CH_BUF["seen"].clear(); E.CH_BUF["rows"].clear()
ok("shadow: a game not in play records nothing (the act only runs in play)", E.chooser_dd_shadow(T, h, NOW) == 0 and not E.CH_BUF["rows"])
E._chooser_inputs = _ri
ok("shadow: the rule version moved to 3 (rows recorded before the in-play rule are never evidence)", E.DD["rule_v"] >= 3)
ok("gate rows: a double-down row not from a game in play never counts", E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=i % 4, live=0) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] != "QUALIFIES"
   and E.chooser_gate_rows([mk(i, 10.0 + (1 if i % 2 else -1), day=i % 4) for i in range(40)], group="nba", action="DOUBLE_DOWN", min_days=3, **STRICT)["verdict"] == "QUALIFIES")
ok("gate rows: the refresh reads the in-play column", "rule_v, live from chooser_shadow" in ENG)
E.CFG["chooser_doubledown"] = True

# the double down's own small daily cap (the shared sale cap is not touched)
E.sold_today = REAL_ST
for lines_, want in (([], 0), ([json.dumps({"result": "doubled", "when": E.dt.date.today().isoformat()})], 1),
                     ([json.dumps({"result": "doubled", "when": "2001-01-01"})], 0), ([json.dumps({"result": "sold", "when": E.dt.date.today().isoformat()})], 0)):
    open(E.SELL_LOG, "w").write("\n".join(lines_) + ("\n" if lines_ else ""))
    ok("cap: dd_today counts only today's double-down lines (%r)" % lines_[:1], E.dd_today() == want, E.dd_today())
world()
open(E.SELL_LOG, "w").write("".join(json.dumps({"result": "double check", "when": E.dt.date.today().isoformat()}) + "\n" for _ in range(E.DD["day_cap"])))
pick, res, out = attempt()
ok("cap: with the double down's own daily cap used, no double down and no quote", not orders() and not QUOTES and res is False)
world()
open(E.SELL_LOG, "w").write("".join(json.dumps({"result": "sold", "when": E.dt.date.today().isoformat()}) + "\n" for _ in range(3)))
pick, res, out = attempt()
ok("cap: sales used up elsewhere (below the shared cap) do not stop a double down", len(orders()) == 1, res)

# D22 and D17: these two guards sit BEFORE the account is read (Full auto's own check would also catch them, much later)
FETCHES = []
REAL_FA = E.fetch_account
E.fetch_account = lambda **k: (FETCHES.append(1), REAL_FA(**k))[1]
world()
REAL_CT = E.can_trade
E.can_trade = lambda: False
attempt()
E.can_trade = REAL_CT
ok("guard: when trading is not allowed the act stops before the account is even read (D22)", not FETCHES and not orders(), FETCHES)
world()
E.doubled_claim(T)
FETCHES.clear()
attempt()
ok("guard: an existing marker stops the act before the account is even read, not only at the claim (D17)", not FETCHES and not orders(), FETCHES)
E.fetch_account = REAL_FA

# the panel claim: a double down already on the book is never put on a second time
world()
pick, res, out = attempt()
ok("claim: the first try buys", len(orders()) == 1)
world()
E.panel_tx(day, "real#dd", lambda cur, s: ({"at": NOW, "items": [{"id": f"dd:{T}:{day}", "state": "buying", "kind": "combo"}], "budget": 100.0}, "approved"))
E._DOUBLED_MEM.clear()
pick, res, out = attempt()
ok("claim: an item with this id already on the book stops it with no order", not orders() and res is False, (res, orders()))


ok("chain: no sale goes out on top of a double down in the same pass", c_on == [] and len(o_on) == 1, c_on)
HC = []
real_hp, real_ha = E.chooser_hedge_pick, E.chooser_hedge_act
E.chooser_hedge_pick = lambda t, h: {"league": "nba", "gain_c": 9.0}
E.chooser_hedge_act = lambda t, h, hp, out: HC.append(t)
o_hd, c_hd, _ = chain("hedge picked")
E.chooser_hedge_pick, E.chooser_hedge_act = real_hp, real_ha
ok("chain: when a hedge is picked the hedge goes first and no double down is asked for", HC == [T] and o_hd == [], (HC, o_hd))

# post-176 follow-up: the double-down pass runs AFTER the sale loop, so a slow double down can never use up the pass budget before a protective sale.
# T2 is a second held combo with a plan sale ready (a won pick and a fresh offer above the bar); T is the one the double down would act on. The act is
# wrapped so that it jumps the engine's clock past the pass budget (as a slow fresh-price read plus an order would).
T2 = "KXMVE-DD2"
SKEW = {"s": 0.0}


class _SkewTime:
    def __getattr__(self, k):
        return getattr(time, k)

    def time(self):
        return time.time() + SKEW["s"]


def sale_then_dd(tag, dd_first_budget=True):
    SKEW["s"] = 0.0
    world()
    E.MINE["hold"][T2] = dict(h, won_some=True, left=1, p=0.9, label="Second combo")
    ACCT["rows"] = ACCT["rows"] + [{"ticker": T2, "status": "pending", "pays": 20.0}]
    E.fresh_offer = lambda t: {"offer": 19.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": time.time()} if t == T2 else None
    E.wait_threshold = lambda t: 1.0
    ORDER = []
    real_act, real_acc, real_tt_ = E.chooser_dd_act, E.accept_cash, E.time
    def slow_act(t, h_, pick, out):
        ORDER.append("dd")
        SKEW["s"] += E.AUTO_CASH_BUDGET + 5          # the double down took longer than the whole pass budget
        return real_act(t, h_, pick, out)
    def acc(t, floor=None):
        ORDER.append("sale:" + t)
        return "\u2705 sold"
    E.chooser_dd_act, E.accept_cash, E.time = slow_act, acc, _SkewTime()
    try:
        for k_ in ("peak", "tp_asked", "sl_streak", "cut_told", "sl_ready", "combo_fail_told", "ch_line", "ch_pick"):
            E.MINE[k_] = {}
        E.COMBO_WAIT.clear()
        E.MINE["cash"] = {T2: {"offer": 19.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": time.time()}}
        with contextlib.redirect_stdout(io.StringIO()):
            E.auto_sell_now({"acts": {T2: 1.0}})
    finally:
        E.chooser_dd_act, E.accept_cash, E.time = real_act, real_acc, real_tt_
        E.fresh_offer = lambda t: None
        SKEW["s"] = 0.0
    return ORDER


ORD = sale_then_dd("sale and dd")
ok("order: the protective sale is processed, and the double down is tried only after it", ORD[:1] == ["sale:" + T2] and ORD[1:] == ["dd"], ORD)
ok("order: the double-down pass is a separate step after the sale loop in the source", SRC.index("dd_later.append(t)") < SRC.index("for t, f, why in cands:") < SRC.index("for t in dd_later:"))
SKEW["s"] = 0.0

# ---- 9. no dollar text anywhere in what DD sends to the phone or the log, and the view
ok("view: switch on, learning: counts only", (lambda v: v["on"] and "$" not in v["text"] and "learning" in v["text"] or "buying more" in v["text"])(E.chooser_dd_view()))
world(); E.CH_LIVE.update(act={"CUT": {}, "HEDGE": {}, "DOUBLE_DOWN": {"nba": {"verdict": "QUALIFIES", "n": 40, "need": 30}}})
E.chooser_live_refresh = lambda *a, **k: 0
ok("view: a live league is named", "NBA" in E.chooser_dd_view()["text"] and "$" not in E.chooser_dd_view()["text"])
E.CFG["chooser_doubledown"] = False
ok("view: off says off", E.chooser_dd_view()["on"] is False)
ACT_SRC = func_src("chooser_dd_act") + func_src("chooser_dd_quote_gate") + func_src("chooser_dd_view") + func_src("chooser_dd_decide")
ok("source: no dollar sign or money() in the double-down log, phone or view text", "money(" not in ACT_SRC and '"$' not in ACT_SRC and "'$" not in ACT_SRC and "{s:" not in ACT_SRC)
