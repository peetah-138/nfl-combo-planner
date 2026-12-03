# CHECK: group=engine
# Edge-decay tighten (SKIP ONLY, ON by default, kill switch `edge_decay` in the saved full-auto file). A bar whose recent bets are
# clearly worse than its older ones (net after fees, bootstrap low end above zero, closing-line value faded) tightens ONE step, fast, on lighter
# evidence than a loosening needs. It never loosens, never steps twice in a week, never fires on thin or unreadable data, respects Freeze, the
# 14-day cooldown and the veto-only paper confirm. Real fal_tick -> _fal_plan -> _fal_apply path on the real tables; only Kalshi is fake.
import os, time, tempfile, importlib.util, datetime as dt
_real_time = time.time                                      # pin the clock to noon Pacific 2026-11-24 (time still moves), like t_clv_veto
_OFF = dt.datetime(2026, 11, 24, 20, 0, tzinfo=dt.timezone.utc).timestamp() - _real_time()
time.time = lambda: _real_time() + _OFF
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.can_trade = lambda: True
ok = lambda n, c, *x: print(("PASS " if c else "FAIL ") + n + ("" if c or not x else "  " + repr(x[0])))
NOW = time.time()
DAY = 86400
KEY = "bar:nba"
SKEY = "sbwin:nba"
E._league_shadow_q_table()
E._timing_table()
E._apc_table()
QCOLS = "qid, ts, league, sport, n, pct, stake, pays, cut_now, cut_blend, pass_now, pass_blend, outcome, pnl"
TCOLS = "key, ts, upd, mode, day, auto, league, kind, live, kick, clv_buy, stake"
XCOLS = ("ts, cand, source, league, kind, tickers, kick, price, fair, edge, win, exit_chance, sell_chance, exit_profit, hold_profit, "
         "ev, exit_mins, route, old, new, ver, pays, skip, strict, grade, res, outcome")
N = [0]


def q(age, pct, pnl):
    N[0] += 1
    E.store_x(f"insert into league_shadow_q({QCOLS}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (N[0], NOW - age * DAY, "nba", "basketball", 2, pct / 100.0, 5.0, 10.0, 100.0, 100.0, 1, 1, "won" if pnl > 0 else "lost", pnl))


def clv(age, v):
    N[0] += 1
    E.store_x(f"insert into timing_log({TCOLS}) values (?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"c{N[0]}", NOW - age * DAY, NOW, "real", "d", 1, "nba", "single", 0, NOW - age * DAY, v, 5.0))


def fill(old_pnl=1.0, rec_stop=-3.0, n_old=30, n_rec=10, n_stop=4, with_clv=True, recent_clv=-0.02, old_clv=0.03, swing=0.2, stop_pct=100.2):
    """older bets (older than 14 days, inside 60) all above the bar; recent: n_stop sit within 0.5 of the bar and lose big, the rest sit well
    above it and win a little. The recent window's net is negative and the old window's mean is clearly better (unless `swing` makes it noisy)."""
    E.store_x("delete from league_shadow_q", ())
    E.store_x("delete from timing_log", ())
    for i in range(n_old):
        q(20 + i, 105.0, old_pnl + (swing if i % 2 else -swing))
    for i in range(n_rec):
        if i < n_stop:
            q(1 + i, stop_pct, rec_stop)
        else:
            q(1 + i, 105.0, 0.5)
    if with_clv:
        for i in range(8):
            clv(1 + i, recent_clv)
        for i in range(8):
            clv(20 + i, old_clv)


NBET = [0]


def xrow(tk, ts, kick, win, outcome):
    E.store_x(f"insert into exit_shadow({XCOLS}) values ({','.join('?' * 27)})",
              (ts, f"panel:{tk}", "panel", "nba", "single", E.json.dumps([tk]), kick, 0.5, 0.5, 0.0, win, 0.1, 0.1, 0.0, 1.0,
               0.1, 30.0, "hold", 1, 1, 1, 9.0, None, 0, "cand", "won" if outcome > 0 else "lost", outcome))


def sbet(day, win, outcome):
    NBET[0] += 1
    tk = f"KXNBAGAME-26NOV{day:02d}T{NBET[0]}A{NBET[0]}B-A{NBET[0]}"
    t0 = NOW - day * DAY
    for j in range(3):
        xrow(tk, t0 + j * 1800, t0 + 4 * 3600, win, outcome)


def sfill(n_old=30, n_rec=10, n_stop=4):
    """sbwin evidence: older hold bets at 50% win chance made a little, recent ones: n_stop at 41% (under level 1's 45% bar) lost, the rest won."""
    E.store_x("delete from exit_shadow", ())
    for i in range(n_old):
        sbet(20 + i, 0.50, 1.0 + (0.2 if i % 2 else -0.2))
    for i in range(n_rec):
        if i < n_stop:
            sbet(1 + i, 0.41, -3.0)
        else:
            sbet(1 + i, 0.60, 0.5)


def fresh(**extra):
    E.store_x("delete from ap_chal", ())
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update({"on": True, "gate": "passed", "chal_confirm": False, **extra}))


def seed(key, v, since_days=30):
    E._fa_update(lambda s: s.update(lessons={"vals": {key: v}, "since": {key: NOW - since_days * DAY}}))


def tick(at=None, paper=True):
    E.FAL_RUN["at"] = 0.0
    E.APC_RUN["at"] = 0.0 if paper else (at or NOW)       # paper=False: the real challenger recorder stays quiet so hand-seeded rows stand
    return E.fal_tick(E.fa_state(), at or NOW, lambda *a: None)


def cur(key=KEY):
    return E._fal_cur(E._fal_vals(E.fa_state())[0], key)


def lessons():
    return E.fa_state().get("lessons") or {}


def steps(key=None):
    return [e for e in lessons().get("log") or [] if e.get("kind") == "step" and (key is None or e.get("key") == key)]


def decay_steps():
    return [e for e in steps() if "its edge is fading" in e.get("text", "")]


# 0. the fixture itself: today's regular gate sees no lesson, so only the decay path can move it
fill(); fresh()
E._fa_update(lambda s: s.update(edge_decay=False))
tick()
ok("fixture: with the kill switch off nothing moves (the ordinary gate has no lesson)", cur() == 0.0 and not steps())

# 1. a decaying edge tightens exactly ONE step
fill(); fresh()
base = cur()
tick()
ok("decaying bar: tightened one step (0 -> 0.5)", abs(cur() - (base + 0.5)) < 1e-9 and len(steps()) == 1, (cur(), steps()))
s0 = steps()[0] if steps() else {}
ok("the step is marked as edge decay and carries its numbers", "its edge is fading" in s0.get("text", "") and (s0.get("ev") or {}).get("hold_n") == 4
   and (s0.get("ev") or {}).get("lb", 0) > 0 and (s0.get("ev") or {}).get("decay") is True, s0)
ok("the plain-English why says the edge is fading, skip-only, and shows no balance", "skip more" in s0.get("text", "")
   and "balance" not in s0.get("text", "").lower() and "bankroll" not in s0.get("text", "").lower())
ok("the step went the tighter way only (a bigger bar)", cur() > base)

# 2. cannot double-step: a second tick the same week (and a day later) does nothing more
tick(NOW + 60)
tick(NOW + 2 * DAY)
ok("no double step in a week (one step total)", abs(cur() - (base + 0.5)) < 1e-9 and len(steps()) == 1)

# 3. cooldown and the direct refusals
rs, passes = E._fal_load("bar", NOW)[0][KEY], E._fal_load("bar", NOW)[1]
okc, ev, lb = E._edge_decay_check("bar", KEY, rs, passes, 0.0, 0.5, E.fal_clv_rows(NOW), NOW, NOW - 3 * DAY)
ok("cooldown: stepped 3 days ago = no decay step", not okc)
okc, ev, lb = E._edge_decay_check("bar", KEY, rs, passes, 0.0, 0.5, E.fal_clv_rows(NOW), NOW, NOW - 20 * DAY)
ok("past the cooldown the same evidence passes", okc and lb > 0)
okc, ev, lb = E._edge_decay_check("bar", KEY, rs, passes, 0.5, 0.0, E.fal_clv_rows(NOW), NOW, 0)
ok("cannot loosen: a looser move is refused outright", not okc)
okc, ev, lb = E._edge_decay_check("bar", KEY, rs, passes, 0.0, 0.0, E.fal_clv_rows(NOW), NOW, 0)
ok("a move to the same value is refused", not okc)

# 4. thin data: too few recent bets, too few older bets, too few stopped bets
for name, kw in [("thin recent window (5 recent bets)", dict(n_rec=5, n_stop=3)), ("thin older window (10 older bets)", dict(n_old=10)),
                 ("too few stopped bets (2)", dict(n_stop=2))]:
    fill(**kw); fresh(); tick()
    ok(f"{name}: no step", cur() == 0.0 and not steps())

# 5. no real decay: recent window not worse / not negative / only a blip
fill(rec_stop=0.4); fresh(); tick()
ok("recent window not negative: no step", cur() == 0.0 and not steps())
fill(old_pnl=-0.2, rec_stop=-0.3); fresh(); tick()
ok("older bets were just as poor (no decay, no clear drop): no step", cur() == 0.0 and not steps())
fill(rec_stop=-0.05); fresh(); tick()
ok("a drop the bootstrap cannot tell from noise: no step", cur() == 0.0 and not steps())

# 5b. the bootstrap is the deciding gate: every other test passes (recent net < 0, stopped net < 0, windows big enough, CLV faded), but the
# older window is so noisy its low end reaches zero. Same counts with a quiet older window steps, so only the bootstrap decides.
fill(old_pnl=0.3, swing=8.0); fresh(); tick()
ok("noisy older window: every other gate passes but the bootstrap low end is not above zero: no step", cur() == 0.0 and not steps())
rsn, pn = E._fal_load("bar", NOW)[0][KEY], E._fal_load("bar", NOW)[1]
recent_net = sum(r["d"] for r in rsn if r["k"] >= NOW - 14 * DAY)
stop_net = sum(r["d"] for r in rsn if r["k"] >= NOW - 14 * DAY and not pn([r], 0.5)[0])
okc, ev, lb = E._edge_decay_check("bar", KEY, rsn, pn, 0.0, 0.5, E.fal_clv_rows(NOW), NOW, 0)
ok("(direct) the noisy window is refused with recent and stopped nets below zero, so the bootstrap did it", not okc and recent_net < 0 and stop_net < 0, (recent_net, stop_net))
fill(old_pnl=0.3, swing=0.2); fresh(); tick()
ok("the same shape with a quiet older window steps (so the noise alone held the other back)", cur() == 0.5)

# 6. closing-line value must have faded too, and must be readable (fail closed)
fill(recent_clv=0.04, old_clv=0.03); fresh(); tick()
ok("price check did not fade: no step", cur() == 0.0 and not steps())
fill(with_clv=False); fresh(); tick()
ok("no readable closing-line rows: no step (fails closed)", cur() == 0.0 and not steps())
fill(); fresh()
_cr = E.fal_clv_rows
E.fal_clv_rows = lambda now: (_ for _ in ()).throw(RuntimeError("boom"))
try:
    tick()
    ok("unreadable closing-line data raises inside: no step, no crash", cur() == 0.0 and not steps())
except Exception:
    ok("unreadable closing-line data raises inside: no step, no crash", False)
E.fal_clv_rows = _cr

# 7. NaN or junk dollars: no step, no crash
fill(); fresh()
N[0] += 1
E.store_x(f"insert into league_shadow_q({QCOLS}) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
          (N[0], NOW - 2 * DAY, "nba", "basketball", 2, 1.002, 5.0, 10.0, 100.0, 100.0, 1, 1, "lost", None))
tick()
ok("a row with no dollars is ignored by the loader and the rest still decides (one step)", cur() == 0.5)
rs2 = [dict(r) for r in rs]
rs2[-1]["d"] = float("nan")
okc, ev, lb = E._edge_decay_check("bar", KEY, rs2, passes, 0.0, 0.5, E.fal_clv_rows(NOW), NOW, 0)
ok("a NaN dollar value fails closed", not okc)
okc, ev, lb = E._edge_decay_check("bar", KEY, None, passes, 0.0, 0.5, [], NOW, 0)
ok("an error inside (None rows) fails closed, no raise", not okc)

# 8. Freeze and the kill switch
fill(); fresh(); E._fa_update(lambda s: s.setdefault("lessons", {}).update(frozen={"bar": True}))
tick()
ok("frozen by Pete: no decay step", cur() == 0.0 and not steps())
fill(); fresh(edge_decay=False); tick()
ok("kill switch (edge_decay False): no decay step", cur() == 0.0 and not steps())
ok("the switch reads missing as on, only an explicit False as off", E._edge_decay_on({}) and E._edge_decay_on({"edge_decay": True})
   and not E._edge_decay_on({"edge_decay": False}) and E._edge_decay_on(None))

# 9. the veto-only paper confirm applies. On with an empty record: vetoed and said so. On with an agreeing record: it steps.
fill(); fresh(chal_confirm=True); tick(paper=False)
vetoes = [e for e in lessons().get("log") or [] if e.get("kind") == "veto" and e.get("key") == KEY]
ok("paper confirm on and nothing recorded: the decay step is vetoed and the log says so", cur() == 0.0 and not steps() and len(vetoes) == 1, lessons().get("log"))
fill(); fresh(chal_confirm=True)
for d in range(1, 11):
    E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (E._panel_day(NOW - d * DAY), "bar", KEY, "tighter", 0.5, 0.0, 6, 2, 1.0, 6.0, NOW))
tick(paper=False)
ok("paper confirm on and an agreeing paper record: the decay step goes through, marked as backed by the paper check",
   abs(cur() - 0.5) < 1e-9 and len(decay_steps()) == 1 and (steps()[0].get("ev") or {}).get("via") == "gate+chal", lessons().get("log"))
fill(); fresh(chal_confirm=True)
for d in range(1, 11):
    E.store_x("insert or replace into ap_chal values(?,?,?,?,?,?,?,?,?,?,?)", (E._panel_day(NOW - d * DAY), "bar", KEY, "tighter", 0.5, 0.0, 6, 2, -1.0, 6.0, NOW))
tick(paper=False)
ok("paper confirm on and a disagreeing paper record: vetoed", cur() == 0.0 and not steps())

# 10. Undo puts it back, and it stays put
fill(); fresh(); tick()
ok("(setup) stepped", cur() == 0.5)
res = E.ap_undo(NOW + 1)
ok("Undo puts the bar back to the start and holds it", res and cur() == 0.0 and E.full_auto_view()["lessons"]["holds"])
tick(NOW + 2 * DAY)
ok("after Undo the same evidence does not re-tighten it (held)", cur() == 0.0)

# 11. it can only skip: the bets the new bar lets through are a subset of the old bar's
rs3, pas = E._fal_load("bar", NOW)
ok("tighter bar lets through a subset of the old bar's bets", all((not b) or a for a, b in zip(pas(rs3[KEY], 0.0), pas(rs3[KEY], 0.5))))

# 12. a covered record only: skipfilter and timing never take the decay path
ok("only bar, sbev and sbwin are covered", set(E.EDGE_DECAY["recs"]) == {"bar", "sbev", "sbwin"})

# 13. cannot loosen, on the real path: a bar already at 0.5 with decaying bets sitting between 0.5 and 1.0 goes UP one step and never down;
# and across every fixture above no fading step ever went to a lower value
fill(stop_pct=100.7); fresh(); seed(KEY, 0.5); tick()
ok("a bar already at 0.5 whose bets at that bar are fading goes up exactly one step (to 1.0)", abs(cur() - 1.0) < 1e-9 and len(decay_steps()) == 1, (cur(), steps()))
ok("every fading step went to a bigger bar than it came from", all((e.get("ev") or {}).get("to", 0) > (e.get("ev") or {}).get("from", 9) for e in decay_steps()))
fill(old_pnl=-0.5, rec_stop=2.0); fresh(); seed(KEY, 0.5); tick()
ok("an improving bar: the decay path does not fire and nothing it did lowered the bar", not decay_steps()
   and not any("its edge is fading" in e.get("text", "") for e in steps(KEY) if (e.get("ev") or {}).get("to", 9) < (e.get("ev") or {}).get("from", 0)), (cur(), steps()))

# 13b. a looser lesson from the ordinary gate and a fading edge on the same setting: the fading edge wins, the bar goes UP
_ag = E.ap_gate
E.ap_gate = lambda rec, key, rs, passes, c, new, since, **kw: (True, {"band": 9, "gain": 1.0, "hold_n": 4, "hold": 1.0}, 1.0) if new < c else _ag(rec, key, rs, passes, c, new, since, **kw)
fill(stop_pct=100.7); fresh(); seed(KEY, 0.5); tick()
E.ap_gate = _ag
ok("ordinary gate says loosen, edge is fading: it tightens (0.5 -> 1.0), never loosens", abs(cur() - 1.0) < 1e-9 and len(decay_steps()) == 1, (cur(), steps()))

# 14. outer bound: a bar already at its top (5.0) stays there
fill(stop_pct=104.9); fresh(); seed(KEY, 5.0); tick()
ok("a bar at its top (5.0) is not stepped past it", abs(cur() - 5.0) < 1e-9 and not decay_steps(), (cur(), steps()))

# 15. sbwin on the real path (win-chance bar): a decaying one steps, a thin one does not, no closing-line check is needed for it
fresh(edge_decay=False); sfill(); tick()
ok("(control) sbwin with the kill switch off: no step", cur(SKEY) == 0 and not steps(SKEY), (cur(SKEY), steps()))
fresh(); sfill(); tick()
ok("sbwin decaying: one level tighter (0 -> 1), by the decay rule", cur(SKEY) == 1 and len(decay_steps()) == 1, (cur(SKEY), steps()))
fresh(); sfill(n_rec=5, n_stop=3); tick()
ok("sbwin thin recent window: no step", cur(SKEY) == 0 and not steps(SKEY))
ok("sbwin is covered but has no closing-line check; bar and sbev do", "sbwin" not in E.EDGE_DECAY["clv_recs"] and {"bar", "sbev"} <= set(E.EDGE_DECAY["clv_recs"]))
