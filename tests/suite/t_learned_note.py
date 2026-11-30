# CHECK: group=engine
# "What I learned" notes (display only): under each change in the full-auto card's log, one plain line with the real dollars
# the bets that change touched gained or lost since it (the gate's own per-bet numbers, _fal_ds), "too early to tell" under the
# minimum sample, and a weekly summary line. Checks the wording, the empty states, a damaged saved state, that combos are never
# named "Combo N", that the view writes nothing, and that no decision reads the notes. Kalshi is fake.
import os, time, tempfile, importlib.util, json, re
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
now = time.time()
DAY = 86400


# a fake "bar" record: raising NBA's bar from 0 to 2 stops every bet between cut and cut+2; each such bet lost $4, so stopping it gained $4
def rows(n_after, pnl=-4.0, at=now - 3 * DAY):
    rs = [{"k": at - 100 - i, "d": pnl, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(6)]      # before the step: never counted
    rs += [{"k": at + 100 + i, "d": pnl, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(n_after)]
    return {"bar:nba": rs}, (lambda rs_, v: [r["pct"] >= r["cut"] + v - 1e-9 for r in rs_])


state = {"load": rows(5)}


def fake_load(rec, t):
    if state["load"] is None:
        raise RuntimeError("down")
    return state["load"]


E.AP_REG["bar"]["load"] = fake_load


def put_log(entries, extra=None):
    E._fa_update(lambda s: s.update({"on": True, "lessons": {"log": entries, **(extra or {})}}))
    E._FAL_NOTE_CACHE.clear()


def step(at=now - 3 * DAY, key="bar:nba", frm=0, to=2):
    return {"at": round(at), "kind": "step", "key": key, "text": "Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees.",
            "ev": {"band": 20, "gain": 9.0, "hold_n": 4, "hold": 3.0, "lb": 1.0, "from": frm, "to": to, "borrow": False}}


def view():
    E._FAL_NOTE_CACHE.clear()
    return E.fal_view(E.fa_state())


# ---- 1. wording with a real sample
put_log([step()])
v = view()
n0 = v["log_notes"][0]
ok("a step with 5 changed bets that stopped $4 losers says plain dollars: better off $20.00 after fees",
   "5 bets" in n0 and "$20.00" in n0 and "better off" in n0 and "after fees" in n0, n0)
ok("it never states certainty ('Still early')", "Still early" in n0 and "proved" not in n0.lower() and "guarantee" not in n0.lower())
state["load"] = rows(5, pnl=3.0)
put_log([step()])
n1 = view()["log_notes"][0]
ok("stopping winners reads 'worse off' with the real dollars", "$15.00" in n1 and "worse off" in n1, n1)
even_by, even_fn = rows(0)
even_by["bar:nba"] += [{"k": now - 3 * DAY + 100 + i, "d": 4.0 if i % 2 else -4.0, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(4)]
state["load"] = (even_by, even_fn)
put_log([step()])
ok("zero net reads about even", "about even" in view()["log_notes"][0])

# ---- 2. honest empty states
state["load"] = rows(2)
put_log([step()])
n2 = view()["log_notes"][0]
ok("under the minimum (3 bets) it says too early to tell and gives no dollars", "Too early to tell" in n2 and "2 bets" in n2 and "$" not in n2, n2)
state["load"] = rows(1)
put_log([step()])
ok("one bet is singular", "only 1 bet since" in view()["log_notes"][0])
state["load"] = rows(0)
put_log([step()])
ok("no bets since says too early", "only 0 bets" in view()["log_notes"][0])
state["load"] = None
put_log([step()])
v = view()
ok("a record that can't be read says so, and the card still builds", "Couldn't check" in v["log_notes"][0] and v["err"] is None)
state["load"] = rows(5)
ok("a kept entry uses its saved dollars, and says too early when few bets",
   "$12.34" in E._fal_entry_note({"kind": "kept", "ev": {"n": 6, "net": 12.34}}, now)
   and "Too early" in E._fal_entry_note({"kind": "kept", "ev": {"n": 1, "net": 12.34}}, now))
ok("a put-back and other log lines get no note",
   E._fal_entry_note({"kind": "revert", "ev": {"net": -3, "n": 4}}, now) is None and E._fal_entry_note({"kind": "nochange"}, now) is None)

# ---- 3. the weekly summary
put_log([step(at=now - 3 * DAY), step(at=now - 20 * DAY, key="bar:nfl")])
v = view()
ok("summary: this week's one step is measured: 'This week I made 1 change. I can measure 1 of them so far: net +$20.00 after fees' (the 20-day-old step is not this week's)",
   v["week"].startswith("This week I made 1 change.") and "net +$20.00" in v["week"], v["week"])
put_log([])
ok("no changes at all: 'This week I made no changes.'", view()["week"] == "This week I made no changes.")
ok("(#756) the no-changes week carries week_quiet=True, so the card needs no English text match", view().get("week_quiet") is True)
put_log([step(at=now - 3 * DAY)])
ok("(#754) a measured week reads 'I can measure N of them so far', not 'since the N I can measure'; week_quiet is False",
   "I can measure 1 of them so far: net +$20.00 after fees." in view()["week"] and "since the" not in view()["week"] and view().get("week_quiet") is False, view()["week"])
put_log([])
state["load"] = rows(1)
put_log([step()])
ok("changes but nothing measurable: 'too early to tell', no dollars", "too early to tell" in view()["week"] and "$" not in view()["week"], view()["week"])
state["load"] = rows(5)

# ---- 4. a damaged saved state never raises and never invents a number
for name, bad in (("log is a string", "oops"), ("entries are junk", [None, 5, "x", [], {"kind": "step"}]),
                  ("ev is a string", [{"at": round(now), "kind": "step", "key": "bar:nba", "ev": "bad"}]),
                  ("ev numbers are junk", [step(frm="a", to=None)]), ("key is unknown", [step(key="nope")]),
                  ("at is junk", [dict(step(), at="yesterday")]),
                  ("NaN dollars", [{"at": round(now), "kind": "kept", "key": "bar:nba", "ev": {"n": 5, "net": float("nan")}}])):
    E._fa_update(lambda s, b=bad: s.update({"on": True, "lessons": {"log": b}}))
    E._FAL_NOTE_CACHE.clear()
    try:
        v = E.fal_view(E.fa_state())
        good = isinstance(v["log_notes"], list) and len(v["log_notes"]) == len(v["log"]) and (v["week"] is None or isinstance(v["week"], str))
        no_num = all("$" not in (n or "") for n in v["log_notes"])
    except Exception as err:
        good, no_num = False, repr(err)
    ok(f"damaged state ({name}): the view builds, notes line up, no made-up dollars", good and no_num is True, (good, no_num))
E._fa_update(lambda s: s.update({"on": True, "lessons": "garbage"}))
E._FAL_NOTE_CACHE.clear()
v = E.fal_view(E.fa_state())
ok("damaged lessons record: still a view, no notes", isinstance(v["log_notes"], list) and v["log"] == [])
v = E.fal_view({"on": True, "lessons": {"log": [step()]}, "fa_lessons": "x"})
ok("an odd switch value still never raises", "log_notes" in v)

# ---- 5. Smart Sell steps use the number already saved on the step (all full-auto bets), say so, and wait under 5
ok("smart sell: no full-auto bets yet", "Too early" in E._sell_since_note({"live": True, "knob": "smart_floor"}))
ok("smart sell: 3 bets is too early", "only 3 full-auto bets" in E._sell_since_note({"fa": {"n": 3, "net": 9.0}}))
t = E._sell_since_note({"fa": {"n": 9, "net": -7.5}})
ok("smart sell: 9 bets gives the saved dollars and says it is every bet", "−$7.50" in t and "9 full-auto bets" in t and "not only" in t, t)
ok("smart sell: undone or brake steps get no note; junk says couldn't check",
   E._sell_since_note({"undone": True, "fa": {"n": 9, "net": 1}}) is None and E._sell_since_note({"brake": True}) is None
   and "Couldn't" in E._sell_since_note({"fa": {"n": "x", "net": 1}}) and E._sell_since_note("bad") is None)
kst = {"groups": {"nba": {"hist": [{"live": True, "knob": "smart_floor", "from": 1.7, "to": 1.8, "at": int(now - DAY), "gain": 4.0, "n": 60,
                                   "band": 12, "fa": {"n": 9, "net": 6.0}}]}}}
ents = E.ap_knob_entries(kst)
notes, week = E.fal_learned_notes({}, kst, [(x["at"], -1, x["text"]) for x in ents], [], now)
ok("the card path: a smart sell step gets its note and counts toward the week (but not the dollar total)",
   len(notes) == 1 and "+$6.00" in notes[0] and week.startswith("This week I made 1 change.") and "too early" in week, (notes, week))

# ---- 6. combos named by picks, never 'Combo N'; the view writes nothing; no decision reads it
put_log([step()])
v = view()
ok("no 'Combo N' anywhere in the notes or summary", not re.search(r"\bcombo\s*#?\d", json.dumps([v["log_notes"], v["week"]]), re.I))
before = open(E._fa_path(), "rb").read()
view()
view()
ok("viewing writes nothing to the full-auto file", open(E._fa_path(), "rb").read() == before)
src = open("wahome/engine.py").read()
body = src[src.index('# ---- "What I learned" notes'):src.index("\ndef fal_view(st):")]
rest = src.replace(body, "")
n_use = len(re.findall(r"fal_learned_notes\(|log_notes|_FAL_NOTE_CACHE|_fal_step_post\(|_fal_entry_note\(|_sell_since_note\(", rest))
ok("only fal_view (one call, two result keys) touches the notes: no buy, size, skip, cap or step path reads them", n_use == 3, n_use)
