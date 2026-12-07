# CHECK: group=engine
# Exploration floor for the hold-route win-chance bar (sbwin), same rules as t_autopilot_explore_floor (bar / sbev): a sbwin level that
# already skips more than EXPLORE['max_skip'] of its league's settled hold-route buys may not TIGHTEN further (edge-decay path included);
# a tighten that WOULD have qualified is a veto (no step either way); only with none qualifying may a gated loosen go through the
# existing path (shared gate, paper confirm, brake priority, one step a week). Per league, fails closed, skip-only. skipfilter is
# deliberately NOT floored (its rows are slots the gate already skipped). Kalshi and the Smart Buy simulator are fake.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = 86400
KEY = "sbwin:nba"
COLS = ("ts, cand, source, league, kind, tickers, kick, price, fair, edge, win, exit_chance, sell_chance, exit_profit, hold_profit, "
        "ev, exit_mins, route, old, new, ver, pays, skip, strict, grade, res, outcome")
SQL = f"insert into exit_shadow({COLS}) values({','.join('?' * 27)})"
NBET = [0]


def reset():
    E.store_x("drop table if exists exit_shadow", ())
    E.store_x("delete from ap_chal", ())
    E.SB_GATE["cols"] = False
    E._exit_shadow_table()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update(on=True, gate="passed"))
    NBET[0] = 0


def row(tk, ts, kick, win, route, outcome, source="panel", league="nba", grade="cand"):
    E.store_x(SQL, (ts, f"{source}:{tk}", source, league, "single", E.json.dumps([tk]), kick, 0.5, 0.5, 0.0, win, 0.1, 0.1, 0.0, 1.0,
                    0.1, 30.0, route, 1, 1, 1, 9.0, None, 0, grade, None if outcome is None else ("won" if outcome > 0 else "lost"), outcome))


def bet(day, win, outcome, route="hold", checks=3, source="panel", league="nba", last_route=None, last_win=None):
    """One bet checked `checks` times (each half hour) before its game: the exact shape of the recorder's many rows per bet."""
    NBET[0] += 1
    tk = f"KX{league.upper()}GAME-26NOV{day:02d}T{NBET[0]}A{NBET[0]}B-A{NBET[0]}"
    t0 = NOW - day * DAY
    kick = t0 + 4 * 3600
    for j in range(checks):
        last = j == checks - 1
        row(tk, t0 + j * 1800, kick, (last_win if last and last_win is not None else win), (last_route if last and last_route else route),
            outcome, source, league)
    return tk


def seed(days=12, per=6, lowwin=0.42, lowout=-5.0, highwin=0.70, highout=2.0, newest_lowout=None):
    """per low-win hold bets and per high-win hold bets a day for `days` days, 3 checks each. The newest days' low bets can differ."""
    for d in range(days, 0, -1):
        for _ in range(per):
            bet(d, lowwin, newest_lowout if (newest_lowout is not None and d <= 3) else lowout)
            bet(d, highwin, highout)


def chal():
    E.ap_chal_pass(E.fa_state(), NOW, force=True)               # the real paper challenger rows, written from the same evidence


def tick(at=NOW, paper=True):
    if paper:
        chal()
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    E._fal_load_calls = 0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return lessons().get("vals") or {}


def kinds():
    return [e.get("kind") for e in lessons().get("log") or []]


def sbw():
    return vals().get(KEY)                                         # this record only (the brake may tighten other, risk settings)


def learned(v, since=NOW - 30 * DAY, stepped=None, **extra):
    L = {"vals": {KEY: v}, "since": {KEY: since}}
    if stepped is not None:
        L["steps"] = {"sbwin": stepped}
    E._fa_update(lambda s: s.update(lessons=L, **extra))




def mix(days, low, lowout, mid=1, midout=-5.0, high=1, league="nba"):
    """per day: `low` bets at 0.42 (skipped by level 1 and up), `mid` at 0.47 (skipped by level 2), `high` at 0.70 (never skipped); all hold route."""
    for d in range(days, 0, -1):
        for _ in range(low):
            bet(d, 0.42, lowout, league=league)
        for _ in range(mid):
            bet(d, 0.47, midout, league=league)
        for _ in range(high):
            bet(d, 0.70, 2.0, league=league)


def lines():
    return [str(e.get("text") or "") for e in lessons().get("log") or []]


ok("sbwin is in the floor's list, skipfilter is not", "sbwin" in E.EXPLORE["recs"] and "skipfilter" not in E.EXPLORE["recs"])
rs = [{"k": i, "d": 1.0, "s": 5.0, "win": 0.42} for i in range(40)]
pw = lambda r, v: [E._sbwin_pass(x["win"], v) for x in r]
ok("pure: a level skipping nearly everything is starved, the start is not", E.ap_starved("sbwin", rs, pw, 1)[0] is True and E.ap_starved("sbwin", rs, pw, 0)[0] is False)
ok("pure: too few rows, no floor", E.ap_starved("sbwin", rs[:5], pw, 1)[0] is False)
try:
    E.ap_starved("sbwin", rs[:-1] + [{"k": 99, "d": 1.0, "s": 5.0, "win": float("nan")}], pw, 1); raised = False
except Exception:
    raised = True
ok("pure: an unreadable win chance raises (no step)", raised)

# control: not starved (75% skipped at level 1), tighten evidence qualifies: it tightens 1 -> 2
reset(); learned(1); mix(14, low=6, lowout=-5.0, mid=6)
tick()
ok("under the limit: still tightens", vals() == {KEY: 2})

# starved (87.5% skipped at level 1), same kind of tighten evidence: no tighten, and it says why
reset(); learned(1); mix(14, low=18, lowout=-5.0, mid=2)
_rec = E.EXPLORE["recs"]; E.EXPLORE["recs"] = ("bar", "sbev")             # without the floor the same evidence DOES tighten (so the floor is what holds it)
tick()
ok("control: the same evidence tightens with sbwin out of the floor", vals() == {KEY: 2})
E.EXPLORE["recs"] = _rec
reset(); learned(1); mix(14, low=18, lowout=-5.0, mid=2)
tick()
ok("over the limit: no tighten", vals() == {KEY: 1})
ok("the card says why in plain words, no dollar sign", any("skips about" in l and "hold-route" in l and "$" not in l for l in lines()))
note = (E._fal_plan(E.fa_state(), NOW + 600)["status"].get("sbwin") or {}).get("note") or ""
ok("the status note carries it", "skips about" in note)

# starved, no qualifying tighten, and the evidence says loosen (the skipped 0.42 bets would have made money): one gated step toward the start
reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
tick()
ok("starved + loosen evidence: eases one level", KEY not in vals())

reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
tick()
ok("brake week: nothing loosens", vals().get(KEY) == 1)
reset(); learned(1, since=NOW - 3600, stepped=NOW - 3600); mix(14, low=14, lowout=3.0, midout=3.0)
tick()
ok("too few new settled bets since the last step: no loosening", vals().get(KEY) == 1)

# a tighten that would have qualified vetoes a loosen on the same setting (both ways at once = no step)
_gate = E.ap_gate
_EV = {"band": 30, "gain": 1.0, "hold_n": 0, "hold": 0.0}
E.ap_gate = lambda rec, key, rs, passes, a, b, last_at, clv=None: (True, dict(_EV), 1.0)
reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
tick()
ok("starved + both ways would pass: no step", vals().get(KEY) == 1)
E.ap_gate = _gate

# a fading edge (the quick path) on a starved setting is dropped too, and vetoes the loosen
_ed_check, _ed_on = E._edge_decay_check, E._edge_decay_on
E._edge_decay_on = lambda st: True
E._edge_decay_check = lambda *a, **k: (True, {"band": 30, "gain": 1.0, "hold_n": 0, "hold": 0.0, "decay": True}, 1.0)
reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
tick()
ok("starved + fading edge: no step either way", vals().get(KEY) == 1)
E._edge_decay_check, E._edge_decay_on = _ed_check, _ed_on

# fail closed per league: nba unreadable takes no step, nhl (not starved) still tightens
reset(); learned(1); mix(14, low=18, lowout=-5.0, mid=2)
mix(14, low=6, lowout=-5.0, mid=6, league="nhl")
E._fa_update(lambda s: (s["lessons"]["vals"].update({"sbwin:nhl": 1}), s["lessons"]["since"].update({"sbwin:nhl": NOW - 30 * DAY})))
_real = E.ap_starved
_real_cur, _KEY = E._fal_cur, [None]
def _spy_cur(vals, key):                                   # the stepper reads a setting's level just before asking ap_starved about it
    _KEY[0] = key
    return _real_cur(vals, key)
def _bad_nba(rec, rs, passes, cur):
    if _KEY[0] == KEY:                                     # fail the NBA league by its key, not by how many rows it has
        raise ValueError("unreadable")
    return _real(rec, rs, passes, cur)
E._fal_cur, E.ap_starved = _spy_cur, _bad_nba
tick()
E._fal_cur = _real_cur
ok("one league unreadable: it takes no step", vals().get(KEY) == 1)
ok("one league unreadable: the other league still tightens", vals().get("sbwin:nhl") == 2)
E.ap_starved = _real

reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
E.ap_starved = lambda *a: (_ for _ in ()).throw(ValueError("unreadable"))
tick()
ok("unreadable: no step", vals().get(KEY) == 1)
E.ap_starved = _real

reset(); learned(1); mix(14, low=14, lowout=3.0, midout=3.0)
E._fa_update(lambda s: s["lessons"].setdefault("frozen", {}).update({"sbwin": True}))
tick()
ok("frozen: no step", vals().get(KEY) == 1)
ok("skip-only: SB_WIN_MIN untouched", E.SB_WIN_MIN == 0.40)
