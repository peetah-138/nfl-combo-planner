# CHECK: group=engine
"""Results History includes SINGLE-game bets (a full-auto sale of "Grand Canyon to win" was missing: Results was built from
the combo list only). single_history reads the ledger (written from Kalshi's own fills, so any sale path counts: chooser,
loss cut, take-profit, a resting sell that filled unwatched, a live-entry trade, a manual tap). Proves: a sold single, a
won single and a lost single appear, labelled single with Pacific day and team name; combos, open and undated rows do not;
the watcher's Results code merges them and the page labels them "Single game". No money figures printed."""
import os, sys, io, contextlib, importlib.util, datetime as dt
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
sys.argv = ["combo_watcher.py", "--webapp"]
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E = W.load_engine()
ts = lambda d, h: dt.datetime(2026, 12, d, h, 0, tzinfo=E.PACIFIC).timestamp()
R = [dict(ticker="KXNCAAMBGAME-26DEC11GCMEM-GC", kind="win", side="yes", cost=1.74, back=2.01, status="sold", opened=ts(11, 18), closed=ts(11, 19)),
     dict(ticker="KXNBAGAME-26DEC10LALBOS-BOS", kind="win", side="no", cost=2.0, back=0.0, status="lost", opened=ts(10, 17), closed=ts(10, 21)),
     dict(ticker="KXNBASPREAD-26DEC10LALBOS-BOS5", kind="spread", side="yes", cost=2.0, back=4.0, status="won", opened=ts(10, 17), closed=ts(10, 22)),
     dict(ticker="KXNBAGAME-26DEC09AAABBB-AAA", kind="win", side="yes", cost=1.0, back=0.0, status="lost", opened=None, closed=None),
     dict(ticker="KXMVECROSSCATEGORY-X", kind="combo", side="yes", cost=2.0, back=0.0, status="lost", opened=1, closed=ts(10, 20)),
     dict(ticker="KXNBAGAME-26DEC11OPEN-AAA", kind="win", side="yes", cost=1.0, back=0.0, status="open", opened=ts(11, 1), closed=ts(11, 2))]
E.STORE["db"] = object()
E._ledger_rows = lambda: [dict(r, pl=0) for r in R]
E.console_note = lambda *a, **k: None
h = E.single_history()
ok("three finished singles, no combo / open / undated", [x["t"] for x in h] == ["KXNCAAMBGAME-26DEC11GCMEM-GC", "KXNBASPREAD-26DEC10LALBOS-BOS5", "KXNBAGAME-26DEC10LALBOS-BOS"])
g = h[0]
ok("sold single is cashed, single-flagged, Pacific day, sport", g["status"] == "cashed" and g["single"] and g["day"] == "2026-12-11" and g["sports"] == ["ncaamb"])
ok("name says what the bet was", g["picks"] == ["GC to win"] or g["picks"][0].endswith("to win"))
ok("loss keeps its side in the name", h[2]["picks"][0].startswith("not ") and h[2]["status"] == "lost" and h[2]["pl"] == -2.0)
ok("spread named as a spread, won", h[1]["status"] == "won" and h[1]["picks"][0].endswith("spread"))
E.STORE["db"] = None
ok("no history file: empty, never raises", E.single_history() == [])
src = open("wtest/combo_watcher.py").read()
ok("api_results_work merges singles into the history list", "A.single_history(2000)" in src)
js = open("wtest/spa/results.js").read()
ok("page labels them Single game", "Single game" in js)
