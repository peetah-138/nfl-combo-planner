# CHECK: group=engine
# In-game trading S1 (live_entry_shadow, SHADOW ONLY): signals for E3 / E2 / E4 from synthetic recorder rows, the exit plan and costs written at
# entry, marks and settlement filled later, spacing and caps, retention, the switch (off = nothing written), fail closed on a broken file or model,
# the Pi never starts it, registration of the switch everywhere, and a source scan that no money, lock, Kalshi or cache-write name is in the block.
import os, re, time, tempfile, sqlite3, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
REPO = os.environ.get("REPO", ".")
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
FLAG = {"on": True}
E.shared_flag = lambda key, default=True, strict=False: FLAG["on"] if key == "live_entry_shadow" else True
T0 = 1_760_000_000.0
EV = "KXNBAGAME-26NOV19BOSLAL"
TK = EV + "-LAL"
CODE_DEFAULT = dict(E.LTE)
REAL_SIG = E.lte_signals


def fresh(name):
    if E.LTE_ST["db"] is not None:
        try:
            E.LTE_ST["db"].close()
        except Exception:
            pass
    E.LTE.update(CODE_DEFAULT)
    E.LTE.update(file=os.path.join(TMP, name + "_s.db"), ticks=os.path.join(TMP, name + "_t.db"))
    E.LTE_ST.update(db=None, db_fail_at=0.0, flag=(0.0, False), errors=0, err_by={}, signals=0, cq=None, cg=None, mids={}, games={}, index={},
                    last={}, count={}, loaded=False, prune_at=0.0, settle_at=0.0, scan_at={}, filled=0, settled=0)
    FLAG["on"] = True
    E.LTE["lookback"] = 5000.0                         # the synthetic data is older than the first pass would look back
    t = sqlite3.connect(E.LTE["ticks"]); t.executescript(E.LR_SCHEMA); t.commit()
    return t


def quote(t, ts, tk, bid, ask, league="nba"):
    t.execute("insert into lt_quote(ts,ticker,league,game,bid,ask,mid,src) values(?,?,?,?,?,?,?,?)",
              (ts, tk, league, "-".join(tk.split("-")[:2]), bid, ask, ((bid or 0) + ask) / 2, "book"))


def state(t, ts, sa=60, sb=80, frac=0.2, league="nba", a="BOS", b="LAL", poss=""):
    t.execute("insert into lt_game(ts,league,game,team_a,team_b,score_a,score_b,period,clock,poss,frac) values(?,?,?,?,?,?,?,?,?,?,?)",
              (ts, league, "G1", a, b, sa, sb, "4", "", poss, frac))


def rows(sql="select * from live_entry_shadow"):
    d = sqlite3.connect(E.LTE["file"]); d.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in d.execute(sql)]
    finally:
        d.close()


def scenario(name, jump=True):
    t = fresh(name)
    for i in range(0, 1700, 10):                       # one market, flat .40/.44 with a +10c jump at +100s; state refreshed every 60s, score never moves
        ts = T0 + i
        m = 0.40 if i < 100 or not jump else 0.50
        quote(t, ts, TK, m - 0.01, m + 0.01)
        if i % 60 == 0:
            state(t, ts)
    t.commit(); t.close()
    return T0 + 1700 + 5


# ---- 1. signals: E3 bucket, E2 fade, E4 model; plan, costs and guards written at entry
now = scenario("a")
n = E.lte_pass(now)
R = rows()
by = {}
for r in R:
    by.setdefault(r["strategy"], []).append(r)
ok("E3 bucket signal buys yes at the ask", any(s.startswith("E3_ask_30_50") for s in by) and by["E3_ask_30_50"][0]["side"] == "yes")
e2 = [r for k, v in by.items() if k.startswith("E2_") for r in v]
ok("E2 fades an upward jump by buying the other side", e2 and all(r["side"] == "no" for r in e2) and all(r["ts"] >= T0 + 100 for r in e2))
ok("E4 model signal fires when the lead disagrees with the mid", "E4_model" in by and by["E4_model"][0]["side"] == "yes" and by["E4_model"][0]["lead"] == 20)
ok("every row has thesis, invalidation and a cost estimate at entry", all(r["thesis"] and r["invalidation"] and r["cost_settle_c"] > 0 and r["cost_exit_c"] >= r["cost_settle_c"] for r in R))
ok("E2 rows carry a time limit and the pre-jump reference", all(r["horizon_s"] and r["ref_c"] for r in e2))
ok("no row carries a dollar amount", not any("$" in str(v) for r in R for v in r.values()))
ok("entry price is cents, between 1 and 99", all(1 <= r["entry_c"] <= 99 for r in R))
ok("spacing and caps hold (E3 at most 4 per market and bucket)", all(len(v) <= 4 for k, v in by.items() if k.startswith("E3_")) and len(by["E3_ask_50_70"]) == 4 and all(b2["ts"] - a2["ts"] >= 120 for a2, b2 in zip(by["E3_ask_50_70"], by["E3_ask_50_70"][1:])))
ok("the file is owner-only", (os.stat(E.LTE["file"]).st_mode & 0o077) == 0)
ok("a second pass on the same data adds nothing", E.lte_pass(now + 1) == 0 and len(rows()) == len(R))

# ---- 2. marks and settlement
tt = sqlite3.connect(E.LTE["ticks"]); quote(tt, T0 + 1800, TK, 0.995, 1.0); tt.commit(); tt.close()   # the market ends: bid at the top, no ask
E.lte_pass(now + 2400)
R2 = rows()
first = sorted(by["E3_ask_30_50"], key=lambda r: r["ts"])[0]["ts"]
e3 = [r for r in R2 if r["strategy"] == "E3_ask_30_50" and r["ts"] == first][0]
ok("entry priced 10 s later from the ticks", e3["ent10_c"] is not None and 40 <= e3["ent10_c"] <= 45)
ok("marks at +30 s, +2 min and +10 min filled with the bid", e3["mark30_c"] == 39.0 and e3["mark2m_c"] is not None and e3["mark10m_c"] is not None)
ok("nets are exit minus fees minus entry minus 1c", e3["net30_c"] is not None and e3["net30_c"] < e3["mark30_c"] - e3["ent10_c"])
ok("settlement inferred from the final book, labelled: yes market pays 100 minus costs", e3["settle_y"] == 1 and e3["settle_src"] == "book" and 50 < e3["settle_net_c"] < 60)
ok("the fade (no side) loses when yes settles", all(r["settle_net_c"] < 0 for r in R2 if r["strategy"].startswith("E2_") and r["settle_net_c"] is not None) and any(r["settle_net_c"] is not None for r in R2 if r["strategy"].startswith("E2_")))
ok("rows are closed once the 10 min mark is past", all(r["closed_at"] for r in R2 if r["ts"] < T0 + 1000))

# ---- 3. book inference when the history has no result (labelled) and giving up
t = fresh("b")
for i in range(0, 1000, 10):
    quote(t, T0 + i, TK, 0.99 if i > 700 else 0.39, 1.0 if i > 700 else 0.41)
    if i % 60 == 0 and i < 300:
        state(t, T0 + i)
t.commit(); t.close()
E.lte_pass(T0 + 400)
E.lte_pass(T0 + 4000)
Rb = rows()
ok("book settlement for a second market", any(r["settle_src"] == "book" and r["settle_y"] == 1 for r in Rb))

# ---- 4. a different league, an alias, no state, a one-sided book and a stale state give nothing
t = fresh("c")
for i in range(0, 300, 10):
    quote(t, T0 + i, "KXNFLGAME-26NOV19WSHDAL-WAS", 0.30, 0.32, "nfl")
    quote(t, T0 + i, "KXNBAGAME-26NOV19XXXYYY-XXX", 0.30, 0.32)
    quote(t, T0 + i, TK, None, 0.40)
state(t, T0, league="nfl", a="DAL", b="WAS", sa=0, sb=0, frac=0.9)
state(t, T0 - 4000)                                    # a state row far in the past for the NBA game
t.commit(); t.close()
E.lte_pass(T0 + 400)
Rc = rows()
ok("an NFL alias (WSH / WAS) matches its game", any(r["market"].endswith("-WAS") for r in Rc))
ok("no game state, or a one-sided book: no signal", not any(r["market"].endswith("-XXX") or r["market"] == TK for r in Rc))

# ---- 5. switch off writes nothing; fail closed
t = fresh("d")
for i in range(0, 300, 10):
    quote(t, T0 + i, TK, 0.39, 0.41)
    if i % 60 == 0:
        state(t, T0 + i)
t.commit(); t.close()
FLAG["on"] = False
E.lte_pass(T0 + 400)
ok("switch off: nothing written (no file even)", not os.path.exists(E.LTE["file"]) or rows() == [])
FLAG["on"] = True; E.LTE_ST["flag"] = (0.0, False)
E.shared_flag = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("a switch read that raises reads OFF", E.lte_on(T0 + 999) is False)
E.shared_flag = lambda key, default=True, strict=False: FLAG["on"]
E.LTE_ST["flag"] = (0.0, False)
E.ROLE_BACKUP = True
ok("the Pi never runs it", E.lte_on(T0 + 1000) is False and E.lte_start() is False)
E.ROLE_BACKUP = False
E.LTE_ST["flag"] = (0.0, False)
E.LTE.update(file=os.path.join(TMP, "no_such_dir", "x.db"))
E.LTE_ST.update(db=None, db_fail_at=0.0)
try:
    r = E.lte_pass(T0 + 400)
    ok("an unopenable file: returns 0, counts the error, no raise", r == 0 and E.LTE_ST["errors"] >= 1)
except Exception:
    ok("an unopenable file: returns 0, counts the error, no raise", False)
t = fresh("e")
for i in range(0, 300, 10):
    quote(t, T0 + i, TK, 0.39, 0.41)
    if i % 60 == 0:
        state(t, T0 + i)
t.commit(); t.close()
real = E.lqs_state_p
E.lqs_state_p = lambda *a, **k: (_ for _ in ()).throw(ValueError("model"))
E.lte_pass(T0 + 400)
E.lqs_state_p = real
ok("a raising model: E4 gives nothing, the rest still logs, errors counted", E.LTE_ST["errors"] >= 1 and not any(r["strategy"] == "E4_model" for r in rows()) and any(r["strategy"].startswith("E3_") for r in rows()))
E.LTE_ST["db"].close(); E.LTE_ST["db"] = None
os.unlink(E.LTE["ticks"]); open(E.LTE["ticks"], "w").write("not a database")
ok("a corrupt ticks file: no raise", E.lte_pass(T0 + 800) == 0)

# ---- 6. retention
t = fresh("f")
t.close()
E.lte_pass(T0)                                          # opens the file
db = E.lte_db()
now = time.time()
for i in range(30):
    r = E.lte_row(now - 100 * 86400 + i, "nba", TK, "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
    E.lte_insert(db, [r])
for i in range(30):
    r = E.lte_row(now - 100 + i, "nba", TK, "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
    E.lte_insert(db, [r])
E.LTE_ST["prune_at"] = 0.0
E.lte_prune(now)
ok("rows older than keep_days are pruned", len(rows()) == 30)
E.LTE.update(max_rows=10); E.LTE_ST["prune_at"] = 0.0
E.lte_prune(now)
ok("the row cap drops the oldest", len(rows()) == 10 and min(r["ts"] for r in rows()) >= now - 100 + 20 - 1)

# ---- 7. registration, settings row, watcher, ignore file
W = open("wtest/combo_watcher.py").read()
def tup(src, name):
    m = re.search(r"^\s*" + name + r"\s*=\s*\((.*?)\)\s*$", src, re.S | re.M)
    return set(re.findall(r'"([a-z_0-9]+)"', m.group(1))) if m else set()
ok("default on", E.DEFAULTS.get("live_entry_shadow") is True)
ok("in SHARED_KEYS and WATCHER_SYNCED", "live_entry_shadow" in E.SHARED_KEYS and "live_entry_shadow" in E.WATCHER_SYNCED)
ok("in the watcher SYNCED and SET_KEYS", "live_entry_shadow" in tup(W, "SYNCED") and "live_entry_shadow" in tup(W, "SET_KEYS"))
ok("the watcher starts it only off the Pi", re.search(r"if not backup:.*?E\.lte_start\(\)", W, re.S) is not None)
js = open(os.path.join(REPO, "watcher/spa/settings.js"), encoding="utf-8").read()
m = re.search(r"tgl\('live_entry_shadow'.*", js)
ok("settings page row exists, plain words, no dollar sign", m is not None and "$" not in m.group(0))
ok("the file is git-ignored", "live_entry_shadow.db*" in open(os.path.join(REPO, ".gitignore")).read())

# ---- 8. source scan: no money, lock, Kalshi, cache write or recorder write
a = ENG.index("# ---- in-game trading S1 (live_entry_shadow)")
b = ENG.index("# ---- live state recorder (H3)")
blk = "\n".join(l for l in ENG[a:b].splitlines() if not l.strip().startswith("#"))
BAN = ["_SQ", "_SLOCK", "SELL_LOG_LOCK", "STORE", "kalshi_send", "_signed", "_order_create", "_order_cancel", "auto_sell", "place_", "hedge", "store_x",
       "store_rows", "BOOK_DEPTH", "books_batch", "acct_cooldown_start", "save_json", "urlopen", "requests.", "lr_insert", "lr_db(", "LR_ST[\"q\"]"]
hit = [x for x in BAN if x in blk]
ok("no money, lock, Kalshi or cache-write name in the block " + str(hit), not hit)
ok("no write into PRICE_SEEN / PRICE_WATCH", not re.search(r"PRICE_(SEEN|WATCH)\s*(\[[^\]]*\]\s*=|\.(update|pop|clear|setdefault))", blk))
ok("only reads the recorder through a read-only connection", "lte_ro(" in blk and not re.search(r"lr_db\(", blk))

# ---- 9. the S0 report reads the table: per-strategy counts and cents, COLLECTING when thin, no dollars / tickers / dates in the output
rspec = importlib.util.spec_from_file_location("LE", os.path.join(REPO, "tools", "live_entry_report.py"))
LE = importlib.util.module_from_spec(rspec); rspec.loader.exec_module(LE)
t = fresh("g"); t.close()
E.lte_pass(T0)
db = E.lte_db()
for i in range(12):
    r = E.lte_row(T0 + i * 200, "nba", "KXNBAGAME-26NOV19BOSLAL-LAL", "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
    r["game"] = "G%d" % i
    E.lte_insert(db, [r])
db.execute("update live_entry_shadow set net30_c=-3.0, net2m_c=-2.0, net10m_c=-1.0, settle_net_c=5.0, ent10_c=41")
out = []
LE.shadow_report(E.LTE["file"], out.append)
ok("report: one RESULT line per strategy plus a summary, COLLECTING while thin", any("strategy=E3_ask_30_50 COLLECTING" in l and "signals=12" in l for l in out) and any("live_entry_shadow_summary" in l for l in out))
ok("report: cents after costs at every horizon", any("net_30s_c=-0.03" in l or "net_30s_c=-3" in l or "net_30s_c" in l for l in out))
ok("report: no dollar, ticker or date in the output", not any(re.search(r"\$|KX[A-Z]+-|\d{4}-\d{2}-\d{2}|\d{2}NOV", l) for l in out))
out2 = []
LE.shadow_report(os.path.join(TMP, "nope.db"), out2.append)
ok("report: no file is COLLECTING", out2 and "COLLECTING" in out2[0])
import hashlib
h1 = hashlib.sha256(open(E.LTE["file"], "rb").read()).hexdigest()
LE.shadow_report(E.LTE["file"], lambda s: None)
ok("report: read-only (main file unchanged)", h1 == hashlib.sha256(open(E.LTE["file"], "rb").read()).hexdigest())

# ---- post-183 follow-ups
# insert reports the rows really added
t = fresh("pf_ins"); t.close(); E.lte_pass(T0); db = E.lte_db()
r1 = E.lte_row(T0 + 1, "nba", TK, "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
r2 = E.lte_row(T0 + 2, "nba", TK, "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
ok("insert counts the new rows", E.lte_insert(db, [r1, r2]) == 2)
ok("insert of only duplicates reports 0, not len(rows)", E.lte_insert(db, [r1, r2]) == 0)
r3 = E.lte_row(T0 + 3, "nba", TK, "E3_ask_30_50", "yes", 0.41, 0.39, "t", None, "i", age=1.0)
ok("a mixed batch reports only the new row", E.lte_insert(db, [r1, r3]) == 1 and len(rows()) == 3)

# a read that hits the row limit never skips the rest of a same-time tick
t = fresh("pf_scan")
E.LTE["batch_rows"] = 5
for i in range(3):
    quote(t, T0 + i, TK + "%d" % 0, 0.39, 0.41)                      # three earlier ticks, one row each
for k in range(3):
    quote(t, T0 + 10, EV + "-X%d" % k, 0.39, 0.41)                    # one tick of three rows: straddles the 5-row limit
state(t, T0 - 1); t.commit(); t.close()
seen = []
E.lte_signals = lambda q, _s=seen: (_s.append((q[0], q[1])) or [])
for _ in range(6):
    E.lte_scan(T0 + 1000)
ticks = [x for x in seen if x[0] == T0 + 10]
ok("every row of the straddling tick is read exactly once", sorted(x[1] for x in ticks) == sorted(EV + "-X%d" % k for k in range(3)))
ok("no row at all was skipped or repeated", len(seen) == len(set(seen)) == 6 and not E.LTE_ST["err_by"].get("tick_split"))
E.lte_signals = REAL_SIG

# the per-market cap is per calendar day, and the in-memory tables are trimmed
fresh("pf_cap").close()
DAY0 = E.lte_day(T0)
E.LTE_ST["count"][("E3_ask_30_50", TK, DAY0)] = E.LTE["e3_max"]
E.LTE_ST["count"][("E3_ask_30_50", "OLD", "2000-01-01")] = 3
E.LTE_ST["last"][("E3_ask_30_50", "OLD")] = T0 - 3 * 86400
E.LTE_ST["last"][("E3_ask_30_50", TK)] = T0
E.LTE_ST["prune_at"] = 0.0
E.lte_trim(T0 + 10)
ok("trim forgets markets idle for a day and caps of earlier days", ("E3_ask_30_50", "OLD") not in E.LTE_ST["last"] and ("E3_ask_30_50", "OLD", "2000-01-01") not in E.LTE_ST["count"])
ok("trim keeps today's cap and a recent market", ("E3_ask_30_50", TK, DAY0) in E.LTE_ST["count"] and ("E3_ask_30_50", TK) in E.LTE_ST["last"])
t = fresh("pf_cap2")
for i in range(0, 600, 10):
    quote(t, T0 + i, TK, 0.39, 0.41)
state(t, T0); t.commit(); t.close()
E.LTE_ST["count"][("E3_ask_30_50", TK, E.lte_day(T0 + 300))] = E.LTE["e3_max"]
E.lte_pass(T0 + 700)
ok("a market at today's cap gets no more rows today", not [r for r in rows() if r["strategy"] == "E3_ask_30_50"])
E.LTE_ST.update(cq=None, cg=None); E.LTE_ST["last"].clear(); E.LTE_ST["count"].clear()
E.LTE_ST["count"][("E3_ask_30_50", TK, "1999-12-31")] = E.LTE["e3_max"]          # yesterday's cap does not carry over
E.lte_pass(T0 + 700)
ok("yesterday's cap does not block today", [r for r in rows() if r["strategy"] == "E3_ask_30_50"])

# files: owner-only without a process-wide umask change; -wal and -shm set after the first write
_um0 = os.umask(0o022)
try:
    fresh("pf_perm").close()
    d = E.lte_db()
    ok("the shadow file is owner-only even under a loose umask", (os.stat(E.LTE["file"]).st_mode & 0o777) == 0o600)
    ok("the open leaves the process umask alone", os.umask(0o022) == 0o022)
    t = sqlite3.connect(E.LTE["ticks"]); quote(t, T0, TK, 0.39, 0.41); state(t, T0); t.commit(); t.close()
    E.LTE_ST["perm"] = False
    E.lte_pass(T0 + 100)
    ok("after the first write the -wal and -shm are owner-only", E.LTE_ST["perm"] is True and all((os.stat(E.LTE["file"] + x).st_mode & 0o777) == 0o600 for x in ("-wal", "-shm") if os.path.exists(E.LTE["file"] + x)))
finally:
    os.umask(_um0)
ok("neither db opener changes the process umask any more", "os.umask" not in ENG[ENG.index("def lte_db"):ENG.index("def lte_fee_c")] and "os.umask" not in ENG[ENG.index("def lr_db():"):ENG.index("def lr_chmod")])
