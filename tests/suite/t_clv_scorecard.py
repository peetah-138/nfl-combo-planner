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
ok("summary: plain English, with sample sizes, losers and non-losers", len(top) <= 5 and any("clearly behind the close" in t and "40 bets" in t and "95% band" in t for t in top)
   and any("clearly ahead of the close" in t for t in top) and not any("LOSES" in t for t in top), top)
text = CS.render(rep)
x = real["crosses"]["league x bet type"]
ok("cross: league x bet type, worst first, thin groups counted not listed", [(g["league"], g["type"], g["clv_c"], g["verdict"]) for g in x["groups"]]
   == [("nhl", "4+", -5.0, "losing"), ("nba", "single", 5.0, "fine")] and x["too_few"] == 1, x)
y = real["crosses"]["league x bet type x timing"]["groups"]
ok("cross: with timing", [(g["league"], g["age"]) for g in y] == [("nhl", "6-24h"), ("nba", "1-6h")], y)
ok("cross shown, with the luck warning", "nhl, 4+ legs, 6-24 hours before" in text and "by luck alone" in text)
ok("too-few flag shown", "too few closes" in text and "What is behind the close" in text)
ok("column heads and footer state the different subsets", "CLV c (w/close)" in text and "net c/ct (settled)" in text
   and "Footer: CLV is averaged over bets with a closing price; net c/ct" in text and "close %" in text)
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

# (1) tiny negative is not a loss: wording is plain, shows the band; a tiny but clear gap is called tiny
tiny = [{"clv": -0.4 + (5.0 if i % 2 else -5.0), "net": None, "contracts": None, "live": False} for i in range(40)]
st = CS.stats(tiny)
ok("tiny negative inside band is unclear, 'slightly behind, can't tell from noise'",
   CS.verdict(st) == "unclear" and "slightly behind the close, can't tell from noise" in CS._phrase(st, "unclear") and CS._band(st).count("to") == 1, st)
tight = [{"clv": -0.4, "net": None, "contracts": None, "live": False} for _ in range(40)]
tight[0]["clv"] = -0.41
st2 = CS.stats(tight)
ok("clear but under 1c is called tiny, not 'clearly'", CS.verdict(st2) == "losing" and "tiny" in CS._phrase(st2, "losing"), CS._phrase(st2, "losing"))
ok("big clear gap says clearly behind", "clearly behind" in CS._phrase(CS.stats([{"clv": -5.0 + (i % 2) * .1, "net": None, "contracts": None, "live": False} for i in range(40)]), "losing"))
# (2) CLV too few vs net too few judged separately: 67 singles, 10 with a close, 66 settled
def mk(i, close, settled=True):
    return CS.normalise({"mode": "real", "kind": "single", "league": "nba", "bucket": "1-6h", "p_buy": 0.5, "close": close, "stake": 5.0,
                         "result": "won" if settled else None, "pl": 5.0}, {})
sep = CS.stats([mk(i, 0.55 if i < 10 else None, settled=i < 66) for i in range(67)])
ok("CLV too few but net not", sep["few_clv"] and not sep["few_net"] and sep["clv_n"] == 10 and sep["settled"] == 66, sep)
nt = CS._note(sep)
ok("note names CLV too few (10 of 30) and not net", "CLV: too few closes (10 of 30)" in nt and "net: too few" not in nt, nt)
few_net = CS.stats([mk(i, 0.55, settled=i < 5) for i in range(40)])
ok("net too few but CLV fine", not few_net["few_clv"] and few_net["few_net"] and "net: too few settled (5 of 30)" in CS._note(few_net))
# (3) uneven coverage warned, coverage % shown; live buys do not count against coverage
unev = CS.stats([mk(i, 0.55 if i < 73 else None) for i in range(142)])
ok("73 of 142 closes: 51% and uneven", unev["cover"] == round(73 / 142, 3) and unev["uneven"] and "coverage uneven" in CS._note(unev), unev)
full = CS.stats([mk(i, 0.55) for i in range(40)])
ok("full coverage not flagged", full["cover"] == 1.0 and not full["uneven"])
livers = CS.stats([CS.normalise({"mode": "real", "kind": "single", "p_buy": 0.4, "bucket": "live", "live": 1}, {}) for _ in range(5)])
ok("live-only group has no coverage figure and no warning", livers["cover"] is None and not livers["uneven"])
ok("coverage column and warning in the text", "close %" in text and "51%" in CS.render({"min_n": 30, "n": 142, "modes": {"real": {
   "all": unev, "cuts": {"league": {"nba": unev}}, "summary": {"top": [], "unclear": 0, "too_few": 0}}}}))
# (5) unknown league, bet type, timing: kept in an 'unknown' bucket, not dropped
unk = CS.build([{"key": "k1", "mode": "real", "league": None, "kind": None, "bucket": "weird", "p_buy": 0.5, "close": 0.5, "stake": 1.0,
                 "result": "won", "pl": 1.0}], [])["modes"]["real"]["cuts"]
ok("unknown league bucket", unk["league"]["unknown"]["n"] == 1 and "other" not in unk["league"], list(unk["league"]))
ok("unknown bet type bucket", unk["bet type"]["?"]["n"] == 1 and CS._name("bet type", "?") == "Unknown type")
ok("unknown timing bucket, shown in render", unk["entry age"][None]["n"] == 1 and "Unknown timing" in CS.render(CS.build(
   [{"key": "k1", "mode": "real", "bucket": "weird", "p_buy": 0.5}], [])))
ok("unknown league shown in render", "unknown" in CS.render(CS.build([{"key": "k1", "mode": "real", "p_buy": 0.5}], [])))

# (#1404) pathlib as_uri: a folder name with a space, # or ? still opens read-only
import shutil
odd = os.path.join(tempfile.mkdtemp(), "a b#c?d"); os.makedirs(odd)
shutil.copy(DB, os.path.join(odd, "h.db"))
ok("a path with a space, # and ? opens read-only", CS.from_db(os.path.join(odd, "h.db")) is not None)
ok("the scorecard builds its URI with as_uri", "as_uri()" in open(os.path.join(REPO, "tools", "clv_scorecard.py")).read())

# --since / --until: bet days, inclusive, filtered in the query
w = sqlite3.connect(DB)
w.execute("update timing_log set day='2026-12-10' where league='nhl'")
w.execute("update timing_log set day='2026-12-19' where league!='nhl'")
w.commit(); w.close()
n_of = lambda **k: CS.build(*CS.from_db(DB, **k))["n"]
ok("since and until are inclusive and split the bets", n_of(since="2026-12-19") == 51 and n_of(until="2026-12-10") == 40
   and n_of(since="2026-12-10", until="2026-12-19") == 91 and n_of(since="2026-12-20") == 0)
ok("no dates: the query is unchanged", CS.timing_sql() == CS.TIMING_SQL)
try:
    CS.timing_sql(since="x' or '1'='1"); bad_date = False
except ValueError:
    bad_date = True
ok("a junk date never reaches the query", bad_date)
w = sqlite3.connect(DB)
w.execute("update panel set day='2026-12-19'")
w.commit(); w.close()
ok("the leg counts are cut to the same days", len(CS.from_db(DB, since="2026-12-19")[1]) == 91
   and CS.from_db(DB, until="2026-12-18")[1] == [] and CS.legs_sql() == CS.LEGS_SQL)
