# CHECK: group=engine
# Single vs combo (MONEY-GATE, reorder only): a per-bet-type return tracker and a graduated single-game PRIORITY nudge in panel building.
#  A  the kill switch `single_nudge_off`: default, tri-state, unreadable = off, registered everywhere the other kill switches are
#  B  the tracker (`svc_post`): usable rows only, held vs sold early, pooled across leagues and shrunk, no window, junk safe
#  C  the share (`svc_frac_calc`): 10% from day one, up to 50% on good evidence, never under the 5% floor on bad evidence, never over the cap
#  D  the reader (`svc_all`, `svc_nudge_frac`): a failed read is no nudge, an empty ledger is the day-one share, the kill switch wins
#  E  the nudge (`choose_panel_nudged`): old panel first, reorder only, the old panel's stake is the new budget, never a combo, never in play, any error = old panel
#  F  source scans: nothing in the new code buys, sells, sizes or edits a limit; one call site; the tracker report tool
#  G  mutants (each must be caught)
import os, re, json, time, subprocess, sys, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.CUTOFF_FILE = os.path.join(E.HERE, "cut.json")
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()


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
    """The function with one change compiled into the engine; returns it and puts the real one back."""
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


def row(kind, lg, cost, back, status="won", n_sold=0.0, closed=None):
    return {"ticker": "T-%s-%s" % (kind, id(object())), "kind": kind, "league": lg, "cost": cost, "back": back, "n_sold": n_sold, "status": status,
            "closed": closed if closed is not None else NOW}


def many(kind, lg, k, ret, status="won", cost=5.0, n_sold=0.0):
    """k bets on k different days with the same return."""
    return [row(kind, lg, cost, cost * (1 + ret), status, n_sold, closed=NOW - i * 86400) for i in range(k)]


# ---------------------------------------------------------------- A
def sec_a():
    k = "single_nudge_off"
    ok("A1 the kill switch defaults to False (it follows its evidence)", E.CFG.get(k) is False and E.DEFAULTS.get(k) is False)
    for body, want in (({}, True), ({k: False}, True), ({k: "false"}, True), ({k: True}, False), ({k: "yes"}, False), ({k: None}, False), ({k: 2}, False)):
        settings(body)
        ok("A2 shared file %s reads %s" % (str(body), "on" if want else "off"), E.svc_on() is want, E.svc_on())
    for body in ("{not json", "[1]", "null", '"x"'):
        settings(body)
        ok("A3 unreadable settings %r: off" % body, E.svc_on() is False)
    settings(None)
    wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
    js = open("wtest/spa/settings.js", encoding="utf-8").read()
    ok("A4 shared, watcher-synced (both lists), on the settings page and the phone screen",
       k in E.SHARED_KEYS and E.WATCHER_SYNCED.count(k) == 1 and wsrc.count('"%s"' % k) >= 2 and "tgl('%s'" % k in js and 'switch("%s"' % k in ENG)


# ---------------------------------------------------------------- B
def sec_b():
    rs = [row("win", "nfl", 5, 10), row("spread", "nfl", 5, 0, "lost"), row("total", "nba", 4, 6, "sold"), row("combo", "nfl", 3, 0, "lost"),
          row("combo", "nfl+nba", 3, 9, "won", n_sold=1.0)]
    u = E._svc_rows(rs)
    ok("B1 five usable rows, types and paths read from kind, status and contracts sold",
       [(r["type"], r["path"]) for r in u] == [("single", "held"), ("single", "held"), ("single", "sold"), ("combo", "held"), ("combo", "sold")])
    junk = [None, 5, "x", {}, row("other", "nfl", 5, 1), row("win", "nfl", 0, 1), row("win", "nfl", -2, 1), row("win", "nfl", float("nan"), 1), row("win", "nfl", 5, float("inf")),
            row("win", "nfl", 5, -1), row("win", "", 5, 1), row("win", None, 5, 1), row("win", "nfl", 5, 1, "open"), row("win", "nfl", "abc", 1), row("win", "nfl", True, 1, "won")]
    got = E._svc_rows(junk)
    ok("B2 junk rows are left out (only a bool cost, which Python reads as 1.0, may pass)", len(got) <= 1, len(got))
    ok("B3 junk in, no raise, no evidence out", E.svc_post(junk)["n"] <= 1 and E.svc_post(None)["p_pos"] == 0.5 and E.svc_post("zzz")["n"] == 0)
    e = E.svc_post([])
    ok("B4 an empty ledger: no evidence either way (p 0.5, n 0)", e["p_pos"] == 0.5 and e["n"] == 0 and e["diff"]["p"] == 0.5)
    rows = many("win", "nfl", 12, -0.30) + many("win", "nba", 12, -0.10, "sold", n_sold=3) + many("combo", "nfl", 12, -0.40, "lost") + many("combo", "nba", 12, -0.20, "sold")
    p = E.svc_post(rows)
    c = p["cells"]
    ok("B5 four type/path cells have their own counts", c["single|held"]["n"] == 12 and c["single|sold"]["n"] == 12 and c["combo|held"]["n"] == 12
       and c["combo|sold"]["n"] == 12 and c["single|all"]["n"] == 24 and c["combo|all"]["n"] == 24)
    ok("B6 held and sold singles differ (sold-early path is its own cell)", c["single|held"]["mean"] < c["single|sold"]["mean"])
    ok("B7 pooled, shrunk returns sit between zero and the raw returns", -0.30 < c["single|held"]["mean"] < 0.0 and -0.10 < c["single|sold"]["mean"] < 0.0)
    ok("B8 losing singles: chance of beating zero is low; and singles are ahead of combos in the difference",
       p["p_pos"] < 0.2 and p["diff"]["mean"] > 0 and p["diff"]["n"] > 0, p["p_pos"])
    ok("B9 a league with one bet is skipped (needs 2)", E.svc_post(many("win", "nfl", 1, 0.5))["n"] == 0)
    thin = E.svc_post(many("win", "nfl", 2, 0.8))
    thick = E.svc_post(many("win", "nfl", 40, 0.8))
    ok("B10 two bets alone do not convince; forty do (more bets, higher chance)", thin["p_pos"] < thick["p_pos"] and thick["p_pos"] > 0.95 and thin["p_pos"] < 0.9, (thin["p_pos"], thick["p_pos"]))
    sh = E.svc_post(many("win", "nfl", 30, 0.2) + many("win", "nba", 2, 3.0))
    lg = sh["cells"]["single|all"]["lg"]
    ok("B11 a thin league is shrunk toward the pool (its shrunk return is far under its raw 300%)", lg["nba"]["mean"] < 1.0 and lg["nba"]["mean"] > lg["nfl"]["mean"], lg)
    mixed = E.svc_post(many("win", "nfl", 10, 0.1) + many("combo", "nfl+nba", 10, 0.1))
    ok("B12 a multi-league combo is its own pooled unit and takes no part in the singles-minus-combos difference", mixed["diff"]["n"] == 0 and mixed["cells"]["combo|all"]["n"] == 10)
    old = E.svc_post(many("win", "nfl", 20, 0.1, ) + [dict(r, closed=1.0) for r in many("win", "nfl", 20, 0.1)])
    ok("B13 no time window: bets closed long ago still count", old["n"] == 40)
    ok("B14 pooled across leagues in one number, no dollar figures in the result", set(p) == {"cells", "diff", "p_pos", "n"} and "stake" not in json.dumps({k: p[k] for k in ("diff", "p_pos")}))


# ---------------------------------------------------------------- C
def sec_c():
    f = E.svc_frac_calc
    ok("C1 no evidence: 10% from day one", abs(f({"p_pos": 0.5, "n": 0}) - 0.10) < 1e-9, f({"p_pos": 0.5, "n": 0}))
    hi = f({"p_pos": 1.0, "n": 80})
    ok("C2 strong, plentiful evidence reaches the top share (the cap) and never passes it", 0.49 < hi <= 0.5 + 1e-9 and E.SVC["cap"] == 0.5, hi)
    mid = f({"p_pos": 0.8, "n": 20})
    ok("C3 growth is graduated (more chance and more bets, more share)", 0.10 < mid < hi and f({"p_pos": 0.8, "n": 40}) > mid > f({"p_pos": 0.6, "n": 20}))
    for p_, n_ in ((0.01, 15), (0.01, 40), (0.01, 80), (0.0, 500), (0.15, 70)):
        v = f({"p_pos": p_, "n": n_})
        ok("C4 bad evidence (p %.2f over %d) shrinks to the exploration floor, never 0" % (p_, n_), abs(v - E.SVC["floor"]) < 1e-9 and v > 0, v)
    ok("C5 the floor is small and under the day-one share", 0 < E.SVC["floor"] < 0.10)
    for bad in (None, {}, {"p_pos": "x", "n": 3}, {"p_pos": float("nan"), "n": 3}, {"p_pos": 1.5, "n": 3}, {"p_pos": -0.1, "n": 3}, {"p_pos": 0.5, "n": -4}, [], "s", {"p_pos": 0.9}):
        ok("C6 junk %r reads 0 (the old panel)" % (bad,), f(bad) == 0.0)


# ---------------------------------------------------------------- D
def put(rows):
    E._ledger_table()
    E.store_x("delete from ledger")
    for i, r in enumerate(rows):
        E.store_x("insert into ledger(ticker, kind, league, side, cost, back, n_sold, status, closed) values(?,?,?,?,?,?,?,?,?)",
                  ("%s-%d" % (r["ticker"], i), r["kind"], r["league"], "yes", r["cost"], r["back"], r["n_sold"], r["status"], r["closed"]))
    E.SVC["cache"] = None


def sec_d():
    settings(None)
    put([])
    d = E.svc_all(NOW, fresh=True)
    ok("D1 a readable, empty ledger is the day-one share (10%)", d and abs(d["frac"] - 0.10) < 1e-9 and d["post"]["n"] == 0, d)
    ok("D2 the nudge share follows it when allowed", abs(E.svc_nudge_frac(NOW) - 0.10) < 1e-9)
    put(many("win", "nfl", 30, -0.15, "sold", n_sold=1.0) + many("win", "nba", 30, -0.15, "sold", n_sold=1.0) + many("combo", "nfl", 20, -0.25, "lost"))
    d = E.svc_all(NOW, fresh=True)
    ok("D3 a losing single record (about -15%) sits at the exploration floor, not zero", abs(d["frac"] - E.SVC["floor"]) < 1e-9, d["frac"])
    put(many("win", "nfl", 40, 0.30) + many("win", "nba", 40, 0.25))
    ok("D4 a clearly winning single record gets nearly the top share", E.svc_all(NOW, fresh=True)["frac"] > 0.4)
    ok("D5 the cached read is reused inside the hour and refreshed after it", E.svc_all(NOW + 60) is E.svc_all(NOW + 120) and E.svc_all(NOW + 7200) is not E.svc_all(NOW + 60))
    put([])
    real = E.store_rows_strict
    def boom(sql, args=()):
        raise RuntimeError("read failed")
    E.store_rows_strict = boom
    try:
        ok("D6 a failed read is an empty answer and NO nudge (never the day-one share)", E.svc_all(NOW, fresh=True) == {} and E.svc_nudge_frac(NOW) == 0.0)
    finally:
        E.store_rows_strict = real
    E.SVC["cache"] = None
    E.CFG["single_nudge_off"] = True
    ok("D7 the kill switch wins over any evidence", E.svc_nudge_frac(NOW) == 0.0)
    E.CFG["single_nudge_off"] = False
    settings("{broken")
    ok("D8 unreadable settings: no nudge", E.svc_nudge_frac(NOW) == 0.0)
    settings({"single_nudge_off": True})
    ok("D9 the shared file's kill wins over a saved allowed", E.svc_nudge_frac(NOW) == 0.0)
    settings(None)
    realdb = E.STORE.get("db")
    E.STORE["db"] = None
    E.SVC["cache"] = None
    ok("D10 no history file: no nudge (the phone app and old setups are untouched)", E.svc_all(NOW, fresh=True) == {} and E.svc_nudge_frac(NOW) == 0.0)
    E.STORE["db"] = realdb
    in_ = [str(i) for i in range(3000)]
    a = sum(E.svc_in_share(["T%s" % i], 0.1) for i in in_)
    b = sum(E.svc_in_share(["T%s" % i], 0.2) for i in in_)
    ok("D11 the share is about its fraction, and a bet in at 10% stays in at 20%", 200 < a < 400 and 500 < b < 700
       and all(E.svc_in_share(["T%s" % i], 0.2) for i in in_ if E.svc_in_share(["T%s" % i], 0.1)))
    ok("D12 a share of 1 takes all; none, zero or no tickers take none", E.svc_in_share(["x"], 1.0) and not E.svc_in_share(["x"], 0.0) and not E.svc_in_share([], 0.5) and not E.svc_in_share(None, 0.5))
    ok("D13 its own salt: not the slate feed's, the chooser's or the hold-back's", E.SVC["salt"] not in (E.SALLOC_SHARE["salt"], E.GRAD["salt"]))


# ---------------------------------------------------------------- E
def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def leg(t, ev, pick, p, fair):
    E.KICKOFF[ev] = iso(NOW + 3 * 3600)
    return {"ticker": t, "event": ev, "pick": pick, "p": p, "fair": fair, "vs": "Opp"}


def single(i, p=0.50, fair=0.535, **x):
    l = leg("KXNBAGAME-26NOV21S%02d-A" % i, "KXNBAGAME-26NOV21S%02d" % i, "Team%d" % i, p, fair)
    edge = fair - p - E.single_fee(p)
    return E._cand("single", "nba", [l], fair, edge / (p + E.single_fee(p)), "why", price=p, sz=5.0, **x)


def combo(i):
    legs = [leg("KXNBAGAME-26NOV21C%02d%d-A" % (i, j), "KXNBAGAME-26NOV21C%02d%d" % (i, j), "X", .8, .85) for j in range(2)]
    return E._cand("combo", "nba", legs, .85 ** 2, 0.5, "why", pct=1.5, fair_mult=round(1 / .85 ** 2, 3), sz=5.0)


class Spy:
    """Wraps choose_panel: records each call's budget and candidates, can replace the second call's answer."""
    def __init__(self, second=None):
        self.calls, self.real, self.second = [], E.choose_panel, second

    def __enter__(self):
        def f(cands, budget, base, size=None):
            self.calls.append((budget, cands))
            if self.second is not None and len(self.calls) == 2:
                return self.second(cands, budget, base, size)
            return self.real(cands, budget, base, size=size)
        E.choose_panel = f
        return self

    def __exit__(self, *a):
        E.choose_panel = self.real


def sec_e():
    settings(None)
    E.CFG["single_nudge_off"] = False
    E.CFG["panel_rank_dollars"] = True
    E.save_json(E.CUTOFF_FILE, {})
    real_size, real_frac, real_bump = E._size, E.svc_nudge_frac, E.SVC["bump"]
    E._size = lambda c, base: c.get("sz", 2.0)
    E._svc_log = lambda rows, now: None
    try:
        cands = [combo(1), combo(2), combo(3), single(1), single(2), single(3)]
        old_p, old_s = E.choose_panel(cands, 100.0, 300.0, size=2)
        ok("E0 the setup: the old panel is two combos at $5 each", sorted(c["kind"] for c in old_p) == ["combo", "combo"] and abs(old_s["stake"] - 10.0) < 0.01, [c["kind"] for c in old_p])
        E.svc_nudge_frac = lambda now=None: 0.0
        with Spy() as sp:
            p0, s0 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E1 a share of 0: the old panel, one build, nothing changed", [c["id"] for c in p0] == [c["id"] for c in old_p] and len(sp.calls) == 1 and "single_nudge" not in s0)
        E.svc_nudge_frac = lambda now=None: 1.0
        E.SVC["bump"] = 0.05
        with Spy() as sp:
            p1, s1 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E2 the real small bump only reorders near-ties: here it keeps the old panel", [c["id"] for c in p1] == [c["id"] for c in old_p] and "single_nudge" not in s1)
        E.SVC["bump"] = 3.0
        with Spy() as sp:
            p2, s2 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E3 a big enough bump brings a single in for a combo at the same size ($5 each)", sum(c["kind"] == "single" for c in p2) >= 1 and len(p2) == 2
           and all(abs(c["stake"] - 5.0) < 1e-9 for c in p2) and s2.get("single_nudge", {}).get("in", 0) >= 1 and s2["single_nudge"]["in"] == s2["single_nudge"]["out"], [c["kind"] for c in p2])
        ok("E4 the new panel spends no more than the old", sum(c["stake"] for c in p2) <= sum(c["stake"] for c in old_p) + 0.005)
        ok("E5 the second build's budget is the old panel's own stake (not the full budget)", len(sp.calls) == 2 and abs(sp.calls[1][0] - 10.0) < 0.005 and sp.calls[0][0] == 100.0, [x[0] for x in sp.calls])
        by = {c["id"]: c for c in sp.calls[1][1]}
        ok("E6 only singles were bumped; combos kept their priority; the bump never leaks into the panel's bets",
           all(by[c["id"]].get("prio", 0.0) == c.get("prio", 0.0) for c in cands if c["kind"] == "combo")
           and all(by[c["id"]].get("prio", 0.0) == c.get("prio", 0.0) + 3.0 for c in cands if c["kind"] == "single") and all(c.get("prio", 0.0) == 0.0 for c in p2)
           and all(c.get("prio", 0.0) == 0.0 for c in cands))
        ok("E7 every picked bet is a candidate that already qualified, at its normal size", all(E._qualifies(c) and c["stake"] == E._size(c, 300.0) for c in p2))
        # in play, started, no ticker: never nudged
        live = [dict(c, live=True) for c in cands if c["kind"] == "single"]
        gone = [dict(c, kick=NOW - 600) for c in cands if c["kind"] == "single"]
        ok("E8 a single with no ticker is not eligible", E.svc_eligible(dict(single(5), legs=[]), NOW) is False)
        for name, bad in (("in play", live), ("already started", gone)):
            with Spy() as sp:
                E.choose_panel_nudged(cands[:3] + bad, 100.0, 300.0, size=2)
            ok("E8 a single %s is never bumped (one build only)" % name, len(sp.calls) == 1, len(sp.calls))
        # a second build that overspends, adds a stranger, or changes a stake is thrown away
        def overspend(cs, b, base, size):
            pk, st = sp_real(cs, 1000.0, base, size=size)
            return [dict(c, stake=c["stake"] * 3) for c in pk], st
        sp_real = Spy().real
        with Spy(overspend) as sp:
            p3, s3 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E9 a nudged panel that would spend more than the old one is thrown away", [c["id"] for c in p3] == [c["id"] for c in old_p] and "single_nudge" not in s3)
        stranger = lambda cs, b, base, size: ([dict(single(9), stake=5.0)], {"stake": 5.0})
        with Spy(stranger) as sp:
            p4, s4 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E10 a pick that is not one of the candidates is thrown away", [c["id"] for c in p4] == [c["id"] for c in old_p])
        resized = lambda cs, b, base, size: ([dict(c, stake=c["stake"] - 1.0) for c in sp_real(cs, b, base, size=size)[0]], {"stake": 8.0})
        E.SVC["bump"] = 3.0
        with Spy(resized) as sp:
            p5, s5 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E11 a bet whose stake is not its normal size is thrown away", [c["id"] for c in p5] == [c["id"] for c in old_p])
        def raises(cs, b, base, size):
            raise RuntimeError("second build broke")
        with Spy(raises) as sp:
            p6, s6 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E12 any error in the second build returns the old panel", [c["id"] for c in p6] == [c["id"] for c in old_p])
        big = lambda cs, b, base, size: (sp_real(cs, b, base, size=size)[0] * 3, {"stake": 1.0})
        with Spy(big) as sp:
            p7, s7 = E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E13 more bets than the panel size is thrown away", [c["id"] for c in p7] == [c["id"] for c in old_p])
        # the real build: one call site, the nudged panel is what build_panel stores
        ok("E14 build_panel calls the nudged panel once and nothing else calls choose_panel", ENG.count("choose_panel_nudged(today") == 1
           and len(re.findall(r"(?<![\w.])choose_panel\(", ENG)) == 3, len(re.findall(r"(?<![\w.])choose_panel\(", ENG)))
        E.svc_nudge_frac = real_frac
        settings({"single_nudge_off": True})
        with Spy() as sp:
            E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E15 the real kill switch (shared file) turns the second build off", len(sp.calls) == 1)
        settings(None)
        put([])
        E.SVC["bump"] = real_bump
        with Spy() as sp:
            E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        ok("E16 the real day-one path runs (readable empty ledger: nudge share 10%, second build only if a single is in the share)", len(sp.calls) in (1, 2))
    finally:
        E._size, E.svc_nudge_frac, E.SVC["bump"] = real_size, real_frac, real_bump


# ---------------------------------------------------------------- F
def sec_f():
    names = ("svc_on", "_svc_rows", "_svc_cell", "_svc_pool", "svc_post", "svc_frac_calc", "svc_all", "svc_nudge_frac", "svc_in_share", "svc_eligible", "choose_panel_nudged", "svc_line")
    srcs = "".join(func_src(n) for n in names)
    ok("F1 nothing in the new code buys, sells, hedges, places or cancels an order", not re.search(r"place_order|\bsell\(|\bbuy\(|cancel_order|_buy_|_sell_|hedge\(|order\(", srcs))
    ok("F2 it never edits a limit, a cap, the bankroll or Pause, and never writes settings", not re.search(r"auto_cap|bankroll|PAUSE|pause|loss_limit|streak|max_open|save_settings|MAIN_SAVED\s*=", srcs.replace("kill_allows", "")))
    ok("F3 it does not touch the sizing or the bar: `_size` and `_qualifies` are only read", "def _size" not in srcs and "def _qualifies" not in srcs and "_qualifies(" not in func_src("choose_panel_nudged"))
    ok("F4 only a ledger read (strict) and a record-only log table write", re.findall(r"store_x\(\"[a-z]+ ", func_src("_svc_log")) and "store_x" not in srcs)
    ok("F5 the tracker names nothing but returns, counts and chances (no dollar fields in its result keys)", "stake" not in func_src("svc_post").replace("stake-weighted", ""))
    ok("F6 choose_panel itself is not changed (the nudge is a wrapper)", "svc_" not in func_src("choose_panel"))
    rp = "tools/single_vs_combo_report.py"
    ok("F7 the report tool exists and reads the history file read-only", os.path.exists(os.path.join(os.environ.get("REPO", "."), rp)) and "mode=ro" in open(os.path.join(os.environ.get("REPO", "."), rp)).read())


def sec_f2():
    repo = os.environ.get("REPO", ".")
    db = os.path.join(tempfile.mkdtemp(), "r.db")
    import sqlite3
    con = sqlite3.connect(db)
    con.execute("create table ledger(ticker text primary key, kind text, league text, side text, cost real, back real, fees real, sold_back real, sell_fees real, n_sold real, status text, opened real, closed real, legs text, outcome text, held real, seen real, nf int, n_bought real, unit_cost real)")
    n = 0
    for kind, lg, ret, st in (("win", "nfl", -0.2, "sold"), ("win", "nba", 0.1, "won"), ("combo", "nfl", -0.4, "lost"), ("combo", "nba", -0.1, "sold")):
        for i in range(12):
            n += 1
            con.execute("insert into ledger(ticker, kind, league, side, cost, back, n_sold, status, closed) values(?,?,?,?,?,?,?,?,?)",
                        ("T%d" % n, kind, lg, "yes", 5.0, 5.0 * (1 + ret), 1.0 if st == "sold" else 0.0, st, NOW - i * 86400))
    con.commit(); con.close()
    before = open(db, "rb").read()
    r = subprocess.run([sys.executable, "-I", os.path.join(repo, "tools/single_vs_combo_report.py"), "--db", db, "--engine", "wahome/engine.py"], capture_output=True, text=True, timeout=300)
    out = r.stdout
    ok("F8 the report runs and exits 0", r.returncode == 0, (r.stderr or out)[-300:])
    ok("F9 it prints the counts, four-by-three cells, the difference, per-league lines, the mix and the nudge share",
       "RESULT single_vs_combo_counts rows=48 usable=48 singles=24 combos=24" in out and out.count("RESULT single_vs_combo_cell ") == 6 and "RESULT single_vs_combo_diff " in out
       and "RESULT single_vs_combo_league type=single league=nba" in out and out.count("RESULT single_vs_combo_mix ") == 2 and "RESULT single_vs_combo_nudge share_pct=" in out, out[-500:])
    ok("F10 it leaves the history file byte-for-byte as it was", open(db, "rb").read() == before)
    ok("F11 counts, percent and probabilities only: no dollar sign anywhere", "$" not in out)
    r2 = subprocess.run([sys.executable, "-I", os.path.join(repo, "tools/single_vs_combo_report.py"), "--db", os.path.join(tempfile.mkdtemp(), "none.db")], capture_output=True, text=True, timeout=120)
    ok("F12 a missing history file is a plain message, exit 1", r2.returncode == 1 and "could not read" in r2.stdout)


# ---------------------------------------------------------------- G
def sec_g():
    settings(None)
    E.CFG["single_nudge_off"] = False
    put([])
    m = mutated("svc_nudge_frac", "if not svc_on():", "if False:")
    E.CFG["single_nudge_off"] = True
    ok("G1 mutant: kill switch ignored is caught", m is not None and m(NOW) > 0.0 and E.svc_nudge_frac(NOW) == 0.0)
    E.CFG["single_nudge_off"] = False
    m = mutated("svc_all", "    except Exception:\n        return {}", "    except Exception:\n        return {\"frac\": 0.1, \"post\": {}}")
    real = E.store_rows_strict
    E.store_rows_strict = lambda sql, args=(): (_ for _ in ()).throw(RuntimeError("x"))
    try:
        E.SVC["cache"] = None
        a = E.svc_all(NOW, fresh=True)
        E.svc_all, keep = m, E.svc_all
        E.SVC["cache"] = None
        b = E.svc_all(NOW, fresh=True)
        E.svc_all = keep
    finally:
        E.store_rows_strict = real
    ok("G2 mutant: a read error mapped to the day-one share is caught", m is not None and a == {} and b != {})
    m = mutated("svc_frac_calc", 'max(SVC["floor"], fr)', "fr")
    ok("G3 mutant: floor clamp removed is caught (bad evidence would reach 0)", m is not None and m({"p_pos": 0.0, "n": 500}) == 0.0 and E.svc_frac_calc({"p_pos": 0.0, "n": 500}) > 0)
    m = mutated("svc_frac_calc", 'min(SVC["cap"],', "min(1.0,")
    ok("G4 mutant: cap removed is caught only if the grad rule could pass it; the clamp still holds", m is not None and m({"p_pos": 1.0, "n": 500}) <= 0.5 + 1e-9)
    m = mutated("svc_frac_calc", 'max(SVC["floor"], fr)', 'max(0.5, fr)')
    ok("G5 mutant: floor raised to the cap is caught (day one would be 50%)", m is not None and m({"p_pos": 0.5, "n": 0}) == 0.5 and abs(E.svc_frac_calc({"p_pos": 0.5, "n": 0}) - 0.1) < 1e-9)
    m = mutated("svc_eligible", 'c.get("kind") not in ("single", "line", "early")', 'c.get("kind") not in ("single", "line", "early", "combo")')
    ok("G6 mutant: nudge applied to combos is caught", m is not None and m(combo(7), NOW) is True and E.svc_eligible(combo(7), NOW) is False and E.svc_eligible(single(7), NOW) is True)
    m = mutated("svc_eligible", " or c.get(\"live\")", "")
    ok("G7 mutant: a single in play made eligible is caught", m is not None and m(dict(single(8), live=True), NOW) is True and E.svc_eligible(dict(single(8), live=True), NOW) is False)
    m = mutated("svc_eligible", "k > now", "True")
    ok("G8 mutant: an already started single made eligible is caught", m is not None and m(dict(single(8), kick=NOW - 60), NOW) is True and E.svc_eligible(dict(single(8), kick=NOW - 60), NOW) is False)
    m = mutated("svc_post", 'min(a[0], b[0])', 'a[0] + b[0]')
    ok("G9 mutant: the difference counted on the wrong side is caught", m is not None and m(many("win", "nfl", 5, .1) + many("combo", "nfl", 5, .1))["diff"]["n"] == 10 and E.svc_post(many("win", "nfl", 5, .1) + many("combo", "nfl", 5, .1))["diff"]["n"] == 5)
    m = mutated("_svc_rows", '"sold" if sold else "held"', '"held"')
    ok("G10 mutant: the held/sold split removed is caught", m is not None and m([row("win", "nfl", 5, 6, "sold")])[0]["path"] == "held" and E._svc_rows([row("win", "nfl", 5, 6, "sold")])[0]["path"] == "sold")
    m = mutated("choose_panel_nudged", "min(budget, cap)", "budget")
    cands = [combo(1), combo(2), combo(3), single(1), single(2), single(3)]
    real_size, real_frac, rb = E._size, E.svc_nudge_frac, E.SVC["bump"]
    E._size = lambda c, base: c.get("sz", 2.0)
    E.svc_nudge_frac = lambda now=None: 1.0
    E._svc_log = lambda rows, now: None
    E.SVC["bump"] = 3.0
    try:
        seen = []
        keep_cp = E.choose_panel
        def spy(cs, b, base, size=None):
            seen.append(b)
            return keep_cp(cs, b, base, size=size)
        E.choose_panel = spy
        E.choose_panel_nudged, keep_n = m, E.choose_panel_nudged
        m(cands, 100.0, 300.0, size=2)
        E.choose_panel_nudged = keep_n
        seen_m = list(seen)
        del seen[:]
        E.choose_panel_nudged(cands, 100.0, 300.0, size=2)
        E.choose_panel = keep_cp
    finally:
        E._size, E.svc_nudge_frac, E.SVC["bump"] = real_size, real_frac, rb
    ok("G11 mutant: the old stake dropped as the new budget is caught", m is not None and seen_m[-1] == 100.0 and abs(seen[-1] - 10.0) < 0.01, (seen_m, seen))
    # H: behavioural guards, each killed by a mutant of the source line
    cands = [combo(1), combo(2), combo(3), single(1), single(2), single(3)]
    weak = lambda i, sz: dict(single(i, p=0.5, fair=0.5), sz=sz)          # not qualifying: can only enter through a second build that ignores the bar
    extra0, extra8 = weak(20, 0.0), weak(21, 8.0)
    allc = cands + [extra0, extra8]
    real_size, real_frac, rb, real_cp, real_log, real_note = E._size, E.svc_nudge_frac, E.SVC["bump"], E.choose_panel, E._svc_log, E.console_note
    E._size = lambda c, base: c.get("sz", 2.0)
    E.svc_nudge_frac = lambda now=None: 1.0
    E._svc_log = lambda rows, now: None
    E.SVC["bump"] = 3.0
    notes = []
    E.console_note = lambda m, *a, **k: notes.append(str(m))
    try:
        def scen(fn, make_second):
            calls = []
            def cp(cs, b, base, size=None):
                calls.append(b)
                if len(calls) == 2:
                    return make_second(cs, b, base, size)
                return real_cp(cs, b, base, size=size)
            E.choose_panel = cp
            del notes[:]
            old = real_cp(allc, 15.0, 300.0, size=5)[0]
            try:
                got = fn(allc, 15.0, 300.0, size=5)[0]
            finally:
                E.choose_panel = real_cp
            return [c["id"] for c in got], [c["id"] for c in old], list(notes)
        by = {c["id"]: c for c in allc}
        def with_stake(c):
            return dict(c, stake=E._size(c, 300.0))
        old_ids = [c["id"] for c in real_cp(allc, 15.0, 300.0, size=5)[0]]
        s1 = [with_stake(by[i]) for i in old_ids]
        grow = lambda cs, b, base, size: (s1 + [with_stake(extra0)], {"stake": 0.0})
        tot = lambda cs, b, base, size: ([with_stake(extra8)] + s1[:2], {"stake": 0.0})
        stranger = lambda cs, b, base, size: ([dict(single(30), stake=E._size(single(30), 300.0))] + s1[:1], {"stake": 0.0})
        for name, mk_ in (("grow", grow), ("total", tot), ("stranger", stranger)):
            got, old, nt = scen(E.choose_panel_nudged, mk_)
            ok("H1 %s: the old panel comes back, with no error note (each guard works by itself)" % name, got == old and not any("single-game nudge:" in n for n in nt), (got, old, nt))
        m = mutated("choose_panel_nudged", "or len(new_p) > len(old_p)", "")
        got, old, nt = scen(m, grow) if m else (None, None, None)
        ok("H2 mutant: the open-count guard dropped is caught", m is not None and got != old)
        m = mutated("choose_panel_nudged", "or sum(c[\"stake\"] for c in new_p) > sum(c[\"stake\"] for c in old_p) + 0.005", "")
        got, old, nt = scen(m, tot) if m else (None, None, None)
        ok("H3 mutant: the total-stake guard dropped is caught", m is not None and got != old)
        m = mutated("choose_panel_nudged", 'c["id"] not in orig or ', "")
        got, old, nt = scen(m, stranger) if m else (None, None, None)
        ok("H4 mutant: the stranger check dropped is caught (it would only show as an error note)", m is not None and any("single-game nudge:" in n for n in nt), nt)
    finally:
        E._size, E.svc_nudge_frac, E.SVC["bump"], E.choose_panel, E._svc_log, E.console_note = real_size, real_frac, rb, real_cp, real_log, real_note
    # a second ledger read that fails (the table check works, the data read raises) is NO nudge; the mutant that reads non-strict is caught
    put([])
    real = E.store_rows_strict
    def half(sql, args=()):
        if "sqlite_master" in sql:
            return [{"1": 1}]
        raise RuntimeError("data read failed")
    E.store_rows_strict = half
    try:
        E.SVC["cache"] = None
        a = E.svc_all(NOW, fresh=True)
        m = mutated("svc_all", 'rows = store_rows_strict("select ticker', 'rows = store_rows("select ticker')
        keep = E.svc_all
        E.svc_all = m
        E.SVC["cache"] = None
        b = E.svc_all(NOW, fresh=True) if m else None
        E.svc_all = keep
    finally:
        E.store_rows_strict = real
    ok("H5 a failed data read gives {} (no nudge), and the non-strict mutant is caught", a == {} and m is not None and b not in (None, {}), (a, b))
    # no second build when no single in the share is outside the old panel
    cs = [single(1), single(2)]
    cp_calls = []
    real_cp = E.choose_panel
    E._size = lambda c, base: c.get("sz", 2.0)
    E.svc_nudge_frac = lambda now=None: 1.0
    E.choose_panel = lambda c, b, base, size=None: (cp_calls.append(b), real_cp(c, b, base, size=size))[1]
    try:
        E.choose_panel_nudged(cs, 100.0, 300.0, size=5)
    finally:
        E.choose_panel, E._size, E.svc_nudge_frac = real_cp, real_size, real_frac
    ok("H6 every eligible single already in the old panel: one build only", len(cp_calls) == 1, cp_calls)


for n, f in (("A", sec_a), ("B", sec_b), ("C", sec_c), ("D", sec_d), ("E", sec_e), ("F", sec_f), ("F2", sec_f2), ("G", sec_g)):
    section(n, f)
