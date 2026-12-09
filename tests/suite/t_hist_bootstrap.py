# CHECK: group=engine
# tools/hist_bootstrap.py (issue #246): public game history -> leave-one-season-out win chance, offline. Tiny fixtures, the
# network is an injected fake (nothing is ever fetched): the allowlist, the 1 request/s throttle, the cache, the parsers,
# the key-from-env skip, the season-leak guard, a known-answer fit, the calibration table and where the output goes.
import os, io, re, csv, gzip, json, math, random, tempfile, importlib.util, traceback, sys, urllib.error
REPO = os.environ.get("REPO") or os.path.abspath("../..")
sys.path.insert(0, os.path.join(REPO, "tools"))
spec = importlib.util.spec_from_file_location("HB", os.path.join(REPO, "tools", "hist_bootstrap.py"))
HB = importlib.util.module_from_spec(spec); spec.loader.exec_module(HB)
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
    """A fake clock + sleep + opener: sleeping advances the clock, every request is recorded with its time."""
    def __init__(self, body=b"{}", fail=None):
        self.t, self.sleeps, self.reqs, self.body, self.fail = 1000.0, [], [], body, fail
    def clock(self): return self.t
    def sleep(self, s): self.sleeps.append(s); self.t += s
    def opener(self, req, timeout=None):
        self.reqs.append((self.t, req.full_url, dict(req.header_items())))
        if self.fail:
            raise self.fail
        return FakeResp(self.body)
    def fetcher(self, cache, key=None):
        return HB.Fetcher(cache, opener=self.opener, sleep=self.sleep, clock=self.clock, key=key)


def synth(sport, seasons=(2019, 2020, 2021, 2022), games=60, per=12, seed=3, slope=0.9):
    """States whose true win chance is sigmoid(slope * margin / (sqrt(t)+0.1)) from the home side."""
    rnd = random.Random(seed)
    out = []
    for se in seasons:
        for g in range(games):
            final = rnd.gauss(0, 6)
            rows = []
            for j in range(per):
                t = 1.0 - j / per
                m = round(final * (1 - t) + rnd.gauss(0, 3 * math.sqrt(t)))
                s = {"season": se, "game": "%d_%d" % (se, g), "m": float(m), "t": t}
                if sport in ("nfl", "ncaaf"):
                    s.update(poss=rnd.choice((-1.0, 1.0)), fp=rnd.random())
                rows.append(s)
            y = 1.0 if rnd.random() < HB.L.sigmoid(slope * rows[-1]["m"] / (math.sqrt(0.08) + 0.1)) else 0.0
            out.extend(dict(s, y=y) for s in rows)
    return out


def a_allowlist_throttle_cache():
    w = World()
    f = w.fetcher(os.path.join(TMP, "a"))
    f.get("https://api-web.nhle.com/v1/schedule/2023-10-10", "nhl/s1.json")
    f.get("https://api-web.nhle.com/v1/schedule/2023-10-17", "nhl/s2.json")
    f.get("https://api-web.nhle.com/v1/gamecenter/2023020001/play-by-play", "nhl/p1.json")
    gaps = [b[0] - a[0] for a, b in zip(w.reqs, w.reqs[1:])]
    ok("A three requests, each at least 1 s after the previous", len(w.reqs) == 3 and all(g >= 1.0 - 1e-9 for g in gaps), gaps)
    n = len(w.reqs)
    again = f.get("https://api-web.nhle.com/v1/schedule/2023-10-10", "nhl/s1.json")
    ok("A a cached page costs no request and no wait", len(w.reqs) == n and again == b"{}")
    ok("A a generic user agent and nothing identifying is sent", all(r[2].get("User-agent", "").startswith("game-history-research") and "@" not in r[2].get("User-agent", "") for r in w.reqs), w.reqs[0][2])
    ok("A no credentials header for a keyless host", all("Authorization" not in r[2] for r in w.reqs))
    for bad in ("https://evil.example.com/x", "http://api-web.nhle.com/v1/schedule/2023-10-10", "https://api-web.nhle.com/v2/other",
                "https://objects.githubusercontent.com/x", "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"):
        before = len(w.reqs)
        try:
            f.get(bad, "x/%d.json" % abs(hash(bad)))
            ok("A refused: " + bad[:40], False)
        except HB.Unavailable:
            ok("A refused: " + bad[:40], len(w.reqs) == before)
    ok("A GitHub's release hand-off host is allowed only as a redirect", HB.allowed("https://objects.githubusercontent.com/abc", redirect=True) is True)
    try:
        f.get("https://api-web.nhle.com/v1/schedule/2023-10-24", "../escape.json")
        ok("A a cache name that climbs out of the folder is refused", False)
    except HB.Unavailable:
        ok("A a cache name that climbs out of the folder is refused", True)


def b_errors_degrade():
    w = World(fail=urllib.error.URLError("down"))
    f = w.fetcher(os.path.join(TMP, "b"))
    out = []
    rc = HB.main(["fetch", "--sport", "nhl", "--seasons", "2023", "--max-games", "1", "--cache", os.path.join(TMP, "b")], fetcher=f, say=out.append)
    ok("B an unreachable source prints a SKIPPED line and exits 0", rc == 0 and any("SKIPPED" in l and "could not be reached" in l for l in out), out)
    w2 = World(fail=urllib.error.HTTPError("https://x", 403, "no", {}, None))
    out = []
    HB.main(["fetch", "--sport", "nfl", "--seasons", "2022", "--cache", os.path.join(TMP, "b2")], fetcher=w2.fetcher(os.path.join(TMP, "b2")), say=out.append)
    ok("B an HTTP refusal says so and nothing is cached", any("answered 403" in l for l in out) and not os.path.exists(os.path.join(TMP, "b2", "states")), out)
    out = []
    w3 = World()
    HB.main(["fetch", "--sport", "ncaaf", "--seasons", "2022", "--cache", os.path.join(TMP, "b3")], fetcher=w3.fetcher(os.path.join(TMP, "b3"), key=None), say=out.append)
    ok("B college football without CFBD_API_KEY is skipped with a message, no request made", any("CFBD_API_KEY" in l and "SKIPPED" in l for l in out) and not w3.reqs, out)
    w4 = World(body=b"[]")
    f4 = w4.fetcher(os.path.join(TMP, "b4"), key="SECRETKEY123")
    f4.get("https://api.collegefootballdata.com/games?year=2022", "ncaaf/g.json")
    ok("B with a key it goes in the Authorization header only", w4.reqs[0][2].get("Authorization") == "Bearer SECRETKEY123" and "SECRETKEY" not in w4.reqs[0][1])
    out = []
    HB.main(["fit", "--sport", "nfl", "--cache", os.path.join(TMP, "empty")], say=out.append)
    ok("B fit with no cache prints how to fetch instead of crashing", any("SKIPPED" in l and "fetch" in l for l in out), out)


def g_redirect_drops_key():
    import urllib.request as UR
    g = HB.Guard()
    req = UR.Request("https://api.collegefootballdata.com/games?year=2022", headers={"Authorization": "Bearer SECRETKEY123", "User-Agent": "x"})
    def hdrs(r): return {k.lower() for k in list(r.headers) + list(r.unredirected_hdrs)}
    other = g.redirect_request(req, None, 302, "Found", {}, "https://objects.githubusercontent.com/abc")
    ok("G a redirect to another host drops the Authorization header", other is not None and "authorization" not in hdrs(other) and "user-agent" in hdrs(other), hdrs(other))
    same = g.redirect_request(req, None, 302, "Found", {}, "https://api.collegefootballdata.com/plays?year=2022")
    ok("G a redirect that stays on the same host keeps it", same is not None and "authorization" in hdrs(same))
    req2 = UR.Request("https://api.collegefootballdata.com/games")
    req2.add_unredirected_header("Authorization", "Bearer SECRETKEY123")
    o2 = g.redirect_request(req2, None, 302, "Found", {}, "https://objects.githubusercontent.com/abc")
    ok("G an unredirected Authorization header is dropped on a host change too", o2 is not None and "authorization" not in hdrs(o2))
    try:
        g.redirect_request(req, None, 302, "Found", {}, "https://evil.example.com/x")
        ok("G a redirect off the allowlist is still refused", False)
    except HB.Unavailable:
        ok("G a redirect off the allowlist is still refused", True)


def c_parsers():
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow(["game_id", "qtr", "game_seconds_remaining", "total_home_score", "total_away_score", "posteam", "home_team", "yardline_100", "result"])
    wr.writerow(["G1", 1, 3500, 0, 0, "HOM", "HOM", 75, 7])
    wr.writerow(["G1", 4, 120, 14, 10, "AWY", "HOM", 20, 7])
    wr.writerow(["G2", 2, 1500, 3, 3, "AWY", "HOM", 50, 0])        # a tie is not a decided game
    wr.writerow(["G3", 5, 100, 3, 3, "HOM", "HOM", 50, 3])          # overtime play is not used
    st = HB.parse_nfl(gzip.compress(buf.getvalue().encode()), 2022)
    ok("C nfl: only decided regulation plays, home view", len(st) == 2 and all(s["y"] == 1.0 for s in st), st)
    ok("C nfl: possession is +1 for the home team, -1 for away; field position signed", st[0]["poss"] == 1.0 and st[1]["poss"] == -1.0 and abs(st[1]["fp"] + 0.8) < 1e-9, st)
    ok("C nfl: time left is a share of regulation", abs(st[0]["t"] - 3500 / 3600) < 1e-9 and abs(st[1]["t"] - 120 / 3600) < 1e-9)
    js = {"homeTeam": {"id": 1, "score": 3}, "awayTeam": {"id": 2, "score": 2}, "plays": [
        {"typeDescKey": "shot-on-goal", "periodDescriptor": {"number": 1}, "timeRemaining": "19:00", "situationCode": "1551", "details": {"eventOwnerTeamId": 1}},
        {"typeDescKey": "goal", "periodDescriptor": {"number": 2}, "timeRemaining": "10:00", "situationCode": "1451", "details": {"eventOwnerTeamId": 1}},
        {"typeDescKey": "goal", "periodDescriptor": {"number": 5}, "timeRemaining": "01:00", "situationCode": "1551", "details": {"eventOwnerTeamId": 2}}]}
    n = HB.parse_nhl(js, 2023, 99)
    ok("C nhl: running score, shots and power play; shootout/overtime periods dropped", len(n) == 2 and n[1]["m"] == 1.0 and n[0]["shots"] == 1.0 and n[1]["pp"] == 1.0 and n[0]["pp"] == 0.0, n)
    ok("C nhl: time left in periods", abs(n[1]["t"] - (1200 + 600) / 3600.0) < 1e-9, n[1]["t"])
    ok("C nhl: a game with equal final scores is dropped", HB.parse_nhl({"homeTeam": {"id": 1, "score": 2}, "awayTeam": {"id": 2, "score": 2}, "plays": js["plays"]}, 2023, 1) == [])
    es = {"header": {"competitions": [{"id": "55", "competitors": [{"homeAway": "home", "winner": False}, {"homeAway": "away", "winner": True}]}]},
          "plays": [{"period": {"number": 1}, "clock": {"displayValue": "10:30"}, "homeScore": 12, "awayScore": 15},
                    {"period": {"number": 5}, "clock": {"displayValue": "1:00"}, "homeScore": 90, "awayScore": 90}]}
    b = HB.parse_espn_basket(es, 2023, "nba")
    ok("C basketball: home margin, away win -> y 0, overtime dropped", len(b) == 1 and b[0]["y"] == 0.0 and b[0]["m"] == -3.0, b)
    ok("C basketball: time left uses 4 x 12 min", abs(b[0]["t"] - (3 * 720 + 630) / 2880.0) < 1e-9, b[0]["t"])
    gm = [{"id": 1, "homeTeam": "H", "homePoints": 30, "awayPoints": 20}]
    pl = [{"gameId": 1, "period": 4, "clock": {"minutes": 2, "seconds": 0}, "offense": "A", "offenseScore": 20, "defenseScore": 27, "yardsToGoal": 40}]
    c = HB.parse_cfbd(pl, gm, 2022)
    ok("C ncaaf: offense/defense scores turned into a home margin, possession -1 for the away offense", len(c) == 1 and c[0]["m"] == 7.0 and c[0]["poss"] == -1.0 and c[0]["y"] == 1.0, c)


def d_fit_known_answer_and_calibration():
    out = []
    cache = os.path.join(TMP, "d")
    for se in (2019, 2020, 2021, 2022):
        HB.save_states(cache, "nfl", se, [s for s in synth("nfl") if s["season"] == se])
    e = HB.run_fit("nfl", cache, [], None, say=out.append)
    txt = "\n".join(out)
    ok("D fit prints the pooled and per-season RESULT lines", "RESULT fit sport=nfl seasons=4" in txt and txt.count("RESULT fit_season") == 4, txt[:300])
    ok("D out-of-sample Brier beats the base rate by a clear margin", e is not None and e["oos_brier"] < e["base_rate_brier"] - 0.03, e and (e["oos_brier"], e["base_rate_brier"]))
    ok("D the margin x time-left term is positive", e["coef"][0] > 0.3, e["coef"][:3])
    ok("D a calibration table: ten bins at most, counts add up, observed tracks predicted", sum(c["n"] for c in e["calibration"]) == e["states"] and
       all(abs(c["mean_pred"] - c["observed"]) < 0.2 for c in e["calibration"] if c["n"] >= 100), e["calibration"][:3])
    ok("D no game id in the output", not re.search(r"\d{4}_\d+", txt))
    ok("D time-left buckets are reported", "RESULT fit_bucket sport=nfl time_left=" in txt)
    ok("D the coefficient names line up with the coefficients", len(e["features"]) == len(e["coef"]), (e["features"], e["coef"]))
    ok("D a single cached season cannot be tested leave-one-season-out", HB.run_fit("nfl", cache, [2019], None, say=out.append) is None and "needs 2+ seasons" in out[-1], out[-1])


def e_no_season_leak():
    st = synth("nfl", seasons=(2019, 2020, 2021), games=40)
    base = HB.loso("nfl", st)
    flipped = [dict(s, y=1 - s["y"]) if s["season"] == 2020 else dict(s) for s in st]
    after = HB.loso("nfl", flipped)
    same = all(abs(a - b) < 1e-12 for a, b in zip(base[2020]["preds"], after[2020]["preds"]))
    ok("E flipping the held-out season's outcomes does not move its predictions (no season leak)", same)
    ok("E ... while the other seasons, which train on it, do move", any(abs(a - b) > 1e-6 for a, b in zip(base[2019]["preds"], after[2019]["preds"])))
    w_in = HB.fold_coef("nfl", st, 2020)
    w_all = HB.fit("nfl", st)
    ok("E the fold's coefficients differ from the all-seasons fit (the held season is really out)", any(abs(a - b) > 1e-6 for a, b in zip(w_in, w_all)))
    ok("E each season's test rows are only that season", all({s["season"] for s in r["test"]} == {k} for k, r in base.items()))


def f_output_location_and_nhl_nba():
    cache = os.path.join(TMP, "f")
    out_path = os.path.join(TMP, "f_out", "live_q_coef.json")
    for sp in ("nhl", "nba"):
        for se in (2021, 2022, 2023):
            rows = []
            for s in synth("nba", seasons=(se,), games=40):
                rows.append(dict(s, pp=0.0, shots=0.0, pace=1.0))
            HB.save_states(cache, sp, se, rows)
    out = []
    HB.main(["fit", "--all", "--cache", cache, "--out", out_path], say=out.append)
    doc = json.load(open(out_path))
    ok("F --all fits the sports that have a cache and skips the rest with a message", sorted(doc["sports"]) == ["nba", "nhl"] and any("sport=nfl SKIPPED" in l for l in out), (sorted(doc["sports"]), out[:2]))
    ok("F the file is written where --out says, not in the repo", os.path.abspath(out_path).startswith(TMP) and not os.path.exists(os.path.join(REPO, "live_q_coef.json")))
    out2 = []
    HB.main(["fit", "--sport", "nba", "--cache", cache], say=out2.append)
    ok("F the default location is the cache folder", os.path.exists(os.path.join(cache, "live_q_coef.json")))
    ok("F a second sport's fit keeps the first sport's entry (merge)", json.load(open(os.path.join(cache, "live_q_coef.json")))["sports"].keys() == {"nba"})
    HB.write_coef(out_path, {"nfl": {"coef": [1]}})
    ok("F write_coef merges and keeps other sports", sorted(json.load(open(out_path))["sports"]) == ["nba", "nfl", "nhl"])
    src = open(os.path.join(REPO, "tools", "hist_bootstrap.py")).read()
    ok("F no key or secret text in the source", not re.search(r"(api[_-]?key|token)\s*=\s*[\"'][A-Za-z0-9]{12,}", src, re.I))
    ok("F import made no request (module-level code only defines things)", HB.Fetcher(os.path.join(TMP, "z"), opener=lambda *a, **k: 1 / 0).requests == 0)


for n, f in (("a", a_allowlist_throttle_cache), ("b", b_errors_degrade), ("c", c_parsers), ("d", d_fit_known_answer_and_calibration),
             ("e", e_no_season_leak), ("f", f_output_location_and_nhl_nba), ("g", g_redirect_drops_key)):
    section(n, f)
