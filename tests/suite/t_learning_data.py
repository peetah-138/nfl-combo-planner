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
ok("D2 the quote row itself still has pass_now 0", rows("select pass_now from league_shadow_q where qid=1")[0]["pass_now"] == 0)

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
E._market_results = lambda tks, failed=None: {t: v for t, v in {"W1": "yes", "L1": "no", "V1": "void", "P1": "yes"}.items() if t in tks}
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
stamp_only = all({k: v for k, v in x.items() if k not in ("bf_at", "bf_n")} == {k: v for k, v in y.items() if k not in ("bf_at", "bf_n")} for x, y in zip(before, after))
ok("E8 second run is idempotent (only the look stamp may change)", n2 == 0 and stamp_only)
E._market_results = lambda tks, failed=None: (_ for _ in ()).throw(RuntimeError("down"))
ok("E9 a failing read never raises and changes nothing", E.sale_backfill(NOW + 20) == 0)
ok("E10 the new column exists", "bf_at" in {r["name"] for r in rows("pragma table_info(sell_log)")})

# ---- F. no decision path reads the new data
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
for fn in ("_size", "smart_buy_gate", "smart_buy_ok", "exit_policy", "build_panel", "choose_panel", "accept_offer", "get_offer", "fal_filter",
           "_buy_panel_bet", "single_sell_reason", "autosell_pass", "more_settled"):
    m = re.search(rf"^def {fn}\(.*?(?=^def )", src, re.M | re.S)
    body = m.group(0) if m else None
    ok(f"F3 {fn} exists and does not mention the new data",
       body is not None and "skip_learn" not in body and "skip_note" not in body and "bf_at" not in body and "SKIPL" not in body)

# ---- G. the real hooks write rows (not only skip_note called by hand)
E.store_x("delete from skip_learn")
E.SKIPL["seen"].clear()
E._fa_slot_table()
E.fa_slot_skips([{"id": "g1", "kind": "combo", "stake": 5.0, "pays": 9.0, "legs": [{"ticker": "GT1"}, {"ticker": "GT2"}]}], 0,
                {"room": 30.0, "free": 100.0}, 15, {"at": NOW}, NOW)
g = rows("select * from skip_learn where src='fa_slots'")
ok("G1 fa_slot_skips writes a skip_learn row with the open-bet setting", len(g) == 1 and "open_at" in json.loads(g[0]["setval"]) and json.loads(g[0]["legs"]) == ["GT1", "GT2"])

E.smart_buy_gate = lambda c, now=None, on=None: (False, "no likely profit")
E.sb_dial = lambda tks, now=None: {"level": 2, "key": "nba"}
kept, sk = E.smart_buy_filter([{"id": "single:G2", "kind": "single", "price": 0.4, "legs": [{"ticker": "GT3", "pick": "x"}]}], NOW)
g = rows("select * from skip_learn where src='fa_filter'")
ok("G2 smart_buy_filter writes a row with the dial's level and the reason", len(g) == 1 and json.loads(g[0]["setval"]).get("sbev") == 2
   and g[0]["why"] == "no likely profit" and len(sk) == 1 and not kept)

E._exit_shadow_table()
E.store_x("delete from exit_shadow"); E.store_x("delete from sb_paper")
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.save_json(E.SIZING_FILE, {"base": 1000.0})
K = NOW - 2 * DAY
E.store_x("insert into exit_shadow(ts, cand, source, league, kind, tickers, kick, price, fair, ev, route, old, new, ver, pays, res, outcome, grade, skip) "
          "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (K - 600, "panel:GT4", "panel", "nhl", "single", json.dumps(["KXNHLGAME-26NOV19G9-A"]), K, 0.5, 0.55, 0.3, "hold", 1, 1, 1, 9.5, "won", 4.5, None, 1))
E.sb_paper_build(now=NOW, force=True)
g = rows("select * from skip_learn where src='sb_paper'")
ok("G3 sb_paper_build writes a row for a skip-role bet", len(g) == 1 and json.loads(g[0]["setval"]).get("sbev") == 2 and json.loads(g[0]["legs"]) == ["KXNHLGAME-26NOV19G9-A"])

# ---- H. the re-look cooldown: a stuck row is asked about once a day, not every pass
E.store_x("delete from sell_log")
sale(NOW - 90 * DAY, "S1")
calls = []
E._market_results = lambda tks, failed=None: (calls.append(list(tks)) or {})
E.sale_backfill(NOW)
E.sale_backfill(NOW + 600)
ok("H1 an unresolved sale is not asked about again within the cooldown", len(calls) == 1)
E.sale_backfill(NOW + E.SKIPL["relook"] + 60)
ok("H2 it is asked again after the cooldown", len(calls) == 2)
E._market_results = lambda tks, failed=None: {"S1": "yes"}
ok("H3 a backfilled sale leaves done empty (the sell-more record needs done, so it never sees it)",
   E.sale_backfill(NOW + 3 * E.SKIPL["relook"]) == 1 and rows("select outcome, done from sell_log where ticker='S1'")[0] == {"outcome": "won", "done": None})

# ---- J. record only: live inputs identical, window, give-up limit, flag, edge cases
E.store_x("delete from sell_log")
E.store_x("delete from bets")


def sale2(ts, tk, side="yes", pays=10.0, frac=0.5, chance=0.6, offer=3.0, cost=4.0, outcome=None, held=None, done=None, kind="single"):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, chance, outcome, held, done) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ts, tk, "sold", "smart sell", kind, side, offer, cost, pays, frac, chance, outcome, held, done))


def snap():
    sell_f = []
    try:
        sell_f = E.more_settled(NOW)
    except Exception as err:
        sell_f = [type(err).__name__]
    return json.dumps([E._sbar_rows(NOW), E._knob_items(), sell_f, E.sell_scorecard(None, NOW), E.flex_fb_events("all", 0, 0.5, 1.5)], sort_keys=True, default=str)


sale2(NOW - 70 * DAY, "KXNBAGAME-26OCT01AAABBB-AAA", outcome="won", held=5.0, done=NOW - 69 * DAY)      # live-completed, old
sale2(NOW - 80 * DAY, "OLD1")                                                                          # unfilled, past the window
sale2(NOW - 81 * DAY, "OLD2", kind="combo")
sale2(NOW - 10 * DAY, "NEW1")                                                                          # inside the live window
E.store_x("insert into bets(combo, cost, pays, legs, first_seen, settled, status) values('OLD2', 4.0, 10.0, '[\"KXNBAGAME-26OCT01CCCDDD-CCC\"]', ?, ?, 'cashed')",
          (NOW - 82 * DAY, NOW - 50 * DAY))   # settled inside the stepper's 60-day window
E.store_x("insert into bets(combo, cost, pays, legs, first_seen, settled, status) values('KXNBAGAME-26OCT01AAABBB-AAA', 4.0, 10.0, '[\"KXNBAGAME-26OCT01AAABBB-AAA\"]', ?, ?, 'cashed')",
          (NOW - 71 * DAY, NOW - 50 * DAY))
E.flex_shadow_table()
E.store_x("delete from flex_shadow")
E.store_x("insert into flex_shadow(ts, ticker, try, auto, cutting, offer, first_offer, accept) values(?,?,?,?,?,?,?,?)",
          (NOW - 80 * DAY - 600, "OLD1", 1, 1, 0, 2.7, 3.0, 0))
E.SELL_LOG = os.path.join(tempfile.mkdtemp(), "sl.jsonl")
with open(E.SELL_LOG, "w") as f:
    f.write(json.dumps({"more": True, "at": NOW - 80 * DAY, "ticker": "OLD1", "net": 1.0, "result": "sold"}) + "\n")
before = snap()
E._market_results = lambda tks, failed=None: {t: "yes" for t in tks}
n = E.sale_backfill(NOW)
ok("J1 a sale inside the live follower's 60 days is left for the live path", rows("select outcome, bf_at from sell_log where ticker='NEW1'")[0] == {"outcome": None, "bf_at": None})
ok("J2 the old unfilled sales are filled, done stays empty", n == 2 and all(r["outcome"] == "won" and r["done"] is None for r in rows("select * from sell_log where ticker in ('OLD1','OLD2')")))
ok("J3 sale bar, knob stepper, sell-more record and scorecard are identical before and after a backfill", before == snap())
ok("J3a the knob stepper reads a real cashed bet (live-completed) and not the backfilled one", [c["id"] for c in E._knob_items() if c.get("sold")] == ["KXNBAGAME-26OCT01AAABBB-AAA"])
ok("J3b the live-completed sale is still in the evidence", len(E._sbar_rows(NOW)) == 1)

# give-up limit: a market that never resolves is asked 5 times, then left; a 429 is not a look
E.store_x("delete from sell_log"); sale2(NOW - 90 * DAY, "GONE1")
calls = []
E._market_results = lambda tks, failed=None: (calls.append(1) or {})
for k in range(8):
    E.sale_backfill(NOW + k * (E.SKIPL["relook"] + 60))
ok("J4 an unresolved sale is asked about only SALE_BF_LOOKS times", len(calls) == E.SALE_BF_LOOKS and rows("select bf_n from sell_log")[0]["bf_n"] == E.SALE_BF_LOOKS)


def r429(tks, failed=None):
    if failed is not None:
        failed.update(tks)
    return {}


E.store_x("delete from sell_log"); sale2(NOW - 90 * DAY, "T429")
E._market_results = r429
for k in range(8):
    E.sale_backfill(NOW + k * (E.SKIPL["relook"] + 60))
x = rows("select bf_n, outcome from sell_log")[0]
ok("J5 a 429 never counts as a look and never fills", not x["bf_n"] and x["outcome"] is None)
E._market_results = lambda tks, failed=None: {"T429": "yes"}
ok("J5b the same sale is filled once Kalshi answers", E.sale_backfill(NOW + 9 * (E.SKIPL["relook"] + 60)) == 1)

# flag off
E.store_x("delete from sell_log"); sale2(NOW - 90 * DAY, "F1")
calls.clear()
E._market_results = lambda tks, failed=None: (calls.append(1) or {"F1": "yes"})
E.SALE_BACKFILL = False
ok("J6 flag off: nothing read, nothing written", E.sale_backfill(NOW) == 0 and not calls and rows("select outcome, bf_at from sell_log")[0] == {"outcome": None, "bf_at": None})
E.SALE_BACKFILL = True

# edge cases: win on NO, frac missing, several partial sales of one market
E.store_x("delete from sell_log")
sale2(NOW - 90 * DAY, "NO1", side="no", pays=8.0, frac=0.25)
sale2(NOW - 90 * DAY, "NO2", side="no", pays=8.0, frac=0.25)
sale2(NOW - 91 * DAY, "FR1", pays=6.0, frac=None)
sale2(NOW - 92 * DAY, "PT1", pays=10.0, frac=0.3)
sale2(NOW - 92 * DAY + 5, "PT1", pays=10.0, frac=0.2)
sale2(NOW - 92 * DAY + 9, "PT1", pays=10.0, frac=0.5)
E._market_results = lambda tks, failed=None: {"NO1": "no", "NO2": "yes", "FR1": "yes", "PT1": "yes"}
ok("J7 batch fills all", E.sale_backfill(NOW) == 6)
ok("J8 a win on side no pays held; a loss on no is zero", rows("select held from sell_log where ticker='NO1'")[0]["held"] == 2.0
   and rows("select outcome, held from sell_log where ticker='NO2'")[0] == {"outcome": "lost", "held": 0.0})
ok("J9 frac missing counts the whole position", rows("select held from sell_log where ticker='FR1'")[0]["held"] == 6.0)
ok("J10 several partial sales of one market each get their own share", sorted(r["held"] for r in rows("select held from sell_log where ticker='PT1'")) == [2.0, 3.0, 5.0])

# ---- I. migration: an old sell_log with no bf_at gains the column, keeps its row, and the flag is set
E.STORE["db"] = None                            # open a second, brand-new file
E.store_open(os.path.join(tempfile.mkdtemp(), "old.db"))
E.store_x("create table sell_log(ts real, ticker text, result text, why text, kind text, side text, offer real, cost real, pays real, frac real, chance real)")
E.store_x("insert into sell_log(ts, ticker, result, why) values(1.0, 'OLD1', 'sold', 'x')")
E.STORE["ledger_ok"] = False                   # the once-per-database memo
E._ledger_table()
ok("I1 the column is added, the old row is intact and the flag is set",
   "bf_at" in {r["name"] for r in rows("pragma table_info(sell_log)")} and rows("select ticker, why from sell_log")[0] == {"ticker": "OLD1", "why": "x"}
   and E.STORE.get("sell_bf"))
STORE_FLAG = E.STORE.get("sell_bf")
E.STORE["sell_bf"] = False
E._ledger_table = lambda: None
ok("I2 with the flag off the backfill does nothing", E.sale_backfill(NOW) == 0)
E.STORE["sell_bf"] = STORE_FLAG
