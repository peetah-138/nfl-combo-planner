# CHECK: group=engine
# Learning safety switches (phone taps for the three file-edit kill switches): chal_confirm, sbwin, clv_veto. A setter writes an explicit
# bool and one plain-English autopilot-log line (only when the value changes), refuses a bad key or a non-bool without writing, never
# touches bankroll / daily cap / loss limit / open-bet limit / Pause, and the real consumers (_chal_on, _sbwin_on, clv_veto_on) react.
import os, tempfile, importlib.util, json

os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
raw = lambda: json.load(open(E._fa_path()))
LIM = ("bank", "cap", "max_open", "streak", "day_loss")

E._fa_update(lambda s: s.update(on=True, gate="passed", bank=250, cap=25, max_open=9, streak=3, day_loss=15))
before = {k: E.fa_state()[k] for k in LIM}

ok("default: all five read ON", all(x["on"] for x in E.ap_switch_states()) and [x["key"] for x in E.ap_switch_states()] == ["chal_confirm", "sbwin", "clv_veto", "edge_decay", "knob_grad"])
ok("each switch has a name and one sentence", all(x["name"] and x["text"].endswith(".") for x in E.ap_switch_states()))

for key, setter, consumer in (("chal_confirm", E.chal_confirm_set, lambda: E._chal_on(E.fa_state())),
                              ("sbwin", E.sbwin_set, lambda: E._sbwin_on(E.fa_state())),
                              ("clv_veto", E.clv_veto_set, lambda: E.clv_veto_on(E.fa_state())),
                              ("edge_decay", E.edge_decay_set, lambda: E._edge_decay_on(E.fa_state())),
                              ("knob_grad", lambda on: E.ap_switch_set("knob_grad", on), lambda: E._kg_on(E.fa_state()))):
    n0 = len(E.fa_state().get("lessons", {}).get("log", []))
    good, msg = setter(False)
    ok(key + ": off writes an explicit False", good and raw().get(key) is False, raw().get(key))
    ok(key + ": the real consumer sees it off", consumer() is False)
    ok(key + ": state view says off", [x for x in E.ap_switch_states() if x["key"] == key][0]["on"] is False)
    lg = E.fa_state()["lessons"]["log"]
    ok(key + ": one plain log line", len(lg) == n0 + 1 and lg[-1]["kind"] == "switch" and lg[-1]["key"] == key and "$" not in lg[-1]["text"] and "off" in lg[-1]["text"], lg[-1:])
    setter(False)
    ok(key + ": same value again adds no log line", len(E.fa_state()["lessons"]["log"]) == n0 + 1)
    good, msg = setter(True)
    ok(key + ": on writes an explicit True and the consumer is back", good and raw().get(key) is True and (consumer() is True or key == "clv_veto"))
    ok(key + ": on logs a second line", len(E.fa_state()["lessons"]["log"]) == n0 + 2)

# clv_veto needs Autopilot on too; with its own switch True it reads on
ok("clv_veto reads on when its switch is on and autopilot is on", E.clv_veto_on(E.fa_state()) is True)

# bad input: nothing written
snap = open(E._fa_path()).read()
for k, v in (("nope", True), ("", False), (None, True), (5, True), ("chal_confirm", "false"), ("chal_confirm", 0), ("sbwin", None), ("clv_veto", 1), ("edge_decay", "false"), ("edge_decay", None)):
    good, msg = E.ap_switch_set(k, v)
    ok(f"refused {k!r}/{v!r}", good is False and "isn't one" in msg)
ok("refused input wrote nothing", open(E._fa_path()).read() == snap)

# limits, master switch and the other autopilot keys untouched by all of it
E.chal_confirm_set(False); E.sbwin_set(False); E.clv_veto_set(False); E.ap_switch_set("edge_decay", False)
st = E.fa_state()
ok("bankroll, cap, open limit, streak and loss limit untouched", {k: st[k] for k in LIM} == before, {k: st[k] for k in LIM})
ok("full auto master switch untouched", st["on"] is True and st.get("gate") == "passed")
ok("no pause/brake written", not st.get("brake") and "paused" not in raw())

# log is capped
for i in range(E.FAL["log"] + 5):
    E.chal_confirm_set(i % 2 == 0)
ok("log stays capped", len(E.fa_state()["lessons"]["log"]) <= E.FAL["log"])

# fal_view carries the switches
v = E.fal_view(E.fa_state())
ok("fal_view has the switches list", isinstance(v.get("switches"), list) and len(v["switches"]) == 5, v.get("switches"))
ok("switch rows carry no dollar text", "$" not in json.dumps(v["switches"]))

# a broken file reads as ON and fails closed on write
open(E._fa_path(), "w").write("{not json")
ok("unreadable file: every switch reads on", all(x["on"] for x in E.ap_switch_states()))
