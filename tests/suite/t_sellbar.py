# CHECK: group=engine
# Smart Sell sale bar (record-only): per league it proposes a minimum sale margin from finished sales, judged in net
# dollars after fees by the autopilot's own gate (70/30, bootstrap above 0, minimum sample). Nothing a sale reads uses it.
# No real orders: no Kalshi call is made here.
import os, time, inspect, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SBAR_FILE = os.path.join(E.HERE, "sellbar.json")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
E.ap_brake_cautious = lambda st, now=None: False
E._ledger_table()
DAY = 86400


def sale(i, ts, tick, bid, held_win, n=10):
    """One automatic single sale: n contracts sold at `bid`, logged chance 0.6; the bet then won (held pays n) or lost."""
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, chance, outcome, held, live, ask, done) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
              (ts, tick, "sold", "smart", "win", "yes", bid * n, 5.0, n, 1.0, 0.6, "won" if held_win else "lost",
               float(n) if held_win else 0.0, 1, None))


def fill(tag, rows):
    E.store_x("delete from sell_log")
    for i in range(rows):
        ts = now - (rows - i) * 0.5 * DAY
        low = i % 2 == 0                       # cheap sales (a low share of what holding was expected to pay) that then WON
        sale(i, ts, f"KXNBAGAME-26NOV{10 + i % 9:02d}AAA{tag}{i:03d}-AAA", 0.30 if low else 0.60, low)


low_m = E.knob_sale_expect({"chance": 0.6, "offer": 3.0, "pays": 10, "frac": 1.0, "kind": "win", "ticker": "KXNBAGAME-26NOV10AAAXXX-AAA", "live": 1})
hi_m = E.knob_sale_expect({"chance": 0.6, "offer": 6.0, "pays": 10, "frac": 1.0, "kind": "win", "ticker": "KXNBAGAME-26NOV10AAAXXX-AAA", "live": 1})
ok("fixture: the cheap sale is under half of what holding was expected to pay, the fair one is above", low_m[0] / low_m[1] < 0.6 < hi_m[0] / hi_m[1], low_m, hi_m)

# 1. too few sales: no step, and it says so
fill("a", 10)
before = set(os.listdir(E.HERE))
lines = E.sell_bar_tick(now)
st = E._sbar_state()
ok("1 under the minimum sample: no step, 'not enough evidence'", lines == [] and not st["v"] and any(
    "not enough" in str(n.get("say")) for n in st["last"].values()), st)

# 2. enough sales where the cheap ones won: one small step, record only
fill("b", 60)
E.store_x("delete from sell_log where 0")
os.remove(E.SBAR_FILE)
lines = E.sell_bar_tick(now)
st = E._sbar_state()
bar = st["v"].get("nba")
ok("2 evidence step: one league moved up, logged as live", bar is not None and 0 < bar <= 1.0 and len(lines) == 1
   and "live" in lines[0] and len(st["log"]) == 1, lines, st["v"])
ok("2b the step is clamped and one small move from the start", E._sbar_clamp(5) == 1.0 and E._sbar_clamp(-3) == 0.0 and
   E._sbar_clamp(float("nan")) is None and E._sbar_clamp(True) is None and bar <= 0.7 + 1e-9, bar)
ok("2c it wrote only its own file", set(os.listdir(E.HERE)) - before <= {"sellbar.json", "sellbar.json.lock"},set(os.listdir(E.HERE)) - before)

# 3. one step a week
E.sell_bar_tick(now + 2 * DAY)
ok("3 a second tick inside the week does not step again", len(E._sbar_state()["log"]) == 1)
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now + 2 * DAY)
ok("3b even with the daily timer open, the league's own week rule holds", len(E._sbar_state()["log"]) == 1)

# 4. undo puts it back and holds 14 days; freeze holds too
v = E.sell_bar_undo("nba", now + 3 * DAY)
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now + 9 * DAY)
st = E._sbar_state()
ok("4 undo: back to the start and held 14 days", v == 0.0 and st["v"]["nba"] == 0.0 and st["holds"]["nba"] > now + 16 * DAY
   and "undone" in st["log"][-1]["why"], st["v"])
E.sell_bar_freeze("nba", True)
st = E._sbar_state(); st["next"] = 0; st["holds"] = {}; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now + 40 * DAY)
ok("4b frozen: no step", E._sbar_state()["v"]["nba"] == 0.0)
E.sell_bar_freeze("nba", False)

# 5. unreadable data: no step, nothing written
def boom(now): raise OSError("unreadable")
real_rows = E._sbar_rows
E._sbar_rows = boom
st = E._sbar_state(); st["next"] = 0; st["holds"] = {}; E.save_json(E.SBAR_FILE, st)
raw = open(E.SBAR_FILE).read()
ok("5 unreadable data: no step, file untouched, never raises", E.sell_bar_tick(now + 40 * DAY) == [] and open(E.SBAR_FILE).read() == raw)
E._sbar_rows = real_rows
E.ROLE_BACKUP = True
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
ok("5b the Pi does nothing", E.sell_bar_tick(now + 40 * DAY) == [])
E.ROLE_BACKUP = False

# 6. never loosens while the full-auto brake is cautious
st = E._sbar_state(); st.update(next=0, holds={}, frozen={}, step_at={}); st["v"]["nba"] = 0.6; st["prev"]["nba"] = 0.0
E.save_json(E.SBAR_FILE, st)
E.ap_brake_cautious = lambda st, now=None: True
E._sbar_gate = lambda rs, a, b, last_at, seed: (b < a or True, {"hold": 1, "hold_n": 5, "t": 3}, 1.0)   # the gate always says yes
E.sell_bar_tick(now + 60 * DAY)
ok("6 cautious brake: the bar is never loosened", E._sbar_state()["v"]["nba"] >= 0.6, E._sbar_state()["v"])

# 6b. a damaged full-auto file counts as cautious: no loosening proposal
st = E._sbar_state(); st.update(next=0, holds={}, frozen={}, step_at={}); st["v"]["nba"] = 0.6; st["prev"]["nba"] = 0.0
E.save_json(E.SBAR_FILE, st)
E.ap_brake_cautious = lambda st, now=None: False
with open(E._fa_path(), "w") as f:
    f.write("{not json")
E.sell_bar_tick(now + 90 * DAY)
ok("6b damaged full-auto file: the bar is never loosened", E._sbar_state()["v"]["nba"] >= 0.6, E._sbar_state()["v"])
os.remove(E._fa_path())

# 6c. a damaged sale-bar file is never overwritten (freeze and undo holds survive)
with open(E.SBAR_FILE, "w") as f:
    f.write("{broken")
E.sell_bar_tick(now + 100 * DAY)
E.sell_bar_freeze("nba", True)
undone = E.sell_bar_undo("nba", now + 100 * DAY)
ok("6c damaged sale-bar file: no step, no write, freeze and undo do nothing", open(E.SBAR_FILE).read() == "{broken" and undone is None)
os.remove(E.SBAR_FILE)

# 6d. (#824b) one retry on the sale-bar read: a read that fails once (caught mid-write) and then works is not damage;
# two failed reads still fail closed
E.save_json(E.SBAR_FILE, {"v": {}})
_real_load, _real_sleep = E.json.load, E.time.sleep
_calls = {"n": 0, "fail": 1}
def _flaky(f):
    _calls["n"] += 1
    if _calls["n"] <= _calls["fail"]:
        raise ValueError("read mid-write")
    return _real_load(f)
E.json.load, E.time.sleep = _flaky, lambda s: None
try:
    first_bad_then_ok = E._sbar_damaged()
    n_one = _calls["n"]
    _calls.update(n=0, fail=2)
    both_bad = E._sbar_damaged()
finally:
    E.json.load, E.time.sleep = _real_load, _real_sleep
ok("6d first read fails, second works: not damaged (read twice)", first_bad_then_ok is False and n_one == 2, first_bad_then_ok, n_one)
ok("6d both reads fail: damaged (fails closed)", both_bad is True)
os.remove(E.SBAR_FILE)

# 7. record-only proof: no sale or buy path mentions it; the buy-side autopilot never learns of it
names = ("sell_bar", "_sbar", "SBAR", "sellbar")
bad = [f for f in ("exit_policy", "autosell_pass", "single_sell_reason", "knob_live_value", "smart_params", "knob_tune",
                   "_fal_plan", "_fal_apply", "fal_tick", "ap_gate", "ap_clamp", "panel_exec", "accept_offer")
       if hasattr(E, f) and any(n in inspect.getsource(getattr(E, f)) for n in names)]
ok("7 no sale, buy or autopilot function mentions the sale bar", not bad, bad)
# FAL_RECS is the lessons-settings tuple only (nothing else reads it); step 8 timing is skip-only and registered separately, so it is excluded here
ok("7b AP_REG is unchanged (the autopilot never loads or steps it)", set(E.AP_REG) - {"timing", "ride", "excl", "pbudget"} == set(E.FAL_RECS) - {"timing", "ride"} and "sellbar" not in E.AP_REG, sorted(E.AP_REG))
view = E.sell_bar_view()
ok("8 the card view says live (on by default)", view.get("record_only") is False and view.get("live") is True and E.SALEBAR_LIVE is True and isinstance(view.get("log"), list))
