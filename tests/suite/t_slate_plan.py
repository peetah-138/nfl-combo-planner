# CHECK: group=engine
# The weekly football slate plan (#172 PR 1, measure only): slate_build writes a shadow of "one full slate each week" for NFL
# and college football, plus one full-slate NFL combo. Nothing buys, ranks or sizes from it.
#  A  mixed bet types (single, spread, total, small and big combos), a skip row for a game with no edge (never padded),
#     every game covered, clusters by shared game, both rankings recorded
#  B  the full-slate combo: one leg per game, best side, leg cap, fail closed (unpriced game, no quote estimate, game under way)
#  C  refresh: a dropped bet is demoted, a skip goes when a bet arrives, a game under way is frozen
#  D  stored rows, restart reload, buffer and row caps
#  E  every failure swallowed, switch off, wrong league, no network
#  F  buys unchanged: panel_collect returns the same candidates on and off; nothing reads the table
#  G  settled results (slate_resolve), plain-English lines carry no dollar sign
#  H  mutants (padding, no fail-closed, cap ignored, no freeze, wrong rank) are caught
import os, re, copy, json, tempfile, importlib.util, traceback, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    return m


E = load("wahome/engine.py", "E")
NOW = dt.datetime(2026, 12, 2, 20, 0, tzinfo=dt.timezone.utc).timestamp()      # a Wednesday, noon Pacific
WK = "2026-12-03"                                                              # that week's Thursday
CUR = [NOW]


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset(M):
    M.started = lambda s: (M._kick_ts(s) or 9e12) <= CUR[0]
    M.calib_fair = lambda code, fair, ticker=None: fair
    M.predict_quote = lambda c: {"pct": 0.8, "p_clear": 0.5, "n": 99}
    M.CFG["slate_plan"] = True
    P = M.SLATE_PLAN
    P["buf"].clear(); P["gone"].clear(); P["loaded"].clear(); P["labels"].clear()
    P["flushed"] = 0.0; P["prune"] = 0.0; P["buf_cap"] = 3000; P["cap"] = 6000; P["coll_max"] = None
    CUR[0] = NOW
    M.store_x("drop table if exists slate_plan")


def mkgames(M, n, fair=0.60):
    """n NFL games in this Thursday-Monday window: game 0 on Thursday, the last on Monday, the rest Sunday."""
    out = {}
    for i in range(n):
        ev = f"KXNFLGAME-26DEC06G{i:02d}XX"
        k = "2026-12-04T01:15:00Z" if i == 0 else "2026-12-08T01:15:00Z" if i == n - 1 else f"2026-12-06T{18 + i % 3:02d}:00:00Z"
        M.KICKOFF[ev] = k
        out[ev] = [{"event": ev, "ticker": f"{ev}-H{i}", "abbr": "H", "pick": f"Home{i}", "p": fair - 0.05, "tie": False, "bid": fair - 0.06,
                    "exp": "", "fair": fair, "src": "Pinnacle", "game": f"Away{i} at Home{i}"},
                   {"event": ev, "ticker": f"{ev}-A{i}", "abbr": "A", "pick": f"Away{i}", "p": 1 - fair + 0.05, "tie": False,
                    "bid": 1 - fair, "exp": "", "fair": 1 - fair, "src": "Pinnacle", "game": f"Away{i} at Home{i}"}]
    return out


def leg(M, kind, g, i, fair, p, side=0):
    s = g[f"KXNFLGAME-26DEC06G{i:02d}XX"][side]
    if kind == "game":
        return dict(s, fair=fair, p=p)
    ev = f"KXNFL{kind.upper()}-26DEC06G{i:02d}XX"
    return {"event": ev, "ticker": f"{ev}-{'H' if kind == 'spread' else 'O'}{i}", "p": p, "fair": fair, "game": s["game"], "pick": "x"}


def single(M, g, i, kind="game", fair=0.6, p=0.52, ret=0.1):
    return M._cand("single", "nfl", [leg(M, kind, g, i, fair, p)], fair, ret, "w", price=p)


def combo(M, g, idx, fair=0.62, pct=1.05):
    legs = [leg(M, "game", g, i, fair, 0.55) for i in idx]
    ch = fair ** len(legs)
    return M._cand("combo", "nfl", legs, ch, pct - 1, "w", pct=pct, fair_mult=round(1 / ch, 3))


def build(M, g, cands, now=None):
    CUR[0] = now or NOW
    n = M.slate_build("nfl", None, cands, g, now=now or NOW)
    M._slate_flush(now or NOW)                    # (#173) the write moved out of the panel pass (shadow_flush / the follow-up pass do it)
    return n


def rows(M):
    return sorted(M.SLATE_PLAN["buf"].values(), key=lambda r: (r["bet_type"], r["key"]))


def world(M, n=6):
    reset(M)
    g = mkgames(M, n)
    c = [single(M, g, 0, ret=0.30, fair=0.55), single(M, g, 1, "spread", fair=0.50, p=0.45, ret=0.20),
         single(M, g, 2, "total", fair=0.52, p=0.47, ret=0.10), combo(M, g, [3, 4], pct=1.10), combo(M, g, [0, 1, 3, 4], pct=1.30)]
    build(M, g, c)
    return g, c


def a_mixed():
    g, c = world(E)
    R = rows(E)
    ts = {r["bet_type"] for r in R}
    ok("A bet types: single, spread, total, small, large, none (a skip) and full all appear", ts == {"single", "spread", "total", "small", "large", "none", "full"}, ts)
    plan = [r for r in R if r["planned"] and r["bet_type"] != "full"]
    skip = [r for r in R if not r["planned"] and r["bet_type"] != "full"]
    ok("A five bets planned, and the one game with no bet (game 5) is a skip: nothing padded", len(plan) == 5 and len(skip) == 1
       and skip[0]["skip_reason"] == "skip: no edge" and skip[0]["n_legs"] == 0 and skip[0]["game"].endswith("G05XX"), (len(plan), len(skip)))
    covered = {e for r in R if r["bet_type"] != "full" for e in r["games"].split()}
    ok("A every one of the 6 games has a stated decision (covered 6 of 6)", covered == set(mkgames(E, 6)), len(covered))
    big = next(r for r in R if r["bet_type"] == "large")
    one = next(r for r in R if r["bet_type"] == "single")
    tot = next(r for r in R if r["bet_type"] == "total")
    ok("A a shared game puts a single and a combo in one cluster; a game on its own is another", one["cluster"] == big["cluster"] != tot["cluster"], (one["cluster"], big["cluster"], tot["cluster"]))
    ok("A the small combo on games 3+4 joins the cluster of the big combo through a shared game", next(r for r in R if r["bet_type"] == "small")["cluster"] == big["cluster"])
    rp = sorted(r["rank_price"] for r in plan); rc = sorted(r["rank_cal"] for r in plan)
    ok("A both rankings recorded 1..5 for the planned bets", rp == [1, 2, 3, 4, 5] and rc == [1, 2, 3, 4, 5], (rp, rc))
    ok("A the two orders differ (price order is by return, the other by chance)", [r["key"] for r in sorted(plan, key=lambda r: r["rank_price"])]
       != [r["key"] for r in sorted(plan, key=lambda r: r["rank_cal"])])
    ok("A kickoff slot and exposure columns are filled", all(r["slot"] and r["slot_n"] for r in plan) and all(r["exp_n"] is not None for r in R if r["bet_type"] != "full"))
    ok("A rows carry a week key, the league and a plain label", all(r["wk"] == WK and r["league"] == "nfl" for r in R) and one["label"])


def b_full():
    g, c = world(E, 6)
    f = next(r for r in rows(E) if r["bet_type"] == "full")
    ok("B the full-slate combo plans one leg per game of the week (6 legs)", f["planned"] == 1 and f["n_legs"] == 6 and len(f["tickers"].split()) == 6
       and len(set(f["games"].split())) == 6, f["n_legs"])
    ok("B its legs are each game's best side and its chance is their product", abs(f["chance"] - 0.6 ** 6) < 1e-5 and all(t.split("-")[-1].startswith("H") for t in f["tickers"].split()), f["chance"])
    ok("B it is labelled 'Full-slate combo'", f["label"] == "Full-slate combo")
    g, c = world(E, 20)
    f = next(r for r in rows(E) if r["bet_type"] == "full")
    ok("B more games than the cap: the best 16 only, and the row says it is partial", f["n_legs"] == 16 and f["skip_reason"].startswith("partial: best 16 of 20"), (f["n_legs"], f["skip_reason"]))
    reset(E); E.SLATE_PLAN["coll_max"] = 8
    g = mkgames(E, 12); build(E, g, [])
    ok("B Kalshi's own cap, when the collection states one, lowers it (8 legs)", next(r for r in rows(E) if r["bet_type"] == "full")["n_legs"] == 8)
    reset(E); g = mkgames(E, 6)
    for s in g["KXNFLGAME-26DEC06G03XX"]:
        s.pop("src")
    build(E, g, [])
    f = next(r for r in rows(E) if r["bet_type"] == "full")
    ok("B fail closed: an unpriced game means no full-slate combo, with the reason", f["planned"] == 0 and "not priced" in f["skip_reason"], f["skip_reason"])
    reset(E); g = mkgames(E, 6); g["KXNFLGAME-26DEC06G02XX"][0]["stale_line"] = True
    build(E, g, [])
    ok("B fail closed: a stale line means no full-slate combo", next(r for r in rows(E) if r["bet_type"] == "full")["planned"] == 0)
    reset(E); E.predict_quote = lambda c: None; g = mkgames(E, 6)
    build(E, g, [])
    f = next(r for r in rows(E) if r["bet_type"] == "full")
    ok("B fail closed: no quote estimate means not planned, but the model chance is still recorded", f["planned"] == 0 and "quote" in f["skip_reason"] and abs(f["chance"] - 0.6 ** 6) < 1e-5)
    reset(E); g = mkgames(E, 6); build(E, g, [], now=NOW + 5 * 86400)
    ok("B a game already under way: no full-slate row is made", not any(r["bet_type"] == "full" for r in rows(E)))
    reset(E)
    ok("B college football gets no full-slate combo", E.slate_build("ncaaf", None, [], {}, now=NOW) == 0 and not any(r["league"] == "ncaaf" for r in rows(E)))


def c_refresh():
    g, c = world(E)
    key = next(r["key"] for r in rows(E) if r["bet_type"] == "spread")
    build(E, g, [x for x in c if x["id"] != key])
    r = E.SLATE_PLAN["buf"][(WK, "nfl", key)]
    ok("C a bet whose line moved away is demoted to 'dropped', not erased", r["planned"] == 0 and r["skip_reason"].startswith("dropped"), r["skip_reason"])
    ok("C a skip row stays on the next pass while the game still has no bet", any(r["bet_type"] == "none" for r in rows(E)))
    build(E, g, c + [single(E, g, 5, fair=0.58, ret=0.2)])
    ok("C a new bet on the skipped game removes its skip row", not any(r["bet_type"] == "none" for r in rows(E)))
    before = copy.deepcopy(E.SLATE_PLAN["buf"])
    build(E, g, [], now=NOW + 3 * 86400)                                  # Thursday's game is under way by now
    thu = [r for r in E.SLATE_PLAN["buf"].values() if r["kick"] < NOW + 3 * 86400 and r["bet_type"] != "full"]
    ok("C a bet on a game already under way is frozen, not dropped", thu and all(r["planned"] == before[(r["wk"], r["league"], r["key"])]["planned"] for r in thu))


def d_store():
    g, c = world(E)
    n = E.store_rows("select count(*) n from slate_plan")[0]["n"]
    ok("D the first pass wrote the rows (buffer and table agree)", n == len(E.SLATE_PLAN["buf"]) and n >= 7, n)
    r = E.store_rows("select wk, league, game, bet_type, n_legs, planned, skip_reason, rank_price, rank_cal, cluster, slot, bought from slate_plan where bet_type='single'")[0]
    ok("D the stored row holds the named columns", r["wk"] == WK and r["league"] == "nfl" and r["bet_type"] == "single" and r["planned"] == 1 and r["rank_cal"] and r["slot"])
    E.SLATE_PLAN["flushed"] = NOW
    build(E, g, c + [single(E, g, 5)])
    ok("D a refresh inside the throttle writes nothing new", E.store_rows("select count(*) n from slate_plan")[0]["n"] == n)
    E.SLATE_PLAN["buf"].clear(); E.SLATE_PLAN["loaded"].clear()
    E._slate_load("nfl", NOW)
    ok("D after a restart the rows come back from history", len(E.SLATE_PLAN["buf"]) == n)
    reset(E); E.SLATE_PLAN["buf_cap"] = 4
    g = mkgames(E, 8); build(E, g, [single(E, g, i) for i in range(7)])
    ok("D the memory buffer is capped", len(E.SLATE_PLAN["buf"]) <= 4, len(E.SLATE_PLAN["buf"]))
    reset(E); E.SLATE_PLAN["cap"] = 3
    g = mkgames(E, 8); build(E, g, [single(E, g, i) for i in range(7)])
    ok("D the table is capped at its row limit", E.store_rows("select count(*) n from slate_plan")[0]["n"] <= 3)


def e_safe():
    reset(E); g = mkgames(E, 6)
    ok("E junk candidates and junk games never raise", isinstance(build(E, g, [None, {}, {"legs": [{}]}, {"kind": "combo", "legs": [1]}, "x"]), int)
       and isinstance(build(E, {"x": None}, None), int) and isinstance(build(E, None, []), int))
    reset(E); real = E.store_x
    def boom(*a, **k):
        raise RuntimeError("disk full")
    E.store_x = boom
    try:
        ok("E a failing write is swallowed", isinstance(build(E, g, [single(E, g, 0)]), int))
    finally:
        E.store_x = real
    reset(E); E.CFG["slate_plan"] = False
    ok("E the switch off writes nothing and returns 0", build(E, g, [single(E, g, 0)]) == 0 and not E.SLATE_PLAN["buf"])
    E.CFG["slate_plan"] = True
    ok("E a non-football league returns 0", E.slate_build("nhl", None, [], {}, now=NOW) == 0)
    class NoNet:
        def __getattr__(self, k):
            raise AssertionError("a request was made: " + k)
    realr, E.requests = E.requests, NoNet()
    try:
        reset(E); n = build(E, g, [single(E, g, 0), combo(E, g, [1, 2])])
        ok("E a pass makes no network request", n > 0, n)
    finally:
        E.requests = realr
    reset(E)
    import time as T
    t0 = T.time(); build(E, g, [single(E, g, 0)])
    ok("E a pass is quick (nothing sleeps)", T.time() - t0 < 2.0)


def f_buys():
    reset(E)
    import time as T
    now = T.time()
    EV = [f"KXNFLGAME-{T.strftime('%y%b%d', T.gmtime(now)).upper()}A{i}B{i}" for i in range(3)]
    live = {}
    for ev in EV:
        E.KICKOFF[ev] = T.strftime("%Y-%m-%dT%H:%M:%SZ", T.gmtime(now + 5 * 3600))
        live[ev] = [{"event": ev, "ticker": ev + "-A", "abbr": "A", "pick": "Aa", "p": .40, "tie": False, "bid": .39, "exp": "", "fair": .52, "src": "Pinnacle"},
                    {"event": ev, "ticker": ev + "-B", "abbr": "B", "pick": "Bb", "p": .62, "tie": False, "bid": .61, "exp": "", "fair": .48, "src": "Pinnacle"}]
    names = ("load_book_state", "fetch_markets", "week_games", "attach_fair", "record_closes", "live_panel_on", "line_candidates",
             "sell_early_candidates", "value_combos", "combo_cutoff", "started", "calib_fair", "predict_quote")
    sv = {k: getattr(E, k) for k in names}
    sv["_slate_week"] = E._slate_week
    E.load_book_state = lambda snap: {}
    E.fetch_markets = lambda: []
    E.week_games = lambda mk, **k: ({e: [dict(x) for x in s] for e, s in live.items()}, {}, None)
    E.attach_fair = lambda g, b: None
    E.record_closes = lambda g, c: None
    E.live_panel_on = lambda: False
    E.calib_fair = lambda code, fair, ticker=None: fair
    E.line_candidates = lambda code, everything=False: []
    E.sell_early_candidates = lambda g: []
    E.value_combos = lambda g, k=6, live_ok=(), max_legs=None, per_n=0: [{"legs": [g[EV[0]][0], g[EV[2]][0]], "value_pct": 1.2}]
    E.predict_quote = lambda c: {"pct": 1.1, "p_clear": .5, "n": 9}
    E.combo_cutoff = lambda *a, **k: 0.9
    E.started = lambda s: False
    E._slate_week = lambda code, k: WK if k else None            # the test games are today, whatever day it is
    try:
        outs = {}
        for sw in (True, False):
            E.CFG["slate_plan"] = sw
            E.SLATE_PLAN["buf"].clear(); E.SLATE_PLAN["flushed"] = 0.0
            outs[sw] = json.dumps(E.panel_collect({}, "nfl", log=lambda *a: None), sort_keys=True, default=str)
            outs[(sw, "pool")] = json.dumps(E.PANEL_POOL["nfl"][1], sort_keys=True, default=str)
            outs[(sw, "rows")] = len(E.SLATE_PLAN["buf"])
        ok("F panel_collect returns byte-identical candidates with the plan on and off", outs[True] == outs[False] and len(outs[True]) > 100)
        ok("F ... and the shared pool is identical", outs[(True, "pool")] == outs[(False, "pool")])
        ok("F on wrote plan rows, off wrote none", outs[(True, "rows")] > 0 and outs[(False, "rows")] == 0, (outs[(True, "rows")], outs[(False, "rows")]))
    finally:
        for k, v in sv.items():
            setattr(E, k, v)
        E.CFG["slate_plan"] = True
    reset(E)
    g = mkgames(E, 6); c = [single(E, g, 0), combo(E, g, [1, 2, 3])]
    g0, c0 = copy.deepcopy(g), copy.deepcopy(c)
    build(E, g, c)
    ok("F slate_build leaves the candidates and games it was handed untouched", g == g0 and c == c0)
    src = open("wahome/engine.py").read()
    a, b = src.index("# ---- weekly football slate plan"), src.index("# ---- paper shadows, part 1")
    outside = src[:a] + "\n" + src[b:]
    out = [ln.strip()[:90] for ln in outside.splitlines() if re.search(r"slate_plan|SLATE_PLAN|slate_build|slate_resolve|_splan_|_slate_(week|slot|type|cost|cal|calf|full|rows|merge|flush|load|bought_sets)\\b", ln)]
    ok("F nothing outside its block mentions it except the hook, the switch, the resolver list and the shadow_flush call (4 lines)", len(out) == 4, out)
    ok("F nothing in the buy, sell or sizing path reads the table", not re.search(r"from slate_plan|slate_plan_lines|SLATE_PLAN\[", outside))


def i_nits():
    """(#173) the flush is not part of slate_build; an upsert never wipes a settled `won`; a never-settled old row is closed out."""
    reset(E); g = mkgames(E, 6)
    CUR[0] = NOW
    E.slate_build("nfl", None, [single(E, g, 0), combo(E, g, [1, 2])], g, now=NOW)
    ok("I slate_build alone writes nothing to the database", E.store_rows("select count(*) n from slate_plan")[0]["n"] == 0)
    E._slate_flush(NOW)
    n0 = E.store_rows("select count(*) n from slate_plan")[0]["n"]
    ok("I the flush writes the buffered rows", n0 == len(E.SLATE_PLAN["buf"]) and n0 >= 2)
    E.store_x("update slate_plan set won=1, bought=1 where planned=1 and bet_type='single'")
    for r in E.SLATE_PLAN["buf"].values():                     # a stale buffer copy (won not yet known) with the game kicked off
        r["_d"] = 1; r["kick"] = NOW - 3600; r["bought"] = 0
    E.SLATE_PLAN["flushed"] = 0.0
    E._slate_flush(NOW + 1)
    got = E.store_rows("select won, bought from slate_plan where planned=1 and bet_type='single'")
    ok("I a stale buffer row never wipes won or un-buys after kickoff", got and all(r["won"] == 1 and r["bought"] == 1 for r in got), got)
    E.store_x("update slate_plan set won=null where planned=1")
    E.store_x("update slate_plan set kick=? where planned=1", (__import__('time').time() - 30 * 86400,))
    E.fetch_results = lambda ts: {}
    E.slate_resolve()
    ok("I a planned row that never settles is closed out as -1 after the void window",
       not E.store_rows("select 1 from slate_plan where planned=1 and won is null"))


def g_resolve():
    reset(E); g = mkgames(E, 6)
    build(E, g, [single(E, g, 0), combo(E, g, [1, 2]), single(E, g, 3)])
    # The resolver ages rows against the real clock (it closes out anything older than void_days), so "yesterday" must be
    # real-clock yesterday. NOW - 86400 is a fixed 2026-12-01 and fell outside the window once the real date passed ~12-08.
    E.store_x("update slate_plan set kick=? where planned=1", (__import__('time').time() - 86400,))
    ids = {r["bet_type"]: r["tickers"] for r in E.store_rows("select bet_type, tickers from slate_plan where planned=1 and bet_type in ('single','small')")}
    res = {t: "yes" for t in ids["small"].split()}
    one = ids["single"].split()[0]
    res[one] = "no"
    E.fetch_results = lambda ts: {t: res[t] for t in ts if t in res}
    n = E.slate_resolve()
    w = {r["bet_type"]: r["won"] for r in E.store_rows("select bet_type, won from slate_plan where planned=1")}
    ok("G settled rows get a result: all picks yes = won, any no = lost", w["small"] == 1 and w["single"] == 0 and n >= 2, w)
    ok("G a row with no result yet waits (NULL)", sum(1 for r in E.store_rows("select won from slate_plan where planned=1") if r["won"] is None) >= 1)
    E.fetch_results = lambda ts: (_ for _ in ()).throw(RuntimeError("net down"))
    ok("G a failing lookup is swallowed", E.slate_resolve() == 0)
    reset(E); g = mkgames(E, 6)
    build(E, g, [single(E, g, 0), combo(E, g, [1, 2])])
    lines = E.slate_plan_lines("nfl")
    ok("G the plain-English lines name every game and the full-slate combo", len(lines) == 7 and lines[-1].startswith("Full-slate combo: 6 picks"), lines[-2:])
    ok("G the lines carry percent chances and no dollar sign", all("$" not in x for x in lines) and any("% chance" in x for x in lines))


MUT = [("padding a skip as a plan", '"planned": 0, "skip_reason": why', '"planned": 1, "skip_reason": why'),
       ("full slate not failing closed", "if bad or not legs:", "if not legs:"),
       ("leg cap ignored", "chosen, note = legs[:hi], \"\"", "chosen, note = legs, \"\""),
       ("a game under way not frozen", "if old and (old[\"kick\"] or 0) <= now:", "if False:"),
       ("calibrated order by price", "key=lambda t: (-t[\"chance\"], t[\"key\"])", "key=lambda t: (-t[\"ret\"], t[\"key\"])"),
       ("switch ignored", "if code not in SLATE_WINDOWS or not CFG.get(\"slate_plan\", SLATE_PLAN[\"on\"]):", "if code not in SLATE_WINDOWS:"),
       ("errors escape", "        _slate_load(code, now)\n        n = _slate_merge(", "        raise RuntimeError('x')\n        n = _slate_merge(")]


def battery(M):
    got = {}
    try:
        g, c = world(M, 6)
        R = rows(M)
        got["pad"] = len([r for r in R if r["bet_type"] == "none" and r["planned"]]) == 0 and len([r for r in R if r["planned"] and r["bet_type"] != "full"]) == 5
        reset(M); g = mkgames(M, 6); [s.pop("src") for s in g["KXNFLGAME-26DEC06G03XX"]]; build(M, g, [])
        got["closed"] = not any(r["planned"] for r in rows(M) if r["bet_type"] == "full")
        reset(M); g = mkgames(M, 20); build(M, g, [])
        got["cap"] = all(r["n_legs"] <= 16 for r in rows(M) if r["bet_type"] == "full")
        g, c = world(M, 6)
        before = {k: (r["planned"], r["skip_reason"]) for k, r in M.SLATE_PLAN["buf"].items()}
        build(M, g, [], now=NOW + 6 * 86400)                       # every game is under way: the plan is frozen as it was
        got["freeze"] = before == {k: (r["planned"], r["skip_reason"]) for k, r in M.SLATE_PLAN["buf"].items()}
        g, c = world(M, 6)
        plan = [r for r in rows(M) if r["planned"] and r["bet_type"] != "full"]
        got["rank"] = bool(plan) and [r["key"] for r in sorted(plan, key=lambda r: r["rank_cal"])] == [r["key"] for r in sorted(plan, key=lambda r: (-r["chance"], r["key"]))]
        reset(M); M.CFG["slate_plan"] = False
        got["switch"] = M.slate_build("nfl", None, [], mkgames(M, 6), now=NOW) == 0 and not M.SLATE_PLAN["buf"]
        reset(M); g = mkgames(M, 6)
        try:
            M.slate_build("nfl", None, [None], g, now=NOW); got["safe"] = True
        except Exception:
            got["safe"] = False
    except Exception:
        got["crash"] = False
    return got


def h_mutants():
    base = battery(E)
    ok("H the battery passes on the real code", base and all(base.values()), base)
    src = open("wahome/engine.py").read()
    for i, (name, old, new) in enumerate(MUT):
        if src.count(old) != 1:
            ok(f"H mutant '{name}' can be applied", False, src.count(old))
            continue
        p = os.path.join(tempfile.mkdtemp(), f"mut{i}.py")
        open(p, "w").write(src.replace(old, new))
        try:
            M = load(p, f"M{i}")
            got = battery(M)
            ok(f"H mutant '{name}' is caught", not (got and all(got.values())), got)
        except Exception:
            ok(f"H mutant '{name}' is caught (it broke the engine)", True)


for nm, fn in (("A", a_mixed), ("B", b_full), ("C", c_refresh), ("D", d_store), ("E", e_safe), ("F", f_buys), ("G", g_resolve), ("H", h_mutants), ("I", i_nits)):
    section(nm, fn)
