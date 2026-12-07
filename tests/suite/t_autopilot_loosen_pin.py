# CHECK: group=engine
# Loosening pin: every way a setting LOOSENS (weekly cadence, two-a-week cap, brake, freeze, hold, revert after a week,
# borrowed-bar ease-back) must behave exactly as before the CLV / thin-league / tighten-fast change. Kalshi is fake.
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


def setup(**k):
    reset(); seed(**k)
    E.ap_freeze("bar:nba", True)                         # so only the thin league can be the step this week



def seed_loose(pct=0.957, n=80):
    """nba band bets that WIN: at bar +1.0 they are skipped, at +0.5 they are let back in, so loosening 1.0 -> 0.5 pays."""
    for i in range(n):
        row(1000 + i, "nba", NOW - 4 * DAY + i * 3600, i % 2 == 0, True)
    E.store_x("update league_shadow_q set pct=? where pct=0.951", (pct,))


def start_at(v, ago=10 * DAY, **extra):
    E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": v}, "src": {"bar:nba": "own"},
                                             "since": {"bar:nba": round(NOW - ago)}, **extra}))


reset(); seed_loose(); start_at(1.0)
tick(NOW)
ok("loosening: a winning band eases the bar back one step", vals() == {"bar:nba": 0.5})
ok("loosening: the step is logged as a step with its evidence", lessons()["log"][-1]["kind"] == "step" and lessons()["log"][-1]["ev"]["from"] == 1.0)
ok("loosening: it is NOT tagged borrowed", lessons()["src"].get("bar:nba") == "own")
ok("loosening: the saving is checked on the setting's own rows", lessons()["last"]["bar"]["judged"] is False)

reset(); seed_loose(); start_at(1.0)
tick(NOW); tick(NOW + 3 * DAY)
ok("loosening: a second step right after waits for its own new settled bets", vals() == {"bar:nba": 0.5})
ok("loosening: bar 1.0 -> 0.5 is one step only (never skips to 0)", vals().get("bar:nba") == 0.5)

reset(); seed_loose(); start_at(1.0, ago=3600, last={})
E._fa_update(lambda s: s["lessons"].update(steps={"bar": round(NOW - 3600)}))
tick(NOW)
ok("loosening: evidence pacing blocks a loosen when no new settled bet has come in since the last move", vals() == {"bar:nba": 1.0})
for i in range(30):
    row(7000 + i, "nba", NOW + 60 * i, True, win=True)
E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())
tick(NOW + 3600)
ok("loosening: allowed as soon as 20+ new settled bets back it (no calendar wait)", vals() == {"bar:nba": 0.5})

reset(); seed_loose(); start_at(1.0)
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "t"}))
tick(NOW)
ok("loosening: blocked while cautious (brake)", vals() == {"bar:nba": 1.0})
reset(); seed_loose(); start_at(1.0)
E._fa_update(lambda s: s.update(caution={"level": 1}))
tick(NOW)
ok("loosening: blocked while cautious (soft brake)", vals() == {"bar:nba": 1.0})
reset(); seed_loose(); start_at(1.0)
E.ap_freeze("bar:nba", True)
tick(NOW)
ok("loosening: blocked while frozen", vals() == {"bar:nba": 1.0})
reset(); seed_loose(); start_at(1.0, holds={"bar:nba": round(NOW + 5 * DAY)})
tick(NOW)
ok("loosening: blocked while held after an undo", vals() == {"bar:nba": 1.0})

# a pending (unjudged) step blocks a new one until judged, and a loosened step that loses is put back once 3+ new bets show it
reset(); seed_loose(); start_at(1.0)
tick(NOW)
at = lessons()["last"]["bar"]["at"]
for i in range(8):
    row(9000 + i, "nba", at + 3600 * (i + 1), True, win=False)
E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())
tick(NOW + 8 * DAY)
ok("loosening: a loosened step that then loses is reverted after a week", vals() == {"bar:nba": 1.0}
   and any(e["kind"] == "revert" for e in lessons()["log"]))
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "t"}))
reset(); seed_loose(); start_at(1.0)
tick(NOW)
at = lessons()["last"]["bar"]["at"]
for i in range(8):
    row(9100 + i, "nba", at + 3600 * (i + 1), True, win=False)
E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "t"}))
tick(NOW + 8 * DAY)
ok("loosening: reverting a loosened step that lost is a tightening, so the brake does not stop it", vals() == {"bar:nba": 1.0})

# (#189) the global safety valve: at most AP_DAY_MAX steps in a rolling 24 hours stops a loosening
reset(); seed_loose(); start_at(1.0)
E._fa_update(lambda s: s["lessons"].update(stepslog=[round(NOW - 3600)] * E.AP_DAY_MAX))
tick(NOW)
ok("loosening: the 24-hour cap stops another loosening", vals() == {"bar:nba": 1.0})
ok("constants: the cap is 6 in 24 hours, the old calendar knobs are gone, outer bounds unchanged", E.AP_DAY_MAX == 6 and E.AP_DAY_SECS == DAY
   and not hasattr(E, "AP_WEEK_MAX") and not any("loose_wait" in d for d in (E.FAL_OPEN, E.FAL_SHARE, E.FAL_RISK))
   and E.FAL["bar"] == {"lo": 0.0, "hi": 5.0, "step": 0.5} and E.FAL["borrow_max"] == 1.5 and E.FAL["stale"] == 28 * DAY)

# borrowed-bar ease-back and stale path (the one place a borrowed bar loosens) are pinned too
setup()
E._fa_update(lambda s: s["lessons"].update(vals={"bar:nhl": 1.0}, src={"bar:nhl": "borrow"}, since={"bar:nhl": round(NOW - 30 * DAY)}))
tick(NOW)
ok("ease-back: a stale borrowed bar still eases back one step", vals() == {"bar:nhl": 0.5})
ok("ease-back: and is saved as judged", lessons()["last"]["bar"]["judged"] is True)
reset(); seed(rich_win=True)
E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nhl": 1.0}, "src": {"bar:nhl": "own"}, "frozen": {"bar:nba": True}}))
tick(NOW)
ok("ease-back: an earned thin-league bar never loosens on borrowed evidence", vals() == {"bar:nhl": 1.0})
