# CHECK: group=engine
# Thin-league borrowing with shrinkage weights: a league with too little data of its own may borrow the other leagues'
# evidence for a TIGHTENING step (a bar, a Smart Buy bar), through the same gate, log, Undo, freeze and brake hook.
# Loosening never borrows (except the old timed ease-back of a borrowed combo bar). Kalshi is fake.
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
E.kalshi_send = lambda *a, **k: {}
E.book_depth = lambda t, max_age=60: {"ask": 0.50, "bid": 0.49}
E.buy_single = lambda t, n, px: (n, None)
E.can_trade = lambda: True
E._held_all = lambda: []
E.panel_record = lambda: {"paper": {"ready": True, "bets": 60, "pl": 40.0, "days": 20, "days_up": 14, "clv": 0.01}, "real": {}}
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
for _r in ("stake", "capuse", "excl", "pbudget"):   # (#190) excl / pbudget have their own test (t_auto_size_mix)
   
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
    E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False))


def tick(at):
    E.FAL_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return lessons().get("vals") or {}


def sb(i, lg, t, ev, out):
    E.store_x("insert into sb_paper values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"b{i}", t, "d", lg, "s", "single", "live", "g", "stake", 0.5, 0.5, ev, 1.0, 5.0, 1.0, out, None, t, "g"))


def seed_sb(rich_good=False, rich_n=90, thin_n=8):
    """nba (rich): half the bets expect -0.5 (under every bar) and lose, half expect +0.5 and win. nhl (thin): a few."""
    for i in range(rich_n):
        bad = i % 2 == 0
        sb(i, "nba", NOW - 4 * DAY + i * 3600, -0.5 if bad else 0.5, (1.0 if rich_good else -2.0) if bad else 1.0)
    for i in range(thin_n):
        sb(5000 + i, "nhl", NOW - 3 * DAY + i * 3600, -0.5 if i % 2 == 0 else 0.5, -2.0 if i % 2 == 0 else 1.0)


# ---- the weights themselves
own = [{"k": i, "d": 2.0, "s": 5.0} for i in range(30)]
oth = [{"k": 100 + i, "d": -1.0, "s": 5.0} for i in range(10)]
m = E._fal_shrunk(own, oth)
ok("no own bets: the group's evidence exactly", E._fal_shrunk([], oth) == oth)
ok("own weight is n/(n+k): 30 own bets at k=30 count half", abs(m[0]["d"] - 1.0) < 1e-9 and abs(m[-1]["d"] + 0.5) < 1e-9)
ok("a thin league's few bets count for little", E._fal_shrunk(own[:3], oth)[0]["d"] < 0.2)

# ---- a thin Smart Buy league borrows for a tightening
reset(); seed_sb()
E.ap_freeze("sbev:nba", True)
tick(NOW)
ok("a thin Smart Buy league borrows the group's evidence and tightens one level", vals().get("sbev:nhl") == 1)
ok("it tightens only (never above the borrowed cap)", all(v <= E.FAL["borrow_lvl"] for k, v in vals().items() if k.startswith("sbev")))
ok("the step is logged and undoable", E.ap_undo(NOW + 3600)[0] and vals().get("sbev:nhl", 0) == 0)

# ---- the group's evidence says the bar would cost money: no borrowed step
reset(); seed_sb(rich_good=True)
E.ap_freeze("sbev:nba", True)
tick(NOW)
ok("no borrow when the group's evidence says the bar would cost money", "sbev:nhl" not in vals())

# ---- a thin group: no borrow
reset(); seed_sb(rich_n=10)
E.ap_freeze("sbev:nba", True)
tick(NOW)
ok("no borrow when the whole group is thin", "sbev:nhl" not in vals())

# ---- loosening never borrows: a thin league already above the start does not loosen on group evidence
reset(); seed_sb(rich_good=True)
E._fa_update(lambda s: s.update(lessons={"vals": {"sbev:nhl": 2}, "frozen": {"sbev:nba": True}}))
tick(NOW)
ok("a thin Smart Buy league is never loosened on borrowed evidence", vals().get("sbev:nhl") == 2)

# ---- unreadable data fails closed
reset(); seed_sb()
E.ap_freeze("sbev:nba", True)
E.AP_REG["sbev"]["load"] = lambda rec, now: (_ for _ in ()).throw(RuntimeError("disk"))
tick(NOW)
ok("unreadable data fails closed", "sbev:nhl" not in vals())
E.AP_REG["sbev"]["load"] = lambda rec, now: E._fal_load(rec, now)

# ---- frozen thin league takes no step
reset(); seed_sb()
E.ap_freeze("sbev:nhl", True); E.ap_freeze("sbev:nba", True)
tick(NOW)
ok("a frozen thin league takes no borrowed step", "sbev:nhl" not in vals())
