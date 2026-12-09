# CHECK: group=engine
# The live state recorder (H3, measure-only): bounded drop-oldest queue, every exception swallowed and counted, retention and size cap,
# change-only ESPN rows, the master switch (off = nothing written), the Kalshi rate rules (account cooldown skips it, 429 backs it off,
# a per-minute budget), no write into the engine's price caches, and that it never touches the sell path (no money lock named, none
# taken: it finishes while the sale locks are held). No network: the book read is faked.
import os, re, time, tempfile, threading, sqlite3, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()
T1, T2 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19LALBOS-BOS"
FLAG = {"on": True}
E.shared_flag = lambda key, default=True, strict=False: FLAG["on"]
E.leg_score = lambda l: {"state": "in"}
E.acct_cooldown_left = lambda now=None: COOL["v"]
COOL = {"v": 0.0}
CALLS = []


def fake_fetch(tks):
    CALLS.append(list(tks))
    return {t: (0.40, 0.44) for t in tks}


def fresh(name="r.db"):
    """A clean recorder: new file, empty queue and counters, switch on, targets = the two LAL/BOS markets in play."""
    if E.LR_ST["db"] is not None:
        try:
            E.LR_ST["db"].close()
        except Exception:
            pass
    E.LR.update(file=os.path.join(TMP, name + str(time.time_ns())), fetch=fake_fetch, q_max=20000, poll_every=2.0, calls_per_min=30,
                keep_days=30, max_mb=400, stale=15.0, heartbeat=10.0)
    E.LR_ST.update(q=None, drops=0, errors=0, rows=0, last_write=0.0, wrote=[], last_q={}, game_sig={}, poll_at=0.0, calls=[],
                   back_until=0.0, fails=0, flag=(0.0, False), db=None, db_fail_at=0.0, prune_at=0.0, meta_at=0.0, view=(0.0, None))
    FLAG["on"] = True; COOL["v"] = 0.0; CALLS.clear()
    E.PRICE_WATCH.clear(); E.PRICE_SEEN.clear(); E.SCORES_BY.clear(); E.ACCT_POS.update(at=0, items=[])
    E.PRICE_WATCH[T1] = (NOW + 9999, NOW - 600); E.PRICE_WATCH[T2] = (NOW + 9999, NOW - 600)


def game(me, opp, detail="5:32 - 2nd Quarter", ball=False):
    g = {"game": "401", "state": "in", "abbr": "LAL", "opp_abbr": "BOS", "me": me, "opp": opp, "detail": detail, "ball": ball, "frac": 0.4}
    h = dict(g, abbr="BOS", opp_abbr="LAL", me=opp, opp=me, ball=False)
    E.SCORES_BY["nba"] = {"at": time.time(), "by": {"Lakers": [g], "Celtics": [h]}}


def rows(sql):
    db = sqlite3.connect(E.LR["file"])
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


# ---- 1. bounded queue: overflow drops the OLDEST and counts it
fresh(); E.LR["q_max"] = 5
for i in range(8):
    E.lr_enqueue("q", (i,))
ok("queue overflow: only the newest 5 kept, the oldest dropped", [r[0] for _, r in E.LR_ST["q"]] == [3, 4, 5, 6, 7])
ok("queue overflow: drops counted (3)", E.LR_ST["drops"] == 3)
E.LR["q_max"] = 20000

# ---- 2. exceptions never propagate, and are counted
fresh()
E.leg_score = lambda l: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    n = E.lr_tick(NOW)
    ok("a failing score read: tick returns, nothing raised", n == 0)
except Exception:
    ok("a failing score read: tick returns, nothing raised", False)
E.leg_score = lambda l: {"state": "in"}
fresh(); E.LR["fetch"] = lambda tks: (_ for _ in ()).throw(RuntimeError("kalshi down"))
try:
    E.lr_tick(NOW); r = True
except Exception:
    r = False
ok("a failing book read never propagates and is counted", r and E.LR_ST["errors"] >= 1)
fresh(); E.LR["file"] = os.path.join(TMP, "no_such_dir", "x.db")
try:
    E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); w = E.lr_flush(NOW); r = True
except Exception:
    r, w = False, -1
ok("an unopenable database: flush returns 0, nothing raised, recorder silently off", r and w == 0 and E.LR_ST["db"] is None)
fresh(); E.lr_enqueue("bad", object())
try:
    E.lr_flush(NOW); r = True
except Exception:
    r = False
ok("a bad row never raises out of flush", r)

# ---- 3. quotes: written, change-only plus heartbeat; no write into the engine's price caches
fresh()
E.BOOK_DEPTH.clear(); before = (dict(E.PRICE_SEEN), dict(E.BOOK_DEPTH))
ok("tick queues one quote row per market", E.lr_tick(NOW) == 2 and len(CALLS) == 1 and sorted(CALLS[0]) == sorted([T1, T2]))
ok("the poll did not write PRICE_SEEN or BOOK_DEPTH", (dict(E.PRICE_SEEN), dict(E.BOOK_DEPTH)) == before)
ok("same prices a second later: no new rows (change-only)", E.lr_tick(NOW + 1) == 0)
ok("the poll respects poll_every (no second call at +1 s)", len(CALLS) == 1)
ok("heartbeat after 10 s writes a row even if unchanged", E.lr_tick(NOW + 11) == 2)
E.lr_flush(NOW + 12)
ok("flush wrote the rows with mid", rows("select count(*), min(mid) from lt_quote")[0] == (4, 0.42))
ok("rows are probabilities, no dollars: ask <= 1", rows("select max(ask) from lt_quote")[0][0] <= 1.0)

# ---- 4. ESPN rows are written only on change
fresh(); game(50, 48); E.LR["heartbeat"] = 1e9
ok("first sight of a game in play: one state row", len([1 for k, r in (E.LR_ST["q"] or [])]) == 0 and E.lr_tick(NOW) == 3)
ok("unchanged state: no new state row", E.lr_tick(NOW + 3) == 0)
game(53, 48)
ok("score change: one new state row", E.lr_tick(NOW + 6) == 1)
game(53, 48, "5:20 - 2nd Quarter")
ok("clock change: one new state row", E.lr_tick(NOW + 9) == 1)
game(53, 48, "5:20 - 2nd Quarter", ball=True)
ok("possession change: one new state row", E.lr_tick(NOW + 12) == 1)
E.lr_flush(NOW + 13)
r = rows("select team_a, team_b, score_a, score_b, period, clock, poss from lt_game order by ts")
ok("state rows hold teams, scores, period, clock, possession", len(r) == 4 and r[0] == ("BOS", "LAL", 48, 50, "2nd Quarter", "5:32", "") and r[3][6] == "LAL")
fresh(); game(50, 48); E.SCORES_BY["nba"]["by"]["Lakers"][0]["state"] = "post"; E.SCORES_BY["nba"]["by"]["Celtics"][0]["state"] = "post"
ok("a finished game gets no state row", len(E.lr_game_rows({T1: "nba"}, NOW)) == 0)

# ---- 5. the master switch: off = nothing written
fresh(); FLAG["on"] = False; game(50, 48)
ok("switch off: tick queues nothing and polls nothing", E.lr_tick(NOW) == 0 and not CALLS and not E.LR_ST["q"])
FLAG["on"] = True; E.lr_tick(NOW + 100); FLAG["on"] = False; E.LR_ST["flag"] = (0.0, False)
E.lr_flush(NOW + 101)
ok("switch turned off with rows queued: flush writes nothing", not os.path.exists(E.LR["file"]) or rows("select count(*) from lt_quote")[0][0] == 0)
ok("switch off: the view says off", E.live_recorder_view(NOW + 102)["on"] is False)
E.ROLE_BACKUP = True; FLAG["on"] = True; E.LR_ST["flag"] = (0.0, False)
ok("the Pi (backup role) never records and never starts", E.lr_on(NOW) is False and E.lr_start() is False)
E.ROLE_BACKUP = False

# ---- 6. Kalshi rate rules
fresh(); COOL["v"] = 12.0
ok("account cooldown active: no Kalshi call at all", E.lr_tick(NOW) == 0 and not CALLS)
COOL["v"] = 0.0
fresh(); E.LR["fetch"] = lambda tks: (CALLS.append(1), (_ for _ in ()).throw(RuntimeError("status 429")))[1]
E.lr_tick(NOW); first = len(CALLS)
E.lr_tick(NOW + 2.5); E.lr_tick(NOW + 4)
ok("a 429 backs off (5 s): no call inside the back-off", first == 1 and len(CALLS) == 1 and E.LR_ST["back_until"] > NOW + 4)
E.lr_tick(NOW + 6)
ok("after the back-off it tries again, and the back-off doubles", len(CALLS) == 2 and E.LR_ST["fails"] == 2 and E.LR_ST["back_until"] >= NOW + 6 + 10)
ok("it never starts the shared account cooldown", E.ACCT_COOL["until"] == 0.0)
fresh(); E.LR["calls_per_min"] = 3; E.LR["poll_every"] = 0.0
for i in range(10):
    E.lr_poll([T1], NOW + i)
ok("per-minute budget caps the calls", len(CALLS) == 3)
fresh(); E.PRICE_SEEN[T1] = (NOW - 2, 0.30, 0.33, None); E.LR["fetch"] = lambda tks: {}
E.LR_ST["back_until"] = NOW + 99
ok("in a back-off the engine's own fresh price is used (no call)", [r[1] for r in E.lr_quote_rows({T1: "nba"}, {}, NOW)] == [T1])

# ---- 7. retention and size cap
fresh(); db = E.lr_db()
old, new = NOW - 40 * 86400, NOW - 3600
db.executemany(E._LR_INS["q"], [(old, T1, "nba", "e", .4, .44, .42, "book"), (new, T1, "nba", "e", .4, .44, .42, "book")])
db.executemany(E._LR_INS["g"], [(old, "nba", "401", "BOS", "LAL", 1, 2, "p", "c", "", .1), (new, "nba", "401", "BOS", "LAL", 1, 2, "p", "c", "", .1)])
ok("prune: old rows go, recent stay", E.lr_prune(NOW) == 2 and rows("select count(*) from lt_quote")[0][0] == 1 and rows("select count(*) from lt_game")[0][0] == 1)
fresh(); db = E.lr_db()
db.execute("begin"); db.executemany(E._LR_INS["q"], [(NOW - i, T1, "nba", "e", .4, .44, .42, "book") for i in range(60000)]); db.execute("commit")
E.LR["max_mb"] = 0.5
E.lr_prune(NOW)
pg = (db.execute("pragma page_count").fetchone()[0] - db.execute("pragma freelist_count").fetchone()[0]) * db.execute("pragma page_size").fetchone()[0]
ok("size cap: the oldest rows go until the file is under the cap", pg <= 0.5 * 1048576 and 0 < rows("select count(*) from lt_quote")[0][0] < 60000)
ok("the file is in WAL mode", db.execute("pragma journal_mode").fetchone()[0] == "wal")

# ---- 8. batched inserts with executemany
fresh(); n = {"many": 0}
E.lr_db()
class Spy:
    def __init__(s, d): s.d = d
    def executemany(s, *a): n["many"] += ("lt_quote" in a[0]); return s.d.executemany(*a)
    def __getattr__(s, k): return getattr(s.d, k)
    in_transaction = False
real = E.LR_ST["db"]; E.LR_ST["db"] = Spy(real); E.LR["batch"] = 100
for i in range(250):
    E.lr_enqueue("q", (NOW + i, T1, "nba", "e", .4, .44, .42, "book"))
E.lr_flush(NOW)
ok("250 rows in batches of 100 = 3 transactions of executemany", n["many"] == 3 and rows("select count(*) from lt_quote")[0][0] == 250)
E.LR_ST["db"] = real; E.LR["batch"] = 2000

# ---- 9. the sell path: never named, never locked
i = ENG.index("# ---- live state recorder (H3)"); j = ENG.index("# ---- signal events (news + game context recorder")
BLOCK = ENG[i:j]
CODE = "\n".join(l for l in BLOCK.splitlines() if not l.lstrip().startswith("#"))
for bad in ("_SQ", "_SLOCK", "SELL_LOG_LOCK", "STORE", "kalshi_send", "_signed", "_order_create", "_order_cancel", "auto_sell", "place_",
            "hedge", "store_x", "store_rows", "panel_tx", "BOOK_DEPTH", "_book_keep", "books_batch", "book_depth", "price_seen_book",
            "acct_cooldown_start", "acct_cooldown_clear", "SELL_", "RESTRICT_LOCK"):
    ok(f"recorder source never mentions {bad}", bad not in CODE)
ok("recorder source never writes PRICE_SEEN / PRICE_WATCH", not re.search(r"PRICE_(SEEN|WATCH)\s*(\[[^\]]*\]\s*=[^=]|\.(update|pop|clear|setdefault))", CODE))
fresh(); game(50, 48); done = {}
def work():
    try:
        done["n"] = E.lr_tick(NOW); done["w"] = E.lr_flush(NOW + 1)
    except Exception as err:
        done["err"] = err
locks = [E._SQ["sell"], E._SQ["buy"], E._SQ["lock"], E._SLOCK, E.SELL_LOG_LOCK]
for l in locks:
    l.acquire()
th = threading.Thread(target=work, daemon=True); th.start(); th.join(8)
for l in locks:
    l.release()
ok("with every sale / buy / history lock HELD, the recorder still finishes and writes", not th.is_alive() and "err" not in done and done.get("w", 0) > 0)

# ---- 10. status line, report tool, registration
fresh(); game(50, 48); E.lr_tick(NOW); E.lr_flush(time.time()); E.lr_meta(time.time(), True); E.LR_ST["view"] = (0.0, None)
v = E.live_recorder_view()
ok("status line: rows/min, drops and last write age, no dollar amounts", v["on"] and "rows/min" in v["line"] and "dropped" in v["line"] and "last write" in v["line"] and "$" not in v["line"])
fa = E.full_auto_view() if hasattr(E, "full_auto_view") else {}
ok("the health view carries the recorder line", "recorder" in fa and "$" not in str(fa.get("recorder")))
spec2 = importlib.util.spec_from_file_location("rep", os.path.join(os.environ.get("REPO", "."), "tools", "live_ticks_report.py")); rep = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(rep)
E.LR_ST["db"].execute(E._LR_INS["q"], (NOW + 100, T1, "nba", "LAL", .4, .44, .42, "book"))
r = rep.report(E.LR["file"], gap=20)
ok("report: counts per league and game, a gap found, drop rate", r["quotes"]["nba"] and r["states"]["nba"] and r["gap_count"] >= 1 and 0 <= r["drop_rate"] < 1)
ok("report CLI runs", rep.main([E.LR["file"]]) == 0)
ok("CFG default is on", E.DEFAULTS.get("live_recorder") is True)
W = open("wtest/combo_watcher.py").read()
def tup(src, name):
    m = re.search(r"^\s*" + name + r"\s*=\s*\((.*?)\)\s*$", src, re.S | re.M)
    return set(re.findall(r'"([a-z_0-9]+)"', m.group(1))) if m else set()
ok("live_recorder in SHARED_KEYS and WATCHER_SYNCED", "live_recorder" in E.SHARED_KEYS and "live_recorder" in E.WATCHER_SYNCED)
ok("live_recorder in the watcher's SYNCED and SET_KEYS", "live_recorder" in tup(W, "SYNCED") and "live_recorder" in tup(W, "SET_KEYS"))
ok("the watcher starts it only off the Pi", "E.lr_start()" in W and re.search(r"if not backup:\s*\n\s*E\.lr_start\(\)", W) is not None)
