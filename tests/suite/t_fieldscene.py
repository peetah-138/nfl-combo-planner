# CHECK: group=engine
"""Soccer pitch and baseball diamond scene facts (display only): _soccer_scene and _baseball_scene read ONLY the ESPN scoreboard row
the live loop already fetches. Counts come only from the row's own fields and are None when missing; fetch_scores adds the scene to
a live row without making any extra network call. The network is faked."""
import os, copy, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))

TEAMS = [{"id": "11", "homeAway": "home", "score": "2", "team": {"id": "11", "displayName": "Home FC", "abbreviation": "HOM"}},
         {"id": "22", "homeAway": "away", "score": "1", "team": {"id": "22", "displayName": "Away United", "abbreviation": "AWY"}}]
def det(kind, tid, clock="12'", **kw):
    d = {"type": {"text": kind}, "clock": {"displayValue": clock}, "team": {"id": tid}}
    d.update(kw); return d
S = E._soccer_scene
st = {"displayClock": "67'", "period": 2}; typ = {"name": "STATUS_SECOND_HALF", "state": "in"}
comp = {"details": [det("Goal", "11", scoringPlay=True), det("Yellow Card", "22", yellowCard=True), det("Red Card", "22", "55'", redCard=True),
                    det("Goal", "22", "60'", scoringPlay=True, penaltyKick=True)]}
r = S(comp, TEAMS, st, typ)
ok("clock and teams", r["minute"] == 67 and r["extra"] == 0 and r["home"] == "HOM" and r["away"] == "AWY" and not r["ht"], r)
ok("goal and card counts come from the details list", r["goals"] == 2 and r["reds"] == {"home": 0, "away": 1} and r["yellows"] == {"home": 0, "away": 1}, r)
ok("last moment is the newest goal or red card, with its side", r["last"]["kind"] == "goal" and r["last"]["side"] == "away" and r["last"]["pen"], r["last"])
ok("a red card that is also a yellow is not double counted as a yellow", S({"details": [det("Red Card", "11", yellowCard=True, redCard=True)]}, TEAMS, st, typ)["yellows"]["home"] == 0)
r = S({"details": [det("Own Goal", "11", scoringPlay=True, ownGoal=True)]}, TEAMS, st, typ)
ok("an own goal counts but names no side", r["goals"] == 1 and r["last"]["side"] is None and r["last"]["own"], r)
r = S({}, TEAMS, st, typ)
ok("no details list: clock only, no counts guessed", r["minute"] == 67 and r["goals"] is None and r["reds"] is None and r["last"] is None, r)
r = S({}, TEAMS, {"displayClock": "90'+4'", "period": 2}, typ)
ok("stoppage time", r["minute"] == 90 and r["extra"] == 4, r)
ok("halftime has no minute but still a scene", S({}, TEAMS, {"displayClock": "45'", "period": 1}, {"name": "STATUS_HALFTIME"})["ht"] is True)
ok("no clock and not halftime: no scene", S({}, TEAMS, {"displayClock": "", "period": 1}, typ) == {})
ok("one team missing a side: no scene", S({}, [dict(TEAMS[0]), {"id": "2", "team": {}}], st, typ) == {})
ok("junk never raises", S(None, None, None, None) == {} and S({"details": [5, None, "x"]}, TEAMS, st, typ)["goals"] == 0)

B = E._baseball_scene
bt = [{"homeAway": "home", "score": "3", "team": {"abbreviation": "NYY"}}, {"homeAway": "away", "score": "2", "team": {"abbreviation": "BOS"}}]
bst = {"period": 7}; btyp = {"shortDetail": "Bot 7th", "state": "in"}
r = B({}, bt, bst, btyp, {"onFirst": True, "onSecond": False, "onThird": True, "outs": 2, "balls": 3, "strikes": 1})
ok("bases, outs, count, inning, half", r["bases"] == [True, False, True] and r["outs"] == 2 and r["balls"] == 3 and r["strikes"] == 1 and r["inning"] == 7 and r["half"] == "bot" and r["runs"] == 5, r)
r = B({}, bt, bst, {"shortDetail": "Top 7th"}, {})
ok("no situation keys: bases and count are None, not empty", r["bases"] is None and r["outs"] is None and r["balls"] is None and r["half"] == "top", r)
r = B({}, bt, bst, {"shortDetail": "Mid 7th"}, {"outs": 9, "balls": 4, "strikes": 3, "onFirst": 1})
ok("out-of-range counts are dropped; a truthy base is on", r["outs"] is None and r["balls"] is None and r["strikes"] is None and r["bases"] == [True, False, False], r)
ok("no inning: no scene", B({}, bt, {}, {"shortDetail": "Delayed"}, {}) == {})
ok("junk never raises", B(None, None, None, None, None) == {})

# fetch_scores: the scene rides on the row, and nothing extra is fetched
class Resp:
    def __init__(self, body): self.body, self.status_code, self.ok = body, 200, True
    def json(self): return self.body
calls = []
ev = {"id": "9001", "date": "2026-12-12T15:00Z", "status": {"displayClock": "67'", "period": 2, "type": {"state": "in", "name": "STATUS_SECOND_HALF"}},
      "competitions": [dict(comp, competitors=TEAMS, status={"displayClock": "67'", "period": 2, "type": {"state": "in", "name": "STATUS_SECOND_HALF"}})]}
def fake(url, params=None, timeout=None):
    calls.append(url); return Resp({"events": [ev] if "eng.1" in url else []})
E.requests.get = fake
E.SCORES_BY.pop("soccer", None)
by = E.fetch_scores(0, "soccer")
row = (by.get("Home FC") or [{}])[0]
ok("the live row carries the scene, for both teams' rows", row.get("scene", {}).get("minute") == 67 and by["Away United"][0]["scene"]["goals"] == 2, row.get("scene"))
ok("no new network call: one scoreboard read per league path, nothing else", len(calls) == 7 and all(u.endswith("/scoreboard") for u in calls), calls)
ev["competitions"][0]["status"]["type"]["state"] = "post"
E.SCORES_BY.pop("soccer", None)
ok("a finished game carries no scene", "scene" not in E.fetch_scores(0, "soccer")["Home FC"][0])
