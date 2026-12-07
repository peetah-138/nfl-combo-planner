# CHECK: group=engine
# (#187) "What full auto is doing": a read-only plain summary of every autopilot setting (moving / waiting for data / held / frozen /
# steady / off / unknown), Let it ride per league and the loss-cut hold-back's would-hold-back games against the 20 it needs. It reads,
# never writes, never shows a balance or a dollar, shows "unknown" for anything unreadable, and no trading code reads it.
import os, re, json, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json"); E.KNOB_STATE_CACHE["d"] = None
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.LCS_FILE = os.path.join(E.HERE, "lcs.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = 86400


def fresh(vals=None, lessons=None, **top):
    for f in (E._fa_path(), E.KNOBS_FILE, E.LCS_FILE):
        try:
            os.remove(f)
        except OSError:
            pass
    E.KNOB_STATE_CACHE["d"] = None
    les = {"vals": dict(vals or {}), "cq": {"first": round(NOW - 40 * DAY), "last": 0}}
    les.update(lessons or {})
    base = {"on": True, "gate": "passed", "lessons": les}
    base.update(top)
    E._fa_update(lambda s: s.update(base))


def view():
    st = E.fa_state()
    return st, E.ap_status_view(st, NOW)


def row(v, key):
    return next((r for r in v["rows"] if r["key"] == key), None)


STAKE = {"status": {"stake": {"n": 5, "min": 30}, "capuse": {"n": 40, "min": 30}}}
fresh({"stake_mult": 0.9}, STAKE)
st, v = view()
r = row(v, "stake_mult")
ok("waiting: says how many more bets from the gate's own numbers", r and r["state"] == "waiting" and r["more"] == 25 and "5 of 30" in r["text"] and "25 more" in r["text"])
r = row(v, "cap_use")
ok("steady: it has the bets and sees no clear lesson", r and r["state"] == "steady" and "40 bets" in r["text"])
ok("headline counts the states in words", "Autopilot is on" in v["headline"] and "waiting for data" in v["headline"])

fresh({"stake_mult": 0.9}, dict(STAKE, log=[{"at": round(NOW - 2.5 * DAY), "kind": "step", "key": "stake_mult", "text": "Bet size 100% to 90%"}]))
st, v = view()
r = row(v, "stake_mult")
ok("moving: last step, when, and direction", r["state"] == "moving" and "2 days ago" in r["text"] and "Bet size 100% to 90%" in r["text"] and "tighter" in r["text"] and r["dir"] == "tighter")

fresh({"stake_mult": 0.9}, dict(STAKE, frozen={"stake": True}))
ok("frozen", row(view()[1], "stake_mult")["state"] == "frozen")

fresh({"stake_mult": 0.9}, dict(STAKE, holds={"stake_mult": NOW + 3 * DAY}))
r = row(view()[1], "stake_mult")
ok("held after an undo, with the days left", r["state"] == "held" and "undid" in r["text"] and "day" in r["text"])

fresh({}, STAKE, brake={"kind": "streak", "why": "Paused by a losing streak."})
st, v = view()
ok("held by a brake (it has the bets, the brake is careful)", row(v, "cap_use")["state"] == "held" and "brake" in row(v, "cap_use")["text"].lower()
   and "Paused by a losing streak." in v["brake"] and v["cautious"] is True)
ok("...a setting still short of bets just waits", row(v, "stake_mult")["state"] == "waiting")

fresh({}, STAKE, fa_lessons=False)
st, v = view()
ok("autopilot off: every row says off", v["rows"] and all(r["state"] == "off" for r in v["rows"]) and "switched off" in v["headline"])
fresh({}, STAKE, on=False)
ok("full auto off: says it waits", "Full auto is off" in view()[1]["headline"])

# fail closed: unreadable numbers = unknown, never a guess
fresh({"stake_mult": 0.9}, STAKE)
real = E._fal_vals
E._fal_vals = lambda st: (None, "unreadable")
st, v = view()
ok("unreadable saved numbers: unknown rows and an unknown headline", v["rows"] and all(r["state"] == "unknown" for r in v["rows"]) and "can't read" in v["headline"])
E._fal_vals = real
real_p = E.fal_progress


def boom(*a, **k):
    raise RuntimeError("x")


E.fal_progress = boom
v = E.ap_status_view(E.fa_state(), NOW)
E.fal_progress = real_p
ok("an error inside: unknown, not a guess, no raise", v["err"] == "unknown" and v["rows"] == [] and "not guessing" in v["headline"])
ok("a row that can't be judged is unknown", E._aps_row(E.fa_state(), {}, None, NOW, True, False, {"key": "bar:nba", "name": "x", "x": 1, "y": 2})["state"] == "unknown"
   and E._aps_row(E.fa_state(), {}, {}, NOW, True, False, {"key": "nonsense:zz", "name": "x"})["state"] == "unknown")
ok("never-checked setting is unknown, not waiting", E._aps_row(E.fa_state(), {}, {"stake": 1.0}, NOW, True, False, {"key": "stake_mult", "name": "bet size", "x": None, "y": 30})["state"] == "unknown")

# loss-cut hold-back: would-hold-back games vs the 20 needed
fresh({}, STAKE)
E.save_json(E.LCS_FILE, {"v": {}, "last": {"nba": {"n": 12, "on": False, "say": "not enough evidence"}, "nfl": {"n": 25, "on": False}},
                         "frozen": {}, "holds": {}, "step_at": {}, "prev": {}, "log": [], "held": [], "cautious": False})
lc = view()[1]["losscut"]
by = {x["league"]: x for x in lc["leagues"]}
ok("loss cut: 12 of the 20 needed, 8 to go", lc["need"] == 20 and by["NBA"]["state"] == "waiting" and by["NBA"]["n"] == 12 and "12 of the 20" in by["NBA"]["text"] and "8 more" in by["NBA"]["text"])
ok("loss cut: enough games but no backing yet is steady", by["NFL"]["state"] == "steady" and "25 games" in by["NFL"]["text"])
ok("loss cut: shadow only, holds nothing back", "only takes notes" in lc["text"])
ok("loss cut: plain words, no would-hold-back jargon (#194)", by["NBA"]["text"] == "NBA: 12 of the 20 games it needs, 8 more to go." and "would-hold-back" not in by["NBA"]["text"])
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "last": {"nba": {"n": 30, "on": True}}, "frozen": {}, "holds": {}, "step_at": {}, "prev": {}, "log": [], "held": []})
lc = view()[1]["losscut"]
ok("loss cut: a league acting says so", lc["state"] == "moving" and lc["leagues"][0]["state"] == "moving")
E.save_json(E.LCS_FILE, {"v": {"nba": 1}, "last": {"nba": {"n": 30}}, "frozen": {"*": True}, "holds": {}, "step_at": {}, "prev": {}, "log": [], "held": []})
ok("loss cut: frozen", view()[1]["losscut"]["leagues"][0]["state"] == "frozen")
open(E.LCS_FILE, "w").write("[1, 2")
ok("loss cut: a damaged file is unknown", view()[1]["losscut"]["state"] == "unknown")
os.remove(E.LCS_FILE)
ok("loss cut: no file yet = nothing looked at, said plainly", view()[1]["losscut"]["leagues"] == [] and "No league has been looked at" in view()[1]["losscut"]["text"])

# Let it ride per league
real_v, real_s = E.ride_auto_view, E._ride_stored
E.ride_auto_view = lambda: {"on": True, "frozen": False}
E._ride_stored = lambda now=None: {"nba": 1.2, "nfl": 0.8, "mlb": 1.0}
rd = E._aps_ride(E.fa_state(), NOW)
ok("ride: per-league multiplier, direction in words, others follow the slider", rd["state"] == "moving" and len(rd["leagues"]) == 2
   and "NBA: 1.2x (sells a bit sooner)" in rd["text"] and "NFL: 0.8x (rides a bit longer)" in rd["text"] and "follows your slider" in rd["text"] or "follow your slider" in rd["text"])
E.ride_auto_view = lambda: {"on": False}
ok("ride: not managed = follows the slider", E._aps_ride(E.fa_state(), NOW)["state"] == "off")


def bad(*a, **k):
    raise RuntimeError("x")


E.ride_auto_view = bad
ok("ride: error = unknown", E._aps_ride(E.fa_state(), NOW)["state"] == "unknown")
E.ride_auto_view, E._ride_stored = real_v, real_s

# read-only, no balances, no dollars, shown on the card and the log
fresh({"stake_mult": 0.9}, dict(STAKE, log=[{"at": round(NOW - DAY), "kind": "step", "key": "stake_mult", "text": "Bet size 100% to 90%"}]))
p = E._fa_path()
before = open(p, "rb").read()
st, v = view()
fv = E.fal_view(st)
rep = E.fal_report(st, NOW)
ok("it wrote nothing", open(p, "rb").read() == before)
blob = json.dumps([v, rep["status"]])
ok("no dollar sign and no balance anywhere in it", "$" not in blob and "balance" not in blob.lower())
ok("the card and the log carry it", fv["status"]["rows"] and any("Bet size" in x or "Collecting" in x for x in rep["status"]) and rep["status"][0] == v["headline"])
ok("plain words only: none of the jargon", not re.search(r"bootstrap|p-value|sharpe|kelly|z-score|alpha", blob, re.I))

src = open("wahome/engine.py").read()
users = sorted({m.group(1) for m in re.finditer(r"^def (\w+)\(", src, re.M) if False})
calls = [(m.start(), m.group(0)) for m in re.finditer(r"ap_status_view\(|ap_status_lines\(|_aps_\w+\(", src)]
defs = {n: src.index(f"def {n}(") for n in ("ap_status_view", "ap_status_lines", "fal_view", "fal_report")}
outside = []
for pos, txt in calls:
    # the enclosing top-level def
    d = max((m for m in re.finditer(r"^def (\w+)\(", src[:pos], re.M)), key=lambda m: m.start())
    if not d.group(1).startswith(("_aps_", "ap_status_", "fal_view", "fal_report")):
        outside.append(d.group(1))
ok("only the card, the log and the status code itself ever call it (no trading code reads it)", not outside or print(outside))

root = os.environ.get("REPO", ".")
js = open(os.path.join(root, "watcher/spa/fullauto.js"), encoding="utf-8").read()
css = open(os.path.join(root, "watcher/spa/settings.css"), encoding="utf-8").read()
ok("the card renders it, with every state's plain label", "faStatus(L.status)" in js and all(w in js for w in ("Waiting for data", "Frozen", "Held", "Moving", "Unknown")))
ok("reduced motion is respected", "prefers-reduced-motion" in css and ".fastat" in css.split("prefers-reduced-motion")[-1][:80])
