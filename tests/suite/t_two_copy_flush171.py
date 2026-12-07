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
ok("the watcher starts the flush on its own thread, not the live loop's",
   "shadow_flush_loop" in open(os.path.join(os.environ["REPO"], "watcher", "combo_watcher.py")).read())
