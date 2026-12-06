# CHECK: group=engine
# CHECK_PORT_BASE for ad-hoc runs: 64805
# tools/gate_count_impact_report.py on seeded history files: the engine's own ap_gate judged two ways (every quote counts, as today;
# one quote per combo) for the combo bar. Cases: no difference, a PASS that flips to HOLD when deduped, a degraded / missing file.
# Read-only (the file is byte-identical), a path with spaces, cents/percent/counts only, no network, and ap_gate itself is untouched.
import os, io, re, json, hashlib, sqlite3, tempfile, contextlib, traceback, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("G", os.path.join(REPO, "tools", "gate_count_impact_report.py"))
G = importlib.util.module_from_spec(spec); spec.loader.exec_module(G)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()
NOW = 2_000_000_000.0


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc()[-700:])


SCHEMA = """
create table quotes(legs text);
create table league_shadow_q(qid integer primary key, ts real, league text, sport text, n int, pct real, stake real, pays real,
  cut_now real, cut_blend real, pass_now int, pass_blend int, outcome text, pnl real);"""


def build(path, combos, per_combo, league="nba"):
    """combos x per_combo quotes. Every quote sits 0.2 points over the cut-off (a 0.5 tighter bar would skip it) and lost 3 dollars after
    fees, so skipping it gains. Each combo has its own leg set; the per_combo quotes of one combo repeat that leg set."""
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    q = 0
    for c in range(combos):
        legs = json.dumps([[f"KXLEG{c}-A", "yes"], [f"KXLEG{c}-B", "yes"]])
        for j in range(per_combo):
            q += 1
            ts = NOW - 86400 * 40 + q * 600
            db.execute("insert into quotes(rowid, legs) values(?,?)", (q, legs))
            db.execute("insert into league_shadow_q values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (q, ts, league, "basketball", 2, 0.062, 5.0, 12.0, 6.0, 6.0, 1, 1, "lost", -3.0 - (q % 5) * 0.1))
    db.commit(); db.close()


def digest(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def go(path, **kw):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, s = G.run(path, now=NOW, **kw)
    return code, s, buf.getvalue()


def tighter(s, key="bar:nba"):
    return next((r for r in s["rows"] if r["setting"] == key and r["move"] == "tighter"), None)


def a_no_difference():
    p = os.path.join(TMP, "a.db"); build(p, 60, 1)
    before = digest(p)
    code, s, text = go(p)
    r = tighter(s)
    ok("A no difference: exits 0 with a tighter-bar check", code == 0 and r is not None, s.get("result"))
    ok("A one quote per combo: same rows, same numbers both ways", r["every_quote"] == r["one_per_combo"] and r["every_quote"]["rows"] == 60, r)
    ok("A both ways PASS and nothing differs", r["every_quote"]["verdict"] == "PASS" and not r["verdict_differs"] and s["summary"]["verdict_differs"] == 0, s["summary"])
    ok("A result line says no difference", "RESULT: NO DIFFERENCE" in text, s["result"])
    ok("A mean edge is in cents and the low end is above zero", r["every_quote"]["mean_edge_cents"] > 250 and r["every_quote"]["boot_low_cents"] > 0, r["every_quote"])
    ok("A the history file is byte-identical afterwards", digest(p) == before)
    ok("A cents and counts only: no ticker, no dollar sign", not re.search(r"KX|LEG\d|\$", text))


def b_flip():
    p = os.path.join(TMP, "b.db"); build(p, 3, 12)          # 36 quotes of only 3 combos
    code, s, text = go(p)
    r = tighter(s)
    ok("B flip: every quote counts 36 rows and PASSES today", r["every_quote"]["rows"] == 36 and r["every_quote"]["verdict"] == "PASS", r["every_quote"])
    ok("B one per combo leaves 3 rows and HOLDS", r["one_per_combo"]["rows"] == 3 and r["one_per_combo"]["verdict"] == "HOLD", r["one_per_combo"])
    ok("B flagged as a verdict difference, PASS today to HOLD deduped", r["verdict_differs"] and s["summary"]["pass_today_hold_when_deduped"] == 1, s["summary"])
    ok("B result line says the verdict differs", "RESULT: VERDICT DIFFERS" in text and "nothing here changes anything" in text, s["result"])
    ok("B the bar's rows carry a combo key, the count is reported", r["has_combo_key"] and s["summary"]["row_count_differs"] >= 1)
    ok("B same run twice gives the same numbers", go(p)[1]["rows"] == s["rows"])


def c_mixed_sample_same_verdict():
    p = os.path.join(TMP, "c.db"); build(p, 40, 3)          # 120 quotes of 40 combos: fewer rows deduped, still enough, still PASS
    r = tighter(go(p)[1])
    ok("C rows differ (120 vs 40) but the verdict is the same", r["every_quote"]["rows"] == 120 and r["one_per_combo"]["rows"] == 40
       and not r["verdict_differs"] and r["one_per_combo"]["verdict"] == "PASS", r)
    s = go(p)[1]
    ok("C result says same verdicts", s["result"].startswith("SAME VERDICTS"), s["result"])


def d_degraded_and_missing():
    d = os.path.join(TMP, "dir with spaces"); os.makedirs(d)
    p = os.path.join(d, "my history copy.db"); build(p, 60, 1)
    before = digest(p)
    code, s, text = go(p)
    ok("D a path with spaces opens read-only and reports", code == 0 and "private read-only copy" in s["data_quality"]["source"] and tighter(s) is not None, s["data_quality"])
    ok("D the file with spaces is untouched", digest(p) == before)
    e = os.path.join(TMP, "e.db"); sqlite3.connect(e).execute("create table other(a)").connection.commit()
    code, s, text = go(e)
    ok("D a file with none of the tables exits 0 and says no data", code == 0 and s["rows"] == [] and "RESULT: NO DATA" in text, s.get("result"))
    ok("D it names the settings it could not read", "bar" in s["data_quality"]["settings_not_readable"], s["data_quality"])
    ok("D a missing file exits 2", go(os.path.join(TMP, "nope.db"))[0] == 2)
    z = os.path.join(TMP, "empty.db"); sqlite3.connect(z).executescript(SCHEMA)
    code, s, text = go(z)
    ok("D tables present but empty: exit 0, no gate checks, no verdict claimed", code == 0 and s["summary"]["gates_evaluated"] == 0, s.get("result"))
    with contextlib.redirect_stdout(io.StringIO()):
        bad = G.run(p, now=NOW, engine=os.path.join(TMP, "no_engine.py"))[0]
    ok("D an engine file that cannot be loaded exits 2 cleanly", bad == 2)


def e_safety():
    src = open(os.path.join(REPO, "tools", "gate_count_impact_report.py")).read()
    rb = open(os.path.join(REPO, "tools", "resting_bid_replay.py")).read()
    ok("E the source is opened with mode=ro through as_uri", "mode=ro" in rb and "as_uri()" in rb and "R.open_copy" in src)
    ok("E no network library or Kalshi call in the tool", not re.search(r"^\s*(import|from)\s+(requests|urllib|http|socket)", src, re.M) and "http" not in src.lower().replace("importlib", ""))
    ok("E the tool never writes the history file", not re.search(r"\.execute\(\s*[\"'](insert|update|delete|create|drop|alter)", src, re.I))
    eng = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    ok("E the engine does not know the tool (no live hook)", "gate_count_impact" not in eng)
    ok("E ap_gate still counts every quote (this PR changed no live behavior)", "_one_per_combo" not in eng.split("def ap_gate")[1].split("def fal_on")[0])


for n, f in (("A", a_no_difference), ("B", b_flip), ("C", c_mixed_sample_same_verdict), ("D", d_degraded_and_missing), ("E", e_safety)):
    section(n, f)
print("gate_count_impact_report tests done")
