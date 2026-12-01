# CHECK: group=engine
# Record-only sell-decline log: minutes-left and lead columns on sell_log, and a bounded file of offers Smart Sell
# declined. Nothing that sells reads either. A failed write never touches a sale, a damaged file is left untouched,
# the size cap and the per-bet dedupe hold. No network, no orders.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
E.SELL_DECLINED = os.path.join(E.HERE, "combo_sell_declined.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.console_note = lambda *a, **k: None
E.SELLDEC["flush_gap"] = 0      # the older sections below read the file after every note; batching is tested in 9
E.leg_score = lambda l: {"state": "in", "frac": 0.25, "me": 60, "opp": 52}

# 1. columns exist and are filled on a sale
E._ledger_table()
cols = {r["name"] for r in E.store_rows("pragma table_info(sell_log)")}
ok("columns added", {"mins_left", "lead"} <= cols)
E.log_decision({"ticker": T, "combo": "x", "result": "sold", "offer": 5.0, "cost": 4.0, "why": "smart", "pays": 10, "kind": "single"})
r = E.store_rows("select mins_left, lead, result from sell_log where ticker=?", (T,))
ok("sale row carries minutes left and lead", len(r) == 1 and r[0]["mins_left"] == 12.0 and r[0]["lead"] == 8, r)

# 2. a failing context never touches the sale
E.leg_score = lambda l: (_ for _ in ()).throw(RuntimeError("boom"))
E.log_decision({"ticker": T + "2", "combo": "x", "result": "sold", "offer": 5.0, "cost": 4.0, "why": "smart", "pays": 10, "kind": "single"})
ok("sale still stored when context fails", len(E.store_rows("select 1 from sell_log where ticker=?", (T + "2",))) == 1)

# 3. an unwritable decline file never affects the sale
E.SELL_DECLINED = os.path.join(E.HERE, "nodir", "x", "d.json")
E.SELLDEC["seen"].clear()
E.log_decision({"ticker": T + "3", "combo": "x", "result": "skipped", "offer": 5.0, "cost": 4.0, "why": "w"})
E.log_decision({"ticker": T + "3", "combo": "x", "result": "sold", "offer": 5.0, "cost": 4.0, "why": "smart", "pays": 10, "kind": "single"})
ok("write failure leaves the sale alone", len(E.store_rows("select 1 from sell_log where ticker=? and result='sold'", (T + "3",))) == 1)
E.SELL_DECLINED = os.path.join(E.HERE, "combo_sell_declined.json")
E.leg_score = lambda l: {"state": "in", "frac": 0.5, "me": 10, "opp": 12}

# 4. a declined offer is recorded, once per bet per gap
E.SELLDEC["seen"].clear()
for _ in range(3):
    E.sell_declined_note({"ticker": T, "offer": 4.0, "cost": 4.5, "why": "held", "kind": "single"})
rows = json.load(open(E.SELL_DECLINED))["rows"]
ok("one row per bet inside the gap", len(rows) == 1 and rows[0]["lead"] == -2 and rows[0]["mins_left"] == 24.0, rows)
E.sell_declined_note({"ticker": T, "offer": 0, "why": "x"})
E.sell_declined_note({"ticker": "", "offer": 3, "why": "x"})
ok("no offer / no ticker records nothing", len(json.load(open(E.SELL_DECLINED))["rows"]) == 1)

# 5. size cap and old-row pruning
E.SELLDEC["cap"] = 20
E.SELLDEC["seen"].clear()
for i in range(50):
    E.sell_declined_note({"ticker": f"K{i}", "offer": 1.0, "why": "w"})
rows = json.load(open(E.SELL_DECLINED))["rows"]
ok("cap holds, newest kept", len(rows) == 20 and rows[-1]["ticker"] == "K49", len(rows))
raw = {"rows": [{"ts": int(time.time()) - 40 * 86400, "ticker": "old"}]}
json.dump(raw, open(E.SELL_DECLINED, "w"))
E.SELLDEC["seen"].clear()
E.sell_declined_note({"ticker": "new", "offer": 1.0, "why": "w"})
rows = json.load(open(E.SELL_DECLINED))["rows"]
ok("old rows pruned", [r["ticker"] for r in rows] == ["new"], rows)

# 6. a damaged file is left byte for byte untouched
for bad in ("{not json", "[1,2]", '{"rows": 5}'):
    open(E.SELL_DECLINED, "w").write(bad)
    E.SELLDEC["seen"].clear()
    E.sell_declined_note({"ticker": "z", "offer": 1.0, "why": "w"})
    ok("damaged file untouched: " + bad, open(E.SELL_DECLINED).read() == bad)
    v = E.sell_declined_view()
    ok("view reports it unreadable, no write", v["readable"] is False and open(E.SELL_DECLINED).read() == bad)

# 7. record only: no decision function mentions the new names
import re
src = open("wahome/engine.py", encoding="utf-8").read()
names = ("sell_decline", "SELL_DECLINED", "SELLDEC", "_sell_declined_raw", "_decl_table", "_decl_league", "DECL_")
allowed = {"log_decision", "smart_sell_singles", "analytics", "sale_outcomes", "sell_declined_note", "sell_declined_view",
           "_sell_declined_raw", "_sell_ctx", "sell_declined_flush", "sell_decline_settle", "sell_declined_summary",
           "sell_declined_words", "sell_decline_tag", "_decl_table", "_decl_league",
           "_sbar_declined_rows"}   # #720: the sale bar reads back only its own tagged, settled, scored rows
bad = []
cur = None
for line in src.splitlines():
    m = re.match(r"def (\w+)\(", line)
    if m:
        cur = m.group(1)
    if any(n in line for n in names) and cur not in allowed and not line.startswith(("SELL_DECLINED", "SELLDEC", "DECL_", "#")):
        bad.append((cur, line.strip()[:60]))
ok("only logging and analytics mention the record", not bad, bad)

# 8. reasons: only a real offer judged not worth taking is a real "no"; pauses are tagged but never counted
for rec, tag, real in (({"why": "below what you paid"}, "below_cost", 1),
                       ({"why": "loss-cut clock retry: the offer is under the smart-sell line"}, "below_line", 1),
                       ({"why": "held: no sell rule fired"}, "no_rule", 1),
                       ({"why": "daily cap reached (smart sell more)"}, "daily_cap", 0),
                       ({"why": "under one contract (Kalshi's minimum)"}, "too_small", 0),
                       ({"stop": "below 97% of the first offer"}, "retry_guard", 0),
                       ({"note": "REAL OFFER not asked: x"}, "estimate_only", 0),
                       ({"why": "waiting 5 min: the sale failed again"}, "waiting", 0),
                       ({"why": "something nobody listed"}, "other", 0), ({}, "other", 0)):
    ok("tag " + tag + " real=" + str(real), E.sell_decline_tag(rec) == (tag, real), E.sell_decline_tag(rec))

# 9. batching (#752): many declines, one file write and one history insert; flushed together
E.SELL_DECLINED = os.path.join(E.HERE, "batch.json")
E.SELLDEC.update(seen={}, buf=[], cap=300, flush_gap=10 ** 6, flushed=time.time())
writes = []
real_replace = os.replace
os.replace = lambda a, b: (writes.append(b), real_replace(a, b))[1]
try:
    for i in range(25):
        E.sell_declined_note({"ticker": f"KXNBAGAME-26NOV19AAA{i}-AAA", "offer": 2.0, "pays": 5, "why": "below what you paid"})
    ok("nothing written while the batch waits", not writes and not os.path.exists(E.SELL_DECLINED) and len(E.SELLDEC["buf"]) == 25)
    ok("flush writes them all in one pass", E.sell_declined_flush() == 25 and len(writes) == 1
       and len(json.load(open(E.SELL_DECLINED))["rows"]) == 25, writes)
    ok("history has the rows too", E.store_rows("select count(*) n from sell_decline where ticker like 'KXNBAGAME-26NOV19AAA%'")[0]["n"] == 25)
    ok("an empty flush writes nothing", E.sell_declined_flush() == 0 and len(writes) == 1)
finally:
    os.replace = real_replace
E.SELLDEC["flush_gap"] = 0
E.SELLDEC["buf_max"] = 10
E.SELLDEC.update(seen={}, buf=[], flush_gap=10 ** 6, flushed=time.time())
for i in range(30):
    E.sell_declined_note({"ticker": f"KXNBAGAME-26NOV19BBB{i}-BBB", "offer": 2.0, "why": "w"})
ok("the waiting list is bounded", len(E.SELLDEC["buf"]) == 10)
E.SELLDEC.update(buf=[], buf_max=500, flush_gap=0)

# 10. the dedupe holds under threads (#752: the check and the mark share one lock)
import threading
E.SELLDEC.update(seen={}, buf=[], flush_gap=10 ** 6, flushed=time.time())
ths = [threading.Thread(target=E.sell_declined_note, args=({"ticker": "KXNBAGAME-26NOV19CCC-CCC", "offer": 2.0, "why": "w"},))
       for _ in range(30)]
[t.start() for t in ths]
[t.join() for t in ths]
ok("30 threads, one row", len(E.SELLDEC["buf"]) == 1, len(E.SELLDEC["buf"]))
E.SELLDEC.update(buf=[], flush_gap=0)

# 11. #751: the hold branch's offer maths sits inside a try
src_lines = src.splitlines()
at = [i for i, l in enumerate(src_lines) if 'sell_declined_note({"ticker": x["t"]' in l]
ok("hold branch note is inside a try", len(at) == 1 and "try:" in src_lines[at[0] - 1], at)
ok("hold branch records the contracts", len(at) == 1 and '"pays": x["n"]' in "".join(src_lines[at[0]:at[0] + 3]))

# 12. settle: what holding paid vs the declined offer, per league and reason
E.SELL_DECLINED = os.path.join(E.HERE, "settle.json")
E.SELLDEC.update(seen={}, buf=[], flush_gap=0)
E.store_x("delete from sell_decline")
W, L, V, NO, P, OPEN = (f"KXNBAGAME-26NOV19{x}-{x}" for x in ("WON", "LOST", "VOID", "NOO", "PAUSE", "OPN"))
E.sell_declined_note({"ticker": W, "offer": 4.0, "pays": 10, "frac": 1.0, "why": "below what you paid"})
E.sell_declined_note({"ticker": L, "offer": 4.0, "pays": 10, "frac": 1.0, "why": "held: no sell rule fired"})
E.sell_declined_note({"ticker": V, "offer": 4.0, "pays": 10, "why": "below what you paid"})
E.sell_declined_note({"ticker": NO, "side": "no", "offer": 3.0, "pays": 10, "why": "below what you paid"})
E.sell_declined_note({"ticker": P, "offer": 4.0, "pays": 10, "why": "daily cap reached"})
E.sell_declined_note({"ticker": OPEN, "offer": 4.0, "pays": 10, "why": "below what you paid"})
E._market_results = lambda ts: {W: "yes", L: "no", V: "void", NO: "no", P: "yes"}
n = E.sell_decline_settle(now=time.time() + 1000)
rows = {r["ticker"]: r for r in E.store_rows("select * from sell_decline")}
ok("settled five, left the open one", n == 5 and rows[OPEN]["outcome"] is None, n)
ok("won: held paid 10 vs offer 4", rows[W]["outcome"] == "won" and rows[W]["held_payout"] == 10.0 and rows[W]["delta"] == 6.0, rows[W])
ok("lost: held paid 0 vs offer 4", rows[L]["outcome"] == "lost" and rows[L]["held_payout"] == 0.0 and rows[L]["delta"] == -4.0, rows[L])
ok("void has no dollars", rows[V]["outcome"] == "void" and rows[V]["held_payout"] is None and rows[V]["delta"] is None)
ok("a NO bet wins on a no result", rows[NO]["outcome"] == "won" and rows[NO]["delta"] == 7.0, rows[NO])
ok("a second pass changes nothing", E.sell_decline_settle(now=time.time() + 2000) == 0)
sm = E.sell_declined_summary()
ok("summary counts only real declines", sm["real"] == 5 and sm["paused"] == 1, sm)
ok("summary scores only finished real ones", sm["settled"] == 3 and sm["right"] == 2 and sm["offered"] == 11.0
   and sm["held"] == 20.0 and sm["net"] == 9.0, sm)
ok("per league and per reason", sm["leagues"][0]["name"] == "nba" and {r["name"] for r in sm["reasons"]} == {"below_cost", "no_rule"}, sm)
ok("plain words say what happened", "waiting gained $9.00" in sm["words"] and "2 of 3" in sm["words"], sm["words"])
ok("the view carries the summary", E.sell_declined_view()["summary"]["settled"] == 3)

# 13. a failed read just waits, a closed history is a quiet zero, sales are untouched
E.store_x("update sell_decline set outcome=null, held_payout=null, delta=null, done=null where ticker=?", (W,))
E._market_results = lambda ts: (_ for _ in ()).throw(RuntimeError("down"))
ok("a failed Kalshi read settles nothing", E.sell_decline_settle(now=time.time() + 3000) == 0)
E._market_results = lambda ts: {}
ok("an unsettled market waits", E.sell_decline_settle(now=time.time() + 3000) == 0
   and E.store_rows("select outcome from sell_decline where ticker=?", (W,))[0]["outcome"] is None)
before = E.store_rows("select count(*) n from sell_log")[0]["n"]
ok("settling never touches the sales log", E.store_rows("select count(*) n from sell_log")[0]["n"] == before)
ok("no words when nothing is counted", "not turned down" in E.sell_declined_words({"real": 0}))

# 14. a win with no recorded contracts (the loss-cut clock retry skips carry no pays/frac) is unscored, not "waiting lost"
E.SELL_DECLINED = os.path.join(E.HERE, "nopays.json")
E.SELLDEC.update(seen={}, buf=[], flush_gap=0)
E.store_x("delete from sell_decline")
NW, NL, GW = (f"KXNBAGAME-26NOV19{x}-{x}" for x in ("NPW", "NPL", "GOOD"))
E.sell_declined_note({"ticker": NW, "offer": 4.0, "why": "loss-cut clock retry: the offer is under the smart-sell line"})
E.sell_declined_note({"ticker": NL, "offer": 4.0, "why": "loss-cut clock retry: the offer is under the smart-sell line"})
E.sell_declined_note({"ticker": GW, "offer": 4.0, "pays": 10, "frac": 1.0, "why": "below what you paid"})
E._market_results = lambda ts: {NW: "yes", NL: "no", GW: "yes"}
ok("settled all three", E.sell_decline_settle(now=time.time() + 1000) == 3)
rows = {r["ticker"]: r for r in E.store_rows("select * from sell_decline")}
ok("no-pays win: outcome won, held and delta null", rows[NW]["outcome"] == "won" and rows[NW]["held_payout"] is None
   and rows[NW]["delta"] is None, rows[NW])
ok("no-pays loss is still scored (holding paid 0)", rows[NL]["outcome"] == "lost" and rows[NL]["held_payout"] == 0.0
   and rows[NL]["delta"] == -4.0, rows[NL])
ok("normal win still scored", rows[GW]["delta"] == 6.0 and rows[GW]["held_payout"] == 10.0, rows[GW])
sm = E.sell_declined_summary()
ok("unscored win left out of net and counts", sm["real"] == 3 and sm["settled"] == 2 and sm["unscored"] == 1
   and sm["right"] == 1 and sm["offered"] == 8.0 and sm["held"] == 10.0 and sm["net"] == 2.0, sm)
ok("per league and per reason skip it too", sum(r["settled"] for r in sm["leagues"]) == 2
   and sum(r["unscored"] for r in sm["leagues"]) == 1
   and next(r for r in sm["reasons"] if r["name"] == "below_line")["net"] == -4.0, sm["reasons"])
ok("words mention the unscored one", "1 more finished but could not be scored" in sm["words"], sm["words"])
ok("only-unscored sentence", "could not be scored" in E.sell_declined_words({"real": 1, "settled": 0, "unscored": 1}))
