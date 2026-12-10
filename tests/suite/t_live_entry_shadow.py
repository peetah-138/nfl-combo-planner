# CHECK: group=engine
# In-game trading S1 (SHADOW ONLY): `live_entry_shadow`. A synthetic recorder file is replayed second by second. Checks: the live triggers and
# net cents match the offline S0 study; every money function is replaced by a stub that raises (none is reached) and the only request is the
# settled-result read; no money lock (it finishes while they are held); PRICE_SEEN / BOOK_DEPTH untouched; the switch, the Pi, account
# cooldown, a busy or broken file; retention; the state-aware exits; the gate; the hourly line; the report tool (read-only).
import os, re, ast, json, time, random, sqlite3, hashlib, tempfile, threading, traceback, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("LE", os.path.join(REPO, "tools", "live_entry_report.py"))
LE = importlib.util.module_from_spec(spec); spec.loader.exec_module(LE)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()
START, END = NOW - 6 * 3600, NOW - 6 * 3600 + 1500
TA, TB = "KXNBAGAME-26NOV19LALBOS-BOS", "KXNBAGAME-26NOV19LALBOS-LAL"
FLAG = {"on": True}
COOL = {"v": 0.0}
E.shared_flag = lambda key, default=True, strict=False: FLAG["on"]
E.acct_cooldown_left = lambda now=None: COOL["v"]
LINES = []
E.console_note = LINES.append

# ---------------------------------------------------------------- every money door raises
REACHED = []
MONEY = ("account_get account_pages fetch_account _signed kalshi_send hub_kalshi sign post_sell accept_cash accept_once accept_offer "
         "_accept_with_retries auto_sell_now autosell_pass sell_single_now smart_sell_singles place_hedge buy_single single_buy single_sell "
         "idea_single_buy _buy_panel_bet killer_act _order_create _order_cancel cancel_take_profit withdraw_rfq maker_cancel maker_cancel_all "
         "clear_my_rfqs carry_quote panel_cancel clear_order_block order_contracts fresh_live_score store_x store_rows store_x_strict").split()


def boom(name):
    def f(*a, **k):
        REACHED.append(name)
        raise AssertionError("money or locked function reached: " + name)
    return f


ok("every function stubbed as a money door really exists", all(callable(getattr(E, n, None)) for n in MONEY), [n for n in MONEY if not hasattr(E, n)])
for n in MONEY:
    setattr(E, n, boom(n))

GETS = []
RESULTS = {TA: "yes", TB: "no"}


class _Resp:
    def __init__(self, tks): self.tks = tks
    def raise_for_status(self): pass
    def json(self): return {"markets": [{"ticker": t, "status": "settled", "result": RESULTS[t]} for t in self.tks if t in RESULTS]}


class FakeRequests:
    RequestException = E.requests.RequestException

    def get(self, url, params=None, timeout=None, **k):
        GETS.append((url, (params or {}).get("tickers", "")))
        return _Resp((params or {}).get("tickers", "").split(","))

    def __getattr__(self, name):
        REACHED.append("requests." + name)
        raise AssertionError("request other than a public GET: " + name)


E.requests = FakeRequests()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def build(path, seed=3):
    """One 25 minute game, two markets, a quote every 2 s, a scoreboard row about every 30 s, scoring now and then, and a few price jumps
    placed in quiet stretches."""
    db = sqlite3.connect(path)
    db.executescript(E.LR_SCHEMA)
    rng = random.Random(seed)
    sa = sb = 0
    p, t, nxt = 0.50, START, START
    while t <= END:
        if t >= nxt:
            r = rng.random()
            if t > START and r < 0.35:
                sa += rng.choice((1, 2, 3))
                p = min(0.93, p + 0.03)
            elif t > START and r < 0.65:
                sb += rng.choice((1, 2, 3))
                p = max(0.07, p - 0.03)
            db.execute("insert into lt_game values(?,?,?,?,?,?,?,?,?,?,?,?)", (t, "nba", "G1", "BOS", "LAL", sa, sb, "2nd Quarter", "5:00", "unknown", 0.5, "unknown"))
            nxt = t + rng.choice((16, 24, 70, 90))
        p = min(0.93, max(0.07, p + rng.choice((-0.004, 0, 0, 0.004))))
        if rng.random() < 0.012:
            p = min(0.93, max(0.07, p + rng.choice((-0.09, -0.05, 0.05, 0.09))))
        bid = round(p - 0.01, 3)
        ask = round(p + 0.01, 3)
        for tk, b, a, n in ((TA, bid, ask, 40), (TB, round(1 - ask, 3), round(1 - bid, 3), 25)):
            if tk == TA or int(t - START) % 4 == 0:
                db.execute("insert into lt_quote values(?,?,?,?,?,?,?,?,?,?,?)", (t, tk, "nba", "KXNBAGAME-26NOV19LALBOS", b, a, (a + b) / 2, "book", n, n + 1, 0))
        t += 2.0
    db.commit()
    db.close()


REC = os.path.join(TMP, "live_ticks.db")
HIST = os.path.join(TMP, "history.db")
build(REC)
E.LR["file"] = REC
E.STORE.update(db=None, path=None)
E.store_open(HIST)
E.SCORES_BY["nba"] = {"at": time.time(), "by": {"@BOS": [{"game": "G1", "state": "in", "detail": "5:00 - 2nd Quarter"}]}}


def q(sql, args=()):
    db = sqlite3.connect(HIST)
    db.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db.execute(sql, args)]
    finally:
        db.close()


def fresh(clear=True):
    E.lte_reset()
    FLAG["on"], COOL["v"] = True, 0.0
    if clear and q("select 1 from sqlite_master where name='live_entry_shadow'"):
        db = sqlite3.connect(HIST)
        db.execute("delete from live_entry_shadow")
        db.commit()
        db.close()


def replay(a=START, b=END + 420, step=4.0):
    t, k = a, 0
    while t <= b:
        E.lte_tick(t)
        k += 1
        if k % 10 == 0:
            E.lte_resolve(t)
        t += step
    E.lte_resolve(b)


def snapshot():
    return repr((getattr(E, "PRICE_SEEN", None), getattr(E, "BOOK_DEPTH", None)))


def main_replay():
    fresh()
    before, rec_sha = snapshot(), hashlib.sha256(open(REC, "rb").read()).hexdigest()
    replay()
    rows = q("select * from live_entry_shadow")
    by = {s: [r for r in rows if r["strategy"] == s] for s in ("E1", "E2", "E3")}
    ok("all three strategies log signals from a replayed game", all(by.values()), {k: len(v) for k, v in by.items()})
    ok("no errors were swallowed during the replay", E.LTE_ST["errors"] == 0, E.LTE_ST["err_by"])
    ok("only the win market chosen for the game is traded", {r["ticker"] for r in rows} == {TA}, {r["ticker"] for r in rows})
    r = by["E1"][0]
    ok("a row carries the thesis, the price and depth available, the state, the exit plan and the guard flags",
       bool(r["thesis"]) and r["ask_c"] and r["bid_c"] and r["ask_sz"] and r["bid_sz"] and r["cost_rt_c"] > 0 and r["lead"] is not None
       and r["horizon_s"] == 120 and 0 <= r["bucket"] < 1 and r["rule_v"] == 1 and r["edge_c"] is None
       and (r["g_fresh"], r["g_inplay"], r["g_nobreak"], r["g_twosided"], r["g_spread"]) == (1, 1, 1, 1, 1), r)
    no = next(x for x in rows if x["side"] < 0)
    ok("the NO side is priced off the mirrored book (ask = 1 - yes bid, depth = yes bid size)", no["ask_sz"] == 40 and no["bid_sz"] == 41, (no["ask_sz"], no["bid_sz"]))
    ok("E2 rows carry the price the thesis expects it to return to", all(x["target_c"] is not None for x in by["E2"]))
    late = [x for x in rows if x["exit_why"] == "no_fill"]
    ok("a signal with no book left to buy from (the recording ended) is void, not scored", all(x["ts"] > END - 30 and x["scored"] == 0 and x["net_c"] is None for x in late),
       [END - x["ts"] for x in late])
    exitable = [x for x in by["E1"] + by["E2"] if x["exit_why"] != "no_fill"]
    ok("E1 and E2 rows get an after-fee result from the planned exit", all(x["scored"] == 1 and x["net_c"] is not None for x in exitable),
       [(x["strategy"], x["scored"], x["exit_why"]) for x in exitable if x["scored"] != 1][:4])
    ok("E3 rows have an entry and wait for settlement", all(x["fill_c"] is not None and x["scored"] is None for x in by["E3"]))
    whys = {x["exit_why"] for x in by["E1"] + by["E2"]}
    ok("the exits are state-aware: time stop, other side scored, price came back", {"time", "scored_against", "reverted"} <= whys, whys)

    # the live triggers and the offline study agree
    games, _au = LE.load(REC)
    g = games[0]
    ok("offline picks the same market", g.main.ticker == TA)
    live = lambda s, v: sorted((round(x["ts"], 2), x["side"]) for x in by[s] if x["variant"] == v)
    off = lambda trig: sorted((round(t, 2), side) for side, t in trig)
    e1 = LE.e1_triggers(g)
    same = [live("E1", "%s:%s" % (d, size)) == off([(sd if d == "follow" else -sd, t) for sd, sz, t in e1 if sz == size]) for size in ("1", "2+") for d in ("follow", "fade")]
    ok("E1 triggers match the study", all(same) and len(e1) > 3, same)
    same = [live("E2", "jump%d:%ds" % (round(j * 100), w)) == off(LE.e2_triggers(g, j, w)) for j in LE.E2_JUMPS for w in LE.E2_WINDOWS]
    ok("E2 triggers match the study", all(same) and len(by["E2"]) > 3, same)
    same = [live("E3", "ask%d-%d" % (round(lo * 100), round(hi * 100))) == off(LE.e3_triggers(g, lo, hi)) for lo, hi in LE.E3_BUCKETS]
    ok("E3 triggers match the study", all(same), same)
    timed = [x for x in by["E1"] + by["E2"] if x["exit_why"] == "time" and x["ts"] + 10 + x["horizon_s"] < END]
    diffs = [abs(LE.trade(g.main, x["side"], x["ts"], 10.0, x["horizon_s"])[0] * 100 - x["net_c"]) for x in timed]
    ok("net cents on a time exit equal the study's (10 s late, 1 cent slip, a fee each side)", timed and max(diffs) < 0.01, (len(timed), max(diffs or [0])))

    # settlement: one public read, then scored
    E.LTE_ST["settle_at"] = 0.0
    del GETS[:]
    E.lte_settle(NOW)
    rows = q("select * from live_entry_shadow")
    e3 = [x for x in rows if x["strategy"] == "E3"]
    ok("settlement is one public read of at most 50 markets", len(GETS) == 1 and GETS[0][0].endswith("/markets") and len(GETS[0][1].split(",")) <= 50, GETS)
    g.main.y = 1
    d = [abs(LE.trade(g.main, 1, x["ts"], 10.0, None)[0] * 100 - x["net_c"]) for x in e3]
    ok("E3 rows score at settlement after fees, matching the study", e3 and all(x["scored"] == 1 and x["exit_why"] == "settled" for x in e3) and max(d) < 0.01, d[:3])
    ok("every filled row also records what holding would have paid", all(x["settle_net_c"] is not None for x in rows if x["fill_c"] is not None))
    E.lte_settle(NOW + 60)
    ok("no second settlement read inside 30 minutes", len(GETS) == 1)
    ok("PRICE_SEEN and BOOK_DEPTH were not written", snapshot() == before)
    ok("the recorder file was not changed", hashlib.sha256(open(REC, "rb").read()).hexdigest() == rec_sha)
    n = len(rows)
    E.lte_reset()
    replay()
    ok("a restart over the same data adds no duplicate rows", q("select count(*) n from live_entry_shadow")[0]["n"] == n)

    # the hourly line and the report
    del LINES[:]
    line = E.lte_note(NOW)
    ok("one hourly summary line with counts per league and strategy", line and LINES == [line] and "nba E1 signals" in line and "COLLECTING" in line, line)
    ok("the line has no dollars, tickers or newlines", "$" not in line and "KX" not in line and "\n" not in line)
    E.lte_note(NOW + 60)
    ok("at most one line an hour", len(LINES) == 1)
    sha = hashlib.sha256(open(HIST, "rb").read()).hexdigest()
    out = []
    LE.run_shadow(HIST, out.append, engine=E)
    text = "\n".join(out)
    ok("the report gives counts and after-fee results per league and strategy",
       all(("league=nba strategy=%s " % s) in text for s in ("E1", "E2", "E3")) and "net_after_fee_c=" in text and "signals=" in text, text[:600])
    ok("the report shows no ticker or dollar sign and leaves the file alone", "$" not in text and "KX" not in text and hashlib.sha256(open(HIST, "rb").read()).hexdigest() == sha)
    out = []
    LE.main(["--shadow", "--history-db", HIST], out.append)
    ok("--shadow runs end to end with a throwaway engine copy", any("live_entry_shadow_verdict league=nba" in x for x in out), out[:3])
    out = []
    LE.run_shadow(os.path.join(TMP, "none.db"), out.append, engine=E)
    ok("no shadow rows reads COLLECTING", "COLLECTING" in out[0])
    # the dev Mac's read-only log window (source=db) serves this table, every column unmasked
    home = tempfile.mkdtemp()
    ws = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
    W = importlib.util.module_from_spec(ws)
    ws.loader.exec_module(W)
    src, dst = sqlite3.connect(HIST), sqlite3.connect(os.path.join(home, W.LOG_DB_FILE))
    src.backup(dst)
    src.close()
    dst.close()
    got = json.loads(W.log_db_answer({}, E, {"table": "live_entry_shadow", "limit": "5"}, home=home))
    first = dict(zip(got["columns"], got["rows"][0])) if got.get("rows") else {}
    ok("the log reader's source=db returns the table", set(E.LTE_COLS) | set(E._LTE_LATER) <= set(got.get("columns", [])) and first.get("league") == "nba"
       and first.get("thesis") and first.get("ticker") == TA, str(got)[:300])
    ok("no column of it is masked as a credential", not [c for c in got.get("columns", []) if W._RX_SECRETCOL.search(c)])


section("replay", main_replay)


def switches():
    fresh()
    FLAG["on"] = False
    replay(START, START + 400)
    ok("switch off: nothing is recorded", q("select count(*) n from live_entry_shadow")[0]["n"] == 0)
    fresh()
    COOL["v"] = 30.0
    del GETS[:]
    replay(START, START + 400)
    E.lte_settle(NOW)
    ok("account cooldown: nothing is read, written or asked", q("select count(*) n from live_entry_shadow")[0]["n"] == 0 and not GETS and E.LTE_ST["cooled"] > 0)
    fresh()
    E.ROLE_BACKUP, was = True, E.ROLE_BACKUP
    try:
        replay(START, START + 400)
        ok("the Pi never records or starts the thread", q("select count(*) n from live_entry_shadow")[0]["n"] == 0 and E.lte_start() is False)
    finally:
        E.ROLE_BACKUP = was
    fresh()
    real = E.shared_flag
    E.shared_flag = boom_flag
    try:
        ok("a settings read that raises means off, quietly", E.lte_tick(START + 100) == 0)
    finally:
        E.shared_flag = real
    fresh()
    bad = os.path.join(TMP, "broken.db")
    open(bad, "wb").write(b"not a database" * 100)
    E.LR["file"] = bad
    try:
        ok("a broken recorder file is counted, never raised", E.lte_tick(START + 100) == 0 and E.lte_resolve(START + 100) == 0 and E.LTE_ST["errors"] > 0)
    finally:
        E.LR["file"] = REC
    fresh()
    path = E.STORE["path"]
    E.STORE["path"] = None
    try:
        ok("no history file open: nothing happens", E.lte_flush() == 0 and E.lte_resolve(NOW) == 0 and E.lte_gate("nba", "E1")["verdict"] == "COLLECTING")
    finally:
        E.STORE["path"] = path


def boom_flag(*a, **k):
    raise RuntimeError("settings")


section("switches", switches)


def locks():
    fresh()
    held, done = threading.Event(), threading.Event()

    def holder():
        with E._SLOCK, E.SELL_LOG_LOCK, E._SQ["lock"], E._SQ["buy"], E._SQ["sell"]:
            held.set()
            done.wait(60)

    h = threading.Thread(target=holder, daemon=True)
    h.start()
    held.wait(5)
    res = {}

    def work():
        replay(START, START + 700)
        E.LTE_ST["settle_at"] = 0.0
        E.lte_settle(NOW)
        res["note"] = E.lte_note(NOW)
        res["gate"] = E.lte_gate("nba", "E1", NOW)

    w = threading.Thread(target=work, daemon=True)
    w.start()
    w.join(40)
    finished = not w.is_alive()
    done.set()
    h.join(5)
    ok("it finishes while the sale, queue and history locks are all held", finished and res.get("note") and q("select count(*) n from live_entry_shadow")[0]["n"] > 0)


section("locks", locks)


def busy():
    fresh()
    replay(START, START + 300)
    n = q("select count(*) n from live_entry_shadow")[0]["n"]
    blocker = sqlite3.connect(HIST, isolation_level=None)
    blocker.execute("begin immediate")
    try:
        t0 = time.time()
        for t in range(0, 200, 4):
            E.lte_tick(START + 300 + t)
            if E.LTE_ST["buf"]:
                break
        ok("a busy history file keeps the rows for later instead of waiting", E.LTE_ST["buf"] and time.time() - t0 < 20 and E.LTE_ST["err_by"].get("flush"), E.LTE_ST["err_by"])
    finally:
        blocker.execute("rollback")
        blocker.close()
    E.lte_flush(START + 600)
    ok("and writes them once the file is free", not E.LTE_ST["buf"] and q("select count(*) n from live_entry_shadow")[0]["n"] > n)


section("busy", busy)


def retention():
    fresh()
    replay(START, START + 700)
    n = q("select count(*) n from live_entry_shadow")[0]["n"]
    row = dict(E.LTE_ST["buf"][0]) if E.LTE_ST["buf"] else {c: None for c in E.LTE_COLS}
    row.update(ts=NOW - 100 * 86400, ticker="KXOLD-X-Y", strategy="E3", variant="v")
    E.LTE_ST["buf"] = [row]
    E.lte_flush(NOW)
    ok("rows older than the keep window are pruned", n > 5 and not q("select 1 from live_entry_shadow where ticker='KXOLD-X-Y'"))
    cap = E.LTE["cap"]
    E.LTE["cap"] = 5
    try:
        E.LTE_ST["buf"] = [dict(row, ts=NOW - 5)]
        E.lte_flush(NOW)
        ok("the table never exceeds its row cap", q("select count(*) n from live_entry_shadow")[0]["n"] == 5)
    finally:
        E.LTE["cap"] = cap
    E.LTE_ST["settle_at"] = 0.0
    E.lte_settle(NOW + 30 * 86400)
    ok("a row nobody can score is given up after a week", not q("select 1 from live_entry_shadow where scored is null"))


section("retention", retention)


def exits():
    base = {"ts": 1000.0, "side": 1, "lag_s": 2.0, "strategy": "E1", "horizon_s": 120.0, "team": "BOS", "fill_c": None, "fill_ts": None, "target_c": None}
    quotes = [(1000.0 + i * 2, 0.49, 0.51) for i in range(200)]
    quiet = [(990.0, "BOS", "LAL", 0, 0)]
    u = E.lte_outcome(base, quotes, quiet, 2000.0)
    ok("time stop: entry 10 s late at the ask, exit at the bid after 120 s", u["fill_ts"] == 1010.0 and u["exit_ts"] == 1130.0 and u["exit_why"] == "time" and u["net_c"] < -2, u)
    u = E.lte_outcome(base, quotes, quiet + [(1040.0, "BOS", "LAL", 0, 3)], 2000.0)
    ok("the other side scoring sells at once (10 s later)", u["exit_why"] == "scored_against" and u["exit_ts"] == 1050.0, u)
    u = E.lte_outcome(base, quotes, quiet + [(1040.0, "BOS", "LAL", 3, 0)], 2000.0)
    ok("our side scoring does not", u["exit_why"] == "time", u)
    u = E.lte_outcome(dict(base, side=-1), quotes, quiet + [(1040.0, "BOS", "LAL", 3, 0)], 2000.0)
    ok("for a NO position the team scoring is the one against us", u["exit_why"] == "scored_against", u)
    back = [(t, 0.59, 0.61) if t >= 1060 else (t, b, a) for t, b, a in quotes]
    u = E.lte_outcome(dict(base, strategy="E2", horizon_s=300.0, target_c=58.0), back, quiet, 2000.0)
    ok("E2 sells when the price is back where the thesis said", u["exit_why"] == "reverted" and u["exit_ts"] == 1060.0 and u["net_c"] > 0, u)
    thin = [(t, None, a) if 1100 <= t < 1160 else (t, b, a) for t, b, a in quotes]
    u = E.lte_outcome(base, thin, quiet, 2000.0)
    ok("no bid at the exit: it holds until there is one", u["exit_why"] == "time+waited" and u["exit_ts"] == 1160.0, u)
    u = E.lte_outcome(base, [(t, None, a) for t, _b, a in quotes], quiet, 2000.0)
    ok("no bid ever: left open for settlement, not scored as zero", "net_c" not in u and "scored" not in u and u["fill_c"] == 51.0, u)
    u = E.lte_outcome(base, [(t, 0.49, None) for t, _b, _a in quotes], quiet, 2000.0)
    ok("nothing to buy: void, not counted", u == {"scored": 0, "exit_why": "no_fill"}, u)
    ok("before the exit time nothing is scored", "net_c" not in E.lte_outcome(base, quotes[:30], quiet, 1058.0))
    u = E.lte_outcome(dict(base, lag_s=25.0), quotes, quiet, 2000.0)
    ok("a signal seen late is entered late", u["fill_ts"] == 1026.0, u)


section("exits", exits)


def gate():
    def rows(net, games=60, per=6, days=15, **over):
        rng = random.Random(1)
        out = []
        for g in range(games):
            for i in range(per):
                r = {"league": "nba", "strategy": "E2", "variant": "jump5:30s", "rule_v": 1, "ts": 1_700_000_000 + (g % days) * 86400 + i * 200, "game": "g%d" % g,
                     "scored": 1, "net_c": net + rng.uniform(-1, 1), "fill_c": 50.0, "settle_net_c": -3.0, "g_fresh": 1, "g_inplay": 1, "g_nobreak": 1,
                     "g_twosided": 1, "g_spread": 1}
                r.update(over)
                out.append(r)
        return out

    v = E.lte_gate_rows(rows(3.0, games=120), "nba", "E2")
    ok("gate: a clear edge with enough held-out games passes", v["verdict"] == "PASS" and v["games"] >= 40 and v["lo_c"] > 0, v)
    ok("gate: a clear loser is refuted", E.lte_gate_rows(rows(-3.0, games=120), "nba", "E2")["verdict"] == "REFUTED")
    ok("gate: thin data is still collecting", E.lte_gate_rows(rows(3.0, games=20), "nba", "E2")["verdict"] == "COLLECTING")
    ok("gate: rows a live guard would have blocked do not count", E.lte_gate_rows(rows(3.0, games=120, g_fresh=0), "nba", "E2")["verdict"] == "COLLECTING")
    ok("gate: an older rule version does not count", E.lte_gate_rows(rows(3.0, games=120, rule_v=0), "nba", "E2")["verdict"] == "COLLECTING")
    ok("gate: another league's rows do not count", E.lte_gate_rows(rows(3.0, games=120), "nfl", "E2")["verdict"] == "COLLECTING")
    ok("gate: garbage fails closed", E.lte_gate_rows([None], "nba", "E2")["verdict"] == "COLLECTING")


section("gate", gate)


def wiring():
    ok("on by default, registered in every settings list", E.CFG.get("live_entry_shadow") is True and "live_entry_shadow" in E.SHARED_KEYS and "live_entry_shadow" in E.WATCHER_SYNCED)
    w = open("wtest/combo_watcher.py", encoding="utf-8").read()
    ok("the watcher syncs and saves the switch and starts the thread only off the backup path",
       w.count('"live_entry_shadow"') >= 2 and "E.lte_start()" in w and w.index("E.lr_start()") < w.index("E.lte_start()"))
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    m = re.search(r"tgl\('live_entry_shadow'.*", js)
    ok("there is a plain-words switch in Settings", m and "never buys or sells" in m.group(0) and "$" not in m.group(0))
    block = ENG[ENG.index("# ---- in-game trading S1"):ENG.index("# ---- end in-game trading S1")]
    names = {n.id for n in ast.walk(ast.parse(block)) if isinstance(n, ast.Name)}
    banned = set(MONEY) | {"_SLOCK", "_SQ", "SELL_LOG_LOCK", "PRICE_SEEN", "BOOK_DEPTH", "KALSHI", "requests"}
    ok("the block names no money function, money lock or price cache", not names & banned, names & banned)
    used = set(re.findall(r"\blte_gate\(", ENG.replace(block, "")))
    ok("nothing outside the block reads the gate", not used)
    ok("none of the money doors was reached in this whole run", not REACHED, REACHED)


section("wiring", wiring)
