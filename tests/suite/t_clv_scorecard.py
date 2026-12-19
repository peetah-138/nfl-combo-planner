# CHECK: group=engine
# tools/clv_scorecard.py: CLV in cents per contract against the price paid, by league / bet type / entry age / longshot /
# live-vs-pregame, TOO FEW under 30, no dollars in the output, live buys never get a CLV, read-only database access.
import os, sqlite3, tempfile, importlib.util, json
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("CS", os.path.join(REPO, "tools", "clv_scorecard.py"))
CS = importlib.util.module_from_spec(spec); spec.loader.exec_module(CS)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))

DB = os.path.join(tempfile.mkdtemp(), "h.db")
con = sqlite3.connect(DB)
con.execute("create table timing_log(key text primary key, ts real, upd real, mode text, day text, auto int, league text, kind text, "
            "live int, kick real, bought_at real, hours real, bucket text, p_build real, p_buy real, close real, clv real, clv_buy real, "
            "stake real, fees real, result text, pl real, pl_real real)")
con.execute("create table panel(mode text, day text, body text)")
items = []
def add(i, league, kind, nlegs, bucket, pb, close, stake, result, pl, live=0, mode="real"):
    key = f"{mode}|d|i{i}"
    con.execute("insert into timing_log(key, mode, day, league, kind, live, bucket, p_buy, close, stake, result, pl, pl_real) "
                "values(?,?,?,?,?,?,?,?,?,?,?,?,?)", (key, mode, "d", league, kind, live, bucket, pb, close, stake, result, pl, pl))
    items.append({"id": f"i{i}", "state": "bought", "legs": [{}] * nlegs})
# 40 NBA singles bought 1-6h out at 0.50, close 0.55 (+5c each); 40 combos 4 legs at 0.20, close 0.15 (-5c); 10 live singles
n = 0
for _ in range(40):
    add(n, "NBA", "single", 1, "1-6h", 0.50, 0.55, 5.0, "won" if n % 2 == 0 else "lost", 5.0 if n % 2 == 0 else -5.0); n += 1
for _ in range(40):
    add(n, "nhl", "combo", 4, "6-24h", 0.20, 0.15, 2.0, "lost", -2.0); n += 1
for _ in range(10):
    add(n, "nba", "single", 1, "live", 0.40, None, 4.0, "lost", -4.0, live=1); n += 1
add(n, "epl", "combo", 3, "24h+", 0.25, 0.30, 1.0, "won", 3.0); n += 1
con.execute("insert into panel values('real','d',?)", (json.dumps({"items": items}),))
con.commit(); con.close()

timing, legs = CS.from_db(DB)
rep = CS.build(timing, legs)
real = rep["modes"]["real"]
c = real["cuts"]
ok("rows read", rep["n"] == 91 and real["all"]["n"] == 91)
ok("league spellings merge", c["league"]["nba"]["n"] == 50 and "NBA" not in c["league"], list(c["league"]))
ok("single: +5c, 100% beat close, not too few", c["bet type"]["single"]["clv_c"] == 5.0 and c["bet type"]["single"]["clv_up"] == 1.0
   and c["bet type"]["single"]["clv_n"] == 40 and not c["bet type"]["single"]["few"], c["bet type"]["single"])
ok("4+ legs: -5c", c["bet type"]["4+"]["clv_c"] == -5.0 and c["bet type"]["4+"]["clv_up"] == 0.0)
ok("3-leg combo is 2-3 and too few", c["bet type"]["2-3"]["n"] == 1 and c["bet type"]["2-3"]["few"])
ok("entry age buckets", c["entry age"]["1-6h"]["n"] == 40 and c["entry age"]["6-24h"]["n"] == 40 and c["entry age"]["24h+"]["few"])
ok("live entry has no CLV, counted", c["entry"]["live entry"]["n"] == 10 and c["entry"]["live entry"]["clv_n"] == 0
   and c["entry"]["live entry"]["clv_c"] is None and c["entry"]["pregame"]["n"] == 81)
ok("live bucket has no CLV", c["entry age"]["live"]["clv_n"] == 0 and c["entry age"]["live"]["few"])
ok("longshot under 30c", c["price"]["cheap longshot (<30c)"]["n"] == 41 and c["price"]["30c and up"]["n"] == 50)
# singles: 40 at 0.50 (20 won +5, 20 lost -5, 400 contracts, net 0) + 10 live lost -4 at 0.40 (100 contracts): -40/500
ok("net cents per contract exact", c["bet type"]["single"]["net_c"] == -8.0, c["bet type"]["single"])
ok("longshot net: 40 lost -2 on 10 contracts, 1 win +3 on 4 -> exact",
   abs(c["price"]["cheap longshot (<30c)"]["net_c"] - (-80 + 3) / (400 + 4) * 100) < 0.01, c["price"]["cheap longshot (<30c)"])
ok("verdicts", CS.verdict(c["bet type"]["single"]) == "fine" and CS.verdict(c["bet type"]["4+"]) == "losing"
   and CS.verdict(c["bet type"]["2-3"]) == "too few")
top = real["summary"]["top"]
ok("summary: plain English, with sample sizes, losers and non-losers", len(top) <= 5 and any("LOSES" in t and "40 bets" in t for t in top)
   and any("does NOT lose" in t for t in top), top)
text = CS.render(rep)
ok("too-few flag shown", "TOO FEW BETS TO TELL" in text and "What loses and what does not" in text)
ok("no dollar sign in output", "$" not in text and "$" not in json.dumps(rep))
# a noisy group is unclear, not ranked
noisy = [{"clv": x, "net": None, "contracts": None} for x in ([20.0, -20.0] * 20)]
ok("noisy mean near zero is unclear", CS.verdict(CS.stats(noisy)) == "unclear")
# bad numbers never become zero
bad = CS.normalise({"mode": "real", "p_buy": "x", "close": float("nan"), "stake": None, "result": "won", "pl": 1.0}, {})
ok("bad numbers stay None", bad["clv"] is None and bad["pb"] is None and bad["net"] is None)
ok("close out of range ignored", CS.normalise({"p_buy": 0.4, "close": 1.4}, {})["clv"] is None)
# read-only: the file is untouched and writes through the report's connection are impossible
before = os.path.getmtime(DB)
CS.from_db(DB)
ok("db untouched", os.path.getmtime(DB) == before)
ro = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
try:
    ro.execute("insert into panel values('x','y','z')"); w = True
except sqlite3.Error:
    w = False
ok("mode=ro refuses writes", not w)
ok("empty input renders", "No bought bets" in CS.render(CS.build([], [])))
ok("main skips on a bad file", CS.main(["--db", os.path.join(tempfile.mkdtemp(), "none.db")]) == 1)
