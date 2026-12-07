# CHECK: group=engine
# Autopilot learns two more things on its own (#190), both SKIP-ONLY, through the same shared evidence gate as everything else:
#   excl    a weak league or bet type left out of full auto's buys (value 1; Pete's start is 0 = included). Fence: at most 2 leagues at once,
#           never both bet types. Re-including is a LOOSENING: brake calm and quiet, twice the sample, the evidence pace, readable non-negative
#           closing-line value, and the paper check with no thin-data relax.
#   pbudget the share of Pete's daily panel budget full auto may use: 50% to 100%, 5-pt steps, never above his number.
# Pacing is #189's evidence pacing (ap_pace_n new settled bets since the key's own last step, the gate on those); a tightening floor of 2 days. The outer limits (bankroll, daily cap, loss limit, streak limit, max
# open bets, Pause, the master switch, the panel budget number itself) are never written or exceeded. Undo / Freeze / Back to start / Drift
# cover both. Unreadable state fails closed. Kalshi is fake.
import os, time, tempfile, json, copy, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
E.fetch_account = lambda **k: ([], 300.0, None)
E.account_events = lambda *a, **k: set()
E.kalshi_send = lambda *a, **k: {}
E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
E.buy_single = lambda t, n, px: (n, None)
E.can_trade = lambda: True
E._held_all = lambda: []
E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "   " + repr(x)[:300]))
NOW = time.time()
KEEP = ("excl", "pbudget")
FULL = dict(E.AP_REG)
for _r in list(E.AP_REG):                    # only the two new records look in this test: the others have their own
    if _r not in KEEP:
        E.AP_REG.pop(_r, None)
E.ap_cap_use = lambda st: 1.0                # the live cap is Pete's plain one here: cap use has its own test
DAY = 86400
TK = {"nba": "KXNBAGAME-26NOV20LALBOS-LAL", "nhl": "KXNHLGAME-26NOV20TORBOS-TOR", "nfl": "KXNFLGAME-26NOV20DENKC-DEN", "mlb": "KXMLBGAME-26NOV20NYYBOS-NYY"}
BUDGET0 = float(E.CFG.get("panel_budget", E.PANEL["budget"]))


def reset(quiet=True, budget=None):
    E.store_x("drop table if exists panel", ())
    E.STORE["panel_ok"] = False
    E._panel_table()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.CFG["panel_budget"] = BUDGET0 if budget is None else budget
    E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False, lessons={"cq": {"first": NOW - 40 * DAY, "last": 0}} if quiet else {}))


def seed(days=20, first=1, pls=None, clv=0.02, leagues=("nba",), stake=7.0, nhl_single=True):
    """Practice panel history, one day per age in [first, first+days). Per day: an NHL single ($2) and, per league in `leagues`, four
    combos of `stake`. `pls` is a list of four results, a function of the day's age giving them, or a dict league -> four results. The day totals the live cap ($30)
    with one league and the default stake."""
    for d in range(first, first + days):
        t0 = NOW - d * DAY
        items = []
        if nhl_single:
            items.append({"id": "h0", "kind": "single", "state": "paper", "legs": [{"ticker": TK["nhl"]}], "stake": 2.0, "result": "won", "pl": 1.0, "clv": clv, "at": t0})
        for li, lg in enumerate(leagues):
            p4 = pls(d) if callable(pls) else (pls.get(lg, (-7, -7, -7, -7)) if isinstance(pls, dict) else (pls or (-7, -7, -7, -7)))
            for i, p in enumerate(p4):
                items.append({"id": f"{lg}{i}", "kind": "combo", "state": "paper", "legs": [{"ticker": TK[lg]}], "stake": stake, "result": "won" if p > 0 else "lost",
                              "pl": p, "clv": clv, "at": t0 + 600 + (li * 4 + i) * 60})
        E.store_x("insert into panel values(?,?,?,?,?)", (E._panel_day(t0), "paper", t0, "done", json.dumps({"at": t0, "items": items})))


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return dict(lessons().get("vals") or {})


def tick(at=NOW):
    E.FAL_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def steps(at=NOW):
    return [e for e in lessons().get("log") or [] if e.get("kind") == "step"]


def stepped(at=NOW):
    tick(at)
    return bool(steps())


def learned(v, since=NOW - 30 * DAY, extra=None):
    def f(s):
        L = s.setdefault("lessons", {})
        L["vals"], L["since"] = dict(v), {k: since for k in v}
        L.update(extra or {})
    E._fa_update(f)


def cautious(level=1):
    E._fa_update(lambda s: s.update(caution={"level": level, "base_at": NOW, "since": NOW, "why": "x"}))


def limits():
    st = E.fa_state()
    return {k: copy.deepcopy(st.get(k)) for k in ("bank", "cap", "day_loss", "streak", "max_open", "paused", "pause", "on", "fa_lessons", "gate")} | {"budget": E.CFG.get("panel_budget")}


# 1. registered, named, the fence and the starts
reset()
ok("registered after the others, with plain names", list(E.AP_REG) == ["excl", "pbudget"] and "league or bet type" in E.FAL_NAMES["excl"] and "panel budget" in E.FAL_NAMES["pbudget"])
ok("fence: pbudget 50% to 100% in 5-pt steps, start 100%", E.FAL["pbudget"] == {"lo": 0.5, "hi": 1.0, "step": 0.05} and E.FAL_START["pbudget"] == 1.0)
ok("fence: excl is a 0/1 switch that starts included", E.FAL["excl"] == {"lo": 0, "hi": 1, "step": 1} and E.FAL_START["excl"] == 0)
ok("fence: at most 2 leagues at once, pacing is #189's ap_pace_n", E.FAL_EXCL["max_leagues"] == 2 and E.ap_pace_n("excl") >= 40 and E.ap_pace_n("pbudget") >= 40)
ok("the shared gate's own minimum sample (40) applies to both", E.AP_REG["excl"]["min_n"]("excl") == 40 and E.AP_REG["pbudget"]["min_n"]("pbudget") == 40)
ok("a loosening of either needs the quiet brake record", set(E.AP_NEEDS_QUIET) >= {"excl", "pbudget"})
ok("empty data: no step, nothing saved", not stepped() and vals() == {})
ok("clamp: pbudget never above Pete's number or below 50%, excl only 0/1", E.ap_clamp("pbudget", 1.2) == 1.0 and E.ap_clamp("pbudget", 0.4) == 0.5
   and E.ap_clamp("pbudget", 0.9) == 0.9 and E.ap_clamp("excl", 2) == 1 and E.ap_clamp("excl", 1) == 1 and E.ap_clamp("pbudget", float("nan")) is None)
ok("saved value outside the fence is refused (fail closed)", E._fal_vals({"lessons": {"vals": {"pbudget:all": 1.2}}})[1] and E._fal_vals({"lessons": {"vals": {"excl:nba": 0.5}}})[1]
   and E._fal_vals({"lessons": {"vals": {"excl:mix": 1}}})[1] and E._fal_vals({"lessons": {"vals": {"pbudget:all": 0.3}}})[1])
ok("a good saved value is read", E._fal_vals({"lessons": {"vals": {"pbudget:all": 0.9, "excl:nba": 1, "excl:@single": 1}}})[1] is None)

# 2. tighten (leave a losing league out) through the gate; Pete's limits untouched
reset(); seed(); before = limits()
ok("a league that keeps losing is left out", stepped() and vals() == {"excl:nba": 1})
ok("only that league: the winning NHL single and the bet types stay in", "excl:nhl" not in vals() and "excl:@combo" not in vals() and "excl:@single" not in vals())
ok("logged in plain words", any("out of full auto's buys" in e["text"] and "Undo or Reset puts it back" in e["text"] for e in steps()))
ok("shown on the card as learned", any("left out" in x["text"] for x in E.fal_view(E.fa_state())["learned"]))
ok("Pete's limits and his panel budget number are untouched", limits() == before)
ok("a tightening is never undone by the weekly review (the paper keeps watching it instead)", lessons()["last"]["excl"]["judged"] is True)
n_steps = len(steps()); tick(NOW + 2 * 3600)
ok("no second step the same day", len(steps()) == n_steps)

# 3. the gate is required
reset(); seed(days=5)
ok("thin evidence: no step", not stepped() and vals() == {})
reset(); seed(pls=(4, 4, 4, 4))
ok("a league that keeps winning is not left out", not stepped() and vals() == {})
reset(); seed(pls=lambda d: (4, 4, 4, 4) if d <= 7 else (-7, -7, -7, -7))
ok("the newest 30% disagree with the older 70%: no step", not stepped() and vals() == {})
reset(); seed(pls=lambda d: (-7, -7, -7, -7) if d <= 7 else (4, 4, 4, 4))
ok("older 70% win, newest lose: no step (the pick comes from the older results)", not stepped() and vals() == {})
_real_conf = E.ap_chal_confirm
E.ap_chal_confirm = lambda *a, **k: (False, {"why": "disagrees", "days": 9, "net": -3.0})
reset(); seed(); E._fa_update(lambda s: s.update(chal_confirm=True)); tick()
ok("the paper double-check says no: the evidence alone does not leave a league out", vals() == {} and any(v["rec"] == "excl" for v in E._fal_plan(E.fa_state(), NOW)["vetoes"]))
E.ap_chal_confirm = _real_conf

# 4. the fence on the leagues and bet types
W4 = dict(stake=1.5, leagues=("nba", "nhl", "nfl", "mlb"), pls={"nba": (-1.5,) * 4, "nhl": (-1.5,) * 4, "nfl": (-1.5,) * 4, "mlb": (20.0,) * 4})   # three losing leagues, one big winner
reset(); seed(**W4); tick()
ok("(setup) with three losing leagues the first step takes one of them", len(vals()) == 1 and list(vals())[0] in ("excl:nba", "excl:nhl", "excl:nfl") and "excl:mlb" not in vals())
reset(); seed(**W4); learned({"excl:nba": 1, "excl:nhl": 1}); tick()
ok("never a third league: nfl stays in", set(vals()) == {"excl:nba", "excl:nhl"})
ok("and says why", "never leaves out more than 2" in (lessons().get("status", {}).get("excl") or {}).get("note", ""))
reset(); seed(**W4); learned({"excl:@combo": 1}); tick()
ok("never both bet types: with combos out, singles are never left out", "excl:@single" not in vals())
ok("fence helper: a third league and the second bet type are both held, a step back is never held",
   E._excl_cap_hit({"excl": {"nba": 1, "nhl": 1}}, {"key": "excl:nfl", "dir": "tighter"}) is True
   and E._excl_cap_hit({"excl": {"@combo": 1}}, {"key": "excl:@single", "dir": "tighter"}) is True
   and E._excl_cap_hit({"excl": {"nba": 1, "nhl": 1}}, {"key": "excl:nba", "dir": "looser"}) is False
   and E._excl_cap_hit({"excl": {"nba": 1}}, {"key": "excl:nfl", "dir": "tighter"}) is False
   and E._excl_cap_hit({"excl": {"nba": 1}}, {"key": "excl:@single", "dir": "tighter"}) is False
   and E._excl_cap_hit({"excl": {}}, None) is True)
ok("the mixed-sports key can never be left out", not E._excl_key_ok("mix") and not E._excl_key_ok("") and E._excl_key_ok("nba") and E._excl_key_ok("@combo"))

# 5. pacing is #189's evidence pacing: a loosening waits for ap_pace_n NEW settled bets since its own last step (and the gate on those fresh bets);
#    a tightening is never paced; a missing last-step time fails closed for a loosening
GL = dict(pls=(4, 4, 4, 4))
note = lambda: ((lessons().get("status") or {}).get("excl") or {}).get("note", "")
reset(); seed(days=22, **GL); learned({"excl:nba": 1}, since=NOW - 8 * DAY); tick()
ok("a left-out league waits for its own new settled bets: 8 days (32 bets) is not enough, and it says how many are missing", vals() == {"excl:nba": 1} and not steps() and "more settled bets" in note(), note())
reset(); seed(days=22, **GL); learned({"excl:nba": 1}, since=NOW - 12 * DAY)
ok("with 48 new settled bets (and the gate passing on them) it is put back", stepped() and "excl:nba" not in vals())
P2 = dict(leagues=("nba", "mlb"), stake=3.0, pls={"nba": (-3.0,) * 4, "mlb": (20.0,) * 4})
reset(); seed(days=22, first=1, **P2); learned({}, extra={"since": {"excl:nba": NOW - 6 * DAY}}); tick()
ok("(#196) the 60 bets it takes to leave a league out are counted AFTER the key's last step (the bootstrap's own window): 6 days of fresh bets are not 60", vals() == {} and not steps())
reset(); seed(days=22, first=1, **P2); learned({}, extra={"since": {"excl:nba": NOW - 17 * DAY}})
ok("a tightening is never paced: with 60+ bets after the last step it steps on the shared gate's own window", E.ap_pace_n("excl") > 20 and stepped() and vals() == {"excl:nba": 1}, (vals(), note()))
reset(); seed(days=22, first=1, **P2); learned({}, extra={"steps": {"excl": NOW - DAY}}); tick()
ok("tightening floor: a second league is not left out one day after the last excl step", vals() == {} and not steps())
reset(); seed(days=22, first=1, **P2); learned({}, extra={"steps": {"excl": NOW - 3 * DAY}})
ok("tightening floor: three days after, it steps", stepped() and vals() == {"excl:nba": 1})
ok("the floor helper: never moved = no wait, an unreadable time = wait", E._tight_floor_wait({"steps": {}}, "excl", NOW) is False
   and E._tight_floor_wait({"steps": {"excl": "x"}}, "excl", NOW) is True and E._tight_floor_wait({"steps": {"pbudget": NOW - 3600}}, "pbudget", NOW) is True
   and E._tight_floor_wait({"steps": {"pbudget": NOW - 3 * DAY}}, "pbudget", NOW) is False)
reset(); seed(days=10, **P2); tick()
ok("higher bar to leave a league out: 40 bets pass the shared gate but not the 60 it takes here", vals() == {} and not steps())
reset(); seed(days=16, **P2)
ok("higher bar: 64 clearly losing bets leave it out", stepped() and vals() == {"excl:nba": 1})
_noisy = [{"k": NOW - i * 3600, "d": (-1.0 if i % 5 < 3 else 1.0), "s": 3.0, "day": "d%d" % (i // 4), "base": 30.0} for i in range(64)]   # a mild loser: weak, not clearly bad
_ex = E._excl_passes
ok("multiple-testing correction: a weak league that clears the usual 5% bootstrap does not clear the corrected one",
   E._guard_bootstrap(E._fal_ds(_noisy, _ex, 0, 1), 0, "t") > 0 and not E._excl_out_ok("excl:nba", _noisy, _ex, 0, 1, 0))

# 6. the panel budget: skip-only, 5-pt steps, never above Pete's number (the league record steps out of its way here)
ALL = dict(E.AP_REG)
E.AP_REG.pop("excl")
reset(budget=30.0); seed(pls=(4, -7, -7, -7))
ok("budget: bets past the share lose, so the share steps down 5 pts", stepped() and abs(vals().get("pbudget:all", 1) - 0.95) < 1e-9)
ok("budget: the learned number lives only in autopilot's own record, Pete's budget number is not written", E.CFG.get("panel_budget") == 30.0 and "panel_budget" not in json.dumps(E.fa_state()))
reset(budget=40.0); seed(pls=(4, -7, -7, -7))
ok("budget well above the daily cap: the share is of the smaller of the two, so it still bites (the live guard is not inert)", stepped() and abs(vals().get("pbudget:all", 1) - 0.95) < 1e-9)
reset(budget=30.0); seed(pls=(4, 4, 4, 4))
ok("budget: winners past the share are not cut", not stepped() and vals() == {})
reset(budget=30.0); seed(pls=(4, -7, -7, -7)); learned({"pbudget:all": 0.5})
tick()
ok("budget: at the 50% floor it goes no lower", vals().get("pbudget:all") == 0.5)
E.AP_REG.clear(); E.AP_REG.update(ALL)

# 7. loosening: the care it takes (excl and pbudget)
GOOD = dict(pls=(4, 4, 4, 4))
reset(); seed(**GOOD); learned({"excl:nba": 1})
ok("loosen: the left-out league would have won and CLV is positive: it is put back", stepped() and "excl:nba" not in vals())
ok("loosen: logged as putting it back, with the price line", any("Put NBA bets back into full auto's buys" in e["text"] and "price has not been moving against them" in e["text"] for e in steps()))
reset(); seed(**GOOD); learned({"excl:nba": 1}); cautious(1); tick()
ok("the brake is cautious: nothing is put back", vals() == {"excl:nba": 1})
reset(quiet=False); seed(**GOOD); learned({"excl:nba": 1}); tick()
ok("no quiet record (the brake was not watched for two weeks): nothing is put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 3 * DAY}))
tick()
ok("the brake was up 3 days ago: nothing is put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E.ap_freeze("excl:nba", True); tick()
ok("frozen by Pete: nothing is put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E.ap_freeze("excl", True); tick()
ok("the whole record frozen: nothing is put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}, since=NOW - 2 * DAY); tick()
ok("loosen waits for new settled bets after the last move", vals() == {"excl:nba": 1})
reset(); seed(days=12, **GOOD); learned({"excl:nba": 1}); tick()
ok("loosen needs twice the sample", vals() == {"excl:nba": 1})
reset(); seed(clv=-0.03, **GOOD); learned({"excl:nba": 1}); tick()
ok("negative closing-line value: not put back", vals() == {"excl:nba": 1})
reset(); seed(clv=None, **GOOD); learned({"excl:nba": 1}); tick()
ok("unreadable closing-line value: not put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"].update(holds={"excl:nba": NOW + 5 * DAY})); tick()
ok("held after Undo: not put back", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s.update(chal_confirm=True)); tick()
ok("paper double-check on, nothing recorded: not put back (and no thin-data relax for a loosening)", vals() == {"excl:nba": 1})
E._fa_update(lambda s: s["lessons"].update(chalthin={"excl:nba:looser": {"first": NOW - 40 * DAY, "last": NOW - DAY}})); tick()
ok("even a long run of 'thin' paper vetoes never lets a loosening through", vals() == {"excl:nba": 1})
GB = dict(pls=(4, 4, 4, 4), stake=6.5)        # a $28 day: the 4th combo fits at 95% of $30 but not at 90%
E.AP_REG.pop("excl")
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9})
ok("budget loosening: ONE 5-pt step back, never past Pete's number", stepped() and abs(vals().get("pbudget:all", 0) - 0.95) < 1e-9)
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}); cautious(1); tick()
ok("budget loosening blocked while the brake is cautious", vals() == {"pbudget:all": 0.9})
reset(budget=30.0, quiet=False); seed(**GB); learned({"pbudget:all": 0.9}); tick()
ok("budget loosening blocked without a quiet record", vals() == {"pbudget:all": 0.9})
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}); E.ap_freeze("pbudget:all", True); tick()
ok("budget loosening blocked while frozen", vals() == {"pbudget:all": 0.9})
E.AP_REG.clear(); E.AP_REG.update(ALL)
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}); E._fa_update(lambda s: s["lessons"].update(vals={"pbudget:all": "x"})); tick()
ok("unreadable saved value: no step and nothing changes", lessons().get("vals") == {"pbudget:all": "x"} and not steps())
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s.update(fa_lessons=False)); tick()
ok("master switch off: nothing moves in either direction", vals() == {"excl:nba": 1} and not steps())
reset(); seed(); E._fa_update(lambda s: s.update(fa_lessons=False)); tick()
ok("master switch off: nothing is left out", vals() == {})
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}); real_src = E._pbudget_load
E._pbudget_load = lambda now: (_ for _ in ()).throw(RuntimeError("unreadable")); tick()
E._pbudget_load = real_src
ok("unreadable evidence for the budget: no step", vals() == {"pbudget:all": 0.9} and not steps())

# 8. apply re-checks right before saving: a plan made before the brake went up, a freeze, or a fence breach is not written
reset(); seed(**GOOD); learned({"excl:nba": 1})
plan = E._fal_plan(E.fa_state(), NOW)
ok("(setup) the look found the step back", any(a["rec"] == "excl" and a["dir"] == "looser" for a in plan["actions"]))
cautious(2); E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
ok("write re-check: the brake went up after the look, so nothing is written", vals() == {"excl:nba": 1})
reset(quiet=False); seed(**GOOD); learned({"excl:nba": 1})
E._fa_update(lambda s: E._fal_apply(s, {"actions": [{"do": "step", "rec": "excl", "key": "excl:nba", "from": 1, "to": 0, "dir": "looser", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}], "status": {}}, NOW))
ok("write re-check: a loosening with no quiet record is not written", vals() == {"excl:nba": 1})
reset(); seed(leagues=("nba", "nhl", "nfl")); learned({"excl:nba": 1, "excl:nhl": 1})
E._fa_update(lambda s: E._fal_apply(s, {"actions": [{"do": "step", "rec": "excl", "key": "excl:nfl", "from": 0, "to": 1, "dir": "tighter", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}], "status": {}}, NOW))
ok("write re-check: a third league is not written", "excl:nfl" not in vals())
reset(budget=30.0); seed()
E._fa_update(lambda s: E._fal_apply(s, {"actions": [{"do": "step", "rec": "pbudget", "key": "pbudget:all", "from": 1.0, "to": 1.2, "dir": "looser", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}], "status": {}}, NOW))
ok("write re-check: a budget share above Pete's number is never written", "pbudget:all" not in vals())
E._fa_update(lambda s: E._fal_apply(s, {"actions": [{"do": "step", "rec": "pbudget", "key": "pbudget:all", "from": 1.0, "to": 0.3, "dir": "tighter", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}], "status": {}}, NOW))
ok("write re-check: a budget share below the 50% floor is never written", "pbudget:all" not in vals())

# 9. the buy pass: skip-only, never above the budget, never beyond what was there
E.CFG["panel_budget"] = 30.0
cs = [{"kind": "combo", "id": f"c{i}", "stake": 7.0, "legs": [{"ticker": TK["nba"]}]} for i in range(5)] + [{"kind": "single", "id": "s", "stake": 2.0, "legs": [{"ticker": TK["nhl"]}]}]
reset(budget=30.0); st = E.fa_state()
g = E.FaShareGuard(st, 30.0, "d", NOW, budget=30.0)
ok("nothing learned: the guard is a no-op (allows everything, reads nothing)", all(g.allows(c, c["stake"]) for c in cs) and g.ex == set() and g.pb is None)
learned({"excl:nba": 1}); g = E.FaShareGuard(E.fa_state(), 30.0, "d", NOW, budget=30.0)
ok("left-out league: its combos are skipped, the NHL single still buys", [g.why(c, c["stake"]) for c in cs] == ["excluded"] * 5 + [None])
learned({"excl:@single": 1}); g = E.FaShareGuard(E.fa_state(), 30.0, "d", NOW, budget=30.0)
ok("left-out bet type: singles skipped, combos still buy", [g.why(c, c["stake"]) for c in cs] == [None] * 5 + ["excluded"])
learned({"pbudget:all": 0.5}); g = E.FaShareGuard(E.fa_state(), 30.0, "d", NOW, budget=30.0)
spent, out = 0.0, []
for c in cs:
    w = g.why(c, c["stake"])
    out.append(w)
    if not w:
        g.take(c, c["stake"]); spent += c["stake"]
ok("budget share 50% of $30: what passes never exceeds the share, the rest is skipped as 'budget'", spent <= 0.5 * 30.0 + 1e-9 and "budget" in out and out[:2] == [None, None])
ok("the guard can only skip: it never adds a bet or changes a stake", set(out) <= {None, "budget"} and all(c["stake"] in (7.0, 2.0) for c in cs))
ok("the share of the budget is judged on the budget the pass uses, never a bigger one", g.bud == 30.0 and g.pb == 0.5)
learned({"pbudget:all": 0.5}); g = E.FaShareGuard(E.fa_state(), 30.0, "d", NOW)
ok("with no budget given it reads Pete's own number", g.bud == 30.0)
E.CFG["panel_budget"] = 0
try:
    E.FaShareGuard(E.fa_state(), 30.0, "d", NOW); bad = False
except ValueError:
    bad = True
ok("an unreadable budget with a learned share fails closed (the pass takes it as 'nothing approved')", bad)
E.CFG["panel_budget"] = 30.0
E._fa_update(lambda s: s["lessons"].update(vals={"excl:nba": "x"}))
try:
    E.FaShareGuard(E.fa_state(), 30.0, "d", NOW); bad = False
except ValueError:
    bad = True
ok("an unreadable saved value fails closed in the guard", bad)
reset(); learned({"excl:nba": 1})
E._fa_update(lambda s: s.update(fa_lessons=False))
src = open("wahome/engine.py").read()
ok("master switch off: the buy pass builds no guard (the learned numbers do nothing)", "if fal_on(st) else None" in src and src.count("FaShareGuard(st, v[\"cap\"]") == 2)
ok("both buy-pass branches (live and slots-only) pass the same budget to the guard", src.count("budget=float(real") == 2 or src.count("budget=float(real0") + src.count("budget=float(real.get") == 2)
ok("the config budget is read-only here: engine never assigns panel_budget from the learner",
   "CFG[\"panel_budget\"] =" not in src[src.index("def _excl_load("):src.index("def _timing_load(")] and "panel_budget" not in src[src.index("def _fal_apply("):src.index("def _fal_set(")])

# 10. Undo, Freeze, Back to start, Drift
reset(); seed(); tick(); k = [x for x in vals()]
res = E.ap_undo(NOW + 1)
ok("undo puts a left-out league back and holds it two weeks", k == ["excl:nba"] and res[0] and "excl:nba" not in vals() and lessons()["holds"]["excl:nba"] > NOW)
E.AP_REG.pop("excl")
reset(budget=30.0); seed(pls=(4, -7, -7, -7)); tick()
res = E.ap_undo(NOW + 1)
ok("undo puts the budget share back to 100% and holds it", vals().get("pbudget:all") is None and res[0] and lessons()["holds"]["pbudget:all"] > NOW)
E.AP_REG.clear(); E.AP_REG.update(ALL)
reset(); seed(); tick(); E.ap_freeze("excl", True)
ok("freeze: the whole record can be frozen and unfrozen", E.ap_freeze("excl", False)[0] and E.ap_freeze("pbudget", True)[0] and E.ap_freeze("pbudget:all", True)[0] and E.ap_freeze("excl:nba", True)[0])
reset(); learned({"excl:nba": 1, "excl:@combo": 1, "pbudget:all": 0.8}); items, err = E.ap_drift_items(E.fa_state(), NOW)
by = {x["key"]: x for x in items or []}
ok("drift: shows every moved setting with plain words", err is None and set(by) == {"excl:nba", "excl:@combo", "pbudget:all"}
   and by["pbudget:all"]["cur_text"] == "80%" and by["pbudget:all"]["dir"] == "tighter" and by["excl:nba"]["dir"] == "tighter" and by["excl:nba"]["cur_text"] == "left out of full auto's buys")
ok("drift: a reset of these would loosen them", all(x["loosens"] for x in by.values()) and all(x["resettable"] for x in by.values()))
view = E.ap_drift_view(E.fa_state(), NOW)
ok("drift view: buttons are on while the brake is quiet", view["err"] is None and view["can_reset"] and all(x["reset_ok"] for x in view["items"]))
reset(quiet=False); learned({"excl:nba": 1, "pbudget:all": 0.8}); view = E.ap_drift_view(E.fa_state(), NOW)
ok("drift view: Back to start waits for a two-week quiet brake (it loosens)", not view["can_reset"] and all("two weeks" in x["why_not"] for x in view["items"]))
reset(); learned({"excl:nba": 1, "pbudget:all": 0.8}); okc, msg = E.ap_reset("excl:nba", NOW)
ok("back to start: one league", okc and vals() == {"pbudget:all": 0.8})
okc, msg = E.ap_reset("pbudget:all", NOW)
ok("back to start: the budget share", okc and vals() == {})
reset(); learned({"excl:nba": 1, "pbudget:all": 0.8}); cautious(1); okc, msg = E.ap_reset("all", NOW)
ok("back to start while the brake is cautious: nothing loosened", vals() == {"excl:nba": 1, "pbudget:all": 0.8})
reset(); learned({"excl:nba": 1, "pbudget:all": 0.8}); E._fa_update(lambda s: s["lessons"].update(vals={"excl:nba": 1, "pbudget:all": 9})); okc, msg = E.ap_reset("all", NOW)
ok("back to start with an unreadable saved value: refused, nothing changed", okc is False and lessons()["vals"] == {"excl:nba": 1, "pbudget:all": 9})
ok("a bad key is refused", E.ap_reset("excl:mix", NOW)[0] is False and E.ap_reset("pbudget:all;x", NOW)[0] is False)

# 11. the outer limits are never written or exceeded by anything above
reset(budget=30.0); seed(leagues=("nba",), pls=(4, -7, -7, -7)); before = limits()
for i in range(4):
    tick(NOW + i * 8 * DAY)
ok("after several weekly looks Pete's bankroll, daily cap, loss limit, streak, open-bet number, Pause, master switch and budget are unchanged", limits() == before)
ok("and every learned value is inside the fence", all((k == "pbudget:all" and 0.5 <= v <= 1.0) or (k.startswith("excl:") and v in (0, 1)) for k, v in vals().items()))
ok("the fence on leagues held through the weeks", sum(1 for k, v in vals().items() if k.startswith("excl:") and not k.startswith("excl:@") and v >= 0.5) <= 2)

# 12. the card: names, status, drift group
reset(); seed(); tick()
fv = E.fal_view(E.fa_state())
ok("the card view builds with the two records", isinstance(fv, dict) and any(r.get("rec") == "excl" or "excl" in json.dumps(fv.get("recs") or fv)[:200000] for r in [{}]))
ok("drift groups: both are known (no card crash)", E.AP_DRIFT_REC_GROUP["excl"] == "picky" and E.AP_DRIFT_REC_GROUP["pbudget"] == "spend")

# 13. pacing counts the key's OWN results, never other leagues' (so "shadow first" is true for each league)
reset(); seed(days=22, first=1, leagues=("nba", "mlb", "nfl"), stake=2.0, pls={"nba": (-2.0,) * 4, "mlb": (3.0,) * 4, "nfl": (3.0,) * 4})
by, _ = E._excl_load(NOW); mine = by["excl:nba"]; every = [r for k in by for r in by[k]]
since3 = NOW - 3 * DAY
ok("(setup) the league has few new results while all leagues together have plenty",
   sum(1 for r in mine if r["k"] > since3) < 20 and sum(1 for r in every if r["k"] > since3) > 20)
ok("(setup) another league's results never count as this league's", E._ap_fresh_n("excl", mine, since3) < E.ap_pace_n("excl") <= E._ap_fresh_n("excl", every, since3))
E.AP_REG.pop("pbudget"); learned({"excl:nba": 1}, extra={"since": {"excl:nba": since3}})
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": 0}))
tick()
ok("a left-out league is not put back until its OWN new settled bets are in", vals() == {"excl:nba": 1})
E.AP_REG.clear(); E.AP_REG.update(ALL)

# 14. quarter-Kelly cap on a bet-size increase above Pete's size (the stake record, read-only on the bankroll)
def setbank(b):
    def f(s):
        s["bank"] = b
    E._fa_update(f)
setbank(300.0)
kr = [{"k": NOW - i * 3600, "d": 4.5 if i % 10 < 7 else -5.0, "s": 5.0, "m": 1.0, "day": "d"} for i in range(40)]   # 70% wins paying 0.9 per dollar: Kelly 0.367
ok("quarter-Kelly: a small increase on a big bankroll passes", E._stake_kelly_ok(kr, 1.05) is True)
ok("quarter-Kelly: an increase that puts more than a quarter of Kelly of the bankroll on one bet is refused", (setbank(50.0), E._stake_kelly_ok(kr, 1.5))[1] is False)
setbank(300.0)
def rawbank(v):                                     # write the saved file by hand, as a damaged or hand-edited file would be
    p = E._fa_path(); d = json.load(open(p)); (d.pop("bank", None) if v is None else d.update(bank=v)); json.dump(d, open(p, "w"))
rawbank(None)
miss = E._stake_kelly_ok(kr, 1.05)
rawbank("x"); bad1 = E._stake_kelly_ok(kr, 1.05)
rawbank(5.0); bad2 = E._stake_kelly_ok(kr, 1.05)
rawbank(True); bad3 = E._stake_kelly_ok(kr, 1.05)
ok("quarter-Kelly: a missing, non-numeric, boolean or out-of-range SAVED bankroll refuses (the 300 default never stands in)", miss is False and bad1 is False and bad2 is False and bad3 is False)
setbank(300.0)
ok("quarter-Kelly: no losses, a losing record, too few bets or unreadable rows refuses",
   E._stake_kelly_ok([r for r in kr if r["d"] > 0], 1.05) is False
   and E._stake_kelly_ok([dict(r, d=-1.0 if r["d"] > 0 else -5.0) for r in kr], 1.05) is False
   and E._stake_kelly_ok(kr[:5], 1.05) is False and E._stake_kelly_ok([{"k": 1}] * 20, 1.05) is False)
src = open("wahome/engine.py").read()
ok("Kelly share is p/l - (1-p)/w (0.7/1 - 0.3/0.9 = 0.3667)", abs(E._stake_kelly_numbers(kr)[0] - (0.7 - 0.3 / 0.9)) < 1e-9)
ok("the cap sits on the bet-size step (only above Pete's size, so winning back to his size is never blocked)",
   'rec != "stake" or mv["looser"] <= FAL_START["stake"] + 1e-9 or _stake_kelly_ok(rs, mv["looser"], st)' in src)

# 15. the buy pass fails closed, not open, when the guard cannot be built
i = src.index("guard = FaShareGuard(st, v[\"cap\"], _panel_day(real.get(\"at\"))")
seg = src[i:i + 900]
ok("live pass: a guard that cannot be built (corrupt value, unreadable budget) ends the pass with nothing approved, never guard=None",
   "except Exception as err:" in seg and "return None" in seg.split("except Exception as err:")[1][:200] and "guard = None" not in seg)
reset(); E.CFG["panel_budget"] = 0
try:
    E.FaShareGuard(E.fa_state(), 30.0, "d", NOW, budget=0.0); built = True
except Exception:
    built = False
ok("nothing learned: an unreadable budget still builds a no-op guard (this feature adds no new way to block all buying)", built)
E.CFG["panel_budget"] = BUDGET0

# 16. behavioural: a bet-size increase that passes the gate but is over quarter-Kelly is neither planned nor applied; the read-time clamp follows the bankroll
E.AP_REG.clear(); E.AP_REG["stake"] = FULL["stake"]
_og, _oc, _orr = E.ap_gate, E._chal_check, E._ap_real_rows
E.ap_gate = lambda *a, **k: (True, {"band": 80, "gain": 9.0, "hold_n": 20, "hold": 3.0, "ok": True}, 1.0)
E._chal_check = lambda rec, key, dirn, frm, to, ev, *a, **k: (True, ev)
kr2 = [{"k": NOW - (i + 1) * 3 * 3600, "d": 4.5 if i % 20 < 11 else -5.0, "s": 5.0, "m": 1.0, "day": "d%d" % (i // 4)} for i in range(200)]   # 55% wins paying 0.9: Kelly 0.05
E._ap_real_rows = lambda st, now, days: list(kr2)
def stake_plan():
    return [a for a in E._fal_plan(E.fa_state(), NOW)["actions"] if a["rec"] == "stake"]
reset(); learned({}); setbank(1000.0)
ok("(setup) with a big enough bankroll the stake increase IS planned (so the next test discriminates)", [a["dir"] for a in stake_plan()] == ["looser"])
plan_ok = E._fal_plan(E.fa_state(), NOW)
setbank(300.0)
ok("over quarter-Kelly on the saved bankroll: the same increase is not planned", stake_plan() == [])
E._fa_update(lambda s: E._fal_apply(s, plan_ok, NOW))
ok("and a plan made earlier is re-checked when it is written: not written", "stake_mult" not in vals())
setbank(1000.0)
E._fa_update(lambda s: E._fal_apply(s, plan_ok, NOW))
ok("with room it is written, and the Kelly numbers it was judged on are saved for the read side", abs(vals().get("stake_mult", 0) - 1.05) < 1e-9 and "f" in (lessons().get("kelly") or {}))
st = E.fa_state()
ok("read side: the bigger size stands while it fits a quarter of Kelly", abs(E.ap_stake_mult(st) - 1.05) < 1e-9)
setbank(300.0)
ok("read side: if the saved bankroll later drops it falls back to Pete's size, never above", E.ap_stake_mult(E.fa_state()) == 1.0)
rawbank(None)
ok("read side: an unreadable saved bankroll also falls back to Pete's size", E.ap_stake_mult(E.fa_state()) == 1.0)
setbank(1000.0)
E._ap_real_rows = lambda st, now, days: (_ for _ in ()).throw(RuntimeError("unreadable"))
reset(); learned({}); setbank(1000.0)
E._fa_update(lambda s: E._fal_apply(s, plan_ok, NOW))
ok("write re-check with unreadable bets: no increase", "stake_mult" not in vals())
E.ap_gate, E._chal_check, E._ap_real_rows = _og, _oc, _orr

# 17. cross-blocks: excl and stake (and capuse) never move in the same week; both directions
ok("excl and stake/capuse block each other", all(o in E.AP_EXCL["excl"] for o in ("stake", "capuse")) and "excl" in E.AP_EXCL["stake"] and "excl" in E.AP_EXCL["capuse"])
E.AP_REG.clear(); E.AP_REG["stake"] = FULL["stake"]; E.AP_REG["excl"] = ALL["excl"]
E.ap_gate = lambda rec, key, rs, passes, cur, new, since=0: _og(rec, key, rs, passes, cur, new, since) if rec == "excl" else (True, {"band": 80, "gain": 9.0, "hold_n": 20, "hold": 3.0, "ok": True}, 1.0)
E._chal_check = lambda rec, key, dirn, frm, to, ev, *a, **k: (True, ev)
E._ap_real_rows = lambda st, now, days: list(kr2)
reset(); seed(**GOOD); learned({"excl:nba": 1}); setbank(1000.0); tick()
both = {a for a in ("excl", "stake") if a in (lessons().get("steps") or {})}
ok("excl put-back and a stake increase wanted in the same look: only one lands that week", len(both) == 1, both)
reset(); seed(**GOOD); learned({"excl:nba": 1}); setbank(1000.0)
E._fa_update(lambda s: s["lessons"].setdefault("steps", {}).update(stake=round(NOW - DAY))); tick()
ok("a stake step yesterday (not yet judged on its own new bets) holds the league put-back", vals().get("excl:nba") == 1)
E.ap_gate, E._chal_check, E._ap_real_rows = _og, _oc, _orr
E.AP_REG.clear(); E.AP_REG.update(ALL)

# 18. a paced loosening never gets the thin-paper relax; a tightening does (so the test can tell)
_conf = E.ap_chal_confirm
E.ap_chal_confirm = lambda *a, **k: (False, {"why": "thin", "net": 1.0, "days": 3, "rec_days": 99, "newest_at": NOW})
LTH = {"first": NOW - 40 * DAY, "last": NOW - DAY}
v0 = []
okt, _ = E._chal_check("excl", "excl:nba", "tighter", 0, 1, {"band": 80}, NOW, E.fa_state(), v0, {"chalthin": {E._chal_tkey("excl:nba", "tighter"): LTH}})
v1 = []
okl, _ = E._chal_check("excl", "excl:nba", "looser", 1, 0, {"band": 80}, NOW, E.fa_state(), v1, {"chalthin": {E._chal_tkey("excl:nba", "looser"): LTH}})
v2 = []
okp, _ = E._chal_check("pbudget", "pbudget:all", "looser", 0.9, 0.95, {"band": 80}, NOW, E.fa_state(), v2, {"chalthin": {E._chal_tkey("pbudget:all", "looser"): LTH}})
v3 = []
oks, _ = E._chal_check("share", "share:nba", "looser", 0.8, 0.85, {"band": 80}, NOW, E.fa_state(), v3, {"chalthin": {E._chal_tkey("share:nba", "looser"): LTH}})
ok("thin-paper relax: leaving a league out may use it, putting back / giving budget back never does (a plain share still can)", okt is True and okl is False and okp is False and oks is True and v1 and v2)
E.ap_chal_confirm = _conf

# 19. missing move time: a learned value with no 'since' is never given back (fail closed)
ok("a learned value with no recorded move time reads as unreadable (a loosening fails closed), a never-moved one is fine",
   E._ap_since_ok({"vals": {"excl:nba": 1}, "since": {}}, "excl:nba") is False and E._ap_since_ok({"vals": {}, "since": {}}, "excl:nba") is True)
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"]["since"].pop("excl:nba", None)); tick()
ok("tick: a left-out league with no recorded move time is not put back", vals() == {"excl:nba": 1})
E._fa_update(lambda s: E._fal_apply(s, {"actions": [{"do": "step", "rec": "excl", "key": "excl:nba", "from": 1, "to": 0, "dir": "looser", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}], "status": {}}, NOW))
ok("write: the same", vals() == {"excl:nba": 1})


# 20. pbudget: the live guard is effective when Pete's budget is above the (possibly cap-scaled) day; the colon key rolls back cleanly
E.CFG["panel_budget"] = 100.0
reset(budget=100.0); learned({"pbudget:all": 0.5})
gb = E.FaShareGuard(E.fa_state(), 30.0, "d", NOW, budget=100.0)       # the cap (30) is far below Pete's budget (100): the share is of the 30
spent, out = 0.0, []
for c in cs:
    w = gb.why(c, c["stake"])
    out.append(w)
    if not w:
        gb.take(c, c["stake"]); spent += c["stake"]
ok("budget above the cap: the share still bites (50% of the room it can really use), not of the bigger number", "budget" in out and spent <= 0.5 * 30.0 + 1e-9, (out, spent))
ok("the pbudget key is the colon form, so an older version skips it on rollback and this one reads it", E._fal_unknown_key("pbudget:all") is False and E._fal_split("pbudget:all") == ("pbudget", "all")
   and E._fal_unknown_key("pbudget_mult") is False)
_old = set(E._FAL_KNOWN_RECS); E._FAL_KNOWN_RECS = _old - {"pbudget"}
ok("simulated older version (does not know pbudget): the colon key is an unknown key, ignored not applied", E._fal_unknown_key("pbudget:all") is True)
E._FAL_KNOWN_RECS = _old
E.CFG["panel_budget"] = 0

# 21. loosening limits shared with #189: one unjudged loosening at a time, and the daily loosening count (loosenlog)
Lk = {"last": {"pbudget": {"from": 0.9, "to": 0.95, "judged": False}}}
ok("one unjudged loosening at a time: a put-back waits while another setting's raise is unjudged; a judged one does not hold it",
   E._ap_loose_busy(Lk, "excl") is True and E._ap_loose_busy({"last": {"pbudget": {"from": 0.9, "to": 0.95, "judged": True}}}, "excl") is False
   and E._ap_loose_busy(Lk, "pbudget") is False)
ok("daily loosening count reads loosenlog, an unreadable stamp fails closed",
   E._ap_loose_n({"loosenlog": [NOW - 3600, NOW - 7200]}, NOW) == 2 and E._ap_loose_n({"loosenlog": ["x"]}, NOW) is None)
ok("the day max is #189's AP_LOOSE_DAY_MAX", E.AP_LOOSE_DAY_MAX == 2)
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"].update(loosenlog=[round(NOW - 3600), round(NOW - 7200)])); tick()
ok("two loosenings already today: a put-back waits for tomorrow", vals() == {"excl:nba": 1})
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"].update(last={"pbudget": {"from": 0.9, "to": 0.95, "judged": False, "at": round(NOW - DAY)}})); tick()
ok("an unjudged loosening elsewhere: a put-back waits", vals() == {"excl:nba": 1})

# 22. 'kept' only after the setting's OWN pace of fresh bets; the gate runs on the fresh window; pbudget paced the same way
reset(); seed(**GOOD); learned({"excl:nba": 1}); tick()
ok("(setup) the put-back landed", "excl:nba" not in vals() and (lessons().get("last") or {}).get("excl", {}).get("judged") is not True)
seed(days=1, first=-1, **GOOD); tick(NOW + 2 * DAY)
ok("a put-back is not 'kept' on 3 or 4 new bets (it waits for its own pace)", (lessons().get("last") or {}).get("excl", {}).get("judged") is not True and "excl:nba" not in vals())
seed(days=10, first=-12, **GOOD); tick(NOW + 14 * DAY)
ok("after its own pace of fresh bets it is judged and kept", (lessons().get("last") or {}).get("excl", {}).get("judged") is True and "excl:nba" not in vals())
reset(); seed(days=22, first=13, pls=(4,) * 4); seed(days=12, first=1, pls=(-4,) * 4); learned({"excl:nba": 1}, since=NOW - 12.5 * DAY); tick()
ok("the fresh bets lose (the older ones won): the put-back is refused even with the pace met", vals() == {"excl:nba": 1} and not steps())

E.AP_REG.pop("excl")
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}, since=NOW - 3 * DAY); tick()
ok("pbudget give-back waits for its own fresh bets (3 days is not enough)", abs(vals().get("pbudget:all", 0) - 0.9) < 1e-9 and not steps())
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9})
ok("(control) with the pace met the same give-back does step", stepped() and abs(vals().get("pbudget:all", 0) - 0.95) < 1e-9)
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9}); E._fa_update(lambda s: s["lessons"]["since"].pop("pbudget:all", None)); tick()
ok("pbudget with no readable last-step time: no give-back", abs(vals().get("pbudget:all", 0) - 0.9) < 1e-9 and not steps())
E.AP_REG.clear(); E.AP_REG.update(ALL)
