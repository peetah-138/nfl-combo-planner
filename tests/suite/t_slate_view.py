# CHECK: group=engine
# slate_view (#179): the display-only "This week's slate" answer. Reads the plan rows, the allocator flags and held positions in memory;
# never fetches, writes, buys or sells.
#  A  every state: holding, under way, waiting, sold, won, lost, skipped (plain reason), and the full-slate combo
#  B  the status words table, kickoff order, one plain summary sentence, doing-now wording from the held card
#  C  week boundaries (fs_week_key is the oracle): Monday night is still this week, next week's rows never show
#  D  no dollar sign anywhere, no jargon, whole-percent chances only
#  E  bad input never raises; a corrupt buffer gives an honest empty view
#  G  college football (ncaaf): its own Thursday-Saturday week, Tuesday roll, no full-slate combo, no leakage from the NFL rows
#  F  display only: nothing but the endpoint reads slate_view, and calling it changes no state
import os, re, json, copy, tempfile, importlib.util, traceback, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


M = load("wahome/engine.py", "E")
utc = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()
NOW = utc(2026, 12, 2, 20, 0)                       # Wednesday noon Pacific
THU, SUN, MON = utc(2026, 12, 4, 1, 15), utc(2026, 12, 6, 18, 0), utc(2026, 12, 8, 1, 15)
EV = lambda i: f"KXNFLGAME-26DEC06G{i:02d}XX"
TK = lambda i, s="H": f"{EV(i)}-{s}{i}"


def reset():
    for d in (M.SLATE_PLAN["buf"], M.SLATE_PLAN["labels"], M.SALLOC["buf"], M.MINE.setdefault("hold", {})):
        d.clear()
    M.SINGLES["items"] = []
    M.PANEL_POOL.pop("nfl", None)
    for i in range(6):
        M.KICKOFF[EV(i)] = dt.datetime.fromtimestamp([THU, SUN, SUN + 3600, SUN + 7200, SUN + 9000, MON][i], dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        M.SLATE_PLAN["labels"][EV(i)] = f"Away{i} at Home{i}"
        M.PICK_NAME[TK(i)] = f"Home{i}"


def row(key, bt, games, tickers, kick, planned=1, skip="", bought=0, won=None, chance=0.55, n_legs=None, wk="2026-12-03"):
    r = dict.fromkeys(M.SLATE_COLS)
    r.update(wk=wk, league="nfl", key=key, ts=NOW, game=games[0], games=" ".join(games), bet_type=bt, n_legs=n_legs or len(tickers) or 1,
             planned=planned, skip_reason=skip, bought=bought, won=won, chance=chance, kick=kick, tickers=" ".join(tickers), label="x")
    M.SLATE_PLAN["buf"][(wk, "nfl", key)] = r
    return r


def hold_combo(t, need, p=0.4):
    M.MINE["hold"][t] = {"need": [(("yes", n), "x") for n in need], "p": p, "legs_left": len(need)}


def game(v, e):
    return next(g for g in v["games"] if g["e"] == e)


def A():
    reset()
    row("s0", "single", [EV(0)], [TK(0)], THU)                               # held, started -> live
    row("s1", "single", [EV(1)], [TK(1)], SUN)                               # waiting
    row("s2", "single", [EV(2)], [TK(2)], SUN + 3600, bought=1, won=1)       # won
    row("s3", "single", [EV(3)], [TK(3)], SUN + 7200, bought=1, won=0)       # lost
    row("s4", "single", [EV(4)], [TK(4)], SUN + 9000, bought=1)              # bought, gone, before kickoff -> sold
    row("n5", "none", [EV(5)], [], MON, planned=0, skip="skip: no edge")     # skipped
    M.SINGLES["items"] = [{"t": TK(0), "state": "open"}]
    v = M.slate_view("nfl", NOW + 86400 * 2 + 3600 * 14)                     # Friday: game 0 already started
    st = {g["e"]: g["state"] for g in v["games"]}
    ok("A live: a held single whose game started is Under way", st.get(EV(0)) == "live", st)
    ok("A waiting piece reads Waiting to buy", st.get(EV(1)) == "wait", st)
    ok("A won", st.get(EV(2)) == "won", st)
    ok("A lost", st.get(EV(3)) == "lost", st)
    ok("A sold: bought, not held, unresolved, before kickoff", st.get(EV(4)) == "sold", st)
    ok("A skip: plain reason, never the word edge", st.get(EV(5)) == "skip" and "edge" not in game(v, EV(5))["word"].lower() and "Skipped" in game(v, EV(5))["word"], game(v, EV(5))["word"])
    ok("A one row per game, in kickoff order", [g["e"] for g in v["games"]] == [EV(i) for i in range(6)], [g["e"] for g in v["games"]])
    ok("A summary is one plain sentence with counts", v["summary"].startswith("We have bets on 5 of 6 games") and v["summary"].endswith("."), v["summary"])
    ok("A game labels come from the plan", game(v, EV(1))["label"] == "Away1 at Home1")
    h = M.slate_view("nfl", NOW)                                              # Wednesday: nothing started
    ok("A holding before kickoff", game(h, EV(0))["state"] in ("wait", "hold"))
    reset()
    row("c1", "small", [EV(1), EV(2)], [TK(1), TK(2)], SUN, n_legs=2)
    hold_combo("COMBO1", [TK(1), TK(2)])
    v = M.slate_view("nfl", NOW)
    g = game(v, EV(1))
    ok("A held combo shows Holding and opens the combo card", g["state"] == "hold" and g["open"] == {"kind": "combo", "t": "COMBO1"}, g)
    ok("A combo piece is named by its size", g["pieces"][0]["name"] == "2-pick combo", g["pieces"][0]["name"])
    ok("A held piece shows a whole-percent chance", g["pieces"][0]["chance"] == 55, g["pieces"][0]["chance"])
    ok("A doing-now text comes from the card verdict", g["pieces"][0]["doing"].startswith("Smart check") or g["pieces"][0]["doing"] == "Waiting for kickoff", g["pieces"][0]["doing"])
    M.card_verdict, old = (lambda t, h: {"ch_verdict": "sell"}), M.card_verdict
    try:
        v = M.slate_view("nfl", NOW)
        ok("A a sell verdict reads in plain words", "selling looks better" in game(v, EV(1))["pieces"][0]["doing"], game(v, EV(1))["pieces"][0]["doing"])
    finally:
        M.card_verdict = old
    reset()
    row("f", "full", [EV(i) for i in range(6)], [TK(i) for i in range(6)], THU, n_legs=6)
    row("s1", "single", [EV(1)], [TK(1)], SUN)
    v = M.slate_view("nfl", NOW)
    f = v["full"]
    ok("A full-slate row is not a game row", all(g["e"] != "f" for g in v["games"]) and f is not None and f["covers"] == 6, f)
    ok("A full-slate is described as a long shot in words", "long shot" in (f or {}).get("long_shot", "").lower())


def B():
    w = M.slate_status_word
    exp = {"hold": "Holding", "wait": "Waiting to buy", "sold": "Sold", "won": "Won", "lost": "Lost", "live": "Under way"}
    ok("B words table", all(w(k)["word"] == v for k, v in exp.items()), {k: w(k)["word"] for k in exp})
    ok("B skip word carries the reason", w("skip", "", "skip: no edge")["word"] == "Skipped (no good price)", w("skip", "", "skip: no edge"))
    ok("B unknown reason still reads plainly", w("skip", "", "weird raw thing")["word"].startswith("Skipped"), w("skip", "", "weird raw thing"))
    ok("B hold verdicts", all(k in w("hold", v)["doing"] for v, k in (("sell", "selling"), ("cut", "cutting"), ("hedge", "hedging"), ("hold", "holding"))))
    ok("B bad state does not raise", isinstance(w(None), dict) and isinstance(w("zzz", 5, 7), dict))
    ok("B precedence has live first, skip last", M._SLATE_RANK[0] == "live" and M._SLATE_RANK[-1] == "skip", M._SLATE_RANK)


def C():
    reset()
    wk_key = M.fs_week_key(NOW)
    row("s1", "single", [EV(1)], [TK(1)], SUN)
    row("s5", "single", [EV(5)], [TK(5)], MON)
    row("next", "single", ["KXNFLGAME-26DEC13G90XX"], ["KXNFLGAME-26DEC13G90XX-H"], utc(2026, 12, 13, 18), wk="2026-12-10")
    M.KICKOFF["KXNFLGAME-26DEC13G90XX"] = "2026-12-13T18:00:00Z"
    ok("C oracle: this week ends Monday 12-07", wk_key == "2026-12-07", wk_key)
    v = M.slate_view("nfl", NOW)
    es = [g["e"] for g in v["games"]]
    ok("C this week shows, next week does not", EV(1) in es and EV(5) in es and "KXNFLGAME-26DEC13G90XX" not in es, es)
    v2 = M.slate_view("nfl", utc(2026, 12, 8, 3, 0))                          # Monday 7pm Pacific: still this week
    ok("C Monday night is still this week", v2["ok"] and v2["week"] == v["week"], v2["week"])
    v3 = M.slate_view("nfl", utc(2026, 12, 8, 14, 0))                         # Tuesday 6am Pacific: the next week
    ok("C Tuesday morning shows next week (or nothing), never last week", EV(1) not in [g["e"] for g in v3["games"]], v3["week"])
    v4 = M.slate_view("nfl", utc(2026, 12, 10, 20, 0))
    ok("C next week's own view shows its game", "KXNFLGAME-26DEC13G90XX" in [g["e"] for g in v4["games"]], [g["e"] for g in v4["games"]])
    ok("C an empty week is honest", M.slate_view("nfl", utc(2026, 11, 1))["ok"] is False and "No slate" in M.slate_view("nfl", utc(2026, 11, 1))["summary"])


def D():
    reset()
    row("s0", "single", [EV(0)], [TK(0)], THU, bought=1, won=1)
    row("c", "small", [EV(1), EV(2)], [TK(1), TK(2)], SUN, n_legs=2)
    row("n", "none", [EV(3)], [], SUN, planned=0, skip="skip: no edge")
    row("f", "full", [EV(i) for i in range(4)], [TK(i) for i in range(4)], THU, n_legs=4)
    hold_combo("C1", [TK(1), TK(2)])
    for r in M.SLATE_PLAN["buf"].values():
        r["cost"], r["ret"] = 12.34, 99.0
    blob = json.dumps(M.slate_view("nfl", NOW))
    ok("D no dollar sign and no money fields anywhere", "$" not in blob and '"cost"' not in blob and '"ret"' not in blob and "balance" not in blob.lower(), blob[:200])
    bad = [w for w in ("chooser", "gate", "qualif", "edge", "ev_c", "rank_") if w in blob.lower()]
    ok("D no analyst jargon in anything shown", not bad, bad)
    ok("D chances are whole numbers", all(isinstance(p["chance"], int) or p["chance"] is None for g in M.slate_view("nfl", NOW)["games"] for p in g["pieces"]))


def E():
    reset()
    for a in [(None, None), ("zzz", None), ("nfl", "junk"), ("nfl", float("nan")), (123, 5), ({}, []), ("nfl", -1), ("nfl", 1e18)]:
        try:
            r = M.slate_view(*a)
            ok(f"E bad input {a!r} gives a dict", isinstance(r, dict) and "summary" in r)
        except Exception as x:
            ok(f"E bad input {a!r} raised", False, x)
    M.SLATE_PLAN["buf"][("2026-12-03", "nfl", "bad")] = {"league": "nfl", "kick": "not a number", "key": "bad"}
    M.SLATE_PLAN["buf"][("2026-12-03", "nfl", "bad2")] = None
    try:
        r = M.slate_view("nfl", NOW)
        ok("E a corrupt buffer gives an honest view", isinstance(r, dict) and r["ok"] in (True, False))
    except Exception as x:
        ok("E a corrupt buffer raised", False, x)
    reset()
    M.MINE["hold"]["T"] = {"need": "garbage"}
    M.SINGLES["items"] = [None, {"t": None}]
    ok("E corrupt held data does not raise", isinstance(M.slate_view("nfl", NOW), dict))
    reset()


CE = lambda i: f"KXNCAAFGAME-26DEC0{5 if i else 4}C{i:02d}XX"
CTK = lambda i: f"{CE(i)}-H{i}"
FRI, SAT = utc(2026, 12, 5, 1, 0), utc(2026, 12, 6, 0, 0)               # Friday 5pm and Saturday 4pm Pacific


def crow(key, bt, i, kick, **kw):
    r = dict.fromkeys(M.SLATE_COLS)
    r.update(wk=kw.pop("wk", "2026-12-03"), league="ncaaf", key=key, ts=NOW, game=CE(i), games=CE(i), bet_type=bt, n_legs=1, planned=kw.pop("planned", 1),
             skip_reason=kw.pop("skip", ""), bought=kw.pop("bought", 0), won=kw.pop("won", None), chance=0.62, kick=kick, tickers=CTK(i) if bt != "none" else "", label="x")
    r.update(kw)
    M.SLATE_PLAN["buf"][(r["wk"], "ncaaf", key)] = r
    return r


def G():
    reset()
    for i, k in enumerate((FRI, SAT, SAT)):
        M.KICKOFF[CE(i)] = dt.datetime.fromtimestamp(k, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        M.SLATE_PLAN["labels"][CE(i)] = f"CAway{i} at CHome{i}"
        M.PICK_NAME[CTK(i)] = f"CHome{i}"
    crow("c0", "single", 0, FRI)
    crow("c1", "single", 1, SAT, bought=1, won=1)
    crow("c2", "none", 2, SAT, planned=0, skip="skip: no edge")
    row("s1", "single", [EV(1)], [TK(1)], SUN)                                # an NFL row in the same buffer must not show for college
    M.SINGLES["items"] = [{"t": CTK(0), "state": "open"}]
    v = M.slate_view("ncaaf", NOW)                                            # Wednesday: the coming Thursday's week
    es = [g["e"] for g in v["games"]]
    ok("G college shows its own games in kickoff order, no NFL leakage", v["ok"] and v["league"] == "ncaaf" and es == [CE(0), CE(1), CE(2)], es)
    ok("G college week is the Thursday's date", v["week"] == "2026-12-03", v["week"])
    ok("G college uses the same plain sentence", v["summary"].startswith("We have bets on 2 of 3 games") and v["summary"].endswith("."), v["summary"])
    ok("G college has no full-slate combo", v["full"] is None)
    ok("G college states read like the NFL's", game(v, CE(0))["state"] in ("hold", "wait") and game(v, CE(1))["state"] == "won" and game(v, CE(2))["state"] == "skip"
       and game(v, CE(2))["word"] == "Skipped (no good price)", [(g["state"], g["word"]) for g in v["games"]])
    ok("G a held college single opens the game card", game(v, CE(0))["open"] == {"kind": "single", "t": CTK(0)}, game(v, CE(0))["open"])
    ok("G the NFL view is unchanged by college rows", [g["e"] for g in M.slate_view("nfl", NOW)["games"]] == [EV(1)])
    sat_eve = M.slate_view("ncaaf", utc(2026, 12, 6, 4, 0))                   # Saturday 8pm Pacific
    ok("G Saturday night still shows the week", sat_eve["ok"] and sat_eve["week"] == v["week"], sat_eve["week"])
    for lbl, t in (("Sunday", utc(2026, 12, 6, 20, 0)), ("Monday", utc(2026, 12, 7, 20, 0))):
        ok(f"G {lbl} still shows the weekend's results", M.slate_view("ncaaf", t)["week"] == v["week"], M.slate_view("ncaaf", t)["week"])
    ok("G Tuesday has no rows for the coming week, so it shows the week just played", M.slate_view("ncaaf", utc(2026, 12, 8, 20, 0))["week"] == v["week"])
    crow("n0", "single", 0, utc(2026, 12, 11, 2, 0), wk="2026-12-10")
    M.KICKOFF[CE(0)] = "2026-12-11T02:00:00Z"
    tue = M.slate_view("ncaaf", utc(2026, 12, 8, 20, 0))
    ok("G Tuesday rolls to the coming Thursday's week once it has rows", tue["week"] == "2026-12-10", tue["week"])
    ok("G a week with no rows is honest", M.slate_view("ncaaf", utc(2026, 11, 1))["ok"] is False and "No slate" in M.slate_view("ncaaf", utc(2026, 11, 1))["summary"])
    blob = json.dumps(v)
    ok("G no dollar sign or money fields in the college view", "$" not in blob and '"cost"' not in blob and '"ret"' not in blob, blob[:120])
    ok("G an unknown league still falls back to an honest empty view", M.slate_view("nba", NOW)["ok"] is False)
    reset()


def F():
    reset()
    row("s1", "single", [EV(1)], [TK(1)], SUN)
    hold_combo("C1", [TK(1)])
    before = (copy.deepcopy(M.SLATE_PLAN["buf"]), copy.deepcopy(M.SALLOC["buf"]), copy.deepcopy(M.MINE["hold"]))
    M.slate_view("nfl", NOW)
    after = (M.SLATE_PLAN["buf"], M.SALLOC["buf"], M.MINE["hold"])
    ok("F calling it changes no plan, allocator or held state", before == after)
    root = os.environ.get("REPO") or os.path.abspath("../..")
    users = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in (".git", "node_modules", ".venv-tests", "__pycache__", "wtest", "wahome")]
        for f in fn:
            if not f.endswith((".py", ".js")) or f.startswith(("t_slate_view", "test_slate_view")):
                continue
            p = os.path.join(dp, f)
            try:
                s = open(p, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            if re.search(r"(?<![A-Za-z0-9])slate_view", s):
                users.append(os.path.relpath(p, root))
    ok("F only the engine and the endpoint mention slate_view", sorted(users) == ["nfl_combo_planner.py", "watcher/combo_watcher.py"], users)
    eng = open(os.path.join(root, "nfl_combo_planner.py"), encoding="utf-8").read()
    calls = [m.start() for m in re.finditer(r"\bslate_view\(", eng)]
    ok("F inside the engine slate_view is only defined, never called", len(calls) == 1 and eng[calls[0] - 4:calls[0]] == "def ", len(calls))
    w = open(os.path.join(root, "watcher/combo_watcher.py"), encoding="utf-8").read()
    ok("F the watcher calls it only from api_slate", len(re.findall(r"(?<![A-Za-z0-9])slate_view\(", w)) == 1 and w.index("A.slate_view(") > w.index("def api_slate"))
    src = open(os.path.join(root, "nfl_combo_planner.py"), encoding="utf-8").read()
    body = src[src.index("def slate_view"):src.index("# ---- paper shadows, part 1")]
    ok("F the function body never fetches or writes", not re.search(r"\b(store_x|store_w|requests\.|urlopen|http_get|kalshi_\w+\(|place_order|sell_|buy_)", body), re.findall(r"\b(store_x|requests\.|urlopen)", body))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E), ("G", G), ("F", F)):
    section(n, f)
