# CHECK: group=engine
# Exploration floor: a bar / Smart Buy level that already skips more than EXPLORE['max_skip'] of its league's candidates may not
# TIGHTEN further (the quick edge-decay path included); it may ease one step back toward the start through the shared gate,
# one step a week, never in a brake week. A tighten or fading-edge step that WOULD have qualified is a veto: no step either way
# (the floor never makes a loosen possible that "both ways at once" / "a fading edge outranks a looser lesson" blocked).
# Skip-only, fails closed, per league. Kalshi is fake.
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


SKIP_WIN = [True]


def mk(i, t, passing):
    """A paper quote: `passing` ones pass a 0.5 bar and lose, the rest are skipped by it (and would have won, unless SKIP_WIN is off)."""
    row(i, "nba", t, True, win=(not passing) and SKIP_WIN[0], pct=0.956 if passing else 0.951)


def seed_mix(n_pass, n_skip, base=1000):
    t0 = NOW - 4 * DAY
    n = n_pass + n_skip
    for i in range(n):                                     # interleaved so the newest 30% looks like the rest
        passing = (i * n_pass) // n != ((i + 1) * n_pass) // n
        mk(base + i, t0 + i * 600, passing)


def at_half(week_ago=2, since_days=9):
    """bar:nba already at 0.5, its last step judged and old enough (the daily tighten cadence)."""
    E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": 0.5}, "src": {"bar:nba": "own"}, "steps": {"bar": round(NOW - week_ago * DAY)},
                                             "since": {"bar:nba": round(NOW - since_days * DAY)},
                                             "last": {"bar": {"key": "bar:nba", "from": 0.0, "to": 0.5, "at": round(NOW - week_ago * DAY), "judged": True}}}))


def log_lines():
    return [str(e.get("text") or e.get("msg") or e) for e in ((E.fa_state().get("lessons") or {}).get("log") or [])]


# ---- the constant and the pure check
ok("limit is a documented constant near 85%", 0.8 <= E.EXPLORE["max_skip"] <= 0.9 and set(E.EXPLORE["recs"]) == {"bar", "sbev", "sbwin"})
rows = [{"k": i, "d": 1.0, "s": 5.0, "pct": 95.1, "cut": 95.0} for i in range(40)]
pz = lambda rs, v: [r["pct"] >= r["cut"] + v for r in rs]
ok("a level skipping nearly everything is starved", E.ap_starved("bar", rows, pz, 0.5)[0] is True)
ok("a level that skips nothing is not", E.ap_starved("bar", rows, pz, 0.0)[0] is False)
ok("too few candidates: no floor", E.ap_starved("bar", rows[:5], pz, 0.5)[0] is False)
ok("other records are never floored", E.ap_starved("share", rows, pz, 0.5)[0] is False)
bad = rows[:-1] + [{"k": 99, "d": 1.0, "s": 5.0, "pct": float("nan"), "cut": 95.0}]
try:
    E.ap_starved("bar", bad, pz, 0.5); raised = False
except Exception:
    raised = True
ok("unreadable data raises (no step)", raised)

# ---- control: with enough bets passing, the bar still tightens (the floor is not in the way)
SKIP_WIN[0] = False                                        # skipped ones would not have won: the evidence says tighten
reset(); seed_mix(22, 78); at_half()
tick(NOW)
ok("under the limit: still tightens", vals() == {"bar:nba": 1.0})

# ---- starved: no tightening, whatever the evidence says (same tighten-friendly evidence, but 88% skipped)
reset(); seed_mix(36, 264); at_half()
tick(NOW)
ok("over the limit: does not tighten", vals().get("bar:nba") != 1.0 and vals().get("bar:nba", 0.5) <= 0.5)
ok("the card says why in plain words", any("skips about" in l and "%" in l for l in log_lines()))
ok("no dollar sign in the log line", not any("$" in l for l in log_lines() if "skips about" in l))
note = (E._fal_plan(E.fa_state(), NOW + 600)["status"].get("bar") or {}).get("note") or ""
ok("the status note carries it", "skips about" in note)

SKIP_WIN[0] = True                                         # skipped ones would have won: the evidence says loosen
# ---- starved and the evidence says loosen: one step toward the start, logged, undoable
reset(); seed_mix(12, 88); at_half(week_ago=8)
tick(NOW)
ok("starved: eases one step toward the start", vals() == {})   # back at the start value (a start value is not stored)
ok("it is undoable", E.ap_undo(NOW + 60)[0] and vals() == {"bar:nba": 0.5})

# ---- brake priority: no loosening in a brake week
reset(); seed_mix(12, 88); at_half(week_ago=8)
E.ap_brake_cautious = lambda s, now=None: True
tick(NOW)
ok("brake week: nothing loosens", vals() == {"bar:nba": 0.5})
E.ap_brake_cautious = lambda s, now=None: False

# ---- (#189) evidence pacing: a loosening with no new settled bets since the last step waits
reset(); seed_mix(12, 88); at_half(week_ago=2, since_days=2)
tick(NOW)
ok("no new settled bets since the last step: no loosening", vals() == {"bar:nba": 0.5})

# ---- fail closed: unreadable evidence = no step at all
reset(); seed_mix(12, 88); at_half(week_ago=8)
_real = E.ap_starved
E.ap_starved = lambda *a: (_ for _ in ()).throw(ValueError("unreadable"))
tick(NOW)
ok("unreadable: no step", vals() == {"bar:nba": 0.5})
E.ap_starved = _real

# ---- skip-only: nothing bought, sent or sized
ok("never buys or sends", not BOUGHT and not SENT)

# ---- a frozen setting still takes no step
reset(); seed_mix(12, 88); at_half(week_ago=8)
E._fa_update(lambda s: s["lessons"].setdefault("frozen", {}).update({"bar": True}))
tick(NOW)
ok("frozen: no loosening either", vals() == {"bar:nba": 0.5})


# ---- a starved setting whose edge is fading: the fading edge still outranks a looser lesson (no step either way)
_ed_check, _ed_on = E._edge_decay_check, E._edge_decay_on
E._edge_decay_on = lambda st: True
E._edge_decay_check = lambda *a, **k: (True, {"band": 30, "gain": 1.0, "hold_n": 0, "hold": 0.0, "decay": True}, 1.0)
reset(); seed_mix(12, 88); at_half(week_ago=8)
tick(NOW)
ok("starved + fading edge: no loosening", vals() == {"bar:nba": 0.5})
E._edge_decay_check, E._edge_decay_on = _ed_check, _ed_on

# ---- a starved setting where the gate would pass both ways: both ways at once = no clear lesson, no step
_gate = E.ap_gate
_EV = {"band": 30, "gain": 1.0, "hold_n": 0, "hold": 0.0}
E.ap_gate = lambda rec, key, rs, passes, a, b, last_at, clv=None: (True, dict(_EV), 1.0)
reset(); seed_mix(12, 88); at_half(week_ago=8)
tick(NOW)
ok("starved + both ways would pass: no step", vals() == {"bar:nba": 0.5})

# ---- a starved setting where only the tighten would pass: dropped, and nothing loosens in its place
E.ap_gate = lambda rec, key, rs, passes, a, b, last_at, clv=None: (b > a, dict(_EV), 1.0)
reset(); seed_mix(12, 88); at_half(week_ago=8)
tick(NOW)
ok("starved + tighten only: no tighten and no loosen", vals() == {"bar:nba": 0.5})
E.ap_gate = _gate

# ---- fail closed per league: one league's unreadable row must not stop another league's tighten
SKIP_WIN[0] = False
reset(); seed_mix(12, 88); at_half()
for _i in range(100):
    _p = (_i * 22) // 100 != ((_i + 1) * 22) // 100
    row(9000 + _i, "nhl", NOW - 4 * DAY + _i * 600, True, win=False, pct=0.956 if _p else 0.951)
_real = E.ap_starved
def _bad_nba(rec, rs, passes, cur):
    if cur == 0.5:                                         # the nba setting (already at 0.5) reads as unreadable
        raise ValueError("unreadable")
    return _real(rec, rs, passes, cur)
E.ap_starved = _bad_nba
tick(NOW)
ok("one league unreadable: it takes no step", vals().get("bar:nba") == 0.5)
ok("one league unreadable: the other league still tightens", vals().get("bar:nhl") == 0.5)
E.ap_starved = _real

# ---- (r162 nit 1) the daily explore log line is written only when a tighten was actually dropped (the log keeps 30 lines)
SKIP_WIN[0] = True
reset(); seed_mix(12, 88); at_half(week_ago=8)             # starved, but only a loosen would qualify: nothing was blocked
note = (E._fal_plan(E.fa_state(), NOW)["status"].get("bar") or {}).get("note") or ""
tick(NOW)
ok("starved, no tighten dropped: no explore log line", not any("skips about" in l for l in log_lines()))
ok("starved, no tighten dropped: the card still says it", "skips about" in note)
SKIP_WIN[0] = False
reset(); seed_mix(36, 264); at_half()                      # a tighten that qualified and was dropped
tick(NOW)
ok("a dropped tighten still writes the explore log line", sum("skips about" in l for l in log_lines()) == 1)

# ---- (r162 nit 2) one unreadable row holds the league and the card says so plainly
SKIP_WIN[0] = True
reset(); seed_mix(12, 88); at_half(week_ago=8)
E.ap_starved = lambda *a: (_ for _ in ()).throw(ValueError("unreadable"))
tick(NOW)
note = (E._fal_plan(E.fa_state(), NOW + 600)["status"].get("bar") or {}).get("note") or ""
ok("unreadable row: still no step", vals() == {"bar:nba": 0.5})
ok("unreadable row: the card says so plainly", "unreadable row" in note and "no change to that setting" in note and "no clear lesson" not in note)
E.ap_starved = _real

# ---- (r162 nit 3) a borrowed (thin) setting is judged on the pooled leagues, so the card does not say "its own buys"
_own = E._explore_words({"key": "bar:nba", "share": 0.9})
_bor = E._explore_words({"key": "bar:nba", "share": 0.9, "borrow": True})
ok("own setting keeps 'its own buys'", "its own buys" in _own)
ok("borrowed setting says pooled leagues", "pooled leagues" in _bor and "its own" not in _bor)

# ---- (r162 nit 4) the hub path of _fetch_account never sets `seen`: warn once, read unchanged
_notes = []
_cn, _hu, _hc = E.console_note, E.hub_up, E.hub_call
E.console_note = lambda m: _notes.append(m)
E.hub_up = lambda: True
E.hub_call = lambda *a, **k: {"value": [[], 1.0, None]}
E.HUB_SEEN_WARNED["done"] = False
E.ACCT_POS.pop("seen", None); E.SINGLES.pop("seen", None)
r1 = E._fetch_account(); r2 = E._fetch_account()
ok("hub path: read is unchanged", r1 == ([], 1.0, None) and r2 == r1)
ok("hub path: warns exactly once", sum("hub_conf" in n for n in _notes) == 1)
E.console_note, E.hub_up, E.hub_call = _cn, _hu, _hc
