# CHECK: group=engine
# Slate PR 2: the SHADOW weekly slate allocator (salloc_pick / salloc_flush, table slate_alloc) and tools/slate_shadow_report.py.
# Record only: nothing buys, sizes, ranks or filters a real bet from it.
#  A  the pick: coverage first, positive own-results EV only, bet-type mix, open-bet limit, per-game limit, shares (percent of a
#     kickoff day's cap, the full slate smallest), own results move the rank, nothing padded, inputs never changed
#  B  the table: created on demand, idempotent, a second process (empty memory) adds no duplicates, a game under way is frozen,
#     bought only goes 0 -> 1, results copied once, no dollar column
#  C  fail closed / silent: switch off, slate_plan off, any error swallowed, the plan flush still works
#  D  live decisions byte-identical: choose_panel and FaShareGuard with the shadow on / off / broken; inputs untouched
#  E  source scans: nothing on the buy path or outside the block reads it, no network or sleep in the block, switch registered
#  F  the report: RESULT lines, cents per contract, no dollar sign, read-only, missing table
#  G  mutants (no EV filter, no type cap, no slot limit, no freeze, no share cap, no coverage, mutated input, switch ignored,
#     own results ignored, bought flips back, result overwritten) are caught
import os, re, copy, json, tempfile, sqlite3, importlib.util, traceback, datetime as dt, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); m.HERE = tempfile.mkdtemp()
    m.REAL_LIMITS = m._salloc_limits
    m.injury_note = lambda code, *teams, hours=48: ([], False)
    return m


E = load("wahome/engine.py", "E")
NOW = dt.datetime(2026, 12, 2, 20, 0, tzinfo=dt.timezone.utc).timestamp()      # a Wednesday, noon Pacific
WK = "2026-12-03"
CUR = [NOW]


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def reset(M, slots=6, capf=1.0):
    M.started = lambda s: (M._kick_ts(s) or 9e12) <= CUR[0]
    M.calib_fair = lambda code, fair, ticker=None: fair
    M.predict_quote = lambda c: {"pct": 0.8, "p_clear": 0.5, "n": 99}
    M.CFG["slate_plan"] = True
    M.CFG["slate_alloc"] = True
    P = M.SLATE_PLAN
    P["buf"].clear(); P["gone"].clear(); P["loaded"].clear(); P["labels"].clear()
    P["flushed"] = 0.0; P["prune"] = 0.0; P["buf_cap"] = 3000; P["cap"] = 6000; P["coll_max"] = None
    A = M.SALLOC
    A["buf"].clear(); A["loaded"] = False; A["prune"] = 0.0; A["cap"] = 8000
    M.RS_OWN["cells"].clear()
    M._salloc_limits = lambda: (slots, capf)
    CUR[0] = NOW
    M.store_x("drop table if exists slate_plan")
    M.store_x("drop table if exists slate_alloc")


def ev_of(i):
    return f"KXNFLGAME-26DEC06G{i:02d}XX"


def games(M, n):
    for i in range(n):
        M.KICKOFF[ev_of(i)] = ("2026-12-04T01:15:00Z" if i == 0 else "2026-12-08T01:15:00Z" if i == n - 1
                               else f"2026-12-06T{18 + i % 3:02d}:00:00Z")


def prow(M, key, bt, gi, chance, cost, planned=1):
    """A plan row as slate_build stores it, on the games numbered in `gi`."""
    return {"wk": WK, "league": "nfl", "key": key, "bet_type": bt, "n_legs": len(gi), "planned": planned, "skip_reason": "",
            "game": ev_of(gi[0]), "games": " ".join(ev_of(i) for i in gi), "chance": chance, "cost": cost, "ret": 0.1,
            "kick": min(M._kick_ts({"event": ev_of(i)}) for i in gi), "tickers": " ".join(f"{ev_of(i)}-{key}" for i in gi),
            "ts": NOW, "won": None, "bought": 0, "cluster": ev_of(gi[0]), "slot": "s", "label": key}


def skiprow(M, i):
    return {"wk": WK, "league": "nfl", "key": "skip:" + ev_of(i), "bet_type": "none", "n_legs": 0, "planned": 0,
            "skip_reason": "skip: no edge", "game": ev_of(i), "games": ev_of(i), "chance": None, "cost": None,
            "kick": M._kick_ts({"event": ev_of(i)}), "tickers": None, "ts": NOW, "won": None, "bought": 0,
            "cluster": ev_of(i), "slot": "s", "label": ""}


def put(M, rws):
    with M._SPLOCK:
        for r in rws:
            M.SLATE_PLAN["buf"][(r["wk"], r["league"], r["key"])] = dict(r)


def flush(M, now=None, held=None):
    return M.salloc_flush(now or NOW, held)


def db_rows(M):
    return [dict(r) for r in M.store_rows("select * from slate_alloc order by key")]


def week(M):
    games(M, 6)
    return [prow(M, "s0", "single", [0], 0.70, 0.55), prow(M, "p0", "spread", [0], 0.68, 0.55), prow(M, "t0", "total", [0], 0.66, 0.55),
            prow(M, "s1", "single", [1], 0.60, 0.55), prow(M, "c23", "small", [2, 3], 0.45, 0.35),
            prow(M, "c14", "large", [1, 4, 2], 0.30, 0.20), prow(M, "bad5", "single", [5], 0.50, 0.56), skiprow(M, 5)]


def day_sums(got):
    s = {}
    for a in got:
        if a["picked"]:
            s[a["kick_day"]] = s.get(a["kick_day"], 0) + a["share_pct"]
    return s


def a_pick():
    reset(E)
    rws = week(E)
    before = copy.deepcopy(rws)
    got, summ = E.salloc_pick("nfl", rws, 6, 1.0, NOW)
    by = {a["key"]: a for a in got}
    ok("A the plan rows are not changed", rws == before)
    ok("A a bet whose own EV is not above zero is never picked, even though the plan listed it", by["bad5"]["picked"] == 0 and "no positive" in by["bad5"]["reason"], by["bad5"])
    ok("A game 5 has no positive bet: a stated skip, never padded (covered 5 of 6)", summ["games_n"] == 6 and summ["covered_n"] == 5, summ)
    ok("A per-game limit: game 0 holds at most two picked bets", sum(1 for a in got if a["picked"] and ev_of(0) in a["games"].split()) <= 2)
    ok("A the third game-0 bet is passed over with a stated reason", by["t0"]["picked"] == 0 and "room" in by["t0"]["reason"], by["t0"])
    ok("A every picked bet has a rank, a reason, EV in cents and a share", all(a["rank"] and a["reason"] and a["ev_c"] > 0 and a["share_pct"] > 0 for a in got if a["picked"]))
    ok("A EV is own-results EV in cents per contract: (rate - cost) x 100", abs(by["s0"]["ev_c"] - 15.0) < 1e-6, by["s0"]["ev_c"])
    ok("A a kickoff day's shares add to at most 100 percent of that day's cap", day_sums(got) and all(v <= 100.0 + 0.05 for v in day_sums(got).values()), day_sums(got))
    ok("A no single bet takes more than the per-bet share cap", all(a["share_pct"] <= E.SALLOC["max_share"] for a in got if a["picked"]))
    got2, _ = E.salloc_pick("nfl", rws, 6, 0.5, NOW)
    ok("A a cautious level halves the day's total share", all(v <= 50.0 + 0.05 for v in day_sums(got2).values()), day_sums(got2))
    got3, _ = E.salloc_pick("nfl", rws, 2, 1.0, NOW)
    ok("A the open-bet limit bounds the picks", sum(a["picked"] for a in got3) == 2)
    ok("A with two slots coverage comes before depth, in kickoff order: the Thursday game and the first Sunday game get a bet",
       {ev_of(0), ev_of(3)} <= {g for a in got3 if a["picked"] for g in a["games"].split()})
    games(E, 6)
    mix = [prow(E, f"x{i}", "single", [i], 0.70, 0.50) for i in range(5)] + [prow(E, "cmb", "small", [0, 1], 0.40, 0.30)]
    gm, _ = E.salloc_pick("nfl", mix, 4, 1.0, NOW)
    ok("A no bet type past half the slots: the combo gets a slot beside the singles",
       sum(1 for a in gm if a["picked"] and a["bet_type"] == "single") <= 2 and any(a["picked"] and a["bet_type"] == "small" for a in gm),
       [(a["key"], a["picked"]) for a in gm])
    E.RS_OWN["cells"][("single", 1, E.rs_bucket(1.0 / 0.55), "nfl")] = (1, 60)      # our own singles at this price hit 1 in 60
    byr = {a["key"]: a for a in E.salloc_pick("nfl", rws, 6, 1.0, NOW)[0]}
    ok("A our own settled results outrank the books' chance: a type that keeps losing for us drops out",
       byr["s0"]["picked"] == 0 and byr["s0"]["own_n"] == 60 and by["s0"]["picked"] == 1, (byr["s0"], by["s0"]["picked"]))
    E.RS_OWN["cells"].clear()
    games(E, 6)
    fl = [prow(E, "full:" + WK, "full", [0, 1, 2, 3], 0.12, 0.08), prow(E, "x", "single", [0], 0.70, 0.55)]
    gf, _ = E.salloc_pick("nfl", fl, 6, 1.0, NOW)
    f = [a for a in gf if a["bet_type"] == "full"][0]
    ok("A the full-slate combo goes into a spare slot with the smallest share", f["picked"] == 1 and f["share_pct"] <= E.SALLOC["full_share"], f)
    ok("A with one slot the full slate waits behind the better bet", [a["picked"] for a in E.salloc_pick("nfl", fl, 1, 1.0, NOW)[0] if a["bet_type"] == "full"] == [0])
    ok("A a game under way is never picked", all(a["picked"] == 0 for a in E.salloc_pick("nfl", week(E), 6, 1.0, NOW + 9 * 86400)[0]))


def b_store():
    reset(E)
    put(E, week(E))
    n = flush(E)
    R = db_rows(E)
    ok("B the table is created on demand and the shadow slate written", n > 0 and len(R) > 5, n)
    ok("B a week summary row says covered / games", any(r["bet_type"] == "summary" and r["games_n"] == 6 and r["covered_n"] == 5 for r in R))
    cols = {r["name"] for r in E.store_rows("pragma table_info(slate_alloc)")}
    ok("B no dollar or balance column", not any(w in c for c in cols for w in ("dollar", "stake", "balance", "usd")), cols)
    flush(E)
    ok("B a second flush with nothing changed adds no rows", len(db_rows(E)) == len(R))
    E.SALLOC["buf"].clear(); E.SALLOC["loaded"] = False
    flush(E)
    R2 = db_rows(E)
    ok("B a second process (empty memory, same file) adds no duplicates and leaves the rows alone",
       len(R2) == len(R) and [r["picked"] for r in R2] == [r["picked"] for r in R])
    E._salloc_tables(); E._salloc_tables()
    ok("B creating the table again is harmless", len(db_rows(E)) == len(R))
    s0 = [r for r in R if r["key"] == "s0"][0]
    flush(E, held={frozenset(s0["tickers"].split())})
    ok("B a bet really held is marked bought", [r["bought"] for r in db_rows(E) if r["key"] == "s0"] == [1])
    flush(E, held=set())
    ok("B bought never flips back", [r["bought"] for r in db_rows(E) if r["key"] == "s0"] == [1])
    ok("B a bet nobody bought stays 0", all((r["bought"] or 0) == 0 for r in db_rows(E) if r["key"] == "s1"))
    with E._SPLOCK:
        E.SLATE_PLAN["buf"][(WK, "nfl", "s0")]["won"] = 1
    flush(E)
    ok("B a settled result is copied from the plan", [r["won"] for r in db_rows(E) if r["key"] == "s0"] == [1])
    with E._SPLOCK:
        E.SLATE_PLAN["buf"][(WK, "nfl", "s0")]["won"] = 0
    flush(E)
    ok("B a result is written once and never replaced", [r["won"] for r in db_rows(E) if r["key"] == "s0"] == [1])
    kick0 = [r["kick"] for r in db_rows(E) if r["key"] == "s0"][0]
    E.SALLOC["buf"].clear(); E.SALLOC["loaded"] = True
    E.SALLOC["buf"][(WK, "nfl", "s0")] = dict({c: None for c in E.SALLOC_COLS}, wk=WK, league="nfl", key="s0", ts=NOW, kick=kick0,
                                              bet_type="single", picked=0, reason="STALE", _d=1)
    flush(E, now=kick0 + 60)
    ok("B a stale process cannot rewrite a bet whose game has kicked off", [r["reason"] for r in db_rows(E) if r["key"] == "s0"][0] != "STALE")
    reset(E); put(E, week(E)); flush(E)
    E.SALLOC["buf"].clear(); E.SALLOC["loaded"] = False
    E._salloc_load(NOW)
    ok("B after a restart the recent rows are read back", len(E.SALLOC["buf"]) == len(db_rows(E)) > 5)
    reset(E); put(E, week(E)); E.SALLOC["cap"] = 5
    flush(E)
    ok("B the memory buffer is capped", len(E.SALLOC["buf"]) <= 5)


def func_src(name, src=None):
    src = src or open("wahome/engine.py").read()
    return re.search(r"^def %s\(.*?(?=^\S)" % re.escape(name), src, re.S | re.M).group(0)


def c_safe():
    reset(E); put(E, week(E))
    E.CFG["slate_alloc"] = False
    ok("C switch off: nothing computed, nothing written, no table",
       flush(E) == 0 and not E.SALLOC["buf"] and not E.store_rows("select name from sqlite_master where name='slate_alloc'"))
    E.CFG["slate_alloc"] = True; E.CFG["slate_plan"] = False
    ok("C slate plan off: no input, nothing written", flush(E) == 0 and not E.SALLOC["buf"])
    E.CFG["slate_plan"] = True
    real = E.own_hit_rate
    E.own_hit_rate = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        r = flush(E)
        ok("C an error inside is swallowed: returns 0, writes no row", r == 0 and not db_rows(E))
    finally:
        E.own_hit_rate = real
    real = E.fa_state
    E.fa_state = lambda: (_ for _ in ()).throw(RuntimeError("unreadable"))
    try:
        ok("C unreadable limits fall back to the defaults", E.REAL_LIMITS() == (E.FA["max_open"], 1.0))
    finally:
        E.fa_state = real
    reset(E); put(E, week(E))
    real = E.store_x
    E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
    try:
        ok("C a database failure is swallowed", flush(E) == 0)
    finally:
        E.store_x = real
    reset(E); put(E, week(E))
    E.SLATE_PLAN["buf"][(WK, "nfl", "junk")] = {"wk": WK, "league": "nfl", "key": "junk", "planned": 1, "bet_type": "single", "kick": "x"}
    try:
        flush(E); good = True
    except Exception:
        good = False
    ok("C a malformed plan row never raises", good)
    reset(E); put(E, week(E))
    real = E.salloc_flush
    E.salloc_flush = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("alloc broke"))
    for r in E.SLATE_PLAN["buf"].values():
        r["_d"] = 1                                                # changed rows are the ones the plan flush writes
    try:
        E._slate_flush(NOW, force=True)
        ok("C the slate plan flush still writes its rows when the allocator breaks", E.store_rows("select count(*) n from slate_plan")[0]["n"] > 0)
    finally:
        E.salloc_flush = real
    ok("C the real plan flush runs the allocator", "salloc_flush(now, held)" in func_src("_slate_flush"))
    reset(E); put(E, week(E))
    E._slate_flush(NOW, force=True)
    ok("C the real plan flush leaves the allocator rows behind", E.store_rows("select count(*) n from slate_alloc")[0]["n"] > 5)


def live_world(M):
    games(M, 6)
    g = {}
    for i in range(6):
        ev = ev_of(i)
        g[ev] = [{"event": ev, "ticker": f"{ev}-H{i}", "abbr": "H", "pick": f"Home{i}", "p": 0.55, "tie": False, "bid": 0.54, "exp": "",
                  "fair": 0.60, "src": "Pinnacle", "game": f"Away{i} at Home{i}"},
                 {"event": ev, "ticker": f"{ev}-A{i}", "abbr": "A", "pick": f"Away{i}", "p": 0.45, "tie": False, "bid": 0.40, "exp": "",
                  "fair": 0.40, "src": "Pinnacle", "game": f"Away{i} at Home{i}"}]
    cands = [M._cand("single", "nfl", [dict(g[ev_of(i)][0])], 0.60, 0.1, "w", price=0.55) for i in range(4)]
    for idx in ([4, 5], [0, 1, 2]):
        legs = [dict(g[ev_of(i)][0], fair=0.62, p=0.55) for i in idx]
        ch = 0.62 ** len(legs)
        cands.append(M._cand("combo", "nfl", legs, ch, 0.05, "w", pct=1.05, fair_mult=round(1 / ch, 3)))
    return g, cands


def guard_out(M):
    M.store_x("drop table if exists panel"); M.STORE["panel_ok"] = False; M._panel_table()
    M._fa_update(lambda s: s.update(lessons={"vals": {"share:nba": 0.2, "excl:nhl": 1.0}}))
    NBA, NHL, NFL = "KXNBAGAME-26NOV20LALBOS-LAL", "KXNHLGAME-26NOV20TORBOS-TOR", "KXNFLGAME-26DEC06G00XX-H0"
    gd = M.FaShareGuard(M.fa_state(), 30.0, M._panel_day(NOW), NOW)
    out = []
    for i, t in enumerate((NBA, NBA, NHL, NFL)):
        c = {"id": f"c{i}", "kind": "combo", "legs": [{"ticker": t}], "stake": 5.0}
        out.append(gd.why(c, 5.0))
        gd.take(c, 5.0)
    return json.dumps(out)


def d_live():
    reset(E)
    g, cands = live_world(E)
    ref_in = json.dumps(cands, sort_keys=True, default=str)
    pc = lambda: json.dumps(E.choose_panel(copy.deepcopy(cands), 60.0, 600.0), sort_keys=True, default=str)
    run = lambda sw, boom=False: (reset(E), E.CFG.update(slate_alloc=sw), E.slate_build("nfl", None, cands, g, now=NOW), E._slate_flush(NOW, force=True),
                                  {"panel": pc(), "guard": guard_out(E)})[-1]
    off = run(False)
    ok("D the shadow wrote nothing while off", not E.store_rows("select name from sqlite_master where name='slate_alloc'") or not E.store_rows("select 1 from slate_alloc"))
    on = run(True)
    ok("D the shadow wrote rows in this run", E.store_rows("select count(*) n from slate_alloc")[0]["n"] > 0)
    ok("D choose_panel returns byte-identical output with the shadow on and off", on["panel"] == off["panel"] and len(on["panel"]) > 20, on["panel"][:80])
    ok("D FaShareGuard decisions are byte-identical with the shadow on and off", on["guard"] == off["guard"] and "share" in on["guard"], on["guard"])
    ok("D the candidates the pass was handed are untouched", json.dumps(cands, sort_keys=True, default=str) == ref_in)
    real = E.salloc_pick
    E.salloc_pick = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        broken = run(True)
    finally:
        E.salloc_pick = real
    ok("D a broken allocator changes neither choose_panel nor the share guard", broken == on)


def e_source():
    src = open("wahome/engine.py").read()
    lo, hi = src.index("SALLOC = {"), src.index("# ---- paper shadows, part 1")
    block, outside = src[lo:hi], src[:lo] + src[hi:]
    ok("E the block has no network, sleep, order or sizing call",
       not any(w in block for w in ("requests.", "urlopen", "time.sleep", "kalshi_send", "buy_single", "choose_panel(", "FaShareGuard(", "_fa_update", "save_json(")))
    refs = [ln.strip()[:80] for ln in outside.splitlines() if re.search(r"SALLOC|salloc_|from slate_alloc|join slate_alloc", ln)]
    ok("E the only call outside the block is the one in the plan flush", len(refs) == 1 and "salloc_flush(now, held)" in refs[0], refs)
    ok("E choose_panel never mentions the allocator", "alloc" not in func_src("choose_panel", src))
    ok("E FaShareGuard never mentions the allocator", "alloc" not in src[src.index("class FaShareGuard"):src.index("class FaShareGuard") + 6000].split("\n\n\n")[0])
    ok("E the buy path never reads the table", not re.search(r"from slate_alloc|slate_alloc\b", func_src("panel_collect", src)))
    wsrc = open("wtest/combo_watcher.py").read() if os.path.exists("wtest/combo_watcher.py") else open(os.path.join(REPO, "watcher", "combo_watcher.py")).read()
    ok("E the switch is a default-on setting, shared and watcher-synced",
       E.CFG.get("slate_alloc") is True and "slate_alloc" in E.SHARED_KEYS and "slate_alloc" in E.WATCHER_SYNCED and wsrc.count('"slate_alloc"') >= 2)
    ok("E it is listed as measurement-only (no full-auto number depends on it)", any("Slate allocation" in n for n, w in E.FAL_NOT_WIRED))


MUT = (
    ("no EV filter", 'and c["ev"] > 0]', 'and c["ev"] > -1e9]'),
    ("no type cap", 'tcount[c["r"]["bet_type"]] < type_cap and', "True and"),
    ("no slot limit", "return (len(picked) < slots and", "return (True and"),
    ("no freeze", 'if old and (old.get("kick") or 0) <= now:', "if False:"),
    ("no database freeze", '"where coalesce(slate_alloc.kick, 0) > ?"', '"where ? > -1"'),
    ("no share cap", 'round(min(cap_s, 100.0 * capf * w[id(c)] / day_w[c["day"]]), 2)', 'round(100.0 * capf * w[id(c)] / day_w[c["day"]], 2)'),
    ("no coverage pass", "for g in games:   ", "for g in ():   "),
    ("input mutated", '    cost = float(r.get("cost") or 0)\n    if not 0 < cost < 1:', '    cost = float(r.get("cost") or 0)\n    r["chance"] = 0.99\n    if not 0 < cost < 1:'),
    ("switch ignored", 'return bool(shared_flag("slate_alloc", strict=True)) and', "return True and"),
    ("own results ignored", 'own_hit_rate(kind, int(r.get("n_legs") or 1), rs_bucket(1.0 / cost), code, prior=float(r.get("chance") or 0) or None)',
     '(float(r.get("chance") or 0), 0)'),
    ("per-game limit off", 'all(gcount[g] < SALLOC["per_game"] for g in c["gs"]))', "True)"),
    ("bought flips back", "bought=max(coalesce(slate_alloc.bought, 0), coalesce(excluded.bought, 0)), ", "bought=excluded.bought, "),
    ("result overwritten", "won=coalesce(slate_alloc.won, excluded.won) ", "won=excluded.won "),
)


def battery(M):
    got = {}
    try:
        reset(M); rws = week(M); before = copy.deepcopy(rws)
        pk, summ = M.salloc_pick("nfl", rws, 6, 1.0, NOW)
        by = {a["key"]: a for a in pk}
        got["filter"] = by["bad5"]["picked"] == 0
        got["input"] = rws == before
        got["pergame"] = by["t0"]["picked"] == 0
        got["share"] = all(a["share_pct"] <= M.SALLOC["max_share"] for a in pk if a["picked"]) and all(v <= 100.0 + 0.05 for v in day_sums(pk).values())
        got["slots"] = sum(a["picked"] for a in M.salloc_pick("nfl", rws, 2, 1.0, NOW)[0]) == 2
        got["cover"] = {ev_of(0), ev_of(3)} <= {g for a in M.salloc_pick("nfl", rws, 2, 1.0, NOW)[0] if a["picked"] for g in a["games"].split()}
        games(M, 6)
        mix = [prow(M, f"x{i}", "single", [i], 0.70, 0.50) for i in range(5)] + [prow(M, "cmb", "small", [0, 1], 0.40, 0.30)]
        got["mix"] = sum(1 for a in M.salloc_pick("nfl", mix, 4, 1.0, NOW)[0] if a["picked"] and a["bet_type"] == "single") <= 2
        M.RS_OWN["cells"][("single", 1, M.rs_bucket(1.0 / 0.55), "nfl")] = (1, 60)
        got["own"] = {a["key"]: a for a in M.salloc_pick("nfl", week(M), 6, 1.0, NOW)[0]}["s0"]["picked"] == 0
        M.RS_OWN["cells"].clear()
        # in-memory freeze: a buffered row whose game is under way is left as it was
        reset(M); put(M, week(M)); M.salloc_flush(NOW, None)
        M.SALLOC["buf"][(WK, "nfl", "s0")]["kick"] = NOW - 60
        M.SALLOC["buf"][(WK, "nfl", "s0")]["reason"] = "STALE"
        M._salloc_run(NOW, None)
        got["freeze"] = M.SALLOC["buf"][(WK, "nfl", "s0")]["reason"] == "STALE"
        # database freeze: a stale process cannot rewrite a game that has kicked off
        k0 = [r["kick"] for r in db_rows(M) if r["key"] == "s0"][0]
        M.SALLOC["buf"][(WK, "nfl", "s0")] = dict({c: None for c in M.SALLOC_COLS}, wk=WK, league="nfl", key="s0", ts=NOW, kick=k0,
                                                  bet_type="single", reason="STALE", _d=1)
        M.salloc_flush(k0 + 60, None)
        got["dbfreeze"] = [r["reason"] for r in db_rows(M) if r["key"] == "s0"][0] != "STALE"
        # bought and result only move one way, even from a stale process
        reset(M); put(M, week(M)); M.salloc_flush(NOW, None)
        t = [r for r in db_rows(M) if r["key"] == "p0"][0]["tickers"]
        M.salloc_flush(NOW, {frozenset(t.split())})
        M.SLATE_PLAN["buf"][(WK, "nfl", "p0")]["won"] = 1
        M.salloc_flush(NOW, {frozenset(t.split())})
        M.SLATE_PLAN["buf"][(WK, "nfl", "p0")]["won"] = None        # the plan no longer says: only the database remembers
        row = M.SALLOC["buf"][(WK, "nfl", "p0")]
        row.update(bought=0, won=None, reason="again", _d=1)
        M.salloc_flush(NOW, None)
        now_row = [r for r in db_rows(M) if r["key"] == "p0"][0]
        got["bought"] = now_row["bought"] == 1
        got["won"] = now_row["won"] == 1
        reset(M); put(M, week(M)); M.CFG["slate_alloc"] = False
        got["switch"] = M.salloc_flush(NOW, None) == 0 and not M.SALLOC["buf"]
    except Exception:
        got["crash"] = False
        got["why"] = traceback.format_exc().strip().splitlines()[-1]
    return got


def g_mutants():
    base = battery(E)
    ok("G the battery passes on the real code", base and all(v is True for v in base.values()), base)
    src = open("wahome/engine.py").read()
    for i, (name, old, new) in enumerate(MUT):
        if src.count(old) != 1:
            ok(f"G mutant '{name}' can be applied", False, src.count(old))
            continue
        p = os.path.join(tempfile.mkdtemp(), f"mut{i}.py")
        open(p, "w").write(src.replace(old, new))
        try:
            got = battery(load(p, f"M{i}"))
            ok(f"G mutant '{name}' is caught", not (got and all(v is True for v in got.values())), got)
        except Exception:
            ok(f"G mutant '{name}' is caught (it broke the engine)", True)


def f_report():
    spec = importlib.util.spec_from_file_location("AR", os.path.join(REPO, "tools", "slate_shadow_report.py"))
    R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "h.db")
    c = sqlite3.connect(p)
    cols = ("wk", "league", "key", "ts", "bet_type", "n_legs", "games", "tickers", "kick", "kick_day", "picked", "reason", "rank", "covers",
            "ev_c", "chance", "cost", "own_n", "share_pct", "games_n", "covered_n", "picks_n", "types_n", "bought", "won")
    c.execute("create table slate_alloc(%s)" % ",".join(cols))

    def ins(**kw):
        d = {k: None for k in cols}; d.update(kw)
        c.execute("insert into slate_alloc values(%s)" % ",".join("?" * len(cols)), tuple(d[k] for k in cols))
    for i in range(50):
        wk = "w%03d" % i
        ins(wk=wk, league="nfl", key="sum:" + wk, bet_type="summary", games_n=10, covered_n=8, kick=1000.0 + i)
        ins(wk=wk, league="nfl", key="a%d" % i, bet_type="single", games="GAME-%d" % i, kick=1000.0 + i, picked=1, cost=0.5, won=1, share_pct=10.0, bought=1 if i % 2 else 0)
        ins(wk=wk, league="nfl", key="b%d" % i, bet_type="small", games="GAME-b%d" % i, kick=1000.0 + i, picked=1, cost=0.3, won=1 if i % 3 else 0, share_pct=5.0, bought=0)
    c.commit(); c.close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--boot", "200"])
    out = buf.getvalue()
    ok("F the report runs and prints a RESULT line per league and a final one",
       rc == 0 and "RESULT slate_alloc league=nfl" in out and re.search(r"^RESULT slate_alloc nfl=\w+", out, re.M), out[-300:])
    ok("F counts, coverage and cents per contract are printed", "covered 400/500" in out and "cents per contract" in out and "shadow_c=+" in out, out[:500])
    ok("F no dollar sign anywhere", "$" not in out)
    ok("F cents per contract after fees: a win at 50 is +50, a loss at 30 is -30, unsettled or odd cost is nothing",
       abs(R.cents({"cost": 0.5, "won": 1}) - 50.0) < 1e-9 and abs(R.cents({"cost": 0.3, "won": 0}) + 30.0) < 1e-9
       and R.cents({"cost": 0.5, "won": None}) is None and R.cents({"cost": 1.2, "won": 1}) is None)
    ok("F 100 shadow clusters is enough for a verdict, not COLLECTING", "COLLECTING" not in re.findall(r"^RESULT slate_alloc nfl=\w+", out, re.M)[0])
    before = open(p, "rb").read()
    with contextlib.redirect_stdout(io.StringIO()):
        R.main(["--db", p, "--boot", "100"])
    ok("F the database file is unchanged by the report (read only)", open(p, "rb").read() == before)
    try:
        R.SR.connect(p).execute("create table z(x)"); ro = False
    except sqlite3.OperationalError:
        ro = True
    ok("F the connection is read only", ro)
    q = os.path.join(tmp, "empty.db"); sqlite3.connect(q).close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", q])
    ok("F a missing table says COLLECTING and does not crash", rc == 0 and "RESULT slate_alloc COLLECTING" in buf.getvalue())


for nm, fn in (("A", a_pick), ("B", b_store), ("C", c_safe), ("D", d_live), ("E", e_source), ("F", f_report), ("G", g_mutants)):
    section(nm, fn)
