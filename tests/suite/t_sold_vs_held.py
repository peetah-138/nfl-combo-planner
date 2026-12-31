# CHECK: group=engine
# tools/sold_vs_held_report.py: one row per sold bet, cents per contract, a day-resampled range, read-only, no amounts.
import os, sqlite3, tempfile, importlib.util, datetime
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("SV", os.path.join(REPO, "tools", "sold_vs_held_report.py"))
SV = importlib.util.module_from_spec(spec); spec.loader.exec_module(SV)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))

DB = os.path.join(tempfile.mkdtemp(), "h.db")
con = sqlite3.connect(DB)
con.execute("create table sell_log(ts real, ticker text, result text, why text, kind text, offer real, pays real, frac real, "
            "done real, outcome text, held real)")
con.execute("create table ledger(ticker text primary key, n_sold real, sold_back real, sell_fees real, held real, outcome text)")
def at(day, hour=12):
    return datetime.datetime.fromisoformat(f"{day}T{hour:02d}:00").replace(tzinfo=SV.PACIFIC).timestamp()
def sale(t, ts, why, offer, outcome, pays=10.0, frac=1.0, kind="combo", result="sold"):
    held = None if outcome is None else (pays * frac if outcome == "won" else 0.0)
    con.execute("insert into sell_log values(?,?,?,?,?,?,?,?,?,?,?)",
                (ts, t, result, why, kind, offer, pays, frac, None if outcome is None else ts, outcome, held))
for i in range(40):                                        # 6.0 sold on 10 contracts, 1 in 4 would have won: selling better
    sale(f"c{i}", at(f"2026-12-{10 + i % 8:02d}"), "cut", 6.0, "won" if i % 4 == 0 else "lost")
sale("two", at("2026-12-10"), "profit $3.00 line", 3.0, "won", frac=0.5)     # two partial sales of one bet
sale("two", at("2026-12-10", 13), "profit $3.00 line", 4.0, "won", frac=0.5)
sale("led", at("2026-12-10"), "profit $3.00 line", 1.0, None)                # the ledger knows the money: it is used
con.execute("insert into ledger values('led', 10, 8.0, 0.5, 10.0, 'won')")
sale("open", at("2026-12-10"), "cut", 6.0, None)
sale("hedge", at("2026-12-10"), "cut", 6.0, "won", result="hedged")
sale("probe", at("2026-12-10"), "the combo test sell filled", 0.5, "won", pays=1)
sale("mix", at("2026-12-10"), "profit", 3.0, "won", frac=0.5)
sale("mix", at("2026-12-10", 13), "cut", 1.0, "won", frac=0.5)
sale("hand", at("2026-12-10"), "cut", 3.0, None, frac=0.5)                    # ledger sold more than the log shows
con.execute("insert into ledger values('hand', 10, 5.0, 0, 0.0, 'lost')")
for i in range(40):                                                          # singles that all won: no verdict possible
    sale(f"w{i}", at(f"2026-12-{10 + i % 8:02d}"), "take", 9.2, "won", kind="single")
con.commit(); con.close()

r = SV.build(SV.from_db(DB))
c, p = r["reasons"]["combo: cut"], r["reasons"]["combo: profit"]
net = round((6.0 - 0.07 * 0.6 * 0.4 * 10) / 10 * 100, 1)
ok("cents per contract after the fee, sold minus held", c["n"] == 40 and c["sold_c"] == net and c["held_c"] == 25.0, c)
ok("a range and a verdict when there is enough", c["range_c"][0] > 0 and c["verdict"] == "selling better", c)
ok("one bet once; ledger money after fee; amounts cut from the reason", p["n"] == 2 and p["held_c"] == 100.0
   and p["verdict"] == "not enough" and p["range_c"] is None, p)
ok("several reasons and hand sales are kept apart", r["reasons"]["combo: several reasons"]["n"] == 1
   and r["reasons"]["combo: partly sold by hand"]["n"] == 1, list(r["reasons"]))
t = r["reasons"]["single: take"]
ok("all winners never makes a verdict; singles apart", t["n"] == 40 and t["verdict"] == "not enough"
   and r["totals"]["All singles"]["n"] == 40, t)
ok("unsettled left out; hedges and test sells are not sales", r["left_out"]["not settled"] == 1
   and r["totals"]["All combos"]["n"] == 44, r["totals"], r["left_out"])
ok("days are inclusive", SV.build(SV.from_db(DB, "2026-12-11", "2026-12-11"))["totals"]["All combos"]["n"] == 5)
ok("cut short is said", "CUT SHORT" in SV.render(SV.build(SV.from_db(DB), limit=5)))
ok("no dollar sign", "$" not in SV.render(r))
ok("empty renders", "All combos" in SV.render(SV.build([])))
before = os.path.getmtime(DB); SV.from_db(DB)
ok("db untouched", os.path.getmtime(DB) == before)
ok("main skips on a bad file", SV.main(["--db", os.path.join(tempfile.mkdtemp(), "none.db")]) == 1)
