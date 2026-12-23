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
    E._FA_UNSAVED.clear()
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

# ---- review fixes: tighten only
import re as _re
def memval(line, v):
    open(MEM, "w").write(json.dumps({E._fa_unstamped_key(line): v}))
def old(n):
    return E._panel_day(NOW - n * 86400)
ok("r1: a stored earlier day is believed only when the wall clock backs it up",
   E._fa_unstamped_parse("%s@%.0f#1" % (old(3), NOW - 3 * 86400), DAY, NOW) == (old(3), 1) and E._fa_unstamped_parse("%s@%.0f#1" % (old(3), NOW), DAY, NOW) is None)
fresh([BAD]); memval(BAD, "%s@%.0f#1" % (old(3), NOW))
ok("r1: stored earlier day but wall clock says today: counts", scan(DAY)[0] == 7.0)
fresh([BAD]); memval(BAD, "%s@%.0f#1" % (old(3), NOW - 3 * 86400))
ok("r1: stored earlier day backed by the wall clock: ages out", scan(DAY)[0] == 0.0)
fresh([BAD]); memval(BAD, "%s@%.0f#1" % (old(3), NOW + 10 * 86400))
ok("r1: wall clock in the future: counts", scan(DAY)[0] == 7.0)
for nm, v in (("empty", ""), ("zero", "0"), ("number", 0), ("future day", "%s@%.0f#1" % (TOMORROW, NOW)), ("older than 60 days", "%s@%.0f#1" % (old(90), NOW - 90 * 86400)),
              ("bad date", "2026-13-45@1#1"), ("plain day", old(3)), ("no wall clock", old(3) + "#1")):
    fresh([BAD]); memval(BAD, v)
    ok("r3: damaged memory value (%s) counts as first seen today" % nm, scan(DAY)[0] == 7.0 and _re.match(r"^\d{4}-\d\d-\d\d@\d+#1$", json.load(open(MEM))[E._fa_unstamped_key(BAD)]) is not None)
fresh([BAD]); scan(DAY)
ok("r3: ...and a healed value then ages out the next day", scan(TOMORROW)[0] == 0.0)
# identical lines
anon2 = '{"at": null, "result": "hedged", "hedge_cost": 3.0}\n'
fresh([anon2]); scan(DAY)
v = json.load(open(MEM))
json.dump({k: "%s@%.0f#1" % (old(2), NOW - 2 * 86400) for k in v}, open(MEM, "w"))
ok("r2: one old line ages out", scan(DAY)[0] == 0.0)
open(E.SELL_LOG, "a").write(anon2)
ok("r2: a newly written identical line does not inherit the older day (all copies count today)", scan(DAY)[0] == 6.0)
ok("r2: ...and both age out the next day", scan(TOMORROW)[0] == 0.0)
fresh([anon2, anon2]); scan(DAY)
open(E.SELL_LOG, "w").write(GOOD)                     # the lines leave the log
scan(DAY)
ok("r2: keys of lines that left the log are forgotten at once", json.load(open(MEM)) == {})
fresh([anon2]); scan(DAY)
ok("r2: an identical line appearing later starts fresh (counts today)", scan(DAY)[0] == 3.0)
# soft cache
fresh([BAD])
E._fa_unstamped_save = lambda *a, **k: False
E._FA_HEDGE_SPEND.update(key=None); E._FA_HEDGE_SPEND.pop("until", None)
calls = []
real_scan = E._fa_hedge_scan
E._fa_hedge_scan = lambda *a, **k: (calls.append(1), real_scan(*a, **k))[1]
r1 = E._fa_hedge_spend_read3(DAY, 100.0); r2 = E._fa_hedge_spend_read3(DAY, 100.0)
ok("r5: unwritable memory: the answer is counted today and cached briefly (one scan for two reads)", r1[0] == 7.0 and r2[0] == 7.0 and len(calls) == 1)
E._FA_HEDGE_SPEND["until"] = time.time() - 1
E._fa_hedge_spend_read3(DAY, 100.0)
ok("r5: ...and rescanned after the short cache expires", len(calls) == 2)
E._fa_hedge_scan = real_scan; E._fa_unstamped_save = real_save

# ---- a hedge_unknown row changes no gate, posterior or refresh
def snap():
    E.CH_LIVE.update(at=NOW, by={"nba": {"verdict": "QUALIFIES"}}, act={"HEDGE": {"nba": {"verdict": "FAILS"}}})
    return (E.chooser_live_gate("nba", NOW), E.chooser_live_gate("nba", NOW, "HEDGE"), E.chooser_live_gate("nba", NOW, "CUT"),
            json.dumps(E.chooser_grad_posts(NOW), sort_keys=True, default=str))
E.store_x("delete from chooser_shadow where kind='hedge_unknown'")
E.CFG.update(chooser_shadow=True)
def grad():
    E.chooser_grad_refresh(NOW + 1, force=True)
    return json.dumps({k: E.CH_GRAD.get(k) for k in ("fr", "frp", "spent", "acts")}, sort_keys=True, default=str)
before = snap(); g0 = grad()
E.chooser_did_note({"result": "hedge check", "ticker": T, "why": "chooser hedge", "hedge_cost": 8.0, "live": True, "chooser": {"league": "nba"}})
E.chooser_flush(NOW)
ok("r4: the unknown row is present", len(E.store_rows("select 1 from chooser_shadow where kind='hedge_unknown'")) >= 1)
ok("r4: chooser_live_gate and chooser_grad_posts unchanged with it present", snap() == before)
ok("r4: chooser_grad_refresh unchanged with it present", grad() == g0)
# report
import importlib.util as _iu
_rs = _iu.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "chooser_report.py")); R = _iu.module_from_spec(_rs); _rs.loader.exec_module(R)
rows_ = [{"kind": "combo", "would_do": "HOLD", "rules_did": "HOLD", "scored": 0}, {"kind": "hedge_unknown", "would_do": "HEDGE", "rules_did": "HOLD", "scored": 0}]
txt = R.render(rows_, [], [])
ok("r4: the report leaves the unknown row out of the HEDGE and disagree counts", "rows=1 " in txt and "hedge=0" in txt and "disagree=0" in txt)

# ---- review 2: a lowered count that could not be saved must not hide a new identical line (tighten only)
def memold(line, n):
    open(MEM, "w").write(json.dumps({E._fa_unstamped_key(line): "%s@%.0f#%d" % (old(2), NOW - 2 * 86400, n)}))
A3 = '{"at": null, "result": "hedged", "hedge_cost": 3.0}\n'
def nosave():
    E._fa_unstamped_save = lambda *a, **k: False
def realsave():
    E._fa_unstamped_save = real_save
# stale memory says 3 old copies; the log is cut to 1 (save fails); then 2 new identical copies arrive: all 3 must count today
fresh([A3]); memold(A3, 3)
nosave()
ok("s1: log cut to fewer copies, lowered count not saved: the old copy still ages out", scan(DAY)[0] == 0.0)
open(E.SELL_LOG, "a").write(A3 + A3)
r = scan(DAY)
ok("s1: ...then new identical copies bring the count back to the stale value: all count today, not cached long", r[0] == 9.0 and r[2] is False)
ok("s1: ...and the failed key stays marked while saves keep failing", len(E._FA_UNSAVED) == 1 and scan(DAY)[0] == 9.0)
realsave()
ok("s1: once a save succeeds the new copies keep counting today and the mark clears", scan(DAY)[0] == 9.0 and not E._FA_UNSAVED)
ok("s1: ...and they age out the next day", scan(TOMORROW)[0] == 0.0)
# the same through the cached read: the soft result is not kept beyond the short window
fresh([A3]); memold(A3, 3)
nosave(); E._FA_HEDGE_SPEND.update(key=None); E._FA_HEDGE_SPEND.pop("until", None)
E._fa_hedge_spend_read3(DAY, 100.0)
open(E.SELL_LOG, "a").write(A3 + A3)
ok("s1: through the cached read the new copies count (the log changed, so the entry dropped)", E._fa_hedge_spend_read3(DAY, 100.0)[0] == 9.0 and "until" in E._FA_HEDGE_SPEND)
realsave()
# the log loses copies, the lower count IS recorded, then a new copy is added and counted
fresh([A3, A3, A3]); memold(A3, 3)
open(E.SELL_LOG, "w").write(A3)
ok("s2: fewer copies: the old one still ages out", scan(DAY)[0] == 0.0)
ok("s2: ...and the lower count is recorded", json.load(open(MEM))[E._fa_unstamped_key(A3)].endswith("#1"))
open(E.SELL_LOG, "a").write(A3)
ok("s2: a new copy is then counted (both copies count today)", scan(DAY)[0] == 6.0)
# the 60 s cache drops when a line is added or the day changes
fresh([A3]); memold(A3, 1)
E._FA_HEDGE_SPEND.update(key=None); E._FA_HEDGE_SPEND.pop("until", None)
ok("s3: first read", E._fa_hedge_spend_read3(DAY, 100.0)[0] == 0.0)
ok("s3: repeat read is served from the cache (no rescan)", E._fa_hedge_spend_read3(DAY, 100.0)[0] == 0.0 and E._FA_HEDGE_SPEND["key"] is not None)
open(E.SELL_LOG, "a").write(GOOD)
ok("s3: a line added drops the cached answer", E._fa_hedge_spend_read3(DAY, 100.0)[0] == 10.0)
ok("s3: a changed day drops the cached answer", E._fa_hedge_spend_read3(TOMORROW, 100.0)[0] == 0.0)

# ---- review 3: a key that left the log (count 0) and a fail-closed early return are covered too
def rescan3(first_lines, then_append, others=()):
    fresh(list(others) + first_lines); memold(A3, 3)
    for l in others: pass
    nosave()
    scan(DAY)                                          # the log is cut to fewer lines (save fails)
    open(E.SELL_LOG, "a").write("".join(then_append))
    r = scan(DAY)
    realsave()
    return r
ok("t1: 3 copies -> 0 (nothing else damaged) -> 1 new copy: counts today", rescan3([], [A3])[0] == 3.0)
ok("t1: ...the mark clears once a save works", scan(DAY)[0] == 3.0 and not E._FA_UNSAVED)
OTHER = '{"at": "q", "ticker": "T7", "result": "hedged", "hedge_cost": 2.0}\n'
r = rescan3([OTHER], [A3, A3, A3])
ok("t2: 3 copies -> 0 while another damaged row stays -> 3 new copies: all count today, not cached long", r[0] == 11.0 and r[2] is False)
# fail-closed early return: stale counts must not hide a new copy
fresh([A3]); memold(A3, 3)
open(E.SELL_LOG, "a").write("{not json at all\n")
nosave()
ok("t3: a fail-closed scan is reported as such", scan(DAY)[1] is True)
open(E.SELL_LOG, "w").write(A3 + A3 + A3)
r = scan(DAY)
realsave()
ok("t3: after the early return, the stale count cannot hide the copies (all count today)", r[0] == 9.0)

# ---- review notes (1366): the forced save at the no-damaged-rows branch, and the marks shared across the watcher's engine copies
# no unstamped row left in the log, a memory file with nothing in it, but leftover marks: the file is still rewritten and the marks clear
for mark in ("*", "k-left"):
    fresh([GOOD])
    open(MEM, "w").write("{ }")                        # an empty map, written in a way a rewrite changes (the rewrite is compact)
    E._FA_UNSAVED.add(mark)
    r = scan(DAY)
    ok("n1: no damaged rows, leftover mark %r: the answer is the stamped hedge only" % mark, r == (10.0, False, True))
    ok("n1: ...the memory file is rewritten (forced save)", open(MEM).read() == "{}")
    ok("n1: ...and the marks clear", not E._FA_UNSAVED)
fresh([GOOD])
open(MEM, "w").write("{ }")
ok("n1: no marks and nothing remembered: the file is left alone", scan(DAY)[0] == 10.0 and open(MEM).read() == "{ }")
# the same forced save, when the write fails: the marks stay
fresh([GOOD])
open(MEM, "w").write("{ }")
E._FA_UNSAVED.add("*")
nosave()
r = scan(DAY)
realsave()
ok("n1: ...a failed forced save keeps the marks and is not cached long", "*" in E._FA_UNSAVED and r[2] is False)

# share_account_cooldown leaves the watcher's engine copies holding the SAME marks set, and a mark made via one is seen by the other
import sys as _sys
_argv = _sys.argv
_sys.argv = ["combo_watcher.py", "--webapp"]
_ws = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(_ws); _ws.loader.exec_module(W)
_sys.argv = _argv
_s2 = importlib.util.spec_from_file_location("E2", "wahome/engine.py"); E2 = importlib.util.module_from_spec(_s2); _s2.loader.exec_module(E2)
ok("n2: before sharing, the copies hold their own sets", E._FA_UNSAVED is not E2._FA_UNSAVED)
W._COOL_SHARED.clear()
first = E._FA_UNSAVED
W.share_account_cooldown(E)
W.share_account_cooldown(E2)
ok("n2: both copies hold the SAME set object, the first copy's", E._FA_UNSAVED is E2._FA_UNSAVED and E2._FA_UNSAVED is first)
for _ in range(3):
    W.share_account_cooldown(E2); W.share_account_cooldown(E)
ok("n2: repeated calls (either order) keep it shared and the same object", E._FA_UNSAVED is E2._FA_UNSAVED and E._FA_UNSAVED is first)
E._FA_UNSAVED.clear()
E._FA_UNSAVED.add("via-E")
ok("n2: a mark made via one copy is seen by the other", "via-E" in E2._FA_UNSAVED)
E2._FA_UNSAVED.add("via-E2")
ok("n2: ...in both directions", "via-E2" in E._FA_UNSAVED)
E2._FA_UNSAVED.clear()
ok("n2: ...and a clear via one copy clears both", not E._FA_UNSAVED)
E._FA_UNSAVED.clear()
