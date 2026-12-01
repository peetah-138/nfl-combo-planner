# CHECK: group=engine
# tools/historical_priors.py on a synthetic history file: per-league hit rate / Wilson interval / fee-adjusted ROI are right,
# mixed-sport and unsettled quotes are left out, a thin league is flagged and shrunk toward the pool, the JSON file is written,
# the history file is never changed, no live file mentions the script, and its fee rate equals the engine's.
import os, re, json, sqlite3, tempfile, hashlib, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("HP", os.path.join(REPO, "tools", "historical_priors.py"))
HP = importlib.util.module_from_spec(spec); spec.loader.exec_module(HP)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
T = tempfile.mkdtemp(); path = os.path.join(T, "h.db"); outp = os.path.join(T, "p.json")
db = sqlite3.connect(path)
db.execute("create table quotes(ts real, source text, sport text, n int, legs text, stake real, pays real, fair real, kalshi real, pct real, hours real, outcome text, resolved real)")
db.execute("create table timing_log(key text primary key, league text, stake real, pl real, pl_real real, result text)")
def q(sport, stake, pays, out): db.execute("insert into quotes values(1,'x',?,2,'[]',?,?,?,?,?,1,?,1)", (sport, stake, pays, pays * .3, stake / pays, 0.9, out))
for i in range(40): q("nba", 2.0, 10.0, "won" if i < 10 else "lost")      # price .2, hit .25
for i in range(5): q("nhl", 2.0, 10.0, "won" if i < 1 else "lost")        # thin
q("nba,nfl", 2.0, 10.0, "won"); q("nba", 2.0, 10.0, None)                  # mixed and unsettled: ignored
db.execute("insert into timing_log values('a','nba',10,5,null,'won')"); db.execute("insert into timing_log values('b','nba',10,-10,-9,'lost')")
db.commit(); db.close()
h0 = hashlib.md5(open(path, "rb").read()).hexdigest()
R = HP.build(*HP.load(path))
nba, nhl = R["leagues"]["nba"], R["leagues"]["nhl"]
ok("nba n/hits", nba["n"] == 40 and nba["hits"] == 10, nba)
ok("mixed-sport and unsettled left out", "nba,nfl" not in R["leagues"] and R["all_leagues"]["n"] == 45)
ok("hit rate and interval", nba["hit_rate"] == .25 and nba["hit_ci95"][0] < .25 < nba["hit_ci95"][1], nba["hit_ci95"])
fee = 0.07 * .2 * .8
ok("fee-adjusted break-even", abs(nba["break_even"] - (.2 + fee)) < 1e-3 and abs(nba["edge"] - (.25 - .2 - fee)) < 1e-3, nba)
ok("roi after fee", abs(nba["roi"] - (.25 / .2 - 1 - fee / .2)) < 1e-3, nba["roi"])
ok("roi interval brackets roi", nba["roi_ci95"][0] <= nba["roi"] <= nba["roi_ci95"][1], nba["roi_ci95"])
ok("thin league flagged and shrunk toward the pool", nhl["thin"] and not nba["thin"] and nhl["shrunk_roi"] != nhl["roi"])
ok("timing roi uses pl_real when known", nba["timing_n"] == 2 and abs(nba["timing_roi"] - (-4 / 20)) < 1e-6, nba.get("timing_roi"))
ok("price buckets present", "0.90-1.00" in nba["by_pct"], nba["by_pct"])
ok("deterministic", HP.build(*HP.load(path)) == R)
ok("main writes the json", HP.main(["--db", path, "--out", outp]) == 0 and json.load(open(outp))["leagues"]["nba"]["n"] == 40)
ok("history file untouched", hashlib.md5(open(path, "rb").read()).hexdigest() == h0)
eng = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
ok("fee rate equals the engine's", float(re.search(r"^FEE_RATE = ([0-9.]+)", eng, re.M).group(1)) == HP.FEE_RATE)
live = [f for f in (os.path.join(REPO, "nfl_combo_planner.py"), os.path.join(REPO, "watcher", "combo_watcher.py")) if "historical_priors" in open(f).read()]
ok("no live file reads the script or its output", not live, live)
src = open(os.path.join(REPO, "tools", "historical_priors.py")).read()
ok("no network or order code in the script", not re.search(r"urllib|requests|socket|http\.client|subprocess", src))
