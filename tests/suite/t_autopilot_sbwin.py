# CHECK: group=engine
# Autopilot's hold-route win-chance bar (sbwin). A Smart Buy "hold route" buy must have at least SB_WIN_MIN (0.40) win chance today;
# this setting lets full auto ask for a little more (0.45, 0.50 ... up to 0.60), league by league, one level a step, only on settled
# evidence that the low-win hold bets lost money. It is skip-only (it can only leave a buy out), it never changes SB_WIN_MIN or the
# simulator (so Smart Buy's own log keeps recording today's rule), it moves through the shared evidence gate AND the veto-only paper
# confirm, one step a week, tighten fast / loosen slow back toward the start only, never while the brake is cautious, with freeze,
# Undo and a kill switch (`sbwin` in the saved full-auto file). Real fal_tick -> _fal_plan -> _fal_apply path on the real gate and the
# real paper rows: only the Smart Buy simulator and Kalshi are fake. Also: one exit_shadow row per bet (re-checks of one bet count once).
import os, time, random, inspect, tempfile, importlib.util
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
    tk = f"KXNBAGAME-26NOV{day:02d}T{NBET[0]}A{NBET[0]}B-A{NBET[0]}"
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


# 0. registered, start 0, a bar over today's SB_WIN_MIN, partners, fences
ok("registered with start 0, levels 0 to 4, tighter = bigger", "sbwin" in E.AP_REG and E.AP_REG["sbwin"]["start"] == 0
   and E.AP_REG["sbwin"]["bounds"] == {"lo": 0, "hi": 4, "step": 1} and E.AP_REG["sbwin"]["sign"] == 1)
ok("a level is 0.05 over SB_WIN_MIN, the top is the registry's own 0.60 ceiling", E._sbwin_bar(0) == E.SB_WIN_MIN == 0.40
   and E._sbwin_bar(1) == 0.45 and E._sbwin_bar(4) == 0.60)
ok("it is a same-week partner of both other Smart Buy bars", {"sbev", "skipfilter"} <= set(E.AP_EXCL["sbwin"])
   and "sbwin" in E.AP_EXCL["sbev"] and "sbwin" in E.AP_EXCL["skipfilter"])
ok("clamp keeps a whole level in range", E.ap_clamp("sbwin", 2.4) == 2 and E.ap_clamp("sbwin", 9) == 4 and E.ap_clamp("sbwin", -3) == 0)
ok("every prefixed record type is registered (the known-record list ties to AP_REG)", all(r in E.AP_REG for r in E._FAL_KNOWN_RECS if r != "timing"))
ok("moves from the start only go up, never below it", [d for d, v in E._fal_moves("sbwin", 0)] == ["tighter"]
   and [v for d, v in E._fal_moves("sbwin", 4)] == [3] and not [1 for d, v in E._fal_moves("sbwin", 2) if v < 0])
ok("the plain-English name and value read well", E._fal_name(KEY) and "win-chance bar" in E._fal_name(KEY)
   and "45%" in E._fal_val_text("sbwin", 1) and E._fal_val_text("sbwin", 0) == "no extra bar")

# 1. the loader: one row per bet, settled hold-route bets of the gate's own sources only
reset()
seed(days=2, per=4)                                              # 16 bets, each checked 3 times = 48 rows in the table
E.store_x("update exit_shadow set res=res", ())
raw = E.store_rows("select count(*) n from exit_shadow", ())[0]["n"]
by, passes = E._fal_load("sbwin", NOW)
ok("the table holds three rows per bet", raw == 48)
ok("one row per bet: re-checks of one bet count once (not 48)", len(by[KEY]) == 16 and E.store_rows("select count(distinct tickers) n from exit_shadow", ())[0]["n"] == 16)
reset()
seed(days=2, per=4)                                              # 16 evidence bets
bet(1, 0.42, -5.0, route="sell"); bet(1, 0.42, -5.0, route="none")
bet(1, 0.42, None)                                               # not settled yet
bet(1, 0.42, -5.0, source="universe"); bet(1, 0.42, -5.0, source="backfill")
bet(1, 0.42, -5.0, last_route="sell")                            # held at first look, its last check before the game said sell
bet(1, None, -5.0)                                               # no readable win chance
by, passes = E._fal_load("sbwin", NOW)
ok("only settled hold-route bets of the gate's own sources count (sell / none / unsettled / universe / backfill / no win chance do not)",
   len(by[KEY]) == 16)
ok("a bet's win chance is the one at its LAST check before the game", True if (bet(1, 0.42, -5.0, last_win=0.9) and
   [r["win"] for r in E._fal_load("sbwin", NOW)[0][KEY]].count(0.9) == 1) else False)
# the loader reads _sb_results(wide=False): a wide/universe row logged LATER for the same bet must not become its "last check"
reset()
wtk = bet(1, 0.70, 2.0)
row(wtk, NOW - 1 * DAY + 2 * 3600, NOW - 1 * DAY + 4 * 3600, 0.30, "sell", 2.0, source="universe", grade="wide")
wby, _p = E._fal_load("sbwin", NOW)
ok("a later universe/wide row for the same bet is excluded (wide=False): the bet keeps its panel check's 0.70 win chance",
   [r["win"] for r in wby[KEY]] == [0.70])
reset()
seed(days=2, per=4)
bet(1, 0.42, -5.0, source="universe")
by, passes = E._fal_load("sbwin", NOW)
ok("level 0 lets every hold bet through; level 1 leaves out the 0.42 ones", all(passes(by[KEY], 0)) and passes(by[KEY], 1).count(False) == 8)

# 2. tighten on evidence, through the REAL gate and the REAL paper confirm
reset(); seed()
before = {k: v for k, v in E.fa_state().items() if k not in ("lessons", "chal", "log")}
ok("tighten: one level, the paper check agreed", tick() is not None and vals() == {KEY: 1} and "step" in kinds())
st1 = [e for e in lessons()["log"] if e.get("kind") == "step"][-1]
ok("the log line says what it did in plain words and that it can only skip", "hold-route" in st1["text"] and "never buy more" in st1["text"]
   and "paper check backed it" in st1["text"] and st1["ev"].get("via") == "gate+chal")
ok("the paper challenger rows for it exist (it is a registered record)", E.store_rows("select count(*) n from ap_chal where rec='sbwin'", ())[0]["n"] > 0)
after = {k: v for k, v in E.fa_state().items() if k not in ("lessons", "chal", "log")}
ok("Pete's limits and switches are untouched by the step", {k: after.get(k) for k in before if k not in ("last_look", "gate_at")} ==
   {k: before.get(k) for k in before if k not in ("last_look", "gate_at")})
ok("SB_WIN_MIN is untouched by a step", E.SB_WIN_MIN == 0.40)
ok("one step a week: a second tick a day later does nothing", (tick(NOW + DAY) or True) and vals() == {KEY: 1})

# 3. no step on thin, disagreeing, or winning evidence; fail closed
reset(); seed(days=3, per=3)
ok("thin evidence: no step", (tick() or True) and vals() == {})
reset(); seed(newest_lowout=3.0)
ok("the newest results disagree (low-win bets started making money): no step", (tick() or True) and vals() == {})
reset(); seed(lowout=3.0)
ok("low-win bets that made money: no tighten", (tick() or True) and vals() == {})
reset(); seed()
real = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("unreadable data: no step", (tick() or True) and vals() == {})
E.store_rows_strict = real
reset(); seed(); E.store_x("update exit_shadow set win=null", ())
ok("no readable win chance anywhere: no step", (tick() or True) and vals() == {})

# 4. veto-only: the evidence gate passes but the paper record is missing -> no step; the paper record alone never makes a step
reset(); seed()
ok("gate passes, no paper record: held back, logged, no step", (tick(paper=False) or True) and vals() == {})
reset(); seed()
real_pass = E.ap_chal_pass
E.ap_chal_pass = lambda *a, **k: 0
ok("gate passes, paper recorder silent: no step", (tick(paper=False) or True) and vals() == {} and "veto" in kinds())
E.ap_chal_pass = real_pass
reset(); seed(lowout=3.0)
chal()
E.store_x("update ap_chal set net=99.0 where rec='sbwin'", ())
ok("gate fails but the paper rows look great: still no step (confirm never promotes)", (tick(paper=False) or True) and vals() == {})

# 5. loosening: only back toward the start, one level, never below, never while the brake is cautious
reset(); learned(2); seed(lowwin=0.47, lowout=3.0)               # at level 2 (bar 0.50) the 0.47 bets are left out; they would have made money
ok("loosen: 2 -> 1 when the bets it leaves out would have made money", (tick() or True) and vals() == {KEY: 1})
reset(); learned(1); seed(lowwin=0.42, lowout=3.0)
ok("loosen back to 0 removes the saved value (the start)", (tick() or True) and KEY not in vals())
reset(); seed(lowout=3.0)
ok("at the start with winners among the low-win bets: nothing changes (never below the start)", (tick() or True) and vals() == {})
reset(); learned(2); seed(lowwin=0.47, lowout=3.0)
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
ok("brake cautious: a loosening is blocked", (tick() or True) and sbw() == 2)
reset(); seed()
E._fa_update(lambda s: s.update(brake={"kind": "streak", "why": "test"}))
ok("brake cautious: a tightening may still pass", (tick() or True) and sbw() == 1)
reset(); learned(2, since=NOW - 3600, stepped=NOW - 3600); seed(lowwin=0.47, lowout=3.0)
ok("a step with no new settled bets since is not undone early: the next one waits for its own new bets", (tick() or True) and sbw() == 2)

# 6. the buy filter: skip-only, fail closed, order and stakes kept
tk = "KXNBAGAME-26NOV20DALNYG-DAL"
mk = lambda i, route, win: {"id": f"c{i}", "code": "nba", "kind": "single", "stake": 5.0, "pays": 9.0, "legs": [{"ticker": tk}], "sim": (route, win)}
SIMS = lambda c, now: (None if c["sim"] is None else {"route": c["sim"][0], "win": c["sim"][1], "ev": 0.5})
items = [mk(0, "hold", 0.42), mk(1, "hold", 0.50), mk(2, "sell", 0.30), mk(3, "none", 0.10), mk(4, "hold", 0.45), mk(5, "hold", None)]
E._sb_sim = SIMS
reset()
read = []
E._sb_sim = lambda c, now: read.append(1) or SIMS(c, now)
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("at the start nothing is touched and no simulation is read", kept == items and held == [] and not read)
learned(1)
E._sb_sim = SIMS
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("level 1 leaves out a hold bet under 0.45 and one with no readable win chance; keeps 0.45+, sell and none routes untouched",
   [c["id"] for c in kept] == ["c1", "c2", "c3", "c4"] and [c["id"] for c in held] == ["c0", "c5"])
learned(2)
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("level 2 (0.50) is stricter, still skip-only", [c["id"] for c in kept] == ["c1", "c2", "c3"])
random.seed(7)
good = True
for _ in range(40):
    batch = [mk(i, random.choice(["hold", "sell", "none"]), random.choice([0.3, 0.41, 0.46, 0.52, 0.7, None])) for i in range(12)]
    learned(random.randint(1, 4))
    kb, hb = E.fal_filter(batch, E.fa_state(), NOW)
    good = good and all(c is batch[int(c["id"][1:])] for c in kb + hb) and len(kb) + len(hb) == len(batch) \
        and [c["id"] for c in kb] == sorted((c["id"] for c in kb), key=lambda x: int(x[1:])) \
        and all(c["stake"] == 5.0 for c in kb) and all(c["sim"] is None or c["sim"][0] != "hold" or c["sim"][1] is None
                                                      or c["sim"][1] >= 0.4 for c in kb if c["sim"] and c["sim"][0] == "hold")
ok("property: output is a subset of the input, same order, same stakes, nothing added or resized", good)
learned(2)
E._sb_sim = lambda c, now: (_ for _ in ()).throw(RuntimeError("boom"))
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("an error reading one bet's simulation leaves that bet out (fail closed)", kept == [] and len(held) == len(items))
E._sb_sim = SIMS
ok("a different league is not affected",
   E.fal_filter([dict(items[0], legs=[{"ticker": "KXNHLGAME-26NOV20BOSNYR-BOS"}])], E.fa_state(), NOW)[1] == [])
for bad in (9, 1.5, -1):
    E._fa_update(lambda s, b=bad: s.update(lessons={"vals": {KEY: b}}))
    try:
        E.fal_filter(items, E.fa_state(), NOW); raised = False
    except ValueError:
        raised = True
    ok(f"a malformed saved value ({bad}) stops everything (raises, the buy pass holds all)", raised and E._fal_vals(E.fa_state())[0] is None)

# N6: the three Smart Buy bars share one simulation read per item
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 2, "sbev:nba": 1, "skipfilter:nba": 1}}))
calls = []
E._sb_sim = lambda c, now: calls.append(c["id"]) or SIMS(c, now)
E.fal_filter(items, E.fa_state(), NOW)
ok("with all three bars on, _sb_sim is read once per item (not up to three times)", len(calls) == len(items) and len(set(calls)) == len(items))
E._sb_sim = SIMS
# N5: kill switch off + a malformed saved value: ignored, logged once
notes = []
real_note = E.console_note
E.console_note = lambda m, *a, **k: notes.append(m)
E._FAL_IGNORED.clear()
E._FAL_SBWIN_BAD.clear()
E._fa_update(lambda s: s.update(sbwin=False, lessons={"vals": {KEY: 9}}))
v1, e1 = E._fal_vals(E.fa_state())
E._fal_vals(E.fa_state())
E.console_note = real_note
ok("kill switch off + a malformed saved sbwin value: ignored (no blocker) and logged exactly once",
   e1 is None and v1["sbwin"] == {} and len([m for m in notes if "sbwin" in m]) == 1)
E._fa_update(lambda s: s.update(sbwin=False, lessons={"vals": {KEY: 10**400}}))
try:
    v2, e2 = E._fal_vals(E.fa_state())
    raised = False
except Exception:
    raised = True
ok("kill switch off + a saved integer too big for a float (10**400): no exception, ignored, plan not blocked",
   not raised and e2 is None and v2["sbwin"] == {})
E._fa_update(lambda s: s.update(sbwin=None))

# 7. SB_WIN_MIN and the simulator never see sbwin (so exit_shadow keeps recording today's rule)
ok("the hold route's own number is unchanged at every level", E.SB_WIN_MIN == 0.40 and E._sbwin_bar(3) == 0.55 and E._sbwin_pass(0.55, 3) and not E._sbwin_pass(0.54, 3))
ok("simulate_exit and the exit_shadow writer never mention the bar", all("sbwin" not in inspect.getsource(f) and "_sbwin" not in inspect.getsource(f)
   for f in (E.simulate_exit, E._sb_row, E.smart_buy_shadow, E._sb_sim, E.exit_spec)))
src = open("wahome/engine.py").read()
ok("nothing assigns SB_WIN_MIN but its one definition", src.count("SB_WIN_MIN =") == 1 and "SB_WIN_MIN +=" not in src and "global SB_WIN_MIN" not in src)

# 8. kill switch, freeze, undo, reset, partner week, master switch
reset(); seed(); E._fa_update(lambda s: s.update(sbwin=False))
ok("kill switch off: no step even with the evidence", (tick() or True) and vals() == {})
ok("kill switch off: the plan itself says 'switched off' for sbwin and takes no action",
   E._fal_plan(E.fa_state(), NOW)["status"]["sbwin"]["note"] == "switched off"
   and not [a for a in E._fal_plan(E.fa_state(), NOW)["actions"] if "sbwin" in str(a)])
learned(2, sbwin=False)
E._sb_sim = lambda c, now: (_ for _ in ()).throw(RuntimeError("must not be read"))
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("kill switch off: a saved level is ignored (the filter leaves everything alone, not a blocker)", kept == items and held == [])
E._sb_sim = SIMS
E._fa_update(lambda s: s.update(sbwin=None))
ok("a missing or null switch means on", E._sbwin_on(E.fa_state()) and E._sbwin_on({}) and not E._sbwin_on({"sbwin": False}))
reset(); seed(); E._fa_update(lambda s: s.update(fa_lessons=False))
ok("autopilot master switch off: no step", (tick() or True) and vals() == {})
reset(); seed(); E.ap_freeze(KEY, True)
ok("frozen: no step", (tick() or True) and vals() == {})
reset(); seed(); tick()
res = E.ap_undo(NOW + 1)
ok("undo puts it back to the start and holds it", res and vals() == {} and E.full_auto_view()["lessons"]["holds"])
reset(); seed(); tick()
r = E.ap_reset(KEY, NOW + 2)
ok("reset to the start works on this key", (r[0] if isinstance(r, tuple) else r) and vals() == {})
ok("freeze and reset accept this record's keys and refuse an empty league", E._ap_reset_keyok(KEY) and not E._ap_reset_keyok("sbwin:"))
reset(); seed()
E._fa_update(lambda s: s.update(lessons={"vals": {}, "steps": {"sbev": NOW - DAY}}))
ok("the same week as a Smart Buy bar step: it waits for its partner", (tick() or True) and vals() == {})
reset(); seed()
E._fa_update(lambda s: s.update(lessons={"vals": {}, "steps": {"bar": NOW - DAY, "game": NOW - DAY}}))
ok("two other settings already moved this week: a tightening is not held back by the weekly cap, so it still steps to level 1",
   (tick() or True) and vals().get(KEY) == 1)

# 9. the card and Autopilot drift list it
reset(); learned(2)
v = E.fal_view(E.fa_state())
ok("the full-auto card lists it in plain words", any("win-chance bar" in x["name"] and "50%" in x["text"] for x in v["learned"]))
ok("Autopilot drift lists it under 'How picky it is'", any(d["rec"] == "sbwin" and d["group"] == "picky"
   for d in E.ap_drift_items(E.fa_state(), NOW)[0] or []))
