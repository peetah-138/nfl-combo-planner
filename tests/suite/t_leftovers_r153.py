# CHECK: group=engine
"""Release 153 leftovers (#707-#710, #717, #712 minor): knob-reset refusal wording for a damaged file, a 429 keeping the old
score board, and source checks for the display fixes. Wording and display only: no order, sale or limit is touched."""
import os, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SPA = os.path.abspath("wtest/spa")
rd = lambda f: open(os.path.join(SPA, f)).read()

# 1. #712: a damaged knob file says so (still refuses); a real league brake keeps its own wording
E.KNOBS_FILE = os.path.join(tempfile.mkdtemp(), "knobs.json")
item = {"resettable": True, "loosens": True, "rec": "knob", "why_not": ""}
open(E.KNOBS_FILE, "w").write("{not json")
a, why = E._ap_reset_why(item, False, True, True)
ok("damaged knob file: refused, says damaged and needs repair", a is False and "damaged" in why and "repair" in why and "own brake" not in why)
json.dump({"groups": {}, "brake": {}, "settings": {}}, open(E.KNOBS_FILE, "w"))
a, why = E._ap_reset_why(item, False, True, True)
ok("readable knob file + league brake: still the brake wording", a is False and "own brake" in why)
ok("no brake: allowed as before", E._ap_reset_why(item, False, True, False) == (True, ""))

# 2. #717: ESPN 429 keeps the previous board and its timestamp; the pacer sees the failure
class R:
    status_code = 429
    ok = False
    def json(self): return {}
E.requests.get = lambda *a, **k: R()
old = {"at": 1.0, "by": {"Team": [{"me": 3}]}}
E.SCORES_BY["nba"] = old
by = E.fetch_scores(max_age=0, code="nba")
ok("429: previous board returned", by == old["by"])
ok("429: board and timestamp kept (not replaced by an empty one)", E.SCORES_BY["nba"] is old and old["at"] == 1.0)
ok("429: pacer flag says not ok", E.SCORES_TLS.ok is False)
E.SCORES_BY["nba"] = {"at": E.time.time(), "by": {}}
E.SCORES_TLS.ok = False
E.fetch_scores(code="nba")
ok("early return (cache fresh) resets the pacer flag to ok", E.SCORES_TLS.ok is True)

# 3. display source checks
mom, live, fld, m5 = rd("moments.js"), rd("live.js"), rd("field.js"), rd("motion5.css")
ok("#708 sold sheet: flat sale has its own sentence, unknown amounts say so",
   "It sold for about what you paid" in mom and "Amount unknown" in mom and "unk=" in mom)
ok("#710 hedge button reads the ticker from data-t", "hedge('${c.t}')" not in live and 'hedge(this.dataset.t)' in live)
ok("#710 ssChip class has no trailing space", "'me':''} \"" not in live)
ok("#709 liveState keeps the offscreen pause", "dataset.off" in fld and "&&!run&&false" not in fld)
ok("#709 game-total pick is sober", "f.total=lead.kind==='total'" in fld and "f&&f.total?'sober'" in fld)
ok("#709 switch animates scale not width; seg no box-shadow transition",
   "width:24px" not in m5 and "scaleX(1.2)" in m5 and "box-shadow .18s" not in m5)
