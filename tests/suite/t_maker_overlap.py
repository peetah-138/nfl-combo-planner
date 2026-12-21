# CHECK: group=engine
# Standing orders respect the overlap guard (issue #374). A real (mode "on") standing buy order is NOT posted on a game
# that already has overlap_n open bets or overlap_pct of the sizing base at risk (same Settings switch and numbers as
# killer deals), and not when the open bets or the balance can't be read (fails closed). Stricter only: the switch off,
# watch mode (paper orders only) and a clear game behave exactly as before. Fakes only: no network, no orders.
import os, time, tempfile, importlib.util, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.MAIN_SAVED = os.path.join(E.HERE, "no_shared_settings.json")
E.SIZING_FILE = os.path.join(E.HERE, "sizing.json")
E.ORDER_LEDGER = os.path.join(E.HERE, "orders.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
SRC = open("wahome/engine.py").read()

E.store_x("create table if not exists killer(ts real, kind text, legs text, picks text, mode text, status text, "
          "stake real, pays real, pct real, why text, outcome text)")
E.store_x("create table if not exists maker(ts real, ticker text, pick text, mode text, price real, n int, fair real, "
          "status text, order_id text, filled real, outcome text, updated real, kick real, why text)")
POSTS, SENT = [], []
E.kalshi_send = lambda method, path, body=None, **k: SENT.append((method, path)) or {"order": {"order_id": "o1", "status": "resting"}}
E._maker_status = lambda oid: ("resting", 0)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.started = lambda x: False
E.steady = lambda t, f, mins=None: True
E.book_depth = lambda t, max_age=None: {"thin": False, "ask": 0.5, "ask_size": 100}
E.trading_paused = lambda: False
E.role_backup = lambda: False
E.can_trade = lambda: True
E.week_spend = lambda *a, **k: 0.0
E.maker_fair = lambda x: x["fair"]
E._maker_post = lambda t, n, price, exp: POSTS.append((t, n, price)) or "oid-1"
E.CFG.update(maker_mode="on", killer_mode="watch", budget=1000, overlap_guard=True, overlap_n=2, overlap_pct=8)
E.LEAGUE["code"] = "nba"

G1, G2, G4 = "KXNBAGAME-26NOV23AAABBB", "KXNBAGAME-26NOV23CCCDDD", "KXNBAGAME-26NOV23GGGHHH"
SHARP = {"parts": {"Hawks": {"sportsbook": 0.55, "polymarket": 0.56, "pinnacle": 0.555}}}
ACCT = {"bets": [], "pos": [], "bets_err": None, "pos_err": None}


def fake_cap_bets(now=None):
    if ACCT["bets_err"]:
        raise ACCT["bets_err"]
    return list(ACCT["bets"])


def fake_positions():
    if ACCT["pos_err"]:
        raise ACCT["pos_err"]
    return list(ACCT["pos"])


E.cap_bets = fake_cap_bets
E._positions_strict = fake_positions


def reset(bets=(), pos=(), balance=500.0):
    ACCT.update(bets=list(bets), pos=list(pos), bets_err=None, pos_err=None)
    E.ACCT_CACHE.update(at=NOW, value=(list(bets), balance, "test"))
    E._panel_table()
    for t in ("killer", "maker", "panel"):
        try:
            E.store_x(f"delete from {t}")
        except Exception:
            pass
    POSTS.clear()
    SENT.clear()
    E._CAP_LOGGED.pop("maker_overlap", None)


def combo(tickers, cost):
    return {"status": "pending", "cost": cost, "legs": [{"ticker": t, "event": t.rsplit("-", 1)[0]} for t in tickers]}


def pos(t, cost):
    return {"ticker": t, "position_fp": "3.00", "market_exposure_dollars": f"{cost:.2f}"}


def games():
    st = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + 6 * 3600))
    E.KICKOFF[G4] = st
    return {G4: [{"ticker": G4 + "-GGG", "event": G4, "pick": "Hawks", "p": 0.55, "fair": 0.555, "src": "Pinnacle",
                  "start": st, "edge": 0.0}]}


AT_LINE = dict(bets=[combo([G4 + "-GGG", G1 + "-AAA"], 4.0), combo([G4 + "-HHH", G2 + "-CCC"], 3.0)])


def run(logs=None):
    return E.maker_pass(games(), SHARP, log=lambda *a: (logs.append(" ".join(map(str, a))) if logs is not None else None))


def safe(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def t_at_line():
    reset(**AT_LINE)
    logs = []
    run(logs)
    ok("standing order on a game with 2 open bets: nothing posted, no row, no Kalshi write",
       not POSTS and not SENT and not E.store_rows("select * from maker"))
    ok("...with a plain reason in the log", any("already at the overlap line" in x for x in logs))
    ok("...and no dollar figure in the log line", not any("$" in x for x in logs if "standing order not posted" in x))
    run(logs)
    ok("...said once, not every pass", sum(1 for x in logs if "standing order not posted" in x) == 1)


def t_pct_line():
    reset()
    base = E._overlap_base()
    reset(pos=[pos(G4 + "-HHH", round(base * 0.08 + 0.5, 2))])
    run()
    ok("standing order on a game with 8%+ of the base at risk: nothing posted", not POSTS and not E.store_rows("select * from maker"))


def t_unreadable():
    for name, setup in (("combos unreadable", lambda: ACCT.update(bets_err=E.CapUnknown("no read"))),
                        ("positions unreadable", lambda: ACCT.update(pos_err=RuntimeError("429"))),
                        ("no balance", lambda: E.ACCT_CACHE.update(value=([], None, "test")))):
        reset()
        setup()
        run()
        ok(f"standing order, {name}: nothing posted (fails closed)", not POSTS and not E.store_rows("select * from maker"))


def t_unchanged():
    reset(bets=[combo([G4 + "-GGG", G1 + "-AAA"], 4.0)])
    did = run()
    rows = E.store_rows("select * from maker")
    ok("one open bet on the game (under the line): posted exactly as before",
       len(POSTS) == 1 and len(rows) == 1 and rows[0]["status"] == "posted" and did and did[0].startswith("posted Hawks"))
    reset()
    run()
    ok("clear game: posted as before", len(POSTS) == 1)
    reset(**AT_LINE)
    E.CFG["overlap_guard"] = False
    try:
        run()
        ok("switch off: a game at the line is posted as before", len(POSTS) == 1)
    finally:
        E.CFG["overlap_guard"] = True
    reset(**AT_LINE)
    E.CFG["maker_mode"] = "watch"
    try:
        run()
        ok("watch mode (paper only): unchanged, the paper order is still recorded and nothing is posted",
           not POSTS and len(E.store_rows("select * from maker where status='watching'")) == 1)
    finally:
        E.CFG["maker_mode"] = "on"


for n, f in (("at_line", t_at_line), ("pct_line", t_pct_line), ("unreadable", t_unreadable), ("unchanged", t_unchanged)):
    safe(n, f)
