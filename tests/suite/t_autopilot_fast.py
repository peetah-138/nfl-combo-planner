# CHECK: group=engine
# (fast) Autopilot tighten fast / loosen slow (#145): a league with too little data for its own buy-bar step may borrow the other leagues'
# evidence, tighten-only, through the same gate, log, Undo, freeze and brake hook. Kalshi is fake.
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


def reset():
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
    E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False))


def tick(at):
    E.FAL_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def vals():
    return (E.fa_state().get("lessons") or {}).get("vals") or {}


def row(i, lg, t, band, win=False, pct=0.951):
    E.store_x("insert into league_shadow_q values(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (i, t, lg, lg, 2, pct if band else 0.99, 5.0, 5.5, 95.0, 95.0, 1, 1,
               "won" if (win or not band) else "lost", (4.0 if win else -4.0) if band else 0.5))


def seed(win, t0, n=80, base=1000, pct=0.951):
    for i in range(n):
        row(base + i, "nba", t0 + i * 600, i % 2 == 0, win, pct)


# ---- tightening: the next step comes as soon as enough NEW settled bets have come in (#189: evidence pacing, no calendar)
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
ok("first tightening step", vals() == {"bar:nba": 0.5})
E._fa_update(lambda s: s["lessons"]["last"]["bar"].update(judged=True))
seed(False, NOW + 3600, n=10, base=2000, pct=0.956)
tick(NOW + 12 * 3600)
ok("not again on only 10 new settled bets, however clear", vals() == {"bar:nba": 0.5})
seed(False, NOW + 3600 + 6000, n=50, base=3000, pct=0.956)
tick(NOW + 14 * 3600)
ok("a clear tightening steps again within hours once 20+ new settled bets are in (inside the old week)", vals() == {"bar:nba": 1.0})
ok("the step is logged and undoable", E.ap_undo(NOW + 15 * 3600)[0] and vals() == {"bar:nba": 0.5})

# ---- no fast step without the evidence
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
E._fa_update(lambda s: s["lessons"]["last"]["bar"].update(judged=True))
seed(True, NOW + 3600, n=60, base=2000, pct=0.956)
tick(NOW + 2 * DAY)
ok("no fast tightening when the newest data disagrees", vals() == {"bar:nba": 0.5})

# ---- an unjudged previous step is never stacked on
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
seed(False, NOW + 3600, n=60, base=2000, pct=0.956)
tick(NOW + 2 * DAY)
ok("an unjudged earlier step is not stacked on inside the week", vals() == {"bar:nba": 0.5})

# ---- loosening is paced by evidence too: a bar that stepped with no new settled bets since does not loosen, even with clear evidence
reset(); seed(True, NOW - 4 * DAY, pct=0.956)
E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": 1.0}, "src": {"bar:nba": "own"}, "steps": {"bar": round(NOW - 2 * DAY)},
                                         "since": {"bar:nba": round(NOW - 2 * DAY)}, "last": {"bar": {"key": "bar:nba", "from": 0.5, "to": 1.0, "at": round(NOW - 2 * DAY), "judged": True}}}))
tick(NOW)
ok("loosening waits while no new settled bets have come in since the step", vals() == {"bar:nba": 1.0})
note = (E._fal_plan(E.fa_state(), NOW)["status"].get("bar") or {}).get("note", "")
ok("and says so in bets, not a date", note.startswith("waiting for ") and "more settled bet" in note)
seed(True, NOW - DAY, n=60, base=5000, pct=0.956)
tick(NOW + 600)
ok("loosening comes once enough new bets back it", vals() == {"bar:nba": 0.5})

# ---- a step that passed only on the closing-line early path is paced the same way
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
E._fa_update(lambda s: s["lessons"]["last"]["bar"].update(judged=True))
seed(False, NOW + 3600, n=10, base=2000, pct=0.956)
_gate = E.ap_gate
E.ap_gate = lambda *a, **k: (lambda r: (r[0], dict(r[1], via="clv"), r[2]))(_gate(*a, **k))
tick(NOW + 2 * DAY)
ok("a closing-line-only pass still waits for 20 new settled bets", vals() == {"bar:nba": 0.5})
E.ap_gate = _gate
