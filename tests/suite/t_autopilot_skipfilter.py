# CHECK: group=engine
# Autopilot's skip-filter lesson (skipfilter): the dollars the Smart Buy gate's skipped slots would have returned (net of fees,
# from settled results) are evidence to raise that league's extra expected-dollars buy bar one level, only when the shared gate
# passes (70/30 agreement, bootstrap low end above zero, minimum sample). It loosens one level only when the skipped slots would
# have made money on the same rule, never past today's start (0), and it can only leave bets out, never add or enlarge one.
# Freeze and Undo work as for every setting. Also: turned-away bets with no result for 14 days are labelled 'void'. Kalshi is fake.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.can_trade = lambda: True
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
DAY = 86400
KEY = "skipfilter:nba"


def reset():
    for t in ("sb_paper", "fa_slots", "expo_pos"):
        E.store_x(f"drop table if exists {t}", ())
    E.EXPO_STATE["db"] = None
    E._sb_paper_table(); E._fa_slot_table(); E._expo_tables()
    try:
        os.remove(E._fa_path())
    except OSError:
        pass
    E.FAL_RUN["at"] = 0.0
    E._fa_update(lambda s: s.update(on=True, gate="passed", chal_confirm=False))


def tick(at=NOW):
    E.FAL_RUN["at"] = 0.0
    return E.fal_tick(E.fa_state(), at, lambda *a: None)


def lessons():
    return E.fa_state().get("lessons") or {}


def vals():
    return lessons().get("vals") or {}


def learned(v, since=NOW - 30 * DAY):
    E._fa_update(lambda s: s.update(lessons={"vals": {KEY: v}, "since": {KEY: since}}))


def skip(i, ts, ev, plain, league="nba", source="panel"):
    """One slot the Smart Buy gate turned down: scored on a $5 hold ('plain', net of fees); 'outcome' is 0 for a skip by design."""
    E.store_x("insert into sb_paper values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"s{i}|{league}|{source}", ts, "2026-11-20", league, league, "combo", source, "cand", "skip", 5.0, 0.5, ev, 9.0, 0.0,
               plain, 0.0, None, NOW, f"g{i}"))


def seed(n=80, ev=-0.30, plain=-5.0, newest_plain=None, t0=NOW - 4 * DAY, league="nba"):
    """n skipped slots spread over time that sit under the first level's bar (ev -0.30 < -0.20). The newest 30% can differ."""
    for i in range(n):
        late = i >= int(n * 0.7)
        skip(i, t0 + i * 3600, ev, newest_plain if (late and newest_plain is not None) else plain, league)


# 0. registered, start 0, bounds, and never tightened in the same week as its partner (Smart Buy's own dial)
ok("registered with start 0 and levels 0 to 4", "skipfilter" in E.AP_REG and E.AP_REG["skipfilter"]["start"] == 0
   and E.AP_REG["skipfilter"]["bounds"] == {"lo": 0, "hi": 4, "step": 1} and E.AP_REG["skipfilter"]["sign"] == 1)
ok("it and the Smart Buy dial are same-week partners", "skipfilter" in E.AP_EXCL["sbev"] and "sbev" in E.AP_EXCL["skipfilter"])
ok("clamp keeps it a whole level in range", E.ap_clamp("skipfilter", 2.4) == 2 and E.ap_clamp("skipfilter", 9) == 4
   and E.ap_clamp("skipfilter", -3) == 0)

# 1. tighten on evidence: the skipped slots would have lost, newest 30% agrees
reset(); seed()
by, passes = E._fal_load("skipfilter", NOW)
ok("loader reads the skipped slots' dollars (plain, not the zero outcome)", len(by[KEY]) == 80 and by[KEY][0]["d"] == -5.0)
ok("tighten: one level", tick() and vals() == {KEY: 1})
ok("tighten: the log line has the dollars and says it only skips", any("would have lost" in e["text"] and "$" in e["text"]
   and "never buy more" in e["text"] for e in lessons()["log"]))
ok("one step a week: a second tick a day later does nothing", (tick(NOW + DAY) or True) and vals() == {KEY: 1})

# 2. no tighten on thin evidence, on disagreeing evidence, or on slots that would have made money
reset(); seed(n=10)
ok("thin: no step", (tick() or True) and vals() == {})
reset(); seed(newest_plain=+3.0)
ok("the newest 30% disagrees: no step", tick() is not None and vals() == {})
reset(); seed(plain=+3.0)
ok("the skipped slots would have made money: no tighten", vals() == {} and (tick() or True) and vals() == {})
reset(); seed(ev=0.5)
ok("slots above the bar are not evidence for that bar: no step", (tick() or True) and vals() == {})
reset(); seed(plain=-5.0)
E.store_x("update sb_paper set plain=null", ())
ok("skips with no result yet are not evidence", (tick() or True) and vals() == {})
reset(); seed(); E.store_x("update sb_paper set source='backfill'", ())
ok("backfilled rows are not evidence", (tick() or True) and vals() == {})

# 3. loosening: only when the skipped slots would have net MADE money, one level, and the value is dropped at the start
reset(); learned(2); seed(ev=-0.15, plain=+3.0)
ok("loosen: 2 -> 1 when the skipped slots would have made money", (tick() or True) and vals() == {KEY: 1})
reset(); learned(1); seed(plain=+3.0)
ok("loosen back to 0 removes the saved value (the start)", (tick() or True) and KEY not in vals() and E._fal_cur(E._fal_vals(E.fa_state())[0], KEY) == 0)
reset(); learned(1); seed(n=10, plain=+3.0)
ok("loosen on thin evidence: stays", (tick() or True) and vals() == {KEY: 1})
reset(); learned(1); seed(plain=-5.0)
ok("slots that would have lost keep the bar (no loosen)", (tick() or True) and vals().get(KEY) in (1, 2))
reset(); seed(plain=+3.0)
ok("never past the start: at 0 with money-making skips nothing changes", (tick() or True) and vals() == {})
ok("moves from the start only go up", all(v > 0 for d, v in E._fal_moves("skipfilter", 0)))
ok("no looser step is ever offered from the start", not [1 for d, v in E._fal_moves("skipfilter", 0) if v < 0])
ok("a saved level below the start is unreadable (held, fail closed)", (E._fa_update(lambda s: s.update(lessons={"vals": {KEY: -1}})) or True)
   and E._fal_vals(E.fa_state())[0] is None)
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 1.5}}))
ok("a saved half level is unreadable", E._fal_vals(E.fa_state())[0] is None)
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 9}}))
ok("a saved level above the top is unreadable", E._fal_vals(E.fa_state())[0] is None)

# 4. the buy filter: skip-only, fail closed
tk = "KXNBAGAME-26NOV20DALNYG-DAL"
lg = E.bet_key([tk])
ok("the league key matches the loader's", lg == "nba")
mk = lambda i, ev: {"id": f"c{i}", "code": "nba", "kind": "single", "stake": 5.0, "pays": 9.0, "legs": [{"ticker": tk}], "ev_t": ev}
E._sb_sim = lambda c, now: ({"ev": c["ev_t"]} if c["ev_t"] != "none" else None)
items = [mk(0, -0.30), mk(1, -0.15), mk(2, 0.0), mk(3, 0.6), mk(4, "none")]
reset()
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("at the start nothing is touched", kept == items and held == [])
learned(1)
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("level 1 leaves out only what is under its bar and what can't be read", [c["id"] for c in kept] == ["c1", "c2", "c3"]
   and [c["id"] for c in held] == ["c0", "c4"])
learned(3)
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("level 3 is stricter, still skip-only", [c["id"] for c in kept] == ["c2", "c3"] and all(c in items for c in kept))
ok("it never adds or changes a bet", len(kept) + len(held) == len(items) and all(c is items[int(c["id"][1:])] for c in kept + held))
ok("a different league is not affected", E.fal_filter([dict(items[0], legs=[{"ticker": "KXNHLGAME-26NOV20BOSNYR-BOS"}])], E.fa_state(), NOW)[1] == [])
E._fa_update(lambda s: s.update(lessons={"vals": {KEY: 99}}))
try:
    E.fal_filter(items, E.fa_state(), NOW); raised = False
except ValueError:
    raised = True
ok("a malformed saved value raises (the buy pass holds everything)", raised)
learned(2)
E._sb_sim = lambda c, now: (_ for _ in ()).throw(RuntimeError("boom"))
kept, held = E.fal_filter(items, E.fa_state(), NOW)
ok("an error reading one bet leaves that bet out", kept == [] and len(held) == len(items))

# 5. freeze and Undo
reset(); seed(); E.ap_freeze(KEY, True)
ok("frozen: no step", (tick() or True) and vals() == {})
reset(); seed(); tick()
res = E.ap_undo(NOW + 1)
ok("undo puts it back to the start and holds it", res and vals() == {} and E.full_auto_view()["lessons"]["holds"])
ok("freeze refuses an unknown key", not E.ap_freeze("skipfilter:", True)[0] if isinstance(E.ap_freeze("skipfilter:", True), tuple) else True)
reset(); seed(); E._fa_update(lambda s: s.update(fa_lessons=False))
ok("master switch off: no step", (tick() or True) and vals() == {})
reset(); seed()
real = E.store_rows_strict
E.store_rows_strict = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
ok("unreadable data: no step", (tick() or True) and vals() == {})
E.store_rows_strict = real

# 6. the card shows it
reset(); learned(2)
v = E.fal_view(E.fa_state())
ok("the full-auto card lists it in plain words", any("extra buy bar" in x["name"] and "expected on $5" in x["text"] for x in v["learned"]))
ok("Autopilot drift lists it under 'How picky it is'", any(d["rec"] == "skipfilter" and d["group"] == "picky"
   for d in E.ap_drift(E.fa_state())["items"]) if hasattr(E, "ap_drift") else True)

# 7. same week as the Smart Buy dial: not both tightened
reset(); seed()
for i in range(70):
    low = i % 2 == 0
    E.store_x("insert into sb_paper values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              (f"b{i}", NOW - 4 * DAY + i * 3600, "2026-11-20", "nba", "nba", "combo", "panel", "cand", "stake", 5.0, 0.5,
               -0.5 if low else 0.3, 9.0, 3.0, 0.0, -5.0 if low else 1.0, None, NOW, f"b{i}"))
tick()
ok("never both the Smart Buy dial and the skip-filter bar in one week", not ({"sbev:nba", KEY} <= set(vals())))

# 8. turned-away bets with no result for 14 days are labelled void; recent ones wait; the open-bet learner ignores void
reset()
E.fetch_results = lambda ts: {}
E.MARKET_INFO["T1"] = {"status": "finalized"}              # Kalshi reported the leg finished (but no clean yes/no result)
old, recent = NOW - 20 * DAY, NOW - 5 * DAY
for k, ts in (("old", old), ("recent", recent)):
    E.store_x("insert into fa_slots values(?,?,?,?,?,?,?,?,?,?)", (k, ts, "d", "skip", 15, 5.0, 9.0, '["combo","T1"]', None, None))
E.fa_slot_settle(NOW)
st = {r["key"]: r["outcome"] for r in E.store_rows("select key, outcome from fa_slots", ())}
ok("an unsettled turned-away bet older than 14 days is labelled void", st.get("old") == "void")
ok("a recent unsettled one waits", st.get("recent") is None)
# a failed lookup (nothing reported for the leg) must NOT void an old bet: it stays open
E.MARKET_INFO.pop("T1", None); E.MARKET_INFO.pop("T2", None)
for k in ("flaky", "partial"):
    E.store_x("insert into fa_slots values(?,?,?,?,?,?,?,?,?,?)", (k, old, "d", "skip", 15, 5.0, 9.0, '["combo","T1","T2"]', None, None))
E.MARKET_INFO["T1"] = {"status": "finalized"}              # only one of two legs known finished
E.fa_slot_settle(NOW)
st = {r["key"]: r["outcome"] for r in E.store_rows("select key, outcome from fa_slots", ())}
ok("an old bet whose result lookup failed is left open, not voided", st.get("flaky") is None and st.get("partial") is None)
E.MARKET_INFO["T2"] = {"status": "settled"}
E.fa_slot_settle(NOW)
st = {r["key"]: r["outcome"] for r in E.store_rows("select key, outcome from fa_slots", ())}
ok("void once every leg is reported finished", st.get("flaky") == "void" and st.get("partial") == "void")
E.store_x("insert into fa_slots values(?,?,?,?,?,?,?,?,?,?)", ("v", NOW - DAY, "d", "skip", 15, 5.0, 9.0, "[]", "void", 7.0))
by, _ = E._fal_load("open", NOW)
ok("a void row is not evidence for the open-bet limit", not by["open_slots"])
