# CHECK: group=engine
# Privacy: real account amounts never reach the server logs (the Air's read_prod_logs.py exposes them). (1) the paper exposure
# line, fed a bankroll, a biggest-game amount, a day total and settled money, prints no `$` amount; (2) every audited log/print
# call site in the engine, the watcher and tools/*.py is scanned for a dollar literal or money-formatter in its format strings,
# against a short allowlist of reviewed, non-account lines (market prices of held bets, research tools on public data).
import os, re, ast, glob, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))

info = {"bank": 1234.0, "both_held": ["AAA@BBB"], "stacked": 2, "top_game": ("CCC@DDD", 321.0), "day_cost": 456.0}
summ = {"n": 9, "ambiguous": 1,
        "blocked": {"n": 4, "settled": 60, "net": -77.0, "staked": 888.0, "roi": -0.09},
        "all": {"n": 9, "roi": 0.02}}
for label, i, sm in [("full", info, summ), ("gain", info, dict(summ, blocked=dict(summ["blocked"], net=55.0, roi=0.05))),
                     ("no summary", info, None), ("no bank", dict(info, bank=0), summ)]:
    line = E.exposure_paper_line(i, sm)
    ok("exposure line (%s) has no dollar sign" % label, "$" not in line and not re.search(r"\d+\.\d\d", line), line)
ok("the exposure line still says what it found", "CCC@DDD" in E.exposure_paper_line(info, summ) and "amount not logged" in E.exposure_paper_line(info, summ))

# static scan: no `$` in the string literals of a log/print call, and no money formatter inside one
CALL = re.compile(r"(^|\.)(log\w*|print|console_note|autopilot_log)$")
MONEY = re.compile(r"\b(money|usd|usd_signed|_expo_money|fmt_money)\(")
ALLOW = {  # (file, text fragment) reviewed: market prices of held bets or public-data research output, not account amounts
    ("nfl_combo_planner.py", "cents per $1 staked"), ("tools/kalshi_history_replay.py", "cents per $1 staked"),
    ("tools/kalshi_history_replay.py", "1c/$1 over hold"),
    ("watcher/combo_watcher.py", "real offer for"),
}
bad = []
for f in ["nfl_combo_planner.py", "watcher/combo_watcher.py"] + sorted(glob.glob("tools/**/*.py", recursive=True)):
    path = os.path.join(os.environ.get("REPO", "."), f)
    src = open(path).read()
    for n in ast.walk(ast.parse(src)):
        if isinstance(n, ast.Call) and CALL.search(ast.unparse(n.func)):
            seg = ast.get_source_segment(src, n) or ""
            lits = "".join(c.value for c in ast.walk(n) if isinstance(c, ast.Constant) and isinstance(c.value, str))
            if ("$" in lits or MONEY.search(seg)) and not any(fl == f and frag in seg for fl, frag in ALLOW):
                bad.append("%s:%d %s" % (f, n.lineno, " ".join(seg.split())[:90]))
ok("no audited log/print call prints a dollar amount", not bad, bad)
