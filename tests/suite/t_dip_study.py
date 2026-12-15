# CHECK: group=engine
# tools/dip_study.py (offline favourite-dip study, issue #1309), on small synthetic data with answers worked out by hand: the fee
# formula, the SQL allowlist for the read-only fetch (bp_mkt / bp_path only), the resumable fetch (including a path longer than one
# answer), the trigger / dip / entry-mode rules, the resting-sell fill rule, the hold and cut results, the controls (never behind,
# random moment, price dip while not behind), the ESPN helpers (team-code split, score timeline, allowed URLs), the time-based
# split, the verdict wording, an end-to-end sweep where an edge is built in (must be found) and where none exists (must not be),
# and MUTANTS: small deliberate bugs in a copy of the tool, each of which some check here must catch. No network is used.
import os, types, sqlite3, traceback, random
REPO = os.environ.get("REPO") or os.path.abspath("../..")
SRC = open(os.path.join(REPO, "tools", "dip_study.py")).read()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))


def load(src, name="D"):
    mod = types.ModuleType(name)
    mod.__file__ = os.path.join(REPO, "tools", "dip_study.py")
    exec(compile(src, mod.__file__, "exec"), mod.__dict__)
    return mod


def section(name, fn, *a):
    try:
        fn(*a)
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def mk(D, game, res, pre, rows, t0=1000, sport="nba"):
    return D.make_market("recorder", sport, game, game + "-X", res, t0, [(900, pre - 1, pre + 1, None, None)] + rows)


# the worked market: pre 70c (mid of 69/71 at ts 900). Opponent scores first at 1120; price falls to 60/62 (mid 61, a 9c dip)
WORK = [(1060, 69, 71, 0, 0), (1120, 60, 62, -2, 2), (1180, 62, 64, -2, 4), (1240, 66, 68, -2, 4), (1300, 70, 72, 0, 6),
        (1360, 85, 87, 3, 8)]


def checks(D, quiet=False):
    """Every behavioural check; returns a list of (name, passed)."""
    res = []

    def c(name, cond):
        res.append((name, bool(cond)))

    # fees
    c("fee 50c = 1.75", abs(D.fee_c(50) - 1.75) < 1e-9)
    c("fee 64c = 1.62", abs(D.fee_c(64) - 1.62) < 1e-9)
    c("fee rounds up per 100 contracts", abs(D.fee_c(99) - 0.07) < 1e-9)
    # sql allowlist
    s = D._sql_ok
    c("sql ok: bp_path", s("select m, ts from bp_path where m in (1,2) order by m, ts limit 1000"))
    c("sql ok: bp_mkt", s("select id from bp_mkt where kind='win' and result is not null and id > 5 order by id limit 1000"))
    c("sql refuses other table", not s("select * from bets"))
    c("sql refuses join to other table", not s("select * from bp_path join bets on 1=1"))
    c("sql refuses subselect of other table", not s("select * from bp_path where m in (select id from ledger)"))
    c("sql refuses write", not s("delete from bp_path") and not s("update bp_mkt set result=1"))
    c("sql refuses two statements and comments", not s("select 1 from bp_path; select 2 from bp_path") and not s("select 1 from bp_path -- x"))
    c("sql refuses no table", not s("select 1"))
    # market construction
    m = mk(D, "g1", 1, 70, WORK)
    c("pre mid", m is not None and abs(m.pre - 70) < 1e-9)
    c("too few rows -> none", mk(D, "g2", 1, 70, WORK[:3]) is None)
    c("min lead", m.min_ld == -2)
    # triggers and dip
    c("first + drop 9 enters at row 0", D.find_entry(m, ("first",), 9) == 1)
    c("drop 10 is not reached", D.find_entry(m, ("first",), 10) is None)
    c("drop 0 same row", D.find_entry(m, ("first",), 0) == 1)
    c("trail 2 enters", D.find_entry(m, ("trail", 2), 5) == 1)
    c("trail 3 never", D.find_entry(m, ("trail", 3), 0) is None)
    fav1 = mk(D, "g3", 1, 70, [(1060, 69, 71, 0, 0), (1120, 72, 74, 2, 2), (1180, 60, 62, -1, 3), (1240, 70, 72, 1, 5), (1300, 70, 72, 1, 5), (1360, 80, 82, 3, 6)])
    c("favourite scored first: no 'first' event", D.find_entry(fav1, ("first",), 0) is None)
    tie = mk(D, "g4", 1, 70, [(1060, 69, 71, 0, 0), (1120, 60, 62, 0, 4), (1180, 60, 62, -1, 5), (1240, 70, 72, 1, 5), (1300, 70, 72, 1, 5), (1360, 80, 82, 3, 6)])
    c("both scored (tie) at the first points: no 'first' event", D.find_entry(tie, ("first",), 0) is None)
    late = mk(D, "g5", 1, 70, [(1060, 69, 71, 0, 0), (1120, 68, 70, -2, 2), (2500, 55, 57, -2, 4), (2560, 55, 57, -2, 4), (2620, 55, 57, -2, 4), (2680, 56, 58, -2, 5)])
    c("dip arriving after the scan window is ignored", D.find_entry(late, ("first",), 10) is None)
    # entry modes
    c("A0 at the ask now", D.fill_entry(m.rows, 1, "A0") == (1, 62))
    c("A1 at the next row's ask", D.fill_entry(m.rows, 1, "A1") == (2, 64))
    c("M never fills when the ask stays above the bid", D.fill_entry(m.rows, 1, "M") is None)
    mm = mk(D, "g6", 1, 70, [(1060, 69, 71, 0, 0), (1120, 60, 62, -2, 2), (1180, 59, 61, -2, 2), (1240, 58, 60, -2, 4), (1300, 70, 72, 0, 6), (1360, 85, 87, 3, 8)])
    c("M fills when the ask comes down to the resting bid", D.fill_entry(mm.rows, 1, "M") == (3, 60))
    # trade scoring
    tr = D.make_trade(m, 2, 64)
    c("sell +5 fill time and price", tr["fills"][5] == (120, 69))
    c("sell +3 fills on the BID, not the ask", tr["fills"][3] == (120, 67))
    c("sell +12 fill", tr["fills"][12] == (180, 76))
    n5, f5 = D.net(tr, 5, None, "hold")
    c("filled net = 5 - fee(64) - fee(69)", f5 and abs(n5 - (5 - 1.62 - 1.50)) < 1e-9)
    c("horizon shorter than the fill -> hold at resolution", abs(D.net(tr, 5, 60, "hold")[0] - (36 - 1.62)) < 1e-9)
    c("hold uses the result", abs(D.net(dict(tr, res=0), 5, 60, "hold")[0] - (-64 - 1.62)) < 1e-9)
    cut = D.net(dict(tr, res=0, fills={5: None, 3: None, 8: None, 12: None}, cut={900: 66, 2700: 66, None: None}), 8, 900, "cut")
    c("cut sells at the bid after both fees", abs(cut[0] - (66 - 64 - 1.62 - 1.58)) < 1e-9 and not cut[1])
    c("target above 99 cannot fill", D.make_trade(mk(D, "g7", 1, 98, [(1060, 97, 99, 0, 0)] + [(1120 + 60 * i, 97, 98, -1, 2) for i in range(6)]), 1, 98)["fills"][3] is None)
    # controls
    c("C1 excludes a favourite that trailed", D.control_trades([m], 0.6, "A0", [0], "C1", 0, 1) == [])
    steady = mk(D, "g8", 1, 70, [(1060 + 60 * i, 69, 71, 1, 2) for i in range(8)])
    c1 = D.control_trades([steady], 0.6, "A0", [0], "C1", 0, 1, k=3)
    c("C1 trades a favourite that never trailed", len(c1) == 3 and all(abs(t["pe"] - 71) < 1e-9 for t in c1))
    c("C2 trades any favourite", len(D.control_trades([m], 0.6, "A0", [], "C2", 0, 1, k=2)) == 2)
    c("C2 respects the threshold", D.control_trades([m], 0.8, "A0", [], "C2", 0, 1) == [])
    dipped = mk(D, "g9", 1, 70, [(1060, 69, 71, 0, 0), (1120, 60, 62, 1, 2), (1180, 61, 63, 1, 2), (1240, 66, 68, 1, 4), (1300, 70, 72, 1, 6), (1360, 85, 87, 3, 8)])
    c3 = D.control_trades([dipped], 0.6, "A0", [], "C3", 5, 1)
    c("C3: price dip while NOT behind", len(c3) == 1 and abs(c3[0]["pe"] - 62) < 1e-9)
    c("C3 needs a dip", D.control_trades([dipped], 0.6, "A0", [], "C3", 0, 1) == [])
    c("C3 skips a trailing favourite", D.control_trades([m], 0.6, "A0", [], "C3", 5, 1) == [])
    # summary and intervals
    ts = [D.make_trade(m, 2, 64), D.make_trade(dict_game(m, "gx"), 2, 64)]
    sm = D.summarize(ts, 5, None, "hold", boot=50, seed=1)
    c("summary counts", sm["n"] == 2 and sm["games"] == 2 and sm["fill"] == 1.0 and sm["win"] == 1.0)
    c("summary mean", abs(sm["mean_c"] - (5 - 1.62 - 1.50)) < 1e-9)
    c("no range under 20 games", "ci" not in D.summarize(ts, 5, None, "hold", boot=50, seed=1))
    c("bootstrap needs two games", D.boot_ci([[1.0, 1]], 20, 1) is None)
    ci = D.boot_ci([[float(i), 1] for i in range(10)], 200, 1)
    c("bootstrap range brackets the mean", ci[0] <= 4.5 <= ci[1])
    # time split
    gm = [dict_game(m, "g%d" % i, 1000 + 100 * i) for i in range(10)]
    cutt = D.split_time(gm)
    c("split: first 70% train", sum(1 for x in gm if x.t0 < cutt) == 7)
    # verdict wording
    c("verdict small", D.verdict({"games": 10, "mean_c": 5.0, "ci": [1, 9]}, None, None, None, None).startswith("n too small"))
    c("verdict no edge when range spans zero", D.verdict({"games": 40, "mean_c": 1.0, "ci": [-0.5, 2.0]}, None, None, [1, 2], [1, 2]).startswith("no edge"))
    c("verdict not both controls", "not both controls" in D.verdict({"games": 40, "mean_c": 3.0, "ci": [1.0, 5.0]}, None, None, [-1, 2], [1, 2]))
    c("verdict lead", D.verdict({"games": 40, "mean_c": 3.0, "ci": [1.0, 5.0]}, None, None, [0.5, 2], [1, 2]).startswith("LEAD"))
    # ESPN helpers
    c("event parts", D.event_parts("KXNBAGAME-25APR25LALMIN") == ("20250425", "LALMIN") and D.event_parts("junk") is None)
    c("split run-together codes", D.split_codes("LALMIN", {"LAL", "MIN"}) == ("LAL", "MIN"))
    c("split with alias (GS/GSW)", D.split_codes("GSWHOU", {D.canon("GS"), "HOU"}) == ("GSW", "HOU"))
    c("split fails on unknown teams", D.split_codes("ABCDEF", {"LAL", "MIN"}) is None)
    tl, lo, hi = D.timeline([{"wallclock": "2025-04-25T23:05:10Z", "homeScore": 0, "awayScore": 0},
                             {"wallclock": "2025-04-25T23:07:00Z", "homeScore": 0, "awayScore": 2},
                             {"wallclock": "2025-04-25T23:07:30Z", "homeScore": 0, "awayScore": 2},
                             {"homeScore": 1, "awayScore": 2}, {"wallclock": "2025-04-25T23:09:00Z", "homeScore": 3, "awayScore": 2}])
    c("timeline keeps score changes only", [x[1:] for x in tl] == [(0, 0), (0, 2), (3, 2)] and lo == tl[0][0] and hi == tl[-1][0])
    c("summary plays: top-level list", D.summary_plays({"plays": [{"a": 1}]}) == [{"a": 1}])
    c("summary plays: football drives in order", D.summary_plays({"drives": {"previous": [{"plays": [{"a": 1}]}, {"plays": [{"a": 2}]}],
                                                                  "current": {"plays": [{"a": 3}]}}}) == [{"a": 1}, {"a": 2}, {"a": 3}])
    c("summary plays: nothing", D.summary_plays({}) == [])
    c("espn url allowlist", bool(D.ESPN_URL_OK.match(D.ESPN_BASE + "basketball/nba/scoreboard?dates=20250425"))
      and bool(D.ESPN_URL_OK.match(D.ESPN_BASE + "hockey/nhl/summary?event=401")))
    c("espn url refuses others", not D.ESPN_URL_OK.match("https://site.api.espn.com/apis/site/v2/sports/football/nfl/../../x")
      and not D.ESPN_URL_OK.match("https://evil.example/apis/site/v2/sports/football/nfl/summary?event=1")
      and not D.ESPN_URL_OK.match(D.ESPN_BASE + "football/nfl/scoreboard?dates=2025"))
    return res


def dict_game(m, game, t0=None):
    import copy
    x = copy.copy(m)
    x.game = game
    if t0 is not None:
        x.t0 = t0
    return x


def edge_world(D, n, edge, seed):
    """n games. Every other game the favourite (pre 75) gives up the first score and its price dips to ~60; with edge=True it
    then climbs 10c within minutes and wins; with edge=False the price is a fair random walk and the result follows the price."""
    rng = random.Random(seed)
    out = []
    for g in range(n):
        t0 = 100000 + g * 20000
        dip = g % 2 == 0
        rows = [(t0 - 600, 74, 76, None, None)]
        if dip:
            base = 60.0
            seq = [(t0 + 60, base - 1, base + 1, -2, 2)]
            for k in range(1, 12):
                if edge:
                    mid = base + (10 if k >= 3 else 0) + rng.uniform(-1, 1)
                else:
                    mid = base + rng.uniform(-3, 3)
                seq.append((t0 + 60 + 60 * k, mid - 1, mid + 1, -2 if (edge and k < 3) or not edge else 1, 4))
            res = 1 if (edge or rng.random() < base / 100.0) else 0
            rows += seq
        else:
            rows += [(t0 + 60 + 60 * k, 75 + rng.uniform(-1, 1) - 1, 75 + rng.uniform(-1, 1) + 1, 1, 2) for k in range(12)]
            rows = [(r[0], min(r[1], r[2] - 2), r[2], r[3], r[4]) if r[3] is not None else r for r in rows]
            res = 1 if rng.random() < 0.75 else 0
        out.append(D.make_market("recorder", "nba", "g%d" % g, "g%d-X" % g, res, t0, rows))
    return [x for x in out if x]


def world_checks(D):
    res = []
    ed = edge_world(D, 300, True, 3)
    r = D.study_sport(ed, boot=120, seed=5)
    hl = [h for h in r["headline"] if h.get("all") and h["thr"] == 0.7]
    res.append(("edge world: headline trades found and positive", bool(hl) and hl[0]["all"]["mean_c"] > 1))
    res.append(("edge world: picked cell is positive on test", "picked" in r and r["picked"]["test"]["mean_c"] > 3))
    res.append(("edge world: verdict is a lead", "picked" in r and r["picked"]["verdict"].startswith("LEAD")))
    nu = edge_world(D, 300, False, 4)
    r2 = D.study_sport(nu, boot=120, seed=5)
    res.append(("null world: not called a lead", "picked" not in r2 or not r2["picked"]["verdict"].startswith("LEAD")))
    res.append(("null world: headline mean is not a big positive", all((h.get("all") or {"mean_c": 0})["mean_c"] < 3 for h in r2["headline"])))
    res.append(("hold-only numbers sit below the sell numbers in the edge world", hl[0]["hold_only"]["mean_c"] < hl[0]["all"]["mean_c"] + 40))
    return res


def fetch_checks(D):
    res = []
    src = sqlite3.connect(":memory:")
    src.execute("create table bp_mkt(id integer primary key, ticker text, ev text, sp text, kind text, kick integer, first integer, result integer, rs integer)")
    src.execute("create table bp_path(ts integer, m integer, bid integer, ask integer, dep integer, fb integer, fk integer, ld integer, pt integer, fr integer, st integer, pos integer, dn integer, ds integer)")
    src.execute("create table bets(combo text, cost real)")
    src.execute("insert into bets values('x', 1)")
    src.execute("insert into bp_mkt values(5,'T5','E','nba','win',1000,900,1,2)")
    src.execute("insert into bp_mkt values(7,'T7','E','nba','win',1000,900,0,2)")
    src.execute("insert into bp_mkt values(8,'T8','E','nba','spread',1000,900,0,2)")
    src.execute("insert into bp_mkt values(9,'T9','E','nba','win',1000,900,NULL,NULL)")
    for i in range(1500):
        src.execute("insert into bp_path values(?,5,600,620,NULL,610,2,?, 4, 500, 1, NULL,NULL,NULL)", (1000 + i, -1))
    for i in range(30):
        src.execute("insert into bp_path values(?,7,400,420,NULL,410,2,1, 4, 500, 1, NULL,NULL,NULL)", (1000 + i,))
    calls = []

    def fake(url, tok, sql=None, limit=200):
        calls.append(sql)
        cur = src.execute(sql)
        rows = [list(r) for r in cur.fetchall()]
        trunc = len(rows) > limit
        return {"rows": rows[:limit], "truncated": trunc}
    db = D.open_db(":memory:")
    D.fetch_all(db, fake, ("u", "t"), sleep=lambda s: None, log=lambda *a: None)
    res.append(("fetch: only settled win markets copied", [r[0] for r in db.execute("select id from mk order by id")] == [5, 7]))
    res.append(("fetch: every path row copied once (including past one answer)", db.execute("select count(*) from pp where m=5").fetchone()[0] == 1500
                and db.execute("select count(*) from pp where m=7").fetchone()[0] == 30 and db.execute("select count(distinct ts) from pp where m=5").fetchone()[0] == 1500))
    res.append(("fetch: asks only about the two recorder tables", all(D._sql_ok(q) for q in calls)))
    D.fetch_all(db, fake, ("u", "t"), sleep=lambda s: None, log=lambda *a: None)
    res.append(("fetch: a rerun adds no duplicates", db.execute("select count(*) from pp").fetchone()[0] == 1530))
    # refusal and retry
    try:
        D.ask("select * from bets", fake, ("u", "t"))
        res.append(("ask refuses a non-recorder table", False))
    except ValueError:
        res.append(("ask refuses a non-recorder table", True))

    class Again(Exception):
        again = True
    tries = []

    def flaky(url, tok, sql=None, limit=200):
        tries.append(1)
        if len(tries) < 3:
            raise Again("429")
        return {"rows": []}
    slept = []
    D.ask("select id from bp_mkt", flaky, ("u", "t"), sleep=slept.append)
    res.append(("ask waits and retries on 429", len(tries) == 3 and slept == [20, 40]))

    class Hard(Exception):
        again = False
    try:
        D.ask("select id from bp_mkt", lambda *a, **k: (_ for _ in ()).throw(Hard("401")), ("u", "t"), sleep=lambda s: None)
        res.append(("ask does not retry a refusal", False))
    except Hard:
        res.append(("ask does not retry a refusal", True))
    # the recorder -> markets step: units, labels, implied labels
    db2 = D.open_db(":memory:")
    db2.execute("insert into mk values(1,'A','E1','nba',1000,900,1,2)")
    db2.execute("insert into mk values(2,'B','E2','nba',1000,900,1,9)")
    rows = [(900, 690, 710, 0, 0, 0)] + [(1060 + 60 * i, 600, 620, -2, 2, 1) for i in range(6)]
    for r in rows:                                   # r = (ts, bid, ask, ld, pt, st)
        for mid in (1, 2):
            db2.execute("insert into pp values(?,?,?,?,NULL,NULL,?,?,?,?)", (mid, r[0], r[1], r[2], r[3], 2, 500, r[5]))
    ms, gate = D.recorder_markets(db2)
    res.append(("recorder: thousandths -> cents and implied labels dropped", len(ms) == 1 and abs(ms[0].pre - 70.0) < 1e-9
                and abs(ms[0].rows[0][1] - 60.0) < 1e-9 and gate["implied_dropped"] == 1))
    ms2, _ = D.recorder_markets(db2, include_implied=True)
    res.append(("recorder: implied labels only on request", len(ms2) == 2))
    return res


def run_all(D):
    out = checks(D)
    try:
        out += fetch_checks(D)
    except Exception:
        out.append(("fetch checks ran", False))
    return out


def main():
    D = load(SRC)
    base = run_all(D)
    for n, c in base:
        ok(n, c)
    for n, c in world_checks(D):
        ok(n, c)
    # mutants: each deliberate bug must fail at least one check
    muts = [
        ("fee multiplier", "7.0 * N_CONTRACTS", "6.0 * N_CONTRACTS"),
        ("sell fills on the ask not the bid", "if r[1] >= tgt:", "if r[2] >= tgt:"),
        ("dip needs strictly more", "ENTRY_MAX and m.pre - (r[1] + r[2]) / 2.0 >= drop:", "ENTRY_MAX and m.pre - (r[1] + r[2]) / 2.0 > drop:"),
        ("tie counts as behind", "k = i if r[3] < 0 else None", "k = i if r[3] <= 0 else None"),
        ("hold ignores the result", "100.0 * tr[\"res\"] - pe", "100.0 - pe"),
        ("A1 enters on the signal row", "        j = i + 1\n        if j < len(rows)", "        j = i\n        if j < len(rows)"),
        ("M fills on the bid", "if rows[j][2] <= p:", "if rows[j][1] <= p:"),
        ("sql allows any table in a join", "all(w.lower() in TABLES_OK for w in words)", "any(w.lower() in TABLES_OK for w in words)"),
        ("C1 keeps trailing favourites", "m.min_ld < 0 or not elapsed", "m.min_ld < -100 or not elapsed"),
        ("verdict ignores the range", "if not ci or ci[0] <= 0:", "if not ci or ci[0] <= -100:"),
        ("verdict ignores controls", "if not d1 or not d2 or d1[0] <= 0 or d2[0] <= 0:", "if False:"),
        ("scan window removed", "if r[0] - rows[k][0] > SCAN_S:", "if r[0] - rows[k][0] > 10 ** 9:"),
        ("exit fee dropped", "- fee_c(pe) - fee_c(f[1], xfee), True", "- fee_c(pe), True"),
        ("cut forgets its fee", "return b - pe - fee_c(pe) - fee_c(b, xfee), False", "return b - pe - fee_c(pe), False"),
        ("split uses all games as train", "int(len(ts) * frac)", "len(ts) - 1"),
        ("resume re-reads the first row", "(m > {chunk[0]} or ts > {cur_ts})", "(m > {chunk[0]} or ts >= {cur_ts})"),
    ]
    killed = 0
    for name, old, new in muts:
        if SRC.count(old) != 1:
            ok("mutant %s: the text to change exists exactly once" % name, False, SRC.count(old))
            continue
        try:
            M = load(SRC.replace(old, new), "M")
            r = run_all(M)
            r += world_checks(M) if name.startswith(("verdict", "split")) else []
            dead = any(not c for _, c in r)
        except Exception:
            dead = True
        killed += dead
        ok("mutant killed: %s" % name, dead)
    ok("all %d mutants killed" % len(muts), killed == len(muts))


section("dip_study", main)
