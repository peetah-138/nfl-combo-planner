# CHECK: group=engine
# (#818) The account read fails closed everywhere money is decided. Since #767 `_fetch_account` answers a failed read
# with (None, None, note) instead of raising. This feeds exactly that failure tuple (a hub/Kalshi error, and a hub
# RuntimeError through the real `_fetch_account`) into every audited caller and checks each one refuses to buy, size or
# count a cap on it: no None balance is used, nothing is read as $0, nothing crashes, and no order is sent.
# Fakes only: no network, no orders, a temp history. No balance is printed.
import os, tempfile, time, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.MAIN_SAVED = os.path.join(E.HERE, "no_shared_settings.json")
E.SIZING_FILE = os.path.join(E.HERE, "sizing.json")
E.ORDER_LEDGER = os.path.join(E.HERE, "orders.json")
E.SELL_LOG = os.path.join(E.HERE, "sell.log")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

FAIL = (None, None, "Couldn't reach your Kalshi account just now (test).")
E.store_x("create table if not exists killer(ts real, kind text, legs text, picks text, mode text, status text, "
          "stake real, pays real, pct real, why text, outcome text)")
E.store_x("create table if not exists maker(ts real, ticker text, pick text, mode text, price real, n int, fair real, "
          "status text, order_id text, filled real, outcome text, updated real, kick real, why text)")
E.trading_paused = lambda: False
E.can_trade = lambda: True
E.hub_up = lambda: False
E.loading = lambda *a, **k: None
E.CFG.update(killer_mode="on", maker_mode="on", budget=1000, overlap_guard=True, overlap_n=2, overlap_pct=8,
             tp_auto=True)
E.AUTOSELL = True
SENT = []
E.kalshi_send = lambda method, path, body=None, params=None: (SENT.append((method, path)) or {})
READS = {"n": 0}


def failing(**kw):
    READS["n"] += 1
    return FAIL


def reset():
    E.ACCT_CACHE.update(at=0, value=None)          # no last good read to fall back on
    E.ACCT_HUB_STALE["v"] = False
    E.SIZING_TOLD.clear()
    SENT.clear()
    for t in ("killer", "maker"):
        E.store_x(f"delete from {t}")
    try:
        os.remove(E.SIZING_FILE)
    except OSError:
        pass


E._fetch_account = failing

# ---- 0. the read itself: the failure tuple comes back whole and is never cached as a good read
reset()
got = E.fetch_account(max_age=0, every_league=True)
ok("fetch_account hands back the failure tuple (no bets, no balance, a note)", got[0] is None and got[1] is None and got[2])
ok("a failed read is never cached", E.ACCT_CACHE["value"] is None)
ok("a failed league-filtered read is the same tuple", E.fetch_account()[0] is None)

# ---- 0b. a hub RuntimeError through the real _fetch_account is the same failure tuple, never a crash or "$0"
real = importlib.util.spec_from_file_location("E2", "wahome/engine.py"); E2 = importlib.util.module_from_spec(real)
real.loader.exec_module(E2)
E2.hub_up = lambda: False
kf = os.path.join(tempfile.mkdtemp(), "k.pem"); open(kf, "w").write("x")
E2.KEYFILE = kf
E2.CFG["kalshi_key_id"] = "fake-key-id"
def boom(_text):
    raise RuntimeError("hub said no")
E2.load_private_key = boom
r = E2._fetch_account(fresh=True)
ok("a RuntimeError from the read becomes (None, None, note)", r[0] is None and r[1] is None and r[2])

# ---- the table: every audited caller, fed the failure tuple. Each returns True when it failed closed.
LEGS = [{"ticker": "KXNBAGAME-26NOV23AAABBB-AAA", "event": "KXNBAGAME-26NOV23AAABBB", "pick": "AAA"}]


def raises_capunknown(fn):
    def run():
        try:
            fn()
        except E.CapUnknown:
            return True
        return False
    return run


def sizing_refuses():
    base, s = E.sizing_base()
    return base is None and s.get("guess") is True


def sizing_given_none_balance():
    base, s = E.sizing_base(balance=None, save=False)
    return base is None and s.get("guess") is True


def overlap_base_none():
    return E._overlap_base() is None


def killer_overlap_skips():
    return bool(E.killer_overlap(LEGS))


def killer_not_bought():
    bought = []
    E.KILLER.update(per_day=50, day_dollars=1000)
    E.killer_act("combo", LEGS, 5.0, 9.0, 1.2, lambda: (bought.append(1) or (True, "bought")), log=lambda *a: None)
    rows = E.store_rows("select status from killer")
    return not bought and not any(r["status"] in ("buying", "bought") for r in rows) and not SENT


def maker_posts_nothing():
    did = E.maker_pass({}, {}, log=lambda *a: None)
    return not did and not [s for s in SENT if s[0] != "GET"] and not E.store_rows("select 1 from maker where status != 'cancelled'")


def single_cap_refuses():
    why, spent, budget = E.single_cap_block("KXNBAGAME-26NOV23AAABBB-AAA", 5.0)
    return bool(why) and spent is None


def autosell_does_nothing():
    out = E.autosell_pass()
    return not out and not [s for s in SENT if s[0] != "GET"]


def fa_overlap_refuses():
    logged = []
    ok_acct = E._fa_account_ok(lambda *a: logged.append(a))
    real = {"status": "approved", "items": []}
    E.panel_extras = lambda r: {"items": [{"legs": LEGS}, {"legs": LEGS}]}
    cands = E._fa_candidates({}, real, time.time(), {"level": 0}, lambda *a: logged.append(a))
    return ok_acct is False and not (cands or []) and len(logged) == 2 and READS["n"] >= 2


def fa_real_overlap_when_readable():
    # the real overlap_games path (nothing faked): two open bets on one game put it over the 2-bet line
    hot = {"ticker": "KXNBAGAME-26NOV23CCCDDD-CCC", "event": "KXNBAGAME-26NOV23CCCDDD", "pick": "CCC"}
    bets = [{"status": "pending", "legs": [hot], "cost": 5.0} for _ in range(2)]
    E.ACCT_CACHE.update(at=time.time(), value=(bets, 100.0, "test"))
    E.SIZING_TOLD.clear()
    clear_extra, hot_extra = {"legs": LEGS}, {"legs": [hot]}
    return (E._fa_account_ok(lambda *a: None) is True and E._fa_overlap_ok(clear_extra) is True
            and E._fa_overlap_ok(hot_extra) is False)


def fa_overlap_strict_880():
    # (#880) every unreadable source skips the extra; readable = same answers as before; base None = skipped
    hot = {"ticker": "KXNBAGAME-26NOV23CCCDDD-CCC", "event": "KXNBAGAME-26NOV23CCCDDD", "pick": "CCC"}
    bets = [{"status": "pending", "legs": [hot], "cost": 5.0} for _ in range(2)]
    clear_extra, hot_extra = {"legs": LEGS}, {"legs": [hot]}

    def good():
        E.ACCT_CACHE.update(at=time.time(), value=(bets, 100.0, "test"))
        E.SINGLES.update(seen=True, read_at=time.time())                                # (#883) the singles were read from the account
    good()
    base_line = (E._fa_overlap_ok(clear_extra) is True and E._fa_overlap_ok(hot_extra) is False)
    real_panel, real_singles, real_settings = E.panel_get, E._overlap_singles, E.overlap_settings
    out = {}

    def boom(*a, **k):
        raise RuntimeError("unreadable (test)")

    def case(name, patch, undo):
        good()
        patch()
        lines = []
        try:
            ev = (E._fa_overlap_ok(clear_extra, log=lambda *a: lines.append(a)) is False
                  and E._fa_overlap_ok(hot_extra) is False)
            lenient = isinstance(E.overlap_games(), dict)          # the display path never raises
        finally:
            undo()
        out[name] = ev and lenient and len(lines) == 1

    case("settings", lambda: setattr(E, "overlap_settings", boom), lambda: setattr(E, "overlap_settings", real_settings))
    case("singles", lambda: setattr(E, "_overlap_singles", boom), lambda: setattr(E, "_overlap_singles", real_singles))
    case("panel", lambda: setattr(E, "panel_get", boom), lambda: setattr(E, "panel_get", real_panel))
    case("base", lambda: E.ACCT_CACHE.update(value=(bets, None, "test")), lambda: None)
    good()
    E.ACCT_CACHE.update(value=([], None, "test"))                  # base unknown, nothing at the line: still skipped
    out["base-empty"] = E._fa_overlap_ok(clear_extra) is False
    good()
    E._overlap_singles = boom                                      # the whole pass: one log line, no extra survives
    logged = []
    try:
        E.panel_extras = lambda r: {"items": [{"legs": LEGS}, {"legs": [hot]}]}
        cands = E._fa_candidates({}, {"status": "approved", "items": []}, time.time(), {"level": 0},
                                 lambda *a: logged.append(a))
    finally:
        E._overlap_singles = real_singles
    out["pass"] = not (cands or []) and len(logged) == 1
    # (#883) the panel full auto already holds is passed in: a database error cannot read as "no panel bets"
    good()
    E.panel_get = boom
    logged = []
    try:
        E.panel_extras = lambda r: {"items": [{"legs": LEGS}, {"legs": [hot]}]}
        cands = E._fa_candidates({}, {"status": "approved", "items": []}, time.time(), {"level": 0},
                                 lambda *a: logged.append(a))
    finally:
        E.panel_get = real_panel
    out["panel-held"] = [c["legs"] for c in cands or []] == [LEGS] and not logged
    # a panel bet already on that game counts, read from the held panel, still without panel_get
    good()
    E.panel_get = boom
    pan = [{"state": "scheduled", "stake": 5.0, "legs": [{"ticker": LEGS[0]["ticker"], "event": LEGS[0].get("event") or ""}]}] * 2
    try:
        over = E._fa_overlap_read(panel_items=pan)
    finally:
        E.panel_get = real_panel
    out["panel-counted"] = isinstance(over, dict) and E.overlap_key(LEGS[0].get("event") or "", LEGS[0]["ticker"]) in over
    # (#883) singles never loaded from the account: skipped with one plain line; loaded and empty: readable as before
    good()
    E.SINGLES.update(seen=False, at=0, items=[]); E.ACCT_POS.update(seen=False, at=0, items=[])
    lines = []
    out["singles-unloaded"] = (E._fa_overlap_read(lambda *a: lines.append(a)) is None and len(lines) == 1
                               and E._fa_overlap_ok(clear_extra) is False and isinstance(E.overlap_games(), dict)
                               and isinstance(E.game_exposure(), dict))
    good()
    out["singles-loaded-empty"] = E._fa_overlap_ok(clear_extra) is True and E._fa_overlap_ok(hot_extra) is False
    good()
    E.overlap_settings = lambda: (False, 2, 8)                     # switch off: nothing read, nothing skipped
    try:
        out["off"] = E._fa_overlap_ok(hot_extra) is True
    finally:
        E.overlap_settings = real_settings
    good()
    print("fa strict detail:", out)
    return base_line and all(out.values())


def display_never_raises():
    E.week_spend_shown(); E.edge_stats(None); E.this_week(__import__("datetime").date(2026, 11, 22))
    return True


def results_page_empty():
    page = E.results_page(None)
    return "reach your Kalshi account" in page and "<table" not in page


def mine_page_empty():
    E.MINE.setdefault("all_games", {}); E.MINE.setdefault("notes", [])
    page, snap = E.mine_page(live=True)
    return "reach your Kalshi account" in page and snap == {}


TABLE = [
    ("cap_bets (every cap's source)", raises_capunknown(E.cap_bets)),
    ("week_spend (combo cap, Buy/Accept/auto)", raises_capunknown(E.week_spend)),
    ("cap_combo_spend (Buy straight's cap)", raises_capunknown(lambda: E.cap_combo_spend("nba", E.week_of("KXNBAGAME-26NOV23AAABBB-AAA")))),
    ("single_cap_block (Buy straight / Live ideas)", single_cap_refuses),
    ("sizing_base (panel sizing and approval)", sizing_refuses),
    ("sizing_base with an unread balance passed in", sizing_given_none_balance),
    ("_overlap_base (killer overlap base)", overlap_base_none),
    ("killer_overlap (killer deals)", killer_overlap_skips),
    ("killer_act on (killer deals)", killer_not_bought),
    ("maker_pass on (standing orders)", maker_posts_nothing),
    ("autosell_pass (sells: does nothing, no crash)", autosell_does_nothing),
    ("_fa_account_ok / extras (full-auto: one read, every extra skipped)", fa_overlap_refuses),
    ("full-auto overlap reads fail closed on any unreadable source (#880)", fa_overlap_strict_880),
    ("display-only readers (spent line, edge report, week check)", display_never_raises),
    ("results_page shows the note, no crash", results_page_empty),
    ("mine_page shows the note, no crash", mine_page_empty),
]
for name, fn in TABLE:
    reset()
    try:
        good = bool(fn())
    except Exception as err:
        print("FAIL " + name + " raised " + type(err).__name__)
        continue
    ok(name + " fails closed on (None, None, note)", good)
reset()
ok("readable account, real overlap_games: a clear extra passes, an over-the-line extra is skipped", fa_real_overlap_when_readable())
ok("the table really went through the failing read", READS["n"] >= len(TABLE) - 3)
