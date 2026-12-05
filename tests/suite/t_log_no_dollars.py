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

# (2) the decision log's numeric fields and the flex-sale text, which also reaches the log as a note
src = open(os.path.join(os.environ.get("REPO", "."), "nfl_combo_planner.py")).read()
tree = ast.parse(src)
bad2 = []
for n in ast.walk(tree):
    if isinstance(n, ast.Call) and ast.unparse(n.func) == "log_decision":
        seg = ast.get_source_segment(src, n) or ""
        keys = {k.value for d in ast.walk(n) if isinstance(d, ast.Dict) for k in d.keys if isinstance(k, ast.Constant)}
        if keys & {"est", "bar"} or ("REAL OFFER" in seg and "offer" in keys):
            bad2.append("%d dollar-valued key %s" % (n.lineno, sorted(keys & {"est", "bar", "offer"})))
    if isinstance(n, ast.Subscript) and ast.unparse(n.value) == "rec" and isinstance(n.slice, ast.Constant) and n.slice.value in ("est", "bar") \
            and isinstance(getattr(n, "ctx", None), ast.Store):
        bad2.append("%d rec[%r] stored" % (n.lineno, n.slice.value))
    if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id == "extra" and MONEY.search(ast.get_source_segment(src, n) or ""):
        bad2.append("%d flex `extra` text carries money" % n.lineno)
ok("no log_decision record carries an est/bar/offer dollar field on the REAL OFFER lines, and the flex text has no amount", not bad2, bad2)

# (#165) the watcher's "real offer for ..." line prints cents a contract, never the held bet's dollar total (that shows its size)
wsrc = open(os.path.join(os.environ.get("REPO", "."), "watcher/combo_watcher.py")).read()
seg = wsrc.split('log(f"real offer for', 1)[1].split("\n")[0] if 'log(f"real offer for' in wsrc else ""
ok("real offer line is in the source and has no dollar sign or total", bool(seg) and "$" not in seg and ":.2f" not in seg, seg)
ok("real offer line says cents a contract", "a contract" in seg and "* 100" in seg, seg)
