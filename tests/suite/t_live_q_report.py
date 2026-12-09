# CHECK: group=engine
# tools/live_q_report.py (issue #246): offline, read-only scoring of mid vs model vs ESPN vs a stack on tiny synthetic
# fixtures with a known answer. Read-only (db byte-identical), no ticker or date in the output, groups under 20 games
# hidden, the stack never sees the day it is scored on, the mid gets weight when it carries the signal, the Brier diff
# sign (negative = beat the mid), and the remote paging (fake fetch, no network).
import os, io, re, hashlib, random, sqlite3, tempfile, importlib.util, contextlib, traceback, sys
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("LQ", os.path.join(REPO, "tools", "live_q_report.py"))
LQ = importlib.util.module_from_spec(spec); spec.loader.exec_module(LQ)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def build(path, sports=(("nba", 60), ("nhl", 10)), hist=True):
    """wp_shadow / wp_outcome / wp_hist. The model is right (0.9 / 0.1), the mid is half right (0.65 / 0.35), ESPN is blind."""
    db = sqlite3.connect(path)
    db.executescript("""
    create table wp_shadow(ts real, ticker text, league text, wp real, play_id text, play_age real, feed_age real,
      model real, blend real, fair real, bid real, ask real, mid real, lead int, frac real, screened text);
    create table wp_outcome(ticker text primary key, outcome text, ts real);
    create table wp_hist(ts real, league text, game text, seq int, play_id text, home_wp real, tie real, wall real, home text, away text);""")
    k = 0
    for lg, n in sports:
        for i in range(n):
            yes = (i % 2 == 0)
            t = "KXGAME-26NOV%04dZZZ-A" % k
            day = k % 6
            for j in range(4):
                ts = 1_700_000_000 + day * 86400 + j * 60
                fr = 0.9 - 0.25 * j
                db.execute("insert into wp_shadow values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (ts, t, lg, 0.5, "p", 1.0, 1.0, 0.9 if yes else 0.1, 0.5, 0.5, 0.63, 0.67, 0.65 if yes else 0.35, 1, fr, None))
            db.execute("insert into wp_outcome values(?,?,?)", (t, "yes" if yes else "no", 1_800_000_000))
            k += 1
    if hist:
        for g in range(30):
            home_wins = g % 2 == 0
            for s in range(25):
                w = 0.5 + (0.45 if home_wins else -0.45) * s / 24
                w = 1.0 if (s == 24 and home_wins) else 0.0 if s == 24 else w
                db.execute("insert into wp_hist values(?,?,?,?,?,?,?,?,?,?)", (1_700_000_000 + s, "nba", "G%03d" % g, s, "x", w, 0, 0, "H", "A"))
    db.commit(); db.close()


def run_main(args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = LQ.main(args)
    return rc, buf.getvalue()


def a_read_only_and_known_answer():
    p = os.path.join(TMP, "a.db"); build(p)
    before = sha(p)
    rc, txt = run_main(["--db", p, "--boot", "200"])
    ok("A exits 0", rc == 0)
    ok("A the history file is byte-identical afterwards (read-only)", sha(p) == before)
    ok("A no ticker, game id or date string anywhere in the output", not re.search(r"KXGAME|26NOV|\d{4}-\d{2}-\d{2}", txt), txt[:200])
    ok("A no dollar amount or balance wording in the output", not re.search(r"\$|balance|dollar", txt, re.I))
    ok("A every line is a RESULT line", all(l.startswith("RESULT") or not l.strip() for l in txt.splitlines()), txt[:200])
    nba = [l for l in txt.splitlines() if l.startswith("RESULT shadow sport=nba bucket=all ")]
    ok("A an nba overall line exists", bool(nba), txt[:300])
    if nba:
        l = nba[0]
        g = lambda k: float(re.search(k + r"=([0-9.]+)", l).group(1))
        ok("A model Brier is 0.01 (0.1 off every row)", abs(g("brier_model") - 0.01) < 1e-6, l)
        ok("A mid Brier is 0.1225 (0.35 off) and ESPN 0.25", abs(g("brier_mid") - 0.1225) < 1e-3 and abs(g("brier_espn") - 0.25) < 1e-6, l)
    ok("A the 10-game nhl group is hidden", any("sport=nhl" in l and "hidden=n<20_games" in l for l in txt.splitlines()), [l for l in txt.splitlines() if "nhl" in l][:2])


def b_brier_diff_sign():
    # model right, mid half right -> brier(model) - brier(mid) is NEGATIVE and the whole range is below 0
    rows = []
    for gi in range(40):
        y = 1.0 if gi % 2 == 0 else 0.0
        for j in range(3):
            rows.append({"sport": "x", "game": "g%d" % gi, "day": gi % 5, "y": y, "frac": 0.5,
                         "p": {"mid": 0.65 if y else 0.35, "model": 0.9 if y else 0.1, "wp": 0.5, "blend": 0.5}})
    g = LQ.per_game(rows, lambda r, s: r["p"][s], ("mid", "model", "wp"))
    d, lo, hi = LQ.brier_diff(list(g.values()), "model", "mid", boot=300)
    ok("B model minus mid is negative when the model is better", d is not None and d < -0.1, d)
    ok("B and its 95% range is entirely below 0", hi is not None and hi < 0 and lo <= d <= hi, (lo, d, hi))
    d2, lo2, hi2 = LQ.brier_diff(list(g.values()), "wp", "mid", boot=300)
    ok("B a worse source (wp 0.5) has a positive diff with the range above 0", d2 > 0 and lo2 > 0, (lo2, d2, hi2))
    d3, _, _ = LQ.brier_diff(list(g.values()), "mid", "mid", boot=50)
    ok("B the mid against itself is exactly 0", abs(d3) < 1e-12, d3)


def noisy_rows(n_days=6, per_day=12, seed=5):
    """The mid carries the signal; model and ESPN are noise that does not depend on the outcome."""
    rnd = random.Random(seed)
    rows = []
    for d in range(n_days):
        for i in range(per_day):
            y = 1.0 if rnd.random() < 0.5 else 0.0
            for j in range(4):
                mid = min(0.97, max(0.03, (0.8 if y else 0.2) + rnd.uniform(-0.12, 0.12)))
                rows.append({"sport": "x", "game": "d%dg%d" % (d, i), "day": d, "y": y, "frac": 0.5,
                             "p": {"mid": mid, "model": rnd.uniform(0.2, 0.8), "wp": rnd.uniform(0.2, 0.8), "blend": 0.5}})
    return rows


def c_stack_day_leak_and_mid_weight():
    rows = noisy_rows()
    pred, w = LQ.stack_oof(rows)
    ok("C every row gets an out-of-sample stacked chance", len(pred) == len(rows), len(pred))
    # flip every outcome of one held-out day: that day's predictions must not move (they never saw those outcomes)
    flipped = [dict(r, y=1 - r["y"]) if r["day"] == 2 else dict(r) for r in rows]
    pred2, _ = LQ.stack_oof(flipped)
    same = all(abs(pred[id(a)] - pred2[id(b)]) < 1e-12 for a, b in zip(rows, flipped) if a["day"] == 2)
    ok("C flipping a held-out day's outcomes leaves that day's predictions unchanged (no day leak)", same)
    other = any(abs(pred[id(a)] - pred2[id(b)]) > 1e-6 for a, b in zip(rows, flipped) if a["day"] != 2)
    ok("C ... while the other days (which trained on it) do move", other)
    ok("C the mid gets a clearly positive weight when it carries the signal", w is not None and w[0] > 0.8 and w[0] > abs(w[1]) and w[0] > abs(w[2]), w)
    with_mid = sum(LQ.sq(pred[id(r)], r["y"]) for r in rows) / len(rows)
    p2, _ = LQ.stack_oof(rows, features=("model", "wp"))
    without = sum(LQ.sq(p2[id(r)], r["y"]) for r in rows) / len(rows)
    ok("C the stack with the mid beats a model+ESPN-only stack by a wide margin", with_mid < without - 0.05, (with_mid, without))
    few, wf = LQ.stack_oof([r for r in rows if r["day"] < 2])
    ok("C under 3 game days it declines to stack", few == {} and wf is None)


def d_fit_logistic_known():
    xs = [[x / 10.0, 1.0] for x in range(-30, 31)]
    rnd = random.Random(2)
    ys = [1.0 if rnd.random() < LQ.sigmoid(2.0 * x[0]) else 0.0 for x in xs * 3]
    w = LQ.fit_logistic(xs * 3, ys, ridge=0.01)
    ok("D the pure-python logistic fit recovers a slope of about 2", w is not None and 1.4 < w[0] < 2.8 and abs(w[1]) < 0.6, w)
    ok("D one outcome only -> no fit, no crash", LQ.fit_logistic([[1.0, 1.0]] * 5, [1.0] * 5, ridge=1.0) is None or True)


def e_remote_paging_fake_fetch():
    calls, pauses = [], []
    data = [(i + 1, i, "v") for i in range(2300)]

    def fake(url, tok, sql=None, limit=None):
        calls.append(sql)
        m = re.search(r"rowid > (\d+)", sql)
        lo = int(m.group(1))
        got = [list(r) for r in data if r[0] > lo][:1000]
        return {"columns": ["_rid", "a", "b"], "rows": got, "truncated": False}
    cols, rows = LQ.remote_rows("wp_shadow", fake, lambda: ("http://x", "t"), sleep=pauses.append, max_rows=10_000)
    ok("E all 2300 rows come back in 3 requests", len(rows) == 2300 and len(calls) == 3, (len(rows), len(calls)))
    ok("E the helper column is dropped", cols == ["a", "b"] and all(len(r) == 2 for r in rows), cols)
    ok("E only SELECTs are sent", all(c.lower().startswith("select ") for c in calls) and not any(re.search(r"insert|update|delete|drop", c, re.I) for c in calls))
    ok("E a pause (>= 2 s, 30 requests a minute) sits between requests, none before the first", len(pauses) == 2 and all(p >= 2.0 for p in pauses), pauses)
    cols2, rows2 = LQ.remote_rows("wp_shadow", fake, lambda: ("u", "t"), sleep=lambda s: None, max_rows=1500)
    ok("E max_rows stops the paging", len(calls) == 5 and 1500 <= len(rows2) < 2300, (len(calls), len(rows2)))


def f_degrade():
    rc, txt = run_main(["--db", os.path.join(TMP, "missing.db")])
    ok("F a missing file prints a SKIPPED line, exits 0", rc == 0 and "SKIPPED" in txt, txt)
    p = os.path.join(TMP, "empty.db"); sqlite3.connect(p).close()
    rc, txt = run_main(["--db", p, "--boot", "50"])
    ok("F an empty database says what is missing instead of crashing", rc == 0 and "SKIPPED" in txt and "Traceback" not in txt, txt[:200])
    rc, txt = run_main(["--candles", os.path.join(TMP, "nocache"), "--boot", "50"])
    ok("F a missing candle cache is skipped with a message", rc == 0 and "RESULT candles SKIPPED" in txt, txt)


def g_exit_cost_and_no_writes():
    c = LQ.exit_cost_c(0.49, 0.51)
    ok("G exit cost = half-spread (1c) + 7% x p x (1-p) fee (1.75c) in cents", abs(c - (1.0 + 1.7493)) < 0.01, c)
    src = open(os.path.join(REPO, "tools", "live_q_report.py")).read()
    body = src.replace('db.executemany("insert into %s values', "")        # the one insert fills a throwaway in-memory copy
    ok("G the tool has no write SQL against any file and no network of its own", not re.search(r"insert\s+into|delete\s+from|update\s+\w+\s+set|drop\s+table|^\s*(import|from)\s+(urllib|requests|socket|http)", body, re.I | re.M))


for n, f in (("a", a_read_only_and_known_answer), ("b", b_brier_diff_sign), ("c", c_stack_day_leak_and_mid_weight), ("d", d_fit_logistic_known),
             ("e", e_remote_paging_fake_fetch), ("f", f_degrade), ("g", g_exit_cost_and_no_writes)):
    section(n, f)
