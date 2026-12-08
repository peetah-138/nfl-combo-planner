# CHECK: group=engine
# Issue #200: the live early-cut verdict (ecg_gate -> more_prog_floor) must not let a floor loosening ride a stale lenient verdict: a window
# only counts while the results SINCE the league's last self-tuning step have not turned against it (evidence only, no clock). And the
# post-sale recorder's "done" memory evicts the oldest entries past 2000 instead of forgetting every one at once.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json"); E.KNOB_STATE_CACHE["d"] = None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
_ix = [0]
def row(out=0, ts=None, played=0.47, league="nba"):
    _ix[0] += 1
    t = f"KXNBAGAME-26NOV{_ix[0]:05d}LALBOS-LAL"
    return {"ts": ts, "ticker": t, "side": "yes", "league": league, "game": t.rsplit("-", 1)[0], "played": played, "mq": 0.30,
            "bid": 0.50, "ask": 0.52, "leg_out": out}
STEP = now - 86400 * 5
old = [row(0, ts=now - 86400 * 40 + i * 3600) for i in range(200)]               # long record: cutting early beat waiting
bad_new = [row(1, ts=STEP + 60 + i * 60) for i in range(25)]                     # results since the step where waiting won
good_new = [row(0, ts=STEP + 60 + i * 60) for i in range(25)]
real_load = E.ecg_load_rows
def gate(rows, lstep=None, entry=None):
    E.save_json(E.KNOBS_FILE, {"groups": {"nba": entry if entry is not None else ({"lstep_at": lstep} if lstep else {})}} if lstep is not None or entry is not None else {})
    E.ecg_load_rows = lambda: rows
    try:
        return E.ecg_gate(now)
    finally:
        E.ecg_load_rows = real_load
ok("setup: the long record alone qualifies every window (floor 35%)", gate(old, STEP)["leagues"]["nba"]["floor"] == 0.35)
ok("results since the last step that agree keep the floor", gate(old + good_new, STEP)["leagues"]["nba"]["floor"] == 0.35)
V = gate(old + bad_new, STEP)
ok("the whole record still qualifies on the lenient bar (setup for the stale case)",
   E.ecg_gate_rows(old + bad_new, lo=0.45, group="nba")["verdict"] == "QUALIFIES")
ok("results since the last step turning against it: floor back to 50% (STALE), not the lenient 45%",
   V["leagues"]["nba"]["floor"] == 0.50 and V["leagues"]["nba"]["by"][0.45]["verdict"] == "STALE" and V["leagues"]["nba"]["by"][0.45]["fresh"] == "FAILS")
ok("every window stale: the overall verdict is a verdict against it, not still-collecting", V["verdict"] == "FAILS")
ok("...and the sell path's floor follows it", E.more_prog_floor(now, "nba") == 0.50)
ok("with the step older than the bad results, they are inside the since-step window too (still held back)",
   gate(old + bad_new, STEP - 10 * 86400)["leagues"]["nba"]["floor"] == 0.50)
ok("with the step AFTER the bad results they are not 'since the step': the lenient verdict stands",
   gate(old + bad_new, now - 60)["leagues"]["nba"]["floor"] == 0.35)
ok("a league with no recorded step is judged on the whole record (unchanged)", gate(old)["leagues"]["nba"]["floor"] == 0.35)
real_ks = E.knob_state
E.knob_state = lambda: (_ for _ in ()).throw(OSError("x"))
ok("an unreadable knob file fails closed (UNREADABLE, every floor 50%)", gate(old)["verdict"] == "UNREADABLE" and E.more_prog_floor(now, "nba") == 0.50)
E.knob_state = real_ks

# ---- too few new results for a verdict (COLLECTING): a small LOSING window still blocks, a winning or tiny one does not
V = gate(old + bad_new[:5], STEP)
ok("5 new results (under the 20 needed) that average a loss: held back (STALE, 'LOSING'), floor 50%",
   V["leagues"]["nba"]["floor"] == 0.50 and V["leagues"]["nba"]["by"][0.45]["fresh"] == "LOSING")
ok("5 new results that average a gain: the floor stands", gate(old + good_new[:5], STEP)["leagues"]["nba"]["floor"] == 0.35)
ok("2 new losing results (under hold_min 3): too few to say anything, the floor stands", gate(old + bad_new[:2], STEP)["leagues"]["nba"]["floor"] == 0.35)
ok("3 new results (= hold_min) that lose: held back", gate(old + bad_new[:3], STEP)["leagues"]["nba"]["floor"] == 0.50)
ok("a mixed small window with a net gain does not block", gate(old + good_new[:4] + bad_new[:1], STEP)["leagues"]["nba"]["floor"] == 0.35)

# ---- a stale window only stops the floor at the window above it
deep_bad = [row(1, ts=STEP + 60 + i * 60, played=0.42) for i in range(25)]    # played 42%: inside the 40 and 35 windows, not the 45 one
V = gate(old + deep_bad, STEP)
ok("a stale 40% window stops the floor at 45% (the 45% window has no new results against it)",
   V["leagues"]["nba"]["floor"] == 0.45 and V["leagues"]["nba"]["by"][0.40]["verdict"] == "STALE" and V["leagues"]["nba"]["by"][0.45]["verdict"] == "QUALIFIES"
   and V["verdict"] == "QUALIFIES")

# ---- the 'since' point is the loss-cut clock's own last step when there is one
ok("sl_prog's own step time anchors the window (an older step sees the bad results)",
   gate(old + bad_new, entry={"lat": {"sl_prog": STEP}, "lstep_at": now - 60})["leagues"]["nba"]["floor"] == 0.50)
ok("...another knob's later step does not hide them", gate(old + bad_new, entry={"lat": {"sl_prog": STEP, "sl_drop": now - 60}, "lstep_at": now - 60})["leagues"]["nba"]["floor"] == 0.50)
ok("...with no sl_prog step it falls back to the league's last step", gate(old + bad_new, entry={"lat": {}, "lstep_at": now - 60})["leagues"]["nba"]["floor"] == 0.35)

# ---- a damaged or missing self-tuning file
for raw in ("{not json", "[1, 2]", "null", ""):
    open(E.KNOBS_FILE, "w").write(raw)
    E.ecg_load_rows = lambda: old
    V = E.ecg_gate(now)
    E.ecg_load_rows = real_load
    ok(f"a damaged self-tuning file ({raw!r}) is UNREADABLE: every floor 50%", V["verdict"] == "UNREADABLE" and E.more_prog_floor(now, "nba") == 0.50)
os.remove(E.KNOBS_FILE)
E.ecg_load_rows = lambda: old
V = E.ecg_gate(now)
E.ecg_load_rows = real_load
ok("a missing self-tuning file is 'no step yet': the whole record counts", V["verdict"] == "QUALIFIES" and V["leagues"]["nba"]["floor"] == 0.35)

print("done")
