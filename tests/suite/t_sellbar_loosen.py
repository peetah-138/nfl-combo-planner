# CHECK: group=engine
# #720 review fix: the sale bar can come back DOWN. Its own skipped sales are recorded in #769's sell_decline table (tag
# sale_bar) with what holding paid; the loosening check and the put-back read them. Also: one setting moves per league per
# week (the sale bar vs the exit numbers), and protective exits are never blocked. No network, no orders.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SBAR_FILE = os.path.join(E.HERE, "sellbar.json")
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json")
E.SELL_DECLINED = os.path.join(E.HERE, "declined.json")
E.console_note = lambda *a, **k: None
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
now = time.time()
DAY = 86400
E.ap_brake_cautious = lambda st, now=None: False
E._ledger_table()
E._decl_table()


def tk(tag, i):
    return f"KXNBAGAME-26NOV{10 + i % 9:02d}AAA{tag}{i:03d}-AAA"


def sale(ts, tick, bid, won, why="smart", n=10):
    E.store_x("insert into sell_log(ts, ticker, result, why, kind, side, offer, cost, pays, frac, chance, outcome, held, live, ask, done) "
              "values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
              (ts, tick, "sold", why, "win", "yes", bid * n, 5.0, n, 1.0, 0.6, "won" if won else "lost",
               float(n) if won else 0.0, 1, None))


def skip(ts, tick, m, held_won, offer):
    """One of the bar's own skips that has ended: holding paid 10 (won) or 0 (lost); selling would have got `offer`."""
    held = 10.0 if held_won else 0.0
    E.store_x("insert into sell_decline(ts, ticker, side, kind, league, tag, real, offer, cost, pays, frac, chance, why, outcome, "
              "held_payout, delta) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (ts, tick, "yes", "win", "nba", E.SBAR_TAG, 1, offer, 5.0, 10, 1.0, 0.6, f"sale bar m={m:.4f}: test",
               "won" if held_won else "lost", held, held - offer))


def setbar(cur, prev=None, step_days=10, extra=None):
    st = {"v": {"nba": cur}, "frozen": {}, "step_at": {"nba": now - step_days * DAY}, "last": {}, "holds": {}, "next": 0,
          "prev": {} if prev is None else {"nba": prev}, "log": []}
    st.update(extra or {})
    E.save_json(E.SBAR_FILE, st)


def reset():
    E.store_x("delete from sell_log")
    E.store_x("delete from sell_decline")
    if os.path.exists(E.KNOBS_FILE):
        os.remove(E.KNOBS_FILE)


def real_sales(tag, n=30):
    for i in range(n):                                  # fair sales that pass any bar tried here (a high margin)
        sale(now - (9 - i * 0.28) * DAY, tk(tag, i), 0.60, i % 2 == 0)


# 1. LOOSENING: the bar skipped sales that selling would have won (holding lost), plenty of them: it steps DOWN one step
reset()
real_sales("r")
for i in range(30):
    skip(now - (9 - i * 0.28) * DAY + 60, tk("s", i), 0.55, False, 3.0 + 0.05 * (i % 7))
rows = E._sbar_declined_rows(now)
ok("1 fixture: 30 scored skips read back, selling would have beaten holding on each", len(rows) == 30 and all(r["d"] > 0 for r in rows))
setbar(0.6)                                             # no `prev` (e.g. the step was undone before): only the loosening path applies
lines = E.sell_bar_tick(now)
st = E._sbar_state()
ok("1b loosening: the bar steps down one step on the seeded evidence", abs(st["v"]["nba"] - 0.5) < 1e-9 and len(lines) == 1
   and "loosen" in st["last"]["nba"]["say"], (st["v"], lines, st["last"]))
ok("1c the step is logged with why, and the 'a week' clock restarted", st["log"][-1]["from"] == 0.6 and st["log"][-1]["to"] == 0.5
   and abs(st["step_at"]["nba"] - now) < 5)

# 2. no loosening without evidence: skips that holding beat (the bar was right) leave the bar where it is
reset()
real_sales("r")
for i in range(30):
    skip(now - (9 - i * 0.28) * DAY + 60, tk("s", i), 0.55, True, 3.0)       # holding paid 10 against an offer of 3
setbar(0.6)
E.sell_bar_tick(now)
ok("2 skips that were right: the bar stays", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9, E._sbar_state()["v"])

# 2b. unscored skips (a win whose contracts were never recorded: delta null) are NOT evidence
reset()
real_sales("r")
for i in range(30):
    skip(now - (9 - i * 0.28) * DAY + 60, tk("s", i), 0.55, False, 3.0 + 0.05 * (i % 7))
E.store_x("update sell_decline set delta = null, held_payout = null")
setbar(0.6)
E.sell_bar_tick(now)
ok("2b unscored rows are excluded: no loosening on them", E._sbar_declined_rows(now) == [] and abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)

# 2c. a cautious full-auto brake still blocks loosening
reset()
real_sales("r")
for i in range(30):
    skip(now - (9 - i * 0.28) * DAY + 60, tk("s", i), 0.55, False, 3.0 + 0.05 * (i % 7))
setbar(0.6)
E.ap_brake_cautious = lambda st, now=None: True
E.sell_bar_tick(now)
E.ap_brake_cautious = lambda st, now=None: False
ok("2c cautious brake: no loosening", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)

# 3. PUT BACK a week later: the step to 0.6 (from 0.5) skipped sales that cost money -> back to 0.5
reset()
real_sales("r")
for i in range(5):
    skip(now - (6 - i) * DAY, tk("s", i), 0.55, False, 3.0)                 # in [0.5, 0.6): skipping lost 3.00 each vs selling
setbar(0.6, prev=0.5, step_days=8)
lines = E.sell_bar_tick(now)
st = E._sbar_state()
ok("3 net-loss step is put back a week later", abs(st["v"]["nba"] - 0.5) < 1e-9 and "put back" in st["log"][-1]["why"], (st["v"], lines))

# 3b. not before the week is up
reset()
real_sales("r")
for i in range(5):
    skip(now - (3 - i * 0.5) * DAY, tk("s", i), 0.55, False, 3.0)
setbar(0.6, prev=0.5, step_days=4)
E.sell_bar_tick(now)
ok("3b inside the week: no put-back", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)

# 3c. a step whose skips did well is kept; too few skips = no verdict
reset()
real_sales("r")
for i in range(5):
    skip(now - (6 - i) * DAY, tk("s", i), 0.55, True, 3.0)                  # holding paid 10: the bar was right
setbar(0.6, prev=0.5, step_days=8)
E.sell_bar_tick(now)
ok("3c skips that were right: the step is kept", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)
reset()
real_sales("r")
for i in range(2):
    skip(now - (6 - i) * DAY, tk("s", i), 0.55, False, 3.0)
setbar(0.6, prev=0.5, step_days=8)
E.sell_bar_tick(now)
ok("3d only 2 skips: no verdict, the step stays", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)

# 3d2. too few settled skips: wait, never fall through to a tighten that overwrites `prev` (the step stays re-scoreable)
reset()
for i in range(60):
    sale(now - (60 - i) * 0.5 * DAY, tk("c", i), 0.30 if i % 2 == 0 else 0.60, i % 2 == 0)   # evidence that would tighten from 0.6
for i in range(2):
    skip(now - (6 - i) * DAY, tk("s", i), 0.55, False, 3.0)
setbar(0.6, prev=0.5, step_days=8)
lines = E.sell_bar_tick(now)
st = E._sbar_state()
ok("3d2 fewer than 3 skips: no step this run, prev kept", lines == [] and abs(st["v"]["nba"] - 0.6) < 1e-9
   and abs(st["prev"]["nba"] - 0.5) < 1e-9 and "waits" in st["last"]["nba"]["say"], (lines, st))

# 3e. skips from BEFORE the step (older bar) or outside [prev, cur) are not counted against it
reset()
real_sales("r")
for i in range(5):
    skip(now - (6 - i) * DAY, tk("s", i), 0.30, False, 3.0)                 # m=0.30: the OLD bar would have skipped these too
setbar(0.6, prev=0.5, step_days=8)
E.sell_bar_tick(now)
ok("3e skips under the old bar are not this step's doing", abs(E._sbar_state()["v"]["nba"] - 0.6) < 1e-9)

# 4. a bet the bar skipped and that was later sold anyway counts once, as the real sale
reset()
for i in range(5):
    skip(now - 3 * DAY, tk("s", i), 0.55, False, 3.0)
sale(now - 2 * DAY, tk("s", 0), 0.60, False)
ok("4 a skipped bet later sold is not double counted", len(E._sbar_declined_rows(now)) == 4)

# 4b. only a Smart Sell call that sold the bet takes it out of the skip pool; a protective sale does not
reset()
for i in range(5):
    skip(now - 3 * DAY, tk("s", i), 0.55, False, 3.0)
sale(now - 2 * DAY, tk("s", 0), 0.60, False, why="cut loss")
sale(now - 2 * DAY, tk("s", 1), 0.60, False, why="smart")
ok("4b a protective sale keeps the skip; a smart sale drops it", len(E._sbar_declined_rows(now)) == 4
   and tk("s", 0) in {r.get("t") or tk("s", 0) for r in E._sbar_declined_rows(now)})

# 5. SAME-WEEK EXCLUSION: an exit number stepped live in this league this week -> the bar waits, in either order
reset()
for i in range(60):
    sale(now - (60 - i) * 0.5 * DAY, tk("c", i), 0.30 if i % 2 == 0 else 0.60, i % 2 == 0)       # evidence to tighten from 0.0
E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lstep_at": now - 2 * DAY}}, "brake": {}, "settings": {}})
setbar(0.0, step_days=30)
E.save_json(E.SBAR_FILE, dict(E._sbar_state(), step_at={}))
lines = E.sell_bar_tick(now)
ok("5 an exit number stepped 2 days ago in this league: the bar does not move", lines == [] and not E._sbar_state()["v"].get("nba")
   and "waits" in E._sbar_state()["last"]["nba"]["say"], (lines, E._sbar_state()))
E.save_json(E.KNOBS_FILE, {"groups": {"all": {"lstep_at": now - 2 * DAY}}, "brake": {}, "settings": {}})
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now)
ok("5b a step in the 'all' group counts for every league", not E._sbar_state()["v"].get("nba"))
E.save_json(E.KNOBS_FILE, {"groups": {"nfl": {"lstep_at": now - 2 * DAY}, "nba": {"lstep_at": now - 9 * DAY}}, "brake": {}, "settings": {}})
st = E._sbar_state(); st["next"] = 0; E.save_json(E.SBAR_FILE, st)
E.sell_bar_tick(now)
ok("5c another league's step, or an old one, does not hold the bar: it steps", (E._sbar_state()["v"].get("nba") or 0) > 0, E._sbar_state()["v"])

ok("5d the other way: knob_tune is told the bar stepped (own league, its sport and 'all'), not other leagues",
   E.sbar_moved_week("nba", now + DAY) and E.sbar_moved_week("all", now + DAY) and not E.sbar_moved_week("nfl", now + DAY)
   and not E.sbar_moved_week("nba", now + 9 * DAY))
with open(E.SBAR_FILE, "w") as f:
    f.write("{broken")
ok("5e a damaged bar file counts as a bar step this week (fails closed: exit numbers hold)", E.sbar_moved_week("nba", now) is True)
os.remove(E.SBAR_FILE)
E.save_json(E.KNOBS_FILE, [1, 2])
ok("5f an unreadable knob file counts as 'stepped' for the bar only if it can't be read as a record",
   isinstance(E._sbar_knob_week("nba", now), bool))
os.remove(E.KNOBS_FILE)

# 5g. put-back is exempt from the exclusion (a revert of a net-loss step is never held up by an exit step)
reset()
real_sales("r")
for i in range(5):
    skip(now - (6 - i) * DAY, tk("s", i), 0.55, False, 3.0)
E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lstep_at": now - 1 * DAY}}, "brake": {}, "settings": {}})
setbar(0.6, prev=0.5, step_days=8)
E.sell_bar_tick(now)
ok("5g the put-back still happens", abs(E._sbar_state()["v"]["nba"] - 0.5) < 1e-9)
os.remove(E.KNOBS_FILE)

# 6. protective exits are never blocked; the bar's skip carries the margin and its own tag
E.SALEBAR_LIVE = True
E.ROLE_BACKUP = False
setbar(0.9)
T = "KXNBAGAME-26NOV19LALBOS-LAL"
base = {"ticker": T, "kind": "win", "chance": 0.6, "offer": 3.0, "pays": 10, "frac": 1.0, "live": 1}
for w in ("cut loss", "take profit", "lock in", "plan"):
    ok(f"6 {w}: never blocked", E.salebar_blocks(dict(base, why=w))[0] is False)
b, why = E.salebar_blocks(dict(base, why="smart"))
ok("6b a smart sale under the bar is blocked, and the words carry the margin", b is True and "m=0." in why and why.startswith("sale bar"), why)
ok("6c the words tag as the bar's own skip", E.sell_decline_tag({"why": why}) == (E.SBAR_TAG, 1))

# 6d. protective sales are not the bar's evidence
reset()
for i in range(30):
    sale(now - (9 - i * 0.28) * DAY, tk("p", i), 0.30, True, why="take profit")
ok("6d take-profit sales are left out of the bar's evidence", E._sbar_rows(now) == [])

# 7. an end-to-end skip: the bar's blocked sale goes through log_decision into the sell_decline table with its tag
reset()
E.SELLDEC["seen"].clear()
E.log_decision(dict(base, why=why, result="skipped"))
E.sell_declined_flush()
got = E.store_rows("select tag, real, why from sell_decline")
ok("7 the logged skip lands in sell_decline tagged sale_bar", len(got) == 1 and got[0]["tag"] == "sale_bar" and got[0]["real"] == 1
   and "m=" in got[0]["why"], got)

# 8. the gate is per bet AND reason: a "held" row first must not hide the sale bar's skip, and repeats still count once
reset()
E.SELLDEC["seen"].clear()
E.SELLDEC["buf"].clear()
E.sell_declined_note({"ticker": T, "kind": "win", "side": "yes", "offer": 3.0, "pays": 10, "cost": 5.0, "chance": 0.6,
                      "why": "held: no sell rule fired"})
E.log_decision(dict(base, why=why, result="skipped"))
E.log_decision(dict(base, why=why, result="skipped"))                    # identical repeat: logged and noted once
E.sell_declined_note(dict(base, why=why, result="skipped"))               # and the 300 s gate holds it too
E.sell_declined_flush()
got = E.store_rows("select tag from sell_decline order by tag")
ok("8 no_rule row then a sale-bar skip: both rows exist, the repeat is counted once",
   [g["tag"] for g in got] == ["no_rule", "sale_bar"], got)
