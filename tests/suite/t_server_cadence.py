# CHECK: group=engine
"""Faster server cadence (display only): exact constants, the score pacer's ceiling and back-off, the tick throttle, and
that no trading age was touched. No network."""
import os, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
src = open(os.path.join(REPO, "watcher/combo_watcher.py")).read()
spec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "watcher/combo_watcher.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)

ok("live snapshot 5s fast / 30s slow", (W.LIVE_FAST_SECS, W.LIVE_SLOW_SECS) == (5, 30))
ok("score cache 5s fast / 30s slow", (W.SCORES_FAST_SECS, W.SCORES_SLOW_SECS) == (5, 30))
ok("score floor 4s, backoff 8s, max 60s, 2 fails, 36 per minute, tick gap 2s",
   (W.SCORES_FLOOR_SECS, W.SCORES_BACKOFF_SECS, W.SCORES_BACKOFF_MAX_SECS, W.SCORES_FAIL_LIMIT,
    W.SCORES_CALLS_PER_MIN_CAP, W.LIVE_TICK_MIN_GAP_SECS) == (4, 8, 60, 2, 36, 2))
ok("engine loop score age left at 8 and guard ages untouched", "E.SCORES_MAX_AGE = 8 " in src)

t = [1000.0]
P = W.ScorePacer(clock=lambda: t[0])
ok("healthy: 5s live, 30s idle", P.max_age(True, 'a') == 5 and P.max_age(False, 'a') == 30)
P.note(False, 'a')
ok("one failure: no change", P.max_age(True, 'a') == 5 and P.backoff_age('a') == 0)
P.note(False, 'a')
ok("two failures: back to 8s", P.max_age(True, 'a') == 8 and P.backoff_age('a') == 8)
P.note(False, 'a'); ok("third failure: 16s", P.max_age(True, 'a') == 16)
P.note(False, 'a'); ok("fourth failure: 32s", P.max_age(True, 'a') == 32)
P.note(False, 'a'); P.note(False, 'a'); ok("capped at 60s", P.max_age(True, 'a') == 60)
P.note(True, 'a')
ok("a good read resets to 5s", P.max_age(True, 'a') == 5 and P.backoff_age('a') == 0)

for _ in range(W.SCORES_CALLS_PER_MIN_CAP):
    ok_now = P.allow(); P.record_call()
ok("cap: 36 reads allowed, 37th refused", ok_now and not P.allow())
t[0] += 61
ok("cap clears after a minute", P.allow())

T = W.TickGate(clock=lambda: t[0])
a = T.ready(); t[0] += 1; b = T.ready(); t[0] += 1.5; c = T.ready()
ok("tick: first out, 1s later held, 2.5s later out", a and not b and c)

# review nits: idle never shortens, backoff is per league, exceptions are not retried
Q = W.ScorePacer(clock=lambda: t[0])
for _ in range(2): Q.note(False, "nba")
ok("idle board in backoff stays 30s, never 8s", Q.max_age(False, "nba") == 30 and Q.max_age(True, "nba") == 8)
for _ in range(5): Q.note(False, "nba")
ok("idle board deep in backoff goes to 60s", Q.max_age(False, "nba") == 60)
ok("other league unaffected", Q.max_age(True, "nhl") == 5 and Q.backoff_age("nhl") == 0)
Q.note(True, "nhl")
ok("good read in another league does not reset the failing one", Q.fails["nba"] == 7 and Q.max_age(True, "nba") == 60)
Q.note(True, "nba")
ok("the failing league's own good read resets it", Q.max_age(True, "nba") == 5)
ok("wrapper serves cache on exception, no second read", "return got[\"by\"]" in src and src.count("_orig_fetch_scores(") == 3 and "except Exception:\n            PACER.note(False, c)" in src)
ok("explicit max_age (trading guards) bypasses the pacer ceiling and back-off", "if max_age is not None:" in src and "return _orig_fetch_scores(max_age=max_age, code=code)" in src and src.index("if max_age is not None:    # an explicit age") < src.index("PACER.allow()"))

# (#694) a 429 saves an empty board with a fresh timestamp: the pacer must still count it as a bad read
eng_spec = importlib.util.spec_from_file_location("ENG", os.path.join(REPO, "nfl_combo_planner.py"))
ENG = importlib.util.module_from_spec(eng_spec); eng_spec.loader.exec_module(ENG)
class _R:
    def __init__(s, code, js=None): s.status_code, s.ok, s._js = code, code < 400, js or {}
    def json(s): return s._js
_code = next(c for c, v in ENG.SPORTS.items() if v.get("espn") and not v.get("feed"))
_orig_get = ENG.requests.get
ENG.requests.get = lambda *a, **k: _R(429)
ENG.SCORES_BY.pop(_code, None)
by429 = ENG.fetch_scores(max_age=0, code=_code)
ok("engine: a 429 read saves an empty board but flags the read bad",
   by429 == {} and ENG.SCORES_BY[_code]["by"] == {} and ENG.SCORES_TLS.ok is False)
ENG.requests.get = lambda *a, **k: _R(503)
ENG.fetch_scores(max_age=0, code=_code)
ok("engine: a 5xx read is bad", ENG.SCORES_TLS.ok is False)
for _st in (404, 400):
    ENG.requests.get = lambda *a, _st=_st, **k: _R(_st)
    ENG.fetch_scores(max_age=0, code=_code)
    ok(f"engine: a persistent {_st} is not a back-off reason", ENG.SCORES_TLS.ok is True)
ENG.requests.get = lambda *a, **k: _R(200, {"events": []})
ENG.fetch_scores(max_age=0, code=_code)
ok("engine: a 200 with no games flags the read good", ENG.SCORES_TLS.ok is True)
import threading as _t
_res = []
def _other():
    ENG.requests.get = lambda *a, **k: _R(429); ENG.fetch_scores(max_age=0, code=_code); _res.append(ENG.SCORES_TLS.ok)
ENG.requests.get = lambda *a, **k: _R(200, {"events": []}); ENG.fetch_scores(max_age=0, code=_code)
_th = _t.Thread(target=_other); _th.start(); _th.join()
ok("engine: another thread's bad read does not overwrite this thread's flag", _res == [False] and ENG.SCORES_TLS.ok is True)
ENG.requests.get = _orig_get

R_ = W.ScorePacer(clock=lambda: t[0])
before = {"at": 0, "by": {}}                        # nothing cached; a 429 then lands as an empty board, fresh timestamp
for i in range(2):                                  # the 1,0,1,0 pattern from the issue: empty-to-empty reads, both 429
    after = {"at": 1000.0 + i, "by": {}}
    R_.note(W.score_read_good(before, after, {}, answered_ok=False), "nba")
    before = after
ok("two 429s in a row now reach the fail limit and back off to 8s",
   R_.fails["nba"] == 2 and R_.max_age(True, "nba") == W.SCORES_BACKOFF_SECS)
for i in range(4):
    after = {"at": 1002.0 + i, "by": {}}
    R_.note(W.score_read_good(before, after, {}, answered_ok=False), "nba"); before = after
ok("further 429s double the age up to the 60s cap", R_.max_age(True, "nba") == W.SCORES_BACKOFF_MAX_SECS)
ok("a real 200 empty board (no games) is still a good read",
   W.score_read_good({"at": 1, "by": {}}, {"at": 2, "by": {}}, {}, answered_ok=True))
ok("a 200 board with games is good and resets", W.score_read_good({"at": 1, "by": {}}, {"at": 2, "by": {"x": [1]}}, {"x": [1]}))
ok("an unmoved timestamp is still bad even when answered ok", not W.score_read_good({"at": 5, "by": {}}, {"at": 5, "by": {}}, {}, True))
ok("wrapper feeds the engine's SCORES_OK flag to the pacer", 'score_read_good(got, now_got, by, getattr(A.SCORES_TLS, "ok", True))' in src)
ok("max_age reads still bypass the pacer before any SCORES_OK or pacer bookkeeping",
   src.index("return _orig_fetch_scores(max_age=max_age, code=code)") < src.index('getattr(A.SCORES_TLS, "ok", True)')
   and src.index("return _orig_fetch_scores(max_age=max_age, code=code)") < src.index("PACER.allow()")
   and src.count("_orig_fetch_scores(") == 3)
