# CHECK: group=engine
# The trade ticker's engine read (display only). Fixtures only: no Kalshi, no orders. Checks the plain words per kind (bought,
# sold, cut, hedged, resting-sell filled, check), newest first, one game's filter (a single by its game code, a combo by its
# legs), the limit, an empty or broken history giving [] and not an error, and that no row carries a dollar sign or a balance.
import os, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
ok("no history file: an empty list", E.trade_ticker() == [])
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E._ledger_table()
CHA = "KXNBAGAME-26DEC11NYCHA-CHA"
NYSP = "KXNBASPREAD-26DEC11NYCHA-NY5"
TOT = "KXNBATOTAL-26DEC11NYCHA-220"
OTH = "KXNHLGAME-26DEC11LASJ-SJ"
CMB = "KXMVECROSSCATEGORY-26DEC11ABC"
CMB2 = "KXMVECROSSCATEGORY-26DEC11XYZ"
x = E.store_x
for ts, t, res, why, by, frac, ch in (
        (now - 50, CHA, "sold", "the sale bar was met", "smart", 1.0, 0.71), (now - 40, NYSP, "sold", "loss cut: the chance fell", "smart", 1.0, 0.2),
        (now - 30, OTH, "hedged", "hedge", "smart", 1.0, None), (now - 20, CHA, "sold", "a waiting take-profit sell filled on Kalshi", "resting", 1.0, None),
        (now - 10, TOT, "check", "unclear", "smart", 1.0, None), (now - 5, CHA, "failed", "refused", "smart", 1.0, None),
        (now - 3, OTH, "sold", "sale bar", "smart", 0.5, None)):
    x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, chance, by, combo) values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
      (ts, t, res, why, "single", "yes", 12.34, 5.0, 10.0, frac, ch, by, ""))
x("create table if not exists manual_buys(ts real, ticker text, cost real)")
x("insert into manual_buys values(?,?,?)", (now - 60, CHA, 25.0))
x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
  (CMB, now - 70, 5.0, 40.0, json.dumps([CHA, OTH, "KXNFLGAME-26DEC11AAABBB-AAA"]), "nba", "pending", 0.123))
x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
  (CMB2, now - 80, 5.0, 40.0, json.dumps([OTH, "KXNFLGAME-26DEC11AAABBB-AAA"]), "nba", "pending", None))
x("insert into sell_log(ts, ticker, result, why, kind, side, frac, by) values(?,?,?,?,?,?,?,?)", (now - 2, CMB2, "sold", "profit line", "combo", "yes", 1.0, "smart"))
rows = E.trade_ticker()
kinds = [r["kind"] for r in rows]
ok("newest first", [r["ts"] for r in rows] == sorted([r["ts"] for r in rows], reverse=True), [r["ts"] for r in rows])
ok("a failed sale is not shown", not any(r["t"] == CHA and r["kind"] == "failed" for r in rows) and len(rows) == 10, len(rows))
by_text = {r["text"] for r in rows}
ok("sold, with the chance then", "Sold CHA to win (71% chance then)" in by_text, by_text)
ok("cut", "Cut NY to cover" in by_text or any(t.startswith("Cut NY") for t in by_text), by_text)
ok("hedged", "Hedged SJ to win" in by_text, by_text)
ok("resting-sell fill", "Waiting sell filled on CHA to win" in by_text, by_text)
ok("a part sale says part", "Sold part of SJ to win" in by_text, by_text)
ok("check on Kalshi", any(t.startswith("A sale of game total needs a look on Kalshi") for t in by_text), by_text)
ok("a hand buy", "Bought CHA to win" in by_text, by_text)
ok("a combo buy names the legs and the chance", "Bought a 3-pick combo (12% to hit)" in by_text, by_text)
ok("a sold combo", "Sold your combo" in by_text, by_text)
ok("every kind is one of the known ones", set(kinds) <= {"bought", "sold", "cut", "hedged", "resting", "check"}, set(kinds))
ok("no dollar sign, no amount in any row", not any("$" in r["text"] or "12.34" in r["text"] for r in rows), [r["text"] for r in rows])
ok("ids are unique", len({r["id"] for r in rows}) == len(rows))
g = E.trade_ticker(CHA)
ok("one game by ticker: its singles and the combo with a leg in it", {r["t"] for r in g} == {CHA, NYSP, TOT, CMB}, {r["t"] for r in g})
ok("one game by code", {r["t"] for r in E.trade_ticker("26DEC11NYCHA")} == {r["t"] for r in g})
ok("a combo is found by its legs even when bought before the window", any(r["t"] == CMB2 for r in E.trade_ticker(OTH)))
ok("another game does not see this game's rows", not any(r["t"] in (CHA, NYSP, TOT) for r in E.trade_ticker(OTH)))
ok("limit", len(E.trade_ticker(limit=3)) == 3 and len(E.trade_ticker(limit=-5)) == 1 and len(E.trade_ticker(limit=9999)) <= E.TICKER_MAX)
ok("old rows are left out", E.trade_ticker(now=now + 5 * 86400) == [])
ok("pick words", E.ticker_pick_plain(NYSP) == "NY to cover" and E.ticker_pick_plain(TOT) == "game total" and E.ticker_pick_plain("junk") == "a bet")
before = [dict(r) for r in E.store_rows("select * from sell_log")]
E.trade_ticker(CHA); E.trade_ticker()
ok("reading changes nothing", [dict(r) for r in E.store_rows("select * from sell_log")] == before)
# (#1213 follow-up) every history read runs under the history lock (one hold, re-entrant), including the lookup of a combo bought before the window
CMB3 = "KXMVECROSSCATEGORY-26DEC11OLD"
x("insert into bets(combo, first_seen, cost, pays, legs, sports, status, p_first) values(?,?,?,?,?,?,?,?)",
  (CMB3, now - 9 * 86400, 5.0, 40.0, json.dumps([OTH, "KXNFLGAME-26DEC11AAABBB-AAA"]), "nba", "pending", None))
x("insert into sell_log(ts, ticker, result, why, kind, side, frac, by) values(?,?,?,?,?,?,?,?)", (now - 1, CMB3, "sold", "profit line", "combo", "yes", 1.0, "smart"))
real_rows, held = E.store_rows, []
def spy(sql, args=()):
    held.append((sql.split(" from ")[-1].split()[0], E._SLOCK._is_owned()))
    return real_rows(sql, args)
E.store_rows = spy
found = E.trade_ticker(OTH)
E.store_rows = real_rows
ok("the combo bought before the window is still found by its legs", any(r["t"] == CMB3 for r in found))
ok("the history reads (sales, hand buys, bets, the old combo's legs) all run while the history lock is held",
   len(held) >= 4 and all(o for _, o in held) and {"sell_log", "manual_buys", "bets"} <= {n for n, _ in held}, held)
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("db down"))
E.KLIVE_LOGGED.clear()
ok("a broken history gives an empty list, not an error", E.trade_ticker() == [])
ok("...and each failed read is noted once in the log (klive_log_once), not silently dropped",
   {("ticker", n, "RuntimeError") for n in ("sell_log", "manual_buys", "bets")} <= E.KLIVE_LOGGED, E.KLIVE_LOGGED)
E.store_rows = real_rows
