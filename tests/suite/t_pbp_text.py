# CHECK: group=engine
"""Text play-by-play for basketball and hockey game pages. Display only: parser on trimmed real ESPN summaries, odd/empty inputs,
the fetch gate and cache, the tab spec, and escaping of server text in the page code. No money path is touched."""
import os, json, copy, subprocess, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c, info=None: print(("PASS " if c else "FAIL ") + n + ("" if c or info is None else f"  ({info})"))
FX = json.load(open("fixtures/espn_pbp.json"))

nba = E._parse_game_plays(copy.deepcopy(FX["nba"]), "nba")
ok("nba: newest play first, capped list with a total", nba["plays"][0]["t"] == "End of Game" and nba["n"] <= 51 and len(nba["plays"]) <= E.PBP_MAX)
ok("nba: substitutions are dropped", not any("enters the game" in p["t"] for p in nba["plays"]))
ft = [p for p in nba["plays"] if "free throw" in p["t"]]
ok("nba: free throws are marked ft and scoring ones carry s=1", ft and all(p["k"] == "ft" for p in ft) and any(p["s"] == 1 for p in ft))
fl = [p for p in nba["plays"] if "foul" in p["t"].lower()]
ok("nba: fouls are marked", fl and all(p["k"] == "foul" for p in fl))
ok("nba: team abbreviations, period label and clock", any(p["tm"] == "BOS" for p in nba["plays"]) and nba["plays"][0]["p"] == "Q4")
ok("nba: scores are ints", all(isinstance(p["a"], int) and isinstance(p["h"], int) for p in nba["plays"]))
cb = E._parse_game_plays(copy.deepcopy(FX["ncaamb"]), "ncaamb")
ok("college: halves are H1/H2 and foul text is marked", cb["plays"][0]["p"] == "H2" and any(p["k"] == "foul" for p in cb["plays"]))
nh = E._parse_game_plays(copy.deepcopy(FX["nhl"]), "nhl")
ok("nhl: plays kept, periods are P1", len(nh["plays"]) == nh["n"] and nh["plays"][0]["p"] == "P1" and nh["plays"][0]["t"])
ok("period labels incl. overtime", E._pbp_period("nba", "basketball", 5, "OT") == "OT" and E._pbp_period("nba", "basketball", 6, "") == "2OT"
   and E._pbp_period("ncaamb", "basketball", 3, "") == "OT" and E._pbp_period("nhl", "hockey", 4, "") == "OT" and E._pbp_period("nhl", "hockey", 5, "") == "SO")
# odd and empty inputs never raise
odd = [None, [], "x", 5, {}, {"plays": None}, {"plays": "no"}, {"plays": [None, 3, "a", {}, {"text": ""}, {"text": "ok", "period": "x", "clock": 5, "awayScore": "7", "team": 4, "type": []}]},
       {"header": 1, "plays": [{"text": "hello", "scoringPlay": "yes"}]}]
res = []
for d in odd:
    try:
        res.append(E._parse_game_plays(d, "nba"))
    except Exception as err:
        res.append(err)
ok("odd inputs never raise", not any(isinstance(r, Exception) for r in res), res)
ok("not-a-dict gives {} and an empty list gives an empty play list", E._parse_game_plays(None, "nba") == {} and E._parse_game_plays({"plays": []}, "nba") == {"plays": [], "n": 0})
last = res[-2]["plays"][0]
ok("a half-formed play still shows its text with safe defaults", last["t"] == "ok" and last["a"] is None and last["tm"] == "" and last["c"] == "")
ok("scoringPlay must be exactly true", res[-1]["plays"][0]["s"] == 0)
ok("long text is clipped", len(E._parse_game_plays({"plays": [{"text": "x" * 900}]}, "nba")["plays"][0]["t"]) == 200)
ok("football and soccer are not handled here", E.pbp_kind("nfl") is None and E.pbp_kind("soccer") is None and E._parse_game_plays(FX["nba"], "nfl") == {}
   and E.pbp_kind("nba") == "basketball" and E.pbp_kind("nhl") == "hockey" and E.pbp_kind("ncaamb") == "basketball")


class Resp:
    def __init__(self, body, code=200):
        self.body, self.status_code, self.ok = body, code, code < 400

    def json(self):
        return self.body


class Net:
    RequestException = E._requests.RequestException

    def __init__(self):
        self.calls, self.mode = [], "ok"

    def get(self, url, params=None, **kw):
        self.calls.append((url, params))
        if self.mode == "boom":
            raise E._requests.RequestException("down")
        return Resp(copy.deepcopy(FX["nba"]))


net = Net(); E.requests = net
ok("a bad id or a non-pbp league never reaches the network", E.game_plays("abc", "nba") == {} and E.game_plays("123", "nfl") == {} and E.game_plays("", "nba") == {} and not net.calls)
g = E.game_plays("999001", "nba")
ok("game_plays fetches the summary once and caches it", g["plays"] and E.game_plays("999001", "nba") == g and len(net.calls) == 1 and "basketball/nba/summary" in net.calls[0][0])
net.mode = "boom"; E.GAME_PLAYS["999001"] = (E.GAME_PLAYS["999001"][0] - 60, g)
ok("a feed failure keeps the last good copy", E.game_plays("999001", "nba") == g)
ok("a feed failure with nothing cached is {}", E.game_plays("999002", "nba") == {})
src = open("wahome/engine.py").read()
body = src[src.index("def game_plays"):src.index("GAME_WARM = {")]
import re
ok("no money path is touched by the play-by-play fetch", not re.search(r"place_|_order|sell_|buy_|wp_hist|STORE|kalshi", re.sub(r'""".*?"""', "", body, flags=re.S)))

# the page code: tab spec and escaping, run in node with a tiny stub
SPA = os.path.join(os.environ.get("REPO", "../.."), "watcher", "spa")
js = open(SPA + "/game_tabs.js").read()
gj = open(SPA + "/game.js").read()
ok("tab spec: basketball and hockey have the tab, football keeps its own", all(f"{k}:PBP_TABS" in js for k in ("nba", "ncaamb", "ncaawb", "nhl")) and "nfl:FOOTBALL_TABS" in js)


def grab(src, name):
    i = src.index("function " + name + "(")
    j, depth = src.index("{", i), 0
    for n in range(j, len(src)):
        depth += src[n] == "{"; depth -= src[n] == "}"
        if depth == 0:
            return src[i:n + 1]


code = "const esc=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'}[c]));\n" + \
    "\n".join(grab(js, f) for f in ("bpData", "bpHas", "bpRow", "bpHtml")) + "\n" + grab(gj, "lastPlayLine") + "\n" + """
const evil={plays:[{p:'Q1',c:'1:00',t:'<img src=x onerror=alert(1)> "q"',tm:'<b>',a:1,h:2,k:'ft',s:1}],n:1};
const out=[bpHas({pbp:evil}),bpHas({pbp:{plays:[]}}),bpHas({}),bpHas({pbp:null}),bpHtml({pbp:{plays:[]}}),bpRow(evil.plays[0]),lastPlayLine({pbp:evil}),lastPlayLine({}),lastPlayLine({pbp:{plays:[]}}),bpHtml({pbp:{plays:[{t:'a'}],n:5}})];
console.log(JSON.stringify(out));"""
r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
try:
    o = json.loads(r.stdout)
except ValueError:
    o = None
ok("page code runs", o is not None, r.stderr[:300])
if o:
    ok("tab shows with an empty list, hides with no answer", o[0] is True and o[1] is True and o[2] is False and o[3] is False)
    ok("empty list says there is no play-by-play yet", "No play-by-play yet" in o[4])
    ok("server text is escaped, never raw markup", "<img" not in o[5] and "&lt;img" in o[5] and "&lt;b&gt;" in o[5] and "<img" not in o[6] and "&lt;img" in o[6])
    ok("scoring free throw rows carry both marks", 'class="bp sc ft"' in o[5])
    ok("no last-play line without plays", o[7] == "" and o[8] == "")
    ok("a capped list says so", "latest 1 plays" in o[9])
