# CHECK: group=engine
# (#189) Evidence pacing: a setting steps again only after enough NEW settled bets AND the gate passes on them (no calendar wait).
# Kalshi is fake.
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
for _r in ("stake", "capuse"):   # step 7 has its own test (t_autopilot_stake)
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

def plan_note(key="bar"):
    return E._fal_plan(E.fa_state(), NOW)["status"][key]["note"]


def stepped_state(ago=3600):
    reset(); seed_loose(); start_at(1.0, ago=ago)
    E._fa_update(lambda s: s["lessons"].update(steps={"bar": round(NOW - ago)}))


# 1. no step without a fresh sample, and the card says how many bets it is waiting for
stepped_state()
tick(NOW)
ok("pace: no new settled bet since the last step -> no step", vals() == {"bar:nba": 1.0})
ok("pace: the card says it is waiting for settled bets, never a date", plan_note().startswith("waiting for 20 more settled bets") and "until" not in plan_note())
for i in range(5):
    row(7000 + i, "nba", NOW + 60 * i, True, win=True)
ok("pace: 5 new bets -> still waiting, now for 15 more", plan_note().startswith("waiting for 15 more settled bets"))
tick(NOW + 3600)
ok("pace: 5 new bets are not enough to step", vals() == {"bar:nba": 1.0})
ok("pace: the fresh-count helper counts only bets after the step",
   E._ap_fresh_n("sbev", [{"k": 5, "d": 1.0}, {"k": 20, "d": 1.0}, {"k": 30, "d": None}, {"k": 30, "d": float("nan")}], 10) == 1)

# 2. enough fresh bets (and the gate passes) -> a step; the bets that justified it are never reused
stepped_state()
for i in range(30):
    row(7000 + i, "nba", NOW + 60 * i, True, win=True)
E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())
tick(NOW + 3600)
ok("pace: 30 fresh winning bets -> the bar loosens one step", vals() == {"bar:nba": 0.5})
ok("pace: the step is stamped for the 24h valve", len(lessons().get("stepslog") or []) >= 1)
tick(NOW + 7200); tick(NOW + 3 * DAY)
ok("pace: the same bets cannot justify a second step, however long we wait", vals() == {"bar:nba": 0.5})
ok("pace: right after a step the setting is watched and waits for settled bets, not a date", "waiting for" in plan_note() and "until" not in plan_note())


# 3. the gate is still required: plenty of fresh bets that disagree give no loosening
stepped_state()
for i in range(40):
    row(7000 + i, "nba", NOW + 60 * i, True, win=False)
E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())
tick(NOW + 3600)
ok("gate: 40 fresh bets that lose do not loosen anything (a fresh sample alone is not enough)", vals().get("bar:nba") != 0.5)


# 4. things that still block a loosening however many fresh bets there are
def fresh_loose(**extra):
    reset(); seed_loose(); start_at(1.0, ago=3600, **extra)
    E._fa_update(lambda s: s["lessons"].update(steps={"bar": round(NOW - 3600)}))
    for i in range(30):
        row(7000 + i, "nba", NOW + 60 * i, True, win=True)
    E.store_x("update league_shadow_q set pct=0.957 where pct=0.951", ())


fresh_loose()
tick(NOW + 3600)
ok("control: the same set-up with nothing blocking does loosen", vals() == {"bar:nba": 0.5})
fresh_loose(); E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "t"})); tick(NOW + 3600)
ok("block: the brake stops a loosening", vals() == {"bar:nba": 1.0})
fresh_loose(); E.ap_freeze("bar:nba", True); tick(NOW + 3600)
ok("block: Freeze stops a loosening", vals() == {"bar:nba": 1.0})
fresh_loose(holds={"bar:nba": round(NOW + 5 * DAY)}); tick(NOW + 3600)
ok("block: a hold after Undo stops a loosening", vals() == {"bar:nba": 1.0})
fresh_loose(); E._fa_update(lambda s: s["lessons"].update(stepslog="garbage")); tick(NOW + 3600)
ok("block: an unreadable step log fails closed (no loosening)", vals().get("bar:nba") != 0.5)
fresh_loose(); E._fa_update(lambda s: s["lessons"].update(steps={"bar": "yesterday"})); tick(NOW + 3600)
ok("block: an unreadable step time fails closed (no loosening)", vals().get("bar:nba") != 0.5)
fresh_loose()
with open(E._fa_path(), "w") as f:
    f.write("{not json")
try:
    tick(NOW + 3600); raised = False
except Exception:
    raised = True
ok("block: an unreadable saved file never raises and never loosens", not raised and vals().get("bar:nba") != 0.5)

# 5. the 24h valve (AP_DAY_MAX): holds a loosening, never a tightening, old stamps do not count
ok("valve: AP_DAY_MAX is a generous configurable constant", E.AP_DAY_MAX == 6 and E.AP_DAY_SECS == DAY)
fresh_loose(); E._fa_update(lambda s: s["lessons"].update(stepslog=[round(NOW + 3000)] * E.AP_DAY_MAX)); tick(NOW + 3600)
ok("valve: 6 steps already in 24h -> a loosening waits", vals() == {"bar:nba": 1.0})
fresh_loose(); E._fa_update(lambda s: s["lessons"].update(stepslog=[round(NOW + 3000)] * (E.AP_DAY_MAX - 2))); tick(NOW + 3600)
ok("valve: 5 steps in 24h (this setting's own last step is one of them) -> one more loosening is allowed", vals() == {"bar:nba": 0.5})
fresh_loose(); E._fa_update(lambda s: s["lessons"].update(stepslog=[round(NOW - 2 * DAY)] * 20)); tick(NOW + 3600)
ok("valve: steps older than 24h do not count", vals() == {"bar:nba": 0.5})
L = {"stepslog": [round(NOW - 100)] * E.AP_DAY_MAX, "steps": {}}
ok("valve: a tightening is never held back by it", E._ap_day_full({"dir": "tighter"}, L, NOW) is False)
ok("valve: a loosening is", E._ap_day_full({"dir": "looser"}, L, NOW) is True)
ok("valve: planned steps in the same plan count",
   E._ap_day_full({"dir": "looser"}, {"stepslog": [round(NOW - 100)] * (E.AP_DAY_MAX - 2), "steps": {}}, NOW, planned=2) is True)
ok("valve: an unreadable log reads as full for a loosening", E._ap_day_full({"dir": "looser"}, {"stepslog": "x"}, NOW) is True)
reset(); seed()
E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": 0.0}, "stepslog": [round(NOW - 60)] * E.AP_DAY_MAX}))
tick(NOW)
ok("tighten: a losing band still tightens with the 24h valve full", vals().get("bar:nba") == 0.5)
reset(); seed()
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "t"}, lessons={"vals": {"bar:nba": 0.0}}))
tick(NOW)
ok("tighten: and with the brake on", vals().get("bar:nba") == 0.5)

# 6. the write re-checks the valve (the look and the write agree)
fresh_loose()
pl = E._fal_plan(E.fa_state(), NOW + 3600)
ok("apply: the plan holds the loosening", any(a["rec"] == "bar" and a["dir"] == "looser" for a in pl["actions"]))
E._fa_update(lambda s: s["lessons"].update(stepslog=[round(NOW + 3000)] * E.AP_DAY_MAX))
E._fa_update(lambda s: E._fal_apply(s, pl, NOW + 3600))
ok("apply: filled up between the look and the write -> refused at the write", vals() == {"bar:nba": 1.0})

# 7. Undo still works: puts the value back, resets the clock, holds the setting
fresh_loose(); tick(NOW + 3600)
ok("undo: set-up stepped", vals() == {"bar:nba": 0.5})
res = E.ap_undo(NOW + 3700)
ok("undo: puts the setting back", res[0] and vals() == {"bar:nba": 1.0})
ok("undo: holds the setting", (lessons().get("holds") or {}).get("bar:nba", 0) > NOW + 3700)
tick(NOW + 7200)
ok("undo: and it stays put while held", vals() == {"bar:nba": 1.0})

# 8. the thresholds are tied to constants, the old calendar names are gone
ok("table: skip-only settings and ride wait for the gate floor (20)",
   all(E.ap_pace_n(r) == E.KNOB_EVIDENCE["new"] == 20 for r in ("bar", "sbev", "skipfilter", "sbwin", "timing", "ride")))
ok("table: spending settings wait for max(20, their own minimum sample)",
   all(E.ap_pace_n(r) == max(20, E._fal_min_n(r)) for r in ("game", "open", "share", "stake", "capuse")))
ok("table: no setting needs fewer than the floor", all(E.ap_pace_n(r) >= 20 for r in E.FAL_RECS))
ok("calendar: the weekly knobs are gone", not any(hasattr(E, n) for n in ("AP_WEEK_MAX", "_ap_watch_secs", "AP_DAILY", "FAL_FAST")))
ok("policy: the #265 lock is untouched", callable(E._lg265_loosen_ok))
