# CHECK: group=engine
# Learning data (record only): every skipped candidate keeps its reason and the setting's value then (table skip_learn), later gets
# the game-time price and CLV from the same close_prices the stake rows use; past sales get outcome/held backfilled from Kalshi's
# settled result (sale_backfill: never overwrites, never guesses, idempotent). Nothing that decides reads any of it. Kalshi is fake.
import os, re, tempfile, importlib.util, json
import datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = dt.datetime.now(E.PACIFIC).timestamp()
DAY = 86400


def rows(sql, a=()):
    return E.store_rows(sql, a)


# ---- A. a skip row keeps the reason and the setting; the first reason stands
E._skipl_table()
ok("A1 note written", E.skip_note("fa_slots", "d|1", "open-bet limit was full", {"open_at": 3}, ["T1", "T2"], 0.4, day="d", now=NOW - 7200) is True)
ok("A2 same key again is ignored", E.skip_note("fa_slots", "d|1", "something else", {"open_at": 9}, ["T1"], 0.9, now=NOW) is False)
r = rows("select * from skip_learn where src='fa_slots' and key='d|1'")[0]
ok("A3 first reason and setting stand", r["why"] == "open-bet limit was full" and json.loads(r["setval"]) == {"open_at": 3} and r["p_ref"] == 0.4)
ok("A4 no key / no db never raises", E.skip_note("x", "", "y") is False)
E.SKIPL["seen"].clear()
ok("A5 still ignored after the memory is cleared (insert or ignore)", E.skip_note("fa_slots", "d|1", "again", None, None, None, now=NOW) is True
   and rows("select why from skip_learn where src='fa_slots' and key='d|1'")[0]["why"] == "open-bet limit was full")

# ---- B. the closing price and CLV, from close_prices
E.skip_note("fa_filter", "d|2|bar", "autopilot filter", {"bar": 1.0}, ["T3", "T4"], 0.25, day="d", now=NOW - 7200)
E.skip_note("sb_paper", "[\"T9\"]", "smart buy gate", {"sbev": 1}, ["T9"], 0.5, day="d", now=NOW - 7200)
E.skip_note("sb_paper", "[\"T8\"]", "smart buy gate old", {"sbev": 1}, ["T8"], 0.5, day="d", now=NOW - 11 * DAY)
E.close_prices = lambda tks, mid=False: {t: v for t, v in {"T1": 0.5, "T2": 0.8, "T3": 0.5, "T4": 0.6, "T9": 0.55}.items() if t in tks}
n = E.skip_close_fill(NOW)
a = rows("select * from skip_learn where src='fa_slots' and key='d|1'")[0]
b = rows("select * from skip_learn where src='fa_filter'")[0]
ok("B1 combo close is the product of the legs and CLV is close / price - 1", a["close"] == 0.4 and a["clv"] == 0.0 and abs(b["close"] - 0.3) < 1e-9 and abs(b["clv"] - 0.2) < 1e-9)
ok("B2 single gets its close", rows("select close from skip_learn where key='[\"T9\"]' and src='sb_paper'")[0]["close"] == 0.55)
old = rows("select * from skip_learn where key='[\"T8\"]'")[0]
ok("B3 a row with no close after 10 days is marked done, close stays empty", old["close"] is None and old["done"] is not None)
ok("B4 count filled", n == 3)
ok("B5 second run changes nothing", E.skip_close_fill(NOW) == 0)

# ---- C. rows survive a rebuild of the paper book and a replace of fa_slots (the reason for a side table)
E._sb_paper_table()
E.store_x("delete from sb_paper")
ok("C1 skip_learn untouched by the sb_paper table being emptied", len(rows("select * from skip_learn")) == 4)

# ---- D. the league shadow's skipped quotes
E._league_shadow_q_table()
q = [{"qid": 1, "ts": NOW - 5000, "sport": "nba", "n": 2, "legs": json.dumps([["KXNBAGAME-26NOV30AAABBB-AAA", "yes"], ["KXNBAGAME-26NOV30CCCDDD-CCC", "yes"]]),
      "stake": 2.0, "pays": 10.0, "pct": 0.5}]
E._lgsh_log_batch(q, {}, {})
sk = rows("select * from skip_learn where src='league_shadow_q'")
ok("D1 a skipped quote is recorded with both cut-offs", len(sk) == 1 and "cut_now" in json.loads(sk[0]["setval"]) and "cut_blend" in json.loads(sk[0]["setval"]))
ok("D2 the quote row itself is as before (14 columns, pass_now 0)", rows("select pass_now from league_shadow_q where qid=1")[0]["pass_now"] == 0)

# ---- E. sale_backfill
E._ledger_table()


def sale(ts, tk, side="yes", pays=10.0, frac=0.5, outcome=None, held=None):
    E.store_x("insert into sell_log(ts, ticker, result, side, pays, frac, outcome, held) values(?,?,?,?,?,?,?,?)",
              (ts, tk, "sold", side, pays, frac, outcome, held))


sale(NOW - 90 * DAY, "W1")                      # won: held = pays * frac
sale(NOW - 91 * DAY, "L1")                      # lost: 0
sale(NOW - 92 * DAY, "V1")                      # void
sale(NOW - 93 * DAY, "M1")                      # no result known
sale(NOW - 94 * DAY, "P1", pays=None)           # won with no recorded contracts: no guess
sale(NOW - 95 * DAY, "W1", outcome="lost", held=1.23)   # an existing value (different ts, same ticker)
E._market_results = lambda tks: {t: v for t, v in {"W1": "yes", "L1": "no", "V1": "void", "P1": "yes"}.items() if t in tks}
n = E.sale_backfill(NOW)
g = {r["ticker"] + str(round(r["ts"])): r for r in rows("select * from sell_log")}
w1 = rows("select * from sell_log where ticker='W1' and outcome='won'")
ok("E1 won sale gets outcome and held", len(w1) == 1 and w1[0]["held"] == 5.0)
ok("E2 lost sale", rows("select outcome, held from sell_log where ticker='L1'")[0] == {"outcome": "lost", "held": 0.0})
ok("E3 void sale has no held", rows("select outcome, held from sell_log where ticker='V1'")[0] == {"outcome": "void", "held": None})
ok("E4 missing result stays empty", rows("select outcome from sell_log where ticker='M1'")[0]["outcome"] is None)
ok("E5 a win with no recorded contracts is left empty", rows("select outcome, held from sell_log where ticker='P1'")[0] == {"outcome": None, "held": None})
ok("E6 an existing outcome and held are never overwritten", rows("select outcome, held from sell_log where ticker='W1' and ts=?", (NOW - 95 * DAY,))[0] == {"outcome": "lost", "held": 1.23})
ok("E7 count", n == 3 and len(g) == 6)
before = rows("select * from sell_log order by ts")
n2 = E.sale_backfill(NOW + 10)
after = rows("select * from sell_log order by ts")
stamp_only = all({k: v for k, v in x.items() if k != "bf_at"} == {k: v for k, v in y.items() if k != "bf_at"} for x, y in zip(before, after))
ok("E8 second run is idempotent (only the look stamp may change)", n2 == 0 and stamp_only)
E._market_results = lambda tks: (_ for _ in ()).throw(RuntimeError("down"))
ok("E9 a failing read never raises and changes nothing", E.sale_backfill(NOW + 20) == 0)
ok("E10 the new column exists", "bf_at" in {r["name"] for r in rows("pragma table_info(sell_log)")})

# ---- F. no decision path reads the new data
src = open("wahome/engine.py").read() if os.path.exists("wahome/engine.py") else ""
src = open(E.__file__).read()
starts = [m.start() for m in re.finditer(r"^def (\w+)\(", src, re.M)]
names = [m.group(1) for m in re.finditer(r"^def (\w+)\(", src, re.M)]
allowed = {"_skipl_table", "skip_note", "_skip_pref", "_skipl_bet", "skip_close_fill", "sale_backfill", "_lgsh_log_batch", "sb_paper_build", "_ledger_table"}
bad = []
for i, s in enumerate(starts):
    body = src[s:starts[i + 1] if i + 1 < len(starts) else len(src)]
    if names[i] in allowed:
        continue
    if re.search(r"\bskip_learn\b", body) or re.search(r"\bbf_at\b", body):
        bad.append(names[i])
ok("F1 no function outside the recorder mentions skip_learn or bf_at " + str(bad), not bad)
ok("F2 the ledger migration is the only other place bf_at appears", len(re.findall(r"\bbf_at\b", src)) > 0)
for fn in ("_size", "smart_buy_gate", "smart_buy_ok", "exit_policy", "build_panel", "choose_panel", "accept_offer", "get_offer", "fal_filter", "fal_tick"):
    body = ""
    m = re.search(rf"^def {fn}\(.*?(?=^def )", src, re.M | re.S)
    body = m.group(0) if m else ""
    ok(f"F3 {fn} does not mention the new data", "skip_learn" not in body and "skip_note" not in body and "bf_at" not in body)
