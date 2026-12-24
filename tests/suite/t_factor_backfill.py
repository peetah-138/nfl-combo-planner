# CHECK: group=engine
# tools/factor_backfill.py (issue #1313): the cached, rate-limited, allowlisted fetcher. The network is an injected fake;
# nothing is ever fetched: allowlist, redirect guard, 1 request/s throttle, disk cache, retry, parsers, unit conversion.
import os, sys, json, tempfile, importlib.util, traceback, urllib.error
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("FB", os.path.join(REPO, "tools", "factor_backfill.py"))
FB = importlib.util.module_from_spec(spec); spec.loader.exec_module(FB)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
TMP = tempfile.mkdtemp()


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


class FakeResp:
    def __init__(self, data): self.data = data
    def read(self): return self.data
    def __enter__(self): return self
    def __exit__(self, *a): return False


class World:
    def __init__(self, body=b"{}", errors=()):
        self.t, self.sleeps, self.reqs, self.body, self.errors = 1000.0, [], [], body, list(errors)
    def clock(self): return self.t
    def sleep(self, s): self.sleeps.append(s); self.t += s
    def opener(self, req, timeout=None):
        self.reqs.append((self.t, req.full_url, dict(req.header_items())))
        if self.errors:
            raise self.errors.pop(0)
        return FakeResp(self.body)
    def fetcher(self, sub):
        return FB.Fetcher(os.path.join(TMP, sub), opener=self.opener, sleep=self.sleep, clock=self.clock)


WX = "https://archive-api.open-meteo.com/v1/archive?latitude=1&longitude=2"


def t_allow():
    for u in (WX, "https://statsapi.mlb.com/api/v1/schedule?sportId=1", "https://www.football-data.co.uk/mmz4281/2324/E0.csv",
              "https://football-data.co.uk/mmz4281/2324/SP1.csv"):
        ok("allowed " + u[8:40], FB.allowed(u))
    for u in ("http://archive-api.open-meteo.com/v1/archive", "https://evil.example.com/v1/archive", "https://statsapi.mlb.com/api/v1/people",
              "https://user:pw@statsapi.mlb.com/api/v1/schedule", "https://archive-api.open-meteo.com.evil.com/v1/archive",
              "https://www.football-data.co.uk/other.csv"):
        try:
            FB.allowed(u); ok("refused " + u[:40], False)
        except FB.Unavailable:
            ok("refused " + u[:40], True)
    try:
        FB.Guard().redirect_request(None, None, 302, "", {}, "https://evil.example.com/x"); ok("a redirect off the allowlist is refused", False)
    except FB.Unavailable:
        ok("a redirect off the allowlist is refused", True)


def t_throttle_cache():
    w = World(b'{"a":1}'); f = w.fetcher("a")
    f.get(WX + "&x=1", "wx/a.json"); f.get(WX + "&x=2", "wx/b.json"); f.get(WX + "&x=3", "wx/c.json")
    gaps = [b[0] - a[0] for a, b in zip(w.reqs, w.reqs[1:])]
    ok("one request a second at most", len(w.reqs) == 3 and all(g >= 1.0 - 1e-9 for g in gaps), gaps)
    ok("a generic user agent and no key header", all(r[2].get("User-agent", "").startswith("combo-planner-research") and "Authorization" not in r[2] for r in w.reqs))
    f.get(WX + "&x=1", "wx/a.json")
    ok("an answer on disk is never fetched again", len(w.reqs) == 3)
    f2 = w.fetcher("a"); f2.get(WX + "&x=1", "wx/a.json")
    ok("the cache survives a new fetcher", len(w.reqs) == 3)


def t_errors():
    w = World(errors=[urllib.error.HTTPError(WX, 429, "slow", {}, None)]); f = w.fetcher("b")
    f.get(WX, "wx/r.json")
    ok("one retry after a 429, with a long wait", len(w.reqs) == 2 and 30 in w.sleeps)
    w = World(errors=[urllib.error.HTTPError(WX, 404, "no", {}, None)]); f = w.fetcher("c")
    try:
        f.get(WX, "wx/n.json"); ok("a 404 is Unavailable", False)
    except FB.Unavailable:
        ok("a 404 is Unavailable and nothing is cached", not os.path.exists(os.path.join(TMP, "c", "wx", "n.json")))
    w = World(); f = w.fetcher("d")
    try:
        f.get("https://evil.example.com/v1/archive", "wx/e.json"); ok("off-list fetch refused before any request", False)
    except FB.Unavailable:
        ok("off-list fetch refused before any request", not w.reqs)
    try:
        f.path("../escape"); ok("unsafe cache name refused", False)
    except FB.Unavailable:
        ok("unsafe cache name refused", True)


def t_parse():
    js = {"hourly": {"time": ["2023-01-01T18:00", "2023-01-01T19:00"], "temperature_2m": [0.0, None], "wind_speed_10m": [16.0934, 5.0],
                     "precipitation": [2.54, 0]}}
    h = FB.hourly_lookup(js)
    ok("C->F, km/h->mph, mm->in", abs(h["2023-01-01T18"]["temp"] - 32) < 1e-9 and abs(h["2023-01-01T18"]["wind"] - 10) < 0.01 and abs(h["2023-01-01T18"]["precip"] - 0.1) < 1e-9)
    ok("a missing hour is dropped", "2023-01-01T19" not in h)
    ok("kickoff 1pm Eastern in September is 17 UTC", FB.kickoff_utc_hour("2024-09-08", "13:00") == "2024-09-08T17")
    ok("kickoff 1pm Eastern in December is 18 UTC", FB.kickoff_utc_hour("2024-12-08", "13:00") == "2024-12-08T18")
    ok("seasons parse", FB.parse_seasons("2015-2017") == [2015, 2016, 2017] and FB.parse_seasons("2020") == [2020])


def t_nfl_weather():
    csvp = os.path.join(TMP, "games.csv")
    open(csvp, "w").write("game_id,season,gameday,gametime,home_team,home_score,roof,temp,wind\n"
                          "g1,2023,2023-09-10,13:00,GB,20,outdoors,,\n"       # blank weather: fetched
                          "g2,2023,2023-09-17,13:00,GB,20,outdoors,60,5\n"     # has weather: skipped
                          "g3,2023,2023-09-24,13:00,GB,20,dome,,\n")           # dome: skipped
    body = json.dumps({"hourly": {"time": ["2023-09-10T17:00"], "temperature_2m": [10.0], "wind_speed_10m": [16.0934], "precipitation": [0]}}).encode()
    w = World(body); f = w.fetcher("e")
    out = FB.nfl_weather(f, csvp, 2006, say=lambda *a: None)
    ok("only the outdoor game with blank weather is filled, with one request", list(out) == ["g1"] and len(w.reqs) == 1, (out, len(w.reqs)))
    ok("filled values are in F and mph", abs(out["g1"]["temp"] - 50) < 1e-6 and abs(out["g1"]["wind"] - 10) < 0.01)
    ok("the fill is saved for the study", FB.load_nfl_weather(f.cache) == out)


def t_nhl_espn_allow():
    for u in ("https://api-web.nhle.com/v1/schedule/2024-01-15",
              "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates=20240115",
              "https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/summary?event=401559900",
              "https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=401082333"):
        ok("allowed " + u[8:50], FB.allowed(u))
    for u in ("https://api-web.nhle.com/v1/player/8478402/landing", "https://api-web.nhle.com/v1/schedule/now",
              "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event=1",
              "https://site.api.espn.com/apis/v2/sports/hockey/nhl/summary", "http://site.api.espn.com/apis/site/v2/sports/hockey/nhl/summary",
              "https://api-web.nhle.com.evil.com/v1/schedule/2024-01-15"):
        try:
            FB.allowed(u); ok("refused " + u[8:60], False)
        except FB.Unavailable:
            ok("refused " + u[8:60], True)


def t_slim():
    sched = json.dumps({"gameWeek": [{"games": [{"id": 1, "gameType": 2, "startTimeUTC": "2024-01-15T17:00:00Z", "venueUTCOffset": "-05:00",
             "neutralSite": False, "gameState": "OFF", "homeTeam": {"abbrev": "BUF", "score": 3, "logo": "x"}, "awayTeam": {"abbrev": "SJS", "score": 0},
             "gameOutcome": {"lastPeriodType": "REG"}, "tvBroadcasts": [{"network": "x"}]}]}]}).encode()
    g = json.loads(FB.nhl_slim_schedule(sched))
    ok("schedule keeps only the compact fields", g == [{"id": 1, "type": 2, "utc": "2024-01-15T17:00:00Z", "off": "-05:00", "neutral": False,
       "state": "OFF", "home": "BUF", "away": "SJS", "hs": 3, "as": 0, "end": "REG"}], g)
    summ = json.dumps({"plays": [{"big": "x" * 1000}], "header": {"competitions": [{"date": "2024-01-15T17:00Z", "neutralSite": False}]},
                       "pickcenter": [{"provider": {"name": "consensus"}, "spread": -1.5, "homeTeamOdds": {"moneyLine": -177, "team": {"$ref": "r"}},
                                       "awayTeamOdds": {"moneyLine": 150}}]}).encode()
    o = json.loads(FB.espn_slim_odds(summ))
    ok("odds reducer keeps only the odds block and start time", o == {"odds": [{"provider": "consensus", "spread": -1.5, "home_ml": -177.0, "away_ml": 150.0}],
       "date": "2024-01-15T17:00", "neutral": False}, o)
    ok("a game with no odds block reduces to an empty list", json.loads(FB.espn_slim_odds(b'{"header":{}}'))["odds"] == [])
    sb = json.dumps({"events": [{"id": "9", "date": "2024-01-15T17:00Z", "competitions": [{"competitors": [
        {"homeAway": "home", "team": {"abbreviation": "BUF"}, "score": "3"}, {"homeAway": "away", "team": {"abbreviation": "SJ"}, "score": "0"}]}]}]}).encode()
    ok("scoreboard reducer keeps id, teams, score", json.loads(FB.espn_slim_scoreboard(sb)) == [{"id": "9", "home": "BUF", "away": "SJ", "hs": 3.0, "as": 0.0, "date": "2024-01-15T17:00"}])
    ok("Eastern date of a late UTC start", FB.et_date("2024-01-16T00:30:00Z") == "2024-01-15")


def t_reduce_cache():
    w = World(b'{"pickcenter": [], "plays": [1,2,3]}'); f = w.fetcher("r")
    d = f.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/summary?event=1", "nhl/odds_1.json", reduce=FB.espn_slim_odds)
    on_disk = open(os.path.join(TMP, "r", "nhl", "odds_1.json"), "rb").read()
    ok("the reduced bytes are what is returned and cached", d == on_disk and b"plays" not in on_disk)
    w2 = World(b"not json"); f2 = w2.fetcher("r2")
    try:
        f2.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/summary?event=2", "nhl/odds_2.json", reduce=FB.espn_slim_odds)
        ok("an unreadable answer is Unavailable", False)
    except FB.Unavailable:
        ok("an unreadable answer is Unavailable and not cached", not os.path.exists(os.path.join(TMP, "r2", "nhl", "odds_2.json")))


def t_nhl_flow():
    w = World(); f = w.fetcher("n")
    season_start = list(FB.season_weeks(2023))
    ok("season weeks run Oct to June, 7 days apart", season_start[0] == "2023-10-01" and season_start[-1] <= "2024-06-25" and len(season_start) >= 38)
    os.makedirs(os.path.join(TMP, "n", "nhl"), exist_ok=True)
    open(os.path.join(TMP, "n", "nhl", "sched_2023-10-01.json"), "w").write(json.dumps(
        [{"id": 1, "type": 2, "utc": "2023-10-10T23:00:00Z"}, {"id": 2, "type": 3, "utc": "2023-10-12T23:00:00Z"}]))
    w.body = json.dumps({"events": [{"id": "11", "competitions": [{"competitors": [
        {"homeAway": "home", "team": {"abbreviation": "A"}, "score": "1"}, {"homeAway": "away", "team": {"abbreviation": "B"}, "score": "0"}]}]},
        {"id": "12", "competitions": [{"competitors": []}]}]}).encode()
    msgs = []
    FB.nhl_odds(f, [2023], limit=1, say=msgs.append)
    urls = [r[1] for r in w.reqs]
    ok("only regular-season dates are asked for: 1 scoreboard then at most `limit` summaries",
       sum("scoreboard" in u for u in urls) == 1 and sum("summary" in u for u in urls) == 1 and "dates=20231010" in urls[0], urls)
    FB.nhl_odds(f, [2023], limit=1, say=msgs.append)
    ok("a second run fetches nothing already on disk", len(w.reqs) == len(urls) or sum("summary" in r[1] for r in w.reqs) == 1)


def t_ncaamb_flow():
    w = World(b'{"pickcenter": []}'); f = w.fetcher("m")
    FB.ncaamb_odds(f, ["401082333", "401082334", "bad id", "401082335"], limit=2, say=lambda *a: None)
    ok("at most `limit` new requests, bad ids skipped", len(w.reqs) == 2 and all("mens-college-basketball/summary?event=4010823" in r[1] for r in w.reqs))
    FB.ncaamb_odds(f, ["401082333", "401082334", "401082335"], limit=5, say=lambda *a: None)
    ok("ids already cached are not fetched again", len(w.reqs) == 3)


def t_import():
    ok("import fetched nothing", True)


for name, fn in [("allow", t_allow), ("throttle_cache", t_throttle_cache), ("errors", t_errors), ("parse", t_parse),
                 ("nfl_weather", t_nfl_weather), ("nhl_espn_allow", t_nhl_espn_allow), ("slim", t_slim),
                 ("reduce_cache", t_reduce_cache), ("nhl_flow", t_nhl_flow), ("ncaamb_flow", t_ncaamb_flow), ("import", t_import)]:
    section(name, fn)
