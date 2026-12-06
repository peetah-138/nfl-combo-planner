# CHECK: group=engine
"""(#168) Measure-only: the quote history records `allowed_leg_misses` when Kalshi's answer carried it, NULL otherwise.
A  an OLD history file (quotes table without the column) is migrated by store_open, old rows stay NULL, a second open is harmless
B  store_quote writes the count when given, NULL when not (or when junk), and the report tool reads the new column
C  quote_misses: the quote's own field, else the combo market's explicit answer, else None (never assumed 0)
D  refusal is unchanged: a market saying 1 or saying nothing is still refused, one saying 0 is still allowed
E  nothing that decides a buy, price or sell reads the new bookkeeping"""
import os, sqlite3, tempfile, importlib.util, ast
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.console_note = lambda *a, **k: None
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
tmp = tempfile.mkdtemp()
A, B = "KXNFLGAME-26NOV22BUFKC-KC", "KXNFLGAME-26NOV22DALNYG-DAL"
COMBO = {"legs": [{"ticker": A, "p": 0.6, "fair": 0.62}, {"ticker": B, "p": 0.5, "fair": 0.52}], "fair": 4.0, "kalshi": 3.8}

# ---- A: old database ----
old = os.path.join(tmp, "old.db")
c = sqlite3.connect(old)
c.execute("create table quotes(ts real, source text, sport text, n int, legs text, stake real, pays real, fair real, "
          "kalshi real, pct real, hours real, outcome text, resolved real)")
c.execute("insert into quotes(ts, source, n, legs, stake, pays) values (1.0, 'build', 2, '[]', 10, 40)")
c.commit(); c.close()
E.STORE.update(db=None, path=None)
E.store_open(old)
cols = [r[1] for r in E.STORE["db"].execute("pragma table_info(quotes)")]
ok("A old db gains the column", cols.count("allowed_leg_misses") == 1)
ok("A old row reads NULL", E.STORE["db"].execute("select allowed_leg_misses from quotes").fetchone()[0] is None)
E.STORE["db"].close(); E.STORE.update(db=None, path=None)
E.store_open(old)                                    # second open: idempotent
cols = [r[1] for r in E.STORE["db"].execute("pragma table_info(quotes)")]
ok("A re-open is harmless (one column, one row)", cols.count("allowed_leg_misses") == 1
   and E.STORE["db"].execute("select count(*) from quotes").fetchone()[0] == 1)
fresh = os.path.join(tmp, "fresh.db")
E.STORE["db"].close(); E.STORE.update(db=None, path=None)
E.store_open(fresh)
ok("A a brand new db has it too", "allowed_leg_misses" in [r[1] for r in E.STORE["db"].execute("pragma table_info(quotes)")])

# ---- B: writing ----
def last():
    return E.STORE["db"].execute("select allowed_leg_misses from quotes order by rowid desc limit 1").fetchone()[0]
E.CTX["stake"] = 10
E.store_quote(COMBO, 10, 40, 1.0, misses=0)
ok("B explicit 0 is written as 0, not NULL", last() == 0)
E.store_quote(COMBO, 10, 40, 1.0, misses=2)
ok("B a count is written", last() == 2)
E.store_quote(COMBO, 10, 40, 1.0)
ok("B nothing given is NULL", last() is None)
for junk in (True, -1, "x", 1.5):
    E.store_quote(COMBO, 10, 40, 1.0, misses=junk)
    ok(f"B junk {junk!r} is NULL", last() is None)
n_before = E.STORE["db"].execute("select count(*) from quotes").fetchone()[0]
E.STORE["miss_col"] = False                          # column could not be added: the quote is still logged
E.store_quote(COMBO, 10, 40, 1.0, misses=1)
ok("B without the column the quote is still logged", E.STORE["db"].execute("select count(*) from quotes").fetchone()[0] == n_before + 1)
E.STORE["miss_col"] = True
E.STORE["db"].execute("update quotes set allowed_leg_misses=1 where rowid in (select rowid from quotes order by rowid desc limit 1)")

rep_spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ.get("REPO") or os.path.abspath("../.."), "tools", "leg_miss_report.py"))
R = importlib.util.module_from_spec(rep_spec); rep_spec.loader.exec_module(R)
rp = os.path.join(tmp, "rep.db")
E.STORE["db"].close(); E.STORE.update(db=None, path=None)
E.store_open(rp)
E.store_quote(COMBO, 10, 40, 1.0, misses=1); E.store_quote(COMBO, 10, 40, 1.0); E.store_quote(COMBO, 10, 40, 1.0, misses=0)
E.STORE["db"].execute("pragma wal_checkpoint(truncate)")
res = R.run(rp)
ok("B the report reads the new column: only the 1-miss row counts", res["quotes"] == 1 and res["by_misses"] == {1: 1}, res)

# the combo dict carries it too, so a caller (or test stub) with the old four-argument shape still works
E.store_quote(dict(COMBO, allowed_leg_misses=3), 10, 40, 1.0)
ok("B the count on the combo dict is written", last() == 3)
src0 = open("wahome/engine.py").read()
ok("B get_offer calls store_quote with the old positional shape (no new kwarg)",
   "allowed_leg_misses=quote_misses(market, q)), stake, pays, pct)" in src0 and "misses=quote_misses" not in src0.replace("allowed_leg_misses=quote_misses", ""))

# ---- C: quote_misses ----
E.SEEN_MISSES.clear()
ok("C nothing known is None", E.quote_misses("KXMVE-1", {"id": "q"}) is None and E.quote_misses("KXMVE-1") is None)
E.note_seen_misses("KXMVE-1", 0)
ok("C the market's explicit 0 is used", E.quote_misses("KXMVE-1", {"id": "q"}) == 0)
ok("C the quote's own field wins", E.quote_misses("KXMVE-1", {"allowed_leg_misses": 1}) == 1)
ok("C a junk quote field falls back, never invents a number", E.quote_misses("KXMVE-2", {"allowed_leg_misses": "x"}) is None)
E.note_seen_misses("KXMVE-3", True); E.note_seen_misses("KXMVE-3", -1); E.note_seen_misses(None, 1)
ok("C junk notes are ignored", "KXMVE-3" not in E.SEEN_MISSES and None not in E.SEEN_MISSES)

# ---- D: refusal unchanged ----
class Resp:
    ok = True; status_code = 200
    def __init__(self, d): self.d = d
    def json(self): return self.d
FIELD = {}
def fake_get(url, **k):
    m = {"mve_collection_ticker": "C"}
    m.update(FIELD)
    return Resp({"market": m})
E.requests.get = fake_get
def reset():
    E.LEG_MISSES.clear(); E.UNKNOWN_MISSES.clear(); E.SEEN_MISSES.clear()
reset(); FIELD.clear(); FIELD["allowed_leg_misses"] = 0
ok("D a market saying 0 is allowed (control)", E.combo_market_refused("KXMVE-Z") is False)
ok("D ... and its 0 is remembered for the log", E.SEEN_MISSES.get("KXMVE-Z") == 0)
reset(); FIELD["allowed_leg_misses"] = 1
ok("D a market saying 1 is refused", E.combo_market_refused("KXMVE-Y") is True and E.LEG_MISSES.get("KXMVE-Y") == 1)
reset(); FIELD.clear()
ok("D a market saying nothing is refused as unknown", E.combo_market_refused("KXMVE-X") is True and "KXMVE-X" in E.UNKNOWN_MISSES)
ok("D ... and nothing is logged as a count for it", "KXMVE-X" not in E.SEEN_MISSES)
reset()
ok("D the answer-level guard still refuses a flagged answer", E.allows_misses({"allowed_leg_misses": 1}) is True
   and E.allows_misses({"allowed_leg_misses": 0}) is False)

# ---- E: only bookkeeping reads it ----
src = open("wahome/engine.py").read()
tree = ast.parse(src)
users = set()
for fn in ast.walk(tree):
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        names = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)}
        if "SEEN_MISSES" in names or "quote_misses" in names:
            users.add(fn.name)
ok("E SEEN_MISSES / quote_misses are used only by their bookkeeping functions and get_offer's log call",
   users <= {"note_seen_misses", "quote_misses", "get_offer", "note_refused_quote"}, users)   # (#168) the refused-price logger reads SEEN_MISSES too
