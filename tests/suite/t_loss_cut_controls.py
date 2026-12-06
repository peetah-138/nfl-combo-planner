# CHECK: group=engine
# The loss-cut veto's controls (#926): the switch (Settings, phone and Mac, shared and synced), Undo, Freeze and Resume, the
# "Loss cut held back" line on the Autopilot log, the push when a league's veto turns on (plain words, no dollars), the
# no-sell_log tick, and that each control REALLY flips what the real auto_sell_now does. Mutation checks: each control is
# broken on purpose (source of the function rewritten) and the same check must then fail. No real orders: all trading is faked.
import os, re, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl"); E.PREGAME = os.path.join(E.HERE, "pregame.json")
E.LCS_FILE = os.path.join(E.HERE, "combo_losscut_state.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=5,
             loss_cut_default=False)
E.CFG.pop("loss_cut_state", None)
WATCHER = open("wtest/combo_watcher.py", encoding="utf-8").read()
SETJS = open("wtest/spa/settings.js", encoding="utf-8").read()
NOSIGN = lambda s: "$" not in s


def func_src(name):
    """The engine file's own text for one top-level function (auto_sell_now is wrapped, so inspect would show the wrapper)."""
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutate(name, old, new, wrap=None):
    """Rewrites one function's source (one change, which must be there), runs it in the engine's namespace and returns the changed copy (the caller puts the real one back)."""
    real = getattr(E, name)
    src = func_src(name)
    assert src.count(old) == 1, (name, old)
    exec(src.replace(old, new), E.__dict__)
    changed = getattr(E, name)
    setattr(E, name, real)
    return wrap(changed) if wrap else changed


import io, contextlib
ENG = open("wahome/engine.py", encoding="utf-8").read()

# ---- 0. the switch ships on and is registered everywhere ride_auto is
ok("the switch ships ON in the defaults", E.CFG.get("loss_cut_state") is True or re.search(r'"loss_cut_state": True,', ENG) is not None)
E.CFG["loss_cut_state"] = True
ok("registered in SHARED_KEYS and WATCHER_SYNCED (as ride_auto is)", all(k in E.SHARED_KEYS and k in E.WATCHER_SYNCED for k in ("loss_cut_state", "ride_auto")))
ok("the watcher's SYNCED and SET_KEYS list it", WATCHER.count('"loss_cut_state"') >= 2 and WATCHER.count('"ride_auto"') >= 2)
ok("the phone settings screen has the toggle, the line and the taps", "tgl('loss_cut_state'" in SETJS and "lcsLine()" in SETJS
   and "a:'lcs_undo'" in SETJS and "a:'lcs_freeze'" in SETJS)
ok("the watcher serves the line and handles the taps with the engine's own functions",
   '"loss_cut_state": A.lcs_view()' in WATCHER and "A.lcs_undo_act()" in WATCHER and "A.lcs_freeze_act(" in WATCHER and 'if a in ("lcs_undo", "lcs_freeze")' in WATCHER)
ok("the Mac settings page has the switch, the line and the taps wired to the engine",
   'switch("loss_cut_state"' in ENG and "+ lcs_html()" in ENG and 'choice in ("lcs-undo", "lcs-freeze", "lcs-resume")' in ENG and "lcs_undo_act() if choice" in ENG)
ok("the Mac settings page renders the switch and, with the veto on for a league, Undo and Freeze",
   (E.save_json(E.LCS_FILE, {"v": {"nba": 1}}), "go('lcs-undo')" in E.lcs_html() and "go('lcs-freeze')" in E.lcs_html())[1])

# ---- the faked game and the real auto_sell_now (as t_loss_cut_state)
SC = {"sc": None}
E.leg_score = lambda l: SC["sc"]
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
live = {"state": "in", "frac": 0.4, "detail": "Q3 7:12", "brk": False, "me": 95, "opp": 100, "wp": 0.35}
h = {"label": "Combo 1", "need": [(("yes", T), "Lakers")], "pre_of": {T: 0.6}, "ch_of": {T: 0.15},
     "legs_left": [(0.15, True, 0)], "cost": 10, "p": 0.15, "pays": 20, "won_some": False, "left": 1}
E.save_json(E.SMART_FILE, {"nba": {"floor": 1.5, "lam": 1.0, "loss": 0.2, "n": 40}}); E.SMART_CACHE["at"] = 0
sold, logs = [], []
E.can_trade = lambda: True
E.get_cash_offer = lambda t, f=1.0: {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": E.time.time()}
E.fresh_offer = lambda t: None
E.fetch_account = lambda **k: ([{"ticker": "C1", "status": "pending", "pays": 20}], None)
E.sold_today = lambda: 0
E.accept_cash = lambda t, floor=None: (sold.append(t), "✅ sold")[1]
real_log = E.log_decision
E.log_decision = lambda rec: (logs.append(rec), real_log(rec))
E.MINE["busy"] = False; E.MINE.setdefault("selling", set()); E.MINE["cash"] = {"C1": {"offer": 2.5, "frac": 1.0, "rfq": "x", "contracts": 20, "at": now}}
E.CFG["auto_sell"] = True
plan = {"acts": {}}
clock = {"base": now}


E.sell_single_now = lambda t, side, n, price: (sold.append(t), (n, None))[1]
E.resting_single_sells = lambda: set()
E.MINE["pre_single"] = {T: 0.6}
XS = {"t": T, "kind": "win", "sport": "nba", "side": "yes", "n": 10, "cost": 5.0, "chance": 0.12, "state": "live", "label": "Lakers to win"}
E.SINGLES.update(items=[XS], mk={T: {"yes_bid_dollars": "0.11", "yes_ask_dollars": "0.13"}})


def tick(dt_):
    """One pass of the real smart_sell_singles (the veto only ever holds a SINGLE's cut; combos are never held by it)."""
    SC["sc"] = live
    E.time.time = lambda: clock["base"] + dt_
    E.SCORES_BY["nba"]["at"] = clock["base"] + dt_
    E.SINGLES["at"] = clock["base"] + dt_
    return E.smart_sell_singles()


def run():
    """The learned cut on the faked single, five checks: what got sold (the same evidence, the same game each time)."""
    clock["base"] += 20000
    E.MINE["sl_streak"] = {}; E.MINE["cut_told"] = {}; sold.clear(); logs.clear(); E.COMBO_WAIT.clear()
    with contextlib.redirect_stdout(io.StringIO()):
        for k in range(5):
            tick(k * 100)
    return sorted(set(sold))


def state(**kw):
    E.save_json(E.LCS_FILE, dict({"v": {"nba": 1}}, **kw))


E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
state()
ok("(control) evidence on, switch on: the cut is held", run() == [])

# ---- 1. each control flips what really happens
E.CFG["loss_cut_state"] = False
ok("the switch off: the cut sells as today", run() == [T])
ok("...and the view hides the line", E.lcs_view() == {"on": False})
E.CFG["loss_cut_state"] = True
ok("the switch back on: held again", run() == [])
v = E.lcs_view()
ok("the line says which league is held and offers Undo and Freeze", v["on"] and v["can_undo"] and v["leagues"] == ["nba"] and not v["frozen"] and "NBA" in v["text"])
ok("...in the app's own words, not 'Full auto is managing this'", v["text"].startswith("The app is holding back loss cuts in NBA") and "Full auto" not in v["text"])
ok("the phone buttons carry distinct aria-labels and the toggle is greyed with the sell switches",
   all(f'aria-label="{x} loss-cut hold-back"' in SETJS for x in ("Undo", "Freeze", "Resume")) and "it keeps no notes.',!v.auto_sell||!v.smart_sell)" in SETJS)
ok("a Freeze tap saves and reports", E.lcs_freeze_act(True)[0] is True and E.lcs_view()["frozen"] is True)
ok("frozen: the cut sells (the veto stops holding)", run() == [T])
_fz = E.lcs_view()
ok("the line now offers Resume (frozen), not Undo; it says no cuts are held back and never claims it is holding any",
   _fz["frozen"] and "Frozen: no loss cuts are held back until you Resume." in _fz["text"] and "is holding back" not in _fz["text"] and "stays as it is" not in _fz["text"])
ok("the Freeze / Resume toasts say cuts are not held back (no 'stays as it is')",
   "no loss cuts are held back" in E.lcs_freeze_act(True)[1] and "stays as it is" not in E.lcs_freeze_act(True)[1] and E.lcs_freeze_act(False)[0] is True)
E.lcs_freeze_act(True)
ok("a Resume tap saves and reports", E.lcs_freeze_act(False)[0] is True and E.lcs_view()["frozen"] is False)
ok("resumed: held again", run() == [])
ok_, msg = E.lcs_undo_act()
ok("an Undo tap turns the league off, with a plain message", ok_ is True and "NBA" in msg and NOSIGN(msg))
ok("undone: the cut sells", run() == [T])
st = E._lcs_state()
ok("...and stays held off for the 14 days, logged as undone", st["v"]["nba"] == 0 and st["holds"]["nba"] > now + 13 * 86400 and st["log"][-1]["why"] == "undone by you")
ok("a second Undo has nothing to undo", E.lcs_undo_act()[0] is False and E.lcs_view()["can_undo"] is False)
# a frozen file never steps on, and a put-back is unaffected
state(frozen={"*": True})
E.lcs_tick(now + 400000)
ok("a frozen veto takes no new step on", E.lcs_acts("nba") is False)
open(E.LCS_FILE, "w").write("[1,2")
ok("a damaged file: Freeze and Undo refuse and leave it alone", E.lcs_freeze_act(True)[0] is False and E.lcs_undo_act()[0] is False and open(E.LCS_FILE).read() == "[1,2")
ok("...and the view says so in plain words", "unreadable" in E.lcs_view()["text"])

# ---- 2. mutation checks: break a control, the same check must fail
state()
real_acts = E.lcs_acts
E.lcs_acts = mutate("lcs_acts", ' and not st["frozen"].get(LCS_ALL)', "")
E.lcs_freeze(E.LCS_ALL, True)
ok("MUTANT: lcs_acts ignoring Freeze still holds the cut, so 'frozen: the cut sells' would break (caught)", run() != [T])
E.lcs_freeze(E.LCS_ALL, False)
E.lcs_acts = real_acts
E.lcs_freeze(E.LCS_ALL, True)
ok("(real code) the same frozen state sells the cut", run() == [T])
E.lcs_freeze(E.LCS_ALL, False)

real_on = E.lcs_on
E.lcs_on = lambda: True                          # a switch that is not read
E.CFG["loss_cut_state"] = False
ok("MUTANT: a veto that ignores the switch still holds with it off, so 'switch off: the cut sells' would break (caught)", run() != [T])
E.lcs_on = real_on
E.CFG["loss_cut_state"] = True

state()
_undo = E.lcs_undo
E.lcs_undo = lambda lg, now=None: None                       # unwired: the engine's Undo did nothing
r_ = E.lcs_undo_act()
ok("MUTANT: an Undo that saves nothing is reported as a failure, never as done, and the league still holds", r_[0] is False and run() == [])
E.lcs_undo = _undo
ok("(real code) the same tap undoes it", E.lcs_undo_act()[0] is True)

# the single path in smart_sell_singles itself: drop the line that turns a veto into a hold
state()
real_sell = E.smart_sell_singles
E.smart_sell_singles = mutate("smart_sell_singles", "                    if blk:\n                        cut_ok = False\n", "                    if blk:\n                        pass\n")
ok("MUTANT: auto_sell_now's veto line removed: the cut sells although the veto said hold (so the 'held' check would break, caught)", run() == [T])
E.smart_sell_singles = real_sell
ok("(real code) the same game is held", run() == [])
E.smart_sell_singles = mutate("smart_sell_singles", "blk, say = lcs_review(", "blk, say = (False, '') if True else lcs_review(")
ok("MUTANT: auto_sell_now never asks the veto: the cut sells (caught)", run() == [T])
E.smart_sell_singles = real_sell
ok("(real code) held again", run() == [])

# ---- 3. the Autopilot log: the held cut shows as one plain line, no dollars
state()
E.LCS_BUF["rows"].clear(); E.LCS_BUF["seen"].clear()
run()
E.lcs_flush(clock["base"] + 100)
ents = E.lcs_entries()
ok("a held cut leaves one 'Loss cut held back' line for the Autopilot log", len(ents) == 1 and ents[0][1].startswith("Loss cut held back in NBA: the model still gave it about ") and "::" not in ents[0][1] and "NBA:" in ents[0][1] and ents[0][1].count(":") == 1 and NOSIGN(ents[0][1]))
ok("...the Autopilot report carries it", any(r["text"] == ents[0][1] for r in E.fal_report({}, now)["log"]))
E.lcs_flush(clock["base"] + 200)
ok("flushing again never repeats the line", len(E.lcs_entries()) == 1)
open(E.LCS_FILE, "w").write("[1,2")
ok("a damaged state file shows no lines (and is not rewritten)", E.lcs_entries() == [] and open(E.LCS_FILE).read() == "[1,2")

# ---- 4. a league turning ON through the real gate: the self-tuning line AND a plain push (no dollars)
def seed(n, prefix, out):
    for i in range(n):
        E.store_x("insert into loss_cut_state(ts, ticker, kind, side, league, game, guard, p, would_veto, acted, out, cutval) values(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (now - 86400 * 30 + i * 3600, "%s%d" % (prefix, i), "single", "yes", "nba", "%sG%d" % (prefix, i), "ok", 0.15, 1, 1, out(i), 0.15))
        E.store_x("update loss_cut_state set frac = 0.5 where frac is null")


E.store_x("delete from loss_cut_state")
E.save_json(E.LCS_FILE, {"v": {}, "next": 0})
E.LCS_BUF["push"].clear()
seed(30, "A", lambda i: 1 if i % 5 else 0)
lines = E.lcs_tick(now)
ok("(control) a strong record steps the veto on, and the log line says so", E.lcs_acts("nba") is True and any(l.startswith("loss cut state NBA: off to on") for l in lines))
pushed = list(E.LCS_BUF["push"])
ok("...and one push is queued in plain words: the league, what changed, where to stop it; no dollar amounts",
   len(pushed) == 1 and "NBA" in pushed[0] and "Undo or Freeze" in pushed[0] and NOSIGN(pushed[0]))
E.save_json(E.LCS_FILE, {"v": {}, "next": 0})
lines2, pushes2 = E.knob_pass(now + 100, tune=False)
ok("knob_pass hands the push to the watcher's notifier path once, and clears it", pushed[0] in pushes2 and not E.LCS_BUF["push"]
   and E.knob_pass(now + 200, tune=False)[1].count(pushed[0]) == 0)
ok("...and its log line is a self-tuning line", any(l.startswith("self-tuning loss cut state NBA") for l in lines2))
# a league that does not pass the gate gets no push
E.store_x("delete from loss_cut_state"); E.save_json(E.LCS_FILE, {"v": {}, "next": 0}); E.LCS_BUF["push"].clear()
seed(5, "B", lambda i: 1)
E.lcs_tick(now + 10)
ok("no evidence: no step and no push", E.lcs_acts("nba") is False and not E.LCS_BUF["push"])
# mutant: a tick that forgets to queue the push fails the push check above
real_tick = E.lcs_tick
E.lcs_tick = mutate("lcs_tick", 'LCS_BUF["push"].extend(', "[].extend(")
E.store_x("delete from loss_cut_state"); E.save_json(E.LCS_FILE, {"v": {}, "next": 0}); E.LCS_BUF["push"].clear()
seed(30, "M", lambda i: 1 if i % 5 else 0)
E.lcs_tick(now)
ok("MUTANT: a tick that never queues the push (the veto still turns on) leaves the queue empty (caught)", E.lcs_acts("nba") is True and not E.LCS_BUF["push"])
E.lcs_tick = real_tick
# a failed save of the state file queues no push (the step is not kept either)
E.store_x("delete from loss_cut_state"); E.save_json(E.LCS_FILE, {"v": {}, "next": 0}); E.LCS_BUF["push"].clear()
seed(30, "F", lambda i: 1 if i % 5 else 0)
_sj = E.save_json
def _failing(path, data, strict=False):
    if path == E.LCS_FILE and strict:
        raise OSError("disk full")
    return _sj(path, data, strict)
E.save_json = _failing
with contextlib.redirect_stdout(io.StringIO()):
    E.lcs_tick(now)
E.save_json = _sj
ok("a failed save of the state file queues no push", not E.LCS_BUF["push"] and E.lcs_acts("nba") is False)

# ---- 5. no sell_log table: the tick books its next run and prints nothing
E.save_json(E.LCS_FILE, {"v": {}, "next": 0})
E.store_x("drop table if exists sell_log")
buf = io.StringIO()
with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
    r = E.lcs_tick(now + 10)
    r2 = E.lcs_tick(now + 20)
ok("no sell_log: no lines, no error text, however often it is called", r == [] and r2 == [] and "no such table" not in buf.getvalue())
ok("...and the next run is saved a day ahead", float(E._lcs_state().get("next") or 0) > now + 80000)
_nx = float(E._lcs_state()["next"])
E.lcs_tick(now + 30)
ok("...a later call inside that day does not touch it", float(E._lcs_state()["next"]) == _nx)

# ---- 6. the watcher's tap handler, run for real (its own source block, with the engine behind it): extra fields change nothing else
_i = WATCHER.index('if a in ("lcs_undo", "lcs_freeze"):')
_blk = WATCHER[_i:WATCHER.index('if a == "autopilot_reset"', _i)]
_ns = {"A": E, "log": lambda *a, **k: None, "jsonable": lambda x: x}
exec("def tap(a, d):\n" + "".join("    " + ln + "\n" for ln in _blk.splitlines()) + "    return None\n", _ns)
E.CFG["loss_cut_state"] = True
base_state = {"v": {"nba": 1, "nfl": 1}, "holds": {}, "frozen": {}, "log": []}
E.save_json(E.LCS_FILE, base_state)
cfg_before, files_before = dict(E.CFG), sorted(os.listdir(E.HERE))
r = _ns["tap"]("lcs_freeze", {"a": "lcs_freeze", "key": "nba", "league": "nfl", "t": "x", "on": True, "v": {"nba": 0}})
st = E._lcs_state()
ok("tap handler: a Freeze with extra fields (key, league) freezes only the all-leagues flag, leaves each league's veto as it was",
   r["ok"] is True and st["frozen"] == {E.LCS_ALL: True} and st["v"] == {"nba": 1, "nfl": 1} and not st["holds"])
ok("...and touches no setting and creates no other file", E.CFG == cfg_before and sorted(os.listdir(E.HERE)) == files_before)
r = _ns["tap"]("lcs_freeze", {"a": "lcs_freeze", "key": "nba", "on": "yes"})
ok("tap handler: a Resume needs a real true to freeze (anything else resumes) and still touches only the all-leagues flag",
   r["ok"] is True and not E._lcs_state()["frozen"].get(E.LCS_ALL) and E._lcs_state()["v"] == {"nba": 1, "nfl": 1})
r = _ns["tap"]("lcs_undo", {"a": "lcs_undo", "key": "nfl", "league": "nfl", "lg": "nfl", "on": True})
st = E._lcs_state()
ok("tap handler: an Undo with extra fields undoes exactly what the engine undoes (every league holding, whatever the tap names), and changes nothing else",
   r["ok"] is True and st["v"] == {"nba": 0, "nfl": 0} and sorted(st["holds"]) == ["nba", "nfl"] and E.CFG == cfg_before
   and not st["frozen"].get(E.LCS_ALL) and sorted(os.listdir(E.HERE)) == files_before)
ok("tap handler: the reply carries the line view and no dollar signs", "loss_cut_state" in r and NOSIGN(str(r)))

# ---- 7. the switch's fallback: no key, or an unreadable settings file, means ON (the old default)
E.CFG.pop("loss_cut_state", None)
_saved = E.MAIN_SAVED
_sf = os.path.join(E.HERE, "settings_probe.json")
E.MAIN_SAVED = _sf
if os.path.exists(_sf):
    os.remove(_sf)
ok("no key anywhere and no settings file: the switch is ON", E.lcs_on() is True)
open(_sf, "w").write('{"bankroll": 5}')
ok("a settings file without the key: ON", E.lcs_on() is True)
for _junk in ("{not json", "", "\x00\x01garbage"):
    open(_sf, "w").write(_junk)
    ok("an unreadable settings file (%r): ON" % _junk[:12], E.lcs_on() is True)
open(_sf, "w").write('{"loss_cut_state": false}')
ok("(control) a saved off is honoured", E.lcs_on() is False)
E.MAIN_SAVED = _saved
E.CFG["loss_cut_state"] = True
