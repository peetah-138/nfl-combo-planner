#!/usr/bin/env python3
"""Backfill public, key-free, account-free history for tools/factor_study.py (issue #1313). Research only, measure-only.

    python3 tools/factor_backfill.py soccer --seasons 2015-2024            # football-data.co.uk results + closing odds
    python3 tools/factor_backfill.py mlb --seasons 2022-2025               # MLB Stats API schedule/pitchers/venue + Open-Meteo weather
    python3 tools/factor_backfill.py nfl-weather --since 2006              # Open-Meteo hourly weather for OUTDOOR NFL games with blank weather
    python3 tools/factor_backfill.py nhl --seasons 2015-2025               # NHL stats API schedule/results (rest, travel, kickoff time)
    python3 tools/factor_backfill.py nhl-odds --seasons 2023-2025          # ESPN pre-game moneylines for NHL games (the "market")
    python3 tools/factor_backfill.py ncaamb-odds --limit 2000              # ESPN consensus moneylines for a seeded random sample of NCAAMB games

What it fetches (an allowlist; anything else is refused; one request a second via time.sleep; a generic user agent; nothing is
sent but the URL; no key, no login, no personal data; an answer already on disk is never fetched again):
  football-data.co.uk   /mmz4281/<season>/<league>.csv    free to use for research, credit the site
  statsapi.mlb.com      /api/v1/schedule                  MLB Advanced Media public stats API, personal / non-commercial use
  api-web.nhle.com      /v1/schedule/<date>               NHL stats API (unofficial, no key), personal use
  site.api.espn.com     /apis/site/v2/sports/{hockey/nhl,basketball/mens-college-basketball}/{scoreboard,summary}
                                                         ESPN public site API (unofficial, no key), personal use; only the odds block is kept
  archive-api.open-meteo.com  /v1/archive                 Open-Meteo historical weather (ERA5 reanalysis), free for NON-COMMERCIAL use,
                                                         CC-BY 4.0, <= 10,000 calls a day; values are a grid model, not a stadium sensor
Everything lands under ~/dev/research/factor-study/ (override with --cache or FACTOR_CACHE), never in the repo. The app never reads it.
Nothing is fetched at import. A source that fails prints SKIPPED and the rest still runs.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import factor_study as FS  # noqa: E402

USER_AGENT = "combo-planner-research/1.0 (personal offline research)"
GAP_S = 1.0
ALLOW = (("www.football-data.co.uk", r"/mmz4281/\d{4}/[A-Z]{1,3}\d?\.csv"),
         ("football-data.co.uk", r"/mmz4281/\d{4}/[A-Z]{1,3}\d?\.csv"),
         ("statsapi.mlb.com", r"/api/v1/schedule"),
         ("archive-api.open-meteo.com", r"/v1/archive"),
         ("api-web.nhle.com", r"/v1/schedule/\d{4}-\d{2}-\d{2}"),
         ("site.api.espn.com", r"/apis/site/v2/sports/(hockey/nhl|basketball/mens-college-basketball)/(scoreboard|summary)"))


class Unavailable(Exception):
    pass


def allowed(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.username or u.password:
        raise Unavailable("only plain https URLs: " + url[:60])
    for host, rx in ALLOW:
        if u.hostname == host and re.fullmatch(rx, u.path):
            return True
    raise Unavailable("not on the allowlist: " + (u.hostname or "?") + u.path[:40])


class Guard(urllib.request.HTTPRedirectHandler):
    """A redirect must land on the allowlist too."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Fetcher:
    """GET through the allowlist, at most one request a second, with a disk cache. `opener`, `sleep`, `clock` are injectable."""
    def __init__(self, cache, opener=None, sleep=time.sleep, clock=time.monotonic):
        self.cache = Path(cache)
        self.opener = opener or urllib.request.build_opener(Guard()).open
        self.sleep, self.clock = sleep, clock
        self.last = None
        self.requests = 0

    def path(self, name):
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", name) or ".." in name:
            raise Unavailable("unsafe cache name")
        return self.cache / name

    def get(self, url, name, reduce=None):
        """`reduce` (optional) turns the raw answer into the smaller bytes that are cached and returned (e.g. only the odds block)."""
        p = self.path(name)
        if p.exists():
            return p.read_bytes()
        allowed(url)
        data = None
        for attempt in range(2):
            if self.last is not None and self.clock() - self.last < GAP_S:
                self.sleep(GAP_S - (self.clock() - self.last))
            self.last = self.clock()
            self.requests += 1
            try:
                with self.opener(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as err:
                if err.code in (429, 503) and attempt == 0:
                    self.sleep(30)
                    continue
                raise Unavailable("the source answered %d" % err.code)
            except (urllib.error.URLError, OSError) as err:
                raise Unavailable("the source could not be reached (%s)" % type(err).__name__)
        if reduce is not None:
            try:
                data = reduce(data)
            except (ValueError, KeyError, TypeError, AttributeError):
                raise Unavailable("the answer could not be read")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        return data


# ------------------------------------------------------------------ weather
def weather_url(lat, lon, start, end):
    q = urllib.parse.urlencode({"latitude": "%.3f" % lat, "longitude": "%.3f" % lon, "start_date": start, "end_date": end,
                                "hourly": "temperature_2m,wind_speed_10m,precipitation", "timezone": "UTC"})
    return "https://archive-api.open-meteo.com/v1/archive?" + q


def hourly_lookup(js):
    """{'YYYY-MM-DDTHH': {"temp": F, "wind": mph, "precip": inches}} from an Open-Meteo hourly answer (C, km/h, mm)."""
    h = (js or {}).get("hourly") or {}
    out = {}
    for t, te, wd, pr in zip(h.get("time", []), h.get("temperature_2m", []), h.get("wind_speed_10m", []), h.get("precipitation", [])):
        if te is not None and wd is not None:
            out[t[:13]] = {"temp": te * 9 / 5 + 32, "wind": wd * 0.621371, "precip": (pr or 0) / 25.4}
    return out


def kickoff_utc_hour(gameday, gametime):
    """'2024-09-08', '13:00' (US Eastern) -> 'YYYY-MM-DDTHH' in UTC."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    dt = datetime.strptime(gameday + " " + (gametime or "13:00"), "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("America/New_York"))
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H")


def nfl_weather(f, games_csv, since=2006, say=print):
    """Fill weather for OUTDOOR games whose nflverse temp or wind is blank. One request per (home team, season).
    Returns {game_id: {"temp": F, "wind": mph}} (also written to nfl_weather.json in the cache)."""
    need = {}
    for g in csv.DictReader(open(games_csv, newline="")):
        if not g.get("home_score") or g.get("roof") not in ("outdoors", "open") or int(g["season"]) < since:
            continue
        if g.get("temp") and g.get("wind"):
            continue
        team = FS.nfl_team(g["home_team"])
        if team in FS.NFL_TEAMS:
            need.setdefault((team, g["season"]), []).append(g)
    out = {}
    for (team, season), gs in sorted(need.items()):
        days_ = sorted(g["gameday"] for g in gs)
        lat, lon = FS.NFL_TEAMS[team][:2]
        try:
            js = json.loads(f.get(weather_url(lat, lon, days_[0], days_[-1]), "wx/nfl_%s_%s_%s_%s.json" % (team, season, days_[0], days_[-1])))
        except (Unavailable, ValueError) as err:
            say("SKIPPED weather %s %s: %s" % (team, season, err))
            continue
        look = hourly_lookup(js)
        for g in gs:
            w = look.get(kickoff_utc_hour(g["gameday"], g.get("gametime")))
            if w:
                out[g["game_id"]] = {"temp": w["temp"], "wind": w["wind"]}
    p = f.cache / "nfl_weather.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(out))
    say("nfl-weather: %d outdoor games with blank weather, %d filled, %d requests" % (sum(len(v) for v in need.values()), len(out), f.requests))
    return out


def load_nfl_weather(cache=None):
    p = Path(cache or FS.CACHE) / "nfl_weather.json"
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ soccer
LEAGUES = ["E0", "E1", "D1", "I1", "SP1", "F1"]       # England 1-2, Germany 1, Italy 1, Spain 1, France 1


def soccer(f, seasons, leagues=LEAGUES, say=print):
    n = 0
    for s in seasons:
        code = "%02d%02d" % (s % 100, (s + 1) % 100)
        for lg in leagues:
            try:
                data = f.get("https://www.football-data.co.uk/mmz4281/%s/%s.csv" % (code, lg), "soccer/%s_%s.csv" % (lg, code))
                n += 1 if data[:3] != b"<ht" else 0
            except Unavailable as err:
                say("SKIPPED soccer %s %s: %s" % (lg, code, err))
    say("soccer: %d files cached, %d requests" % (n, f.requests))


# ------------------------------------------------------------------ MLB
def mlb(f, seasons, say=print):
    venues = {}
    for s in seasons:
        for m in range(3, 11):
            start = "%d-%02d-01" % (s, m)
            end = "%d-%02d-%02d" % (s, m, 31 if m in (3, 5, 7, 8, 10) else 30)
            q = urllib.parse.urlencode({"sportId": 1, "startDate": start, "endDate": end, "gameType": "R",
                                        "hydrate": "probablePitcher,venue(location,fieldInfo)"})
            try:
                js = json.loads(f.get("https://statsapi.mlb.com/api/v1/schedule?" + q, "mlb/sched_%d_%02d.json" % (s, m)))
            except (Unavailable, ValueError) as err:
                say("SKIPPED mlb %s: %s" % (start, err))
                continue
            for d in js.get("dates", []):
                for g in d.get("games", []):
                    v = g.get("venue", {})
                    c = (v.get("location") or {}).get("defaultCoordinates") or {}
                    if v.get("id") and c.get("latitude") is not None and ((v.get("fieldInfo") or {}).get("roofType") or "").lower() == "open":
                        venues.setdefault((v["id"], s), (c["latitude"], c["longitude"]))
    for (vid, s), (lat, lon) in sorted(venues.items()):
        try:
            f.get(weather_url(lat, lon, "%d-03-20" % s, "%d-10-31" % s), "mlb/wx_%d_%d.json" % (vid, s))
        except Unavailable as err:
            say("SKIPPED mlb weather %d %d: %s" % (vid, s, err))
    say("mlb: %d open-air venue-seasons, %d requests" % (len(venues), f.requests))


# ------------------------------------------------------------------ NHL (stats API schedule + ESPN odds)
def nhl_slim_schedule(raw):
    """NHL stats API schedule answer -> compact JSON bytes: one record per finished or scheduled game, nothing personal."""
    out = []
    for day in json.loads(raw).get("gameWeek", []):
        for g in day.get("games", []):
            h, a = g.get("homeTeam") or {}, g.get("awayTeam") or {}
            out.append({"id": g.get("id"), "type": g.get("gameType"), "utc": g.get("startTimeUTC"), "off": g.get("venueUTCOffset"),
                        "neutral": bool(g.get("neutralSite")), "state": g.get("gameState"),
                        "home": h.get("abbrev"), "away": a.get("abbrev"), "hs": h.get("score"), "as": a.get("score"),
                        "end": (g.get("gameOutcome") or {}).get("lastPeriodType")})
    return json.dumps(out).encode()


def season_weeks(season):
    """Monday-ish week starts (every 7 days) from 1 Oct to 25 Jun of the season that starts in `season`."""
    from datetime import date, timedelta
    d, end = date(season, 10, 1), date(season + 1, 6, 25)
    while d <= end:
        yield d.isoformat()
        d += timedelta(days=7)


def nhl(f, seasons, say=print):
    n = 0
    for s in seasons:
        for d in season_weeks(s):
            try:
                f.get("https://api-web.nhle.com/v1/schedule/" + d, "nhl/sched_%s.json" % d, reduce=nhl_slim_schedule)
                n += 1
            except Unavailable as err:
                say("SKIPPED nhl %s: %s" % (d, err))
    say("nhl: %d weekly schedule files, %d requests" % (n, f.requests))


def espn_slim_scoreboard(raw):
    """ESPN scoreboard -> [{id, home, away, hs, as}] (ids to ask for odds, plus the score used to join)."""
    out = []
    for e in json.loads(raw).get("events", []):
        c = (e.get("competitions") or [{}])[0]
        t = {x.get("homeAway"): x for x in c.get("competitors", [])}
        if "home" in t and "away" in t:
            out.append({"id": str(e.get("id")), "home": t["home"]["team"].get("abbreviation"), "away": t["away"]["team"].get("abbreviation"),
                        "hs": num(t["home"].get("score")), "as": num(t["away"].get("score")), "date": (e.get("date") or "")[:16]})
    return json.dumps(out).encode()


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def espn_slim_odds(raw):
    """ESPN game summary -> only the odds block: [{provider, spread, home_ml, away_ml}] plus the game's start time and home team id.
    Everything else in the (large) answer is dropped before it is cached."""
    js = json.loads(raw)
    out = []
    for p in js.get("pickcenter") or []:
        h, a = p.get("homeTeamOdds") or {}, p.get("awayTeamOdds") or {}
        out.append({"provider": (p.get("provider") or {}).get("name"), "spread": num(p.get("spread")),
                    "home_ml": num(h.get("moneyLine")), "away_ml": num(a.get("moneyLine"))})
    comp = ((js.get("header") or {}).get("competitions") or [{}])[0]
    return json.dumps({"odds": out, "date": (comp.get("date") or "")[:16], "neutral": bool(comp.get("neutralSite"))}).encode()


def nhl_odds(f, seasons, limit=None, seed=7, say=print):
    """For every cached NHL game date in `seasons`: ESPN scoreboard (event ids), then odds for a seeded random order of the
    events, at most `limit` summary requests (any prefix is a random sample). Returns the number of odds files on disk."""
    import random
    dates = set()
    for s in seasons:
        for d in season_weeks(s):
            p = f.cache / ("nhl/sched_%s.json" % d)
            if not p.exists():
                continue
            for g in json.loads(p.read_text()):
                if g.get("type") == 2 and g.get("utc"):
                    dates.add(et_date(g["utc"]))
    events = []
    for d in sorted(dates):
        try:
            sb = json.loads(f.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates=" + d.replace("-", ""),
                                  "nhl/espn_sb_%s.json" % d, reduce=espn_slim_scoreboard))
        except (Unavailable, ValueError) as err:
            say("SKIPPED nhl scoreboard %s: %s" % (d, err))
            continue
        events += [e["id"] for e in sb]
    random.Random(seed).shuffle(events)
    done = 0
    for eid in events:
        try:
            have = (f.cache / ("nhl/odds_%s.json" % eid)).exists()
            if not have and limit is not None and done >= limit:
                break
            f.get("https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/summary?event=" + eid, "nhl/odds_%s.json" % eid, reduce=espn_slim_odds)
            done += 0 if have else 1
        except Unavailable as err:
            say("SKIPPED nhl odds %s: %s" % (eid, err))
    say("nhl-odds: %d events listed, %d new odds files, %d requests" % (len(events), done, f.requests))


def et_date(utc):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo
    return datetime.strptime(utc[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).astimezone(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")


# ------------------------------------------------------------------ NCAAMB (ESPN odds for a seeded random sample of games)
def ncaamb_ids(research):
    """Game ids from the research folder's mbb_games.parquet, in a fixed seeded random order (pandas needed only here)."""
    import random
    import pandas as pd
    d = pd.read_parquet(Path(research) / "basketball" / "built" / "mbb_games.parquet", columns=["game_id"])
    ids = [str(int(x)) for x in d["game_id"]]
    random.Random(7).shuffle(ids)
    return ids


def ncaamb_odds(f, ids, limit=2000, say=print):
    new = 0
    for gid in ids:
        if not re.fullmatch(r"\d{6,12}", gid):
            continue
        if (f.cache / ("ncaamb/odds_%s.json" % gid)).exists():
            continue
        if new >= limit:
            break
        try:
            f.get("https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event=" + gid,
                  "ncaamb/odds_%s.json" % gid, reduce=espn_slim_odds)
            new += 1
        except Unavailable as err:
            say("SKIPPED ncaamb %s: %s" % (gid, err))
    say("ncaamb-odds: %d new odds files, %d requests" % (new, f.requests))


def parse_seasons(s):
    a, _, b = s.partition("-")
    return list(range(int(a), int(b or a) + 1))


def main(argv=None, fetcher=None, say=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["soccer", "mlb", "nfl-weather", "nhl", "nhl-odds", "ncaamb-odds"])
    ap.add_argument("--seasons", default="2022-2025")
    ap.add_argument("--since", type=int, default=2006)
    ap.add_argument("--limit", type=int, default=2000, help="odds requests at most (nhl-odds, ncaamb-odds)")
    ap.add_argument("--cache", default=str(FS.CACHE))
    ap.add_argument("--research", default=str(FS.RESEARCH))
    a = ap.parse_args(argv)
    f = fetcher or Fetcher(a.cache)
    if a.what == "soccer":
        soccer(f, parse_seasons(a.seasons), say=say)
    elif a.what == "mlb":
        mlb(f, parse_seasons(a.seasons), say=say)
    elif a.what == "nhl":
        nhl(f, parse_seasons(a.seasons), say=say)
    elif a.what == "nhl-odds":
        nhl_odds(f, parse_seasons(a.seasons), a.limit, say=say)
    elif a.what == "ncaamb-odds":
        ncaamb_odds(f, ncaamb_ids(a.research), a.limit, say=say)
    else:
        games = Path(a.research) / "nfl" / "raw" / "games.csv"
        if not games.exists():
            games = Path(a.research) / "model-vs-line" / "games.csv"
        nfl_weather(f, games, a.since, say=say)
    return 0


if __name__ == "__main__":
    sys.exit(main())
