# CHECK: group=engine
# "What I learned this week" (display only): one plain line per autopilot or Smart Sell step of the last 7 days (what changed,
# from and to, why, result of the bets it changed since), "testing next", a calm idle line, damaged state, no "Combo N", no writes.
import os, tempfile, importlib.util, json, re
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
now = E.dt.datetime.now(E.PACIFIC).timestamp()
DAY = 86400


def rows(n_after, pnl=-4.0, at=now - 3 * DAY):
    rs = [{"k": at + 100 + i, "d": pnl, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(n_after)]
    return {"bar:nba": rs}, (lambda rs_, v: [r["pct"] >= r["cut"] + v - 1e-9 for r in rs_])


state = {"load": rows(5)}


def fake_load(rec, t):
    if state["load"] is None:
        raise RuntimeError("down")
    return state["load"]


E.AP_REG["bar"]["load"] = fake_load


def step(at, key="bar:nba", frm=0, to=2):
    return {"at": round(at), "kind": "step", "key": key,
            "text": "Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees.",
            "ev": {"band": 20, "gain": 9.0, "hold_n": 4, "hold": 3.0, "lb": 1.0, "from": frm, "to": to, "borrow": False}}


def wk(log, status=None, kst=None):
    E._FAL_NOTE_CACHE.clear()
    L = {"log": log}
    if status:
        L["status"] = status
    return E.fal_learned_week(L, kst or {}, now)


# 1. one line for a step this week: what, from/to, why, result
w = wk([step(now - 3 * DAY)])
t = w["lines"][0] if w["lines"] else ""
ok("one line for the one step", len(w["lines"]) == 1 and w["idle"] is None, w)
ok("it names the setting and from and to", "NBA combo bar" in t and "+0 points" in t and "+2 points" in t, t)
ok("it gives the why in plain words", "Why: on 20 past bets this would have made $9.00 more after fees." in t, t)
ok("it gives the result of the bets it changed (5 bets, $20 better off)", "5 bets" in t and "$20.00" in t and "better off" in t, t)
# 2. steps older than 7 days are left out; too few bets says too early
w = wk([step(now - 9 * DAY)])
ok("an old step is not listed; calm idle line", w["lines"] == [] and "No changes this week" in w["idle"] and "not enough evidence" in w["idle"], w)
state["load"] = rows(1)
w = wk([step(now - 3 * DAY)])
ok("under the sample it says too early, no verdict", "Too early to tell" in w["lines"][0] and "better off" not in w["lines"][0], w)
state["load"] = None
w = wk([step(now - 3 * DAY)])
ok("an unreadable record says it couldn't check", "Couldn't check" in w["lines"][0], w)
state["load"] = rows(5)
# 3. newest first, capped
w = wk([step(now - (i + 1) * 3600) for i in range(12)])
ok("at most 8 lines", len(w["lines"]) == E.FAL_WEEK_LINES == 8, len(w["lines"]))
# 4. testing next, only with a clear lesson and no step this week
w = wk([], status={"bar": {"pass": True, "n": 40, "min": 30}})
ok("a record with a clear lesson but no step is 'testing next'", len(w["next"]) == 1 and "clear lesson" in w["next"][0] and w["idle"] == "No changes this week.", w)
w = wk([], status={"bar": {"pass": False, "n": 10, "min": 30}})
ok("no lesson: no 'next'", w["next"] == [])
# 5. Smart Sell step in the last week
name = next(iter(E.KNOB_BY))
h = {"knob": name, "from": 1, "to": 2, "live": True, "at": now - 2 * DAY, "gain": 3.5, "n": 40, "band": 12, "fa": {"n": 6, "net": 1.25}}
kst = {"groups": {"nba": {"hist": [h, dict(h, at=now - 20 * DAY), dict(h, brake=True), dict(h, undone=True)]}}}
w = wk([], kst=kst)
ok("one Smart Sell line (old, brake and undone ones left out)", len(w["lines"]) == 1, w)
ok("it says why and the full-auto result", "Why: 12 of 40 past bets" in w["lines"][0] and "6 full-auto bets" in w["lines"][0], w["lines"])
# 6. damaged state never raises and never says 'Combo N'
for bad in ({}, {"log": "x"}, {"log": [None, 3, {"kind": "step"}]}, {"status": 7}):
    try:
        out = E.fal_learned_week(bad, {"groups": 5}, now)
        ok("damaged state does not raise", isinstance(out, dict) and "lines" in out)
    except Exception as e:
        ok("damaged state does not raise", False, e)
alltxt = json.dumps([wk([step(now - DAY)]), w])
ok("never 'Combo N'", not re.search(r"Combo\s*#?\d", alltxt))
ok("no balance wording", "balance" not in alltxt.lower())
# 7. fal_view carries it
E._fa_update(lambda s: s.update({"on": True, "lessons": {"log": [step(now - DAY)]}}))
E._FAL_NOTE_CACHE.clear()
v = E.fal_view(E.fa_state())
ok("fal_view returns learned_week", isinstance(v.get("learned_week"), dict) and len(v["learned_week"]["lines"]) == 1, v.get("learned_week"))
src = open("wahome/engine.py").read()
ok("only fal_view calls it (def + one call)", len(re.findall(r"fal_learned_week\(", src)) == 2)
