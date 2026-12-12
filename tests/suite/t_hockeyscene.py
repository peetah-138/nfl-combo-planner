# CHECK: group=engine
"""Live rink scene facts (display only, NHL only): _parse_hockey_scene turns ESPN's NHL summary into who is on the power
play, the 5v4/5v3 label and the penalty clock, and says nothing when the penalty list cannot explain it. The network is
faked; the header comes from fixtures/espn_hockey_scene.json (a real live summary, trimmed)."""
import os, json, copy, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
FX = json.load(open("fixtures/espn_hockey_scene.json"))
comps = FX["header"]["competitions"][0]["competitors"]
HOME = next(c for c in comps if c["homeAway"] == "home")["team"]["id"]
AWAY = next(c for c in comps if c["homeAway"] == "away")["team"]["id"]


def game(remain="10:00", period=1, plays=(), state="in"):
    d = copy.deepcopy(FX)
    st = d["header"]["competitions"][0]["status"]
    st["displayClock"], st["period"] = remain, period
    st["type"]["state"] = state
    d["plays"] = list(plays)
    return d


def play(el, tid, strength=None, period=1, pen=None, goal=False, ptype="Minor"):
    p = {"type": {"text": "Play"}, "period": {"number": period}, "clock": {"displayValue": el}, "team": {"id": tid}, "scoringPlay": goal}
    if strength:
        p["strength"] = {"abbreviation": strength}
    if pen:
        p["type"] = {"text": "Hooking", "penaltyMinutes": str(pen), "penaltyType": ptype}
    return p


P = E._parse_hockey_scene
# elapsed 10:00 in a 20:00 period = remaining 10:00
g = game("10:00", 1, [play("8:30", HOME, None, pen=2), play("9:50", AWAY, "power-play")])
r = P(g); pp = r["pp"]
ok("home penalty, away strength power-play -> away on the power play, 5v4", pp and pp["side"] == "away" and pp["men"] == "5v4", r)
ok("the countdown is a game-clock value: minor from 8:30 ends 10:30 elapsed = 9:30 remaining", pp and pp["ends_at"] == 570, pp)
g = game("10:00", 1, [play("8:30", HOME, None, pen=2), play("9:50", HOME, "short-handed")])
ok("the short-handed side's own play names the other side", P(g)["pp"]["side"] == "away")
g = game("10:00", 1, [play("9:50", AWAY, "even-strength")])
ok("even strength means no power play", P(g)["pp"] is None)
g = game("10:00", 1, [play("7:00", HOME, None, pen=5, ptype="Major"), play("7:00", AWAY, "power-play", pen=5, ptype="Major"), play("9:50", AWAY, "power-play")])
r = P(g)
ok("offsetting fighting majors: no man count and no timer, even with a power-play tag", (r["pp"] is None) or (r["pp"]["men"] is None and r["pp"]["ends_at"] is None), r)
g = game("10:00", 1, [play("8:30", HOME, None, pen=2), play("9:00", AWAY, None, pen=2), play("9:50", AWAY, "power-play")])
ok("minors on both sides: no timer", P(g)["pp"]["men"] is None)
g = game("10:00", 1, [play("8:30", HOME, None, pen=2), play("9:00", AWAY, "power-play", goal=True), play("9:50", AWAY, "power-play")])
ok("a power-play goal ended the minor: no timer", P(g)["pp"]["men"] is None)
g = game("10:00", 1, [play("8:30", HOME, None, pen=2), play("9:00", HOME, None, pen=2), play("9:50", AWAY, "power-play")])
ok("two overlapping minors on one side -> 5v3", P(g)["pp"]["men"] == "5v3")
g = game("2:00", 4, [play("1:00", HOME, None, pen=2, period=4), play("2:50", AWAY, "power-play", period=4)])
ok("overtime: power play shown, no man count (3v3)", P(g)["pp"] and P(g)["pp"]["men"] is None)
g = game("10:00", 1, [play("3:00", AWAY, "power-play")])
ok("a stale last play (over 90 game-seconds old) is not trusted", P(g)["pp"] is None)
g = game("10:00", 2, [play("19:00", AWAY, "power-play", period=1)])
ok("last play from the previous period is not trusted", P(g)["pp"] is None)
ok("game not in progress -> empty", P(game(state="post")) == {})
ok("malformed -> empty", P({}) == {} and P({"header": 5}) == {} and P(None) == {})
g = game("10:00", 1, [play("2:00", HOME, "even-strength", goal=True), play("9:50", AWAY, "even-strength", goal=True)])
r = P(g)
ok("goal count and who scored last are reported", r["goals"] == 2 and r["last_goal"] == "away", r)

class Resp:
    def __init__(self, body, code=200): self.body, self.status_code, self.ok = body, code, code < 400
    def json(self): return self.body
calls = []
def fake(url, params=None, timeout=None):
    calls.append(url); return Resp(g)
E.requests.get = fake
E.HOCKEY_SCENE.clear(); calls.clear()
a = E.hockey_scene("123456", "nhl"); b = E.hockey_scene("123456", "nhl")
ok("hockey_scene fetches once and caches", len(calls) == 1 and a == b)
ok("non-NHL league and bad ids never reach ESPN", E.hockey_scene("123", "nfl") == {} and E.hockey_scene("../x", "nhl") == {} and len(calls) == 1)
def boom(*a, **k): raise E.requests.RequestException("down")
E.requests.get = boom; E.HOCKEY_SCENE.clear()
ok("a feed outage gives an empty scene, not an error", E.hockey_scene("999", "nhl") == {})
