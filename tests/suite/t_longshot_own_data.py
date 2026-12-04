# CHECK: group=engine
# tools/longshot_own_data.py on small synthetic history files with hand-worked numbers: price inversion, buckets, hit rate vs
# price, net per $1 after the taker fee, the 70/30 evidence gate (PROVE / KILL / INCONCLUSIVE, small sample), resting vs taker,
# dedupe, read-only (byte-identical file), aggregates only, missing tables degrade with a message, no network.
import os, io, re, json, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("L", os.path.join(REPO, "tools", "longshot_own_data.py"))
L = importlib.util.module_from_spec(spec); spec.loader.exec_module(L)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


SCHEMA = """
create table sb_paper(bet text primary key, ts real, kind text, price real, plain real, game text);
create table ledger(ticker text primary key, kind text, side text, status text, outcome text, opened real, unit_cost real, n_sold real);
create table maker(ts real, ticker text, mode text, price real, filled real, outcome text);"""


def build(path, cheap_wins=0, n=80, real=False, maker=False):
    """n paper buys at 4c (the LAST cheap_wins of them, in time, win) and n at 50c that win every other time."""
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    for i in range(n):
        t = f"KXNBAGAME-26NOV{i:03d}AAABBB-T"
        won = i >= n - cheap_wins
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t]), 1_000_000 + i * 100, "single", 0.04, 5.0 if won else -5.0, f"c{i}"))
        t2 = f"KXNBAGAME-26DEC{i:03d}CCCDDD-T"
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t2]), 1_000_000 + i * 100 + 1, "single", 0.50, 5.0 if i % 2 else -5.0, f"m{i}"))
    if real:
        for k in range(3):
            u = 0.50 + L.fee_per_contract(0.50)
            db.execute("insert into ledger values(?,?,?,?,?,?,?,?)", (f"R{k}-X", "win", "yes", "won" if k else "lost", None, 2_000_000 + k, u, None))
        db.execute("insert into ledger values(?,?,?,?,?,?,?,?)", ("RS-X", "win", "yes", "won", None, 2_000_050, 0.5, 5))       # sold early: left out
        db.execute("insert into ledger values(?,?,?,?,?,?,?,?)", ("RN-X", "win", "yes", "won", None, 2_000_060, None, None))   # no unit cost: left out
        db.execute("insert into ledger values(?,?,?,?,?,?,?,?)", ("RC-X", "combo", "yes", "won", None, 2_000_070, 0.5, None))  # a combo: never
    if maker:
        for k in range(6):
            db.execute("insert into maker values(?,?,?,?,?,?)", (3_000_000 + k, f"M{k}-X", "on", 0.48, 10, "won" if k < 4 else "lost"))
        db.execute("insert into maker values(?,?,?,?,?,?)", (3_000_100, "MW-X", "watch", 0.48, 0, "won"))                      # watch mode: left out
    db.commit(); db.close()


def digest(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def go(path, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = L.run(path, **kw)
    return code, s, buf.getvalue()


def a_basics():
    r = L.price_from_unit_cost(0.50 + L.fee_per_contract(0.50))
    ok("A unit cost inverts back to the price", r is not None and abs(r - 0.50) < 1e-9, r)
    ok("A inversion near 4c", abs(L.price_from_unit_cost(0.04 + L.fee_per_contract(0.04)) - 0.04) < 1e-9)
    ok("A junk unit cost gives None", L.price_from_unit_cost(None) is None and L.price_from_unit_cost(-1) is None and L.price_from_unit_cost(5) is None)
    ok("A fee on 50c is 7% x .25 = 1.75c", abs(L.fee_per_contract(0.5) - 0.0175) < 1e-12)
    ok("A bucket edges", L.bucket_of(0.049) == "<5c" and L.bucket_of(0.05) == "5-10c" and L.bucket_of(0.10) == "10-20c" and L.bucket_of(0.4) == "40c+")


def b_kill():
    p = os.path.join(TMP, "k.db"); build(p)
    before = digest(p)
    code, s, text = go(p, boot=300, seed=3)
    b = s["by_price_bucket_all_entries"]
    ok("B runs and prints three verdict lines", code == 0 and text.count("VERDICT") == 3)
    ok("B bucket counts: 80 cheap, 80 at 50c", b["<5c"]["n"] == 80 and b["40c+"]["n"] == 80 and b["all"]["n"] == 160, {k: v["n"] for k, v in b.items()})
    c = b["<5c"]
    ok("B cheap: hit rate 0 vs implied 4c, net -100c per $1", c["hit_rate"] == 0.0 and c["implied_price"] == 0.04 and c["net_cents_per_dollar"] == -100.0, c)
    ok("B cheap gap = -4 cents a contract", c["gap_cents_per_contract"] == -4.0, c)
    ok("B cheap break-even hit rate = price + fee = 4.27%", abs(c["break_even_hit_rate"] - 0.0427) < 1e-4, c)
    ok("B cheap bucket is KILL", c["verdict"].startswith("KILL"), c["verdict"])
    q = s["q1_cheap_net_after_fee_above_zero"]
    ok("B q1: cheap making money is KILL with sizes shown", q["verdict"].startswith("KILL") and "80 entries (56 older / 24 newer)" in q["verdict"], q["verdict"])
    ok("B q1 older 70% is -100 with a flat interval", q["older_70"] == -100.0 and q["older_90_interval"] == [-100.0, -100.0], q)
    r = s["q1_rest_minus_cheap"]
    ok("B 50c entries beat cheap ones by a wide margin: PROVE", r["verdict"].startswith("PROVE"), r["verdict"])
    m = b["40c+"]
    ok("B 50c, 40 winners of 80: net per $1 about -3.38", abs(m["net_cents_per_dollar"] + 3.38) < 0.05, m["net_cents_per_dollar"])
    q2 = s["q2_resting_minus_taker_all_prices"]["verdict"]
    ok("B no resting entries: resting vs taker is INCONCLUSIVE", q2.startswith("INCONCLUSIVE"), q2)
    s2 = go(p, boot=300, seed=3)[1]
    ok("B same seed, same intervals", s2["q1_rest_minus_cheap"]["older_90_interval"] == r["older_90_interval"])
    ok("B aggregates only: no ticker, game name or dollar amount", not re.search(r"KX|AAABBB|CCCDDD|\bc\d+\b|\$\d{2,}|\$\d+\.\d\d", text))
    ok("B the history file is byte-identical afterwards", digest(p) == before)


def c_prove_and_small():
    p = os.path.join(TMP, "p.db"); build(p, cheap_wins=80)           # every cheap bet wins
    s = go(p, boot=300, seed=3)[1]
    v = s["q1_cheap_net_after_fee_above_zero"]["verdict"]
    ok("C every cheap bet wins: cheap net is PROVE", v.startswith("PROVE"), v)
    v = s["q1_rest_minus_cheap"]["verdict"]
    ok("C then 'the rest beats cheap' is KILL", v.startswith("KILL"), v)
    p2 = os.path.join(TMP, "s.db"); build(p2, n=8)
    v = go(p2, boot=300)[1]["q1_cheap_net_after_fee_above_zero"]["verdict"]
    ok("C small data (8 cheap) is INCONCLUSIVE and names the sizes", v.startswith("INCONCLUSIVE") and "8 entries" in v and "too few" in v, v)
    # older cheap bets win, the newest 30% lose: the holdout blocks a PROVE
    p3 = os.path.join(TMP, "d.db"); build(p3)
    db = sqlite3.connect(p3)
    db.execute("update sb_paper set plain=5.0 where price=0.04 and ts < ?", (1_000_000 + 55 * 100,)); db.commit(); db.close()
    v3 = go(p3, boot=300, seed=3)[1]["q1_cheap_net_after_fee_above_zero"]
    ok("C older wins but newer 30% loses: INCONCLUSIVE, not PROVE", v3["verdict"].startswith("INCONCLUSIVE"), v3)
    ok("C and the older part itself is clearly positive", v3["older_90_interval"] is not None and v3["older_90_interval"][0] > 0 and v3["newer_30"] < 0, v3)


def d_resting():
    p = os.path.join(TMP, "r.db"); build(p, real=True, maker=True)
    s = go(p, boot=200)[1]
    dq = s["data_quality"]
    ok("D entries: 6 resting, 3 real, 160 paper", (dq["resting_entries"], dq["real_entries"], dq["paper_entries"]) == (6, 3, 160), dq)
    ok("D left out: one sold early, one with no unit cost", dq["real_left_out_sold_early"] == 1 and dq["real_left_out_no_unit_cost"] == 1, dq)
    q = s["q2_resting_minus_taker_all_prices"]
    ok("D 6 resting entries, all newest: INCONCLUSIVE", q["verdict"].startswith("INCONCLUSIVE"), q["verdict"])
    ok("D side sizes are reported", q["sizes"]["n_side_a"] == 6 and q["sizes"]["n_side_b"] == 163, q["sizes"])
    ok("D quarter-fee and cheap-only readings are present", "q2_resting_minus_taker_quarter_fee" in s and "q2_resting_minus_taker_cheap_only" in s)
    db = sqlite3.connect(p)
    for k in range(6, 100):
        db.execute("insert into maker values(?,?,?,?,?,?)", (1_000_000 + k * 160, f"M{k}-X", "on", 0.48, 10, "won"))
    db.commit(); db.close()
    q2 = go(p, boot=300, seed=2)[1]["q2_resting_minus_taker_all_prices"]
    ok("D 100 resting entries that nearly all win beat the taker book: PROVE", q2["verdict"].startswith("PROVE"), q2["verdict"])


def e_degrade():
    e = os.path.join(TMP, "e.db"); c = sqlite3.connect(e); c.execute("create table other(a)"); c.commit(); c.close()
    code, s, text = go(e)
    ok("E a file with none of the tables: exit 0, says what is skipped, INCONCLUSIVE",
       code == 0 and "skipped" in text and s["q1_cheap_net_after_fee_above_zero"]["verdict"].startswith("INCONCLUSIVE"), s["data_quality"])
    with contextlib.redirect_stdout(io.StringIO()):
        code = L.run(os.path.join(TMP, "nope.db"))[0]
    ok("E a missing file gives exit code 2", code == 2)


def f_static():
    src = open(os.path.join(REPO, "tools", "longshot_own_data.py")).read()
    ok("F no network or engine import", not re.search(r"^\s*(import|from)\s+(requests|urllib|socket|http|nfl_combo_planner)", src, re.M))
    ok("F opens the history file read-only", "mode=ro" in src)


def g_dedupe():
    p = os.path.join(TMP, "g.db"); build(p, n=10)
    db = sqlite3.connect(p)
    db.execute("insert into maker values(?,?,?,?,?,?)", (9_000_000, "KXNBAGAME-26NOV000AAABBB-T", "on", 0.04, 5, "won"))
    db.commit(); db.close()
    dq = go(p, boot=100)[1]["data_quality"]
    ok("G a ticker bought resting and on paper counts once, as resting", dq["resting_entries"] == 1 and dq["paper_entries"] == 19, dq)


for name, fn in (("A", a_basics), ("B", b_kill), ("C", c_prove_and_small), ("D", d_resting), ("E", e_degrade), ("F", f_static), ("G", g_dedupe)):
    section(name, fn)
