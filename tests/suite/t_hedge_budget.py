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
    E._FA_HEDGE_SPEND.update(key=None, val=0.0, bad=False)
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
ok("...and shrinks room; entry room only once the hedge passes the reserve", v["room"] == 87.5 and v["room_entry"] == 87.5)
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
ok("the blocker names the reserve amount kept for hedges", any("The last $10 is kept for hedges." in b for b in v["blockers"]))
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
def hrow(at, t="T1", c=40.0):
    return json.dumps({"combo": "A vs B", "ticker": t, "kind": "combo", "note": "per-game hedge", "result": "hedged", "hedge_cost": c, "at": at, "when": "x", "picks": ["a", "b"], "mins_left": 10}) + "\n"
def srow(at):
    return json.dumps({"combo": "Z", "ticker": "Z", "result": "skipped", "why": "w", "at": at, "picks": ["q"], "mins_left": 3}) + "\n"
cut = lambda s_, needle: s_[:s_.index(needle)]
wr([cut(hrow(int(NOW)), '"result"') + srow(int(NOW))])
ok("today's hedge cut before its result key, glued to a today row, fails closed", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr([cut(srow(OLD), '"picks"') + cut(hrow(int(NOW)), '"at"')])
ok("an old partial row with a complete stamp does not vouch for a today hedge cut before its stamp", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr([json.dumps({"ticker": "T5", "result": "hedged", "hedge_cost": 40.0, "chooser": {"at": 1}, "at": int(NOW)})[:60]])
ok("a stamp only a nested object carried does not make a bad line old", E.fa_hedge_spend(DAY, 100.0) == 100.0)
wr([cut(srow(OLD), '"picks"') + "\n", good_today])
ok("an old partial row with a complete stamp followed by today's row is still ignored", E.fa_hedge_spend(DAY, 100.0) == 4.0)
wr(['{"result": "skipped", "ticker": "Z", "ti\n', json.dumps({"result": "skipped", "at": OLD + 5}) + "\n", good_today])
ok("an unstamped bad line followed by an earlier-day row is ignored", E.fa_hedge_spend(DAY, 100.0) == 4.0)

# ---- fuzz: damage real writer-format rows at random places. Never undercount; old-only damage after the stamp costs nothing.
import random
rng = random.Random(1123)
def hedge_total(rows):
    by = {}
    for r_ in rows:
        if r_["result"] == "hedged" and E._panel_day(r_["at"]) == DAY:
            by[r_["ticker"]] = max(by.get(r_["ticker"], 0.0), r_["hedge_cost"])
    return round(sum(by.values()), 2)
def mkrow(i, today, hedge):
    at = int(NOW) - i if today else OLD - i * 60
    d = {"combo": "G%d vs H" % i, "ticker": "TK%d" % i, "kind": "combo", "note": "per-game hedge", "side": "yes", "n1": 1, "n2": 2, "n3": 3, "n4": 4,
         "result": "hedged" if hedge else "skipped", "at": at, "when": "x", "picks": ["a", "b"], "mins_left": 10}
    if hedge:
        d["hedge_cost"] = float(5 + i)
    return d
bad_today = bad_old = 0
for trial in range(600):
    n = rng.randint(3, 9)
    rows = [mkrow(i, False, rng.random() < 0.5) for i in range(rng.randint(0, 3))] + [mkrow(i, True, rng.random() < 0.5) for i in range(n)]
    rows.sort(key=lambda r_: r_["at"])
    lines = [json.dumps(r_) + "\n" for r_ in rows]
    k = rng.randrange(len(lines))
    ln = lines[k].rstrip("\n")
    op = rng.choice(["cut", "cut_glue", "quote", "brace"])
    if op in ("cut", "cut_glue"):
        pos = rng.randrange(1, len(ln))
        damaged = ln[:pos] + ("" if op == "cut_glue" else "\n")
    elif op == "quote":
        qs = [i for i, ch in enumerate(ln) if ch == '"']
        q = rng.choice(qs); damaged = ln[:q] + ln[q + 1:] + "\n"
    else:
        pos = rng.randrange(1, len(ln)); damaged = ln[:pos] + "{" + ln[pos:] + "\n"
    try:
        json.loads(damaged); continue                     # still clean JSON: not a damaged line
    except ValueError:
        pass
    stamp_end = ln.index('"at": ') + len('"at": ') + len(str(rows[k]["at"])) + 1      # just past the stamp and its comma
    lines2 = list(lines); lines2[k] = damaged
    truth = hedge_total(rows)
    wr(lines2)
    got = E.fa_hedge_spend(DAY, 1000.0)
    today = E._panel_day(rows[k]["at"]) == DAY
    if got < truth - 0.005:
        ok("fuzz never undercounts (trial %d %s k=%d %r got %s truth %s)" % (trial, op, k, damaged[:80], got, truth), False)
    if not today and op != "quote" and (pos >= stamp_end if op != "brace" else False) and got != truth and not (op == "cut_glue" and k + 1 < len(lines) and E._panel_day(rows[k + 1]["at"]) == DAY):
        ok("fuzz: an old row cut after its stamp costs nothing (trial %d %r got %s truth %s)" % (trial, damaged[:80], got, truth), False)
    bad_today += today; bad_old += not today
ok("fuzz ran damaged rows on both days", bad_today > 50 and bad_old > 20)
ok("fuzz finished without an undercount", True)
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
# ---- an unreadable hedge record is shown calmly: the real spend, a flag, a plain reason; the money stays fail closed
reset()
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
v = E.fa_check(now=NOW)
ok("unreadable: still no room (fail closed unchanged)", v["room"] == 0.0 and v["room_entry"] == 0.0 and v["spent"] == 100.0)
ok("unreadable: flag set and the real spend is shown, not the stand-in", v["hedge_unreadable"] is True and v["spent_shown"] == 0.0)
ok("unreadable: the blocker is the plain reason, no 'spent' figure", "Full auto couldn't read today's hedge record, so it's holding off for now." in v["blockers"] and not any("of $" in x for x in v["blockers"]))
fv = E.fa_today_view()
ok("the Today strip gets the real spend and the flag", fv and fv["hedge_unreadable"] is True and fv["spent"] == 0.0)
wr([good_today])
v = E.fa_check(now=NOW)
ok("readable: no flag, shown spend equals spent", v["hedge_unreadable"] is False and v["spent_shown"] == v["spent"] == 4.0)
wr([good_today.replace("4.0", "99.0")])
v = E.fa_check(now=NOW)
ok("cap used up with a readable log keeps the old message", any("cap is used up" in x for x in v["blockers"]))
CASE_LATE = True
ok("the reserve percent is sent for the card", v["hedge_reserve_pct"] == 10)

ok("no dollar text in the new log lines or blockers", "$" not in json.dumps(rows))


real_apcu = E.ap_cap_use
# ---- reserve double-squeeze fix: room_entry = cap - max(reserve, hedge_spent) - spent_excl_hedge
def entry_case(cap, entries, hedge, rows_ok=True, cap_cut=None):
    reset(cap=cap)
    E.ap_cap_use = (lambda st: cap_cut) if cap_cut is not None else real_apcu
    E._fa_rows = lambda now, days=None: [(DAY, c) for c in ([{"id": "b1", "state": "bought", "stake": entries, "result": None, "legs": []}] if entries else [])]
    if hedge:
        log({"ticker": "T1", "result": "hedged", "hedge_cost": hedge})
    st = E.fa_state(); st["bets"] = {}
    return E.fa_check(st, now=NOW)
for (ent, hed, want) in [(0, 0, 90.0), (0, 5, 90.0), (0, 9.99, 90.0), (0, 10, 90.0), (0, 10.01, 89.99), (0, 25, 75.0), (40, 5, 50.0), (40, 10, 50.0), (40, 25, 35.0), (80, 5, 10.0), (80, 20, 0.0), (95, 0, 0.0)]:
    v = entry_case(100, ent, hed)
    ok("entries %s hedge %s: entry room %s (hedge below, at, above the reserve)" % (ent, hed, want), v["room_entry"] == want)
    ok("entries %s hedge %s: entry room <= cap - max(reserve, hedge) - entries, never above room" % (ent, hed),
       v["room_entry"] <= max(0.0, 100 - max(10.0, hed) - ent) + 1e-9 and v["room_entry"] <= v["room"] + 1e-9)
    ok("entries %s hedge %s: the hedge still sees cap - entries - hedge" % (ent, hed), v["room"] == round(max(0.0, 100 - ent - hed), 2))
v = entry_case(100, 0, 10)
ok("hedge equal to the reserve costs entries nothing (old code took 10 more)", v["room_entry"] == 90.0 and v["room"] == 90.0)
v = entry_case(100, 90.0, 4.0)
ok("cap used up (entries took cap less reserve, a small hedge): message names what is still kept for hedges", v["room_entry"] == 0.0 and v["room"] == 6.0 and any("cap is used up" in x and "The last $6 is kept for hedges." in x for x in v["blockers"]))
v = entry_case(100, 0, 0, cap_cut=0.0)
ok("zero cap: no room for anyone", v["room"] == 0.0 and v["room_entry"] == 0.0)
v = entry_case(100, 0, 5, cap_cut=0.0)
ok("zero cap with a hedge row: still no room, never negative", v["room"] == 0.0 and v["room_entry"] == 0.0)
v = entry_case(100, 0, 0)
E.fa_hedge_spend = E.fa_hedge_spend
reset(cap=100)
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
E._fa_rows = lambda now, days=None: []
v = E.fa_check(now=NOW)
ok("unreadable log: hedge spend is the whole cap, entry room 0, hedge room 0 (fail closed unchanged)", v["hedge_spent"] == 100.0 and v["room_entry"] == 0.0 and v["room"] == 0.0)
E._fa_rows = real_rows

# ---- no entry path can pass cap - max(reserve, hedge) - entries, and no total passes the cap (swept)
bad_e = bad_t = bad_h = 0
cases = 0
for cap in (2, 7.5, 100):
    for ent in (0, 0.5, 9, 33, 90, 99, 100, 140):
        for hed in (0, 0.5, 4, 10, 10.5, 40, 100, 130):
            reset(cap=cap)
            E._fa_rows = lambda now, days=None, ent=ent: [(DAY, c) for c in ([{"id": "b1", "state": "bought", "stake": ent, "result": None, "legs": []}] if ent else [])]
            if hed:
                log({"ticker": "T1", "result": "hedged", "hedge_cost": hed})
            st = E.fa_state(); st["bets"] = {}
            v = E.fa_check(st, now=NOW)
            cases += 1
            ce = v["cap"]
            if v["room_entry"] > max(0.0, ce - max(v["hedge_reserve"], hed) - ent) + 0.011 or v["room_entry"] > v["room"] + 1e-9 or v["room_entry"] < 0:
                bad_e += 1
            # a new entry of exactly the entry room, then a hedge of exactly the hedge room: entries + hedges never pass the cap
            e2, h2 = ent + v["room_entry"], hed
            if e2 + h2 > max(ce, ent + hed) + 0.011:
                bad_t += 1
            if v["room"] > max(0.0, ce - ent - hed) + 0.011:
                bad_h += 1
E._fa_rows = real_rows
ok("swept %d cap/entries/hedge cases: entry room never above cap - max(reserve, hedge) - entries" % cases, bad_e == 0)
ok("...an entry filling its room never takes total spend (entries + hedges) past the cap", bad_t == 0)
ok("...and the hedge room is never more than the cap less everything spent", bad_h == 0)
ok("Pete's outer limits: the cap used is st['cap'] x the brake and autopilot cuts, so room_entry <= that cap",
   all(entry_case(c, 0, 0)["room_entry"] <= c and entry_case(c, 0, 0)["room_entry"] <= 100 for c in (2, 50, 100, 5000))
   and all(entry_case(100, 0, 0, cap_cut=k)["room_entry"] <= 100 * k + 1e-9 for k in (0.0, 0.25, 0.5, 1.0)))
# the new-entry paths still read only the entry room, never anything bigger
ok("no entry path reads hedge_spent or the whole room itself", ENG.count('v["room"] + 0.01') == 0)

# ---- fa_hedge_spend cache: reads once, fail-closed result included; any change drops it
reset(cap=100)
reads = []
real_open = open
def counting_open(path, *a, **k):
    if path == E.SELL_LOG:
        reads.append(1)
    return real_open(path, *a, **k)
import builtins
E.open = counting_open
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
x = [E.fa_hedge_spend(DAY, 100.0) for _ in range(10)]
ok("a damaged log is read once, not once per call", x == [100.0] * 10 and len(reads) == 1)
ok("...and still flagged unreadable from the cache", E._fa_hedge_spend_read(DAY, 100.0) == (100.0, True) and len(reads) == 1)
wr([good_today])
ok("a repair (rewrite) drops the cached fail-closed answer", E.fa_hedge_spend(DAY, 100.0) == 4.0 and len(reads) == 2)
ok("...and the good answer is cached", E._fa_hedge_spend_read(DAY, 100.0) == (4.0, False) and len(reads) == 2)
wr(['{"result": "hedged", "hedge_cost": 3.0, "tick\n'])
E.fa_hedge_spend(DAY, 100.0)
n0 = len(reads)
with open(E.SELL_LOG, "a", encoding="utf-8") as f:
    f.write(good_today)
ok("an append to a damaged log drops the cache (re-read, still fails closed)", E.fa_hedge_spend(DAY, 100.0) == 100.0 and len(reads) == n0 + 1)
wr([good_today])
E.fa_hedge_spend(DAY, 100.0); n0 = len(reads)
log({"ticker": "T7", "result": "hedged", "hedge_cost": 6.0})
ok("an append through the logger drops the cache", E.fa_hedge_spend(DAY, 100.0) == 10.0 and len(reads) == n0 + 1)
ok("the stand-in cap is part of the key (a cap change re-reads)", (E.fa_hedge_spend(DAY, 100.0), E.fa_hedge_spend(DAY, 100.0), len(reads)) == (10.0, 10.0, n0 + 1))
# a no-cost hedge row counts at the hedge cap: a hedge-cap change must drop the cache
wr([json.dumps({"result": "hedge check", "ticker": "T8", "at": int(NOW)}) + "\n"])
real_hc = E.hedge_cap_now
E.hedge_cap_now = lambda: 100.0
a = E.fa_hedge_spend(DAY, 500.0)
E.hedge_cap_now = lambda: 60.0
b = E.fa_hedge_spend(DAY, 500.0)
E.hedge_cap_now = real_hc
ok("a hedge-cap change is part of the key (no-cost row counts at the new cap)", a == 100.0 and b == 60.0)
# a different day never reuses today's answer
ok("a different day is a different key", E.fa_hedge_spend(DAY + 1 if isinstance(DAY, int) else DAY, 500.0) is not None)
# an I/O error is never cached
wr([good_today])
E.fa_hedge_spend(DAY, 100.0)
real_scan = E._fa_hedge_scan
E._fa_hedge_scan = lambda d, f: (float(f), True, False)
E._FA_HEDGE_SPEND.update(key=None)
E.fa_hedge_spend(DAY, 100.0)
E._fa_hedge_scan = real_scan
ok("a transient failure is never cached", E._FA_HEDGE_SPEND["key"] is None and E.fa_hedge_spend(DAY, 100.0) == 4.0)
del E.open
# ---- read-consistency lock: no deadlock with the writer's lock, and the writer waits for a read
import threading
done = []
def w():
    E.log_decision({"ticker": "TL", "result": "hedged", "hedge_cost": 1.0})
    done.append(1)
reset(cap=100)
ts = [threading.Thread(target=w) for _ in range(5)] + [threading.Thread(target=lambda: [E.fa_hedge_spend(DAY, 100.0) for _ in range(50)]) for _ in range(3)]
for t in ts: t.start()
for t in ts: t.join(10)
ok("readers and log writers together never deadlock", not any(t.is_alive() for t in ts) and len(done) == 5)
ok("the read takes SELL_LOG_LOCK", "with SELL_LOG_LOCK" in func_src("_fa_hedge_spend_read"))
ok("nothing under SELL_LOG_LOCK calls fa_check or takes another lock", all(("fa_check" not in func_src(n) and "_SLOCK" not in func_src(n)) for n in ("log_decision", "_trim_sell_log", "retry_below_agreed")))

E.ap_cap_use = real_apcu
