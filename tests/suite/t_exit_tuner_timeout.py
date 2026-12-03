# CHECK: group=engine
"""The weekly exit tuner (knob_tune) must finish on a big pile of settled bets without running out of its clock.

Root cause this guards: the judging replay recomputed the same fixed facts (a ticker's sport, the played share of a score
line, a pick's swing weight) for every recorded price, every bet and every trial setting, millions of times, so a few
hundred bets overran the 60 s clock ("ran out of time") and the tuner never stepped. The facts are now worked out once.
Wall time is flaky on a loaded machine, so the test counts the repeated work instead (it fails on the old code, which
makes millions of calls), and also checks that the cached price reads give byte-for-byte the same paths as the old read
and that a cut-short run still fails closed (no step). The health card says 'stuck' only while the run stays unfinished."""
import os, tempfile, json, random, time, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.KNOBS_FILE = os.path.join(E.HERE, "combo_knobs.json")
E.LH_FILE = os.path.join(E.HERE, "combo_learnhealth.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

NOW = time.time()
rnd = random.Random(7)
NB, NG, TPG = 40, 20, 60                                  # 40 settled bets over 20 games, 60 recorded prices a side
E._panel_table()
games, rows = [], []
for g in range(NG):
    kick = NOW - 55 * 86400 + g * (50 * 86400 / NG)
    tk = ["KXNBAGAME-TT%d-A%d" % (g, s) for s in (0, 1)]
    games.append((kick, tk))
    for t in tk:
        p = 0.5
        for i in range(TPG):
            p = min(0.99, max(0.01, p + rnd.uniform(-.03, .03)))
            rows.append((kick + i * 20, t, p, "in", "A 10-10 B Q2 5:00"))
with E._SLOCK:
    E.STORE["db"].executemany("insert into ticks(ts, ticker, chance, state, score) values(?, ?, ?, ?, ?)", rows)
    E.STORE["db"].commit()
items = []
for i in range(NB):
    legs = [{"ticker": rnd.choice(tk), "p": 0.5} for _, tk in rnd.sample(games, 3)]
    first = min(next(g[0] for g in games if l["ticker"] in g[1]) for l in legs)
    items.append({"id": "tt%d" % i, "kind": "combo", "stake": 5.0, "pays": 40.0, "kick": first, "legs": legs,
                  "result": "lost", "pl": -5.0})
E.store_x("insert into panel(day, mode, ts, status, body) values(?, ?, ?, ?, ?)", ("tt", "real", NOW - 3600, "x", json.dumps({"items": items})))

# ---- the real path: knob_tune over the fixture, counting the repeated work
calls = {"sport": 0}
real_sport = E.ticker_sport


def counted(t):
    calls["sport"] += 1
    return real_sport(t)


E.ticker_sport = counted
t0 = time.monotonic()
E.knob_tune(NOW, force=True, budget=300.0)
secs = time.monotonic() - t0
E.ticker_sport = real_sport
run = E.knob_state().get("run") or {}
ok("a real knob_tune over the big fixture finishes (done, no 'ran out of time')", run.get("done") is True and not run.get("why"))
ok("it judged the leagues it read (%s groups)" % run.get("groups"), (run.get("groups") or 0) >= 1)
ok("the sport of a ticker is looked up a bounded number of times (%d; the old code made over a million)" % calls["sport"],
   calls["sport"] < 100000)
ok("it did not need to escalate the clock (level 0)", run.get("lvl", 0) == 0)
print("INFO secs=%.1f sport_calls=%d" % (secs, calls["sport"]))

# ---- the cached price read gives the same paths as the plain read
items2 = E._knob_rows(NOW, time.monotonic() + 300)
cache = E._tick_cache(items)
c0 = {"legs": items[0]["legs"], "kick": items[0]["kick"], "live": False}
ok("cached _paths == plain _paths", E._paths(c0, cache) == E._paths(c0))
ok("cached _sl_paths == plain _sl_paths", E._sl_paths(c0, cache) == E._sl_paths(c0))
ok("the shared price copy stays small (row cap 150k-200k)", 150000 <= E.TICK_CACHE_ROWS <= 200000)
ok("_knob_rows still returns rows", isinstance(items2, dict) and bool(items2.get("replay")))

# ---- the played-share memo is the same answer as the raw parse
same = True
for code in ("nba", "nfl", "", "nhl"):
    for txt in ("A 10-10 B Q2 5:00", "A 54-60 B Q3 5:42", "End Q1", "Final", "", None, "garbage"):
        same = same and E._sl_played(code, txt) == E._sl_played_raw(code, txt) and E._sl_played(code, txt) == E._sl_played_raw(code, txt)
ok("_sl_played (memo) == _sl_played_raw", same)

# ---- a cut-short run fails closed: no step, a plain reason, and the retry clock stays
E.save_json(E.KNOBS_FILE, {})
r = E.knob_tune(NOW, force=True, budget=0.0)
st = E.knob_state()
run = st.get("run") or {}
ok("a run with no time left is cut short, not done", run.get("done") is False and "ran out of time" in str(run.get("why")))
ok("a cut-short run changed no group (fails closed)", not (st.get("groups") or {}))

# ---- health card: 'stuck' only after it persists a day and a half, and it clears the moment a real run finishes
DAY = 86400


def scan(now, state):
    iss, st = E.learner_health_scan(now, state)
    return {x["key"]: x for x in iss}, st


E.LH_CACHE.update(at=0.0, v=None)
by, hs = scan(NOW, E.learner_health_state())
ok("right after a cut-short run the card is not yet 'stuck'", "exit_tuner" not in by)
by, hs = scan(NOW + 2 * DAY, hs)
ok("still cut short two days later: flagged stuck, in plain words",
   "exit_tuner" in by and "stuck" in by["exit_tuner"]["text"] and "ran out of time" in by["exit_tuner"]["text"])
ok("the note says which stage ran out (here: reading the bets)", "reading the settled bets" in by["exit_tuner"]["text"])
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW, "done": False, "why": "ran out of time; the rest waits a day"}})
ok("a run cut short while judging says 'judging', not 'reading'",
   "judging" in E._lh_knob(NOW)["note"] and "reading" not in E._lh_knob(NOW)["note"])
E.save_json(E.KNOBS_FILE, {"run": {"at": NOW, "done": False, "why": "ran out of time reading the settled bets; tries again in a day"}})
E.knob_tune(NOW + 2 * DAY, force=True, budget=300.0)
run = E.knob_state().get("run") or {}
ok("the next real run finishes", run.get("done") is True)
by, hs = scan(NOW + 2 * DAY, hs)
ok("so the stuck flag clears and is not claimed any more", "exit_tuner" not in by and "exit_tuner" not in hs.get("bad", {}))
