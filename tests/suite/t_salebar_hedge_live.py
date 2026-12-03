# CHECK: group=engine
# #720: the sale-bar autopilot and honest hedge scoring ship ON by default (Pete's opt-in). Off = exactly today's behaviour;
# on = moves only the way the evidence supports, inside the outer bounds, and fails closed. No network, no orders.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SBAR_FILE = os.path.join(E.HERE, "sellbar.json")
E.HEDGES = os.path.join(E.HERE, "hedges.json")
E.SELL_DECLINED = os.path.join(E.HERE, "declined.json")
E.console_note = lambda *a, **k: None
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
T = "KXNBAGAME-26NOV19LALBOS-LAL"
E._ledger_table()

# ---- defaults
ok("1 both features are ON by default (Pete's opt-in)", E.SALEBAR_LIVE is True and E.HEDGE_RAISE_LIVE is True)

# ---- sale bar: blocks
rec = {"ticker": T, "kind": "win", "chance": 0.6, "offer": 3.0, "pays": 10, "frac": 1.0, "live": 1, "why": "smart"}
fair = {"ticker": T, "kind": "win", "chance": 0.6, "offer": 6.0, "pays": 10, "frac": 1.0, "live": 1, "why": "smart"}
se = E.knob_sale_expect(rec)
m_low = se[0] / se[1]
se2 = E.knob_sale_expect(fair)
m_hi = se2[0] / se2[1]


def setbar(v, frozen=False):
    E.save_json(E.SBAR_FILE, {"v": {"nba": v}, "frozen": {"nba": frozen}, "step_at": {}, "last": {}, "holds": {}, "prev": {}, "log": []})


if os.path.exists(E.SBAR_FILE):
    os.remove(E.SBAR_FILE)
ok("2 no bar set (start 0.0): nothing is blocked", E.salebar_blocks(rec) == (False, ""))
setbar(0.0)
ok("2b bar at the start: nothing is blocked", E.salebar_blocks(rec)[0] is False)
setbar(min(1.0, m_low + 0.1))
b, why = E.salebar_blocks(rec)
ok("3 a sale under the bar is blocked, with plain words", b is True and "sale bar" in why and "bar" in why, why)
ok("3b a sale at or over the bar is not blocked", E.salebar_blocks(fair)[0] is False)
ok("3c a loss cut is never blocked", E.salebar_blocks(dict(rec, why="cut loss"))[0] is False)
setbar(min(1.0, m_low + 0.1), frozen=True)
ok("3d a frozen league is never blocked", E.salebar_blocks(rec)[0] is False)
setbar(1.0)
ok("3e the bar is clamped at 1.0 (a stored 5 reads as 1.0)", E._sbar_clamp(5) == 1.0 and E._sbar_clamp(-2) == 0.0)
setbar(min(1.0, m_low + 0.1))
E.SALEBAR_LIVE = False
ok("4 flag OFF: identical to today (never blocks)", E.salebar_blocks(rec) == (False, ""))
E.SALEBAR_LIVE = True
E.ROLE_BACKUP = True
ok("4b the Pi is never blocked or touched", E.salebar_blocks(rec)[0] is False)
E.ROLE_BACKUP = False
ok("4c an unrelated record (no chance) fails open", E.salebar_blocks({"ticker": T, "why": "smart"})[0] is False)
with open(E.SBAR_FILE, "w") as f:
    f.write("{broken")
ok("4d a damaged file fails open (Smart Sell decides as today)", E.salebar_blocks(rec)[0] is False)
os.remove(E.SBAR_FILE)

# ---- sale bar: its own skips are read back from #769's sell_decline table: only the bar's tag, finished AND scored rows
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
E._decl_table()


def dec(ts, tick, tag, outcome, held, m, offer=3.0, delta="auto"):
    d = (held - offer) if (delta == "auto" and held is not None) else (None if delta == "auto" else delta)
    E.store_x("insert into sell_decline(ts, ticker, side, kind, league, tag, real, offer, cost, pays, frac, chance, why, outcome, "
              "held_payout, delta) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (ts, tick, "yes", "win", "nba", tag, 1, offer, 5.0, 10, 1.0, 0.6, f"sale bar m={m:.4f}: test", outcome, held, d))


ok("5 no rows in the table: nothing", E._sbar_declined_rows(now) == [])
dec(now - 100, T, E.SBAR_TAG, "lost", 0.0, 0.5)
dec(now - 90, T + "1", E.SBAR_TAG, "void", None, 0.5)                 # void: not evidence
dec(now - 80, T + "2", E.SBAR_TAG, "lost", None, 0.5, delta=None)       # finished but unscored: left out
dec(now - 70, T + "3", "below_cost", "lost", 0.0, 0.5)                 # another reason's row: not the bar's
dec(now - 60, T + "4", E.SBAR_TAG, None, None, 0.5, delta=None)         # not finished yet
r = E._sbar_declined_rows(now)
ok("5b only the bar's own finished, scored row counts, as money lost by skipping (d>0 = selling was right)",
   len(r) == 1 and r[0]["lg"] == "nba" and r[0]["d"] > 0 and abs(r[0]["m"] - 0.5) < 1e-9, r)
ok("5c the bar's skip tags itself as its own in the declined log", E.sell_decline_tag({"why": "sale bar m=0.5000: x"}) == ("sale_bar", 1))
E.store_x("update sell_decline set ts = ts - 1000000 * 100")
ok("5d a row older than the evidence window is left out", E._sbar_declined_rows(now) == [])
E.store_x("delete from sell_decline")
STH = E.STORE["db"]
E.STORE["db"] = None
try:
    E._sbar_declined_rows(now)
    raised = False
except Exception:
    raised = True
E.STORE["db"] = STH
ok("5e an unreadable table raises (the tick then takes no step)", raised)

# ---- sale bar through sell_bar_tick: on = moves with the evidence, never past bounds; under 20 sales = nothing
E.ap_brake_cautious = lambda st, now=None: False
DAY = 86400


def sale(ts, tick, bid, won, n=10):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, chance, outcome, held, live, ask, done) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
              (ts, tick, "sold", "smart", "win", "yes", bid * n, 5.0, n, 1.0, 0.6, "won" if won else "lost",
               float(n) if won else 0.0, 1, None))


for i in range(10):
    sale(now - (10 - i) * 0.5 * DAY, f"KXNBAGAME-26NOV{10 + i % 9:02d}AAAa{i:03d}-AAA", 0.30 if i % 2 == 0 else 0.60, i % 2 == 0)
lines = E.sell_bar_tick(now)
ok("6 under 20 sales: no step at all", lines == [] and not E._sbar_state()["v"])
E.store_x("delete from sell_log")
for i in range(60):
    sale(now - (60 - i) * 0.5 * DAY, f"KXNBAGAME-26NOV{10 + i % 9:02d}AAAb{i:03d}-AAA", 0.30 if i % 2 == 0 else 0.60, i % 2 == 0)
os.path.exists(E.SBAR_FILE) and os.remove(E.SBAR_FILE)
lines = E.sell_bar_tick(now)
bar = E._sbar_state()["v"].get("nba")
ok("7 enough evidence: ONE small step up (cheap sales that then won), inside 0 to 1", bar is not None and 0 < bar <= 0.7 + 1e-9 and len(lines) == 1, bar)
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now + 2 * DAY)
ok("7b no second step inside the week", len(E._sbar_state()["log"]) == 1)
# opposite evidence: the cheap sales were right (they LOST afterwards) -> never tightens further
E.store_x("delete from sell_log")
for i in range(60):
    sale(now - (60 - i) * 0.5 * DAY, f"KXNBAGAME-26NOV{10 + i % 9:02d}AAAc{i:03d}-AAA", 0.30 if i % 2 == 0 else 0.60, i % 2 != 0)
setbar(0.0)
E.sell_bar_tick(now + 30 * DAY)
ok("7c evidence that selling was right: the bar does not rise", (E._sbar_state()["v"].get("nba") or 0.0) == 0.0, E._sbar_state()["v"])
E.SALEBAR_LIVE = False
os.path.exists(E.SBAR_FILE) and os.remove(E.SBAR_FILE)
E.store_x("delete from sell_log")
for i in range(60):
    sale(now - (60 - i) * 0.5 * DAY, f"KXNBAGAME-26NOV{10 + i % 9:02d}AAAd{i:03d}-AAA", 0.30 if i % 2 == 0 else 0.60, i % 2 == 0)
lines = E.sell_bar_tick(now)
ok("8 flag OFF: only a record-only note, and the sale check never blocks", all("record only" in x for x in lines)
   and E.salebar_blocks(rec)[0] is False, lines)
E.SALEBAR_LIVE = True

# ---- honest hedge scoring
CB = "KXMVECOMBO-HEDGETEST1"
HT = "KXNBAGAME-26NOV19LALBOS-BOS"


def led(t, cost, back, status="won"):
    E.store_x("insert or replace into ledger(ticker, kind, league, side, cost, back, fees, status, closed) values(?,?,?,?,?,?,?,?,?)",
              (t, "combo", "nba", "yes", cost, back, 0.0, status, now))


E.store_x("create table if not exists hedge_seen(ts real, ticker text, league text, whole real, locked real, hcost real, cost real, cap real, prefer int, ok int)")
E.STORE["hseen_ok"] = True


def hedge_case(i, combo_back, hedge_back, whole):
    c, h = f"{CB}{i}", f"{HT}{i}"
    led(c, 10.0, combo_back)
    led(h, 3.0, hedge_back)
    E.store_x("insert into hedge_seen(ts, ticker, league, whole, locked, hcost, cost, cap, prefer, ok) values(?,?,?,?,?,?,?,?,?,?)",
              (now - 100, c, "nba", whole, 5.0, 3.0, 10.0, 100.0, 1, 1))
    return c, {"n": 4.0, "ticker": h, "name": "BOS"}


def put_hedges(d):
    E.save_json(E.HEDGES, d)


E.store_x("delete from ledger")
ho = {}
for i in range(10):          # hedge paid out well: combo lost (0), hedge back 10 on cost 3 -> +7 -10 = -3 net; sale would be 12-10 = +2
    c, v = hedge_case(i, 0.0, 10.0, 12.0)
    ho[c] = v
put_hedges(ho)
rows, skipped = E.hedge_honest_rows()
ok("9 honest rows use real net dollars (fees and the hedge's cost in)", len(rows) == 10 and skipped == 0
   and abs(rows[0]["hedge"] - (-3.0)) < 1e-6 and abs(rows[0]["sale"] - 2.0) < 1e-6 and rows[0]["diff"] < 0, rows[:1])
v = E.hedge_honest_view()
ok("9b an honest loss blocks a raise", v["blocks_raise"] is True and v["diff"] < 0, v)

# no placement time is kept, so the BEST cash-out offer recorded is used: a later, lower offer can never make a hedge look better
c0 = next(iter(ho))
E.store_x("insert into hedge_seen(ts, ticker, league, whole, locked, hcost, cost, cap, prefer, ok) values(?,?,?,?,?,?,?,?,?,?)",
          (now - 50, c0, "nba", 1.0, 5.0, 3.0, 10.0, 100.0, 1, 1))
rows, skipped = E.hedge_honest_rows()
r0 = [r for r in rows if abs(r["sale"] - 2.0) < 1e-6]
ok("9c a later lower offer does not shrink the sale (best offer kept)", len(r0) == 10, [r["sale"] for r in rows])

# an unfinished hedge or a combo with no ledger row is skipped and counted, never guessed
led("KXMVECOMBO-OPEN", 10.0, 0.0, status="open")
put_hedges(dict(ho, **{"KXMVECOMBO-OPEN": {"n": 2.0, "ticker": "KXNBAGAME-26NOV19LALBOS-OPENH"}, "KXMVECOMBO-NOPE": {"n": 2.0, "ticker": "X"},
                       "KXMVECOMBO-CHK": {"n": 2.0, "ticker": "Y", "check": 1}}))
rows, skipped = E.hedge_honest_rows()
ok("10 unknown outcomes are skipped and counted (a 'check' mark is ignored)", len(rows) == 10 and skipped == 2, (len(rows), skipped))

# honest win: hedges beat selling by a clear margin on 10 finished hedges
E.store_x("delete from ledger"); E.store_x("delete from hedge_seen")
ho = {}
for i in range(10):          # combo lost, hedge back 40 on cost 3 -> net +27 -10 = +17? use back 20: net 17-10=+7 vs sale 12-10=2
    c, v = hedge_case(i, 0.0, 20.0, 12.0)
    ho[c] = v
put_hedges(ho)
v = E.hedge_honest_view()
ok("10b an honest win with enough finished hedges does not block", v["blocks_raise"] is False and v["n"] == 10 and v["diff"] > 0, v)
put_hedges({k: ho[k] for k in list(ho)[:3]})
ok("10c too few finished hedges: blocks the raise", E.hedge_honest_view()["blocks_raise"] is True)
put_hedges(ho)

# knob_cap_step: the estimate says raise; the honest record decides
E.HEDGE_MIN_N = 30
rows30 = [{"kick": i, "cost": 10.0} for i in range(40)]
E._knob_res_hedge = lambda r, p: 1.0 if p.get("hedge_cap", 0) > 100 else 0.0      # the estimate: a raise helps every time
E.knob_evidence = lambda ds, tot, last, strict: {"ok": True, "gain": 1.0, "share": 0.1, "band": 1.0, "t": 5.0, "new": 40, "hold": 1.0, "hold_n": 12, "checks": {}}
E._knob_pete = lambda name: 100.0
st = {"settings": {}, "brake": {}}
r = E.knob_cap_step(rows30, st, True, now)
ok("11 honest win + estimate win: the cap steps up one $10 step", r is not None and r["to"] == 110.0 and r["status"] == "stepped", r)
ho_loss = {}
E.store_x("delete from ledger"); E.store_x("delete from hedge_seen")
for i in range(10):
    c, v = hedge_case(i, 0.0, 10.0, 12.0)
    ho_loss[c] = v
put_hedges(ho_loss)
ok("11b an honest loss stops the raise the estimate would have made", E.knob_cap_step(rows30, st, True, now) is None)
E.HEDGE_RAISE_LIVE = False
r = E.knob_cap_step(rows30, st, False, now)
ok("11c flag OFF (watch only): exactly today's path, a 'would step' note, honest record not consulted", r is not None and r["status"] == "would step", r)
E.HEDGE_RAISE_LIVE = True
st["settings"] = {"hedge_cap": {"system": 150.0, "base": 100.0}}
E._knob_pete = lambda name: 150.0
ok("11d at the $150 ceiling there is nothing to raise", E.knob_cap_step(rows30, st, True, now) is None)

# the honest view is on the Results payload and never raises
E.STORE["db"] = None
ok("12 no history file: the honest view fails closed", E.hedge_honest_view()["blocks_raise"] is True)

# ---- #796: a hedge-cap raise is re-checked against the controls at SAVE time (the start-of-run flag only decides to judge)
stp = {"knob": "hedge_cap", "from": 100.0, "to": 110.0, "status": "stepped"}
wld = dict(stp, status="would step")
okctl = {"paused": False, "frozen": set(), "holds": {}, "why": ""}
d0 = {"brake": {}, "settings": {}}
blk = lambda cr, ctl=okctl, caut=False, bad=False, d=d0: E._knob_cap_put_blocked(cr, ctl, caut, bad, d, now)
ok("13 all clear: a stepped raise is saved", blk(stp) is False)
ok("13b no raise: nothing to block", blk(None) is False)
ok("13c brake went cautious mid-run: the raise is not saved", blk(stp, caut=True) is True)
ok("13d Autopilot switched off mid-run: not saved", blk(stp, ctl=dict(okctl, paused=True)) is True)
ok("13e the cap setting paused mid-run: not saved", blk(stp, ctl=dict(okctl, frozen={"knob:hedge_cap"})) is True)
ok("13f all smart sell numbers paused mid-run: not saved", blk(stp, ctl=dict(okctl, frozen={"knobs"})) is True)
ok("13g another setting paused: the raise is still saved", blk(stp, ctl=dict(okctl, frozen={"knob:smart_floor"})) is False)
ok("13h unreadable controls fail closed", blk(stp, bad=True) is True)
ok("13i a league brake that tripped mid-run: not saved",
   blk(stp, d={"brake": {"nba": {"at": now, "until": now + 86400, "why": "x"}}, "settings": {}}) is True)
ok("13j a shadow 'would step' note is never blocked (changes nothing live)", blk(wld, caut=True) is False)
ok("13k a garbled control record fails closed", blk(stp, ctl=None) is True)
