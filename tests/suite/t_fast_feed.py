# CHECK: group=engine
# Fast feed spring (#1215, MONEY timing only): late, close and held games get scores and order books read faster; nothing else changes
#  A  the kill switch `fast_score_off`: default on, tri-state, registered everywhere
#  B  the cadence maths: monotonic (later / closer / held is never slower), never under the floor, never slower than the old pace, off = old pace
#  C  back-off after failures (doubling from the old pace, capped), jitter bounds, budget cap
#  D  the lanes: a 429 keeps the last good board, one shared book read, no read when nothing is hot or the switch is off
#  E  the main loop wake keeps its minimum gap; the freshness/age floors were not loosened (source checks)
#  F  mutants (each must be caught)
import os, re, json, time, importlib.util, tempfile, traceback
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    E.LV_FLAGS.clear()
    return p


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def g(mins_left, me=20, opp=20, code="nfl", state="in", detail="Q4 5:00"):
    total = E.PERIOD_MIN[code] * E.SPORTS[code]["periods"]
    return {"state": state, "frac": mins_left / total, "me": me, "opp": opp, "sport": code, "detail": detail, "game": "g1"}


def A():
    settings(); ok("A1 default: the fast feed is on", E.fast_feed_on() is True and E.CFG.get("fast_score_off") is False)
    settings({"fast_score_off": True}); ok("A2 True = off", E.fast_feed_on() is False)
    settings({"fast_score_off": "junk"}); ok("A3 junk = off", E.fast_feed_on() is False)
    settings("not json"); ok("A4 unreadable settings = off", E.fast_feed_on() is False)
    settings({"fast_score_off": False}); ok("A5 a clean False = on", E.fast_feed_on() is True)
    ok("A6 in SHARED_KEYS and WATCHER_SYNCED", "fast_score_off" in E.SHARED_KEYS and "fast_score_off" in E.WATCHER_SYNCED)
    ok("A7 registered in the watcher (synced list and the web app's list)", len(re.findall(r'"fast_score_off"', WAT)) >= 2)
    ok("A8 a toggle on the phone settings page and a switch on the desktop page", "fast_score_off" in SET and 'switch("fast_score_off"' in ENG)


def B():
    settings()
    lv = lambda m, **k: E.ff_level(g(m), **k)
    ok("B1 an early game is level 0", lv(40) == 0)
    ok("B2 last 5 minutes, close: level 2", lv(4.5) == 2)
    ok("B3 last minute, close: level 3", lv(0.8) == 3)
    ok("B4 overtime, close: level 3", E.ff_level(g(5, detail="OT 3:00")) == 3)
    ok("B5 end of the first half (2 min before halftime) counts as late", lv(31) >= 1 and lv(33) == 0)
    ok("B6 a blowout in the last 5 minutes is only level 1 at most", E.ff_level(g(4.5, me=50, opp=10)) <= 1 and E.ff_level(g(0.5, me=50, opp=10)) <= 1)
    ok("B7 holding something early is level 1", lv(40, held=True) == 1)
    ok("B8 held + late + close is level 3", lv(4.5, held=True) == 3)
    ok("B9 a game that is not live is level 0 even if held", E.ff_level(g(4.5, state="pre"), held=True) == 0 and E.ff_level(None) == 0)
    seq = [E.ff_level(g(m)) for m in (40, 20, 10, 6, 4.9, 3, 1.5, 0.9, 0.2)]
    ok("B10 monotonic: later in the game is never a lower level", all(a <= b for a, b in zip(seq, seq[1:])), seq)
    ok("B11 closer is never a lower level", all(E.ff_level(g(3, me=20 + d)) <= E.ff_level(g(3, me=20 + d - 1)) for d in range(1, 30)))
    ok("B12 held is never a lower level", all(E.ff_level(g(m), held=True) >= E.ff_level(g(m)) for m in (40, 10, 4, 0.5)))
    ivs = [E.ff_interval(l, 10.0) for l in (0, 1, 2, 3)]
    ok("B13 interval: 10 s normal, then faster each level", ivs[0] == 10.0 and all(a >= b for a, b in zip(ivs, ivs[1:])) and ivs[1] < 10.0, ivs)
    ok("B14 never faster than the floor, for any level and pace", all(E.ff_interval(l, n) >= min(n, E.FF_FLOOR_S) and E.ff_interval(l, n) >= E.FF_FLOOR_S or n <= E.FF_FLOOR_S for l in range(0, 6) for n in (1, 2.5, 5, 8, 45)))
    ok("B15 never slower than the old pace", all(E.ff_interval(l, n) <= n for l in range(0, 6) for n in (1, 2.5, 3, 5, 8, 45)))
    ok("B16 a pace already at or under the floor is left alone", E.ff_interval(3, 2.0) == 2.0)
    settings({"fast_score_off": True})
    E.FF["hot"] = (0.0, {})
    ok("B17 kill switch: no league is hot", E.ff_hot(force=True) == {})
    ok("B18 kill switch: the age is the old one", E.ff_scores_age("nfl", 45) == 45 and E.ff_game_level("KXNFLGAME-26DEC01KCBUF-KC") == 0)
    settings()


def C():
    ok("C1 no failures = no back-off", E.ff_backoff(0, 10) == 0)
    bo = [E.ff_backoff(n, 8.0) for n in range(1, 8)]
    ok("C2 back-off starts at the OLD pace, doubles, and is capped", bo[0] == 8.0 and bo[1] == 16.0 and bo[2] == 32.0 and max(bo) == E.FF_BACKOFF_MAX, bo)
    ok("C3 back-off never faster than the old pace", all(b >= 8.0 for b in bo))
    ok("C4 jitter stays within the share and never under the floor",
       all(max(E.ff_interval(2, 10.0) * (1 - E.FF_JITTER), E.FF_FLOOR_S) - 1e-9 <= E.ff_jitter(E.ff_interval(2, 10.0), r) <= E.ff_interval(2, 10.0) * (1 + E.FF_JITTER) + 1e-9 for r in (0, 0.25, 0.5, 0.75, 1)))
    ok("C5 jitter at the floor never dips under it", all(E.ff_jitter(E.FF_FLOOR_S, r) >= E.FF_FLOOR_S - 1e-9 for r in (0, 0.5, 1)))
    now = 1000.0
    E.FF["calls"]["score"] = []
    n = 0
    while E.ff_budget_ok("score", now) and n < 500:
        E.ff_budget_note("score", now); n += 1
    ok("C6 the per-minute cap stops further fast reads", n == E.FF_CAPS["score"] and not E.ff_budget_ok("score", now))
    ok("C7 the cap frees up a minute later", E.ff_budget_ok("score", now + 61))
    E.FF["calls"]["score"] = []


HOT3 = {"level": 3, "games": {"g1": 3}, "tickers": {}, "held": set()}


def cas_ok():
    """True when a board that changed between the read and the 429 restore check is left alone (compare-and-set)."""
    older = {"at": time.time() - 30, "by": {"Y": [g(4)]}}
    newer = {"at": time.time() + 5, "by": {"X": [dict(g(4), game="g1")]}}

    class Swap(dict):
        n = 0
        def get(self, k, d=None):                              # the 3rd read of the board (the compare-and-set check) finds another thread's newer board
            self.n += 1
            if self.n == 3:
                self[k] = newer
            return dict.get(self, k, d)
    real_sb, real_fetch = E.SCORES_BY, E.fetch_scores
    try:
        sw = Swap(); sw["nfl"] = older; E.SCORES_BY = sw

        def f429(max_age=None, code=None):
            E.SCORES_TLS.ok = False
            dict.__setitem__(sw, code, {"at": time.time(), "by": {}})
        E.fetch_scores = f429; E.FF["next"].clear(); E.FF["fails"].clear()
        E.ff_scores_step("nfl", HOT3, 40000.0)
        return dict.get(sw, "nfl") is newer
    finally:
        E.SCORES_BY, E.fetch_scores = real_sb, real_fetch


def scores_ok():
    """True when a 429 on the on-screen league puts SCORES back with the restored board."""
    older = {"at": time.time() - 30, "by": {"Y": [g(4)]}}
    real_sb, real_fetch, real_lc, real_sc = E.SCORES_BY, E.fetch_scores, E.LEAGUE["code"], dict(E.SCORES)
    try:
        E.SCORES_BY.clear(); E.SCORES_BY["nfl"] = older; E.FF["next"].clear(); E.FF["fails"].clear()
        E.LEAGUE["code"] = "nfl"; E.SCORES.update(at=123.0, by_team={"keep": 1})

        def f429b(max_age=None, code=None):
            E.SCORES_TLS.ok = False
            E.SCORES_BY[code] = {"at": time.time(), "by": {}}
            E.SCORES.update(at=time.time(), by_team={})
        E.fetch_scores = f429b
        E.ff_scores_step("nfl", HOT3, 41000.0)
        return E.SCORES_BY["nfl"] is older and E.SCORES.get("by_team") == older["by"] and E.SCORES.get("at") == older["at"]
    finally:
        E.SCORES_BY, E.fetch_scores, E.LEAGUE["code"] = real_sb, real_fetch, real_lc
        E.SCORES.clear(); E.SCORES.update(real_sc); E.SCORES_BY.clear()


def backup_ok():
    """True when the backup machine keeps the old age even though a game is hot."""
    settings(); E.FF["fails"].clear(); rh, rb = E.ff_hot, E.ROLE_BACKUP
    E.ff_hot = lambda *a, **k: {"nfl": {"level": 3}}
    try:
        E.ROLE_BACKUP = True
        return E.ff_scores_age("nfl", 8) == 8
    finally:
        E.ff_hot, E.ROLE_BACKUP = rh, rb


def cas_probe():
    ok("D18 the 429 restore is compare-and-set: a board that changed after the read is left alone", cas_ok())
    ok("D19 the on-screen league's SCORES is restored with the board", scores_ok())
    ok("D20 the backup machine keeps the old age even when a game is hot", backup_ok())
    settings(); E.FF["fails"].clear(); rh, rb = E.ff_hot, E.ROLE_BACKUP
    E.ff_hot = lambda *a, **k: {"nfl": {"level": 3}}
    try:
        E.ROLE_BACKUP = False
        ok("D20b a normal machine does speed up a hot league (sanity)", E.ff_scores_age("nfl", 8) < 8)
    finally:
        E.ff_hot, E.ROLE_BACKUP = rh, rb


def D():
    settings()
    code = "nfl"
    E.SCORES_BY.clear(); E.FF["fails"].clear(); E.FF["next"].clear(); E.FF["calls"]["score"] = []
    good = {"at": time.time() - 30, "by": {"Kansas City Chiefs": [dict(g(4), game="g1")]}}
    E.SCORES_BY[code] = good
    calls = []
    real_fetch = E.fetch_scores

    def f429(max_age=None, code=None):                       # what the real one does on a 429: saves an empty board, flags not-ok
        calls.append(max_age)
        E.SCORES_TLS.ok = False
        E.SCORES_BY[code] = {"at": time.time(), "by": {}}
        return {}
    E.fetch_scores = f429
    h = {"level": 3, "games": {"g1": 3}, "tickers": {}, "held": set()}
    try:
        used = E.ff_scores_step(code, h, 5000.0)
        ok("D1 a hot league is read, with an explicit age of 0", used and calls == [0])
        ok("D2 a 429 keeps the last good board and its honest age", E.SCORES_BY[code]["by"] and E.SCORES_BY[code]["at"] == good["at"])
        ok("D3 a 429 starts a back-off (counted as a failure)", E.FF["fails"].get(("score", code)) == 1)
        ok("D4 not read again straight away (the next time is later than the old pace)", E.FF["next"][("score", code)] - 5000.0 >= 10.0 or not E.ff_due("score", code, 2.5, 8.0, 5001.0))
        ok("D5 not due a second later", E.ff_scores_step(code, h, 5001.0) is False and len(calls) == 1)
    finally:
        E.fetch_scores = real_fetch
    E.FF["fails"].clear(); E.FF["next"].clear()
    settings({"fast_score_off": True}); E.FF["hot"] = (0.0, {})
    ok("D6 kill switch: one tick sends no reads", E.ff_tick(6000.0) == 0)
    settings(); E.SCORES_BY.clear(); E.FF["hot"] = (0.0, {})
    ok("D7 nothing hot: one tick sends no reads", E.ff_tick(7000.0) == 0)
    # one shared book read for all hot tickers
    seen = []
    real_b = E.books_batch
    E.books_batch = lambda tks, timeout=10: (seen.append(list(tks)), set(tks))[1]
    E.FF["next"].clear(); E.FF["calls"]["book"] = []
    try:
        hot = {"nfl": {"level": 3, "games": {"g1": 3}, "tickers": {"T-A": 3, "T-B": 2}, "held": {"g1"}},
               "nba": {"level": 2, "games": {"g2": 2}, "tickers": {"T-C": 2, "T-A": 1}, "held": set()}}
        ok("D8 books: one read goes out", E.ff_books_step(hot, 9000.0) is True and len(seen) == 1)
        ok("D9 books: each ticker once, shared across leagues", sorted(seen[0]) == ["T-A", "T-B", "T-C"])
        ok("D10 books: not read again inside the interval", E.ff_books_step(hot, 9000.5) is False and len(seen) == 1)
    finally:
        E.books_batch = real_b
    E.FF["next"].clear(); E.FF["fails"].clear(); E.FF["calls"]["book"] = []
    # call-site checks: budget, cooldown, back-off
    E.FF["next"].clear(); E.FF["fails"].clear(); E.FF["calls"]["score"] = [time.time()] * E.FF_CAPS["score"]
    calls2 = []
    E.fetch_scores = lambda max_age=None, code=None: calls2.append(1)
    try:
        h2 = {"level": 3, "games": {"g1": 3}, "tickers": {}, "held": set()}
        ok("D12 scores: over the budget, no read goes out", E.ff_scores_step("nfl", h2, time.time()) is False and calls2 == [])
    finally:
        E.fetch_scores = real_fetch
    E.FF["calls"]["score"] = []; E.FF["next"].clear()
    E.FF["calls"]["book"] = [time.time()] * E.FF_CAPS["book"]
    seen2 = []
    E.books_batch = lambda tks, timeout=10: (seen2.append(1), set(tks))[1]
    hot2 = {"nfl": {"level": 3, "games": {}, "tickers": {"T-A": 3, "T-B": 3}, "held": set()}}
    try:
        ok("D13 books: over the budget, no read goes out", E.ff_books_step(hot2, time.time()) is False and seen2 == [])
        E.FF["calls"]["book"] = []; E.FF["next"].clear()
        real_cd = E.acct_cooldown_left
        E.acct_cooldown_left = lambda now=None: 30.0
        ok("D14 books: stands down while Kalshi has the account on cooldown", E.ff_books_step(hot2, time.time()) is False and seen2 == [])
        E.acct_cooldown_left = real_cd
    finally:
        E.books_batch = real_b
    E.FF["calls"]["book"] = []; E.FF["next"].clear()
    E.FF["fails"][("score", "nfl")] = 2; now3 = 20000.0
    ok("D15 due: the back-off sets the next time at least the doubled old pace away", E.ff_due("score", "nfl", 2.5, 8.0, now3) and E.FF["next"][("score", "nfl")] - now3 >= 16.0)
    E.FF["fails"].clear(); E.FF["next"].clear()
    ok("D16 age: after many failures never slower than the old age", all(E.ff_scores_age("nfl", 8) <= 8 for _ in [E.FF["fails"].__setitem__(("score", "nfl"), n) for n in (1, 2, 3, 6)]))
    E.FF["fails"].clear()
    # compare-and-set: a newer good board written meanwhile is never clobbered
    newer = {"at": time.time() + 5, "by": {"X": [dict(g(4), game="g1")]}}
    def f429b(max_age=None, code=None):
        E.SCORES_TLS.ok = False
        E.SCORES_BY[code] = {"at": time.time(), "by": {}}
        E.SCORES_BY[code] = newer                 # another thread wrote a good board meanwhile
        return {}
    E.SCORES_BY["nfl"] = {"at": time.time() - 30, "by": {"Y": [g(4)]}}; E.fetch_scores = f429b
    try:
        E.ff_scores_step("nfl", {"level": 3, "games": {"g1": 3}, "tickers": {}, "held": set()}, 30000.0)
        ok("D17 a 429 restore never clobbers a newer good board", E.SCORES_BY["nfl"] is newer)
    finally:
        E.fetch_scores = real_fetch
    E.FF["fails"].clear(); E.FF["next"].clear(); E.SCORES_BY.clear()
    cas_probe()
    E.FF["fails"].clear(); E.FF["next"].clear(); E.SCORES_BY.clear()
    settings(); E.SCORES_BY["nfl"] = {"at": time.time(), "by": {"Kansas City Chiefs": [dict(g(0.5), game="g9")]}}
    hot = E.ff_hot(force=True)
    ok("D11 a late, close live game makes its league hot (level 3)", hot.get("nfl", {}).get("level") == 3, hot)
    E.SCORES_BY.clear(); E.FF["hot"] = (0.0, {})


def Ef():
    ok("E1 the loop wake: with the switch off it is a plain sleep", "if not fast_feed_on():\n        time.sleep(wait)" in ENG)
    t0 = time.time()
    settings(); E.FF["wake"].set()
    E.ff_wait(5.0, time.time())
    dt = time.time() - t0
    ok("E2 a wake ends the pause early but never under the minimum gap", E.FF_PASS_GAP - 0.2 <= dt < 5.0, round(dt, 2))
    t0 = time.time(); E.FF["wake"].set()                     # a wake that arrived during a 10 s pass: the pause that follows still keeps the gap
    E.ff_wait(10.0, time.time() - 10.0)
    dt = time.time() - t0
    ok("E2b long pass: still at least the 3 s gap after the pass ended", dt >= E.FF_PASS_GAP - 0.2 and dt < 5, round(dt, 2))
    ok("E3 FF_PASS_GAP is no shorter than the old 3 s floor", E.FF_PASS_GAP >= 3.0)
    ok("E4 the watcher still floors its loop at 3 s", "E.ff_wait(max(3, every" in WAT)
    ok("E5 the fast lane starts only on the main machine, not the backup", re.search(r"if not backup:\n\s+E\.ff_start\(\)", WAT) is not None)
    ok("E6 explicit ages are untouched: only a default age comes through the spring", "ff_scores_age(code, SCORES_MAX_AGE) if max_age is None else max_age" in ENG)
    ok("E7 the web app's pacer asks only for a default age", "age = A.ff_scores_age(c, age)" in WAT and re.search(r"if max_age is not None:.{0,200}return _orig_fetch_scores", WAT, re.S) is not None)
    ok("E8 the staleness and floor constants were not loosened", E.SCORES_MAX_AGE == 45 and "FF_FLOOR_S = 2.5" in ENG)
    ok("E9 the fast lane never reads the Kalshi display feed into trading", "kalshi_score" not in func_src("ff_scores_step") and "KLIVE" not in func_src("ff_hot"))


def srcmut(name, old, new, probe_ok):
    """Break a function's source once (old must appear once), run `probe_ok` (True = behaves correctly), restore."""
    real = getattr(E, name); m = mutated(name, old, new)
    if m is None:
        return None
    setattr(E, name, m)
    try:
        return not probe_ok()
    except Exception:
        return True
    finally:
        setattr(E, name, real)


def F2():
    settings(); E.FF["fails"].clear(); E.FF["next"].clear()
    def sc_budget():
        E.FF["next"].clear(); E.FF["calls"]["score"] = [time.time()] * E.FF_CAPS["score"]; n = []
        rf = E.fetch_scores; E.fetch_scores = lambda max_age=None, code=None: n.append(1)
        try:
            E.ff_scores_step("nfl", {"level": 3, "games": {}, "tickers": {}, "held": set()}, time.time())
        finally:
            E.fetch_scores = rf; E.FF["calls"]["score"] = []
        return not n
    def bk(cool, full):
        def run():
            E.FF["next"].clear(); E.FF["calls"]["book"] = [time.time()] * E.FF_CAPS["book"] if full else []; n = []
            rb, rc = E.books_batch, E.acct_cooldown_left
            E.books_batch = lambda tks, timeout=10: (n.append(1), set(tks))[1]; E.acct_cooldown_left = lambda now=None: 30.0 if cool else 0.0
            try:
                E.ff_books_step({"nfl": {"level": 3, "games": {}, "tickers": {"A": 3, "B": 3}, "held": set()}}, time.time())
            finally:
                E.books_batch, E.acct_cooldown_left = rb, rc; E.FF["calls"]["book"] = []
            return not n
        return run
    def due_bo():
        E.FF["next"].clear(); E.FF["fails"][("score", "nfl")] = 2
        E.ff_due("score", "nfl", 2.5, 8.0, 100.0)
        E.FF["fails"].clear()
        return E.FF["next"][("score", "nfl")] - 100.0 >= 16.0
    def age_cap():
        E.FF["fails"][("score", "nfl")] = 6
        E.ff_hot = lambda *a, **k: {"nfl": {"level": 3}}
        try:
            return E.ff_scores_age("nfl", 8) <= 8
        finally:
            E.FF["fails"].clear()
    hot_real = E.ff_hot
    for tag, name, old, new, pr in (
        ("F16 CAS check removed", "ff_scores_step", " and SCORES_BY.get(code) is after", "", lambda: cas_ok()),
        ("F17 SCORES restore removed", "ff_scores_step", "SCORES.update(at=before.get(\"at\", 0), by_team=before.get(\"by\"))", "pass", lambda: scores_ok()),
        ("F18 backup machine check removed", "ff_scores_age", "if ROLE_BACKUP or not fast_feed_on():", "if not fast_feed_on():", lambda: backup_ok()),
        ("F11 M1 remove the score budget check", "ff_scores_step", "if not ff_budget_ok(\"score\", now):", "if False:", sc_budget),
        ("F12 M2 remove the book budget check", "ff_books_step", "if not ff_budget_ok(\"book\", now):", "if False:", bk(False, True)),
        ("F13 M5 remove the account cooldown stand-down", "ff_books_step", "if acct_cooldown_left() > 0:", "if False:", bk(True, False)),
        ("F14 M9 ignore the back-off in ff_due", "ff_due", "max(interval, ff_backoff(FF[\"fails\"].get((kind, key), 0), normal))", "interval", due_bo),
        ("F15 age cap never slower than old", "ff_scores_age", "return min(base, max(age,", "return (max(age,", age_cap),
    ):
        r = srcmut(name, old.replace('\\"', '"'), new, pr); E.ff_hot = hot_real
        ok(tag + " is caught", r is True) if r is not None else ok(tag + " (mutant applies)", False, "pattern not found")
    settings(); E.FF["calls"]["score"] = []; E.FF["calls"]["book"] = []; E.FF["fails"].clear(); E.FF["next"].clear()


def F():
    settings()
    cases = [
        ("F1 held, late and close is the top level", "ff_level", "if tl >= 2 or held:", "if tl >= 2:", lambda: E.ff_level(g(4.5), held=True) == 3),
        ("F2 floor", "ff_interval", "max(FF_FLOOR_S, FF_LEVEL_S.get(min(int(level), 3), normal))", "FF_LEVEL_S.get(min(int(level), 3), normal) / 4", lambda: E.ff_interval(3, 10.0) >= E.FF_FLOOR_S),
        ("F3 never slower than old", "ff_interval", "return min(normal, max(", "return (max(", lambda: E.ff_interval(1, 3.0) <= 3.0),
        ("F4 back-off doubles", "ff_backoff", "2 ** (fails - 1)", "1", lambda: E.ff_backoff(3, 8.0) == 32.0),
        ("F5 back-off starts from the old pace", "ff_backoff", "max(normal, 1.0)", "1.0", lambda: E.ff_backoff(1, 8.0) == 8.0),
        ("F6 kill switch restores the old pace", "ff_scores_age", "if ROLE_BACKUP or not fast_feed_on():", "if ROLE_BACKUP or False:",
         lambda: (settings({"fast_score_off": True}), setattr(E, "ff_hot", lambda *a, **k: {"nfl": {"level": 3}}))[0] is not None and E.ff_scores_age("nfl", 45) == 45),
        ("F7 budget cap", "ff_budget_ok", "< FF_CAPS[kind]", "< 10 ** 6", lambda: (E.FF["calls"].__setitem__("score", [time.time()] * E.FF_CAPS["score"]), E.ff_budget_ok("score"))[1] is False),
        ("F8 off = no hot games", "ff_hot", "    if not fast_feed_on():\n        return {}", "    if False:\n        return {}", lambda: (settings({"fast_score_off": True}), E.FF.__setitem__("hot", (0.0, {})), E.SCORES_BY.__setitem__("nfl", {"at": time.time(), "by": {"Kansas City Chiefs": [dict(g(0.5), game="g9")]}}), E.ff_hot(force=True) == {})[3]),
        ("F9 blowout is not close", "ff_close", "<= sw", "<= 10 ** 6", lambda: E.ff_close({"sport": "nfl", "me": 50, "opp": 0}) is False),
    ]
    for tag, name, old, new, probe in cases:
        real = getattr(E, name)
        m = mutated(name, old, new)
        if m is None:
            ok(tag + " (mutant applies)", False, "pattern not found"); continue
        settings(); E.FF["calls"]["score"] = []
        hot_real = E.ff_hot
        setattr(E, name, m)
        try:
            caught = not probe()
        except Exception:
            caught = True
        finally:
            setattr(E, name, real); E.ff_hot = hot_real
        ok(tag + " is caught", caught)
    settings(); E.FF["calls"]["score"] = []
    ok("F10 the real functions still pass (sanity)", E.ff_interval(3, 10.0) >= E.FF_FLOOR_S and E.ff_backoff(3, 8.0) == 32.0)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ef), ("F", F), ("F2", F2)):
    section(nm, fn)
