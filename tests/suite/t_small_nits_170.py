# CHECK: group=engine
# Release 170 small nits: (1) tools/gate_count_impact_report.py runs nothing at import; (2) Freeze fails closed (and leaves the file
# alone) when the saved full-auto state can't be read; (3) a background loop with no notifier logs one plain line and Settings says so.
# Fakes only: no network, no orders, temp files.
import os, sys, inspect, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
sys.path.insert(0, "stub"); sys.path.insert(0, "run")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
REPO = os.environ.get("REPO") or os.path.abspath("../..")

# ---- (1) import is side-effect free
mods_before = set(sys.modules)
spec = importlib.util.spec_from_file_location("G170", os.path.join(REPO, "tools", "gate_count_impact_report.py"))
G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
ok("1 importing the report does not load the helper script", G.R is None and "resting_bid_replay_for_gate_count" not in sys.modules)
ok("1 importing the report adds no engine copy", "gate_count_engine_copy" not in sys.modules)
G._load_helper()
ok("1 the helper loads on demand", G.R is not None and hasattr(G.R, "open_copy"))

# ---- (2) Freeze fails closed on an unreadable state file
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.HERE = tempfile.mkdtemp()
E.console_note = lambda *a, **k: None
p = E._fa_path()
junk = b"{not json at all"
open(p, "wb").write(junk)
okF, msg = E.ap_freeze("bar:nba", True)
ok("2 freeze on an unreadable state is refused", okF is False)
ok("2 the message is plain English and says nothing was frozen", "can't read" in msg.lower() and "nothing was frozen" in msg.lower())
ok("2 the damaged file is left exactly as it was", open(p, "rb").read() == junk)
okR, msgR = E.ap_freeze("bar:nba", False)
ok("2 resume on an unreadable state is refused too and leaves the file alone", okR is False and open(p, "rb").read() == junk)
os.remove(p)
okF, msg = E.ap_freeze("bar:nba", True)
ok("2 with no saved file (a fresh start) freeze still works", okF is True and "paused" in msg)
okF2, _ = E.ap_freeze("bar:nba", True)
ok("2 with a readable file freeze still works", okF2 is True)

import json
for bad in ("caution", "brake"):
    open(p, "w").write(json.dumps({bad: "oops", "lessons": {}}))
    ctl = E.ap_knob_ctl(0)
    ok("2 a broken " + bad + " record pauses the knob autopilot (so a refused Freeze never coexists with it running)",
       ctl["paused"] is True and E.ap_freeze("bar:nba", True)[0] is False)
open(p, "w").write(json.dumps({"lessons": {}}))
ok("2 a healthy file leaves the knob autopilot running", E.ap_knob_ctl(0)["paused"] is False)
os.remove(p)

# ---- (3) no notifier: one plain log line, flag for Settings
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
LOG = []
W.log = lambda *a: LOG.append(" ".join(str(x) for x in a))
ok("3 the flag starts off", W.NO_NOTIFIER["on"] is False)
W.note_no_notifier("shadow")
ok("3 one line logged, plain English", len(LOG) == 1 and "no notifier" in LOG[0] and "not sent" in LOG[0])
ok("3 the flag is on for Settings", W.NO_NOTIFIER["on"] is True)
src_s, src_r = inspect.getsource(W.shadow_loop), inspect.getsource(W.rebuild_loop)
ok("3 both background loops note a missing notifier", "note_no_notifier" in src_s and "note_no_notifier" in src_r)
ok("3 the status reply carries the flag", '"no_notifier": bool(NO_NOTIFIER["on"])' in inspect.getsource(W))
ok("3 Settings shows a plain note", "no notifier is set up" in W.SPA)
print("small nits 170 tests done")
