# CHECK: group=engine
# Follow-ups to #994 (issue #197). Everything here only makes things MORE careful, faster or clearer; no new automatic money movement:
#   1. a loss-guard trial whose start time is more than a day in the future is a corrupt value: 'bad' (unreadable), not an endless 'open'
#   2. the Kelly re-measure behind ap_stake_mult is kept for about a minute (no extra scans of the panel table) with identical answers
#   3. the Kelly re-measure counts the recent bets as well as the whole window, and the LOWER of the two wins (never higher than before)
#   (a bet settling under the remembered answer is seen at once: every panel write empties the memory)
#   4. a fading-edge ("decay") mark on a LOOSENING step no longer gives it the week-long watch (only a tightening keeps that)
# The brake-after-put-back check for excl and pbudget is already covered end to end in t_auto_mix_followups.py (section 27).
# Kalshi is fake; numbers are fake.
import os, time, tempfile, json, importlib.util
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
def learned(v, since=NOW - 30 * DAY, extra=None):
    def f(s):
        L = s.setdefault("lessons", {})
        L["vals"], L["since"] = dict(v), {k: since for k in v}
        L.update(extra or {})
    E._fa_update(f)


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


GOOD = dict(pls=(4, 4, 4, 4))
FAR = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW + 30 * DAY}}}
SOON = {"nba": {"lgu": {"knob": "sl_drop", "from": 0.2, "to": 0.15, "at": NOW + 3600}}}
note = lambda: ((lessons().get("status") or {}).get("excl") or {}).get("note", "")

# 1. a start time more than a day ahead is corrupt: unreadable ("bad"), still blocking, and the card says so
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})
knobs(groups=FAR)
ok("a start 30 days ahead reads as unreadable, not open", E._lgu_trial_state() == "bad")
ok("...and it still blocks autopilot's loosening (fails closed)", E._lgu_trial_open() is True and E._ap_loose_busy({"last": {}}, "excl") is True)
knobs(groups={"nba": {"lgu": {"knob": "sl_drop", "at": NOW + 2 * DAY}}})
ok("two days ahead is corrupt too", E._lgu_trial_state() == "bad")
knobs(groups=SOON)
ok("(control) an hour ahead (a small clock difference) is still an ordinary open trial", E._lgu_trial_state() == "open")
knobs(groups=dict(OPEN_T, mlb=FAR["nba"]))
ok("one corrupt start time is not hidden by a real open trial in another league", E._lgu_trial_state() == "bad")
knobs(groups=dict(DONE_T, mlb={"lgu": dict(FAR["nba"]["lgu"], done="kept")}))
ok("a finished trial is never read for its start time", E._lgu_trial_state() is None)
reset(); seed(**GOOD); learned({"excl:nba": 1}); knobs(groups=FAR); tick()
ok("behaviour: the put-back waits, with the unreadable-saved-numbers wording", vals() == {"excl:nba": 1} and "can't be read" in note(), (vals(), note()))
E.AP_REG.clear(); E.AP_REG.update(FULL)

# 2 + 3. the Kelly re-measure: one scan per minute, identical answers, and the recent bets count as well as the whole window
E.AP_REG.clear(); E.AP_REG["stake"] = FULL["stake"]
_orr = E._ap_real_rows
H = 3600
PACE = E.ap_pace_n("stake")
NREC = PACE + 10      # enough new bets since the saved numbers for them to be re-measured
OLD_STRONG = lambda t0, n=150: [{"k": t0 - i * H, "d": 4.5 if i % 20 < 18 else -5.0, "s": 5.0, "m": 1.0, "day": "o%d" % (i // 4)} for i in range(n)]   # a strong old record
RECENT_BAD = lambda t0, n=NREC: [{"k": t0 - i * H, "d": -5.0 if i % 10 else 4.5, "s": 5.0, "m": 1.0, "day": "r%d" % (i // 4)} for i in range(n)]            # 90% lose
RECENT_GOOD = lambda t0, n=NREC: [{"k": t0 - i * H, "d": 4.5 if i % 20 < 18 else -5.0, "s": 5.0, "m": 1.0, "day": "r%d" % (i // 4)} for i in range(n)]


def saved(at, f=0.3667, base=5.0, mult=1.05, bank=1000.0):
    reset(); learned({"stake_mult": mult}, extra={"kelly": {"f": f, "base": base, "at": at}}); setbank(bank)


def mult():
    E._STAKE_CAP_CACHE.clear()
    return E.ap_stake_mult(E.fa_state())


AT = NOW - 10 * DAY
saved(AT); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800)
ok("(control) a strong record, old and recent: the saved multiple stands", abs(mult() - 1.05) < 1e-9, mult())
saved(AT); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + RECENT_BAD(NOW - 1800)
ok("a strong OLD record can no longer hide a bad RECENT one: back to Pete's size", mult() == 1.0, mult())
saved("x"); E._ap_real_rows = lambda st, now, days: OLD_STRONG(NOW - 20 * DAY) + RECENT_BAD(NOW - 1800)
ok("with the saved time unreadable the last two weeks are the recent window: same answer", mult() == 1.0, mult())
saved("x"); E._ap_real_rows = lambda st, now, days: OLD_STRONG(NOW - 20 * DAY) + RECENT_GOOD(NOW - 1800)
ok("(control) unreadable time, a good recent record too: the saved multiple stands", abs(mult() - 1.05) < 1e-9, mult())
saved(AT); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800, 12)
ok("(control) fewer new bets than a pace since the saved time: the saved numbers stand, as before", abs(mult() - 1.05) < 1e-9, mult())
saved(AT); E._ap_real_rows = lambda st, now, days: RECENT_BAD(AT - 3600, 150) + RECENT_GOOD(NOW - 1800)
ok("a weak whole window with a good recent one is never RAISED by the recent: the lower of the two rules", mult() == 1.0, mult())
saved(AT); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800)
ok("never above the multiple the gate wrote, whatever the record", mult() <= 1.05 + 1e-9)

# one scan per minute, and the answers are the same as measuring every time
calls = []
def counting(st, now, days):
    calls.append(1)
    return OLD_STRONG(AT - 3600) + RECENT_BAD(NOW - 1800)
saved(AT); E._ap_real_rows = counting; E._STAKE_CAP_CACHE.clear()
fresh_answer = E._stake_kelly_cap(E.fa_state(), 1.05, NOW); calls.clear()
got = [E.ap_stake_mult(E.fa_state()) for _ in range(5)]
ok("five asks in a minute scan the panel once", len(calls) == 1, len(calls))
ok("and every answer equals the uncached measurement", all(g == fresh_answer for g in got) and fresh_answer == 1.0, (got, fresh_answer))
got_lv = E.ap_stake_mult(E.fa_state(), 1)
ok("the cautious-brake clamp still applies on top of a remembered answer", got_lv <= 1.0 and len(calls) == 1)
setbank(500.0)
E.ap_stake_mult(E.fa_state())
ok("a changed saved bankroll is never served from the memory", len(calls) == 2, len(calls))
E._fa_update(lambda s: s["lessons"]["kelly"].update(at=NOW - 11 * DAY))
E.ap_stake_mult(E.fa_state())
ok("changed saved numbers are never served from the memory", len(calls) == 3, len(calls))
n0 = len(calls); E.STAKE_CAP_TTL, _t = 0.0, E.STAKE_CAP_TTL
E.ap_stake_mult(E.fa_state()); E.ap_stake_mult(E.fa_state())
ok("an expired memory measures again", len(calls) == n0 + 2, (len(calls), n0))
E.STAKE_CAP_TTL = _t
n0 = len(calls)
E.ap_stake_mult(E.fa_state(), 0, NOW); E.ap_stake_mult(E.fa_state(), 0, NOW)
ok("a call given a time always measures (only the live clock is remembered)", len(calls) == n0 + 2, (len(calls), n0))
# a bet settling under a remembered answer: the very next ask sees it (every panel write empties the memory)
ROWS = []
saved(AT); E._ap_real_rows = lambda st, now, days: list(ROWS); E._STAKE_CAP_CACHE.clear()
ROWS[:] = OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800)
ok("(control) a good record: the saved multiple is answered and remembered", abs(E.ap_stake_mult(E.fa_state()) - 1.05) < 1e-9)
ROWS[:] = OLD_STRONG(AT - 3600) + RECENT_BAD(NOW - 1800)       # a run of losses settles
ok("(control) with no panel write the remembered answer is still served (that is what the memory is for)", abs(E.ap_stake_mult(E.fa_state()) - 1.05) < 1e-9)
E.panel_tx(E._panel_day(), "real", lambda cur, st: ({"at": time.time(), "items": []}, "draft"))      # the settlement is written
ok("a bet settling is seen by the very next ask: the lower multiple at once, not a minute later", E.ap_stake_mult(E.fa_state()) == 1.0, E.ap_stake_mult(E.fa_state()))
E.panel_tx(E._panel_day(), "real", lambda cur, st: None)       # a no-change call writes nothing
ok("(control) a panel call that writes nothing does not matter", E.ap_stake_mult(E.fa_state()) == 1.0)

# both measures positive: recent below the saved multiple, whole window above it: the LOWER one (the recent) is the answer
REC_MID = lambda t0, n=-(-NREC // 20) * 20: [{"k": t0 - i * H, "d": 4.5 if i % 20 < 13 else -5.0, "s": 5.0, "m": 1.0, "day": "r%d" % (i // 4)} for i in range(n)]   # 65% win
saved(AT, bank=100.0, mult=1.4); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + REC_MID(NOW - 1800)
_kr = E._stake_kelly_numbers(REC_MID(NOW - 1800)); _kw = E._stake_kelly_numbers(OLD_STRONG(AT - 3600) + REC_MID(NOW - 1800))
_top_r, _top_w = 0.25 * _kr[0] * 100.0 / _kr[1], 0.25 * _kw[0] * 100.0 / _kw[1]
ok("(setup) both measures are positive, the whole window above the saved multiple and the recent one below it", _top_w > 1.4 > _top_r > 1.0, (_top_w, _top_r))
got = mult()
ok("the answer is the recent (lower) measure, not the whole-window one and not the saved multiple", abs(got - _top_r) < 1e-9 and got < 1.4, (got, _top_r))

E._STAKE_CAP_CACHE.clear(); E._ap_real_rows = lambda st, now, days: (_ for _ in ()).throw(RuntimeError("unreadable"))
ok("unreadable bets through the memory too: Pete's size", E.ap_stake_mult(E.fa_state()) == 1.0)
E._ap_real_rows = _orr
E._STAKE_CAP_CACHE.clear(); E.AP_REG.clear(); E.AP_REG.update(FULL)

# 4. a decay mark on a LOOSENING step does not give it the week-long watch; the same mark on a tightening still does
E.AP_REG.clear(); E.AP_REG.update({k: FULL[k] for k in ("excl", "pbudget")})
AGE = 6 * DAY
_ofn = E._ap_fresh_n
E._ap_fresh_n = lambda rec, rs, since: 99      # plenty of new settled bets since the step: only the week-long decay watch could still hold it
def last_step(frm, to, decay):
    reset(); seed(**GOOD)
    E._fa_update(lambda s: s["lessons"].update(vals={"excl:nba": to}, since={"excl:nba": NOW - AGE},
                                               last={"excl": {"key": "excl:nba", "from": frm, "to": to, "at": NOW - AGE, "judged": False, **({"decay": True} if decay else {})}}))
    tick()
    return (lessons().get("last") or {}).get("excl") or {}, note()
l1, n1 = last_step(1, 0, True)
l2, n2 = last_step(1, 0, False)
ok("a decay mark on a loosening step changes nothing: it is judged exactly like an unmarked one", (l1.get("judged"), l1.get("reverted"), n1) == (l2.get("judged"), l2.get("reverted"), n2), (l1, n1, l2, n2))
ok("(sensitivity) with enough new bets the marked loosening is judged inside the week, not left 'watching'", "watching" not in n1 and l1.get("judged"), (l1, n1))
l3, n3 = last_step(0, 1, True)
ok("(control) the same mark on a tightening keeps its week-long watch", "watching" in n3 and not l3.get("judged"), (l3, n3))
E.AP_REG.clear(); E.AP_REG.update(FULL)
E._ap_fresh_n = _ofn

# (#199) a measure that overlaps a cache clear (a settlement saved between its reading the bets and its storing the answer) stores nothing
saved(AT); E._STAKE_CAP_CACHE.clear(); E._ap_real_rows = lambda st, now, days: OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800)
_real_cap = E._stake_kelly_cap
def _cap_with_clear(st, got, now):
    out = _real_cap(st, got, now)
    E._stake_cap_clear()                      # the clear lands after the measure read the bets, before it stores
    return out
E._stake_kelly_cap = _cap_with_clear
E.ap_stake_mult(E.fa_state())
ok("(#199) a clear during a measure: nothing is stored", len(E._STAKE_CAP_CACHE) == 0, E._STAKE_CAP_CACHE)
E._stake_kelly_cap = _real_cap
E.ap_stake_mult(E.fa_state())
ok("(#199) (control) with no clear in between the answer is stored", len(E._STAKE_CAP_CACHE) == 1, E._STAKE_CAP_CACHE)
g0 = E._STAKE_CAP_GEN[0]; E._stake_cap_clear()
ok("(#199) every clear bumps the generation and empties the memory", E._STAKE_CAP_GEN[0] == g0 + 1 and not E._STAKE_CAP_CACHE)

# ---- Release 171 review fixes
# (a) a settlement saved by ANOTHER engine copy changes the key, so this copy's next call measures again, and the answer can only be lower or equal
saved(AT); E._STAKE_CAP_CACHE.clear()
SIG = [(3, 100.0, 5000)]
E._panel_sig = lambda: SIG[0]
GOOD = OLD_STRONG(AT - 3600) + RECENT_GOOD(NOW - 1800)
BADR = OLD_STRONG(AT - 3600) + RECENT_BAD(NOW - 1800)
cur = [GOOD]
E._ap_real_rows = lambda st, now, days: list(cur[0])
m1 = E.ap_stake_mult(E.fa_state())
cur[0] = BADR; SIG[0] = (4, 101.0, 5200)     # another copy settled a losing bet: this copy's memory was NOT cleared
m2 = E.ap_stake_mult(E.fa_state())
ok("(R171) a settlement saved by another engine copy is seen by the next call (no stale multiple)", m2 == 1.0 and m2 <= m1, (m1, m2))
ok("(R171) never above the multiple the gate wrote", m1 <= 1.05 + 1e-9 and m2 <= 1.05 + 1e-9)
n0 = []
def cnt(st, now, days):
    n0.append(1); return list(BADR)
E._ap_real_rows = cnt
E.ap_stake_mult(E.fa_state()); E.ap_stake_mult(E.fa_state())
ok("(R171) with an unchanged fingerprint the memory still serves", len(n0) <= 1, len(n0))
E._panel_sig = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
n0.clear(); E._STAKE_CAP_CACHE.clear(); E.ap_stake_mult(E.fa_state()); E.ap_stake_mult(E.fa_state())
ok("(R171) an unreadable fingerprint measures every time and is never cached", len(n0) == 2 and len(E._STAKE_CAP_CACHE) == 0, (len(n0), len(E._STAKE_CAP_CACHE)))
ok("(R171) the generation/store guard has its own lock", hasattr(E, "_STAKE_CAP_LOCK"))

# (b) one bad sl_prog entry never blanks the Selling tuning list
for bad_v, want in ((None, 0.5), ("abc", 0.5), (True, 0.5), (float("nan"), 0.5), (0.4, 0.5), ("0.62", 0.62), (0.7, 0.7)):
    ok("(R171) sl_prog %r is shown as %s" % (bad_v, want), abs(E._sl_prog_shown(bad_v) - want) < 1e-9, E._sl_prog_shown(bad_v))
