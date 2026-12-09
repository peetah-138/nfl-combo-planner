# CHECK: group=engine
# Chooser gate hardening (release 175 review items): the CUT gate leaves out rows where the rules' own loss cut already acts, a CUT never
# takes an offer under what the model says the combo is worth (pick and recheck), full-slate and frozen tickets never reach any gate,
# SELL, CUT and HEDGE evidence must span 3+ different local dates, the money switches read a malformed value as OFF, and the full-slate
# failure log keeps no raw exception text. No dollar amounts.
import os, json, time, tempfile, importlib.util
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"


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


SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": NOW, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(NOW - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5, loss_cut_default=False,
             chooser_shadow=True, chooser_live=True, auto_sell=True)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.5},
     "legs_left": [(0.5, True, 0)], "cost": 10, "p": 0.5, "pays": 20, "won_some": False, "left": 1}
BOOK = {"bid": 0.45, "ask": 0.48}
E.book_depth = lambda tk, max_age=60: dict(BOOK) if BOOK else None
E.fresh_live_score = lambda tk, side, x=None, **k: (SC["sc"], "")
FA = {"on": True}
E.fa_state = lambda: {"on": FA["on"]}
E.ROLE_BACKUP = False
GATE_OK = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "QUALIFIES", "n": 30, "need": 20, "hold_n": 9}}}
GATE_NO = {"at": NOW, "ran": NOW, "by": {"nba": {"verdict": "COLLECTING", "n": 4, "need": 20, "hold_n": 1}}}


def gate(g):
    E.CH_LIVE.clear(); E.CH_LIVE.update(json.loads(json.dumps(g)))


def offer_for(x, t0):
    return {"offer": x, "frac": 1.0, "rfq": "x", "contracts": 20, "at": t0}


def mkgate(cut="QUALIFIES", hedge="QUALIFIES", sell="QUALIFIES", at=None, lg="nba"):
    a = NOW if at is None else at
    d = lambda v, n=40, need=20: {lg: {"verdict": v, "n": n, "need": need, "hold_n": 9}}
    return {"at": a, "ran": a, "by": d(sell), "act": {"CUT": d(cut), "HEDGE": d(hedge, 40, 30)}}


GATE_ALL = mkgate()
hl_armed = dict(h, p=0.2, legs_left=[(0.2, True, 0)])      # low enough that the existing learned loss cut is armed on it
hl = dict(h, p=0.3, legs_left=[(0.3, True, 0)])               # a combo that is losing: low chance, so holding is worth little
HGD = {"ticker": "HT", "n": 20, "locked": 14.0, "cost": 2.0, "done": 0}
HG = {"hg": dict(HGD), "ok": True, "guard": (True, "")}
HCAP = {"v": 5.0}
FAC = {"on": True, "brake": None, "room": 50.0, "free": 50.0, "slots": 2}
HEDGES_F = os.path.join(E.HERE, "hedges.json")
E.HEDGES = HEDGES_F
E.hedge_for = lambda t, price=None: dict(HG["hg"]) if HG["hg"] else None
E.hedge_beats = lambda *a, **k: True
E.hedge_cap_now = lambda: HCAP["v"]
E.hedge_guard = lambda t, h_, hg0, now=None: HG["guard"]
E.hedge_fresh = lambda t, h_, whole: (dict(HG.get("fresh") or HG["hg"]), "") if HG["ok"] and HG["hg"] else (None, "no fresh price for the hedge")
E.fa_check = lambda st=None, paused=False, **k: dict(FAC)
E.manual_selling = lambda t: False
E.trading_paused = lambda: False
E.restriction_holding = lambda *a, **k: False
E.hold_refusal = lambda *a, **k: (False, "")
E.can_trade = lambda: True
E.hands_off = lambda t: False
E.MINE["busy"] = False; E.MINE.setdefault("selling", set())
E.save_json(E.LCS_FILE, {"v": {}})
OFF = {"o": offer_for(8.0, NOW)}
E.fresh_offer = lambda t: OFF["o"]
SC["sc"] = live
CALLS = []


def reset_hedges():
    E.save_json(HEDGES_F, {})
    E._HEDGE_UNSURE_MEM.clear(); E._HEDGE_FILLED.clear()

DAY = 86400.0
BASE = E.dt.datetime(2026, 3, 10, 12, 0, 0).timestamp()
E._chooser_table()
INSR = "insert into chooser_shadow (ts, ticker, kind, side, league, would_do, rules_did, gain_c, live, scored, q, acted) values (?,?,?,?,?,?,?,?,1,1,?,?)"
G = E.chooser_gate_rows


def good(i):
    return 10.0 + (1.0 if i % 2 else -1.0)


def fill(act, lg, n, spread, q=0.5, pre="K", acted=0, g=good):
    """n scored in-play rows; spread = seconds between rows (30000 = 8 hours: ~3 days over 10 rows)."""
    for i in range(n):
        E.store_x(INSR, (BASE + i * spread, "%s%d" % (pre, i), "combo", "yes", lg, act, "HOLD", g(i), q, acted))


def clear():
    E.store_x("delete from chooser_shadow")
    E.CH_LIVE.update(at=0.0, by={}, act={"CUT": {}, "HEDGE": {}}, ran=0.0)


def live(act, lg="nba"):
    E.chooser_live_refresh(NOW, force=True)
    return E.chooser_live_gate(lg, NOW, act)[0]


E.fs_frozen = lambda hold=None: (set(), set())
E._fs_tables = lambda: False
SPREAD = 30000.0
E.CFG.update(loss_cut_default=False)
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0

# ---- 1. the CUT gate leaves out rows where the loss rule already acts
mk = lambda i, q, acted=0, lg="nba": {"ts": BASE + i * SPREAD, "ticker": "R%d" % i, "league": lg, "would_do": "CUT", "rules_did": "HOLD", "gain_c": good(i), "q": q, "acted": acted}
rows_low = [mk(i, 0.15) for i in range(30)]
rows_hi = [mk(i, 0.5) for i in range(30)]
ok("bars: rows at or under the loss cut-off are dropped", G(rows_low, group="nba", action="CUT", loss_bars={"nba": 0.2})["n"] == 0)
ok("bars: a row exactly at the cut-off is dropped", G([mk(i, 0.2) for i in range(30)], group="nba", action="CUT", loss_bars={"nba": 0.2})["n"] == 0)
ok("bars: rows over the cut-off count", G(rows_hi, group="nba", action="CUT", loss_bars={"nba": 0.2})["n"] == 30)
ok("bars: no bars given = the old behaviour (every row counts)", G(rows_low, group="nba", action="CUT")["n"] == 30)
ok("bars: a CUT row with no recorded chance is dropped", G([mk(i, None) for i in range(30)], group="nba", action="CUT", loss_bars={"nba": 0.2})["n"] == 0)
ok("bars: a league with no bar given is dropped (fail closed)", G(rows_hi, group="nba", action="CUT", loss_bars={"nfl": 0.2})["n"] == 0)
ok("bars: a bar of zero (no loss rule) keeps rows", G(rows_hi, group="nba", action="CUT", loss_bars={"nba": 0.0})["n"] == 30)
ok("bars: a REAL acted CUT row is never dropped by the bar", G([mk(i, 0.1, acted=1) for i in range(30)], group="nba", action="CUT", loss_bars={"nba": 0.2})["n"] == 30)
ok("bars: SELL and HEDGE rows are not touched by the bars", G([dict(mk(i, 0.1), would_do="SELL") for i in range(30)], group="nba", action="SELL", loss_bars={"nba": 0.2})["n"] == 30)
clear(); fill("CUT", "nba", 30, SPREAD, q=0.15)
ok("refresh: 30 small-chance cuts under the league's loss cut-off do NOT make CUT live", not live("CUT"))
clear(); fill("CUT", "nba", 30, SPREAD, q=0.5)
ok("refresh: the same record over the cut-off makes CUT live", live("CUT"))
clear(); fill("CUT", "nba", 30, SPREAD, q=None)
ok("refresh: old rows with no recorded chance never qualify CUT", not live("CUT"))
E.CFG.update(loss_cut_default=True)
clear(); fill("CUT", "nfl", 30, SPREAD, q=0.1)
ok("refresh: a league with no record of its own is held to the cautious default cut-off", not live("CUT", "nfl"))
clear(); fill("CUT", "nfl", 30, SPREAD, q=0.3)
ok("refresh: ...and passes above it", live("CUT", "nfl"))
E.CFG.update(loss_cut_default=False)
real_st = E.smart_table
E.smart_table = lambda: (_ for _ in ()).throw(RuntimeError("x"))
ok("bar: an unreadable table makes the bar 1.0 (drop everything)", E._chooser_loss_bar("nba") == 1.0)
E.smart_table = real_st
E.SMART_CACHE["at"] = 0
ok("bar: the league's own record sets the bar", abs(E._chooser_loss_bar("nba") - 0.2) < 1e-9)
ok("bar: no record and no default: no loss rule (0.0)", E._chooser_loss_bar("nhl") == 0.0)

# ---- 3. full-slate and frozen tickets never reach any gate
tick = lambda i: "K%d" % i
ok("skip: gate rows leave out the skipped tickets", G(rows_hi, group="nba", action="CUT", skip={"R%d" % i for i in range(30)})["n"] == 0)
ok("skip: other tickets still count", G(rows_hi, group="nba", action="CUT", skip={"zzz"})["n"] == 30)
clear(); fill("CUT", "nba", 30, SPREAD)
E.fs_frozen = lambda hold=None: (set(), {tick(i) for i in range(30)})
ok("refresh: frozen tickets are left out of the CUT gate", not live("CUT"))
E.fs_frozen = lambda hold=None: ({tick(i) for i in range(30)}, set())
ok("refresh: full-slate tickets are left out of the CUT gate", not live("CUT"))
clear(); fill("SELL", "nfl", 30, SPREAD)
E.fs_frozen = lambda hold=None: (set(), set())
ok("refresh: the same nfl SELL record is live when nothing is frozen", live("SELL", "nfl"))
E.fs_frozen = lambda hold=None: ({tick(i) for i in range(30)}, set())
ok("refresh: full-slate tickets are left out of the SELL gate", not live("SELL", "nfl"))
clear(); fill("HEDGE", "nfl", 40, SPREAD)
E.fs_frozen = lambda hold=None: (set(), set())
ok("refresh: the same nfl HEDGE record is live when nothing is frozen", live("HEDGE", "nfl"))
E.fs_frozen = lambda hold=None: ({tick(i) for i in range(40)}, set())
ok("refresh: full-slate tickets are left out of the HEDGE gate", not live("HEDGE", "nfl"))
E.fs_frozen = lambda hold=None: (set(), set())
E._fs_tables = lambda: True
real_strict = E.store_rows_strict
E.store_rows_strict = lambda sql, args=(): [{"market": tick(i)} for i in range(30)] if "fullslate_claim" in sql else real_strict(sql, args)
clear(); fill("CUT", "nba", 30, SPREAD)
ok("refresh: a ticket named in a full-slate claim row (any state) is left out too", not live("CUT"))
E.store_rows_strict = real_strict
E._fs_tables = lambda: False
E.fs_frozen = lambda hold=None: (_ for _ in ()).throw(RuntimeError("x"))
clear(); fill("CUT", "nba", 30, SPREAD)
ok("refresh: an unreadable full-slate identity leaves nothing live (fails closed)", not live("CUT") and not live("SELL"))
E.fs_frozen = lambda hold=None: (set(), set())

# ---- 4. evidence on 3+ different local dates, for SELL, CUT and HEDGE
one_day = [{"ts": BASE + i * 60, "ticker": "D%d" % i, "league": "nba", "would_do": "SELL", "rules_did": "HOLD", "gain_c": good(i)} for i in range(30)]
two_days = [dict(r, ts=BASE + (i % 2) * DAY) for i, r in enumerate(one_day)]
three_days = [dict(r, ts=BASE + (i % 12) * DAY + i) for i, r in enumerate(one_day)]     # (#238) the by-day holdout needs 2+ holdout days, so a record that passes spans many dates
ok("days: one Sunday no longer qualifies even by default (#238: a whole game day is one side of the holdout split, so there is no holdout)", G(one_day, group="nba")["verdict"] == "COLLECTING")
g1 = G(one_day, group="nba", min_days=3)
ok("days: 30 episodes on one date do not qualify and say 1 day", g1["verdict"] == "COLLECTING" and g1["days"] == 1 and g1["need_days"] == 3)
ok("days: two dates are not enough", G(two_days, group="nba", min_days=3)["verdict"] == "COLLECTING")
ok("days: twelve dates qualify", G(three_days, group="nba", min_days=3)["verdict"] == "QUALIFIES" and G(three_days, group="nba", min_days=3)["days"] == 12)
ok("days: the date is the episode's FIRST row (copies on later days do not add days)",
   G(one_day + [dict(r, ts=r["ts"] + (1 + i % 5) * DAY) for i, r in enumerate(one_day)], group="nba", min_days=3)["days"] == 1)
exact3 = [dict(r, ts=BASE + (i % 3) * DAY + i) for i, r in enumerate(one_day)]
exact2 = [dict(r, ts=BASE + (i % 2) * DAY + i) for i, r in enumerate(one_day)]
ok("days: the min_days=3 boundary is exact: 3 dates count as 3 and meet the floor, 2 dates count as 2 and do not",
   G(exact3, group="nba", min_days=3)["days"] == 3 and G(exact2, group="nba", min_days=3)["days"] == 2 and G(exact2, group="nba", min_days=3)["verdict"] == "COLLECTING"
   and G(exact3, group="nba", min_days=4)["verdict"] == "COLLECTING")
ok("days: the live floor is 3", E.CHOOSER["live_days"] == 3)
for act, lg, n in (("SELL", "nba", 30), ("CUT", "nba", 30), ("HEDGE", "nba", 40)):
    clear(); fill(act, lg, n, 60.0)
    ok("refresh: %d %s episodes on one date are not live" % (n, act), not live(act, lg))
    clear(); fill(act, lg, n, 40000.0)
    ok("refresh: %d %s episodes over several dates are live" % (n, act), live(act, lg))
clear(); [E.store_x(INSR, (BASE + (i % 2) * DAY + i, "S%d" % i, "combo", "yes", "nba", "SELL", "HOLD", good(i), 0.5, 0)) for i in range(30)]
ok("refresh: two dates only is not live", not live("SELL"))
clear()

# ---- 2. the CUT never goes under what the model says the combo is worth
E.CFG.update(chooser_shadow=True, chooser_live=True, chooser_cuthedge=True)
E.CFG.pop("auto_hedge", None); E.CFG["auto_hedge"] = False
E.time.time = lambda: NOW
SC["sc"] = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.5}
E.SCORES_BY["nba"]["at"] = NOW
gate(GATE_ALL)
reset_hedges(); E.HEDGES = HEDGES_F
real_inputs = E._chooser_inputs
E._chooser_inputs = lambda t, hh, now=None: dict(real_inputs(t, hh, now), lam=3.0)   # a high risk scale: HOLD's own value is negative
fl = E._chooser_cut_floor(hl)
ok("floor: = typical live discount x chance x payout x combo haircut", fl is not None and abs(fl - round(E.kalshi_discount(True) * 0.3 * 20 * E.KNOB_HAIRCUT["combo"], 2)) < 1e-9 and fl > 3.0)
ok("floor: an unknown chance or payout gives no floor", E._chooser_cut_floor(dict(hl, p=None)) is None and E._chooser_cut_floor(dict(hl, pays=0)) is None and E._chooser_cut_floor({}) is None)
inp0 = E._chooser_inputs("C1", hl, NOW)
ok("setup: HOLD is negative with that risk scale", E.combo_decide(inp0)["ev"]["HOLD"] < 0)
OFF["o"] = offer_for(8.0, NOW)
pk = E.chooser_cut_pick("C1", hl, NOW)
ok("cut pick: the line is never under the floor even where HOLD is negative", pk is not None and pk["line"] >= fl - 1e-9)
ok("cut pick: without a floor the plain line would have been far lower (the case this fixes)", E._chooser_sell_line(inp0, hl) < fl - 1.0)
real_floor = E._chooser_cut_floor
E._chooser_cut_floor = lambda hh: None
ok("cut pick: no floor can be worked out: no pick (never an unfloored line)", E.chooser_cut_pick("C1", hl, NOW) is None)
E._chooser_cut_floor = real_floor
ok("cut pick: unknown chance gives no pick", E.chooser_cut_pick("C1", dict(hl, p=None), NOW) is None)
low = offer_for(1.0, NOW)
OFF["o"] = low
ok("recheck cut: a lowball offer under the floor is refused even though CUT beats a negative HOLD", E.chooser_recheck("C1", hl, low, "CUT")[0] is False
   and "worth" in E.chooser_recheck("C1", hl, low, "CUT")[1])
ok("recheck cut: an offer just under the floor is refused", E.chooser_recheck("C1", hl, offer_for(fl - 0.05, NOW), "CUT")[0] is False)
ok("recheck cut: an offer at the floor is accepted", E.chooser_recheck("C1", hl, offer_for(fl, NOW), "CUT")[0] is True)
ok("recheck cut: a good offer is accepted", E.chooser_recheck("C1", hl, offer_for(8.0, NOW), "CUT")[0] is True)
E._chooser_cut_floor = lambda hh: None
ok("recheck cut: no floor can be worked out: no cut", E.chooser_recheck("C1", hl, offer_for(8.0, NOW), "CUT")[0] is False)
exec(func_src("_chooser_cut_floor"), E.__dict__)
E._chooser_inputs = real_inputs

# ---- 5. the money switches read a malformed value as OFF
SF = os.path.join(E.HERE, "saved.json")
E.MAIN_SAVED = SF
SWITCHES = (("chooser_live", E.chooser_live_on), ("chooser_cuthedge", E.chooser_cuthedge_on), ("chooser_shadow", E.chooser_on), ("fullslate", E.fs_on), ("slate_alloc", E.salloc_on))
E.CFG.update(chooser_live=True, chooser_cuthedge=True, chooser_shadow=True, fullslate=True, slate_alloc=True, slate_plan=True)
E.SLATE_PLAN["on"] = True
def flag_for(key, val, missing=False):
    E.save_json(SF, {} if missing else {key: val})
    return E.shared_flag(key, strict=True)
for key, fn in SWITCHES:
    for bad in ("false", "False", "", "0", "no", 0, 2, None, [], {}, [True], "off", 0.5):
        if flag_for(key, bad) is not False:
            ok("strict %s: %r reads OFF" % (key, bad), False); break
    else:
        ok("strict %s: malformed values (text 'false', 0, empty, None, lists) read OFF" % key, True)
    ok("strict %s: True, 'true', 1 read ON" % key, flag_for(key, True) and flag_for(key, "true") and flag_for(key, "TRUE") and flag_for(key, 1))
    ok("strict %s: a missing key falls back to the saved default" % key, flag_for(key, None, missing=True) is True)
    E.CFG[key] = False
    ok("strict %s: a missing key with the saved default off is OFF" % key, flag_for(key, None, missing=True) is False)
    E.CFG[key] = "false"
    ok("strict %s: a malformed saved default is OFF too" % key, flag_for(key, None, missing=True) is False)
    E.CFG[key] = True
    E.save_json(SF, {key: "false"})
    ok("the real switch for %s reads OFF on a text 'false' in the file" % key, not fn())
    E.save_json(SF, {key: True})
    ok("the real switch for %s reads ON on a true in the file" % key, bool(fn()))
E.save_json(SF, {"chooser_shadow": "false"})
ok("a malformed shadow switch also turns the live ones off (they need the evidence rows)", not E.chooser_live_on() and not E.chooser_cuthedge_on())
E.save_json(SF, {"auto_sell": "false", "panel_rank_dollars": 0})
ok("other switches keep the plain read (text 'false' is still truthy, as before)", E.shared_flag("auto_sell") is True and E.shared_flag("panel_rank_dollars") is False)
E.save_json(SF, {"x": None})
E.CFG["x"] = True
ok("other switches: a null falls back to the saved default, as before", E.shared_flag("x") is True)
open(SF, "w").write("{not json")
E.CFG.update(chooser_live=True)
ok("an unreadable settings file: the strict switch never raises and reads the saved default", E.shared_flag("chooser_live", strict=True) is True)
E.save_json(SF, ["a", "list"])
ok("a settings file that is not a dict: strict reads the saved default, never raises", E.shared_flag("chooser_live", strict=True) is True)
os.remove(SF)

# ---- 6. the full-slate failure log keeps no raw exception text
e1 = E._short_err(ValueError("order 12345 failed at 999 " + "x" * 200))
ok("log: type name plus a short message with the digits stripped", e1.startswith("ValueError: ") and not any(c.isdigit() for c in e1) and len(e1.split(": ", 1)[1]) <= 80)
ok("log: an empty message gives the type name only", E._short_err(KeyError()) == "KeyError" or E._short_err(KeyError()).startswith("KeyError"))
ok("log: a message of only digits gives the type name only", E._short_err(RuntimeError("12345")) == "RuntimeError")
ok("log: never raises", isinstance(E._short_err(None), str))
fsrc = func_src("_fullslate_pass")
ok("log: the full-slate pass uses it (no raw exception text in that log line)", "_short_err(err))" in fsrc and 'nothing bought:", f"{type(err).__name__}: {err}"' not in fsrc)
