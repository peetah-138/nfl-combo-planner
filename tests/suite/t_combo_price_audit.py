# CHECK: group=engine
# tools/combo_price_audit.py: combos' price against the sharp chance, expected and actual return, read-only, no dollars.
import os, sqlite3, tempfile, importlib.util, json, datetime
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("CA", os.path.join(REPO, "tools", "combo_price_audit.py"))
CA = importlib.util.module_from_spec(spec); spec.loader.exec_module(CA)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))

DB = os.path.join(tempfile.mkdtemp(), "h.db")
con = sqlite3.connect(DB)
con.execute("create table bets(combo text primary key, first_seen real, p_first real)")
con.execute("create table ledger(ticker text primary key, kind text, status text, cost real, back real, unit_cost real, "
            "n_bought real, n_sold real, legs text)")
def at(day, hour):
    return datetime.datetime.fromisoformat(f"{day}T{hour:02d}:00").replace(tzinfo=CA.PACIFIC).timestamp()
def add(k, ts, status, back, legs=2, p=0.20, unit=0.25, n=20.0, n_sold=0.0):
    con.execute("insert into bets values(?,?,?)", (k, ts, p))
    if status:
        con.execute("insert into ledger values(?,?,?,?,?,?,?,?,?)",
                    (k, "combo", status, unit * n, back, unit, n, n_sold, json.dumps(["t"] * legs)))
add("a", at("2026-12-10", 12), "won", 20.0)                 # paid 25c a $1 for a 20% chance
add("b", at("2026-12-10", 12), "lost", 6.0, n_sold=10.0)    # half sold for $6, the rest lost: the sale counts
add("c", at("2026-12-19", 3), "sold", 4.0, legs=3)          # 3 a.m. on the 19th is still the 18th's day
add("d", at("2026-12-19", 5), "lost", 0, legs=3)
add("open", at("2026-12-19", 5), None, None)
add("noprice", at("2026-12-19", 5), "lost", 0, p=0.0)
con.commit(); con.close()

r = CA.build(CA.from_db(DB))
a = r["groups"]["All combos"]
ok("finished combos only; open ones and a chance of 0 counted apart", a["n"] == 4 and r["open"] == 1 and r["skipped"] == 1, a, r)
ok("over Kalshi's price, in cents per $1 of payout", a["over_c"] == 5.0 and a["above"] == 1.0, a)
ok("expected and actual return, the partial sale included", a["expected"] == round(16 / 20 - 1, 3)
   and a["returned"] == round(30 / 20 - 1, 3), a)
ok("held means never sold", a["held"] == 2 and a["sold"] == 2 and a["held_won"] == 0.5 and a["held_p"] == 0.2, a)
ok("split by legs, too few flagged", r["groups"]["2 legs"]["n"] == 2 and r["groups"]["3+ legs"]["n"] == 2 and a["few"])
ok("a cut-short read is said", CA.build(CA.from_db(DB), limit=6)["cut_short"] and not r["cut_short"]
   and "CUT SHORT" in CA.render(CA.build(CA.from_db(DB), limit=6)))
n = lambda **k: CA.build(CA.from_db(DB, **k))["groups"]["All combos"]["n"]
ok("days split at 4 a.m. Pacific, both ends inclusive", n(until="2026-12-18") == 3 and n(since="2026-12-19") == 1
   and n(since="2026-12-10", until="2026-12-10") == 2, n(until="2026-12-18"), n(since="2026-12-19"))
text = CA.render(r)
ok("no dollar sign, and says whose chance it is", "$" not in text.replace("$1", "") and "too few to judge" in text and "not the sportsbooks" in text)
ok("empty renders", "Combo price audit" in CA.render(CA.build([])))
try:
    CA.sql(since="x' or 1=1"); junk = False
except ValueError:
    junk = True
ok("a junk date never reaches the query", junk)
before = os.path.getmtime(DB); CA.from_db(DB)
ok("db untouched", os.path.getmtime(DB) == before)
ok("main skips on a bad file", CA.main(["--db", os.path.join(tempfile.mkdtemp(), "none.db")]) == 1)
