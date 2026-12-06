# CHECK: group=engine
# CHECK_PORT_BASE for ad-hoc runs: 64705
# tools/maker_drift_report.py on seeded history files: the 5/15/60-minute drift after a replayed resting fill, the edge
# versus a taker entry after fees, splits by league / bet type / spread, the PROVE / KILL / INCONCLUSIVE gate, a path with
# spaces in it, read-only (the file is byte-identical), cents only, no network.
import os, io, re, json, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("M", os.path.join(REPO, "tools", "maker_drift_report.py"))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


SCHEMA = """
create table sb_paper(bet text primary key, ts real, kind text, price real, plain real, game text);
create table price_path(ts real, ticker text, bid real, ask real);
create table closes(ticker text primary key, kick real);
create table ledger(ticker text primary key, kind text, side text, status text, outcome text, opened real, fees real);
create table maker(ts real, ticker text, mode text, price real, filled real);"""


def row(db, t, ts, mid, half):
    db.execute("insert into price_path values(?,?,?,?)", (ts, t, round(mid - half, 4), round(mid + half, 4)))


def build(path, n, mode, prefix="KXNBAGAME", jitter=True):
    """n paper buys at 50c, a bid of 49c fills on the ask 47c a minute later (spread 2c). mode:
    good  = the mid is 50c at +5/15/60 min after the buy and after the fill (resting beat taking by about 1 cent plus the saving)
    bad   = the mid is 50c a given time after the BUY but 30c the same time after the FILL (the price kept falling)"""
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    for i in range(n):
        t, ts = f"{prefix}-26NOV{i:02d}AAABBB-T{i}", 1_000_000 + i * 100_000
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t]), ts, "single", 0.50, 5.0 if i % 2 else -5.0, f"g{i}"))
        row(db, t, ts + 60, 0.46, 0.01)                        # ask 47c: fills a 49c bid with the 1c MAKER_THROUGH
        for h in (5, 15, 60):
            late = mode == "bad" or (mode == "mixed" and i % 10 == 0)
            row(db, t, ts + h * 60, 0.50 + (0.001 if jitter and i % 3 == 0 else 0), 0.01)
            row(db, t, ts + h * 60 + 60, 0.30 if late else 0.50, 0.01)
    db.commit(); db.close()


def digest(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def go(path, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = M.run(path, **kw)
    return code, s, buf.getvalue()


def a_prove():
    p = os.path.join(TMP, "a.db"); build(p, 30, "good")
    before = digest(p)
    code, s, text = go(p, cents=2, boot=300, seed=3)
    o = s["overall"]
    ok("A prove: exits 0 and prints a verdict line", code == 0 and "VERDICT: PROVE" in text, s.get("verdict"))
    ok("A all 30 buys fill and have a 15-minute path", o["n_filled"] == 30 and o["15m"]["n"] == 30, o["15m"])
    ok("A drift after the fill is about +1 cent (mid 50c vs a 48c bid is +2, less the half cent mid tolerance)", 1.5 <= o["15m"]["mean_drift_cents"] <= 2.6, o["15m"])
    lo, hi = o["15m"]["edge_95"]
    ok("A edge range is above zero and the mean is at least the 1 cent gate", lo > 0 and o["15m"]["mean_edge_cents"] >= 1.0, o["15m"])
    ok("A all three horizons are reported", all(f"{h}m" in o and o[f"{h}m"]["n"] == 30 for h in (5, 15, 60)))
    ok("A maker fee is assumed to equal the taker fee and says so", s["assumptions"]["maker_fee_ratio_used"] == 1.0 and "ASSUMED" in s["assumptions"]["maker_fee_basis"])
    ok("A quarter-fee sensitivity is no worse than the same-fee edge", s["quarter_maker_fee_sensitivity"]["15m"]["mean_edge_cents"] >= o["15m"]["mean_edge_cents"])
    ok("A same seed gives the same range", go(p, cents=2, boot=300, seed=3)[1]["overall"]["15m"]["edge_95"] == [lo, hi])
    ok("A splits: one league, one bet type, spread 2c", list(s["by_league"]) == ["NBA"] and list(s["by_bet_type"]) == ["win"] and list(s["by_spread_at_fill"]) == ["2c"], (list(s["by_league"]), list(s["by_bet_type"]), list(s["by_spread_at_fill"])))
    ok("A cents and counts only: no ticker, game name or dollar sign", not re.search(r"KX|AAABBB|\bg\d+\b|\$", text))
    ok("A the history file is byte-identical afterwards", digest(p) == before)


def b_kill():
    p = os.path.join(TMP, "b.db"); build(p, 30, "bad")
    code, s, text = go(p, cents=2, boot=300, seed=3)
    h = s["overall"]["15m"]
    ok("B kill: price keeps falling after the fill, whole range below zero", "VERDICT: KILL" in text and h["edge_95"][1] < 0, (s["verdict"], h))
    ok("B the resting drift is far worse than the taker drift", h["mean_drift_cents"] < h["mean_taker_drift_cents"] - 10, h)


def c_inconclusive():
    p = os.path.join(TMP, "c1.db"); build(p, 6, "good")
    s = go(p, cents=2, boot=100)[1]
    ok("C few fills (6) is INCONCLUSIVE even when every one is good", s["verdict"].startswith("INCONCLUSIVE") and "fewer than" in s["verdict"], s["verdict"])
    p2 = os.path.join(TMP, "c2.db"); build(p2, 60, "mixed")
    s2 = go(p2, cents=2, boot=300, seed=2)[1]
    lo, hi = s2["overall"]["15m"]["edge_95"]
    ok("C one bad fill in ten among good ones straddles zero: INCONCLUSIVE", s2["verdict"].startswith("INCONCLUSIVE") and lo < 0 < hi, (s2["verdict"], lo, hi))
    ok("C the small-sample caution appears under 100 fills", "Small sample" in s2["verdict"])


def d_splits():
    p = os.path.join(TMP, "d.db"); build(p, 12, "good", prefix="KXNBAGAME")
    db = sqlite3.connect(p)
    for i in range(12):                                             # add 12 NFL spread buys on the same shape, a 4c wide spread
        t, ts = f"KXNFLSPREAD-26DEC{i:02d}CCCDDD-T{i}", 5_000_000 + i * 100_000
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t]), ts, "line", 0.50, 5.0, f"s{i}"))
        row(db, t, ts + 60, 0.45, 0.02)
        for h in (5, 15, 60):
            row(db, t, ts + h * 60, 0.50, 0.01); row(db, t, ts + h * 60 + 60, 0.50, 0.01)
    db.commit(); db.close()
    s = go(p, cents=2, boot=100)[1]
    ok("D leagues split NBA / NFL", sorted(s["by_league"]) == ["NBA", "NFL"], list(s["by_league"]))
    ok("D bet types split win / spread", sorted(s["by_bet_type"]) == ["spread", "win"], list(s["by_bet_type"]))
    ok("D spread buckets 2c and 3-4c", sorted(s["by_spread_at_fill"]) == ["2c", "3-4c"], list(s["by_spread_at_fill"]))
    ok("D a group of 12 gets a range, counts add up", s["by_league"]["NFL"]["15m"]["edge_95"] is not None and s["by_league"]["NFL"]["n_filled"] + s["by_league"]["NBA"]["n_filled"] == s["overall"]["n_filled"])
    ok("D classify handles totals, wins and odd tickers", M.classify("KXNBATOTAL-1") == ("NBA", "total") and M.classify("KXNFLGAME-1") == ("NFL", "win") and M.classify("ZZZ") == ("other", "other"))


def e_spaces_and_degrade():
    d = os.path.join(TMP, "dir with spaces"); os.makedirs(d)
    p = os.path.join(d, "my history copy.db"); build(p, 25, "good")
    before = digest(p)
    code, s, text = go(p, cents=2, boot=100)
    ok("E a path with spaces opens read-only and reports", code == 0 and s["overall"]["n_filled"] == 25 and "analysed a private read-only copy" in s["data_quality"]["source"], s["data_quality"])
    ok("E the file with spaces is untouched", digest(p) == before)
    e = os.path.join(TMP, "e.db"); sqlite3.connect(e).execute("create table other(a)").connection.commit()
    code, s, text = go(e)
    ok("E a file with no price_path exits 0 and says what is missing", code == 0 and "MISSING" in s["data_quality"]["price_path"] and s["verdict"].startswith("INCONCLUSIVE"), s["verdict"])
    ok("E a missing file exits 2", go(os.path.join(TMP, "nope.db"))[0] == 2)
    ok("E the source is opened with mode=ro through as_uri", "mode=ro" in open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read() and "as_uri()" in open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read())
    src = open(os.path.join(REPO, "tools", "maker_drift_report.py")).read()
    ok("E no network or engine import in the tool", not re.search(r"^\s*(import|from)\s+(requests|urllib|http|socket|nfl_combo_planner)", src, re.M))


def f_real_fills():
    p = os.path.join(TMP, "f.db"); build(p, 25, "good")
    db = sqlite3.connect(p)
    t = "KXNBAGAME-26NOV00AAABBB-T0"
    for k in range(3):
        db.execute("insert into maker values(?,?,?,?,?)", (1_000_060, t, "on", 0.48, 10))
        db.execute("insert or ignore into ledger values(?,?,?,?,?,?,?)", (f"MK{k}", "win", "yes", "open", None, 1, 0.0))
    db.commit(); db.close()
    s = go(p, cents=2, boot=50)[1]
    r = s["real_resting_fills_drift_check"]
    ok("F real resting fills are counted with their own drift", r["n"] == 3 and r["15m"]["n"] == 3 and r["15m"]["mean_drift_cents"] is not None, r)


for n, f in (("A", a_prove), ("B", b_kill), ("C", c_inconclusive), ("D", d_splits), ("E", e_spaces_and_degrade), ("F", f_real_fills)):
    section(n, f)
