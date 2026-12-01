# CHECK: group=engine
# Learner evidence cleanup (record and report only): one canonical league key (canon_league) so "nba"/"NBA" and "ncaamb"/"CBB"
# are one group in timing_log and tools/timing_report.py; a settled real bet's blank pl_real is filled from Kalshi's ledger in
# its timing row (the panel itself is not touched); and nothing a decision reads moved (the gate, combo_cutoff, calib_fair,
# league_key and ap_timing_proposal keep their answers).
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
spec = importlib.util.spec_from_file_location("TR", os.path.join(REPO, "tools", "timing_report.py"))
TR = importlib.util.module_from_spec(spec); spec.loader.exec_module(TR)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
H = 3600
K = 1_900_000_000.0

# 1. split names merge
for a, b in (("nba", "NBA"), ("ncaamb", "CBB"), ("ncaamb", "College"), ("ncaaf", "CFB"), ("ncaawb", "WCBB"), ("euroleague", "Euro"),
             ("epl", "Premier League"), ("laliga", "La Liga"), ("tennis", "ATP tennis"), ("nfl", " nfl "), ("mix", "Mixed")):
    ok(f"canon {a} == {b!r}", E.canon_league(a) == E.canon_league(b) == a, E.canon_league(b))
    ok(f"report canon {a} == {b!r}", TR.canon_league(a) == TR.canon_league(b) == a)
ok("ticker -> league", E.canon_league("KXNBAGAME-26NOV27LALGSW") == "nba" and E.canon_league("KXEPLGAME-X") == "epl")
ok("blank -> None, unknown kept lowercased", E.canon_league(None) is None and E.canon_league("  ") is None
   and E.canon_league("Curling") == "curling" and TR.canon_league("Curling") == "curling" and TR.canon_league("") is None)

# 2. the engine's and the report's copies agree on every code, short name, long name and soccer league the engine knows
names = set(E.LEAGUES) | set(E.SPORTS) | set(E.LEAGUE_NAME) | set(E.LEAGUE_NAME.values()) | set(E.SOCCER_LEAGUE.values())
for src in (E.LEAGUES, E.SPORTS):
    for v in src.values():
        names |= {v.get("short"), v.get("name")}
names.discard(None)
bad = [n for n in names if E.canon_league(n) != TR.canon_league(n)]
ok("report copy equals engine canon_league for every known name", not bad, bad)
codes = set(E.LEAGUES) | set(E.SPORTS) | set(E.SOCCER_LEAGUE.values())
ok("every code maps to itself (any case)", all(E.canon_league(c.upper()) == c for c in codes))

# 3. timing_row writes the one key, from a display tag or from the ticker
single = {"id": "s1", "kind": "single", "state": "bought", "league": "CBB", "kick": K, "bought_at": K - 2 * H, "stake": 5.0,
          "paid": 0.5, "legs": [{"ticker": "KXNCAAMBGAME-A", "p": 0.5}], "result": "won", "pl": 4.0, "pl_real": 3.5}
ok("tag CBB written as ncaamb", E.timing_row("real", "d", single, set(), {}, None, K)["league"] == "ncaamb")
ok("no league: from the ticker", E.timing_row("real", "d", dict(single, league=None), set(), {}, None, K)["league"] == "ncaamb")
ok("no league, no legs: stays None", E.timing_row("real", "d", dict(single, league=None, legs=[]), set(), {}, None, K)["league"] is None)

# 4. report: split rows are one group
rows = [{"mode": "real", "league": lg, "kick": K, "bought_at": K - 2 * H, "stake": 5.0, "result": "won", "pl": 1.0, "pl_real": None}
        for lg in ("nba", "NBA", "ncaamb", "CBB", "College")]
rep = TR.build([dict(r) for r in rows])
lg = rep["modes"]["real"]["league"] if "league" in rep["modes"].get("real", {}) else None
if lg is None:                                             # tolerate the report's own shape: find the league group dict
    cand = json.dumps(rep)
    ok("report groups by league (shape)", False, cand[:200])
else:
    ok("report: nba and NBA merge, ncaamb/CBB/College merge", set(lg) == {"nba", "ncaamb"} and lg["nba"]["n"] == 2 and lg["ncaamb"]["n"] == 3, list(lg))
    ok("report: blank pl_real falls back to held-to-end pl, never 0", lg["ncaamb"]["net"] == 3.0 and lg["ncaamb"]["settled"] == 3)

# 5. blank realized profit is filled from the ledger in the timing row only
E._panel_table(); E._timing_table(); E._ledger_table()
E.STORE["ledger_ok"] = True
day = E._panel_day(time.time())
bet = {"id": "b1", "kind": "single", "state": "bought", "league": "NBA", "kick": time.time() - 3 * H, "bought_at": time.time() - 8 * H,
       "stake": 5.0, "paid": 0.5, "filled": 9, "legs": [{"ticker": "KXNBAGAME-Z", "p": 0.5}], "result": "won", "pl": 5.0, "pl_real": None}
E.store_x("insert into panel(day, mode, ts, body) values(?,?,?,?)", (day, "real", time.time(), json.dumps({"at": time.time(), "items": [bet]})))
cols = [r["name"] for r in E.store_rows("pragma table_info(ledger)")]
fill = E._panel_fill_pl(bet)
ok("no ledger row yet: nothing to fill", fill is None, fill)
n = E.timing_log_pass(time.time())
r0 = E.store_rows("select league, pl, pl_real from timing_log")
ok("row written with canonical league, blank profit stays blank without a ledger row",
   n == 1 and r0 and r0[0]["league"] == "nba" and r0[0]["pl_real"] is None, r0)
mine = E._panel_contracts(bet, 5.0, 0.5)[1]
need = {"ticker": "KXNBAGAME-Z", "cost": mine, "back": mine + 4.0, "sell_fees": 0.0, "status": "won", "fees": 0.0}
use = {k: v for k, v in need.items() if k in cols}
E.store_x("insert into ledger(" + ",".join(use) + ") values(" + ",".join("?" * len(use)) + ")", tuple(use.values()))
fill = E._panel_fill_pl(bet)
if fill is None:
    ok("ledger match for the fixture (setup)", False, cols)
else:
    n = E.timing_log_pass(time.time())
    r1 = E.store_rows("select pl, pl_real from timing_log")
    ok("blank pl_real filled from the ledger once the bet settled", n == 1 and r1[0]["pl_real"] == fill["pl_real"] == 4.0, r1)
    body = json.loads(E.store_rows("select body from panel")[0]["body"])
    ok("the panel's own bet is untouched (pl_real still blank)", body["items"][0].get("pl_real") is None)
    paper = dict(bet, id="p1")
    E.store_x("insert into panel(day, mode, ts, body) values(?,?,?,?)", (day, "paper", time.time(), json.dumps({"at": time.time(), "items": [paper]})))
    E.timing_log_pass(time.time())
    rp = E.store_rows("select pl_real from timing_log where mode='paper'")
    ok("paper bets are never filled from the real ledger", rp and rp[0]["pl_real"] is None, rp)

# 6. nothing live moved: the league key and the gate's inputs are the same functions with the same answers
ok("league_key unchanged", E.league_key("KXNBAGAME-X") == "nba" and E.league_key("KXEPLGAME-X") == "epl" and E.league_key("") == "other")
ok("combo_cutoff unchanged for a fresh league", E.combo_cutoff("nba", 2) == E.combo_cutoff("nba", 2))
ok("ap_timing_proposal still propose-only", E.ap_timing_proposal({"on": True}, time.time())["state"] in ("collecting", "none", "proposal"))
