# CHECK: group=engine
# The "Yesterday" recap card counts what a bet really made (sales, fees, part fills: panel_pl), not "held to the end";
# a break-even bet is neither up nor down; a combo bought a day earlier that settles yesterday is counted once (on its panel
# day), not again as a "Combo (N picks)" row. Synthetic numbers only.
import os, json, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
import datetime as _dt
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E._panel_table()
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
D = "2026-03-10"; PREV = "2026-03-09"
def leg(t): return {"ticker": t, "pick": t, "game": "A at B", "side": "yes"}
def item(i, pl, **k):
    return dict({"id": i, "kind": "single", "state": "bought", "stake": 5, "legs": [leg(i)], "result": "won" if pl > 0 else "lost", "pl": pl, "chance": 0.6}, **k)
def put(day, mode, items):
    E.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (day, mode, time.time(), "approved", json.dumps({"items": items})))
put(D, "real", [
    item("A", -5, pl_real=-1.0),                 # sold early for part of the stake: the real loss is smaller than the full stake
    item("B", 4),                                # held: the plain result
    item("C", 0.0),                              # break-even
    item("M", -3, kind="combo", market="MKT1"),  # a panel combo: also a row in the bets table
])
put(PREV, "real", [item("Z", 2, kind="combo", market="MKT0")])   # bought the day before, settles in D's window
st = _dt.datetime.fromisoformat(D).replace(tzinfo=E.PACIFIC).timestamp() + 3600
for m, cost, back, status in (("MKT1", 3, 0, "lost"), ("MKT0", 4, 6, "won"), ("EXTRA", 2, 5, "cashed")):
    E.store_x("insert or replace into bets(combo, first_seen, cost, pays, back, legs, status, settled) values(?,?,?,?,?,?,?,?)",
              (m, st - 9e4, cost, back, back, json.dumps(["x", "y"]), status, st))
r = E.recap(D)
pls = sorted(b["pl"] for b in r["bets"])
ok("sold-early bet counts its real loss, not the full stake", -1.0 in pls and -5 not in pls)
ok("each bet once: 3 other panel rows + one unlisted combo, no twins", len(r["bets"]) == 5 and sum(1 for b in r["bets"] if b["what"].startswith("Combo (")) == 1)
ok("total is the sum of the rows", abs(r["pl"] - round(sum(pls), 2)) < 1e-9 and r["pl"] == round(-1 + 4 + 0 - 3 + 3, 2))
ok("break-even is neither up nor down", r["won"] == 2 and r["lost"] == 2)
# a combo win with only a modeled payout (no recorded payout, no ledger match) is not cash: left out and counted as settling
PUT = "2026-03-12"
put(PUT, "real", [item("W1", 7, kind="combo", market="MKTW1", pays=10), item("W2", 50, kind="combo", market="MKTW2"),
                  item("W3", -4, kind="combo", market="MKTW3"), item("W4", 6, kind="combo", market="MKTW4", pl_real=5.5)])
r2 = E.recap(PUT)
ok("modeled-payout win is not in the total", r2["pl"] == round(7 - 4 + 5.5, 2))
ok("it is counted as still settling, not up or down", r2["settling"] == 1 and r2["won"] == 2 and r2["lost"] == 1)
ok("best and worst use confirmed rows only", r2["best"]["pl"] == 7 and r2["worst"]["pl"] == -4)

# the streak counts cash only, like the total: a day whose only "win" is a modeled payout is not a day up
SD = "2026-03-20"; SP = "2026-03-19"
put(SP, "real", [item("S1", 3, kind="combo", market="MKTS1", pl_real=3.0)])
put(SD, "real", [item("S2", 3, pl_real=3.0), item("S3", 40, kind="combo", market="MKTS3"), item("S4", -1, kind="combo", market="MKTS4")])
r3 = E.recap(SD)
ok("streak ignores a modeled win (day is -1 plus 3 cash, still up here)", r3["streak"] == 2 and r3["pl"] == 2.0)
put("2026-03-22", "real", [item("S5", 40, kind="combo", market="MKTS5"), item("S6", -1, kind="combo", market="MKTS6", pl_real=-1.0)])
r4 = E.recap("2026-03-22")
ok("a day that is only a modeled win plus a cash loss is not up", r4["pl"] == -1.0 and r4["streak"] == 0)
put("2026-03-24", "real", [item("S7", 40, kind="combo", market="MKTS7")])
r5 = E.recap("2026-03-24")
ok("every bet still settling: no rows, no P/L, settling counted, no streak", r5["bets"] == [] and r5["settling"] == 1 and r5["pl"] == 0 and r5["streak"] == 0)
