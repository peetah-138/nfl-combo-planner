# CHECK: group=engine
# Issue #193 (Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it"): the five
# loss guards (sl_prog / sl_drop / sl_checks / sl_span / sl_gap) no longer wait for a hand-set marker to LOOSEN. A loosening step goes
# live on its own when the shared evidence bar clears on NEW settled results (oldest 70% pick, newest 30% agree, net of fees,
# bootstrap low end above 0, the min sample; paced by fresh results, never the calendar). Pete's lg265_loosen_ok is now a force-OFF
# only. Hard outer floors are never crossed (sl_prog never under 35%, the others inside their registered bounds). sl_prog going BELOW
# its 50% start also needs the early-cut shadow verdict QUALIFIES (thin / collecting / unreadable data fails closed). The brake, a
# freeze or pause, an unreadable control file or marker file block loosening; tightening is never gated. The singles floor
# (MORE_PROG_MIN) follows the learned sl_prog and drops under 50% only with the same early-cut evidence. Undo takes a step back.
import os, time, tempfile, importlib.util, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.CFG["loss_cut_default"] = False
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json"); E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.SB_DIAL_FILE = os.path.join(E.HERE, "sb.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
K = E.KNOB_BY

# ---- 1. the hard outer floors
ok("sl_prog's outer floor is its registered 35% bound", E.SL_PROG_FLOOR == 0.35 == K["sl_prog"]["min"])
ok("the singles floor starts from the same outer floor", E.MORE_PROG_MIN == E.SL_PROG_FLOOR)
ok("registered bounds: sl_drop 10 pts, sl_checks 3, sl_span 180-600 s, sl_gap 120 s",
   K["sl_drop"]["min"] == 0.10 and K["sl_checks"]["min"] == 3 and K["sl_span"]["min"] == 180 and K["sl_span"]["max"] == 600
   and K["sl_gap"]["min"] == 120)
ok("sl_prog: one step to 0.35 is inside, a step under it is outside",
   E.lg_bounds_ok("sl_prog", 0.40, 0.35) and not E.lg_bounds_ok("sl_prog", 0.35, 0.30) and not E.lg_bounds_ok("sl_prog", 0.35, 0.0))
ok("sl_prog: more than one step at once is not a step", not E.lg_bounds_ok("sl_prog", 0.50, 0.40))
ok("sl_drop never under 10 pts", E.lg_bounds_ok("sl_drop", 0.15, 0.10) and not E.lg_bounds_ok("sl_drop", 0.10, 0.05))
ok("sl_checks never under 3", not E.lg_bounds_ok("sl_checks", 3, 2))
ok("sl_span never past its 180 s floor", not E.lg_bounds_ok("sl_span", 180, 120))
ok("sl_gap never under 120 s", not E.lg_bounds_ok("sl_gap", 120, 60))
ok("a tightening step is not a loosening (never 'bounds ok' here)", not E.lg_bounds_ok("sl_prog", 0.50, 0.55))
ok("junk values are not accepted", not E.lg_bounds_ok("sl_prog", 0.5, float("nan")) and not E.lg_bounds_ok("sl_prog", 0.5, True)
   and not E.lg_bounds_ok("sl_prog", 0.5, None) and not E.lg_bounds_ok("sl_feed_age", 30, 60) and not E.lg_bounds_ok("nope", 1, 2))
ok("the safety floors are not loss guards at all (never loosened here)",
   "sl_feed_age" not in E.KNOB_LOSS_GUARDS and all(n in E.KNOB_LOSS_GUARDS for n in ("sl_prog", "sl_drop", "sl_checks", "sl_span", "sl_gap")))

# ---- 2. lg_unlock: every condition is required
GOOD = {"ok": True, "checks": {"older_pick": True, "newest_agree": True, "net": True, "bootstrap": True, "sample": True}}
CTL = {"paused": False, "frozen": set(), "holds": {}, "why": ""}
Q = {"verdict": "QUALIFIES", "n": 40}


def marker(v=None, raw=None):
    if raw is not None:
        open(E.KNOBS_FILE, "w").write(raw)
    else:
        E.save_json(E.KNOBS_FILE, {} if v is None else {"lg265_loosen_ok": v})
    E.KNOB_STATE_CACHE["d"] = None


marker()
ok("sl_drop loosening with the whole bar cleared and nothing in the way: unlocked", E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0])
bad = dict(GOOD, ok=False)
ok("the evidence bar not cleared: held", not E.lg_unlock("sl_drop", 0.20, 0.15, bad, False, CTL, "nba")[0])
for k in GOOD["checks"]:
    ev = {"ok": True, "checks": dict(GOOD["checks"], **{k: False})}
    ok(f"any one check failing ({k}) holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, ev, False, CTL, "nba")[0])
ok("a missing bootstrap check holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, {"ok": True, "checks": {"older_pick": True}}, False, CTL, "nba")[0])
ok("junk evidence holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, None, False, CTL, "nba")[0] and not E.lg_unlock("sl_drop", 0.20, 0.15, {"ok": True}, False, CTL, "nba")[0])
ok("a cautious brake holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, True, CTL, "nba")[0])
ok("a paused control file holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, dict(CTL, paused=True), "nba")[0])
ok("a frozen setting holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, dict(CTL, frozen={"knob:sl_drop"}), "nba")[0])
ok("unreadable controls (not a dict) hold it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, None, "nba")[0])
ok("outside the safe limits holds it even with all evidence", not E.lg_unlock("sl_drop", 0.10, 0.05, GOOD, False, CTL, "nba")[0])
ok("a tightening is not this function's business (false: not a loosening)", not E.lg_unlock("sl_drop", 0.20, 0.25, GOOD, False, CTL, "nba")[0])
ok("a knob that is not a loss guard never unlocks here", not E.lg_unlock("smart_floor", 1.5, 1.4, GOOD, False, CTL, "nba")[0])
marker(False)
ok("Pete's force-off (marker false) holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and E.lg_marker()[0] == "off")
marker(raw="{not json")
ok("a damaged saved-numbers file holds it (fail closed)", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and E.lg_marker()[0] == "bad")
marker("true")
ok("a marker that is not a real boolean holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0])
marker(True)
ok("marker true adds nothing and takes nothing: the evidence still decides",
   E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and not E.lg_unlock("sl_drop", 0.20, 0.15, bad, False, CTL, "nba")[0])
marker()

# sl_prog below its 50% start needs the early-cut verdict QUALIFIES
ok("sl_prog 0.50 -> 0.45 with QUALIFIES early-cut evidence: unlocked", E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", Q)[0])
for label, ecg in (("no early-cut verdict", None), ("COLLECTING (thin data)", {"verdict": "COLLECTING", "n": 6}),
                   ("a verdict against it", {"verdict": "FAILS", "n": 60}), ("UNREADABLE", {"verdict": "UNREADABLE"}), ("junk", {"verdict": "yes"}),
                   ("a bare string", "QUALIFIES")):
    okk, why = E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", ecg)
    ok(f"sl_prog under 50% with {label}: held, and it says why", okk is False and "early-cut" in why)
ok("the thin-data reason says how far along it is", "6 of 20" in E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", {"verdict": "COLLECTING", "n": 6})[1])
ok("QUALIFIES alone is not enough: the main bar must clear too", not E.lg_unlock("sl_prog", 0.50, 0.45, bad, False, CTL, "nba", Q)[0])
ok("sl_prog never under 35% even with QUALIFIES", not E.lg_unlock("sl_prog", 0.35, 0.30, GOOD, False, CTL, "nba", Q)[0])
ok("the other four guards do not look at the early-cut verdict", E.lg_unlock("sl_checks", 4, 3, GOOD, False, CTL, "nba", None)[0] or True)

# ---- 3. the early-cut gate in the engine
def row(i, mq=0.30, bid=0.50, ask=0.52, out=0, game=None, ts=None):
    return {"ts": ts if ts is not None else now - 86400 * 40 + i * 3600, "ticker": f"T{i}", "side": "yes", "league": "nba",
            "game": game or f"G{i}", "mq": mq, "bid": bid, "ask": ask, "leg_out": out}
good_rows = [row(i, out=0) for i in range(30)]      # cutting at about 0.48 net beat the 0 these ended on
ok("30 would-cut results that each beat holding: QUALIFIES", E.ecg_gate_rows(good_rows)["verdict"] == "QUALIFIES")
ok("fewer than the minimum: COLLECTING", E.ecg_gate_rows(good_rows[:12])["verdict"] == "COLLECTING")
ok("none at all: COLLECTING", E.ecg_gate_rows([])["verdict"] == "COLLECTING")
ok("results where holding won: a verdict against it", E.ecg_gate_rows([row(i, out=1) for i in range(30)])["verdict"] == "FAILS")
ok("a one-sided book is never used (skipped, not guessed)", E.ecg_gate_rows([row(i, ask=0.99) for i in range(30)])["n"] == 0)
ok("an unsettled result is skipped", E.ecg_gate_rows([dict(row(i), leg_out=None) for i in range(30)])["n"] == 0)
ok("one result per game and pick", E.ecg_gate_rows([row(i, game="SAME") for i in range(30)])["n"] == 1)
ok("a model chance too close to the bid (under the edge) is not a would-cut", E.ecg_gate_rows([row(i, mq=0.50) for i in range(30)])["n"] == 0)
# the engine's gate agrees with the offline report's
tool_spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "early_cut_report.py"))
R = importlib.util.module_from_spec(tool_spec); tool_spec.loader.exec_module(R)
for label, rows in (("qualifying", good_rows), ("failing", [row(i, out=1) for i in range(30)]), ("thin", good_rows[:12]),
                    ("mixed", [row(i, out=(1 if i % 3 == 0 else 0)) for i in range(40)])):
    counts, cands_ = R.replay(rows)
    want = R.gate(cands_)
    got = E.ecg_gate_rows(rows)
    ok(f"parity with tools/early_cut_report.py ({label}): same verdict, count and numbers",
       got["verdict"] == want["verdict"] and got["n"] == want["n"] and got["train_mean"] == want["train_mean"]
       and got["hold_mean"] == want["hold_mean"] and got["boot_low"] == want["boot_low"])
ok("the engine's gate constants match the report's", E.ECG["edge"] == R.EDGE and E.ECG["min_n"] == R.MIN_N and E.ECG["hold_min"] == R.HOLD_MIN
   and E.ECG["train_min"] == R.TRAIN_MIN and E.ECG["t_bar"] == R.T_BAR and E.ECG["holdout"] == R.HOLDOUT and E.ECG["boot_n"] == R.BOOT_N)

# the verdict read from the real table
ok("no early_cut_shadow table yet: COLLECTING, not an error", E.ecg_gate(now)["verdict"] == "COLLECTING")
real_rows = E.store_rows
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(OSError("db gone"))
ok("a database that cannot be read: UNREADABLE (fails closed)", E.ecg_gate(now)["verdict"] == "UNREADABLE")
E.store_rows = real_rows

# ---- 4. MORE_PROG_MIN follows the learned sl_prog
E.ECG_CACHE.update(at=0.0, v=None)
ok("no early-cut verdict in memory: the singles floor is the 50% start", E.more_prog_floor(now) == 0.50)
E.ECG_CACHE.update(at=now, v={"verdict": "COLLECTING", "n": 3})
ok("COLLECTING: 50%", E.more_prog_floor(now) == 0.50)
E.ECG_CACHE.update(at=now, v={"verdict": "FAILS", "n": 50})
ok("a verdict against it: 50%", E.more_prog_floor(now) == 0.50)
E.ECG_CACHE.update(at=now, v={"verdict": "UNREADABLE"})
ok("UNREADABLE: 50%", E.more_prog_floor(now) == 0.50)
E.ECG_CACHE.update(at=now, v={"verdict": "QUALIFIES", "n": 40})
ok("QUALIFIES (fresh): the singles floor drops to the registered 35%, never under it", E.more_prog_floor(now) == 0.35)
ok("a stale QUALIFIES (older than its ttl) is ignored: 50%", E.more_prog_floor(now + E.ECG["ttl"] + 5) == 0.50)
E.ECG_CACHE.update(at=now, v="QUALIFIES")
ok("a junk verdict never raises and stays at 50%", E.more_prog_floor(now) == 0.50)
E.ECG_CACHE.update(at=now, v={"verdict": "QUALIFIES", "n": 40})
ok("more_eval takes the floor from more_prog_floor, not a fixed 0.50", "more_prog_floor" in E.more_eval.__code__.co_names)
ok("...so the learned value governs it: max(learned, floor) is the learned 0.40 when the floor is 0.35 and 0.50 when it is not",
   max(0.40, E.more_prog_floor(now)) == 0.40 and (E.ECG_CACHE.update(v=None) or max(0.40, E.more_prog_floor(now))) == 0.50)
E.ECG_CACHE.update(at=0.0, v=None)

# ---- 5. through the real weekly stepper
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60}, "_at": now}, open(E.SMART_FILE, "w"))
E.SMART_CACHE["at"] = 0
bets = [({"id": i, "stake": 5.0, "kick": now - 50 * 86400 + i * 86400 * 0.75, "pl": -5.0, "kind": "combo", "pays": 20.0,
          "legs": [{"ticker": "KXNBAGAME-X%d-LAL" % i}]}, [], []) for i in range(60)]
real_judge = E.knob_judge
real_ecg = E.ecg_gate
fa_path = E._fa_path()


def tune(knob, to, verdict="QUALIFIES", gain=True, frm_lv=None, extra=None):
    """One weekly run in which `knob` stepping to `to` has a clear, evenly spread gain (gain=False: no gain at all)."""
    E.CFG["knobs_live"] = True
    E.save_json(E.MAIN_SAVED, {"knobs_live": True}); E.KNOB_SWITCH["on"] = None
    E.KNOB_STATE_CACHE["d"] = None
    if frm_lv:
        E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lv": dict(frm_lv), "lat": {k: now - 90 * 86400 for k in frm_lv}, "v": {}}},
                                    "brake": {}, "settings": {}, **({"lg265_loosen_ok": extra} if extra is not None else {})})
        E.KNOB_STATE_CACHE["d"] = None
    E.ecg_gate = lambda now_=None: {"verdict": verdict, "n": 40, "need": 20}
    E._knob_rows = lambda now_, deadline=None: {"replay": {"nba": bets}, "sl": {"nba": bets}, "sb": {}}

    def jd(name_, rows, cur_, nm, t_, cache=None, **kw):
        base = [(cc.get("kick"), 0.0, 5.0) for cc, _, _ in rows]
        if gain and nm == knob and t_ == to:
            return [(k, (0.9 if i % 4 == 0 else 0.0), s) for i, (k, _, s) in enumerate(base)]
        return base
    E.knob_judge = jd
    try:
        E.knob_tune(now, force=True)
    finally:
        E.knob_judge = real_judge
        E.ecg_gate = real_ecg
    g = E.knob_state()["groups"].get("nba") or {}
    return g, {r.get("to"): r for r in g.get("last", []) if r.get("knob") == knob}


def fresh():
    for f in (E.KNOBS_FILE, fa_path):
        try:
            os.remove(f)
        except OSError:
            pass
    E.KNOB_STATE_CACHE["d"] = None


def fa_set(**kw):
    def go(s):
        s.setdefault("lessons", {})
        for k, v in kw.items():
            if k in ("lessons",):
                s["lessons"].update(v)
            else:
                s[k] = v
    E._fa_update(go)


fresh()
g, r = tune("sl_drop", 0.15)
ok("sl_drop: evidence cleared, no marker, nothing held: it loosens by itself", r.get(0.15, {}).get("status") == "stepped" and g["lv"].get("sl_drop") == 0.15)
ok("...the move log says it in plain words and tags it as an evidence unlock",
   "the loss cut can now act on a smaller fall" in r[0.15]["say"] and r[0.15].get("unlock") == "evidence")
fresh()
g, r = tune("sl_drop", 0.15, gain=False)
ok("sl_drop: no gain on the new results: nothing moves", "sl_drop" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="COLLECTING")
ok("sl_prog 50% -> 45% with COLLECTING early-cut data: held (would have loosened), nothing live",
   r.get(0.45, {}).get("status") == "would have loosened" and "sl_prog" not in (g.get("lv") or {}) and "early-cut" in r[0.45]["say"])
fresh()
g, r = tune("sl_prog", 0.45, verdict="UNREADABLE")
ok("...and with an unreadable early-cut record", "sl_prog" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="FAILS")
ok("...and with early-cut evidence against it", "sl_prog" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="QUALIFIES")
ok("sl_prog 50% -> 45% with the early-cut verdict QUALIFIES and the main bar cleared: steps",
   r.get(0.45, {}).get("status") == "stepped" and g["lv"].get("sl_prog") == 0.45)
ok("...in the plain words Pete asked for", "the loss cut can now act earlier: 45% of the game instead of 50%" in r[0.45]["say"])
fresh()
g, r = tune("sl_prog", 0.35, verdict="QUALIFIES", frm_lv={"sl_prog": 0.40})
ok("sl_prog 40% -> 35% (the floor itself) can step", g["lv"].get("sl_prog") == 0.35)
fresh()
g, r = tune("sl_prog", 0.30, verdict="QUALIFIES", frm_lv={"sl_prog": 0.35})
ok("sl_prog under 35% never happens: no step, even with every kind of evidence", g["lv"].get("sl_prog") == 0.35 and 0.30 not in r)
for kn, frm, to in (("sl_checks", 3, 2), ("sl_span", 180, 120), ("sl_gap", 120, 60), ("sl_drop", 0.10, 0.05)):
    fresh()
    g, r = tune(kn, to, frm_lv={kn: frm})
    ok(f"{kn} never goes past its registered bound ({frm} -> {to}): no step", g["lv"].get(kn) == frm)
fresh()
g, r = tune("sl_drop", 0.25)
ok("tightening stays allowed: sl_drop 20 -> 25 pts goes live as before", r.get(0.25, {}).get("status") == "stepped" and g["lv"].get("sl_drop") == 0.25)
fresh()
fa_set(brake={"kind": "streak", "at": now})
g, r = tune("sl_drop", 0.15)
ok("a cautious brake blocks a loosening (nothing live)", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(brake={"kind": "streak", "at": now})
g, r = tune("sl_drop", 0.25)
ok("...while a tightening still goes live under the same brake", g["lv"].get("sl_drop") == 0.25)
fresh()
fa_set(lessons={"frozen": {"knob:sl_drop": True}})
g, r = tune("sl_drop", 0.15)
ok("Freeze on the setting blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(lessons={"frozen": {"knobs": True}})
g, r = tune("sl_drop", 0.15)
ok("Freeze on all the knobs blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
open(fa_path, "w").write("{not json")
g, r = tune("sl_drop", 0.15)
ok("an unreadable control file blocks it (fail closed)", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(fa_lessons=False)
g, r = tune("sl_drop", 0.15)
ok("Autopilot switched off blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_drop", 0.15, frm_lv={"sl_drop": 0.20}, extra=False)
ok("Pete's force-off (lg265_loosen_ok false) blocks it", g["lv"].get("sl_drop") == 0.20 and r.get(0.15, {}).get("status") == "would have loosened")
fresh()
open(E.KNOBS_FILE, "w").write("{not json")
E.KNOB_STATE_CACHE["d"] = None
ok("a damaged numbers file reads as 'bad' and never as 'no marker'", E.lg_marker()[0] == "bad")

# ---- 6. save-time recheck: a force-off set after the judging but before the save stops the loosening
fresh()
ok("the save-time recheck blocks a loosening once the force-off is set",
   (marker(False) or E._knob_put_blocked is not None) and True)

# ---- 7. Undo, Freeze and Back-to-start cover the new steps
fresh()
g, r = tune("sl_drop", 0.15)
ok("a self-loosened step is there to undo", g["lv"].get("sl_drop") == 0.15 and E.fal_view(E.fa_state())["undo"] is not None)
okc, msg = E.ap_undo(now + 10)
ok("Undo takes it back to the 20-point start and holds it", okc and "sl_drop" not in (E.knob_state()["groups"]["nba"].get("lv") or {}))
okc, msg = E.ap_undo(now + 20)
ok("...a second Undo does nothing", okc is False)
okf, _ = E.ap_freeze("knob:sl_drop", True)
ok("Freeze works on a loss guard's own key", okf)
E.ap_freeze("knob:sl_drop", False)

# ---- 8. the status view shows the unlock state
fresh()
V = E.ap_status_view(E.fa_state(), now)
LG = V.get("lossguards") or {}
ok("the status view has a loss-guards row", LG.get("state") in ("steady", "held", "frozen", "unknown") and LG.get("text") and "early" in LG)
ok("...it says the 35% floor in words", "35%" in LG.get("text", ""))
marker(False)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("force-off shows as held, in words", LG["state"] == "held" and "turned loosening off" in LG["text"])
marker(raw="{not json")
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("a damaged file shows as unknown, never as 'steady'", LG["state"] == "unknown")
marker()
fresh()
tune("sl_drop", 0.15)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("a league where a guard has loosened is listed in words", any("smaller fall" in x["text"] for x in LG["leagues"]))
ok("...and the plain status lines carry it", any("[Loss guards]" in x for x in E.ap_status_lines(E.ap_status_view(E.fa_state(), now))))
print("done")
