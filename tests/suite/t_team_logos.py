# CHECK: group=engine
"""Team logos (display only): the logo address ESPN already sends in the scoreboard / game summary is passed on to the page as
`logo` / `opp_logo` on the score row, `sc.logo` / `sc.opp_logo` on a leg and `logo` on a game-page team. `_logo_url` lets through
only an https ESPN CDN image with a plain path (never http, another host, a query, a script scheme), prefers the large 'default'
variant over dark or small ones, and never raises. No request is made for a logo and nothing money-related reads it."""
import os, json, copy, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
FX = json.load(open("fixtures/espn_game_detail.json"))
GOOD = "https://a.espncdn.com/i/teamlogos/nfl/500/ind.png"
GOOD2 = "https://a.espncdn.com/i/teamlogos/nfl/500/hou.png"

# ---- the validator
L = E._logo_url
ok("an ESPN CDN logo passes", L({"logo": GOOD}) == GOOD)
ok("the default large variant beats the dark and small ones", L({"logos": [
    {"href": "https://a.espncdn.com/i/teamlogos/nfl/500-dark/ind.png", "rel": ["full", "dark"]},
    {"href": "https://a.espncdn.com/i/teamlogos/nfl/500/scoreboard/ind.png", "rel": ["full", "scoreboard"]},
    {"href": GOOD, "rel": ["full", "default"]}], "logo": "https://a.espncdn.com/i/teamlogos/nfl/500/other.png"}) == GOOD)
ok("with no logos list the plain logo is used", L({"logos": [], "logo": GOOD}) == GOOD)
ok("a dark-only list falls back to the plain logo", L({"logos": [{"href": GOOD2, "rel": ["full", "dark", "default"]}], "logo": GOOD}) == GOOD)
bad = ["http://a.espncdn.com/i/x.png", "https://evil.example/i/x.png", "https://a.espncdn.com.evil.example/i/x.png",
       "https://a.espncdn.com/i/x.png?x=1", "https://a.espncdn.com/i/x.png#f", "javascript:alert(1)", "//a.espncdn.com/i/x.png",
       "https://a.espncdn.com/i/x y.png", "https://a.espncdn.com/i/x.png\"onerror=\"1", "https://a.espncdn.com/i/x.gif", "https://user@a.espncdn.com/i/x.png",
       "https://a.espncdn.com/" + "a" * 300 + ".png", "", None, 5, ["x"]]
ok("every odd address is refused", all(L({"logo": b}) == "" for b in bad), [b for b in bad if L({"logo": b})])
ok("a non-dict or a malformed logos list never raises", L(None) == "" and L("x") == "" and L({"logos": "oops"}) == "" and L({"logos": [None, 3, {"rel": 4}]}) == "")

# ---- the score row carries both sides' logos, from the scoreboard the app already reads
class Resp:
    def __init__(self, body, code=200): self.body, self.status_code, self.ok, self.headers = body, code, code < 400, {}
    def json(self): return self.body
class Net:
    RequestException = E._requests.RequestException
    def __init__(self): self.calls = []
    def get(self, url, params=None, headers=None, **kw):
        self.calls.append(url)
        if "/summary" in url:
            return Resp(copy.deepcopy(SUM))
        if "/scoreboard" in url:
            return Resp(copy.deepcopy(SB))
        return Resp({"events": []})
SB, SUM = copy.deepcopy(FX["scoreboard"]), copy.deepcopy(FX["summary"])
cs = SB["events"][0]["competitions"][0]["competitors"]
cs[0]["team"]["logo"], cs[1]["team"]["logo"] = GOOD, "http://tracker.example/x.png"
for c in SUM["header"]["competitions"][0]["competitors"]:
    c["team"]["logos"] = [{"href": GOOD, "rel": ["full", "default"]}]
net = Net(); E.requests = net
E.set_league("nfl")
by = E.fetch_scores(max_age=0, code="nfl")
rows = [r for v in by.values() for r in v]
a = next((r for r in rows if r["abbr"] == cs[0]["team"]["abbreviation"]), {})
b = next((r for r in rows if r["abbr"] == cs[1]["team"]["abbreviation"]), {})
ok("a score row carries its own logo and the opponent's", a.get("logo") == GOOD and a.get("opp_logo") == "", a)
ok("a refused address (another host, http) is an empty string on the other side", b.get("logo") == "" and b.get("opp_logo") == GOOD, b)
ok("reading logos made no extra request (only the scoreboard)", all("/scoreboard" in u for u in net.calls) and not any("espncdn" in u for u in net.calls), net.calls)
d = E.game_detail("401873066", "nfl", max_age=0)
bd = d.get("board") or {}
ok("the game page's board carries each team's logo", (bd.get("home") or {}).get("logo") == GOOD and (bd.get("away") or {}).get("logo") == GOOD, bd)
