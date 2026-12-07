# CHECK: group=engine
# (#171 follow-up) The watcher loads TWO engine copies on ONE history database: E (the live loop; queues the early-cut and loss-cut shadow rows and
# reads the early-cut verdict in the sell path) and H (the odds engine; runs the sale follow-up pass that used to be the only writer). A row queued
# in E's memory was never written, and the verdict E's sell path reads was only ever refreshed in H's memory. This test loads TWO copies the way
# the watcher does: before the fix, copy 2's follow-up pass writes 0 of copy 1's rows; the queuing copy's own flush now writes them, once, and
# fills its own verdict cache. Fake data; no network, nothing trades.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

def load(name):
    spec = importlib.util.spec_from_file_location(name, "wahome/engine.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m
E, H = load("E1"), load("H1")                       # E: the live loop's copy, H: the odds engine's copy
db = os.path.join(tempfile.mkdtemp(), "h.db")
for m in (E, H):
    m.store_open(db); m.HERE = tempfile.mkdtemp()
    m._market_results = lambda tks, failed=None: {}   # no network in the follow-up pass
    m.requests.get = lambda *a, **k: (_ for _ in ()).throw(OSError("no network in this test"))
now = time.time()
n = lambda m, t: m.store_rows("select count(*) n from %s" % t)[0]["n"]
T = "KXNBAGAME-26NOV19LALBOS-LAL"
PR = {"prog": 0.50, "drop": 0.20, "key": None}
early = {"state": "in", "frac": 0.7, "detail": "Q1 4:00", "brk": False, "me": 20, "opp": 35, "wp": 0.1}
lrow = {"ts": now, "ticker": T, "kind": "combo", "side": "yes", "league": "nba", "game": "G", "guard": "ok", "p": 0.2,
        "would_veto": 1, "acted": 0, "why": "", "frac": 0.4}

# 1. the bug: E queues, H's follow-up pass cannot see E's memory
E._ecs_note(T, "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
E._lcs_note(dict(lrow))
ok("E queued one early-cut row and one loss-cut row in ITS memory", len(E.ECS_BUF["rows"]) == 1 and len(E.LCS_BUF["rows"]) == 1)
ok("H's buffers are a separate copy: empty", not H.ECS_BUF["rows"] and not H.LCS_BUF["rows"])
H.ecs_tick(now); H.lcs_resolve(now)
ok("H's follow-up pass writes none of E's rows (the old behaviour)", n(H, "early_cut_shadow") == 0 and n(H, "loss_cut_state") == 0)
ok("...and E's rows are still waiting in E", len(E.ECS_BUF["rows"]) == 1 and len(E.LCS_BUF["rows"]) == 1)

# 2. the fix: E flushes its own queues
w = E.shadow_flush(now)
ok("E's own flush writes both rows", w == 2 and n(H, "early_cut_shadow") == 1 and n(H, "loss_cut_state") == 1)
ok("E's queues are empty afterwards", not E.ECS_BUF["rows"] and not E.LCS_BUF["rows"])
ok("a second flush (either copy) writes nothing more: no double insert", E.shadow_flush(now) == 0 and H.shadow_flush(now) == 0
   and H.ecs_tick(now) == 0 and n(H, "early_cut_shadow") == 1 and n(H, "loss_cut_state") == 1)
E._ecs_note(T, "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)    # inside the gap for the same pick: not queued twice
ok("the same pick inside the gap is not queued again", not E.ECS_BUF["rows"])

# 3. rows queued in BOTH copies each land exactly once
H._ecs_note("KXNBAGAME-26NOV19LALBOS-BOS", "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
E._ecs_note("KXNBAGAME-26NOV19MIAORL-MIA", "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
E.shadow_flush(now); H.shadow_flush(now); E.shadow_flush(now); H.ecs_tick(now)
ok("one row per queued pick across both copies, none twice", n(H, "early_cut_shadow") == 3
   and n(H, "early_cut_shadow") == len({r["ticker"] for r in H.store_rows("select ticker from early_cut_shadow")}))

# 4. the verdict E's sell path reads is refreshed by E itself (H's cache never reaches it)
def qual(i):
    tk = "KXNBAGAME-26NOV%04dLALBOS-LAL" % i
    return (now - 86400 * 40 + i * 3600, tk, "yes", "nba", tk.rsplit("-", 1)[0], 0.47, 0.30, 0.50, 0.52, 0)
for i in range(30):
    H.store_x("insert into early_cut_shadow(ts, ticker, side, league, game, played, mq, bid, ask, leg_out) values(?,?,?,?,?,?,?,?,?,?)", qual(i))
E.ECG_CACHE.update(at=0.0, v=None); H.ECG_CACHE.update(at=0.0, v=None)   # earlier flushes already read the (then empty) table
ok("before: E's verdict cache is empty, so the floor is the 50% start", E.ecg_cached(now) is None and E.more_prog_floor(now, "nba") == 0.50)
H.ecg_gate(now)
ok("H refreshing ITS OWN cache does not reach E (the old behaviour)", E.ecg_cached(now) is None and E.more_prog_floor(now, "nba") == 0.50)
E.shadow_flush(now)
v = E.ecg_cached(now)
ok("E's own flush fills E's verdict cache from the shared table", v is not None and v["verdict"] == "QUALIFIES")
ok("...and E's sell path now gets the league's learned floor (under 50%, never under the 35% outer floor)",
   E.SL_PROG_FLOOR <= E.more_prog_floor(now, "nba") < 0.50 and E.more_prog_floor(now, "nfl") == 0.50)
at = E.ECG_CACHE["at"]
E.shadow_flush(now + 60)
ok("the verdict is refreshed at most every 30 minutes", E.ECG_CACHE["at"] == at)
E.shadow_flush(now + 1900)
ok("...and again once it is older than that", E.ECG_CACHE["at"] == now + 1900)

# 5. fail closed and error-swallowing
E.ecg_load_rows = lambda: (_ for _ in ()).throw(OSError("db gone"))
E.shadow_flush(now + 4000)
ok("an unreadable table: UNREADABLE and every floor back to 50%", E.ecg_cached(now + 4000)["verdict"] == "UNREADABLE" and E.more_prog_floor(now + 4000, "nba") == 0.50)
E._ecs_note("KXNBAGAME-26NOV19XXXYYY-X", "yes", 0.6, 0.15, PR, early, now, 0.3)
E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    r = E.shadow_flush(now + 9000); raised = False
except Exception:
    raised = True
ok("a database error inside the flush never raises", not raised)
E.STORE["db"] = None
ok("no database: returns 0, no raise", E.shadow_flush(now + 9100) == 0)
# 6. production wiring: the real watcher starts the flush thread on E inside main() and on A inside webapp_main() (a mutant without either fails here)
import ast
tree = ast.parse(open(os.path.join(os.environ["REPO"], "watcher", "combo_watcher.py")).read())
def starts_flush(fn, who):
    f = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == fn), None)
    for c in ast.walk(f) if f else ():
        if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "Thread":
            kw = {k.arg: k.value for k in c.keywords}
            if isinstance(kw.get("target"), ast.Name) and kw["target"].id == "shadow_flush_loop" and isinstance(kw.get("args"), ast.Tuple) \
                    and [getattr(a, "id", None) for a in kw["args"].elts] == [who] and any(
                        isinstance(k.value, ast.Constant) and k.arg == "daemon" and k.value.value is True for k in c.keywords):
                return True
    return False
ok("main() starts shadow_flush_loop(E) on a daemon thread", starts_flush("main", "E"))
ok("webapp_main() starts shadow_flush_loop(A) on a daemon thread", starts_flush("webapp_main", "A"))

# 7. nice-to-haves: the leg_fracs insert branch, and the same pick queued in BOTH copies
E2, H2 = load("E2c"), load("H2c")
db2 = os.path.join(tempfile.mkdtemp(), "h2.db")
for m in (E2, H2):
    m.store_open(db2); m.HERE = tempfile.mkdtemp()
    m._market_results = lambda tks, failed=None: {}
    m.requests.get = lambda *a, **k: (_ for _ in ()).throw(OSError("no network in this test"))
E2._lcs_note(dict(lrow, ticker="KXNBAGAME-26NOV19AAABBB-AAA", leg_fracs='[{"tk": "A", "frac": 0.4}]'))
E2._lcs_note(dict(lrow, ticker="KXNBAGAME-26NOV19CCCDDD-CCC"))
E2.shadow_flush(now)
got = {r["ticker"]: r["leg_fracs"] for r in E2.store_rows("select ticker, leg_fracs from loss_cut_state")}
ok("a loss-cut row with leg_fracs lands with it, one without lands NULL", got.get("KXNBAGAME-26NOV19AAABBB-AAA") == '[{"tk": "A", "frac": 0.4}]'
   and got.get("KXNBAGAME-26NOV19CCCDDD-CCC") is None and len(got) == 2)
E2._ecs_note(T, "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)
H2._ecs_note(T, "yes", 0.6, 0.15, PR, early, now - 7200, 0.3)      # the same pick seen by both copies: one row each (separate queues), none lost
E2.shadow_flush(now); H2.shadow_flush(now)
ok("the same pick queued in both copies: both rows kept, each written once", n(H2, "early_cut_shadow") == 2)
E2.shadow_flush(now); H2.shadow_flush(now); H2.ecs_tick(now)
ok("...and flushing again writes nothing more", n(H2, "early_cut_shadow") == 2)

# 8. (#198 review) a LEGACY smart-table sl_prog under 50% must never go live on the lenient verdict E now refreshes
import json
E3 = load("E3c")
E3.store_open(os.path.join(tempfile.mkdtemp(), "h3.db")); E3.HERE = tempfile.mkdtemp()
E3._market_results = lambda tks, failed=None: {}
E3.requests.get = lambda *a, **k: (_ for _ in ()).throw(OSError("no network in this test"))
E3.SMART_FILE = os.path.join(E3.HERE, "smart.json"); E3.KNOBS_FILE = os.path.join(E3.HERE, "knobs.json"); E3.MAIN_SAVED = os.path.join(E3.HERE, "main.json")
SLT = "KXNBAGAME-26NOV19LALBOS-LAL"
for i in range(20):                                              # 20 qualifying nba rows: the lenient (live) verdict says QUALIFIES, the strict bar (30) would not
    tk = "KXNBAGAME-26NOV%04dLALBOS-LAL" % i
    E3.store_x("insert into early_cut_shadow(ts, ticker, side, league, game, played, mq, bid, ask, leg_out) values(?,?,?,?,?,?,?,?,?,?)",
               (now - 86400 * 40 + i * 3600, tk, "yes", "nba", tk.rsplit("-", 1)[0], 0.47, 0.30, 0.50, 0.52, 0)) if E3._ecs_table() else None
E3.shadow_flush(now)
v3 = E3.ecg_cached(now)
ok("setup: the live verdict on 20 rows QUALIFIES for nba below 50%", v3 is not None and v3["verdict"] == "QUALIFIES" and E3.more_prog_floor(now, "nba") < 0.50)
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60, "sl_prog": 0.40, "sl_drop": 0.15}, "_at": now}, open(E3.SMART_FILE, "w"))
for sw in (False, True):                                         # self-tuning switch off (smart-table branch) and on (_knob_own_live fallback)
    E3.CFG["knobs_live"] = sw; E3.save_json(E3.MAIN_SAVED, {"knobs_live": sw}); E3.KNOB_SWITCH["on"] = None
    E3.save_json(E3.KNOBS_FILE, {}); E3.KNOB_STATE_CACHE["d"] = None; E3.SMART_CACHE["at"] = 0
    sp = E3.stoploss_params([SLT])
    ok(f"legacy smart sl_prog 0.40 + lenient verdict, switch {'on' if sw else 'off'}: the loss cut stays at the 50% start", sp["prog"] == 0.50 and not sp.get("early"))
ok("the display path (_knob_sl) shows the same 50%", E3._knob_sl("nba", E3.smart_table())[0]["prog"] == 0.50)
# a stepper-written value (lv, newer than the smart table) is still allowed under 50%, backed by the verdict
E3.CFG["knobs_live"] = True; E3.save_json(E3.MAIN_SAVED, {"knobs_live": True}); E3.KNOB_SWITCH["on"] = None
E3.save_json(E3.KNOBS_FILE, {"groups": {"nba": {"lv": {"sl_prog": 0.40}, "lat": {"sl_prog": now + 10}, "v": {}}}, "brake": {}, "settings": {}})
E3.KNOB_STATE_CACHE["d"] = None; E3.SMART_CACHE["at"] = 0
sp = E3.stoploss_params([SLT])
ok("a stepper-written 40% (lv) is still honoured while the verdict backs it", sp["prog"] == 0.40 and sp.get("early") is True)
