# CHECK: group=engine
# Post-189 hedge follow-ups (MONEY-GATE, tighten only; nothing is bought or sold, no dollar text):
#   a. a hedge row whose "at" stamp cannot be read is counted on the FIRST day it is seen, then never again (it used to count every day, forever);
#      it still counts today (fail closed), identical damaged rows are counted separately, a damaged memory file counts as first seen today, and a
#      memory file that cannot be written counts today but is not cached
#   b. a chooser hedge of unknown fill ("hedge check") leaves ONE evidence row marked unknown (kind "hedge_unknown"): it is not a "combo" row, not
#      acted, has no win chance, so no gate, posterior, trial budget or report reads it; a real hedge or sale row is unchanged
import os, json, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = E._panel_day(NOW)
TOMORROW = E._panel_day(NOW + 86400)
MEM = E.SELL_LOG + ".unstamped"
BAD = '{"at": "abc", "ticker": "T2", "result": "hedged", "hedge_cost": 7.0}\n'
GOOD = json.dumps({"at": int(NOW), "ticker": "T1", "result": "hedged", "hedge_cost": 10.0}) + "\n"


def fresh(lines):
    for p in (MEM, MEM + ".tmp"):
        try:
            os.remove(p)
        except OSError:
            pass
    open(E.SELL_LOG, "w", encoding="utf-8").write("".join(lines))


def scan(day):
    return E._fa_hedge_scan(day, 100.0, 5.0)


# ---- a. first-seen-day ageing
fresh([GOOD, BAD])
ok("a: an unreadable stamp counts today (fail closed)", scan(DAY) == (17.0, False, True))
ok("a: ...and counts again on the same day", scan(DAY)[0] == 17.0)
ok("a: ...but is not counted the next day (the stamped row of the first day is not either)", scan(TOMORROW) == (0.0, False, True))
ok("a: ...nor on any later day, and today is not counted again after the fact", scan(E._panel_day(NOW + 5 * 86400))[0] == 0.0)
fresh([BAD, BAD])
ok("a: two identical damaged rows without a ticker-less merge: per ticker, counted once", scan(DAY)[0] == 7.0)
anon = '{"at": null, "result": "hedged", "hedge_cost": 3.0}\n'
fresh([anon, anon])
ok("a: two identical damaged rows with no ticker are two hedges (counted twice today)", scan(DAY)[0] == 6.0)
ok("a: ...and neither is counted tomorrow", scan(TOMORROW)[0] == 0.0)
fresh([BAD])
scan(DAY)
open(E.SELL_LOG, "a", encoding="utf-8").write('{"at": "zzz", "ticker": "T9", "result": "hedge check", "hedge_cost": 4.0}\n')
ok("a: a second damaged row seen later counts on its own first day only", scan(TOMORROW)[0] == 4.0 and scan(E._panel_day(NOW + 2 * 86400))[0] == 0.0)
fresh([BAD])
open(MEM, "w").write("{not json")
ok("a: a damaged memory file counts the row today (fail closed), and heals", scan(DAY)[0] == 7.0 and isinstance(json.load(open(MEM)), dict))
fresh([BAD])
real_save = E._fa_unstamped_save
E._fa_unstamped_save = lambda *a, **k: False
r = scan(DAY)
E._fa_unstamped_save = real_save
ok("a: a memory file that cannot be written still counts today, and is not cached", r == (7.0, False, False))
fresh([BAD, '{"at": "abc", "ticker": "T3", "result": "sold", "offer": 9.0}\n'])
ok("a: a damaged stamp on a row that is no hedge is still skipped", scan(DAY)[0] == 7.0)
fresh(["{not json\n", BAD])
ok("a: a line that is not JSON at all still fails closed (unchanged)", scan(TOMORROW)[1] is True)
fresh([GOOD])
scan(DAY)
ok("a: a clean log writes no memory file", not os.path.exists(MEM))
# through the cached read the fa_check uses
fresh([BAD])
E._FA_HEDGE_SPEND.update(key=None)
ok("a: the cached read counts it today", E._fa_hedge_spend_read3(DAY, 100.0)[0] == 7.0 and E._fa_hedge_spend_read3(DAY, 100.0)[0] == 7.0)
ok("a: ...and not tomorrow", E._fa_hedge_spend_read3(TOMORROW, 100.0)[0] == 0.0)

# ---- b. an unknown-fill hedge leaves one marked evidence row
E.CFG.update(chooser_shadow=True)
E.ROLE_BACKUP = False
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E.chooser_did_note({"result": "hedge check", "ticker": T, "why": "chooser hedge", "hedge_cost": 8.0, "live": True, "chooser": {"league": "nba"}})
E.chooser_did_note({"result": "hedge check", "ticker": T, "why": "other hedge", "hedge_cost": 8.0})
E.chooser_did_note({"result": "hedge check", "ticker": None, "why": "chooser hedge"})
E.chooser_flush(NOW)
rows = E.store_rows("select * from chooser_shadow")
ok("b: exactly one row for the unknown-fill chooser hedge", len(rows) == 1)
r0 = rows[0] if rows else {}
ok("b: it is marked unknown, not a combo row, not acted, no win chance", r0.get("kind") == "hedge_unknown" and not r0.get("acted") and r0.get("q") is None)
ok("b: it carries the ticker and league", r0.get("ticker") == T and r0.get("league") == "nba")
ok("b: no gate reader sees it (kind combo only)", not E.store_rows("select 1 from chooser_shadow where kind='combo'"))
E.chooser_did_note({"result": "hedge check", "ticker": T, "why": "chooser hedge", "hedge_cost": 8.0})
E.chooser_flush(NOW)
ok("b: a second unknown for the same bet is a second row (each attempt on record)", len(E.store_rows("select * from chooser_shadow where kind='hedge_unknown'")) == 2)
E.CFG.update(chooser_shadow=False)
E.chooser_did_note({"result": "hedge check", "ticker": T, "why": "chooser hedge"})
E.chooser_flush(NOW)
ok("b: the record-only switch off writes nothing", len(E.store_rows("select * from chooser_shadow")) == 2)
E.CFG.update(chooser_shadow=True)
E._market_results = lambda tickers: {t: "yes" for t in tickers}   # no network
ok("b: scoring a settled unknown row neither raises nor scores it as a gate row", E.chooser_resolve(NOW + 10 * 86400) >= 0 and not E.store_rows("select 1 from chooser_shadow where kind='combo' and scored=1"))
