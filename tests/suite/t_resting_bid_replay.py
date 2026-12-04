# CHECK: group=engine
# tools/resting_bid_replay.py on a small synthetic history file with hand-worked numbers: fill rate, net per $1 for filled
# resting vs taker and for the unfilled, a seeded bootstrap, the observed resting fee, the verdict rule, a missing
# price_path degrading with a message, read-only (the file is byte-identical), aggregates only, no network or writes.
import os, io, re, json, hashlib, sqlite3, tempfile, importlib.util, contextlib, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "resting_bid_replay.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
PINNED = [0.0, 3.8]                  # seeded bootstrap range (seed 7, 400 resamples) for section A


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


def build(path, real=False, maker=False, paths=True):
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    # 10 paper buys at 50c, one game each. Bets 0-3 see the ask fall to 47c (through a 49c bid: fills); bets 4-9 never go
    # under 52c. Winners: 0 and 1 (filled), 4, 5, 6 (unfilled).
    for i in range(10):
        t, ts = f"KXNBAGAME-26NOV{10 + i:02d}AAABBB-T{i}", 1_000_000 + i * 10_000
        won = i in (0, 1, 4, 5, 6)
        db.execute("insert into sb_paper values(?,?,?,?,?,?)", (json.dumps([t]), ts, "single", 0.50, 5.0 if won else -5.0, f"g{i}"))
        if paths:
            for j, a in enumerate((0.52, 0.47 if i < 4 else 0.52, 0.51)):
                db.execute("insert into price_path values(?,?,?,?)", (ts + 60 * (j + 1), t, a - 0.02, a))
    if real:
        for k, (won, a) in enumerate(((True, 0.47), (False, 0.52))):
            t, ts = f"KXNBAGAME-26DEC0{k}CCCDDD-T", 2_000_000 + k * 10_000
            db.execute("insert into ledger values(?,?,?,?,?,?,?)", (t, "win", "yes", "won" if won else "lost", None, ts, 0.0))
            db.execute("insert into price_path values(?,?,?,?)", (ts, t, 0.48, 0.50))
            for j, x in enumerate((0.50, a)):
                db.execute("insert into price_path values(?,?,?,?)", (ts + 60 * (j + 1), t, x - 0.02, x))
        t = "KXNBAGAME-26DEC09EEEFFF-T"                                  # a NO position: left out
        db.execute("insert into ledger values(?,?,?,?,?,?,?)", (t, "win", "no", "won", None, 2_100_000, 0.0))
    if maker:
        for k in range(3):                    # three real resting fills charged a quarter of the taker fee
            t = f"MK{k}"
            db.execute("insert into maker values(?,?,?,?,?)", (1, t, "on", 0.49, 10))
            db.execute("insert into ledger values(?,?,?,?,?,?,?)", (t, "win", "yes", "open", None, 1, R.fee_per_contract(0.49) * 10 * 0.25))
    db.commit(); db.close()


def digest(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def go(path, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = R.run(path, **kw)
    return code, s, buf.getvalue()


def a_numbers():
    p = os.path.join(TMP, "a.db"); build(p)
    before = digest(p)
    code, s, text = go(p, boot=400, seed=7)
    m = s["replay"]
    ok("A runs and prints a verdict line", code == 0 and "VERDICT:" in text)
    ok("A fill rate: 4 of 10 filled", (m["n_replayed"], m["n_filled"], m["n_unfilled"], m["fill_rate"]) == (10, 4, 6, 0.4), m)
    # the fee on 49c and 50c orders of 10 contracts is 18c an order = 1.8c a contract: stake 0.508 resting, 0.518 taker
    ok("A filled, resting: 2 winners of 4 at 49c = -0.032 on 2.032 staked = -1.57c per $1", m["filled_resting_cents_per_dollar"] == -1.57, m)
    ok("A filled, taker: -0.072 on 2.072 = -3.47c per $1", m["filled_taker_cents_per_dollar"] == -3.47, m)
    ok("A filled minus taker = 1.9c per $1", m["filled_minus_taker_cents_per_dollar"] == 1.9, m)
    ok("A unfilled (what we would miss), taken at the ask: 3 winners of 6 = -0.108 on 3.108 = -3.47c", m["unfilled_taker_cents_per_dollar"] == -3.47, m)
    ok("A all bets taken: 5 winners of 10 = -0.18 on 5.18 = -3.47c", m["all_taker_cents_per_dollar"] == -3.47, m)
    ok("A policy (rest on all, nothing when unfilled) minus taker, per $1 of all stake: (-0.032+0.18)/5.18 = 2.86c", m["policy_minus_taker_cents_per_dollar_of_all_stake"] == 2.86, m)
    lo, hi = m["filled_minus_taker_95"]
    ok("A bootstrap range is two numbers around the estimate", lo <= 1.9 <= hi, (lo, hi))
    s2 = go(p, boot=400, seed=7)[1]
    ok("A the same seed gives the same range", s2["replay"]["filled_minus_taker_95"] == [lo, hi])
    ok("A pinned seeded range", [lo, hi] == PINNED, (lo, hi))
    ok("A no observed resting fee: assumed the same as a taker and said so", s["resting_fill_fee"]["n"] == 0 and "1.0" in str(s["resting_fill_fee"]["assumed_in_replay"]), s["resting_fill_fee"])
    ok("A the quarter-fee sensitivity is larger than the same-fee gain", s["if_maker_fee_were_a_quarter"]["filled_minus_taker_cents_per_dollar"] > 1.9)
    ok("A aggregates only: no ticker, no game name", not re.search(r"KX|AAABBB|\bg\d\b", text))
    ok("A the history file is byte-identical afterwards", digest(p) == before)
    s3 = go(p, cents=3)[1]["replay"]
    ok("A a 3c bid (47c, needs the ask at 46c or lower) never fills on this path", s3["n_filled"] == 0 and s3["fill_rate"] == 0.0, s3)
    s4 = go(p, through=0.0)[1]["replay"]
    ok("A through=0: a 49c bid fills when the ask is at or under 49c (same four)", s4["n_filled"] == 4, s4)
    s5 = go(p, window_mins=1)[1]["replay"]
    ok("A a 1-minute window only sees the first path row (52c): nothing fills", s5["n_filled"] == 0, s5)


def b_real_fee_kick():
    p = os.path.join(TMP, "b.db"); build(p, real=True, maker=True)
    code, s, text = go(p, boot=50)
    bs = s["by_source"]
    ok("B real ledger buys are replayed (the NO position is left out): 2 real, 1 filled", bs["real"]["n_replayed"] == 2 and bs["real"]["n_filled"] == 1, bs)
    ok("B paper buys are replayed apart: 10", bs["paper"]["n_replayed"] == 10)
    ok("B the NO-side buy is counted as left out", s["data_quality"]["real_no_side_buys_left_out"] == 1)
    f = s["resting_fill_fee"]
    ok("B observed fee on real resting fills: a quarter of the taker formula (3 fills)", f["n"] == 3 and f["ratio_to_taker"] == 0.25, f)
    ok("B the replay then uses the observed ratio", f["assumed_in_replay"] == 0.25)
    # kick 130 s after the first paper buy: the window ends 20 min before kick, i.e. before any path row, so that buy has no path
    db = sqlite3.connect(p); db.execute("insert into closes values(?,?)", ("KXNBAGAME-26NOV10AAABBB-T0", 1_000_000 + 130)); db.commit(); db.close()
    s2 = go(p, boot=50)[1]
    ok("B a kick that closes the window leaves that buy with no path (11 replayed of 12)", s2["replay"]["n_replayed"] == 11 and s["replay"]["n_replayed"] == 12, (s2["replay"]["n_replayed"], s["replay"]["n_replayed"]))


def c_degrade():
    e = os.path.join(TMP, "e.db"); sqlite3.connect(e).execute("create table other(a)").connection.commit()
    code, s, text = go(e)
    ok("C a file with no price_path: exits 0, says what is missing, INCONCLUSIVE", code == 0 and "price_path" in text and "INCONCLUSIVE" in s["verdict"] and "MISSING" in s["data_quality"]["price_path"], s["verdict"])
    p = os.path.join(TMP, "np.db"); build(p, paths=False)
    code, s, text = go(p)
    ok("C price_path present but empty for the buys: says paths are not recorded, nothing replayed", code == 0 and s["replay"]["n_replayed"] == 0 and "not recorded" in s["data_quality"]["price_path"], s["data_quality"])
    with contextlib.redirect_stdout(io.StringIO()):
        code = R.run(os.path.join(TMP, "nope.db"))[0]
    ok("C a missing file gives exit code 2, not a crash", code == 2)


def d_verdict():
    base = {"n_replayed": 200, "n_filled": 120, "fill_rate": 0.6, "filled_minus_taker_cents_per_dollar": 1.4,
            "filled_minus_taker_95": [0.3, 2.5], "unfilled_taker_cents_per_dollar": -3.0, "filled_taker_cents_per_dollar": -3.0,
            "policy_minus_taker_cents_per_dollar_of_all_stake": 0.5}
    ok("D PROVE: gap 1.4c, low end above zero", R.verdict(base, None, "").startswith("PROVE"))
    ok("D 0.9c gap is not enough: INCONCLUSIVE with the sample size", R.verdict({**base, "filled_minus_taker_cents_per_dollar": 0.9}, None, "").startswith("INCONCLUSIVE (120 filled of 200"))
    ok("D low end at or under zero is not PROVE", R.verdict({**base, "filled_minus_taker_95": [-0.2, 3.0]}, None, "").startswith("INCONCLUSIVE"))
    kill = {**base, "fill_rate": 0.3, "n_filled": 60, "filled_minus_taker_cents_per_dollar": 0.2, "filled_minus_taker_95": [-1, 1],
            "unfilled_taker_cents_per_dollar": 2.0, "filled_taker_cents_per_dollar": -1.0}
    ok("D KILL: under 40% fill and the unfilled did better", R.verdict(kill, None, "").startswith("KILL"))
    ok("D under 40% fill but the unfilled did worse: not KILL", R.verdict({**kill, "unfilled_taker_cents_per_dollar": -5.0}, None, "").startswith("INCONCLUSIVE"))
    same = {**base, "filled_minus_taker_cents_per_dollar": 0.2, "filled_minus_taker_95": [-1, 1], "policy_minus_taker_cents_per_dollar_of_all_stake": -0.5}
    ok("D KILL: observed same fee and the 1c does not cover the missed bets", R.verdict(same, 1.0, "").startswith("KILL"))
    ok("D the same numbers with an unverified fee stay INCONCLUSIVE", R.verdict(same, None, "").startswith("INCONCLUSIVE"))
    ok("D the same numbers with a lower observed fee stay INCONCLUSIVE", R.verdict(same, 0.25, "").startswith("INCONCLUSIVE"))
    ok("D nothing replayed: INCONCLUSIVE", R.verdict({"n_replayed": 0, "n_filled": 0}, None, "").startswith("INCONCLUSIVE"))


def e_safety():
    p = os.path.join(TMP, "ro.db"); build(p)
    db, cleanup, note = R.open_copy(p)
    try:
        db.execute("create table zz(a)"); wrote = True
    except sqlite3.OperationalError:
        wrote = False
    cleanup()
    ok("E the analysed connection is read-only", not wrote)
    # the real file in WAL mode with another connection open: still reads and the main file is untouched
    w = sqlite3.connect(p, isolation_level=None); w.execute("pragma journal_mode=wal")
    w.execute("insert into sb_paper values('[\"LIVE\"]',1,'single',0.5,5,'gx')")
    before = digest(p)
    code, s, text = go(p, boot=20)
    ok("E a WAL file with a writer open still reads and the main file is unchanged", code == 0 and s["replay"]["n_replayed"] == 10 and digest(p) == before, text[-150:])
    w.close()
    src = open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read()
    ok("E no network, no engine import, no write SQL against the history file",
       not re.search(r"import (requests|urllib\.request|socket|http)|\b(insert into|update \w+ set|delete from|drop table|create table)\b", src, re.I))
    ok("E opens with the mode=ro URI", src.count("mode=ro") >= 2)
    ok("E the script's fee rate is the engine's", R.FEE_RATE == float(re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", open(os.path.join(REPO, "nfl_combo_planner.py")).read(), re.M).group(1)))


for n, f in (("a", a_numbers), ("b", b_real_fee_kick), ("c", c_degrade), ("d", d_verdict), ("e", e_safety)):
    section(n, f)
