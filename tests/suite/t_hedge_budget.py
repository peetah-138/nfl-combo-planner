# CHECK: group=engine
# Hedge budget: money the app's automatic hedges spend counts against Full auto's spent-today like a new bet, and a fixed slice of the daily cap
# (FA_HEDGE_RESERVE) is kept back from NEW entries so a hedge is never crowded out. Real fa_check, fa_hedge_spend, _fa_entry_room and
# chooser_hedge_act; the sale log is a real file; Kalshi is fake and nothing is ever sent. Fail closed everywhere, no dollar text in notes.
import os, io, json, time, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")
E.fetch_account = lambda **k: ([], 300.0, None)
E.can_trade = lambda: True
E.TRADING_PAUSED = None
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
NOW = time.time()
DAY = E._panel_day(NOW)


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    return ENG[i:ENG.index("\n\n\n", i)] + "\n"


def log(rec, at=None):
    with open(E.SELL_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(rec, at=int(at or NOW))) + "\n")


def reset(cap=100):
    for p in (E._fa_path(), E.SELL_LOG):
        try:
            os.remove(p)
        except OSError:
            pass
    E._FA_HEDGE_SPEND.update(key=None, val={})
    E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
    E.fa_set(True, limits={"cap": cap, "max_open": 30, "day_loss": 100})


# ---- the reserve with no hedges: entries see the cap less 10%, hedges see all of it
reset()
v = E.fa_check(now=NOW)
ok("reserve is a modest fixed share", 0 < E.FA_HEDGE_RESERVE <= 0.2)
ok("no hedges: nothing counted", v["hedge_spent"] == 0 and v["spent"] == 0)
ok("a hedge sees the whole cap as room", v["room"] == 100.0 and v["cap"] == 100.0)
ok("a new entry sees the cap less the reserve", v["room_entry"] == 90.0 and v["hedge_reserve"] == 10.0)
ok("_fa_entry_room reads the entry room", E._fa_entry_room(v) == 90.0)
ok("a check dict without room_entry falls back to room", E._fa_entry_room({"room": 7.0}) == 7.0)
try:
    E._fa_entry_room({"room": 1.0, "room_entry": "x"}); bad = False
except (TypeError, ValueError):
    bad = True
ok("an unreadable entry room raises (the caller buys nothing)", bad)

# ---- a hedge counts as spent, like a new bet
log({"ticker": "T1", "result": "hedged", "hedge_cost": 12.5, "why": "chooser hedge"})
v = E.fa_check(now=NOW)
ok("a filled hedge adds its cost to spent", v["spent"] == 12.5 and v["hedge_spent"] == 12.5)
ok("...and shrinks room and entry room by the same amount", v["room"] == 87.5 and v["room_entry"] == 77.5)
ok("a hedge failure (no money moved) counts nothing", (log({"ticker": "T9", "result": "hedge failed", "hedge_cost": 40.0}) or E.fa_check(now=NOW)["hedge_spent"]) == 12.5)
log({"ticker": "T2", "result": "hedge check", "hedge_cost": 5.0, "why": "chooser hedge"})
ok("an unknown-fill 'hedge check' counts at its whole cost", E.fa_check(now=NOW)["hedge_spent"] == 17.5)
log({"ticker": "T2", "result": "hedge check", "hedge_cost": 5.0, "note": "a second row for the same hedge"})
ok("a second row for the same combo is not counted twice", E.fa_check(now=NOW)["hedge_spent"] == 17.5)
log({"ticker": "T3", "result": "hedged", "hedge_cost": 9.0}, at=NOW - 3 * 86400)
ok("an earlier day's hedge does not count today", E.fa_check(now=NOW)["hedge_spent"] == 17.5)
log({"ticker": "T4", "result": "hedge check", "why": "chooser hedge"})
ok("a 'hedge check' with no recorded cost counts as the hedge cap (never zero)", E.fa_check(now=NOW)["hedge_spent"] == round(17.5 + E.hedge_cap_now(), 2))

# ---- the cap and the reserve interact: earlier entries cannot starve a hedge; a hedge cannot pass the cap
reset(cap=100)
E.fa_hedge_spend = E.fa_hedge_spend
real_rows = E._fa_rows
FAKE = [{"id": "b1", "state": "bought", "stake": 90.0, "result": None, "legs": []}]
E._fa_rows = lambda now, days=None: [(DAY, c) for c in FAKE]
st = E.fa_state(); st["bets"] = {}
v = E.fa_check(st, now=NOW)
ok("entries have used all they may (cap less reserve)", v["spent"] == 90.0 and v["room_entry"] == 0.0)
ok("...so an entry is blocked and the card says so", any("spending cap is used up" in b for b in v["blockers"]))
ok("...but a hedge still has the reserve", v["room"] == 10.0)
ok("the blocker says the last part is kept for a hedge", any("kept for a hedge" in b for b in v["blockers"]))
log({"ticker": "T1", "result": "hedged", "hedge_cost": 10.0})
v = E.fa_check(st, now=NOW)
ok("after the hedge, spent equals the cap and nothing is left for anyone", v["spent"] == 100.0 and v["room"] == 0.0 and v["room_entry"] == 0.0)
log({"ticker": "T5", "result": "hedged", "hedge_cost": 30.0})
v = E.fa_check(st, now=NOW)
ok("spent can read over the cap but room never goes negative", v["room"] == 0.0 and v["room_entry"] == 0.0 and v["spent"] == 130.0)
E._fa_rows = real_rows

# ---- fail closed: an unreadable or corrupt log leaves no room
reset(cap=100)
with open(E.SELL_LOG, "w", encoding="utf-8") as f:
    f.write('{"result": "hedged", "hedge_cost": 3.0, "ticker": "T1" broken\n')
v = E.fa_check(now=NOW)
ok("a corrupt hedge row leaves no spending room (fails closed)", v["room"] == 0.0 and v["room_entry"] == 0.0 and v["hedge_spent"] == 100.0)
with open(E.SELL_LOG, "w", encoding="utf-8") as f:
    f.write(json.dumps({"result": "hedged", "hedge_cost": float("nan"), "ticker": "T1", "at": int(NOW)}) + "\n")
ok("a hedge row with a non-number cost fails closed", E.fa_check(now=NOW)["room"] == 0.0)
os.remove(E.SELL_LOG)
ok("a missing log is simply no hedges", E.fa_check(now=NOW)["hedge_spent"] == 0.0)
ok("an unreadable log returns the fallback, never zero", (lambda: (setattr(E, "SELL_LOG", os.path.dirname(E.SELL_LOG)), E.fa_hedge_spend(DAY, 77.0))[1])() == 77.0)
E.SELL_LOG = os.path.join(E.HERE, "sells.jsonl")

# ---- an old corrupt line must not freeze today (liveness), a possibly-today one still fails closed
OLD = int(NOW) - 30 * 86400
def wr(lines):
    with open(E.SELL_LOG, "w", encoding="utf-8") as f:
        f.write("".join(lines))
good_old = json.dumps({"result": "hedged", "hedge_cost": 9.0, "ticker": "O1", "at": OLD}) + "\n"
good_today = json.dumps({"result": "hedged", "hedge_cost": 4.0, "ticker": "T1", "at": int(NOW)}) + "\n"
wr(['{"result": "hedged", "hedge_cost": 3.0, "ticker": "X", "at": %d, broken\n' % OLD, good_today])
ok("an old corrupt line with a readable old stamp is ignored", E.fa_hedge_spend(DAY, 100.0) == 4.0)
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n', good_old, good_today])
ok("a corrupt line with no stamp before an older good row is ignored", E.fa_hedge_spend(DAY, 100.0) == 4.0)
wr([good_old, '{"result": "hedged", "hedge_cost": 3.0, "tick\n', good_today])
ok("a corrupt line with no stamp right before today's row fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr([good_today, '{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
ok("a corrupt line after today's first good row fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr(['{"result": "hedged", "hedge_cost": 3.0, "at": %d, broken\n' % int(NOW), good_old])
ok("a corrupt line with today's stamp fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
ok("a lone corrupt line with no later row fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr(['{"result": "skipped", "ticker": "Z", "at": %d, "picks": ["a' % OLD + good_today])
ok("an old partial line with a today hedge glued on is not undercounted", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr(['{"result": "hedged", "ticker": "T2", "hedge_cost": 40.0, "at": 17'])
ok("a hedge line cut off inside its stamp fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr(['{"result": "hedged", "ticker": "T2", "hedge_cost": 40.0, "at": 17\n', good_today])
ok("a cut-off stamp is not read as a 1970 date", E.fa_hedge_spend(DAY, 100.0) == 100.0)
with open(E.SELL_LOG, "wb") as f:
    f.write(('{"result": "skipped", "at": %d, "x": "' % OLD).encode() + b'\xff"}\n' + good_today.encode())
ok("a non-UTF8 byte does not freeze the cap", E.fa_hedge_spend(DAY, 100.0) == 4.0)
with open(E.SELL_LOG, "wb") as f:
    f.write(('{"result": "hedged", "hedge_cost": 3.0, "at": %d, "x": "' % OLD).encode() + b'\xff"}\n' + good_today.encode())
ok("a non-UTF8 byte inside an old hedge row is ignored, today's still counts", E.fa_hedge_spend(DAY, 100.0) == 4.0)
os.remove(E.SELL_LOG)

# ---- the cache never serves stale numbers
reset(cap=100)
log({"ticker": "T1", "result": "hedged", "hedge_cost": 4.0})
a = E.fa_hedge_spend(DAY, 100.0)
log({"ticker": "T6", "result": "hedged", "hedge_cost": 6.0})
ok("a new hedge row shows at once (cache keyed on the file)", a == 4.0 and E.fa_hedge_spend(DAY, 100.0) == 10.0)

# ---- the real hedge order reads the WHOLE room, with today's hedges in it
hs = func_src("chooser_hedge_act")
ok("the chooser hedge checks the whole room (not the entry room)", 'fc["room"] < hg["cost"]' in hs and "room_entry" not in hs)
ok("an unknown-fill chooser hedge records its cost", 'rec["hedge_cost"] = round(hg["cost"], 2)' in hs and 'cost=hg["cost"]' in hs)
rows = []
real_ld = E.log_decision
E.log_decision = lambda rec: rows.append(rec)
E.hedges_update = lambda t, **kw: None
out = []
with contextlib.redirect_stdout(io.StringIO()):
    E._chooser_hedge_unknown("KXT-1", "Lakers combo", out, cost=3.456)
E.log_decision = real_ld
ok("the unknown-outcome row carries the hedge cost", rows and rows[-1]["result"] == "hedge check" and rows[-1]["hedge_cost"] == 3.46)
with contextlib.redirect_stdout(io.StringIO()):
    E.log_decision = lambda rec: rows.append(rec)
    E._chooser_hedge_unknown("KXT-2", "Celtics combo", out)
E.log_decision = real_ld
ok("without a cost the row has none (older callers unchanged)", "hedge_cost" not in rows[-1])

# ---- every NEW-entry path reads the entry room, none reads the whole room
for fn in ("fa_slot_skips", "_full_auto_pass", "_fullslate_pass", "chooser_dd_act", "ltt_floors", "slate_feed_off_pass"):
    src = func_src(fn)
    ok("%s sizes new entries from the entry room" % fn, 'v["room"]' not in src and "_fa_entry_room(v)" in src)
ok("the double down reads the entry room", ENG.count('_fa_entry_room(v)') >= 9 and 'v["room"] + 0.01' not in ENG)
ok("no dollar text in the new log lines or blockers", "$" not in json.dumps(rows))
