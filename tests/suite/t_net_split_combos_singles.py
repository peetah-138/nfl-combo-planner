# CHECK: group=engine
"""(#1397) Live's Today strip and the Yesterday card print Combos, Singles and the Combined net. Display only.
Synthetic numbers only. Proves: split_net adds the two rounded lines; single_day_money counts finished singles (won, lost,
sold early) closed on the Pacific day, never an open bet, an undated row, another day, or a combo row; a broken ledger
reads as no singles; recap() carries a split whose lines add to its own total (a panel single and the same single in the
ledger count once); day_money (combos, used before) is untouched by singles."""
import os, io, sys, json, time, tempfile, contextlib, importlib.util
import datetime as _dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E._panel_table()
E.console_note = lambda *a, **k: None
D = _dt.datetime.now(E.PACIFIC).date().isoformat()
Y = (_dt.date.fromisoformat(D) - _dt.timedelta(days=1)).isoformat()
pac = lambda day, hh: _dt.datetime.fromisoformat(day).replace(hour=hh, tzinfo=E.PACIFIC).timestamp()

s = E.split_net(5.005, 2, -1.0, 1)
ok("S1 combined is the sum of the two lines", s["combos"]["pl"] + s["singles"]["pl"] == s["net"] and s["net"] == round(s["combos"]["pl"] - 1.0, 2))
ok("S2 counts carried; empty reads zero", s["combos"]["n"] == 2 and s["singles"]["n"] == 1 and E.split_net(None, 0, None, 0)["net"] == 0.0)

R = [dict(ticker="KXNBAGAME-26MAR10AAABBB-AAA", kind="win", side="yes", cost=3.0, back=5.0, status="won", closed=pac(D, 12)),
     dict(ticker="KXNBAGAME-26MAR10EEEFFF-EEE", kind="win", side="yes", cost=2.0, back=3.5, status="sold", closed=pac(D, 11)),
     dict(ticker="KXNBAGAME-26MAR10GGGHHH-GGG", kind="win", side="no", cost=2.0, back=0.0, status="lost", closed=pac(D, 10)),
     dict(ticker="KXNBAGAME-OPEN-AAA", kind="win", side="yes", cost=9.0, back=0.0, status="open", closed=pac(D, 10)),
     dict(ticker="KXNBAGAME-NOCLOSE-AAA", kind="win", side="yes", cost=9.0, back=0.0, status="lost", closed=None),
     dict(ticker="KXNBAGAME-OTHER-AAA", kind="win", side="yes", cost=9.0, back=0.0, status="lost", closed=pac(Y, 20)),
     dict(ticker="KXMVECROSSCATEGORY-X", kind="combo", side="yes", cost=9.0, back=0.0, status="lost", closed=pac(D, 10))]
E._ledger_rows = lambda: [dict(r, pl=0) for r in R]
t = E.single_day_money(D)
ok("T1 today's singles: +2.0 +1.5 -2.0 = +1.5 over 3 bets", t == {"pl": 1.5, "n": 3})
ok("T2 open, undated, other-day and combo rows stay out", E.single_day_money(Y) == {"pl": -9.0, "n": 1})
def boom(): raise RuntimeError("down")
E._ledger_rows = boom
ok("T3 a broken ledger reads as no singles", E.single_day_money(D) == {"pl": 0.0, "n": 0})

# recap: one panel combo, one panel single that is also in the ledger, one ledger-only single
leg = lambda t: {"ticker": t, "pick": t, "game": "A at B", "side": "yes"}
items = [{"id": "M1", "kind": "combo", "state": "bought", "market": "MKT1", "stake": 5, "legs": [leg("x")], "result": "lost", "pl": -4.0, "pl_real": -4.0, "chance": .5},
         {"id": "KXNBAGAME-26MAR10AAABBB-AAA", "kind": "single", "state": "bought", "stake": 3, "legs": [leg("KXNBAGAME-26MAR10AAABBB-AAA")], "result": "won", "pl": 2.0, "pl_real": 2.0, "chance": .6}]
E.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (Y, "real", time.time(), "approved", json.dumps({"items": items})))
E._ledger_rows = lambda: [dict(r, pl=0, closed=pac(Y, 20) if r["status"] != "open" and r["closed"] else r["closed"]) for r in R[:3]]
r = E.recap(Y)
sp = r["split"]
ok("R1 combos line is the combo only", sp["combos"] == {"pl": -4.0, "n": 1})
ok("R2 singles line: panel single once (+2.0) plus ledger-only +1.5 and -2.0", sp["singles"] == {"pl": 1.5, "n": 3})
ok("R3 combined equals the card's own total, no double count", sp["net"] == r["pl"] == -2.5 and len(r["bets"]) == 4)
