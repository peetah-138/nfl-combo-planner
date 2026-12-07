# CHECK: group=engine
# "What it learned this week" (#758, display and read-only): per setting, the value now, the last change with its dollars, or
# "no change yet: X of Y bets needed" (the gate's own counts), plus the soft-brake level. Also fal_report, the plain-text
# report the dev Mac's log source sends. Checks the numbers match the gate's, the wording, damaged state never raises and
# nothing is written. Kalshi is fake.
import os, time, tempfile, importlib.util, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
now = time.time()
DAY = 86400
MIN = E.AP_REG["bar"]["min_n"]("bar")


def rows(n):
    return {"bar:nba": [{"k": now - 3 * DAY + i, "d": -4.0, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(n)]}


state = {"load": rows(18)}
E.AP_REG["bar"]["load"] = lambda rec, t: state["load"]


def put(extra=None, top=None):
    def f(s):
        s.update({"on": True, "lessons": dict({"log": []}, **(extra or {}))})
        s.update(top or {})
    E._fa_update(f)
    E._FAL_NOTE_CACHE.clear()


def prog():
    E._FAL_NOTE_CACHE.clear()
    return E.fal_progress(E.fa_state(), now)


def row(p, key="bar:nba"):
    return next((r for r in p["rows"] if r["key"] == key), None)


# ---- 1. no change yet: the counts are the gate's own
put()
r = row(prog())
ok("a setting with 18 bets shows X of Y with the gate's own minimum", r and r["x"] == 18 and r["y"] == MIN, r)
ok("the words say 'No change yet: 18 of N bets needed'", r and f"No change yet: 18 of {MIN} bets needed." in r["text"], r and r["text"])
state["load"] = rows(MIN + 3)
r = row(prog())
ok("a setting past its minimum says it has the bets and sees no clear lesson", r and "sees no clear lesson" in r["text"] and "bets needed" not in r["text"], r and r["text"])
state["load"] = rows(18)

# ---- 2. a last change shows its text and the dollars note
step = {"at": round(now - 2 * DAY), "kind": "step", "key": "bar:nba", "text": "Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees.",
        "ev": {"band": 20, "gain": 9.0, "hold_n": 4, "hold": 3.0, "lb": 1.0, "from": 0, "to": 2, "borrow": False}}
put({"log": [step]})
r = row(prog())
ok("a changed setting shows the last change and not the bets-needed line", r and "Last change: Raised the NBA combo bar" in r["text"] and "bets needed" not in r["text"], r and r["text"])
ok("the last change carries its dollars", r and "$9.00" in r["text"], r and r["text"])
put({"log": [dict(step, kind="revert", text="Put the NBA combo bar back to where it was.")]})
ok("a put-back counts as the last change", "Put the NBA combo bar back" in (row(prog()) or {}).get("text", ""))

# ---- 3. soft brake wording
put(top={"caution": {"level": 0, "base_at": 0, "since": 0, "why": ""}})
ok("no caution reads 'Confidence is normal.'", prog()["caution"]["text"] == "Confidence is normal." and prog()["caution"]["pct"] == 100)
put(top={"caution": {"level": 1, "base_at": 0, "since": 0, "why": "3 losses in a row."}})
c = prog()["caution"]
ok("level 1 says the bet size and that nothing loosens", c["level"] == 1 and "Cautious" in c["text"] and "nothing loosens" in c["text"] and "3 losses in a row." in c["text"] and "%" in c["text"], c)
put(top={"brake": {"kind": "day", "day": "2026-11-30", "why": "Daily loss limit reached."}})
ok("a hard brake shows its reason", prog()["brake"] == "Daily loss limit reached.", prog()["brake"])
put(top={"brake": None})
ok("no brake is None", prog()["brake"] is None)

# ---- 4. the card payload and the report
put({"log": [step]})
E._FAL_NOTE_CACHE.clear()
v = E.fal_view(E.fa_state())
ok("fal_view carries progress with rows, caution and brake", isinstance(v.get("progress"), dict) and v["progress"]["rows"] and "caution" in v["progress"])
E._FAL_NOTE_CACHE.clear()
rep = E.fal_report(E.fa_state(), now)
ok("fal_report has only plain fields", set(rep) == {"now", "switch", "active", "week", "caution", "brake", "progress", "status", "log"}, sorted(rep))
ok("its progress lines are text and its log rows are {at, kind, text}", all(isinstance(t, str) for t in rep["progress"]) and
   all(set(x) == {"at", "kind", "text"} for x in rep["log"]) and rep["log"], rep["log"])
dump = json.dumps(rep)
ok("no raw state keys or saved ids leak (bets, history, ledger, ev)", all(k not in dump for k in ('"bets"', '"history"', '"ledger"', '"ev"', '"base_at"')))

# ---- 5. damaged state never raises
for bad in ({"lessons": "oops"}, {"lessons": {"log": "x"}}, {"lessons": {"log": [1, None, {"at": "z"}]}, "caution": 7}, {"lessons": {"status": 5}, "brake": "x"}):
    E._fa_update(lambda s, b=bad: s.update(b)); E._FAL_NOTE_CACHE.clear()
    try:
        p = E.fal_progress(E.fa_state(), now); r2 = E.fal_report(E.fa_state(), now); E.fal_view(E.fa_state()); good = True
    except Exception:
        good = False; p = r2 = None
    ok(f"damaged state {list(bad)} never raises", good and isinstance(p, dict) and isinstance(r2, dict))
state["load"] = None
state_load_err = lambda rec, t: (_ for _ in ()).throw(RuntimeError("down"))
E.AP_REG["bar"]["load"] = state_load_err
put(); E._FAL_NOTE_CACHE.clear()
ok("a record that cannot be read never raises", isinstance(E.fal_progress(E.fa_state(), now), dict))

# ---- 6. read-only: no file written
E.AP_REG["bar"]["load"] = lambda rec, t: rows(18)
put({"log": [step]})
files = {}
for d in (E.HERE,):
    for f in os.listdir(d):
        p_ = os.path.join(d, f); files[f] = (open(p_, "rb").read(), os.stat(p_).st_mtime_ns)
E._FAL_NOTE_CACHE.clear()
E.fal_progress(E.fa_state(), now); E.fal_report(E.fa_state(), now); E.fal_view(E.fa_state())
after = {f: (open(os.path.join(E.HERE, f), "rb").read(), os.stat(os.path.join(E.HERE, f)).st_mtime_ns) for f in os.listdir(E.HERE)}
ok("fal_progress, fal_report and fal_view write nothing (bytes and times unchanged, no new files)", after == files)

# ---- 7. no decision reads it
import inspect
bad_users = []
for name in ("_fal_plan", "fa_check", "full_auto_pass", "_size", "build_panel", "smart_buy_gate", "ap_step"):
    f = getattr(E, name, None)
    if f and ("fal_progress" in inspect.getsource(f) or "fal_report" in inspect.getsource(f)):
        bad_users.append(name)
ok("no buy, sell, sizing or gate function reads the progress or the report", not bad_users, bad_users)
