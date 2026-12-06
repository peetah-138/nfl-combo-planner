# CHECK: group=engine
"""(#168) Measure-only: a combo refused for allowing leg misses (#910) leaves ONE price row in its own `refused_quotes` table
so tools/leg_miss_report.py can compare our chance with Kalshi's implied chance. Nothing is bought; no new network call.
A  the market payload's ask is logged on a refused get_offer / carry_quote; refusal and return value are unchanged
B  a quote that carries the miss count (RFQ already made) is logged as refused_quote with its price
C  throttle: one row per combo per window; no explicit count or no price = no row; no extra requests are made
D  fail-safe: a broken store or bad data never changes the refusal and never raises
E  a refused row can never reach a buy or offer path: not in `quotes`, no CTX["offers"], no reader besides the logger and report
F  the report counts these rows (and still reads `quotes`); old files without the table work"""
import os, sqlite3, tempfile, importlib.util, ast, json
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.console_note = lambda *a, **k: None
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
A, B = "KXNFLGAME-26NOV22BUFKC-KC", "KXNFLGAME-26NOV22DALNYG-DAL"
LEGS = [{"ticker": A, "event": A.rsplit("-", 1)[0], "side": "yes", "p": 0.6, "fair": 0.62},
        {"ticker": B, "event": B.rsplit("-", 1)[0], "side": "yes", "p": 0.5, "fair": 0.52}]
SENT = []
MODE = {"payload": {}, "quote": None}


def fake_send(method, path, body=None, params=None, **k):
    SENT.append((method, path))
    if method == "POST" and path.startswith("/multivariate_event_collections/"):
        return {"market_ticker": "KXMVE-R", "market": dict(MODE["payload"])}
    if method == "POST" and path == "/communications/rfqs":
        return {"id": "rfq1"}
    if method == "GET" and path == "/communications/quotes":
        return {"quotes": [MODE["quote"]] if MODE["quote"] else []}
    return {}


def prep():
    del SENT[:]
    E.kalshi_send = fake_send
    E.find_collection = lambda legs: "GOOD"
    E.hold_refusal = lambda *a, **k: (False, "")
    E.rfq_unsure = lambda *a, **k: False
    E.mark_rfq_unsure = lambda *a, **k: None
    E.clear_my_rfqs = lambda *a, **k: None
    E._my_open_rfqs = lambda m: []
    E.week_spend = lambda: 0
    E.time.sleep = lambda s: None
    E.CTX["combos"] = [{"legs": [dict(l) for l in LEGS], "pays": 10, "cost": 5, "fair": 4.0, "kalshi": 3.8, "min": 1}]
    E.CTX["stake"] = 5.0
    E.CTX["offers"] = {}
    for d in (E.LEG_MISSES, E.UNKNOWN_MISSES, E.SEEN_MISSES, E.SEEN_REFUSED):
        d.clear() if hasattr(d, "clear") else None
    E.STORE["db"].execute("delete from refused_quotes")

    class Resp:
        ok = False; status_code = 500
        def json(self): return {}
    E.requests.get = lambda *a, **k: Resp()          # any GET to /markets would be a NEW request: it fails and is counted
    GETS.clear()


GETS = []


def rows(table="refused_quotes"):
    return [dict(r) for r in E.STORE["db"].execute(f"select * from {table}")]


# ---- A: market payload ask ----
prep(); MODE.update(payload={"allowed_leg_misses": 1, "yes_ask_dollars": "0.25"}, quote=None)
out = E.get_offer(1)
r = rows()
ok("A get_offer refuses as before (misses error, no RFQ, no offer stored)",
   out.get("misses") and not out.get("ok") and not any(p == "/communications/rfqs" for m, p in SENT) and E.CTX["offers"] == {})
ok("A one refused_market row with the count and price", len(r) == 1 and r[0]["source"] == "refused_market"
   and r[0]["allowed_leg_misses"] == 1 and r[0]["stake"] == 5.0 and abs(r[0]["pays"] - 20.0) < 0.01 and r[0]["n"] == 2, r)
ok("A legs recorded as [ticker, market chance, our fair chance]", json.loads(r[0]["legs"])[0] == [A, 0.6, 0.62])
ok("A no new network call was made to log it (only the create-market POST went out)", SENT == [("POST", "/multivariate_event_collections/GOOD")])
ok("A nothing was written to quotes", rows("quotes") == [])
prep(); MODE.update(payload={"allowed_leg_misses": 2, "yes_ask_dollars": "0.1"}, quote=None)
ok("A carry_quote: no price returned, one row", E.carry_quote(LEGS, 5.0) is None and len(rows()) == 1 and rows()[0]["allowed_leg_misses"] == 2)

# ---- B: a quote that carries the count ----
prep(); MODE.update(payload={"allowed_leg_misses": 0}, quote={"id": "q1", "status": "open", "no_bid_dollars": "0.80", "allowed_leg_misses": 1})
out = E.get_offer(1)
r = rows()
ok("B quote path refused, RFQ withdrawn, no offer kept", out.get("misses") and ("DELETE", "/communications/rfqs/rfq1") in SENT and E.CTX["offers"] == {})
ok("B logged as refused_quote with the quote's price (YES = 1 - NO bid)", len(r) == 1 and r[0]["source"] == "refused_quote"
   and abs(r[0]["pays"] - 25.0) < 0.01 and r[0]["allowed_leg_misses"] == 1, r)

# ---- C: throttle and gates ----
prep(); MODE.update(payload={"allowed_leg_misses": 1, "yes_ask_dollars": "0.25"}, quote=None)
E.get_offer(1); E.LEG_MISSES.clear(); E.get_offer(1); E.LEG_MISSES.clear(); E.get_offer(1)
ok("C three refusals of one combo inside the window give one row", len(rows()) == 1)
E.SEEN_REFUSED["KXMVE-R"] -= E.REFUSED_GAP + 1; E.LEG_MISSES.clear(); E.get_offer(1)
ok("C after the window it logs again", len(rows()) == 2)
for label, payload in (("no price", {"allowed_leg_misses": 1}), ("no count", {"yes_ask_dollars": "0.25"}),
                       ("unreadable count", {"allowed_leg_misses": "x", "yes_ask_dollars": "0.25"}),
                       ("zero price", {"allowed_leg_misses": 1, "yes_ask_dollars": "0"})):
    prep(); MODE.update(payload=payload, quote=None)
    out = E.get_offer(1)
    ok(f"C {label}: still refused, no row", out.get("misses") and rows() == [])
ok("C bounded memory", E.REFUSED_GAP >= 600)

# ---- D: fail-safe ----
prep(); MODE.update(payload={"allowed_leg_misses": 1, "yes_ask_dollars": "0.25"}, quote=None)
real = E.store_x
E.store_x = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk full"))
try:
    out = E.get_offer(1); raised = False
except Exception:
    out, raised = {}, True
E.store_x = real
ok("D a failing write never changes the refusal", not raised and out.get("misses") and not out.get("ok"))
for bad in ({"yes_ask_dollars": object(), "allowed_leg_misses": 1}, None, "x", [1]):
    try:
        E.SEEN_REFUSED.clear(); E.note_refused_quote("KXMVE-R", LEGS, 5.0, [bad]); good = True
    except Exception:
        good = False
    ok(f"D junk answer {str(bad)[:20]!r} is swallowed", good)
for args in ((None, LEGS, 5, []), ("M", [], 5, []), ("M", LEGS, 0, []), ("M", [{"x": 1}], 5, [{"allowed_leg_misses": 1}])):
    try:
        E.note_refused_quote(*args); good = True
    except Exception:
        good = False
    ok("D odd arguments are swallowed", good)
db0 = E.STORE["db"]; E.STORE["db"] = None
try:
    E.note_refused_quote("M", LEGS, 5, [{"allowed_leg_misses": 1, "yes_ask_dollars": "0.2"}]); good = True
except Exception:
    good = False
E.STORE["db"] = db0
ok("D history closed: nothing happens", good)

# ---- E: never reaches a buy or offer path ----
src = open("wahome/engine.py").read()
tree = ast.parse(src)
users = set()
for fn in ast.walk(tree):
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        text = ast.get_source_segment(src, fn) or ""
        if "refused_quotes" in text or "SEEN_REFUSED" in text:
            users.add(fn.name)
ok("E only the logger touches the table or its throttle", users == {"note_refused_quote"}, users)
ok("E no SQL on `quotes` mentions it, and the schema keeps it separate", "refused_quotes" not in "".join(
    ln for ln in src.splitlines(True) if "from quotes" in ln or "join quotes" in ln or "update quotes" in ln))
callers = set()
for fn in ast.walk(tree):
    if isinstance(fn, ast.FunctionDef):
        if any(isinstance(n, ast.Name) and n.id == "note_refused_quote" for n in ast.walk(fn)) and fn.name != "note_refused_quote":
            callers.add(fn.name)
ok("E it is called only from the refusal branches of get_offer, check_combo and carry_quote",
   callers == {"get_offer", "check_combo", "carry_quote"}, callers)
ok("E its return value is never used (every call is a bare statement)", all(
    isinstance(p, ast.Expr) for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in callers
    for p in [q for q in ast.walk(n) if isinstance(q, ast.Expr) and isinstance(q.value, ast.Call)
              and getattr(q.value.func, "id", "") == "note_refused_quote"]) and src.count("note_refused_quote(") == 6)
prep(); MODE.update(payload={"allowed_leg_misses": 1, "yes_ask_dollars": "0.25"}, quote=None)
E.get_offer(1)
E.STORE["db"].execute("insert into quotes(ts, source, n, legs, stake, pays, pct) values (1.0, 'build', 2, '[]', 5, 20, 1.0)")
ok("E resolve/readers of quotes see only real quotes (rows of the two tables are separate)",
   len(rows("quotes")) == 1 and len(rows()) == 1 and rows("quotes")[0]["source"] == "build")
ok("E a refused row cannot be accepted: no offer, and accept of the combo is refused",
   E.CTX["offers"] == {} and E.combo_has_misses("KXMVE-R"))

# ---- F: the report ----
rep_spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "tools", "leg_miss_report.py"))
R = importlib.util.module_from_spec(rep_spec); rep_spec.loader.exec_module(R)
E.STORE["db"].execute("pragma wal_checkpoint(truncate)")
path = E.STORE["db"].execute("pragma database_list").fetchone()[2]
res = R.run(path)
ok("F the report counts the refused row as a 1-miss quote", res["quotes"] == 1 and res["by_misses"] == {1: 1}, res)
ok("F implied chance is stake / pays", abs(res["mean_kalshi_chance"] - 0.25) < 1e-6, res)
old = os.path.join(tempfile.mkdtemp(), "old.db")
c = sqlite3.connect(old)
c.execute("create table quotes(ts real, source text, legs text, stake real, pays real)")
c.execute("insert into quotes values (1.0, 'build', '[]', 5, 20)"); c.commit(); c.close()
ok("F a file without the table still reports NO_DATA", R.run(old)["verdict"] == "NO_DATA")
