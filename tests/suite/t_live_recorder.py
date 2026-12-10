# CHECK: group=engine
# The live state recorder (H3, measure-only): bounded drop-oldest queue, every exception swallowed and counted, retention and size cap,
# change-only ESPN rows, the master switch (off = nothing written), the Kalshi rate rules (account cooldown skips it, 429 backs it off,
# a per-minute budget), no write into the engine's price caches, and that it never touches the sell path (no money lock named, none
# taken: it finishes while the sale locks are held). No outside network: the book read is faked (the HTTP status tests use a stub server on 127.0.0.1).
import os, re, time, tempfile, threading, sqlite3, json, importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()
T1, T2 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19LALBOS-BOS"
FLAG = {"on": True}
E.shared_flag = lambda key, default=True, strict=False: FLAG["on"] and key != "live_recorder_ws"   # the websocket source has its own test (t_live_recorder_ws.py)
REAL_LEG = E.leg_score                      # the engine's own team matcher: the recorder must use it (no stub for the happy path)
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
                   back_until=0.0, fails=0, flag=(0.0, False), db=None, db_fail_at=0.0, prune_at=0.0, meta_at=0.0, view=(0.0, None), err_by={}, slow=0, bad_hist=[], target_at=0.0)
    E.LR_ST.update(log_at=0.0, log_state=None, log_rows=0, held_games=0, unheld_games=0)
    E.LR_ST.update(rr=0, cur=0, curu=0, held=None, cat=(0.0, {}), vac_at=0.0, http=None, legs=(0.0, None, {})); E.LR.update(chunk=100, max_tickers=200, legs_every=60.0, prune_every=3600.0)
    E.leg_score = REAL_LEG; E.LEGS_CACHE = os.path.join(TMP, "no_legs.json")
    FLAG["on"] = True; COOL["v"] = 0.0; CALLS.clear()
    E.PRICE_WATCH.clear(); E.PRICE_SEEN.clear(); E.SCORES_BY.clear(); E.ACCT_POS.update(at=0, items=[])
    E.PRICE_WATCH[T1] = (NOW + 9999, NOW - 600); E.PRICE_WATCH[T2] = (NOW + 9999, NOW - 600)


def espn(code, a, b, day=None, gid="401", me=0, opp=0, detail="5:32 - 2nd Quarter", state="in", ball=None, poss=None, sit=None, home="a"):
    """A game as fetch_scores builds it: one entry per team, filed under the full name, norm_team(name) and '@ABBR'. a / b = (ESPN abbr,
    full name). ball = 'a' / 'b' / None; poss = ESPN's possAbbr (football situation); sit = whether a football situation was sent."""
    day = day or E.ticker_day(T1)
    out = {}
    for (x, xn), (y, yn), mine, theirs, side in (((a), (b), me, opp, "a"), ((b), (a), opp, me, "b")):
        g = {"game": gid, "state": state, "abbr": x, "opp_abbr": y, "opp_name": yn, "me": mine, "opp": theirs, "detail": detail,
             "ball": ball == side, "frac": 0.4, "day": day, "home": home == side, "sport": code}
        if sit:
            g["situation"] = {"possAbbr": poss or "", "possession": ball == side}
        for k in {xn, E.norm_team(xn), "@" + x.upper()}:
            out.setdefault(k, []).append(g)
    E.SCORES_BY[code] = {"at": time.time(), "by": out}


def game(me, opp, detail="5:32 - 2nd Quarter", ball=False):
    espn("nba", ("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), me=me, opp=opp, detail=detail, ball="a" if ball else None)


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
E.leg_score = REAL_LEG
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
ok("state rows hold teams, scores, period, clock, possession (unknown in basketball)", len(r) == 4 and r[0] == ("BOS", "LAL", 48, 50, "2nd Quarter", "5:32", "unknown") and r[3][6] == "LAL")
fresh(); espn("nba", ("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), me=50, opp=48, state="post")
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
db.executemany(E._LR_INS["q"], [(old, T1, "nba", "e", .4, .44, .42, "book", None, None, None), (new, T1, "nba", "e", .4, .44, .42, "book", None, None, None)])
db.executemany(E._LR_INS["g"], [(old, "nba", "401", "BOS", "LAL", 1, 2, "p", "c", "", .1, "unknown"), (new, "nba", "401", "BOS", "LAL", 1, 2, "p", "c", "", .1, "unknown")])
ok("prune: old rows go, recent stay", E.lr_prune(NOW) == 2 and rows("select count(*) from lt_quote")[0][0] == 1 and rows("select count(*) from lt_game")[0][0] == 1)
fresh(); db = E.lr_db()
db.execute("begin"); db.executemany(E._LR_INS["q"], [(NOW - i, T1, "nba", "e", .4, .44, .42, "book", None, None, None) for i in range(60000)]); db.execute("commit")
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
            "acct_cooldown_start", "acct_cooldown_clear", "SELL_", "RESTRICT_LOCK", "combo_legs", "fetch_legs_parallel", "save_json",
            "UNKNOWN_MISSES", "UNKNOWN_READ"):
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
ok("status line: plain English, recording, no jargon, no dollar amounts", v["on"] and v["line"] == "Live recorder: recording live games (last saved a few seconds ago)." and not any(w in v["line"] for w in ("rows", "dropped", "errors", "$")))
fa = E.full_auto_view() if hasattr(E, "full_auto_view") else {}
ok("the health view carries the recorder line", "recorder" in fa and "$" not in str(fa.get("recorder")))
spec2 = importlib.util.spec_from_file_location("rep", os.path.join(os.environ.get("REPO", "."), "tools", "live_ticks_report.py")); rep = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(rep)
E.LR_ST["db"].execute(E._LR_INS["q"], (NOW + 100, T1, "nba", "LAL", .4, .44, .42, "book", None, None, None))
r = rep.report(E.LR["file"], gap=20)
ok("report: counts per league and game, a gap found, drop rate", r["quotes"]["nba"] and r["states"]["nba"] and r["gap_count"] >= 1 and 0 <= r["drop_rate"] < 1)
ok("report CLI runs", rep.main([E.LR["file"]]) == 0)
ok("CFG default is on", E.DEFAULTS.get("live_recorder") is True)
W = open("wtest/combo_watcher.py").read()
def tup(src, name):
    m = re.search(r"^\s*" + name + r"\s*=\s*\((.*?)\)\s*$", src, re.S | re.M)
    return set(re.findall(r'"([a-z_0-9]+)"', m.group(1))) if m else set()
ok("the web app's settings page has the switch, in plain words, no dollar amounts", re.search(r"tgl\('live_recorder','[^']*','[^']*'", open(os.path.join(os.environ.get("REPO", "."), "watcher/spa/settings.js"), encoding="utf-8").read()) is not None
   and "$" not in re.search(r"tgl\('live_recorder'.*", open(os.path.join(os.environ.get("REPO", "."), "watcher/spa/settings.js"), encoding="utf-8").read()).group(0))
ok("live_recorder in SHARED_KEYS and WATCHER_SYNCED", "live_recorder" in E.SHARED_KEYS and "live_recorder" in E.WATCHER_SYNCED)
ok("live_recorder in the watcher's SYNCED and SET_KEYS", "live_recorder" in tup(W, "SYNCED") and "live_recorder" in tup(W, "SET_KEYS"))
ok("the watcher starts it only off the Pi", "E.lr_start()" in W and re.search(r"if not backup:\s*\n\s*try:\s*\n\s*E\.lr_start\(\)", W) is not None)

# ---- 11. team-code matching: the engine's own matcher (leg_score), not a substring test on the ticker
def state_rows(ticker, code):
    return E.lr_game_rows({ticker: code}, NOW)

CASES = [   # (league, ticker, (ESPN abbr, full name) of the ticker's team, the other team, what the case proves)
    ("nba", "KXNBAGAME-26NOV19GSWNYK-GSW", ("GS", "Golden State Warriors"), ("NY", "New York Knicks"), "GS / GSW"),
    ("nba", "KXNBAGAME-26NOV19GSWNYK-NYK", ("NY", "New York Knicks"), ("GS", "Golden State Warriors"), "NY / NYK"),
    ("nba", "KXNBAGAME-26NOV19NOPSAS-NOP", ("NO", "New Orleans Pelicans"), ("SA", "San Antonio Spurs"), "NO / NOP"),
    ("nba", "KXNBAGAME-26NOV19NOPSAS-SAS", ("SA", "San Antonio Spurs"), ("NO", "New Orleans Pelicans"), "SA / SAS"),
    ("nba", "KXNBAGAME-26NOV19UTAWAS-UTA", ("UTAH", "Utah Jazz"), ("WSH", "Washington Wizards"), "UTAH / UTA"),
    ("nba", "KXNBAGAME-26NOV19UTAWAS-WAS", ("WSH", "Washington Wizards"), ("UTAH", "Utah Jazz"), "WSH / WAS"),
    ("nhl", "KXNHLGAME-26NOV19LAKNJD-LAK", ("LA", "Los Angeles Kings"), ("NJ", "New Jersey Devils"), "LA / LAK"),
    ("nhl", "KXNHLGAME-26NOV19LAKNJD-NJD", ("NJ", "New Jersey Devils"), ("LA", "Los Angeles Kings"), "NJ / NJD"),
    ("nhl", "KXNHLGAME-26NOV19TBLSJS-TBL", ("TB", "Tampa Bay Lightning"), ("SJ", "San Jose Sharks"), "TB / TBL"),
    ("nhl", "KXNHLGAME-26NOV19UTAVGK-UTA", ("UTAH", "Utah Mammoth"), ("VGK", "Vegas Golden Knights"), "UTAH / UTA (hockey)"),
    ("nfl", "KXNFLGAME-26NOV19WASJAX-WAS", ("WSH", "Washington Commanders"), ("JAX", "Jacksonville Jaguars"), "WSH / WAS (football)"),
    ("nfl", "KXNFLGAME-26NOV19WASJAX-JAX", ("JAX", "Jacksonville Jaguars"), ("WSH", "Washington Commanders"), "JAX"),
    ("nfl", "KXNFLGAME-26NOV19LARSEA-LAR", ("LAR", "Los Angeles Rams"), ("SEA", "Seattle Seahawks"), "LAR / LA (football)"),
]
for lg, tk, a, b, why in CASES:
    fresh(); espn(lg, a, b, day=E.ticker_day(tk), me=7, opp=3)
    r = state_rows(tk, lg)
    ok(f"{lg} {why}: the game gets a state row", len(r) == 1 and sorted((r[0][3], r[0][4])) == sorted((a[0], b[0])) and {r[0][5], r[0][6]} == {7, 3})
fresh(); E.PICK_NAME["KXNCAAMBGAME-26NOV19DUKEUNC-DUKE"] = "Duke"
espn("ncaamb", ("DUKE", "Duke Blue Devils"), ("UNC", "North Carolina Tar Heels"), day=E.ticker_day("KXNCAAMBGAME-26NOV19DUKEUNC-DUKE"), me=40, opp=38)
E.SCORES_BY["ncaamb"]["by"].setdefault("duke", []).extend(E.SCORES_BY["ncaamb"]["by"]["@DUKE"])
ok("college: a pick named by Kalshi (Duke) finds ESPN's Duke Blue Devils game", len(state_rows("KXNCAAMBGAME-26NOV19DUKEUNC-DUKE", "ncaamb")) == 1)
fresh(); espn("ncaamb", ("UNC", "North Carolina Tar Heels"), ("DUKE", "Duke Blue Devils"), day=E.ticker_day("KXNCAAMBGAME-26NOV19DUKEUNC-UNC"))
ok("college: no name known, the ESPN abbreviation itself (@UNC) still finds the game", len(state_rows("KXNCAAMBGAME-26NOV19DUKEUNC-UNC", "ncaamb")) == 1)
fresh(); espn("nba", ("GS", "Golden State Warriors"), ("NY", "New York Knicks"), day=E.ticker_day("KXNBATOTAL-26NOV19GSWNYK-220"))
ok("a total (no team in the market name) finds the game from the two team codes in the event", len(state_rows("KXNBATOTAL-26NOV19GSWNYK-220", "nba")) == 1)
E.LR_ST["game_sig"].clear()
ok("a spread (GSW5) finds the game too", len(state_rows("KXNBASPREAD-26NOV19GSWNYK-GSW5", "nba")) == 1)
E.LR_ST["game_sig"].clear()
ok("two markets of one game give ONE state row", len(E.lr_game_rows({"KXNBATOTAL-26NOV19GSWNYK-220": "nba", "KXNBAGAME-26NOV19GSWNYK-GSW": "nba"}, NOW)) == 1)
fresh(); espn("nba", ("NO", "Nowhere Nomads"), ("LA", "Lakeside Lions"), day=E.ticker_day(T1), me=9, opp=9)
ok("no substring false match: NO inside NOV and LA inside LAL do not pull in another game", state_rows(T1, "nba") == [])
fresh(); espn("nba", ("LAL", "Los Angeles Lakers"), ("BOS", "Boston Celtics"), day=E.ticker_day(T1) .replace(day=18))
ok("another night's game is never used (the pick's own day only)", state_rows(T1, "nba") == [])

# ---- 12. possession: from both team entries, and 'none' / 'unknown' are different things
PHI, DAL = ("PHI", "Philadelphia Eagles"), ("DAL", "Dallas Cowboys")
TF = "KXNFLGAME-26NOV19PHIDAL-PHI"; TF2 = "KXNFLGAME-26NOV19PHIDAL-DAL"
fresh(); espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball="b", poss="DAL", sit=True, home="a", detail="9:10 - 3rd Quarter")
r = state_rows(TF, "nfl")
ok("the ball is with the OTHER team than the market's: recorded as that team, away", r[0][9] == "DAL" and r[0][11] == "away")
fresh(); espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball="b", poss="DAL", sit=True, home="a")
ok("same answer from the other team's market", state_rows(TF2, "nfl")[0][9:12:2] == ("DAL", "away"))
fresh(); espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball="a", poss="PHI", sit=True, home="a")
ok("the market's own team has it: that team, home", state_rows(TF, "nfl")[0][9:12:2] == ("PHI", "home"))
fresh(); espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball=None, poss="", sit=True)
ok("football, nobody has the ball: 'none', not 'unknown'", state_rows(TF, "nfl")[0][9:12:2] == ("none", "none"))
fresh(); game(5, 4)
ok("basketball (no possession data): 'unknown'", state_rows(T1, "nba")[0][9:12:2] == ("unknown", "unknown"))
fresh(); espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball="b", poss="DAL", sit=True)
first = state_rows(TF, "nfl")
same = state_rows(TF, "nfl")
espn("nfl", PHI, DAL, day=E.ticker_day(TF), ball="a", poss="PHI", sit=True)
flip = state_rows(TF, "nfl")
ok("a change of possession alone writes a new state row (and an identical read writes none)", len(first) == 1 and same == [] and len(flip) == 1 and flip[0][9] == "PHI")
fresh(); espn("nfl", ("WSH", "Washington Commanders"), ("JAX", "Jacksonville Jaguars"), day=E.ticker_day("KXNFLTOTAL-26NOV19WASJAX-45"), me=7, opp=3)
ok("a football total (event says WAS, ESPN says WSH) finds the game through the alias table", len(state_rows("KXNFLTOTAL-26NOV19WASJAX-45", "nfl")) == 1)
fresh(); db = E.lr_db(); db.execute("drop table lt_game"); db.execute("create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real)")
E.LR_ST["db"].close(); E.LR_ST["db"] = None; E.lr_db()
ok("a file made by the first version gets the new column added", "poss_side" in [c[1] for c in E.LR_ST["db"].execute("pragma table_info(lt_game)")])

# ---- 13. combo legs: a held combo is recorded through its legs, from the cached legs file only
fresh(); game(50, 48)
LEG_B = "KXNBAGAME-26NOV19LALBOS-BOS"
lf = os.path.join(TMP, "legs.json"); open(lf, "w").write(json.dumps({"KXMVECROSS-AAA": [{"ticker": T1, "event": "KXNBAGAME-26NOV19LALBOS", "side": "yes"},
                                                                                          {"ticker": "KXNBAGAME-26NOV20DENPHX-DEN", "event": "e", "side": "no"}],
                                                                  "_misses": {"KXMVECROSS-AAA": 0}, "KXMVEBAD-1": "junk"}))
E.LEGS_CACHE = lf; E.PRICE_WATCH.clear(); E.ACCT_POS.update(at=NOW, items=[{"ticker": "KXMVECROSS-AAA", "position": 3}, {"ticker": "KXMVEBAD-1", "position": 1}])
REAL_COMBO_LEGS = E.combo_legs
E.combo_legs = lambda *a, **k: (_ for _ in ()).throw(AssertionError("the recorder must never call the engine's leg reader"))
E.requests_get_backup = E.requests.get; E.requests.get = lambda *a, **k: (_ for _ in ()).throw(AssertionError("no network for the legs"))
before = open(lf).read()
t = E.lr_targets(NOW)
ok("a held combo: its in-play leg is a target, the leg in a game not in play is not, the combo's own market is not", list(t) == [T1])
ok("a combo whose legs are not in the file, and a junk entry, are skipped quietly", E.LR_ST["errors"] == 0)
ok("the legs file is only read, never changed", open(lf).read() == before)
E.lr_tick(NOW)
ok("the leg's quote is recorded like any market's", any(r[1] == T1 for k, r in E.LR_ST["q"] if k == "q") and CALLS and CALLS[0] == [T1])
open(lf, "w").write(json.dumps({"KXMVECROSS-AAA": [{"ticker": LEG_B}]}))
ok("the legs file is not re-read inside its throttle", list(E.lr_targets(NOW + 10)) == [T1])
ok("it is re-read after the throttle, and picks up the new leg", list(E.lr_targets(NOW + 100)) == [LEG_B])
E.requests.get = E.requests_get_backup
E.combo_legs = REAL_COMBO_LEGS

# ---- 14. more tickers than one Kalshi call can take: rotating chunks of 100, every ticker reached, same call rate
fresh(); E.LR["poll_every"] = 0.0; E.LR["calls_per_min"] = 30
many = [f"KXNBAGAME-26NOV19AAA{i:03d}BBB-X{i:03d}" for i in range(180)]
seen, n = set(), 0
for i in range(4):
    got = E.lr_poll(many, NOW + i)
    n += 1
    seen |= set(got)
ok("180 tickers: no call is longer than 100", CALLS and max(len(c) for c in CALLS) <= 100 and len(CALLS) == 4)
ok("180 tickers: every one is reached within two polls", seen == set(many) and set(CALLS[0]) | set(CALLS[1]) == set(many))
fresh(); E.LR["poll_every"] = 0.0
for i in range(300):
    E.lr_poll(many, NOW + i * 0.1)
ok("the per-minute budget still holds with chunks", len(CALLS) == 30)
fresh(); E.PRICE_WATCH.clear()
for g in range(26):
    for k in range(10):
        E.PRICE_WATCH[f"KXNBAGAME-26NOV19G{g:02d}HHH-T{k}"] = (NOW + 9999, NOW - 600)
t = E.lr_targets(NOW)
ok("the target list is capped (200 markets) and within 30 games", len(t) == 200 and len({x.rsplit("-", 1)[0] for x in t}) <= 30)

# ---- 15. switch off writes NOTHING (no rows, no status numbers); hourly retention still runs; file never created
fresh(); game(50, 48); E.lr_tick(NOW); E.lr_flush(NOW + 1); E.lr_meta(NOW + 1, True)
snap = (rows("select * from lt_meta order by k"), rows("select count(*) from lt_quote")[0][0], rows("select count(*) from lt_game")[0][0])
FLAG["on"] = False; E.LR_ST["flag"] = (0.0, False); E.LR_ST["meta_at"] = 0.0
E.lr_enqueue("q", (NOW + 5, T1, "nba", "e", .4, .44, .42, "book"))
for i in range(3):
    E.lr_flush(NOW + 20 + i * 15)
ok("switch off: a later flush leaves the status numbers exactly as they were", rows("select * from lt_meta order by k") == snap[0])
ok("switch off: no row of either kind is written, the queue is thrown away", (rows("select count(*) from lt_quote")[0][0], rows("select count(*) from lt_game")[0][0]) == snap[1:] and not E.LR_ST["q"])
E.LR_ST["db"].execute(E._LR_INS["q"], (NOW - 40 * 86400, T1, "nba", "e", .4, .44, .42, "book", None, None, None)); E.LR_ST["prune_at"] = 0.0
E.lr_flush(NOW + 100)
ok("switch off: the hourly retention still runs (the 40-day-old row goes)", rows("select count(*) from lt_quote where ts < %f" % (NOW - 30 * 86400))[0][0] == 0)
ok("switch off: retention left the rest and the status numbers alone", rows("select count(*) from lt_quote")[0][0] == snap[1] and rows("select * from lt_meta order by k") == snap[0])
fresh(); FLAG["on"] = False; E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW); E.lr_flush(NOW + 4000)
ok("switch off from the start: no file is ever created", not os.path.exists(E.LR["file"]) and not os.path.exists(E.LR["file"] + "-wal"))
fresh(); FLAG["on"] = True; E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.LR_ST["prune_at"] = 0.0
ok("switch on with an idle queue: the status numbers are still saved", E.lr_flush(NOW) == 1 and rows("select count(*) from lt_meta")[0][0] > 0)

# ---- 16. the real threads: they run, record, and stop (and can be started again)
fresh(); game(50, 48); old = (E.LR["tick"], E.LR["write_every"]); E.LR.update(tick=0.05, write_every=0.05)
ok("start: returns True off the Pi", E.lr_start() is True)
alive = [t.is_alive() for t in E.LR["threads"]]; names = sorted(t.name for t in E.LR["threads"])
ok("two daemon threads, both alive", alive == [True, True] and names == ["live-rec-collect", "live-rec-write"] and all(t.daemon for t in E.LR["threads"]))
ok("a second start does not start more", E.lr_start() is True and len(E.LR["threads"]) == 2 and threading.active_count() < 40)
end = time.time() + 8; n_q = 0
while time.time() < end and n_q == 0:
    time.sleep(0.1)
    try:
        n_q = rows("select count(*) from lt_quote")[0][0] + rows("select count(*) from lt_game")[0][0]
    except Exception:
        n_q = 0
ok("the running threads collect and write real rows to the file", n_q > 0 and len(CALLS) >= 1)
ok("stop: both threads finish promptly", E.lr_stop(5) is True and not any(t.is_alive() for t in E.LR["threads"]))
n1 = rows("select count(*) from lt_quote")[0][0]; time.sleep(0.4)
ok("after stop nothing more is written", rows("select count(*) from lt_quote")[0][0] == n1)
ok("it can be started again after a stop, and stopped", E.lr_start() is True and all(t.is_alive() for t in E.LR["threads"]) and E.lr_stop(5) is True)
E.LR.update(tick=old[0], write_every=old[1])

# ---- 17. the REAL HTTP function against a local stub server: every kind of reply
HITS, MODE = [], {"code": 200}
BOOK = {"orderbook_fp": {"yes_dollars": [["0.38", "5"], ["0.40", "10"]], "no_dollars": [["0.50", "5"], ["0.56", "10"]]}}
class Stub(BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        code = MODE["code"]
        if code == 200:
            if "/orderbooks" in self.path:
                body = {"orderbooks": [dict(BOOK, ticker=T1), dict(BOOK, ticker=T2), dict(BOOK, ticker="KXOTHER-1")]}
            else:
                body = BOOK
        else:
            body = {"error": "x"}
        raw = json.dumps(body).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers()
        self.wfile.write(raw)
    def log_message(self, *a): pass
def rd(d):
    return {k: tuple(round(x, 4) for x in v[:2]) for k, v in d.items()}   # bid, ask (the sizes are checked where they are parsed)
srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub); threading.Thread(target=srv.serve_forever, daemon=True).start()
REAL_KALSHI = E.KALSHI; E.KALSHI = f"http://127.0.0.1:{srv.server_address[1]}"
try:
    fresh(); E.LR["fetch"] = None
    got = E._lr_get_books([T1, T2])
    ok("200 on the batch read: bid / ask parsed, only the asked-for tickers kept", rd(got) == {T1: (0.4, 0.44), T2: (0.4, 0.44)} and "/markets/orderbooks" in HITS[-1] and HITS[-1].count("tickers=") == 2)
    got = E._lr_get_books([T1])
    ok("200 on the one-market read: parsed", rd(got) == {T1: (0.4, 0.44)} and HITS[-1].startswith(f"/markets/{T1}/orderbook"))
    for code in (400, 401, 403, 404, 429, 500, 502, 503):
        MODE["code"] = code
        for tks, nm in (([T1, T2], "batch"), ([T1], "single")):
            try:
                E._lr_get_books(tks); r = "returned"
            except RuntimeError as err:
                r = str(err)
            ok(f"{code} on the {nm} read raises (never read as 'no prices')", r == f"status {code}")
    for code in (400, 401, 403, 404, 429, 500):
        fresh(); E.LR["fetch"] = None; MODE["code"] = code; E.ACCT_COOL["until"] = 0.0; HITS.clear()
        got = E.lr_poll([T1, T2], NOW)
        ok(f"{code}: the poll returns nothing, counts an error (a 429 is a slow-down, not an error), backs off 5 s", got == {} and E.LR_ST["errors"] == (0 if code == 429 else 1) and E.LR_ST["slow"] == (1 if code == 429 else 0) and E.LR_ST["fails"] == 1 and E.LR_ST["back_until"] == NOW + 5)
        E.lr_poll([T1, T2], NOW + 2.5); E.lr_poll([T1, T2], NOW + 4)
        ok(f"{code}: no call inside the back-off, and the shared account cooldown is never started", len(HITS) == 1 and E.ACCT_COOL["until"] == 0.0)
        E.lr_poll([T1, T2], NOW + 6)
        ok(f"{code}: it tries again after the back-off and the back-off doubles", len(HITS) == 2 and E.LR_ST["fails"] == 2 and E.LR_ST["back_until"] == NOW + 6 + 10)
    fresh(); E.LR["fetch"] = None; MODE["code"] = 404; E.lr_poll([T1, T2], NOW)
    E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW); E.lr_meta(NOW, True); E.LR_ST["view"] = (0.0, None)
    ln = E.live_recorder_view(NOW)["line"]
    ok("one error is not 'trouble' (recent window, threshold)", "trouble" not in ln and "1 errors" not in ln and E.LR_ST["err_by"] == {"poll": 1})
    fresh(); E.LR["fetch"] = None; MODE["code"] = 200; HITS.clear()
    ok("a good reply after errors clears the failure streak", rd(E.lr_poll([T1, T2], NOW)) == {T1: (0.4, 0.44), T2: (0.4, 0.44)} and E.LR_ST["fails"] == 0)
finally:
    E.KALSHI = REAL_KALSHI; srv.shutdown()

# ---- 16. (post-181) plain-English status states, recent-window trouble, 429 not trouble, chmod, uri, quote, prune, error places
V = lambda t: (E.LR_ST.update(view=(0.0, None)), E.live_recorder_view(t))[1]
ok("ago words use human units", [E._lr_ago(x) for x in (3, 40, 60, 600, 7200, 86400, 172800)] == ["a few seconds ago", "40 seconds ago", "1 minute ago", "10 minutes ago", "2 hours ago", "1 day ago", "2 days ago"])
fresh(); FLAG["on"] = False; E.LR_ST["flag"] = (0.0, False); v = V(NOW)
ok("switch off: view is hidden (the card shows nothing)", v["on"] is False and v["hide"] is True)
FLAG["on"] = True; E.LR_ST["flag"] = (0.0, False); fresh(); v = V(NOW)
ok("file never written: 'No game recorded yet.'", v["line"] == "Live recorder: no game recorded yet." and not v["hide"])
E.ROLE_BACKUP = True; v = V(NOW); E.ROLE_BACKUP = False
ok("the Pi: 'Recorder runs on the main Mac only.'", v["line"] == "Live recorder: runs on the main Mac only." and not v["hide"])
def put_meta(**kw):
    db = E.lr_db(); db.execute("delete from lt_meta"); db.executemany("insert into lt_meta(k, v) values(?,?)", list(kw.items()))
fresh(); put_meta(at=NOW - 3, last_write=NOW - 3, rows_min=30, target_at=NOW - 3); v = V(NOW)
ok("recording now", v["line"] == "Live recorder: recording live games (last saved a few seconds ago)." and v["state"] == "recording")
fresh(); put_meta(at=NOW - 3, last_write=NOW - 2 * 86400, rows_min=0); v = V(NOW)
ok("idle: on but nothing recorded, days ago", v["line"] == "Live recorder: on; no game is being recorded right now (last saved 2 days ago)." and v["state"] == "idle")
fresh(); put_meta(at=NOW - 600, last_write=NOW - 605, target_at=NOW - 600); v = V(NOW)
ok("stale during a game window: 'stopped saving; check the Mac'", v["line"] == "Live recorder: stopped saving; check the Mac.")
fresh(); put_meta(at=NOW - 600, last_write=NOW - 7 * 3600, target_at=NOW - 8 * 3600); v = V(NOW)
ok("stale with no game in play: idle line, not an alarm", v["state"] == "idle" and "check the Mac" not in v["line"])
fresh(); put_meta(at=NOW - 3, last_write=NOW - 3, bad_recent=50, errors=999, drops=999); v = V(NOW)
ok("many RECENT errors/drops: trouble line", v["line"] == "Live recorder: having trouble saving; it will keep retrying.")
fresh(); put_meta(at=NOW - 3, last_write=NOW - 3, bad_recent=0, errors=5000, drops=5000); v = V(NOW)
ok("a big lifetime total with nothing recent is NOT trouble", v["state"] == "recording")
fresh(); E.LR["fetch"] = lambda tks: (_ for _ in ()).throw(E.LrSlowDown("status 429"))
for i in range(40):
    E.LR_ST["back_until"] = 0.0; E.LR_ST["poll_at"] = 0.0; E.LR_ST["calls"] = []; E.lr_poll([T1], NOW + i * 3)
E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW + 130); E.lr_meta(NOW + 130, True)
ok("40 refused / slow-down replies are not trouble and not errors", E.LR_ST["errors"] == 0 and E.LR_ST["slow"] == 40 and V(NOW + 131)["state"] != "trouble")
fresh(); E.lr_db(); E.LR_ST["errors"] = 0
for i in range(30):
    E.lr_err("write")
E.lr_err("flush"); E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW); E.LR_ST["meta_at"] = 0; E.lr_meta(NOW + 5, True)
ok("errors are counted by place", E.LR_ST["err_by"] == {"write": 30, "flush": 1} and rows("select v from lt_meta where k = 'err_write'")[0][0] == 30)
ok("recent errors in the window turn into trouble", V(NOW + 6)["state"] == "trouble")
fresh(); E.lr_db(); E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW); E.lr_meta(NOW, True)
lw1 = rows("select v from lt_meta where k = 'last_write'")[0][0]; E.LR_ST["last_write"] = 0.0; E.LR_ST["meta_at"] = 0; E.lr_meta(NOW + 20, True)
ok("a restart (last_write 0) does not erase the last real save", rows("select v from lt_meta where k = 'last_write'")[0][0] == lw1)
fresh(); E.lr_db()
ok("the recorder file is owner-only (0600)", (os.stat(E.LR["file"]).st_mode & 0o777) == 0o600)
_um = os.umask(0o022); os.umask(_um)
fresh(); _old = os.umask(0o022)
try:
    if os.path.exists(E.LR["file"]):
        os.remove(E.LR["file"])
    E.lr_db()
    cur = os.umask(0o022); os.umask(cur)
    ok("the open leaves the process umask as it found it", cur == 0o022)
    ok("a brand new recorder file is owner-only even under a loose umask", (os.stat(E.LR["file"]).st_mode & 0o777) == 0o600)
    E.LR_ST["perm"] = False; E.lr_enqueue("q", (NOW, T1, "nba", "e", .4, .44, .42, "book")); E.lr_flush(NOW)
    ok("after the first save the -wal and -shm are owner-only too", all((os.stat(E.LR["file"] + x).st_mode & 0o777) == 0o600 for x in ("-wal", "-shm") if os.path.exists(E.LR["file"] + x)) and E.LR_ST["perm"] is True)
finally:
    os.umask(_old)
ok("lr_db no longer changes the process-wide umask (the file is pre-created 0600)", "os.umask" not in ENG[ENG.index("def lr_db():"):ENG.index("def lr_chmod")] and "O_CREAT" in ENG[ENG.index("def own_file_create"):ENG.index("def own_file_create") + 400])
ok("read-only URI is a percent-encoded file URI", E.lr_ro_uri("/tmp/a b/x?.db") == "file:///tmp/a%20b/x%3F.db?mode=ro")
fresh(); db = E.lr_db()
db.execute("begin"); db.executemany(E._LR_INS["q"], [(NOW - i, T1, "nba", "e", .4, .44, .42, "book", None, None, None) for i in range(60000)])
db.executemany(E._LR_INS["g"], [(NOW - i, "nba", "401", "BOS", "LAL", 1, 2, "p", "c", "", .1, "unknown") for i in range(20)]); db.execute("commit")
E.LR["max_mb"] = 0.5; E.lr_prune(NOW)
ok("size cap thins only the large table", rows("select count(*) from lt_game")[0][0] == 20 and rows("select count(*) from lt_quote")[0][0] < 60000)
seen_urls = []
class _R:
    ok = True; status_code = 200
    def json(self): return {"orderbook": {}}
REQ = E.requests.Session.get; E.requests.Session.get = lambda self, url, **k: (seen_urls.append(url), _R())[1]
try:
    E.LR["fetch"] = None; E._lr_get_books(["KX/ODD?T#1"])
finally:
    E.requests.Session.get = REQ
ok("single-market URL quotes the ticker", seen_urls and "KX%2FODD%3FT%231/orderbook" in seen_urls[0])

# ---- 15. depth columns and the held flag: a file made before them is migrated in place, old rows stay NULL
fresh()
old_db = sqlite3.connect(E.LR["file"], isolation_level=None)
old_db.executescript("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
                     "create index lt_quote_t on lt_quote(ts);"
                     "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real);")
old_db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?)", (NOW - 5, T1, "nba", "e", .4, .44, .42, "book")); old_db.close()
E.lr_db()
cols = [c[1] for c in E.LR_ST["db"].execute("pragma table_info(lt_quote)")]
ok("migration: the old file gains bid_sz, ask_sz and held", {"bid_sz", "ask_sz", "held"} <= set(cols))
ok("migration: the old row is kept, its new fields are NULL", rows("select bid, ask, bid_sz, ask_sz, held from lt_quote") == [(.4, .44, None, None, None)])
E.LR_ST["db"].close(); E.LR_ST["db"] = None; E.lr_db()
ok("migration is repeatable (a second open adds nothing, raises nothing)", [c[1] for c in E.LR_ST["db"].execute("pragma table_info(lt_quote)")] == cols and E.LR_ST["errors"] == 0)
E.lr_enqueue("q", (NOW, T1, "nba", "e", .41, .45, .43, "book", 120.0, 30.0, 1)); E.lr_enqueue("q", (NOW + 1, T1, "nba", "e", .41, .45, .43, "book"))
E.lr_flush(NOW + 2)
ok("new rows write the depth and held fields; an old-shape 8-field row still writes (NULLs)", rows("select bid_sz, ask_sz, held from lt_quote where ts > %f order by ts" % (NOW - 1)) == [(120.0, 30.0, 1), (None, None, None)])
fresh(); E.lr_db()
ok("a new file has the columns from the start", {"bid_sz", "ask_sz", "held"} <= {c[1] for c in E.LR_ST["db"].execute("pragma table_info(lt_quote)")})

# ---- 16. depth parsing: top-of-book size on both sides, either book format, from the engine's own parsers
bk = {"orderbook_fp": {"yes_dollars": [["0.40", "120.00"], ["0.42", "30.00"]], "no_dollars": [["0.55", "77.00"], ["0.56", "15.00"]]}}
b, a, bs, asz = E._lr_sizes(bk)
ok("depth: bid, ask and the size at each best price", (round(b, 4), round(a, 4), bs, asz) == (0.42, 0.44, 30.0, 15.0))
b, a, bs, asz = E._lr_sizes({"orderbook": {"yes": [[40, 120], [42, 30]], "no": [[55, 77], [56, 15]]}})
ok("depth: the old whole-cent book reads the same", (round(b, 4), round(a, 4), bs, asz) == (0.42, 0.44, 30.0, 15.0))
b, a, bs, asz = E._lr_sizes({"orderbook_fp": {"yes_dollars": [["0.42", "30.00"]], "no_dollars": []}})
ok("depth: a one-sided book has no ask and no ask size (NULL, never zero)", (round(b, 4), a, bs, asz) == (0.42, None, 30.0, None))
ok("depth: an empty or odd book is all None and never raises", E._lr_sizes({}) == (None, None, None, None) and E._lr_sizes(None) == (None, None, None, None))
fresh(); game(50, 48); E.LR["fetch"] = lambda tks: {T1: (0.40, 0.44, 90.0, 25.0), T2: (0.56, 0.60)}
E.lr_tick(NOW); E.lr_flush(NOW + 1)
ok("a 4-field read records depth; a 2-field read (older seam) records NULL depth", rows("select ticker, bid_sz, ask_sz from lt_quote order by ticker") == sorted([(T1, 90.0, 25.0), (T2, None, None)]))
fresh(); E.PRICE_SEEN[T1] = (NOW - 2, 0.30, 0.33, 44.0); E.LR_ST["held"] = {T1}
r = E.lr_quote_rows({T1: "nba"}, {}, NOW)[0]
ok("a quote taken from the engine's own seen price carries its ask size, no bid size", r[8:] == (None, 44.0, 1) and r[7] == "seen")

# ---- 17. unheld in-play games: one main market each, bounded, stable, flagged held = 0, nothing written outside the recorder
TD = E.dt.date.today().strftime("%y%b%d").upper()
def tk(series, teams, side, day=None): return f"{series}-{day or TD}{teams}-{side}"
U_NBA, U_NFL, U_NHL = tk("KXNBAGAME", "DENPHX", "DEN"), tk("KXNFLGAME", "KCDAL", "DAL"), tk("KXNHLGAME", "BOSTOR", "BOS")
PRE = tk("KXNBAGAME", "CHIUTA", "CHI")
def add_game(code, a, b, tkr, **kw):
    """One more game in the score cache next to the ones already there (espn() alone replaces a whole league)."""
    prev = {k: list(v) for k, v in ((E.SCORES_BY.get(code) or {}).get("by") or {}).items()}
    espn(code, a, b, day=E.ticker_day(tkr), **kw)
    for k, v in E.SCORES_BY[code]["by"].items():
        prev.setdefault(k, []).extend(v)
    E.SCORES_BY[code]["by"] = prev
def unheld_world(reverse=False):
    """Held / watched LAL-BOS in play, plus: NBA DEN-PHX, NFL KC-DAL and NHL BOS-TOR in play (several tickers each: both teams, spread, total), an NBA game
    not started, a game with no score cached, a stale price, a game a week away, a league the recorder does not widen to, a combo."""
    fresh(); game(50, 48)
    add_game("nba", ("DEN", "Denver Nuggets"), ("PHX", "Phoenix Suns"), U_NBA, me=10, opp=9, gid="n2")
    add_game("nfl", ("KC", "Kansas City Chiefs"), ("DAL", "Dallas Cowboys"), U_NFL, me=3, opp=0, gid="f1")
    add_game("nhl", ("BOS", "Boston Bruins"), ("TOR", "Toronto Maple Leafs"), U_NHL, me=1, opp=1, gid="h1")
    add_game("nba", ("CHI", "Chicago Bulls"), ("UTA", "Utah Jazz"), PRE, state="pre", gid="n3")
    week = (E.dt.date.today() + E.dt.timedelta(days=6)).strftime("%y%b%d").upper()
    items = [U_NBA, tk("KXNBAGAME", "DENPHX", "PHX"), tk("KXNBASPREAD", "DENPHX", "DEN5"), tk("KXNBATOTAL", "DENPHX", "220"),
             tk("KXNFLSPREAD", "KCDAL", "KC3"), tk("KXNFLTOTAL", "KCDAL", "45"), U_NFL, tk("KXNFLGAME", "KCDAL", "KC"), U_NHL,
             tk("KXNBAGAME", "MIAATL", "MIA"), PRE, tk("KXNBAGAME", "DENPHX", "DEN", week), tk("KXEUROLEAGUEGAME", "AAABBB", "AAA"), tk("KXMVECROSS", "XXXYYY", "Q")]
    for t in (items[::-1] if reverse else items):
        E.PRICE_SEEN[t] = (NOW - 5, .5, .52, 10.0)
    E.PRICE_SEEN[tk("KXNBAGAME", "STALEX", "STA")] = (NOW - 99999, .5, .52, 1.0)
unheld_world()
seen_before, watch_before, depth_before = dict(E.PRICE_SEEN), dict(E.PRICE_WATCH), dict(E.BOOK_DEPTH)
t1 = E.lr_targets(NOW)
ok("held / watched markets are targets first, flagged held", sorted(list(t1)[:2]) == sorted([T1, T2]) and E.LR_ST["held"] == {T1, T2})
ok("unheld in-play games get ONE main market each: the moneyline (smallest ticker), not spread, total, the other team", set(t1) - {T1, T2} == {U_NBA, U_NFL, U_NHL})
ok("not in play, no score, stale, a week away, another league, a combo: none of them is a target", PRE not in t1 and not any(k in t1 for k in ("MIAATL", "STALEX", "AAABBB", "XXXYYY")) and len(t1) == 5)
ok("the catalog and the targets wrote nothing into the engine's caches", (E.PRICE_SEEN, E.PRICE_WATCH, E.BOOK_DEPTH) == (seen_before, watch_before, depth_before))
unheld_world(reverse=True)
ok("stable: the same targets in the same order whatever order the engine saw the markets in", list(E.lr_targets(NOW)) == list(t1))
unheld_world(); E.LR["unheld_games"] = 2
t2 = E.lr_targets(NOW)
ok("bounded: at most unheld_games unheld games, the earliest by name first", [t for t in t2 if t not in (T1, T2)] == sorted([U_NBA, U_NFL, U_NHL], key=lambda x: ("nba|nfl|nhl".index(E.ticker_sport(x)), x))[:2])
E.LR["unheld_games"] = 10
unheld_world(); E.LR["max_games"] = 3
ok("the game cap counts the held game first (it has two markets), then two more games", len(E.lr_targets(NOW)) == 4 and T1 in E.lr_targets(NOW) and T2 in E.lr_targets(NOW))
E.LR["max_games"] = 30
unheld_world(); E.LR["max_tickers"] = 3
ok("the ticker cap holds (held first, then unheld)", list(E.lr_targets(NOW)) == sorted([T1, T2]) + [min(U_NBA, U_NFL, U_NHL, key=lambda x: ("nba", "nfl", "nhl").index(E.ticker_sport(x)))])
E.LR["max_tickers"] = 200
unheld_world(); E.PRICE_WATCH[U_NBA] = (NOW + 9999, NOW - 600)
ok("a market of that game that we watch is held (flag 1), and the game is not added a second time", {t: (t in E.LR_ST["held"]) for t in E.lr_targets(NOW)}[U_NBA] and tk("KXNBAGAME", "DENPHX", "PHX") not in E.lr_targets(NOW))
unheld_world(); CALLS.clear()
E.lr_tick(NOW); E.lr_flush(NOW + 1)
r = rows("select ticker, held from lt_quote order by ticker")
ok("rows carry the flag: held / watched 1, unheld 0", dict(r) == {T1: 1, T2: 1, U_NBA: 0, U_NFL: 0, U_NHL: 0})
ok("the unheld games' state rows are recorded too", {x[0] for x in rows("select game from lt_game")} >= {"KXNBAGAME-" + TD + "DENPHX"} or len(rows("select game from lt_game")) >= 3)
ok("one Kalshi call covered held and unheld together", len(CALLS) == 1 and CALLS[0][:2] == sorted([T1, T2]) and len(CALLS[0]) == 5)
unheld_world(); CALLS.clear(); FLAG["on"] = False; E.LR_ST["flag"] = (0.0, False); E.lr_tick(NOW)
ok("switch off: no unheld market is read either", not CALLS)
unheld_world(); CALLS.clear(); FLAG["on"] = True; E.LR_ST["flag"] = (0.0, False); COOL["v"] = 9.0; E.lr_tick(NOW)
ok("account cooldown: no call for unheld markets either", not CALLS)
COOL["v"] = 0.0

# ---- 18. held-first priority and fair rotation of the rest
fresh(); E.LR["poll_every"] = 0.0
held = [f"KXNBAGAME-26NOV19AAA{i:03d}BBB-H{i:03d}" for i in range(40)]; rest = [f"KXNBAGAME-26NOV19CCC{i:03d}DDD-U{i:03d}" for i in range(160)]
E.LR_ST["held"] = set(held); reached = set()
for i in range(3):
    got = E.lr_poll(held + rest, NOW + i); reached |= set(got)
ok("held first: every call starts with all 40 held markets, then unheld ones, 100 in all", all(c[:40] == sorted(held) and len(c) == 100 for c in CALLS) and len(CALLS) == 3)
ok("the unheld markets rotate through the leftover room (all 160 reached in 3 calls of 60)", reached == set(held) | set(rest))
fresh(); E.LR["poll_every"] = 0.0; held = [f"KXNBAGAME-26NOV19AAA{i:03d}BBB-H{i:03d}" for i in range(150)]
E.LR_ST["held"] = set(held); got1 = E.lr_poll(held + rest, NOW); got2 = E.lr_poll(held + rest, NOW + 1)
ok("more held than one call takes: held rotate and no unheld market is read", set(got1) | set(got2) == set(held) and not (set(got1) | set(got2)) & set(rest) and len(CALLS[0]) == 100)
fresh(); E.LR["poll_every"] = 0.0; E.LR["fetch"] = lambda tks: (_ for _ in ()).throw(RuntimeError("down")); E.LR_ST["held"] = {held[0]}
E.lr_poll([held[0]] + rest, NOW)
ok("a failed call does not move the unheld cursor", E.LR_ST["curu"] == 0)

# ---- 19. the budget: never more than 30 calls a minute, one call per 2 s, whatever the target count
fresh(); E.LR["fetch"] = None; clock = {"t": NOW}; stamps = []
E.LR["fetch"] = lambda tks: (stamps.append(clock["t"]), CALLS.append(list(tks)), {t: (0.4, 0.44, 5.0, 6.0) for t in tks})[2]
E.LR_ST["held"] = set(held[:30]); many = held[:30] + rest + [f"KXNHLGAME-26NOV19EEE{i:03d}FFF-V{i:03d}" for i in range(300)]
for s_ in range(0, 600):                                           # ten minutes, a tick every second, 460 targets
    clock["t"] = NOW + s_; E.lr_poll(many, clock["t"])
gaps = [b - a for a, b in zip(stamps, stamps[1:])]
ok("one call per 2 seconds, at most 30 in any 60 seconds, with 490 targets", gaps and min(gaps) >= 2.0 and max(sum(1 for x in stamps if lo <= x < lo + 60) for lo in range(0, 600)) <= 30 and len(CALLS) <= 301)
ok("every call is at most 100 tickers and starts with the held ones", all(len(c) <= 100 and c[:30] == sorted(held[:30]) for c in CALLS))
fresh(); E.LR["poll_every"] = 0.0; E.LR["calls_per_min"] = 30; E.LR_ST["held"] = set(held[:30])
for s_ in range(120):
    E.lr_poll(many, NOW + s_ * 0.1)
ok("with the poll gap removed, the per-minute budget alone caps it at 30 within one minute", len(CALLS) == 30)
fresh(); COOL["v"] = 5.0; E.LR_ST["held"] = set(held[:30])
for s_ in range(60):
    E.lr_poll(many, NOW + s_ * 3)
ok("account cooldown: zero calls however many targets", not CALLS)
COOL["v"] = 0.0

# ---- 20. the sell / buy path is never touched: no money function, lock or cache is reached from the widened recorder
unheld_world(); CALLS.clear()
HOT = [n for n in ("kalshi_send", "auto_sell_now", "auto_sell_blockers", "place_order", "sell_position", "buy_position", "book_depth", "_book_keep", "price_seen_book",
                   "price_seen_markets", "price_watch", "acct_cooldown_start", "combo_legs") if hasattr(E, n)]
SAVED = {n: getattr(E, n) for n in HOT}
for n in HOT:
    setattr(E, n, lambda *a, **k: (_ for _ in ()).throw(AssertionError("the recorder reached " + n)))
locks = [getattr(E, n) for n in ("_SQ", "_SLOCK", "SELL_LOG_LOCK") if hasattr(getattr(E, n, None), "acquire")]
for l in locks: l.acquire()
try:
    E.LR["fetch"] = fake_fetch
    n_q = E.lr_tick(NOW); E.lr_flush(NOW + 1); done_ok = True
except Exception:
    done_ok = False; n_q = -1
finally:
    for l in locks: l.release()
    for n, f in SAVED.items(): setattr(E, n, f)
ok("a full widened tick and flush finishes with every sale lock held, without calling any money or price-cache function, no errors", done_ok and n_q > 0 and E.LR_ST["errors"] == 0 and E.ACCT_COOL["until"] == 0.0)
ok("the widened code is inside the scanned recorder block (so section 9's never-mentions list covers it)", all(n in BLOCK for n in ("def lr_unheld_targets", "def lr_unheld_catalog", "def _lr_sizes")))
fresh()

# ---- 21. the report tool: held vs unheld, depth coverage, and an old file with neither column
unheld_world(); CALLS.clear(); E.lr_tick(NOW); E.lr_flush(NOW + 1)
r = rep.report(E.LR["file"])
ok("report: held / watched and unheld quote rows and games are counted apart", r["held"]["held"] == {"rows": 2, "games": 1} and r["held"]["unheld"] == {"rows": 3, "games": 3} and r["held"]["unknown"] == {"rows": 0, "games": 0})
ok("report: rows with depth are counted (none here: the faked read has no sizes)", r["depth_rows"] == 0)
E.lr_enqueue("q", (NOW + 2, T1, "nba", "KXNBAGAME-26NOV19LALBOS", .4, .44, .42, "book", 50.0, 20.0, 1)); E.lr_flush(NOW + 3)
ok("report: depth rows counted once the columns are filled", rep.report(E.LR["file"])["depth_rows"] == 1)
oldf = os.path.join(TMP, "old_report.db"); od = sqlite3.connect(oldf)
od.executescript("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
                 "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real);")
od.execute("insert into lt_quote values(1,'T','nba','g',.4,.44,.42,'book')"); od.commit(); od.close()
r = rep.report(oldf)
ok("report: a file from before the columns reports its rows as unknown, no depth, no crash", r["held"]["unknown"] == {"rows": 1, "games": 1} and r["depth_rows"] == 0 and rep.main([oldf]) == 0)
fresh()

# ---- 22. the status log line (visibility only): format, 5-minute throttle on a fake clock, never raises, no money functions
import io, contextlib
def capture(f, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = f(*a, **k)
    return r, buf.getvalue().splitlines()
fresh(); unheld_world(); E.lr_tick(NOW); E.lr_flush(NOW + 1)
t0 = NOW + 2
line, out = capture(E.lr_log_status, t0)
ok("status log: the first call writes exactly one line", len(out) == 1 and out[0] == "live recorder: " + line)
ok("status log: format is text then rows_last_5m / drops / errors / held_games / unheld_games / db_mb", bool(re.fullmatch(
    r"live recorder: .+ rows_last_5m=\d+ drops=\d+ errors=\d+ held_games=\d+ unheld_games=\d+ db_mb=\d+", out[0])))
ok("status log: held and unheld game counts come from the targets (1 held game, 3 unheld in the faked world)", " held_games=1 " in out[0] and " unheld_games=3 " in out[0])
ok("status log: no dollar sign anywhere", "$" not in out[0])
_, o2 = capture(E.lr_log_status, t0 + 60); _, o3 = capture(E.lr_log_status, t0 + 299)
ok("status log: nothing more inside 5 minutes", o2 == [] and o3 == [])
E.lr_enqueue("q", (NOW + 5, T1, "nba", "KXNBAGAME-26NOV19LALBOS", .4, .44, .42, "book", None, None, 1)); E.lr_flush(t0 + 100)
l2, o4 = capture(E.lr_log_status, t0 + 301)
ok("status log: one more line after 5 minutes, rows_last_5m counts only the rows since the last line", len(o4) == 1 and " rows_last_5m=1 " in o4[0])
_, o5 = capture(E.lr_log_status, t0 + 302)
ok("status log: throttled again right after", o5 == [])
FLAG["on"] = False; E.LR_ST["flag"] = (0.0, False)
_, o6 = capture(E.lr_log_status, t0 + 700); _, o7 = capture(E.lr_log_status, t0 + 1400)
ok("status log: switched off logs one line, then nothing while off", len(o6) == 1 and "switched off" in o6[0] and o7 == [])
FLAG["on"] = True; E.LR_ST["flag"] = (0.0, False)
_, o8 = capture(E.lr_log_status, t0 + 2000)
ok("status log: switched back on logs a line straight away", len(o8) == 1 and "rows_last_5m=" in o8[0])
fresh(); FLAG["on"] = False
_, o9 = capture(E.lr_log_status, NOW)
ok("status log: a recorder that is off from the start logs nothing", o9 == [])
fresh()
SAVED_LOG = {n: getattr(E, n) for n in ("live_recorder_view", "lr_db_mb", "lr_on")}
E.live_recorder_view = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")); E.lr_db_mb = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
E.LR_ST["drops"] = "bad"; E.LR_ST["rows"] = None
try:
    r, o = capture(E.lr_log_status, NOW, True); raised = False
except Exception:
    raised = True; r = o = None
ok("status log: bad state and a failing view never raise", not raised)
for n, f in SAVED_LOG.items(): setattr(E, n, f)
fresh()
CALLED = []
SAVED_M = {n: getattr(E, n) for n in ("kalshi_send", "acct_cooldown_start", "save_json") if hasattr(E, n)}
for n in SAVED_M: setattr(E, n, lambda *a, _n=n, **k: CALLED.append(_n))
locks = [E._SQ["sell"], E._SQ["buy"], E._SQ["lock"], E._SLOCK, E.SELL_LOG_LOCK]
for l in locks: l.acquire()
try:
    _, oo = capture(E.lr_log_status, NOW, True); fin = True
except Exception:
    fin = False; oo = []
finally:
    for l in locks: l.release()
    for n, f in SAVED_M.items(): setattr(E, n, f)
ok("status log: finishes with every sale lock held and calls no money / network function", fin and len(oo) == 1 and CALLED == [])
ok("status log: the new code sits inside the scanned recorder block", all(n in BLOCK for n in ("def lr_log_status", "def lr_status_text", "def lr_db_mb")))
fresh()
# start / stop log one line each, from the recorder's own threads (no new thread)
E.LR["fetch"] = fake_fetch
_, os_ = capture(E.lr_start); started = any(t.is_alive() for t in E.LR["threads"])
nthreads = len(E.LR["threads"])
_, oe = capture(E.lr_stop)
ok("status log: start and stop each log one line and no third thread is added", started and nthreads == 2 and any("started" in x for x in os_) and any("stopped" in x for x in oe))
fresh()
