# CHECK: group=engine
# Look-ahead (MONEY-GATE: it can only add extra single bets to an approved panel, inside every limit): from 4 PM Pacific until the 4 AM
# change, full auto also reads the NEXT panel day's games of a daily league and may add a few single bets on them as extras.
#  A  the kill switch `look_ahead_off`: default, tri-state, unreadable = off, registered everywhere the other kill switches are
#  B  the window (`look_ahead_window`) and the share (`look_ahead_budget`)
#  C  `week_games(ahead=True)` labels tomorrow's games apart; the plain call is unchanged and reads the same markets
#  D  the extra checks (`ahead_game_why`): two-sided book, tight spread, a line on both sides, a line no older than 3 hours
#  E  `ahead_singles`: only passing games, soonest first, capped per league, tagged with their own panel day
#  F  `panel_collect` and `build_panel`: apart from today's flow, no extra Kalshi read, own share, no game already held, kill switch
#  G  accounting (`_fa_in_day`, `fa_check`): a look-ahead bet counts tonight AND in its own day after the 4 AM change (more, never fewer)
#  H  buying: killed = never offered or bought; `panel_add` keeps its own share; a changed price is skipped, never swapped; no odds credits
#  I  source scans and mutants (each must be caught)
import os, re, json, time, tempfile, importlib.util, traceback, types
import datetime as _rdt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E._held_all = lambda: []
# Pin the clock to 5 PM Pacific on 23 Nov 2026 (inside the window) wherever the check runs; time still moves.
_real_time = time.time
_OFF = _rdt.datetime(2026, 11, 24, 1, 0, tzinfo=_rdt.timezone.utc).timestamp() - _real_time()
time.time = lambda: _real_time() + _OFF


class _FDT(_rdt.datetime):
    @classmethod
    def now(cls, tz=None):
        return _rdt.datetime.fromtimestamp(time.time(), tz)


class _FDate(_rdt.date):
    @classmethod
    def today(cls):
        d = _rdt.datetime.fromtimestamp(time.time(), E.PACIFIC)
        return cls(d.year, d.month, d.day)


E.dt = types.SimpleNamespace(**{k: getattr(_rdt, k) for k in dir(_rdt) if not k.startswith("__")}); E.dt.datetime = _FDT; E.dt.date = _FDate
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.CUTOFF_FILE = os.path.join(E.HERE, "cut.json"); E.REBUILD_FLAG = os.path.join(E.HERE, "flag"); E.HELD_FILE = os.path.join(E.HERE, "held.json")
E.SIZING_FILE = os.path.join(E.HERE, "s.json")
E.fetch_account = lambda **k: ([], 300.0, None)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
KEY = "look_ahead_off"


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    """The function with one change compiled into the engine; returns it and puts the real one back (None if `old` is not there once)."""
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def at(hour, day=24):
    """A Pacific clock time on the given November 2026 day, as a timestamp."""
    return _rdt.datetime(2026, 11, day, hour, 30, tzinfo=E.PACIFIC).timestamp()


DAYTAG = "26NOV24"                                         # tomorrow's calendar day as the pinned clock sees it


def side(ev, tk, pick, p=0.48, bid=0.46, fair=0.56, src="Draft Kings", line_at=None, kick=None):
    if kick:
        E.KICKOFF[ev] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(kick))
    return {"event": ev, "ticker": f"{ev}-{tk}", "abbr": tk, "pick": pick, "p": p, "bid": bid, "fair": fair, "src": src,
            "line_at": NOW - 600 if line_at is None else line_at, "exp": "", "tie": False}


def game(i=0, kick=None, **over):
    """A priced two-sided game kicking off about 27 hours from the pinned clock (tomorrow evening Pacific)."""
    ev = f"KXNBAGAME-{DAYTAG}AA{i}BB{i}"
    kick = kick or at(19, 24) + i * 600
    a = side(ev, f"AA{i}", f"Aa{i}", 0.48, 0.46, 0.56, kick=kick)
    b = side(ev, f"BB{i}", f"Bb{i}", 0.53, 0.51, 0.44, kick=kick)
    a.update(over)
    return ev, [a, b]


def games(n):
    return dict(game(i) for i in range(n))


# ---------------------------------------------------------------- A
def sec_a():
    ok("A1 the kill switch defaults to False (feature on)", E.CFG.get(KEY) is False and E.DEFAULTS.get(KEY) is False)
    for body, want in (({}, True), ({KEY: False}, True), ({KEY: "false"}, True), ({KEY: True}, False), ({KEY: "yes"}, False), ({KEY: None}, False), ({KEY: 2}, False)):
        settings(body)
        ok("A2 shared file %s reads %s" % (str(body), "on" if want else "off"), E.look_ahead_on() is want, E.look_ahead_on())
    for body in ("{not json", "[1]", "null", '"x"'):
        settings(body)
        ok("A3 unreadable settings %r: off" % body, E.look_ahead_on() is False)
    settings(None)
    real = E.kill_allows
    E.kill_allows = lambda k: (_ for _ in ()).throw(RuntimeError("boom"))
    ok("A4 a read that raises is off", E.look_ahead_on() is False)
    E.kill_allows = real
    wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    ok("A5 shared, watcher-synced (both lists), on the settings page and the phone screen",
       KEY in E.SHARED_KEYS and E.WATCHER_SYNCED.count(KEY) == 1 and wsrc.count('"%s"' % KEY) >= 2 and "tgl('%s'" % KEY in js and 'switch("%s"' % KEY in ENG)
    m = mutated("look_ahead_on", 'is True', 'is not False')
    settings("{not json")
    ok("A6 mutant (an unreadable file counts as on) is caught", m is not None and m() is True and E.look_ahead_on() is False)
    settings(None)


# ---------------------------------------------------------------- B
def sec_b():
    ok("B1 the window opens at 4 PM Pacific and closes at 4 AM", E.look_ahead_window(at(16)) and E.look_ahead_window(at(23)) and E.look_ahead_window(at(3))
       and not E.look_ahead_window(at(4)) and not E.look_ahead_window(at(12)) and not E.look_ahead_window(at(15)))
    ok("B2 the share is a fraction of the budget", E.look_ahead_budget(100) == round(100 * E.LOOK_AHEAD["share"], 2) and E.look_ahead_budget(0) == 0.0
       and E.look_ahead_budget(None) == 0.0 and E.look_ahead_budget(-5) == 0.0 and E.LOOK_AHEAD["share"] < 0.5)
    m = mutated("look_ahead_window", "t.hour >= LOOK_AHEAD[\"from_hour\"] or t.hour < LOOK_AHEAD[\"to_hour\"]", "t.hour >= 12 or t.hour < LOOK_AHEAD[\"to_hour\"]")
    ok("B3 mutant (the window opens at noon) is caught", m is not None and m(at(13)) and not E.look_ahead_window(at(13)))


# ---------------------------------------------------------------- C
def mk(ev, tk, pick, ask, bid, exp):
    return {"ticker": f"{ev}-{tk}", "event_ticker": ev, "yes_ask_dollars": str(ask), "yes_bid_dollars": str(bid), "yes_sub_title": pick,
            "expected_expiration_time": exp, "title": pick}


def sec_c():
    E.set_league("nba")
    E.CFG["next_day"] = False
    today, tomo = "26NOV23", "26NOV24"
    ms = []
    for tag, hh in ((today, "T03:00:00Z"), (tomo, "T03:00:00Z")):
        ev = f"KXNBAGAME-{tag}XXYY"
        exp = {"26NOV23": "2026-11-24", "26NOV24": "2026-11-25"}[tag] + hh
        ms += [mk(ev, "XX", "Xx", 0.5, 0.48, exp), mk(ev, "YY", "Yy", 0.52, 0.5, exp)]
    g0, d0, _ = E.week_games(ms)
    ok("C1 the plain call is unchanged: today's game only", list(d0.values()) == ["Today"] and len(g0) == 1)
    g1, d1, _ = E.week_games(ms, ahead=True)
    ok("C2 ahead=True adds tomorrow's game, labelled apart", sorted(d1.values()) == ["Ahead", "Today"] and len(g1) == 2 and list(d1.values())[0] == "Today")
    E.CFG["next_day"] = True
    g2, d2, _ = E.week_games(ms, ahead=True)
    ok("C3 with next-day on there is nothing to add (it already reads tomorrow)", list(d2.values()) == ["Tomorrow"])
    E.CFG["next_day"] = False
    ok("C4 ahead labels never appear in the plain call's day names", E.AHEAD_LABEL not in d0.values() and E.AHEAD_LABEL != "Today")
    n = [0]
    real = E.fetch_markets
    E.fetch_markets = lambda: n.__setitem__(0, n[0] + 1) or ms
    E.week_games(E.fetch_markets(), ahead=True)
    E.fetch_markets = real
    ok("C5 look-ahead reads the markets already read (one fetch)", n[0] == 1)
    ok("C6 fetch_series_raw has no date filter, so tomorrow's markets are inside the pages already read",
       "min_close_ts" not in func_src("fetch_series_raw") and "max_close_ts" not in func_src("fetch_series_raw"))


# ---------------------------------------------------------------- D
def sec_d():
    ev, sd = game(0)
    ok("D1 a priced, tight, recently read game passes", E.ahead_game_why(sd, NOW) is None)
    cases = {
        "thin": [dict(bid=None), dict(bid=0.0), dict(bid=0.01), dict(bid=0.40), dict(bid=0.48), dict(p=None)],
        "no_line": [dict(src=None), dict(fair=None)],
        "old_line": [dict(line_at=NOW - 4 * 3600), dict(line_at=0), dict(line_at=None)],
    }
    for why, overs in cases.items():
        for o in overs:
            ev, sd = game(0)
            if o.get("line_at", 1) is None:
                sd[0].pop("line_at")
            else:
                sd[0].update(o)
            ok("D2 %s -> %s" % (o, why), E.ahead_game_why(sd, NOW) == why, E.ahead_game_why(sd, NOW))
    ev, sd = game(0)
    ok("D3 one side only is one_sided", E.ahead_game_why(sd[:1], NOW) == "one_sided")
    ev, sd = game(0)
    sd[1]["line_at"] = NOW - 5 * 3600
    ok("D4 the OTHER side's old line counts too", E.ahead_game_why(sd, NOW) == "old_line")
    ev, sd = game(0)
    sd[0]["bid"], sd[0]["p"] = 0.40, 0.40 + E.LOOK_AHEAD["max_spread"] + 0.01
    ok("D5 a buy/sell gap over the limit is thin", E.ahead_game_why(sd, NOW) == "thin")
    sd[0]["p"] = 0.40 + E.LOOK_AHEAD["max_spread"]
    ok("D6 a gap exactly at the limit passes", E.ahead_game_why(sd, NOW) is None)
    ev, sd = game(0)
    sd.append(dict(sd[0], tie=True, bid=None, p=0.2, ticker="x-TIE"))
    ok("D7 a draw side is ignored by the two-sided check", E.ahead_game_why(sd, NOW) is None)
    ev, sd = game(0)
    m = mutated("ahead_game_why", 'now - float(at) > LOOK_AHEAD["line_age"]', 'False')
    sd[0]["line_at"] = NOW - 9 * 3600
    ok("D8 mutant (no line-age check) is caught", m is not None and m(sd, NOW) is None and E.ahead_game_why(sd, NOW) == "old_line")
    ev, sd = game(0)
    m = mutated("ahead_game_why", 'ask - bid > LOOK_AHEAD["max_spread"] + 1e-9', 'False')
    sd[0]["bid"] = 0.2
    ok("D9 mutant (no spread check) is caught", m is not None and m(sd, NOW) is None and E.ahead_game_why(sd, NOW) == "thin")
    ev, sd = game(0)
    m = mutated("ahead_game_why", "or bid is None or bid <", "or False and bid <")
    sd[0]["bid"] = None
    try:
        r = m(sd, NOW)
    except TypeError:
        r = "crash"
    ok("D10 mutant (a missing bid is fine) is caught", m is not None and r != "thin" and E.ahead_game_why(sd, NOW) == "thin", r)


# ---------------------------------------------------------------- E
def sec_e():
    G = games(3)
    e3, s3 = game(3); s3[0]["bid"] = None
    G[e3] = s3
    e4, s4 = game(4); s4[1]["line_at"] = NOW - 8 * 3600
    G[e4] = s4
    c, fun = E.ahead_singles("nba", G, NOW)
    evs = {x["legs"][0]["event"] for x in c}
    ok("E1 only games that pass the checks give bets", evs <= {e for e in G if e not in (e3, e4)} and fun["thin"] == 1 and fun["old_line"] == 1 and fun["games"] == 3, fun)
    ok("E2 every bet is tagged ahead with its own panel day (tomorrow)", c and all(x.get("ahead") is True and x.get("ahead_day") == "2026-11-24" and x["kind"] == "single" for x in c), [x.get("ahead_day") for x in c])
    ok("E3 they say whose game it is", c and all(x["why"].startswith("Tomorrow's game:") for x in c))
    E.LOOK_AHEAD["max_games"], keep = 2, E.LOOK_AHEAD["max_games"]
    c2, f2 = E.ahead_singles("nba", games(5), NOW)
    E.LOOK_AHEAD["max_games"] = keep
    ok("E4 at most max_games games per league, the soonest first", f2["games"] == 2 and f2["capped"] == 3 and {x["legs"][0]["event"] for x in c2} <= {k for k in list(games(5))[:2]}, f2)
    ok("E5 nothing in, nothing out, no raise", E.ahead_singles("nba", {}, NOW) == ([], {"games": 0, "singles": 0}))
    m = mutated("ahead_singles", "why = ahead_game_why(sd, now)", "why = None")
    e5, s5 = game(3); s5[0]["bid"] = None; G2 = {e5: s5}
    cm, fm = m("nba", G2, NOW) if m else (None, None)
    ok("E6 mutant (the checks are skipped) is caught", m is not None and E.ahead_singles("nba", G2, NOW)[0] == [] and fm["games"] == 1)


# ---------------------------------------------------------------- F
def collect_setup(G_all, days):
    E.load_book_state = lambda snap: {}
    E.attach_fair = lambda g, book: (len(g), {})
    E.line_candidates = lambda code, everything=False: []
    E.predict_quote = lambda c: None
    E.thin_legs = lambda legs: False
    E.calib_fair = lambda code, fair, ticker=None: fair
    E.record_closes = lambda g, code: None
    E.mkt_fair_shadow = lambda *a, **k: 0
    E.signal_shadow = lambda *a, **k: None
    E.broad_shadow = lambda *a, **k: None
    E.slate_shadow = lambda *a, **k: None
    E.slate_build = lambda *a, **k: None
    E.signal_events = lambda *a, **k: None
    E.fetch_calls = [0]
    E.fetch_scores = lambda *a, **k: {}
    E.live_side_fair = lambda *a, **k: None
    E.feed_game = lambda *a, **k: None
    E.fetch_markets = lambda: E.fetch_calls.__setitem__(0, E.fetch_calls[0] + 1) or []
    asked = []

    def wg(markets, loose=False, weeks=1, ahead=False):
        asked.append(ahead)
        keep = {e: sd for e, sd in G_all.items() if ahead or days[e] != E.AHEAD_LABEL}
        return {e: [dict(x) for x in sd] for e, sd in keep.items()}, {e: days[e] for e in keep}, None
    E.week_games = wg
    E.set_league("nba")
    E.LEAGUE_CODE = "nba"
    E.CFG["next_day"] = False
    return asked


def sec_f():
    t = {}
    ev = "KXNBAGAME-26NOV23TTUU"
    kick = NOW + 3 * 3600
    t[ev] = [side(ev, "TT", "Tt", 0.48, 0.46, 0.56, kick=kick), side(ev, "UU", "Uu", 0.53, 0.51, 0.44, kick=kick)]
    ahead = games(2)
    e2, s2 = game(2); s2[0]["bid"] = None
    ahead[e2] = s2
    days = {ev: "Today", **{e: E.AHEAD_LABEL for e in ahead}}
    allg = {**t, **ahead}
    asked = collect_setup(allg, days)
    settings(None)
    E.PANEL_POOL.clear()
    E.panel_collect(E.empty_snapshot(), "nba", log=lambda *a: None)
    pool = E.PANEL_POOL["nba"][1]
    a = [c for c in pool if c.get("ahead")]
    ok("F1 the window is open, so tomorrow was asked for, with ONE read of the markets", asked == [True] and E.fetch_calls[0] == 1, (asked, E.fetch_calls))
    ok("F2 look-ahead bets reach the pool only for games that pass the checks", a and {x["legs"][0]["event"] for x in a} <= set(ahead) - {e2}
       and all(x["kind"] == "single" for x in a), [(x["id"], x.get("ahead")) for x in pool])
    ok("F3 today's own bets carry no ahead tag, and today's game is still in the pool", any(not c.get("ahead") and ev in c["id"] + str([l["event"] for l in c["legs"]]) for c in pool))
    f = E.PANEL_FUNNEL["nba"]
    ok("F4 the funnel counts look-ahead's games and what it left out", f.get("ahead", {}).get("games") == 2 and f["ahead"].get("thin") == 1, f.get("ahead"))
    ok("F5 today's counts do not include tomorrow's games", f["games"] == 1, f["games"])
    # off: switch, window, next_day, nfl
    for label, setup in (("kill switch", lambda: settings({KEY: True})), ("outside the window", lambda: (settings(None), setattr(time, "time", lambda: _real_time() + _OFF + 12 * 3600)))):
        setup()
        asked.clear(); E.fetch_calls[0] = 0; E.PANEL_POOL.clear()
        E.panel_collect(E.empty_snapshot(), "nba", log=lambda *a: None)
        pool = E.PANEL_POOL["nba"][1]
        ok("F6 %s: today's plain call, no look-ahead bets, still one read" % label, asked == [False] and not any(c.get("ahead") for c in pool) and E.fetch_calls[0] == 1, (asked, E.fetch_calls))
        time.time = lambda: _real_time() + _OFF
    settings(None)
    E.CFG["next_day"] = True
    asked.clear(); E.PANEL_POOL.clear()
    E.panel_collect(E.empty_snapshot(), "nba", log=lambda *a: None)
    ok("F7 next-day on: no look-ahead", asked == [False])
    E.CFG["next_day"] = False
    E.set_league("nfl")
    asked.clear()
    E.panel_collect(E.empty_snapshot(), "nfl", log=lambda *a: None)
    ok("F8 football (a weekly slate) never asks for it", asked and not any(asked), asked)
    E.set_league("nba")
    # the paper copy is built from today's draft only
    pp = func_src("panel_pass")
    ok("F9 only the approved extras ask for look-ahead; the draft, views and paper copy never do", pp.count("want_ahead=True") == 1 and pp.index("want_ahead=True") < pp.index("p = build_panel()")
       and "want_ahead" not in "".join(l for l in pp.splitlines() if "build_panel(codes=[code])" in l or "p = build_panel()" in l))
    # build_panel
    asked = collect_setup(allg, days)
    E.PANEL_POOL.clear()
    E.panel_collect(E.empty_snapshot(), "nba", log=lambda *a: None)
    E.account_held = lambda: (set(), set())
    p0 = E.build_panel(codes=["nba"], budget=100.0)
    ok("F9b without want_ahead (drafts, views, the paper copy) nothing ahead is returned", "ahead" not in p0)
    p = E.build_panel(codes=["nba"], budget=100.0, want_ahead=True)
    ok("F10 build_panel keeps look-ahead apart: not in items, offered under 'ahead'", not any(c.get("ahead") for c in p["items"]) and p.get("ahead"), (len(p["items"]), p.get("ahead")))
    tot = sum(float(c["stake"]) for c in p.get("ahead", []))
    ok("F11 look-ahead stays inside its share of the budget and its item count", tot <= E.look_ahead_budget(100.0) + 0.01 and len(p["ahead"]) <= E.LOOK_AHEAD["max_items"], tot)
    held_ev = p["ahead"][0]["legs"][0]["event"]
    E.account_held = lambda: ({held_ev}, set())
    p2 = E.build_panel(codes=["nba"], budget=100.0, want_ahead=True)
    ok("F12 a game already held is not offered again", not any(held_ev in [l["event"] for l in c["legs"]] for c in p2.get("ahead", [])))
    E.account_held = lambda: (set(), set())
    settings({KEY: True})
    p3 = E.build_panel(codes=["nba"], budget=100.0, want_ahead=True)
    ok("F13 switch off: build_panel offers nothing ahead", not p3.get("ahead"))
    settings(None)
    tiny = E.build_panel(codes=["nba"], budget=3.0, want_ahead=True)
    ok("F14 a budget too small for its share offers nothing ahead", not tiny.get("ahead"))
    m = mutated("build_panel", "ahead_pool.append(c)", "today.append(c)")
    ok("F15 mutant (look-ahead mixed into today's bets) is caught", m is not None and any(c.get("ahead") for c in (m(codes=["nba"], budget=100.0, want_ahead=True)["items"])))


# ---------------------------------------------------------------- G
def fa_setup(rows):
    E._fa_rows = lambda now, days=None: rows
    E.TRADING_PAUSED = None
    st = E.fa_state()
    st.update(on=True, cap=100.0, bank=1000.0, day_loss=100.0, max_open=20, streak=5)
    return st


def bet(stake, **kw):
    c = {"id": "b%d" % int(stake * 100 + len(kw)), "kind": "single", "state": "bought", "stake": stake, "result": None}
    c.update(kw)
    return c


def sec_g():
    real_rows = E._fa_rows
    day = E._panel_day(NOW)
    tomorrow = E._panel_day(NOW + 86400)
    ok("G1 _fa_in_day: its own row, or a look-ahead bet's own day, nothing else", E._fa_in_day(day, {}, day) and not E._fa_in_day(tomorrow, {}, day)
       and E._fa_in_day(day, {"ahead": True, "ahead_day": tomorrow}, day) and E._fa_in_day(day, {"ahead": True, "ahead_day": tomorrow}, tomorrow)
       and not E._fa_in_day(day, {"ahead_day": tomorrow}, tomorrow) and not E._fa_in_day(day, {"ahead": True, "ahead_day": tomorrow}, "2020-01-01"))
    a = bet(20.0, ahead=True, ahead_day=tomorrow, state="scheduled")
    n = bet(10.0)
    st = fa_setup([(day, n), (day, a)])
    st["bets"] = {f"{day}|{n['id']}": 1, f"{day}|{a['id']}": 1}
    tonight = E.fa_check(st=st, now=NOW)
    ok("G2 tonight: a look-ahead bet counts in tonight's spend, open stake and open count", tonight["spent"] >= 30.0 and tonight["open_stake"] == 30.0 and tonight["open"] == 2, tonight["spent"])
    after = at(5, 24)                                               # 5:30 AM, after the 4 AM change: the new panel day is `tomorrow`
    st2 = fa_setup([(day, n), (day, a)])
    st2["bets"] = dict(st["bets"])
    new = E.fa_check(st=st2, now=after)
    ok("G3 after the change: it counts toward the NEW day's cap, open stake and open count", new["day"] == tomorrow and new["spent"] >= 20.0 and new["open_stake"] == 20.0 and new["open"] >= 1,
       (new["day"], new["spent"], new["open_stake"], new["open"]))
    ok("G4 a plain bet of yesterday's row no longer counts toward the new day's spend", new["spent"] < tonight["spent"])
    lost = bet(30.0, ahead=True, ahead_day=tomorrow, result="lost", pl=-30.0)
    st3 = fa_setup([(day, lost)])
    st3["bets"] = {f"{day}|{lost['id']}": 1}
    nl = E.fa_check(st=st3, now=after)
    ok("G5 a look-ahead loss counts in its own day's loss limit", nl["loss_today"] <= -30.0, nl["loss_today"])
    m = mutated("_fa_in_day", 'c.get("ahead_day") == day and bool(c.get("ahead"))', 'False')
    ok("G6 mutant (no own-day counting) is caught", m is not None and not m(day, {"ahead": True, "ahead_day": tomorrow}, tomorrow) and E._fa_in_day(day, {"ahead": True, "ahead_day": tomorrow}, tomorrow))
    ok("G7 every day comparison in fa_check goes through _fa_in_day", "d == day" not in func_src("fa_check") and "d != day" not in func_src("fa_check"))
    ok("G8 the share guard goes through it too", "_fa_in_day(d, c, day)" in ENG[ENG.index("class FaShareGuard"):ENG.index("class FaShareGuard") + 6000])
    E._fa_rows = real_rows


# ---------------------------------------------------------------- H
def sec_h():
    ev, sd = game(0)
    c = E._cand("single", "nba", [sd[0]], 0.56, 0.1, "Tomorrow's game: x", price=0.48, ahead=True, ahead_day="2026-11-24")
    ok("H1 an ahead bet is never swapped for another", E._replacement(c, {"items": []}) is None)
    E.PANEL_POOL.clear()
    plain = E._cand("single", "nba", [game(1)[1][0]], 0.56, 0.1, "x", price=0.48)
    E.PANEL_POOL["nba"] = (NOW, [c, plain])
    ok("H2 odds credits are never spent on look-ahead games", E.odds_interest((), NOW) == [("nba", plain.get("kick"))], E.odds_interest((), NOW))
    settings({KEY: True})
    ok("H3 killed: _fa_candidates drops an old look-ahead extra", "look_ahead_on()" in func_src("_fa_candidates"))
    settings(None)
    ok("H4 killed: a waiting look-ahead bet is skipped, not bought", "look-ahead was turned off" in func_src("panel_exec"))
    ok("H5 panel_add holds look-ahead to its own share and the switch", "look_ahead_budget" in func_src("panel_add") and "look_ahead_on()" in func_src("panel_add"))
    ok("H6 the full-auto pass clamps look-ahead to the share of the budget AND the cap",
       "look_ahead_budget(budget), look_ahead_budget(v[\"cap\"])" in func_src("_full_auto_pass") and "a_taken" in func_src("_full_auto_pass"))
    ok("H7 the 'new good bet' notice never lists look-ahead bets", "not c.get(\"ahead\")" in func_src("panel_pass"))


# ---------------------------------------------------------------- I
def sec_i():
    ok("I1 nothing in the new helpers buys, sells, sizes or edits a limit", not re.search(r"place_order|sell_|set_limit|panel_exec\(", "".join(func_src(n) for n in ("look_ahead_on", "look_ahead_window", "look_ahead_budget", "ahead_game_why", "ahead_singles", "_ahead_items", "_fa_in_day"))))
    ok("I2 look-ahead is read from one call site in the collector", ENG.count("ahead_singles(code, ahead_src)") == 1)
    ok("I3 only an approved panel's extras take ahead items (the draft path is not given them)",
       func_src("panel_pass").count('x.get("ahead")') == 1)


# ---------------------------------------------------------------- J
def sec_j():
    # the minimum bid on its own: spread tiny and fine, only the bid floor decides
    lo = LOOK_AHEAD_MIN = E.LOOK_AHEAD["min_bid"]
    ev = f"KXNBAGAME-{DAYTAG}MBMB"
    def pair(bid):
        a = side(ev, "MB1", "Mb1", bid + 0.01, bid, 0.56, line_at=NOW - 60, kick=at(19, 24))
        b = side(ev, "MB2", "Mb2", 0.53, 0.51, 0.44, line_at=NOW - 60, kick=at(19, 24))
        return [a, b]
    ok("J1 a bid under the floor is thin even with a tiny spread", E.ahead_game_why(pair(lo - 0.01), NOW) == "thin")
    ok("J2 a bid at the floor passes the book check", E.ahead_game_why(pair(lo), NOW) is None, E.ahead_game_why(pair(lo), NOW))
    m = mutated("ahead_game_why", 'bid < LOOK_AHEAD["min_bid"] or ', '')
    ok("J3 mutant (no bid floor) is caught", m is not None and m(pair(lo - 0.01), NOW) is None and E.ahead_game_why(pair(lo - 0.01), NOW) == "thin")
    # _replacement with a real, similar, qualifying pool: a plain bet is swapped, an ahead bet never is (and never swapped INTO)
    E.PANEL_POOL.clear()
    ev0, sd0 = game(0)
    ev1, sd1 = game(1)
    kick = _k = sd0[0]["kick"] if sd0[0].get("kick") else at(19, 24)
    old = E._cand("single", "nba", [sd0[0]], 0.56, 0.1, "x", price=0.48)
    old["kick"] = kick
    alt = E._cand("single", "nba", [sd1[0]], 0.56, 0.1, "y", price=0.48)
    alt["kick"] = kick + 600
    ahead_old = dict(old, ahead=True, ahead_day="2026-11-24")
    E.PANEL_POOL["nba"] = (time.time(), [alt])
    E._start_ok = lambda c, now, margin: True
    E._qualifies = lambda x: True
    E._busy_hit = lambda *a, **k: False
    got = E._replacement(old, {"items": []})
    ok("J4 setup: a plain bet is swapped for the similar pool bet", got is not None and got["id"] == alt["id"], got)
    ok("J5 an ahead bet is not swapped even though the pool has a similar bet", E._replacement(ahead_old, {"items": []}) is None)
    E.PANEL_POOL["nba"] = (time.time(), [dict(alt, ahead=True, ahead_day="2026-11-24")])
    ok("J6 a plain bet is never swapped INTO a look-ahead pool bet", E._replacement(old, {"items": []}) is None)
    m = mutated("_replacement", 'if c.get("ahead"):\n        return None\n    used, used_f', 'used, used_f')
    E.PANEL_POOL["nba"] = (time.time(), [alt])
    ok("J7 mutant (ahead bets may be swapped) is caught", m is not None and m(ahead_old, {"items": []}) is not None)
    m = mutated("_replacement", 'x.get("ahead") or not _qualifies(x)', 'not _qualifies(x)')
    E.PANEL_POOL["nba"] = (time.time(), [dict(alt, ahead=True, ahead_day="2026-11-24")])
    ok("J8 mutant (may swap into an ahead pool bet) is caught", m is not None and m(old, {"items": []}) is not None)


for name, fn in (("A", sec_a), ("B", sec_b), ("C", sec_c), ("D", sec_d), ("E", sec_e), ("F", sec_f), ("G", sec_g), ("H", sec_h), ("I", sec_i), ("J", sec_j)):
    section(name, fn)
