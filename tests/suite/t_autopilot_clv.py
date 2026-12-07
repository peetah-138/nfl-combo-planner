# CHECK: group=engine
# Autopilot closing-line value (CLV): shown as evidence, and an early signal for TIGHTENING only. Kalshi is fake.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.injury_note = lambda code, *teams, hours=48: ([], False)
import datetime as _dt; _u = _dt.datetime.now(_dt.timezone.utc); E.PACIFIC = _dt.timezone(_dt.timedelta(hours=round(12 - _u.hour - _u.minute / 60)))
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SIZING_FILE = os.path.join(E.HERE, "s.json"); E.CUTOFF_FILE = os.path.join(E.HERE, "c.json")
E.REBUILD_FLAG = os.path.join(E.HERE, "panel_rebuild.flag"); E.REBUILD_STATE = os.path.join(E.HERE, "combo_rebuild.json")
E.BUY_FLAG = os.path.join(E.HERE, "panel_buy.flag")
E.fetch_account = lambda **k: ([], 300.0, None)
E.account_events = lambda *a, **k: set()
SENT = []
E.kalshi_send = lambda *a, **k: (SENT.append((a, k)) or {})
E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
BOUGHT = []
E.buy_single = lambda t, n, px: (BOUGHT.append((t, n, px)) or (n, None))
E.can_trade = lambda: True
E._held_all = lambda: []
E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
for _r in ("stake", "capuse", "excl", "pbudget"):   # (#190) excl / pbudget have their own test (t_auto_size_mix)
      # step 7 has its own test (t_autopilot_stake)
    E.AP_REG.pop(_r, None)
DAY = 86400


def reset(on=True, lessons=True):
    for t in ("league_shadow_q", "sb_paper", "expo_pos"):
        E.store_x(f"drop table if exists {t}", ())
    E.EXPO_STATE["db"] = None
    E._league_shadow_q_table(); E._sb_paper_table(); E._expo_tables()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.TRADING_PAUSED = None
    BOUGHT.clear(); SENT.clear()
    if on:
        E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False, **({} if lessons else {"fa_lessons": False})))


def tick(at):
    E.FAL_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return lessons().get("vals") or {}






def row(i, lg, t, band, win=False):
    E.store_x("insert into league_shadow_q values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (i, t, lg, lg, 2, 0.951 if band else 0.99, 5.0, 5.5, 95.0, 95.0, 1, 1,
               "won" if (win or not band) else "lost", (4.0 if win else -4.0) if band else 0.5))


def seed(rich_win=False, rich_n=80, thin_n=6):
    """nba (rich): half in the +0.5 band, losing unless rich_win. nhl (thin): a few rows only."""
    for i in range(rich_n):
        row(1000 + i, "nba", NOW - 4 * DAY + i * 3600, i % 2 == 0, rich_win)
    for i in range(thin_n):
        row(5000 + i, "nhl", NOW - 3 * DAY + i * 3600, i % 2 == 0)


def thin_gain_rows():
    """nba: the bars it would tighten lose only a little per bet (the plain gate's 2%-of-stake bar is not met), the rest win."""
    for i in range(60):
        band = i % 2 == 0
        E.store_x("insert into league_shadow_q values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (1000 + i, NOW - 4 * DAY + i * 3600, "nba", "nba", 2, 0.951 if band else 0.99, 5.0, 5.5, 95.0, 95.0, 1, 1,
                   "lost" if band else "won", (-0.1 * (1 + 0.1 * (i % 3))) if band else 0.5))


def timing(lg, mean, n=40, mode="real", auto=1, live=0):
    E._timing_table()
    for i in range(n):
        E.store_x("insert into timing_log(key, ts, mode, auto, league, live, kick, clv_buy) values(?,?,?,?,?,?,?,?)",
                  (f"k{lg}{i}{mean}{mode}{auto}", NOW - 3 * DAY, mode, auto, lg, live, NOW - 4 * DAY + i * 3600,
                   mean + (0.01 if i % 2 else -0.01)))


def clear_timing():
    E._timing_table()
    E.store_x("delete from timing_log", ())


NEG = [(NOW - 4 * DAY + i * 3600, -0.05 + (0.01 if i % 2 else -0.01)) for i in range(40)]
POS = [(NOW - 4 * DAY + i * 3600, 0.05 + (0.01 if i % 2 else -0.01)) for i in range(40)]

# 1. the CLV test itself
ok("clearly negative closing-line value counts", E.fal_clv_negative(NEG, 0))
ok("positive does not", not E.fal_clv_negative(POS, 0))
ok("too few buys does not", not E.fal_clv_negative(NEG[:10], 0))
ok("a small negative average does not", not E.fal_clv_negative([(k, -0.005 + (0.01 if i % 2 else -0.01)) for i, (k, _) in enumerate(NEG)], 0))
ok("old buys before the last step do not count", not E.fal_clv_negative(NEG, NOW))
ok("newest 30% positive vetoes it", not E.fal_clv_negative(NEG[:28] + [(k, 0.2) for k, _ in NEG[28:]], 0))

# 2. the gate: a tightening may pass early on CLV, nothing else changes
reset(); thin_gain_rows()
rs, passes = E._fal_load("bar", NOW)
r = rs["bar:nba"]
plain = E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0)
ok("plain gate refuses (gain under 2% of stake)", not plain[0] and not plain[1]["checks"]["gain"] and plain[2] > 0)
ok("same call with negative CLV passes, marked", E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=NEG)[0]
   and E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=NEG)[1].get("via") == "clv")
ok("positive CLV changes nothing", not E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=POS)[0])
ok("no CLV changes nothing", E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=None) == plain
   or E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=None)[0] is False)
ok("a LOOSENING never uses CLV", not E.ap_gate("bar", "bar:nba", r, passes, 0.5, 0.0, 0, clv=NEG)[0])
ok("a LOOSENING gives the same answer with or without CLV",
   E.ap_gate("bar", "bar:nba", r, passes, 0.5, 0.0, 0, clv=NEG)[0] == E.ap_gate("bar", "bar:nba", r, passes, 0.5, 0.0, 0)[0])
ok("a no-move never passes on CLV", not E.ap_gate("bar", "bar:nba", r, passes, 0.5, 0.5, 0, clv=NEG)[0])
# a clear loser in the band (plain gate passes) behaves identically with CLV
reset(); seed(rich_win=False)
rs, passes = E._fal_load("bar", NOW); r = rs["bar:nba"]
ok("a plain pass is a plain pass (no clv mark)", E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=NEG)[0]
   and E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=NEG)[1].get("via") is None)
# band evidence that points the wrong way: CLV cannot rescue it
reset(); seed(rich_win=True)
rs, passes = E._fal_load("bar", NOW); r = rs["bar:nba"]
ok("CLV cannot rescue a tightening that would have cost money", not E.ap_gate("bar", "bar:nba", r, passes, 0.0, 0.5, 0, clv=NEG)[0])

# 3. end to end through the tick
def go(**k):
    reset(); thin_gain_rows(); clear_timing()
    E.ap_freeze("bar:nhl", True)
    return k

go(); timing("nba", -0.05); tick(NOW)
ok("negative CLV: the bar steps early", vals() == {"bar:nba": 0.5})
ok("the card says why, in plain words", any("price" in (e.get("text") or "").lower() for e in lessons()["log"]))
ok("the saved summary shows the league", (lessons().get("clv") or {}).get("state") == "ok" and E.fal_view(E.fa_state())["clv"]["leagues"][0]["league"] == "nba")
ok("it is logged once and undoable", E.ap_undo(NOW + 3600)[0] and vals() == {})
go(); timing("nba", 0.05); tick(NOW)
ok("positive CLV: no early step", vals() == {})
go(); tick(NOW)
ok("no timing data: no early step, and no crash", vals() == {} and (lessons().get("clv") or {}).get("state") == "collecting")
go(); timing("nba", -0.05, mode="paper"); timing("nba", -0.05, auto=0); timing("nba", -0.05, live=1); tick(NOW)
ok("paper, hand-made and live-bought rows are not counted", vals() == {})
go(); timing("nhl", -0.05); tick(NOW)
ok("another league's CLV is not this league's", vals() == {})
go(); timing("nba", -0.05)
_old = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("disk"))
tick(NOW)
E.store_rows_strict = _old
ok("unreadable timing data fails closed: no step from CLV", vals() == {})
ok("and the view still answers", isinstance(E.fal_view(E.fa_state()), dict) and E.fal_view(E.fa_state()).get("clv") in (None, {}) or E.fal_view(E.fa_state())["clv"]["state"] == "unreadable")
go(); timing("nba", -0.05, n=3)
E.store_x("update timing_log set clv_buy='abc' where key like 'knba0%'", ())
try:
    E.fal_clv_rows(NOW); bad = False
except Exception:
    bad = True
ok("a bad CLV row raises (so the caller fails closed)", bad)

# 4. loosening paths unchanged: a loosen with strongly negative CLV around behaves exactly as without
def loosen_run(with_clv):
    reset(); seed(rich_win=True)
    clear_timing()
    if with_clv:
        timing("nba", -0.05)
    E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": 1.0}, "src": {}, "frozen": {"bar:nhl": True}}))
    tick(NOW)
    return dict(vals())
ok("loosening is identical with and without negative CLV", loosen_run(False) == loosen_run(True))
