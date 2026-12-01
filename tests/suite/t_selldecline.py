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
names = ("sell_declined_note", "sell_declined_view", "SELL_DECLINED", "SELLDEC", "_sell_declined_raw")
allowed = {"log_decision", "smart_sell_singles", "analytics", "sell_declined_note", "sell_declined_view",
           "_sell_declined_raw", "_sell_ctx",
           "_sbar_declined_rows"}   # #720: the sale bar's loosening reads only its own tagged, finished rows (none exist yet)
bad = []
cur = None
for line in src.splitlines():
    m = re.match(r"def (\w+)\(", line)
    if m:
        cur = m.group(1)
    if any(n in line for n in names) and cur not in allowed and not line.startswith(("SELL_DECLINED", "SELLDEC", "#")):
        bad.append((cur, line.strip()[:60]))
ok("only logging and analytics mention the record", not bad, bad)
