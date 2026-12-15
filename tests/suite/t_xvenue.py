# CHECK: group=engine
# Cross-venue price recorder (xv_* in the engine, xvenue_pass / xvenue_loop in the watcher, tools/xvenue_report.py). MEASURE ONLY.
#  A  exact row values for Polymarket and the cached sportsbook / sharp lines, in play and pre-game, window and bid rules
#  B  kill switch xvenue_rec_off: default ON, True/junk/unreadable = no rows; spacing; per-pass budget; prune bounds
#  C  the block touches no order, key, balance or other table; nothing outside reads the table; registered in all the places
#  D  settled results are marked from Kalshi's own results
#  E  the Polymarket reader: public GET only, polite client name, mid rule, thin books dropped; the watcher pass and loop
#  F  tools/xvenue_report.py: exact lead/lag, Brier, trade test, verdict lines, read-only, fee equals the engine's single_fee
#  G  mutants: each deliberately broken copy of a guarded function or report step is caught
import os, re, json, tempfile, sqlite3, importlib.util, traceback, subprocess, sys, threading, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ENG = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
WAT = open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
RPT = open(os.path.join(REPO, "tools", "xvenue_report.py")).read()
NOW = 1_800_000_000.0
EV = "KXNBAGAME-26NOV23LALBOS"
KICK = NOW + 2 * 3600
LAL, BOS = "Los Angeles Lakers", "Boston Celtics"
SNAP = {"parts": {LAL: {"sportsbook": 0.5512, "pinnacle": 0.5734}, BOS: {"sportsbook": 0.4488, "odds service": 0.4266}}}
POLY = [(BOS, LAL, 0.40, 0.42, 0.41)]          # Polymarket lists Boston first: Lakers = 1 - Boston


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def games(ev=EV, bid=(0.54, 0.44)):
    return {ev: [
        {"event": ev, "ticker": ev + "-LAL", "p": 0.56, "bid": bid[0], "pick": "Lakers", "book_name": LAL},
        {"event": ev, "ticker": ev + "-BOS", "p": 0.46, "bid": bid[1], "pick": "Celtics", "book_name": BOS}]}


def reset(off=None, kick=KICK):
    E.XVE["last"].clear(); E.XVE["tbl"] = None; E.XVE["last_req"] = 0.0
    E.store_x("drop table if exists xvenue")
    E.KICKOFF.clear(); E.KICKOFF[EV] = iso(kick)
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if off is not None:
        open(p, "w").write(off if isinstance(off, str) else json.dumps(off if isinstance(off, dict) else {"xvenue_rec_off": off}))
    E.MAIN_SAVED = p
    E.CFG["xvenue_rec_off"] = False


def rows():
    return [dict(r) for r in E.store_rows("select * from xvenue order by id")] if E.store_rows(
        "select name from sqlite_master where name='xvenue'") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def a_values():
    reset()
    plan = E.xv_plan(games(), SNAP, NOW)
    ok("A both sides planned", len(plan) == 2, plan)
    n = E.xv_write(plan, POLY, NOW)
    r = {(x["ticker"], x["venue"]): x for x in rows()}
    ok("A six rows: Polymarket, sportsbook and sharp for each side", n == 6 and len(r) == 6, n)
    p = r[(EV + "-LAL", "polymarket")]
    ok("A Lakers = 1 - Boston's price on Polymarket, Kalshi bid/ask/mid exact",
       (p["k_bid"], p["k_ask"], p["k_mid"], p["o_bid"], p["o_ask"], p["live"], p["mins"], p["result"], p["market"], p["team"]) ==
       (0.54, 0.56, 0.55, 0.58, 0.60, 0, 120.0, None, "winner", LAL) and abs(p["o_mid"] - 0.59) < 1e-9, p)
    b = r[(EV + "-BOS", "polymarket")]
    ok("A Boston is the listed side", (b["o_bid"], b["o_ask"], b["o_mid"]) == (0.40, 0.42, 0.41), b)
    ok("A cached sportsbook and sharp lines are stored per team", r[(EV + "-LAL", "sportsbook")]["o_mid"] == 0.5512 and
       r[(EV + "-LAL", "sharp")]["o_mid"] == 0.5734 and r[(EV + "-BOS", "sharp")]["o_mid"] == 0.4266 and r[(EV + "-BOS", "sportsbook")]["o_bid"] is None)
    reset()
    pl = E.xv_plan(games(), SNAP, KICK + 3600)
    ok("A in play: live=1, negative minutes, Polymarket only (no cached book price)", len(pl) == 2 and pl[0]["live"] == 1 and pl[0]["mins"] == -60.0 and pl[0]["books"] == {}, pl)
    ok("A in play rows hold Polymarket only", {x["venue"] for x in (E.xv_write(pl, POLY, KICK + 3600), rows())[1]} == {"polymarket"})
    reset(kick=NOW - 5 * 3600)
    ok("A a game that started over 4 h ago is not planned", E.xv_plan(games(), SNAP, NOW) == [])
    reset(kick=NOW + 9 * 3600)
    ok("A a kickoff beyond 6 h is not planned", E.xv_plan(games(), SNAP, NOW) == [])
    reset()
    ok("A no Kalshi bid -> no honest two-sided price, not planned", E.xv_plan(games(bid=(None, None)), SNAP, NOW) == [])
    ok("A a bid above the ask is not planned", E.xv_plan(games(bid=(0.60, 0.50)), SNAP, NOW) == [])
    g = games(); g[EV].append({"event": EV, "ticker": EV + "-TIE", "p": 0.05, "bid": 0.04, "pick": "Tie", "tie": True})
    ok("A a three-way game is skipped", E.xv_plan(g, SNAP, NOW) == [])
    E.KICKOFF["KXMLBGAME-26NOV23AAABBB"] = iso(KICK)
    ok("A a league outside the list is not planned", E.xv_plan({"KXMLBGAME-26NOV23AAABBB": games("KXMLBGAME-26NOV23AAABBB")["KXMLBGAME-26NOV23AAABBB"]}, SNAP, NOW) == [])
    reset()
    ok("A Polymarket without the game gives book rows only", E.xv_write(E.xv_plan(games(), SNAP, NOW), [("Other A", "Other B", .5, .52, .51)], NOW) == 4)
    reset()
    ok("A with no book price and no Polymarket game, nothing is written", E.xv_write(E.xv_plan(games(), {}, NOW), [], NOW) == 0 and rows() == [])
    ok("A the same teams in a different game do not match", E.xv_rows(E.xv_plan(games(), {}, NOW), [(BOS, "Miami Heat", .4, .42, .41)], NOW) == [])


def b_switch_budget():
    reset()
    E.DBG["level"] = 2
    try:
        ok("B paused by the history size guard: nothing is written", E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) == 0 and rows() == [])
        asked_p = []
        E.requests.get = lambda *a, **k: asked_p.append(1) or FakeResp([])
        ok("B paused by the history size guard: the Polymarket read makes no request", E.xv_poly_read("nba", NOW) == [] and asked_p == [])
    finally:
        E.DBG["level"] = 0
        E.requests.get = REAL_GET
    ok("B default is ON (CFG False, no file)", E.CFG["xvenue_rec_off"] is False and E.xv_on() is True)
    for body, want, nm in ((False, True, "false"), (True, False, "true"), ("{junk", False, "unreadable"), ('{"xvenue_rec_off": "no"}', False, "junk value"),
                           ({"xvenue_rec_off": 0}, True, "0 clean false")):
        reset(off=body)
        ok(f"B switch {nm} -> recording {want}", E.xv_on() is want, E.xv_on())
    reset(off=True)
    ok("B off: nothing is written", E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) == 0 and rows() == [])
    asked = []
    E.requests.get = lambda *a, **k: asked.append(1) or FakeResp([])
    try:
        ok("B off: the Polymarket read makes no request", E.xv_poly_read("nba", NOW) == [] and asked == [])
    finally:
        E.requests.get = REAL_GET
    reset()
    E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW)
    ok("B spacing: the same tickers are not planned again inside `every`", E.xv_plan(games(), SNAP, NOW + 60) == [])
    ok("B ...and are planned again after it", len(E.xv_plan(games(), SNAP, NOW + E.XVE["every"] + 1)) == 2)
    reset()
    big = {}
    for k in range(80):
        ev = f"KXNBAGAME-26NOV23AA{k:02d}BB{k:02d}"
        big.update(games(ev))
        E.KICKOFF[ev] = iso(NOW + 600 + k * 60)
    ok("B the per-pass plan cap holds", len(E.xv_plan(big, SNAP, NOW)) == E.XVE["pass_rows"] == 120, len(E.xv_plan(big, SNAP, NOW)))
    ok("B nearest kickoff first", E.xv_plan(big, SNAP, NOW)[0]["event"].endswith("AA00BB00"))
    reset()
    old = E.XVE["max_rows"]
    E.XVE["max_rows"] = 3
    try:
        for k in range(4):
            E.xv_write(E.xv_plan(games(), SNAP, NOW + k * 2000), POLY, NOW + k * 2000)
    finally:
        E.XVE["max_rows"] = old
    ok("B the row cap prunes the oldest", len(rows()) <= 4, len(rows()))
    reset()
    plan = E.xv_plan(games(), SNAP, NOW)
    E.xv_write(plan, POLY, NOW)
    E.xv_write(plan, POLY, NOW + 100 * 86400)
    ok("B rows older than keep_days are dropped", len(rows()) == 6 and all(x["ts"] == NOW + 100 * 86400 for x in rows()), len(rows()))
    reset()
    real = E.store_x
    E.store_x = lambda *a, **k: None
    try:
        ok("B a failing database writes nothing and never raises", E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) == 0)
    finally:
        E.store_x = real


def c_isolation():
    a = ENG.index("# ================================================================ Cross-venue price recorder (measure only")
    b = ENG.index("# ================================================================ Thin-league edge recorder")
    blk = ENG[a:b]
    outside = ENG.replace(blk, "")
    code = "\n".join(l for l in blk.split("\n") if not l.lstrip().startswith("#"))
    outside_code = re.sub(r"[^\n]*xvenue_rec_off[^\n]*", "", outside)
    n_spec = len(re.findall(r'\("xvenue", "ts", XVE\["keep_days"\], XVE\["max_rows"\], ""\)', outside_code))
    ok("C the only outside mention is the history size guard's one prune line (and the pause gate in the block)", n_spec == 1, n_spec)
    outside_code = re.sub(r'[^\n]*\("xvenue", "ts", XVE\["keep_days"\], XVE\["max_rows"\], ""\)[^\n]*', "", outside_code)
    ok("C the engine outside the block never mentions the table or its functions", not re.search(r"\bxvenue\b|\bxv_(on|plan|write|resolve|rows|poly_read|poly_games)\b|\bXVE\b|_xv_tables|_xv_same", outside_code))
    ok("C inside the block only the resolver's lookup and the prune's subquery read the table", len(re.findall(r"select[^\"']*from xvenue", code, re.I)) == 2)
    ok("C it never writes another table", not re.search(r"(insert|update|delete)[^\n\"']*(price_path|sig_|live_fairs|closes|bp_|panel|quotes|pm_shadow|thin_edge)", code, re.I))
    ok("C no dollar, balance, key, order or POST words in the block", not re.search(r"dollar|usd|balance|\$|wallet|api_key|secret|\.post\(|_signed|kalshi_send|accept_offer|place_order|buy_single", code, re.I))
    ok("C the only request is one public GET", len(re.findall(r"requests\.", code)) == 2 and code.count("requests.get(") == 1)
    sj = open(os.path.join(REPO, "watcher", "spa", "settings.js")).read()
    ok("C registered in CFG, SHARED_KEYS, WATCHER_SYNCED, both watcher lists, settings page, switch() row, settings.js",
       "xvenue_rec_off" in E.CFG and "xvenue_rec_off" in E.SHARED_KEYS and re.search(r"WATCHER_SYNCED\s*=\s*\([^)]*xvenue_rec_off", ENG, re.S) is not None
       and WAT.count('"xvenue_rec_off"') >= 2 and 'switch("xvenue_rec_off"' in ENG and "tgl('xvenue_rec_off'" in sj)
    loop = WAT[WAT.index("def xv_window_open"):WAT.index("def ns_shadow_loop")]
    wout = WAT.replace(loop, "")
    wout = re.sub(r"[^\n]*xvenue_loop[^\n]*", "", wout)
    wout = re.sub(r"[^\n]*xvenue_rec_off[^\n]*", "", wout)
    ok("C the watcher outside the loop never mentions the table or recorder", not re.search(r"xvenue|\bxv_(on|plan|write|resolve|poly_read|window_open)\b|\bXVE\b", wout))
    ok("C the loop has no order, key or POST calls", not re.search(r"requests\.post|\.post\(|kalshi_send|accept_offer|place_order|buy_single|_signed", loop))


def d_resolve():
    reset()
    E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW)
    seen = []
    real = E.fetch_results
    E.fetch_results = lambda tk: (seen.append(sorted(tk)) or {EV + "-LAL": "yes", EV + "-BOS": "no"})
    try:
        too_soon = E.xv_resolve(NOW + 600)
        n = E.xv_resolve(NOW + 8 * 3600)
    finally:
        E.fetch_results = real
    ok("D nothing is asked about a game that cannot be over", too_soon == 0 and len(seen) == 1, seen)
    r = {x["ticker"]: x["result"] for x in rows()}
    ok("D yes -> 1 and no -> 0 on every venue row", n == 2 and r[EV + "-LAL"] == 1 and r[EV + "-BOS"] == 0 and None not in {x["result"] for x in rows()}, r)
    reset(); E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW)
    E.fetch_results = lambda tk: {}
    try:
        E.xv_resolve(NOW + 4 * 86400)
    finally:
        E.fetch_results = real
    ok("D never settled after 3 days -> -1", {x["result"] for x in rows()} == {-1})
    reset(off=True); E.fetch_results = lambda tk: (_ for _ in ()).throw(AssertionError("asked"))
    try:
        ok("D off: the resolver asks nothing", E.xv_resolve(NOW + 8 * 3600) == 0)
    finally:
        E.fetch_results = real


class FakeResp:
    def __init__(self, data, ok_=True):
        self.data, self.ok = data, ok_

    def json(self):
        return self.data


def mkt(a=LAL, b=BOS, pa=0.55, bid=0.54, ask=0.56, liq=5000, typ="moneyline", closed=False):
    return {"outcomes": json.dumps([a, b]), "outcomePrices": json.dumps([str(pa), str(round(1 - pa, 4))]), "bestBid": bid, "bestAsk": ask,
            "liquidityNum": liq, "sportsMarketType": typ, "closed": closed}


def e_watcher():
    real = E.requests.get
    calls = []

    def fake(url, **k):
        calls.append((url, k))
        return FakeResp([{"markets": [mkt(), mkt(pa=0.5, liq=10), mkt(bid=0.40, ask=0.60, pa=0.52), mkt(typ="spread"), mkt(closed=True),
                                      {"outcomes": '["Yes","No"]', "outcomePrices": '["0.5","0.5"]', "liquidityNum": 9999}]}])
    E.requests.get = fake
    try:
        out = E.xv_poly_games("nba", 6, {"User-Agent": E.XVE["ua"]})
    finally:
        E.requests.get = real
    ok("E one public GET with the polite client name and no key", len(calls) == 1 and "gamma-api.polymarket.com" in calls[0][0] and calls[0][1]["headers"]["User-Agent"] == E.XVE["ua"]
       and "personal" not in E.XVE["ua"] and not any(w in json.dumps(calls[0][1]).lower() for w in ("key", "token", "auth")), calls)
    ok("E tight spread -> bid/ask middle; wide spread -> listed price; thin, closed, spread and yes/no markets dropped",
       out == [(LAL, BOS, 0.54, 0.56, 0.55), (LAL, BOS, 0.40, 0.60, 0.52)], out)
    E.requests.get = lambda *a, **k: (_ for _ in ()).throw(E.requests.RequestException("down"))
    try:
        ok("E a network failure gives [] and never raises", E.xv_poly_games("nba") == [])
    finally:
        E.requests.get = real
    reset()
    E.requests.get = fake
    try:
        first = E.xv_poly_read("nba", NOW)
        second = E.xv_poly_read("nba", NOW + 1)
    finally:
        E.requests.get = real
    ok("E the rate limit: a second read inside `gap` is empty", first and second == [])

    pas = WAT.split("def xvenue_pass")[1].split("def xvenue_loop")[0]
    ok("E every odds.get is cached=True with a blank key (no refresh, no credits)", pas.count('odds.get(code, "", cached=True)') == 2 and pas.count("odds.get(") == 2)
    ok("E the Kalshi read holds no lock", pas.index("with odds.lock") < pas.index("markets = [") < pas.rindex("with odds.lock"))
    ok("E the kill switch is checked before any lock", pas.index("xv_on()") < pas.index("with odds.lock"))
    loop = WAT.split("def xvenue_loop")[1].split("def ns_shadow_loop")[0]
    ok("E the Polymarket read and the write happen off the odds lock", "odds.lock" not in loop and "xv_poly_read" in loop)
    ok("E the loop swallows errors and backs off on HTTP errors", "except Exception as err" in loop and "pm_backoff_secs(err)" in loop)
    ok("E one thread start", WAT.count("target=xvenue_loop") == 1)
    ns = {"time": __import__("time")}
    exec(WAT[WAT.index("def xv_window_open"):WAT.index("def xvenue_loop")], ns)
    ok("E window: a game in 3 h and one started 1 h ago are open; 9 h away and 6 h ago are not",
       ns["xv_window_open"]({"kick": {"a": iso(NOW + 3 * 3600)}}, NOW, 6 * 3600, 4 * 3600) and ns["xv_window_open"]({"kick": {"a": iso(NOW - 3600)}}, NOW, 6 * 3600, 4 * 3600)
       and not ns["xv_window_open"]({"kick": {"a": iso(NOW + 9 * 3600)}}, NOW, 6 * 3600, 4 * 3600) and not ns["xv_window_open"]({"kick": {"a": iso(NOW - 6 * 3600)}}, NOW, 6 * 3600, 4 * 3600)
       and not ns["xv_window_open"](None, NOW, 1, 1) and not ns["xv_window_open"]({"kick": {"a": "junk"}}, NOW, 1e9, 1e9))
    held = []

    class Odds:
        lock = threading.RLock()

        def __init__(self, kick):
            self.calls, self.kick = [], kick

        def get(self, code, key, cached=False):
            self.calls.append((code, key, cached)); return {"kick": {"t": iso(self.kick)}}

    class H:
        XVE = E.XVE; LEAGUES = E.LEAGUES; POLY_TAGS = E.POLY_TAGS
        xv_on = staticmethod(lambda: True); xv_write = xv_poly_read = staticmethod(lambda *a: [])
        xv_plan = staticmethod(lambda games, snap, now: ["plan"])
        week_games = staticmethod(lambda m, loose=False: (held.append(("loose", loose)) or ({}, None, None)))
        attach_fair = staticmethod(lambda g, b: None); load_book_state = staticmethod(lambda s: {})
        fetch_series_raw = staticmethod(lambda *a, **k: (held.append(("lock_held", Odds.lock._is_owned())) or []))

    o = Odds(NOW + 9 * 3600)
    ok("E no game in the window -> [] and no Kalshi read", ns["xvenue_pass"](o, H, "nba", NOW) == [] and o.calls == [("nba", "", True)] and held == [], o.calls)
    o = Odds(NOW + 3600)
    ok("E a game in the window -> the plan, read with NO lock held and loose prices", ns["xvenue_pass"](o, H, "nba", NOW) == ["plan"] and ("lock_held", False) in held and ("loose", True) in held, held)

    class Off(H):
        xv_on = staticmethod(lambda: False)
    o = Odds(NOW + 3600)
    ok("E killed -> no lock, no read", ns["xvenue_pass"](o, Off, "nba", NOW) == [] and o.calls == [])
    o = Odds(NOW + 3600)
    ok("E a league outside the list -> []", ns["xvenue_pass"](o, H, "mlb", NOW) == [] and o.calls == [])
    o = Odds(NOW + 3600)
    ok("E an old engine without the recorder -> []", ns["xvenue_pass"](o, type("Old", (), {}), "nba", NOW) == [] and o.calls == [])


def mk(ts, tk, ev, venue="polymarket", k=(0.44, 0.46), om=0.6, live=0, mins=60, res=None):
    """A report row in the module's column order (ts, league, event, ticker, venue, k_bid, k_ask, k_mid, o_mid, live, mins, result)."""
    return (ts, "nba", ev, tk, venue, k[0], k[1], round((k[0] + k[1]) / 2, 4), om, live, mins, res)


def many(n, om=0.6, res=1, venue="polymarket", k=(0.44, 0.46)):
    return [mk(1000 * i, f"G{i}-A", f"G{i}", venue, k, om, 0, 60, res) for i in range(n)]


def load_report(old=None, new=None):
    src = RPT if old is None else RPT.replace(old, new)
    if old is not None and RPT.count(old) != 1:
        return None
    ns = {"__name__": "xr"}
    exec(compile(src, "xvenue_report.py", "exec"), ns)
    return ns


def f_report():
    R = load_report()
    ok("F tool fee equals the engine's single_fee over a grid", all(abs(R["fee"](p / 100) - E.single_fee(p / 100)) < 1e-12 for p in range(1, 100)))
    ok("F fee at 50c is 1.75c", abs(R["fee"](0.5) - 0.0175) < 1e-12)
    # lead/lag: Kalshi closes half of a constant 0.6 gap each step, so the next move is exactly half the gap
    ser, k = [], 0.5
    for i in range(4):
        ser.append(mk(100 * i, "T-A", "T", "polymarket", (k - 0.01, k + 0.01), 0.6)); k += 0.5 * (0.6 - k)
    ll = R["lead_lag"](ser, 900)
    ok("F lead/lag: 3 pairs, perfect lead correlation, every move follows the gap", ll["pairs"] == 3 and abs(ll["other_leads"] - 1) < 1e-9 and ll["hit_other"] == 1.0 and ll["n_other"] == 3, ll)
    ok("F lead/lag: the other venue never moved, so Kalshi does not lead it", ll["kalshi_leads"] is None and ll["n_kalshi"] == 0, ll)
    ok("F samples further apart than max-gap are not paired", R["lead_lag"](ser, 50)["pairs"] == 0)
    contra = [mk(0, "C-A", "C", om=0.6), mk(100, "C-A", "C", om=0.6, k=(0.34, 0.36))]
    ok("F a move AGAINST the gap is a miss", R["lead_lag"](contra, 900)["hit_other"] == 0.0)
    b = R["brier"](many(10))
    ok("F Brier: Kalshi mid 0.45 vs other 0.6, result 1 -> exact scores, diff and range", abs(b["kalshi"] - 0.3025) < 1e-9 and abs(b["other"] - 0.16) < 1e-9 and abs(b["diff"] + 0.1425) < 1e-9
       and b["games"] == 10 and abs(b["lo"] + 0.1425) < 1e-9 and abs(b["hi"] + 0.1425) < 1e-9, b)
    ok("F unsettled rows give no Brier", R["brier"](many(10, res=None)) is None)
    cal = R["calibration"](many(4))
    ok("F calibration buckets", cal[2]["k_n"] == 4 and abs(cal[2]["k_pred"] - 0.45) < 1e-9 and cal[2]["k_real"] == 1.0 and cal[3]["o_n"] == 4, cal)
    ok("F trade: YES at the ask when the gap beats fee + slip + threshold", abs(R["trade"](many(1)[0], 0.02, 0.01) - (1 - 0.46 - 0.07 * 0.46 * 0.54)) < 1e-12)
    ok("F trade: no signal inside the cost", R["trade"](many(1, om=0.47)[0], 0.02, 0.01) is None)
    no = mk(0, "N-A", "N", k=(0.54, 0.56), om=0.40, res=0)
    ok("F trade: NO at 1 - bid when the other venue is far below the bid", abs(R["trade"](no, 0.02, 0.01) - (1 - 0.46 - 0.07 * 0.46 * 0.54)) < 1e-12)
    oos = R["oos_trade_test"](many(20), 0.01)
    exp = 1 - 0.46 - 0.07 * 0.46 * 0.54
    ok("F out of sample: threshold chosen on the oldest 14, applied to the newest 6", oos["thr"] == 0.02 and oos["train_games"] == 14 and oos["test_games"] == 6 and oos["n"] == 6
       and abs(oos["mean"] - exp) < 1e-12 and abs(oos["lo"] - exp) < 1e-12, oos)
    ok("F under 10 settled games there is no trade test", R["oos_trade_test"](many(9), 0.01) is None)
    # look-ahead guard: the old games lose money at every threshold, the new ones win; the test must NOT pick thresholds on the new ones
    mixed = many(14, om=0.6, res=0) + [mk(100000 + 1000 * i, f"W{i}-A", f"W{i}", om=0.6, res=1) for i in range(6)]
    mo = R["oos_trade_test"](mixed, 0.01)
    ok("F the train games decide whether any threshold qualifies; losing train -> still the best of the losers, applied unchanged", mo["train_mean"] < 0 and mo["mean"] > 0, mo)
    st = {"polymarket": {"games": 100, "brier": {"hi": -0.01}, "oos": {"lo": 0.01, "n": 40}}}
    ok("F verdict CANDIDATE needs enough OOS games, a positive range and a negative Brier range", R["verdict"](st).startswith("CANDIDATE"))
    for label, s2 in (("OOS range not above zero", {"games": 100, "brier": {"hi": -0.01}, "oos": {"lo": -0.01, "n": 40}}),
                      ("too few OOS games", {"games": 100, "brier": {"hi": -0.01}, "oos": {"lo": 0.01, "n": 10}}),
                      ("Brier not clearly better", {"games": 100, "brier": {"hi": 0.01}, "oos": {"lo": 0.01, "n": 40}})):
        ok(f"F verdict NO_EDGE when {label}", R["verdict"]({"polymarket": s2}).startswith("NO_EDGE"))
    ok("F verdict COLLECTING under the minimum, and it says Kalshi's mid beats our models", R["verdict"]({"polymarket": {"games": 5, "brier": None, "oos": None}}).startswith("COLLECTING")
       and "beats our models" in R["verdict"]({}))
    a = R["analyse"](many(120) + many(5, venue="sportsbook"), 0.01, 900, 60)
    ok("F analyse end to end: Polymarket CANDIDATE on a planted edge, sportsbook still short", a["venues"]["polymarket"]["settled_games"] == 120 and a["verdict"].startswith("CANDIDATE") and a["venues"]["sportsbook"]["oos"] is None, a["verdict"])
    ok("F analyse: no edge when the other price equals Kalshi's mid", R["analyse"](many(120, om=0.45), 0.01, 900, 60)["verdict"].startswith("NO_EDGE"))
    txt = R["render"](a)
    ok("F render shows the sections and the verdict", "lead/lag pre" in txt and "Brier on" in txt and "after-fee trade test" in txt and "VERDICT: CANDIDATE" in txt and "sharp: 0 rows" in txt)
    ok("F empty log renders and says COLLECTING", "VERDICT: COLLECTING" in R["render"](R["analyse"]([])))
    # end to end read-only against a real file
    reset(); E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW)
    out = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "xvenue_report.py"), "--db", DBP], capture_output=True, text=True)
    ok("F the CLI runs on the real table", out.returncode == 0 and "== polymarket: 2 rows" in out.stdout and "VERDICT: COLLECTING" in out.stdout, out.stdout + out.stderr)
    con = sqlite3.connect("file:" + DBP + "?mode=ro", uri=True)
    n = con.execute("select count(*) from xvenue").fetchone()[0]; con.close()
    ok("F the CLI changed nothing", n == 6)
    ok("F the tool opens read-only, has no network and no dollar words", "mode=ro" in RPT and not re.search(r"requests|urllib|socket|insert |update |delete |\$|import nfl|from nfl", RPT, re.I))
    bad = subprocess.run([sys.executable, "-I", os.path.join(REPO, "tools", "xvenue_report.py"), "--db", os.path.join(tempfile.mkdtemp(), "none.db")], capture_output=True, text=True)
    ok("F a missing database is a clean error, not a crash", bad.returncode == 1 and "cannot read" in bad.stdout, bad.stdout + bad.stderr)


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def g_mutants():
    def caught(label, name, old, new, check):
        m = mutated(name, old, new)
        if m is None:
            ok(f"G mutant {label}: anchor text exists exactly once", False)
            return
        real = getattr(E, name)
        setattr(E, name, m)
        try:
            reset()
            res = check()
        except Exception:
            res = True
        finally:
            setattr(E, name, real)
            reset()
        ok(f"G mutant {label} is caught", bool(res))

    # each check returns True when the MUTANT behaves wrongly (i.e. the guard noticed)
    caught("kill switch ignored", "xv_on", 'return kill_allows("xvenue_rec_off") is True', "return True",
           lambda: (reset(off=True), E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) > 0)[1])
    caught("junk switch value reads as on", "xv_on", 'kill_allows("xvenue_rec_off") is True', 'kill_allows("xvenue_rec_off") is not None',
           lambda: (reset(off='{"xvenue_rec_off": "no"}'), E.xv_on())[1])
    caught("in-play window dropped", "xv_plan", 'or now - kt > XVE["post"]', "", lambda: (reset(kick=NOW - 5 * 3600), len(E.xv_plan(games(), SNAP, NOW)) > 0)[1])
    caught("pre-game window dropped", "xv_plan", 'if kt - now > XVE["pre"]', "if False", lambda: (reset(kick=NOW + 9 * 3600), len(E.xv_plan(games(), SNAP, NOW)) > 0)[1])
    caught("a bid above the ask accepted", "xv_plan", "isinstance(bid, (int, float)) and 0 < bid <= s[\"p\"] < 1", "isinstance(bid, (int, float)) and 0 < bid < 1", lambda: len(E.xv_plan(games(bid=(0.60, 0.50)), SNAP, NOW)) > 0)
    caught("spacing ignored", "xv_plan", 'if now - XVE["last"].get(s["ticker"], 0) < XVE["every"]:', "if False:",
           lambda: (E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW), len(E.xv_plan(games(), SNAP, NOW + 5)) > 0)[1])
    caught("in-play rows carry cached book prices", "xv_plan", "pp = (parts.get(name) or {}) if pre else {}", "pp = parts.get(name) or {}",
           lambda: bool(E.xv_plan(games(), SNAP, KICK + 3600)[0]["books"]))
    caught("live flag inverted", "xv_plan", '"live": 0 if pre else 1', '"live": 1 if pre else 0', lambda: E.xv_plan(games(), SNAP, NOW)[0]["live"] == 1)
    caught("three-way games accepted", "xv_plan", 'if len(sides) != 2 or any(x.get("tie") for x in sides):', "if len(sides) < 2:",
           lambda: len(E.xv_plan({EV: games()[EV] + [{"event": EV, "ticker": EV + "-T", "p": .05, "bid": .04, "pick": "Tie", "tie": True}]}, SNAP, NOW)) > 0)
    caught("Polymarket second team not flipped", "xv_rows", "round(om, 4)", "round(mid, 4)", lambda: any(abs(x[12] - 0.59) > 1e-9 for x in E.xv_rows(E.xv_plan(games(), {}, NOW), POLY, NOW) if x[3].endswith("LAL")))
    caught("flipped bid and ask not swapped", "xv_rows", "ob, oa, om = (1 - ask if ask else None), (1 - bid if bid else None), 1 - mid", "ob, oa, om = (1 - bid if bid else None), (1 - ask if ask else None), 1 - mid",
           lambda: [x[10] for x in E.xv_rows(E.xv_plan(games(), {}, NOW), POLY, NOW) if x[3].endswith("LAL")][0] != 0.58)
    caught("opponent not checked", "xv_rows", 'and (not r.get("opp") or _xv_same(nb, r["opp"]))', "", lambda: len(E.xv_rows(E.xv_plan(games(), {}, NOW), [(LAL, "Miami Heat", .5, .52, .51)], NOW)) > 0)
    caught("prune by age removed", "xv_write", 'db.execute("delete from xvenue where ts < ?", (now - XVE["keep_days"] * 86400,))', "pass",
           lambda: (lambda pl: (E.xv_write(pl, POLY, NOW), E.xv_write(pl, POLY, NOW + 100 * 86400), len(rows()) > 6)[2])(E.xv_plan(games(), SNAP, NOW)))
    caught("write ignores the switch", "xv_write", "or not xv_on()", "", lambda: (reset(off=True), E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) > 0)[1])
    caught("resolver marks yes as 0", "xv_resolve", "(1 if out == \"yes\" else 0, t)", "(0 if out == \"yes\" else 1, t)", lambda: (
        E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW), setattr(E, "fetch_results", lambda tk: {EV + "-LAL": "yes"}), E.xv_resolve(NOW + 8 * 3600),
        {x["ticker"]: x["result"] for x in rows()}[EV + "-LAL"] != 1)[3])
    caught("write ignores the history size guard's pause", "xv_write", "or not dbg_record_ok()", "",
           lambda: (E.DBG.update(level=2), E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW) > 0, E.DBG.update(level=0))[1])
    caught("Polymarket read ignores the history size guard's pause", "xv_poly_read", "or not dbg_record_ok()", "",
           _paused_read_asks)
    caught("resolver ignores the switch", "xv_resolve", "if not xv_on() or", "if", _off_resolve_asks)
    caught("thin books accepted", "xv_poly_games", 'liq < XVE["min_liq"]', "False", lambda: _poly_len(mkt(liq=10)) > 0)
    caught("wide spread trusted as mid", "xv_poly_games", 'ask - bid <= XVE["max_spread"]', "True", lambda: abs(_poly_first(mkt(bid=0.40, ask=0.60, pa=0.52))[4] - 0.52) > 1e-9)
    caught("closed markets accepted", "xv_poly_games", 'or m.get("closed")', "", lambda: _poly_len(mkt(closed=True)) > 0)
    caught("non-moneyline markets accepted", "xv_poly_games", 'not in (None, "moneyline") or', "not in (None, 'moneyline', 'spread') or", lambda: _poly_len(mkt(typ="spread")) > 0)

    # report mutants: each broken copy of the report must give a different answer on a fixed probe
    def rcaught(label, old, new, probe):
        M = load_report(old, new)
        if M is None:
            ok(f"G report mutant {label}: anchor text exists exactly once", False)
            return
        try:
            res = probe(M)
        except Exception:
            res = True
        ok(f"G report mutant {label} is caught", bool(res))
    ex = 1 - 0.46 - 0.07 * 0.46 * 0.54
    rcaught("no fee on a YES trade", "res - ask - fee(ask)", "res - ask", lambda M: abs(M["trade"](many(1)[0], 0.02, 0.01) - ex) > 1e-9)
    rcaught("no slippage cost", "fee(ask) + slip + thr", "fee(ask) + thr", lambda M: M["trade"](many(1, om=0.57)[0], 0.02, 0.01) is not None)
    rcaught("fee rate changed", "FEE_RATE = 0.07", "FEE_RATE = 0.05", lambda M: abs(M["fee"](0.5) - 0.0175) > 1e-9)
    rcaught("threshold picked on the newest games (look-ahead)", "train = [r for r in rs if r[2] in old]", "train = [r for r in rs if r[2] in new]",
            lambda M: M["oos_trade_test"](mixed_probe(), 0.01)["train_mean"] != R_ref["oos_trade_test"](mixed_probe(), 0.01)["train_mean"])
    rcaught("split reversed (test on the oldest)", "old, new = set(order[:cut]), set(order[cut:])", "new, old = set(order[:cut]), set(order[cut:])",
            lambda M: M["oos_trade_test"](many(20), 0.01)["test_games"] != 6)
    rcaught("games not resampled together (rows)", "games.setdefault(r[2], []).append", "games.setdefault(r[3], []).append",
            lambda M: M["brier"](many(10) + [mk(5000, "G0-B", "G0", om=0.6, res=1)])["games"] != 10)
    rcaught("Brier sign flipped", "bo - bk", "bk - bo", lambda M: M["brier"](many(10))["diff"] > 0)
    rcaught("verdict ignores the Brier range", 'b["hi"] < 0 and', "True and", lambda M: M["verdict"]({"p": {"games": 100, "brier": {"hi": 0.01}, "oos": {"lo": 0.01, "n": 40}}}).startswith("CANDIDATE"))
    rcaught("verdict ignores the OOS range", 'o["lo"] > 0 and', "True and", lambda M: M["verdict"]({"p": {"games": 100, "brier": {"hi": -0.01}, "oos": {"lo": -0.01, "n": 40}}}).startswith("CANDIDATE"))
    rcaught("verdict accepts few OOS games", 'o["n"] >= 30', "True", lambda M: M["verdict"]({"p": {"games": 100, "brier": {"hi": -0.01}, "oos": {"lo": 0.01, "n": 3}}}).startswith("CANDIDATE"))
    rcaught("hit rate counts a wrong-way move as a hit", "sign(g) == sign(d)", "sign(g) != sign(d)", lambda M: M["lead_lag"](ser_probe(), 900)["hit_other"] != 1.0)
    rcaught("max-gap ignored", "if not 0 < b[0] - a[0] <= max_gap:", "if not 0 < b[0] - a[0]:", lambda M: M["lead_lag"](ser_probe(), 50)["pairs"] != 0)


def _poly_with(m):
    real = E.requests.get
    E.requests.get = lambda *a, **k: FakeResp([{"markets": [m]}])
    try:
        return E.xv_poly_games("nba")
    finally:
        E.requests.get = real


def _poly_len(m):
    return len(_poly_with(m))


def _poly_first(m):
    return _poly_with(m)[0]


def _paused_read_asks():
    """True when a Polymarket read still reaches out while the history size guard has paused the recorders."""
    asked = []
    E.DBG["level"] = 2
    E.requests.get = lambda *a, **k: asked.append(1) or FakeResp([])
    try:
        E.xv_poly_read("nba", NOW)
    finally:
        E.DBG["level"] = 0
        E.requests.get = REAL_GET
    return bool(asked)


def _off_resolve_asks():
    """True when a resolver run with the kill switch ON-state off still asks Kalshi for results."""
    asked = []
    reset()
    E.xv_write(E.xv_plan(games(), SNAP, NOW), POLY, NOW)
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    open(p, "w").write(json.dumps({"xvenue_rec_off": True}))
    E.MAIN_SAVED = p
    E.fetch_results = lambda tk: asked.append(tk) or {}
    try:
        E.xv_resolve(NOW + 8 * 3600)
    finally:
        E.fetch_results = REAL_FR
    return bool(asked)


def mixed_probe():
    return many(14, om=0.6, res=0) + [mk(100000 + 1000 * i, f"W{i}-A", f"W{i}", om=0.6, res=1) for i in range(6)]


def ser_probe():
    ser, k = [], 0.5
    for i in range(4):
        ser.append(mk(100 * i, "T-A", "T", "polymarket", (k - 0.01, k + 0.01), 0.6)); k += 0.5 * (0.6 - k)
    return ser


R_ref = load_report()
REAL_FR = E.fetch_results
REAL_GET = E.requests.get
for n, f in (("a", a_values), ("b", b_switch_budget), ("c", c_isolation), ("d", d_resolve), ("e", e_watcher), ("f", f_report), ("g", g_mutants)):
    section(n, f)
    E.fetch_results = REAL_FR
    E.requests.get = REAL_GET
