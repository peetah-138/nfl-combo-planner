# CHECK: group=engine
# Follow-ups after release 181 (docs/changes/258): the act-time Full auto read is always fresh, the trial counts shown match the budget's count, and the live
# recorder's small fixes (doubleheader event names, aliases only in their own league, a round-robin cursor over more than 100 markets, a kept-alive
# connection, the recorder starting on its own, trimming the file after a prune). No decision, gate or threshold changes. No dollar amounts.
import os, re, time, tempfile, threading, sqlite3, importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
W = open(os.path.join(os.environ.get("REPO", "../.."), "watcher/combo_watcher.py"), encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()

# 1. the act-time check reads Full auto's on / brake fresh, even inside a candidate loop (fail closed)
calls = []
FC = {"v": {"on": True, "brake": None, "cap": 10.0}}
E.fa_check = lambda **k: (calls.append(k), dict(FC["v"]))[1]
E.auto_cap_reached = lambda: False
E.CH_GRAD.update(limit=10.0, pend=[], spent=0.0, acts=0)
r1 = E.chooser_grad_act_ok("T1", 0.5, NOW)
FC["v"] = {"on": True, "brake": {"kind": "day"}, "cap": 10.0}
r2 = E.chooser_grad_act_ok("T2", 0.5, NOW)
ok("a brake that arrives inside the loop is seen at once by the trial approval", r1[0] is True and r2[0] is False and len(calls) == 2)
r3 = E.chooser_grad_act_ok("T3", 0.5, NOW, budget=False)
FC["v"] = {"on": False, "brake": None, "cap": 10.0}
r4 = E.chooser_grad_act_ok("T4", 0.5, NOW, budget=False)
ok("the veto's check (no budget) reads fresh too: brake off -> on state change is seen", r3[0] is False and r4[0] is False and len(calls) == 4)
FC["v"] = {"on": True, "brake": None, "cap": 10.0}
del calls[:]
E.fa_check = lambda **k: (calls.append(k), dict(FC["v"]))[1]
r5 = E.chooser_grad_act_ok("T5", 0.5, NOW); r6 = E.chooser_grad_act_ok("T6", 0.5, NOW)
ok("two consecutive act-time checks each do a fresh fa_check, with Pause passed through", r5[0] is True and r6[0] is True and len(calls) == 2 and all(c == {"paused": False} for c in calls))
E.fa_check = lambda **k: (_ for _ in ()).throw(RuntimeError("unreadable"))
ok("an unreadable Full auto state refuses (fails closed)", E.chooser_grad_act_ok("T7", 0.5, NOW) == (False, "the trial limits could not be read"))

# 2. the displayed trial counts use the budget's own count
E.CH_GRAD.update(acts=3, spent=0.0, limit=100.0, fills=0)
E.CH_GRAD["pend"] = [(NOW - 5, "C1", 1.0), (NOW - 4, "C2", 1.0)]
ok("the console line shows the budget's count (saved plus unsaved)", "5 of %d trial actions" % E.GRAD["max_acts"] in E.chooser_grad_line())
ok("neither display reads the bare fields any more", 'int(CH_GRAD.get("acts") or 0) + len(CH_GRAD.get("pend")' not in ENG)
E.CH_GRAD["pend"] = []

# 3. live recorder
ok("a doubleheader's second game (G2 / 2) still reads its two teams", all(E._LR_EVENT.match(x).group(1) == "NYYBOS" for x in ("26MAY091905NYYBOS", "26MAY091905NYYBOSG2", "26MAY091905NYYBOS2")))
ok("a plain event is unchanged, and junk is still refused", E._LR_EVENT.match("26NOV19LALBOS").group(1) == "LALBOS" and E._LR_EVENT.match("26NOV19") is None and E._LR_EVENT.match("26NOV19LALBOS-X") is None)
ok("NFL aliases apply only to the NFL, AHL's only to the AHL",
   E.lr_alias("nfl", "WSH") == ("WAS",) and E.lr_alias("nba", "LA") == () and E.lr_alias("nhl", "WSH") == () and E.lr_alias("nba", "WAS") == () and E.lr_alias("ahl", "CLT") == ("CHA",) and E.lr_alias("nfl", "CLT") == ())

E.LR.update(file=os.path.join(TMP, "r.db"), chunk=100, poll_every=2.0, calls_per_min=30, back_base=5.0)
E.acct_cooldown_left = lambda now=None: 0.0
SEEN = []
E.LR["fetch"] = lambda tks: (SEEN.append(list(tks)), {t: (0.4, 0.44) for t in tks})[1]
def reset():
    E.LR_ST.update(poll_at=0.0, calls=[], back_until=0.0, fails=0, cur=0, rr=0); SEEN.clear()
mk = lambda n: ["KXNBAGAME-26NOV19AAA%03d-X%03d" % (i, i) for i in range(n)]
reset(); tk = mk(250); t0 = NOW
for i in range(3):
    E.lr_poll(tk, t0 + 3 * i)
cov = {t for c in SEEN for t in c}
ok("250 markets: three polls reach every market, each call at most 100", cov == set(tk) and all(len(c) <= 100 for c in SEEN) and len(SEEN) == 3)
reset(); tk = mk(250); got = []
for i in range(6):
    tk2 = tk[:250 - 40 * (i % 2)]                      # the list shrinks and grows between polls
    E.lr_poll(tk2, t0 + 3 * i); got.append(set(SEEN[-1]))
ok("a list that changes between polls still gets every market reached within ceil(n / 100) + 1 polls", set(tk[:210]) <= set().union(*got[:4]))
reset(); tk = mk(150)
E.LR["fetch"] = lambda tks: (_ for _ in ()).throw(RuntimeError("status 500"))
E.lr_poll(tk, t0)
cur_fail = E.LR_ST["cur"]
E.LR["fetch"] = lambda tks: (SEEN.append(list(tks)), {t: (0.4, 0.44) for t in tks})[1]
E.LR_ST["back_until"] = 0.0
E.lr_poll(tk, t0 + 10)
ok("a failed read does not move the cursor: the same chunk is tried again", cur_fail == 0 and SEEN[0] == sorted(tk)[:100] and E.LR_ST["cur"] == 100)
E.LR_ST.update(poll_at=0.0, calls=[]); E.lr_poll(tk, t0 + 20)
ok("the cursor wraps round the end", len(SEEN[-1]) == 100 and SEEN[-1][:50] == sorted(tk)[100:] and E.LR_ST["cur"] == 50)
ok("one call per poll and the per-minute cap are unchanged", len(E.LR_ST["calls"]) == 1 and E.LR["calls_per_min"] == 30 and E.LR["poll_every"] == 2.0)

# a kept-alive connection: one session reused, dropped after any failure
HITS = []
class Stub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    code = 200
    def do_GET(self):
        HITS.append((self.client_address[1], self.path))
        raw = b'{"orderbooks": []}'
        self.send_response(Stub.code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def log_message(self, *a): pass
srv = ThreadingHTTPServer(("127.0.0.1", 0), Stub); threading.Thread(target=srv.serve_forever, daemon=True).start()
REAL = E.KALSHI; E.KALSHI = "http://127.0.0.1:%d" % srv.server_address[1]
try:
    E.LR["fetch"] = None; E.LR_ST["http"] = None
    E._lr_get_books(["A-1", "A-2"]); s1 = E.LR_ST["http"]; E._lr_get_books(["A-1", "A-2"]); s2 = E.LR_ST["http"]
    ok("the book read reuses one session and one connection", s1 is not None and s1 is s2 and len({p for p, _ in HITS}) == 1 and len(HITS) == 2)
    Stub.code = 500
    try:
        E._lr_get_books(["A-1", "A-2"])
    except RuntimeError:
        pass
    ok("a failed read drops the session so the next one starts clean", E.LR_ST["http"] is None)
    Stub.code = 200; E._lr_get_books(["A-1", "A-2"])
    ok("and it is rebuilt on the next read", E.LR_ST["http"] is not None)
finally:
    E.KALSHI = REAL; srv.shutdown(); E._lr_http_reset()
ok("the recorder session carries no keys and is not the engine's signed one", "Session()" in ENG[ENG.index("def _lr_http("):ENG.index("def _lr_http_reset(")] and "auth" not in ENG[ENG.index("def _lr_http("):ENG.index("def _lr_http_reset(")].lower())

# the watcher starts the recorder on its own, outside the history try
i = W.index("E.lr_start()")
before = W[:i]
ok("the recorder is started after the history try's except, in its own try", before.rindex('log("history off:"') < i and re.search(r"if not backup:\s*\n\s*try:\s*\n\s*E\.lr_start\(\)", W) is not None)

# trimming the file: an old file is converted once, a new file trims in slices, and neither runs on a small file or too often
def fill(db):
    db.execute("begin"); db.executemany("insert into lt_quote(ts, ticker, league, game, bid, ask, mid, src) values(?,?,?,?,?,?,?,?)", [(i, "T%d" % i, "nba", "g", .4, .44, .42, "book" + "x" * 80) for i in range(60000)]); db.execute("commit")
    db.execute("delete from lt_quote"); return db
def filled(path):
    db = sqlite3.connect(path, isolation_level=None)
    db.executescript("create table lt_quote(ts real, ticker text, league text, game text, bid real, ask real, mid real, src text);"
                     "create table lt_game(ts real, league text, game text, team_a text, team_b text, score_a int, score_b int, period text, clock text, poss text, frac real, poss_side text);")
    return fill(db)
LRV = dict(E.LR)
E.LR.update(vacuum_every=21600.0, vacuum_min_mb=1, vacuum_margin=0)
for kind in ("old", "new"):
    p = os.path.join(TMP, "v_%s.db" % kind)
    if kind == "new":
        E.LR["file"] = p; E.LR_ST.update(db=None, db_fail_at=0.0)
        db = E.lr_db()                                  # the recorder's own open: it must make the file incremental, and cap the WAL
        ok("a file the recorder creates is incremental auto-vacuum, in WAL, with a WAL size limit", db is not None and db.execute("pragma auto_vacuum").fetchone()[0] == 2
           and db.execute("pragma journal_mode").fetchone()[0] == "wal" and db.execute("pragma journal_size_limit").fetchone()[0] == 67108864)
        db = fill(db)
    else:
        db = filled(p)
    big = os.path.getsize(p)
    E.LR_ST.update(vac_at=0.0, vacuums=0)
    did = E.lr_vacuum(db, NOW)
    db.execute("pragma wal_checkpoint(truncate)")
    ok("%s file: freed pages are handed back (file shrinks well below its peak)" % kind, did is True and os.path.getsize(p) < big * 0.2 and E.LR_ST["vacuums"] == 1 and db.execute("pragma auto_vacuum").fetchone()[0] == 2)
    ok("%s file: not again inside the interval" % kind, E.lr_vacuum(db, NOW + 60) is False)
    db.close(); E.LR_ST["db"] = None
p = os.path.join(TMP, "v_small.db"); db = filled(p); db.execute("insert into lt_quote(ts, ticker, league, game, bid, ask, mid, src) values(1,'a','b','c',.1,.2,.15,'d')"); E.LR["vacuum_min_mb"] = 10 ** 6
E.LR_ST["vac_at"] = 0.0
ok("a file with little free space is left alone", E.lr_vacuum(db, NOW) is False); db.close()
E.LR.update(LRV)
E.LR_ST["http"] = E.requests.Session(); E.LR["threads"] = []
ok("lr_stop closes the recorder's session", E.lr_stop(1) is True and E.LR_ST["http"] is None)
ok("the free-disk margin for the one-time VACUUM is 2x the file plus a fixed 1 GB", "total * page * 2 + LR[\"vacuum_margin\"]:" in ENG and E.LR["vacuum_margin"] == 1 << 30)
_free = E.shutil.disk_usage
E.shutil.disk_usage = lambda p: type("U", (), {"free": 3 * (1 << 20) + (1 << 29)})()          # more than 2x a small file, but under the extra 1 GB
E.LR.update(vacuum_every=21600.0, vacuum_min_mb=1, vacuum_margin=1 << 30)
pm = os.path.join(TMP, "v_margin.db"); dbm = filled(pm); E.LR_ST["vac_at"] = 0.0
ok("an old-format file is not converted when the free disk is under 2x plus the 1 GB margin", E.lr_vacuum(dbm, NOW) is False and dbm.execute("pragma auto_vacuum").fetchone()[0] != 2)
E.shutil.disk_usage = _free; dbm.close()
ok("the trim runs only from the prune (the writer's hourly housekeeping), not from the collector or any sell code", ENG.count("lr_vacuum(") == 2 and "lr_vacuum(db, now)" in ENG[ENG.index("def lr_prune("):ENG.index("def lr_vacuum(")])
ok("the new recorder code names no money lock and never touches the price caches or the shared cooldown",
   not re.search(r"PRICE_SEEN\[|BOOK_DEPTH\[|ACCT_COOL\[|_cool_start|SELL_LOCK", ENG[ENG.index("def lr_vacuum("):ENG.index("def lr_collect_loop(")]))
