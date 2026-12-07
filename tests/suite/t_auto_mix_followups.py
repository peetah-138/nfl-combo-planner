# CHECK: group=engine
# Money-gate follow-ups to the auto-size / league-exclusion work (#196). Everything here only makes loosening MORE careful or a put-back
# FASTER; no new automatic money movement:
#   1. a saved Kelly number goes stale: the bet-size multiple above Pete's size is held to numbers re-measured on settled bets once a pace of
#      new ones came in (or the saved time is unreadable), and it can only come DOWN, never up
#   2. a brake that fires after a loosening puts back the left-out-league and budget loosenings at once, like it already did for size / cap use
#   3. the "enough bets to leave a league out" count uses the same bets (after the key's last step) the bootstrap resamples
#   4. the autopilot's one-loosening-at-a-time lock and the loss guards' one-trial-per-league lock see each other (loosening only; a
#      tightening, an undo or a put-back is never held), and an unreadable state of the other side reads as busy
#   5. mutant-sensitive tests: the Bonferroni divisor near its edge, the old Kelly formula where it differs, the quiet-brake check at the
#      look only and at the write only
# The outer limits (bankroll, daily cap, loss limit, streak limit, max open, Pause, master switch) are never written. Kalshi is fake; numbers are fake.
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
KEEP = ("excl", "pbudget", "stake")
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
    """Practice panel history, one day per age in [first, first+days). Per day: an NHL single and, per league in `leagues`, four
    combos of `stake`. `pls` is a list of four results, a function of the day's age giving them, or a dict league -> four results. The day totals the live cap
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




GOOD = dict(pls=(4, 4, 4, 4))
GB = dict(pls=(4, 4, 4, 4), stake=6.5)


def setbank(b):
    def f(s):
        s["bank"] = b
    E._fa_update(f)


KF = os.path.join(E.HERE, "knobs196.json")
E.KNOBS_FILE = KF


def knobs(raw=None, groups=None):
    """Write the loss guards' saved file by hand (raw text = a damaged one); None and no groups = no file at all."""
    try:
        os.remove(KF)
    except OSError:
        pass
    if raw is not None:
        open(KF, "w").write(raw)
    elif groups is not None:
        json.dump({"groups": groups}, open(KF, "w"))


OPEN_T = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW - 3600}}}
DONE_T = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW - 3600, "done": "kept"}}}
ST = {"do": "step", "ev": {"band": 80, "gain": 9.0, "hold_n": 0, "hold": 0.0}, "lb": 1.0, "borrow": False, "stale": False}


def write(rec, key, a, b, dirn):
    E._fa_update(lambda s: E._fal_apply(s, {"actions": [dict(ST, rec=rec, key=key, **{"from": a, "to": b, "dir": dirn})], "status": {}}, NOW))


# 23. leaving a league out is a TIGHTENING and is never paced: the bar is the 60 bets (all of them) and the bootstrap, as before #196
_ex = E._excl_passes
LOSE = lambda n, t0: [{"k": t0 - i * 3600, "d": -1.0, "s": 3.0, "day": "d%d" % (i // 4), "base": 30.0} for i in range(n)]
ok("(control) 60 clearly losing bets leave it out", E._excl_out_ok("excl:nba", LOSE(60, NOW), _ex, 0, 1, 0))
ok("59 bets do not", not E._excl_out_ok("excl:nba", LOSE(59, NOW), _ex, 0, 1, 0))
old = LOSE(40, NOW - 30 * DAY)
ok("older bets still count toward the 60 after the key's last step (a tightening is never paced by a fresh-bet count)", E._excl_out_ok("excl:nba", old + LOSE(30, NOW), _ex, 0, 1, NOW - 20 * DAY))
ok("an unreadable row or move fails closed (skip-only)", not E._excl_out_ok("excl:nba", [{"k": NOW}] * 70, _ex, 0, 1, 0) and not E._excl_out_ok("excl:nba", None, _ex, 0, 1, 0))

# 24. item 5: the Bonferroni divisor, tested near its edge (not only at the 60-bet bar)
def mild(n, losers):      # n bets, `losers` of every 10 lose a dollar and the rest win a dollar: a weak, noisy league
    return [{"k": NOW - i * 3600, "d": (-1.0 if i % 10 < losers else 1.0), "s": 3.0, "day": "d%d" % (i // 4), "base": 30.0} for i in range(n)]
edge = []
for n in range(60, 141, 4):
    for lo in (5, 6, 7):
        rs = mild(n, lo)
        ds = E._fal_ds(rs, _ex, 0, 1)
        plain = E._guard_bootstrap(ds, 0, "fal:excl:nba:0>1:out") > 0
        corr = E._guard_bootstrap(ds, 0, "fal:excl:nba:0>1:out", pct=E.GUARD_BOOT["pct"] / E.FAL_EXCL["tests"]) > 0
        edge.append((n, lo, plain, corr, E._excl_out_ok("excl:nba", rs, _ex, 0, 1, 0)))
ok("the leave-out test is exactly the corrected bootstrap (5% / 10) on every one of those cases", all(e[4] == e[3] for e in edge))
ok("(sensitivity) cases exist where the plain 5% bootstrap passes and the corrected one does not: dropping the divisor would leave leagues out wrongly", any(e[2] and not e[3] for e in edge), [e for e in edge if e[2] != e[3]][:3])
ok("(sensitivity) and cases the corrected one still passes, so it is not simply 'never'", any(e[3] for e in edge))
ok("the divisor is the number of retests per look (10)", E.FAL_EXCL["tests"] == 10)

# 25. item 5: the old Kelly formula (p - (1-p)*l/w) put back is caught where the two formulas disagree (a loss of l != 1 per dollar)
kl = [{"k": NOW - i * 3600, "d": 4.5 if i % 20 < 11 else -2.5, "s": 5.0, "m": 1.0, "day": "d"} for i in range(40)]   # 55% win 0.9, 45% lose 0.5 per dollar
p_, w_, l_ = 0.55, 0.9, 0.5
new_f, old_f = p_ / l_ - (1 - p_) / w_, p_ - (1 - p_) * l_ / w_
kn = E._stake_kelly_numbers(kl)
ok("Kelly share is p/l - (1-p)/w when a loss is not a whole dollar (0.6, where the old formula gave 0.3)", kn is not None and abs(kn[0] - new_f) < 1e-9 and abs(new_f - old_f) > 0.25, (kn, new_f, old_f))
ok("a size that sits between a quarter of the two (0.075 < 2.0 * 5 / 100 = 0.10 <= 0.15) fits the right formula and would not fit the old one",
   E._stake_kelly_fits(kn, 2.0, 100.0) is True and 2.0 * kn[1] / 100.0 > 0.25 * old_f)
setbank(100.0)
ok("through the public check too", E._stake_kelly_ok(kl, 2.0) is True and E._stake_kelly_ok(kl, 3.5) is False)
setbank(300.0)

# 26. item 1: a saved Kelly number goes stale; the bet-size multiple only ever comes DOWN, never up
E.AP_REG.clear(); E.AP_REG["stake"] = FULL["stake"]
_og, _oc, _orr = E.ap_gate, E._chal_check, E._ap_real_rows
kr2 = [{"k": NOW - (i + 1) * 3 * 3600, "d": 4.5 if i % 20 < 11 else -5.0, "s": 5.0, "m": 1.0, "day": "d%d" % (i // 4)} for i in range(200)]   # 55% win 0.9, loss 1.0: Kelly 0.05
kbig = [dict(r, d=4.5 if i % 20 < 18 else -5.0) for i, r in enumerate(kr2)]                                                                       # a much better record now
E._ap_real_rows = lambda st, now, days: list(kr2)


def saved(f=0.3667, at=NOW - 3600, base=5.0, mult=1.05):
    reset(); learned({"stake_mult": mult}, extra={"kelly": {"f": f, "base": base, "at": at}}); setbank(300.0)


def mult(level=0):
    E._STAKE_CAP_CACHE.clear()          # (#197) the live answer is kept for a minute; each check here changes the bets under it
    return E.ap_stake_mult(E.fa_state(), level)


saved(at=NOW - 3600)
ok("(setup) saved numbers a pace of bets old or newer still stand: the multiple is the saved one", abs(mult() - 1.05) < 1e-9)
saved(at=NOW - 30 * DAY)
ok("saved a month ago, with a pace of new settled bets since: re-measured on those bets (Kelly 0.05 on that bankroll cannot carry 1.05) so it comes down to Pete's size", mult() == 1.0)
saved(at=None)
E._fa_update(lambda s: s["lessons"]["kelly"].pop("at"))
ok("no saved time: re-measured, not trusted", mult() == 1.0)
for bad_at in ("x", True, float("nan"), NOW + 10 * DAY, 0):
    saved(at=bad_at)
    ok(f"an unreadable or future saved time ({bad_at!r}) is stale: re-measured", mult() == 1.0)
saved(at=0); E._ap_real_rows = lambda st, now, days: list(kr2)[:5]
ok("a saved time of 0 is no time at all: stale, and with too few bets to re-measure it is Pete's size (never trusted as 'saved at the very start')", mult() == 1.0)
PACE = E.ap_pace_n("stake")
saved(at=NOW - 7 * DAY); E._ap_real_rows = lambda st, now, days: list(kr2)[:PACE - 1]
ok("one bet short of the pace since it was saved: the saved numbers still stand", abs(mult() - 1.05) < 1e-9)
saved(at=NOW - 7 * DAY); E._ap_real_rows = lambda st, now, days: list(kr2)[:PACE]
ok("exactly the pace of new bets since: re-measured (Kelly 0.05 cannot carry 1.05)", mult() == 1.0)
E._ap_real_rows = lambda st, now, days: list(kr2)
saved(at=NOW - 30 * DAY); E._ap_real_rows = lambda st, now, days: (_ for _ in ()).throw(RuntimeError("unreadable"))
ok("stale and the settled bets cannot be read: Pete's size", mult() == 1.0)
E._ap_real_rows = lambda st, now, days: list(kbig)
saved(at=NOW - 30 * DAY)
ok("a much better record now never RAISES it: the saved multiple is the most it can be (capped by what it was written at)", abs(mult() - 1.05) < 1e-9)
saved(f=0.0001, at=NOW - 30 * DAY)
ok("saved numbers that no longer fit are still refused even if the fresh ones are great (the saved check is never loosened by a re-measure)", mult() == 1.0)
E._ap_real_rows = lambda st, now, days: list(kr2)
saved(at=NOW - 3600); E._ap_real_rows = lambda st, now, days: list(kr2)[:5]
ok("saved recently and too few settled bets to re-measure: the saved numbers stand (and never go up)", abs(mult() - 1.05) < 1e-9)
saved(at=NOW - 30 * DAY); setbank(300.0)
E._ap_real_rows = lambda st, now, days: [dict(r, d=-1.0) for r in kr2]
ok("stale and the fresh bets show no edge: Pete's size", mult() == 1.0)
E._ap_real_rows = lambda st, now, days: list(kr2)
setbank(1000.0); saved(at=NOW - 30 * DAY); setbank(1000.0)
f2 = E.ap_stake_mult(E.fa_state())
ok("stale but a big bankroll: the re-measured Kelly still carries 1.05, and it stays exactly the saved multiple", abs(f2 - 1.05) < 1e-9)
ok("while the soft brake is cautious it is never above 1", mult(1) <= 1.0 and E.ap_stake_mult(E.fa_state(), 1) <= 1.0)
E.AP_REG.clear(); E.AP_REG.update(FULL)
E.ap_gate, E._chal_check, E._ap_real_rows = _og, _oc, _orr

# 27. item 2: a brake that fires AFTER a loosening puts the left-out-league and budget loosenings back at once (not only size / cap use)
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})


# excl: the league was put back in (0) after being out (1); then the brake fired. It must go out again at once.
seed(**GOOD)
reset(); seed(**GOOD)
E._fa_update(lambda s: s["lessons"].update(vals={}, since={"excl:nba": NOW - 2 * DAY}, last={"excl": {"key": "excl:nba", "from": 1, "to": 0, "at": NOW - 2 * DAY, "judged": False}}, cq={"first": NOW - 40 * DAY, "last": NOW - 3600}))
tick()
ok("excl: the brake fired after the league was put back: it is left out again at once", vals().get("excl:nba") == 1, (vals(), lessons().get("last")))
reset(); seed(**GOOD)
E._fa_update(lambda s: s["lessons"].update(vals={}, since={"excl:nba": NOW - 2 * DAY}, last={"excl": {"key": "excl:nba", "from": 1, "to": 0, "at": NOW - 2 * DAY, "judged": False}}, cq={"first": NOW - 40 * DAY, "last": NOW - 3 * DAY}))
tick()
ok("(control) the brake fired BEFORE the put-back: nothing is reverted", "excl:nba" not in vals())
reset(budget=30.0); seed(**GB)
E._fa_update(lambda s: s["lessons"].update(vals={"pbudget:all": 0.95}, since={"pbudget:all": NOW - 2 * DAY}, last={"pbudget": {"key": "pbudget:all", "from": 0.9, "to": 0.95, "at": NOW - 2 * DAY, "judged": False}}, cq={"first": NOW - 40 * DAY, "last": NOW - 3600}))
tick()
ok("pbudget: the brake fired after the budget share was raised: it goes back to where it was at once", abs(vals().get("pbudget:all", 0) - 0.9) < 1e-9, (vals(), lessons().get("last")))
E.AP_REG.clear(); E.AP_REG.update(FULL)

# 28. item 5: the quiet-brake check is needed at the LOOK and again at the WRITE (each killed on its own)
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})
reset(); seed(**GOOD); learned({"excl:nba": 1})
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 3600}))
ok("LOOK: the brake fired an hour ago: a put-back is not even planned", not any(a["rec"] == "excl" and a["dir"] == "looser" for a in E._fal_plan(E.fa_state(), NOW)["actions"]))
reset(); seed(**GOOD); learned({"excl:nba": 1})
plan = E._fal_plan(E.fa_state(), NOW)
ok("(setup) while quiet the same put-back is planned", any(a["rec"] == "excl" and a["dir"] == "looser" for a in plan["actions"]))
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 60}))
E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
ok("WRITE: the brake fired between the look and the write: the put-back is not written", vals() == {"excl:nba": 1})
E.AP_REG.pop("excl")
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9})
plan = E._fal_plan(E.fa_state(), NOW)
ok("(setup) while quiet the budget give-back is planned", any(a["rec"] == "pbudget" and a["dir"] == "looser" for a in plan["actions"]))
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 60}))
E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
ok("WRITE (pbudget): the brake fired between the look and the write: the give-back is not written", abs(vals().get("pbudget:all", 0) - 0.9) < 1e-9)
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9})
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 60}))
ok("LOOK (pbudget): the brake fired a minute ago: the give-back is not planned", not any(a["rec"] == "pbudget" and a["dir"] == "looser" for a in E._fal_plan(E.fa_state(), NOW)["actions"]))
reset(budget=30.0); seed(**GB); learned({"pbudget:all": 0.9})
E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
ok("(control, pbudget) with the brake quiet the same plan IS written", abs(vals().get("pbudget:all", 0) - 0.95) < 1e-9)
E.AP_REG.clear(); E.AP_REG.update(FULL)

# 29. item 4: the two loosening locks see each other (loosening only), and unreadable state reads as busy
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})
knobs()
ok("no loss-guard file: not busy", E._lgu_trial_open() is False)
knobs(groups=OPEN_T)
ok("a loss-guard loosening still being watched: busy", E._lgu_trial_open() is True)
knobs(groups=DONE_T)
ok("a finished one (kept / reverted / gone) does not hold anything", E._lgu_trial_open() is False)
knobs(groups={"nba": {"n": 3}})
ok("a group with no trial: not busy", E._lgu_trial_open() is False)
for nm, raw in (("damaged text", "{not json"), ("not an object", "[1]"), ("groups not an object", json.dumps({"groups": [1]})),
                ("a group that is not an object", json.dumps({"groups": {"nba": 5}})), ("a trial that is not an object", json.dumps({"groups": {"nba": {"lgu": "x"}}}))):
    knobs(raw=raw)
    ok(f"unreadable ({nm}): busy (fail closed)", E._lgu_trial_open() is True)
knobs(groups=OPEN_T)
ok("the autopilot's lock now reads the loss guards' trial: an open one makes it busy for any setting", E._ap_loose_busy({"last": {}}, "excl") is True and E._ap_loose_busy({"last": {}}, "pbudget") is True)
knobs(groups=DONE_T)
ok("...and a finished one does not", E._ap_loose_busy({"last": {}}, "excl") is False)
knobs()
ok("(control) the old rule is unchanged: another setting's unjudged raise holds it, a judged one does not",
   E._ap_loose_busy({"last": {"pbudget": {"from": 0.9, "to": 0.95, "judged": False}}}, "excl") is True
   and E._ap_loose_busy({"last": {"pbudget": {"from": 0.9, "to": 0.95, "judged": True}}}, "excl") is False and E._ap_loose_busy({"last": "x"}, "excl") is True)
# behaviour: an open loss-guard trial holds an autopilot LOOSENING (look and write) but never a tightening
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=OPEN_T); tick()
ok("an open loss-guard trial: a put-back waits", vals() == {"excl:nba": 1} and not steps())
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(raw="{broken"); tick()
ok("an unreadable loss-guard file: a put-back waits", vals() == {"excl:nba": 1} and not steps())
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=DONE_T)
ok("(control) with only a finished trial the put-back goes ahead", stepped() and "excl:nba" not in vals())
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs()
plan = E._fal_plan(E.fa_state(), NOW)
knobs(groups=OPEN_T); E._fa_update(lambda s: E._fal_apply(s, plan, NOW))
ok("WRITE: a loss-guard trial that opened after the look stops the put-back from being written", vals() == {"excl:nba": 1})
reset(); seed(); knobs(groups=OPEN_T)
ok("a TIGHTENING (leaving a losing league out) is never held by it", stepped() and vals() == {"excl:nba": 1})
reset(budget=30.0); knobs(groups=OPEN_T); write("pbudget", "pbudget:all", 1.0, 0.9, "tighter")
ok("WRITE: a tightening is written with a trial open", abs(vals().get("pbudget:all", 0) - 0.9) < 1e-9)
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=OPEN_T)
E._fa_update(lambda s: s["lessons"].update(last={"excl": {"key": "excl:nba", "from": 0, "to": 1, "at": NOW - 3600, "judged": False}}))
E._fa_update(lambda s: s["lessons"].update(cq={"first": NOW - 40 * DAY, "last": NOW - 60}))
tick()
ok("a revert (the brake fired after a tightening) is never held by it", vals().get("excl:nba") == 1)
E.AP_REG.clear(); E.AP_REG.update(FULL)

# 30. item 4, the other direction: an unjudged autopilot loosening holds a loss-guard loosening (and only a loosening)
GOODEV = {"ok": True, "checks": {"older_pick": True, "newest_agree": True, "net": True, "bootstrap": True, "sample": True}}
CTL = {"paused": False, "frozen": set(), "holds": {}, "why": ""}
fa_p = E._fa_path()


def fal_file(last=None, raw=None):
    try:
        os.remove(fa_p)
    except OSError:
        pass
    if raw is not None:
        open(fa_p, "w").write(raw)
    elif last is not None:
        json.dump({"on": True, "lessons": {"last": last}}, open(fa_p, "w"))


UNJ = {"excl": {"key": "excl:nba", "from": 1, "to": 0, "at": NOW - 3600, "judged": False}}
knobs()
fal_file()
ok("no autopilot file: not busy", E._fal_loosening_open() is False)
fal_file(last=UNJ)
ok("an autopilot loosening not judged yet: busy", E._fal_loosening_open() is True)
fal_file(last={"excl": dict(UNJ["excl"], judged=True)})
ok("a judged one: not busy", E._fal_loosening_open() is False)
fal_file(last={"excl": dict(UNJ["excl"], reverted=True)})
ok("a reverted one: not busy", E._fal_loosening_open() is False)
fal_file(last={"excl": {"key": "excl:nba", "from": 0, "to": 1, "at": NOW - 3600, "judged": False}})
ok("an unjudged TIGHTENING does not count", E._fal_loosening_open() is False)
for nm, raw in (("damaged text", "{no"), ("not an object", "[]"), ("lessons not an object", json.dumps({"lessons": 5})), ("last not an object", json.dumps({"lessons": {"last": [1]}}))):
    fal_file(raw=raw)
    ok(f"unreadable autopilot file ({nm}): busy (fail closed)", E._fal_loosening_open() is True)
fal_file(last=UNJ)
ok("lg_unlock: held while an autopilot loosening is unjudged", E.lg_unlock("sl_drop", 0.20, 0.15, GOODEV, False, CTL, "nba")[0] is False and "autopilot" in E.lg_unlock("sl_drop", 0.20, 0.15, GOODEV, False, CTL, "nba")[1])
fal_file(raw="{no")
ok("lg_unlock: held when the autopilot file cannot be read", E.lg_unlock("sl_drop", 0.20, 0.15, GOODEV, False, CTL, "nba")[0] is False)
fal_file()
ok("(control) lg_unlock: with nothing unjudged the same step unlocks", E.lg_unlock("sl_drop", 0.20, 0.15, GOODEV, False, CTL, "nba")[0] is True)
fal_file(last=UNJ)
ok("lg_unlock: a TIGHTENING is not a loosening and is never asked this question (unchanged answer)", E.lg_unlock("sl_drop", 0.15, 0.20, GOODEV, False, CTL, "nba")[0] is False and "not a loosening" in E.lg_unlock("sl_drop", 0.15, 0.20, GOODEV, False, CTL, "nba")[1])
ge = {"last": [{"knob": "sl_drop", "from": 0.20, "to": 0.15, "status": "stepped"}]}
ok("write time: a new loss-guard loosening is blocked while an autopilot loosening is unjudged", E._knob_put_blocked("nba", ge, CTL, False, NOW) is True)
gt = {"last": [{"knob": "sl_drop", "from": 0.15, "to": 0.20, "status": "stepped"}]}
ok("write time: a tightening or a revert is never blocked by it", E._knob_put_blocked("nba", gt, CTL, False, NOW) is False)
fal_file()
ok("write time: with nothing unjudged the loosening is not blocked by this", E._knob_put_blocked("nba", ge, CTL, False, NOW) is False)

note = lambda: ((lessons().get("status") or {}).get("excl") or {}).get("note", "")


# 31. a loss-guard trial that nobody can judge does not hold autopilot's loosening forever; a fresh real one still does; each has its own words
AGED = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW - 20 * DAY}}}
NEARLY = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW - 13 * DAY}}}
NOAT = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15}}}
FUT = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW + 30 * DAY}}}
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})
knobs(groups=AGED)
ok("a trial past 14 days (guard frozen, league out of season, results unreadable) stops holding autopilot", E._lgu_trial_state() is None and E._ap_loose_busy({"last": {}}, "excl") is False)
knobs(groups=NEARLY)
ok("a 13-day-old trial still holds it", E._lgu_trial_state() == "open")
knobs(groups=NOAT)
ok("a trial with no readable start time holds it (fail closed)", E._lgu_trial_state() == "open")
knobs(groups=FUT)
ok("a start time more than a day in the future is corrupt: unreadable (still blocks, fails closed; #197)", E._lgu_trial_state() == "bad")
knobs(groups=dict(AGED, mlb=OPEN_T["nba"]))
ok("one aged-out trial does not hide a real one in another league", E._lgu_trial_state() == "open")
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=AGED)
ok("behaviour: with only an aged-out trial the put-back goes ahead", stepped() and "excl:nba" not in vals())
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=OPEN_T); tick()
ok("a fresh real trial: the card says it is waiting for a loss-guard loosening", "loss-guard" in note() and "can't be read" not in note(), note())
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(raw="{broken"); tick()
ok("an unreadable loss-guard file still holds it and says so in its own words", vals() == {"excl:nba": 1} and "can't be read" in note() and "loss guards" in note(), note())
reset(); seed(**GOOD); learned({"excl:nba": 1}); E._fa_update(lambda s: s["lessons"].update(last={"pbudget": {"key": "pbudget:all", "from": 0.9, "to": 0.95, "at": round(NOW - DAY), "judged": False}})); knobs(); tick()
ok("another autopilot setting's trial keeps the original words", "only one loosening at a time" in note(), note())
fal_file(last=UNJ)
ok("(control) an unjudged autopilot loosening holds the loss guards while full auto is on", E._fal_loosening_open() is True)
json.dump({"on": False, "lessons": {"last": UNJ}}, open(fa_p, "w"))
ok("with full auto off nothing of autopilot is being judged: it holds nothing", E._fal_loosening_open() is False)
fal_file(last=UNJ)
ge2 = {"last": [{"knob": "sl_drop", "from": 0.20, "to": 0.15, "status": "stepped"}]}
ok("write time: the autopilot lock alone is what holds it (fal=False lets it through) so the run can say so", E._knob_put_blocked("nba", ge2, CTL, False, NOW) is True and E._knob_put_blocked("nba", ge2, CTL, False, NOW, fal=False) is False and E._knob_put_fal_held(ge2) is True)
E.AP_REG.clear(); E.AP_REG.update(FULL)
