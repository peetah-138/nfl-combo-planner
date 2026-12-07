# CHECK: group=engine
# (daily) Autopilot daily cadence for skip-only settings: a TIGHTENING of bar / sbev / skipfilter / sbwin / timing is watched for a day,
# not a week; loosening and every setting that can raise spending keep the week. Same gate, Undo / hold, freeze. Kalshi is fake.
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




# ---- the cadence rule itself (no data needed)
lr = lambda a, b: {"from": a, "to": b}
ok("skip-only tightening watched one day", all(E._ap_watch_secs(r, lr(0, 1)) == DAY for r in ("bar", "sbev", "skipfilter", "sbwin", "timing")))
ok("skip-only loosening keeps the week", all(E._ap_watch_secs(r, lr(1, 0)) == 7 * DAY for r in ("bar", "sbev", "skipfilter", "sbwin", "timing")))
ok("settings that can raise spending keep the week either way",
   all(E._ap_watch_secs(r, lr(a, b)) == 7 * DAY for r in ("stake", "capuse", "open", "share", "game") for a, b in ((0.5, 1.0), (1.0, 0.5))))
ok("daily list is exactly the skip-only records", set(E.AP_DAILY) == {"bar", "sbev", "skipfilter", "sbwin", "timing"})

# ---- a skip-only tightening steps again after a day even though the last step was not yet marked judged
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
ok("first tightening step", vals() == {"bar:nba": 0.5})
seed(False, NOW + 3600, n=60, base=2000, pct=0.956); seed(False, NOW + 7200, n=40, base=3000)
tick(NOW + 12 * 3600)
ok("still watching inside the day", vals() == {"bar:nba": 0.5})
tick(NOW + 2 * DAY)          # first look: the last step is judged and kept (a day is enough)
tick(NOW + 2 * DAY + 600)    # then the next step may come
ok("steps again after a day (not a week)", vals() == {"bar:nba": 1.0})
ok("inside the outer bounds", all(0 <= v <= E.FAL["bar"]["hi"] for v in vals().values()))
ok("logged and undoable", E.ap_undo(NOW + 2 * DAY + 60)[0] and vals() == {"bar:nba": 0.5})

# ---- the shared gate is still required
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
seed(True, NOW + 3600, n=60, base=2000, pct=0.956); seed(False, NOW + 7200, n=40, base=3000)
tick(NOW + 2 * DAY)
tick(NOW + 2 * DAY + 600)
ok("newest data disagrees: no daily step", vals() == {"bar:nba": 0.5})
reset(); seed(False, NOW - 4 * DAY, n=6)
tick(NOW)
ok("too little data: no step at all", vals() == {})

# ---- a loosening of a skip-only setting still waits the week
reset(); seed(True, NOW - 4 * DAY, pct=0.956)
E._fa_update(lambda s: s.update(lessons={"vals": {"bar:nba": 1.0}, "src": {"bar:nba": "own"}, "steps": {"bar": round(NOW - 2 * DAY)},
                                         "since": {"bar:nba": round(NOW - 5 * DAY)}, "last": {"bar": {"key": "bar:nba", "from": 0.5, "to": 1.0, "at": round(NOW - 2 * DAY), "judged": True}}}))
tick(NOW)
ok("loosening still waits the week", vals() == {"bar:nba": 1.0})

# ---- a pause by Pete still stops a daily step
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
seed(False, NOW + 3600, n=60, base=2000, pct=0.956); seed(False, NOW + 7200, n=40, base=3000)
E._fa_update(lambda s: s["lessons"].setdefault("frozen", {}).update({"bar": True}))
tick(NOW + 2 * DAY)
tick(NOW + 2 * DAY + 600)
ok("frozen setting takes no daily step", vals() == {"bar:nba": 0.5})

# ---- an edge-decay step keeps the slow, week-long watch (docs: "edge-decay ... stay slow too")
ok("decay step watched a week, tightening or not",
   all(E._ap_watch_secs(r, {"from": 0, "to": 1, "decay": True}) == 7 * DAY for r in ("bar", "sbev", "skipfilter", "sbwin", "timing")))
reset(); seed(False, NOW - 4 * DAY)
tick(NOW)
ok("decay setup: a bar step exists", bool((E.fa_state().get("lessons") or {}).get("last", {}).get("bar")))
E._fa_update(lambda s: s["lessons"]["last"]["bar"].update(judged=False, decay=True, at=round(NOW)))
note = lambda t: (E._fal_plan(E.fa_state(), t)["status"].get("bar") or {}).get("note")
ok("decay step is still watched after a day", note(NOW + 2 * DAY) == "watching its last step")
ok("decay step is judged after a week", note(NOW + 8 * DAY) != "watching its last step")
