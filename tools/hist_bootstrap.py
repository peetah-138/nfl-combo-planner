#!/usr/bin/env python3
"""Train an in-game win chance on public GAME history (thousands of game states), offline (issue #246).

Pete's question is whether a win-chance model beats the Kalshi mid out of sample. Our own bets are 5-10 a day; games are
thousands. This tool downloads public play-by-play once, keeps it OUTSIDE the repo, and fits one logistic win chance per
sport on margin x time left (a piecewise-linear spline in time) plus what each sport offers: possession and field
position (football), power play and shots (NHL), scoring pace (basketball; foul counts are not in the free feeds).
It is judged leave-one-season-out: each season is scored by a model fitted on the OTHER seasons only.

    python3 tools/hist_bootstrap.py fetch --sport nfl --seasons 2019-2023         # downloads (1 request a second)
    python3 tools/hist_bootstrap.py fit --sport nfl --seasons 2019-2023           # offline: LOSO fit + calibration table
    python3 tools/hist_bootstrap.py fit --all                                      # every sport that has cached games

Sources (an allowlist; anything else is refused, one request a second, a generic user agent, nothing is sent but the URL):
  nfl     nflverse play-by-play CSV releases on GitHub (github.com/nflverse/nflverse-data, CC-BY 4.0; credit nflverse)
  nhl     api-web.nhle.com (the NHL's public JSON: schedule and play-by-play with situation code and shots)
  nba     ESPN's public site API (scoreboard + game summary), the data hoopR repackages
  ncaamb  the same ESPN site API, men's college basketball
  ncaaf   CollegeFootballData.com: needs a key in the CFBD_API_KEY environment variable (never a file, never printed);
          without it the sport is skipped with a message
Terms: personal offline research. The cache (~/dev/research/game-history/) is never committed or redistributed. Nothing is
fetched at import or by `fit`; a source that is unavailable prints a SKIPPED line and the rest still runs.

Output: `RESULT` lines (probabilities and counts only) and `live_q_coef.json` (default: in the cache folder, never the repo;
nothing in the app reads it). The fit is pure python (stdlib only, no numpy).
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live_q_report as L  # noqa: E402  (the pure-python logistic fit and the shared time buckets)

CACHE_DEFAULT = Path.home() / "dev" / "research" / "game-history"
USER_AGENT = "game-history-research/1.0 (offline research; public data; <=1 request/s)"
GAP_S = 1.0
SPORTS = ("nfl", "nhl", "nba", "ncaamb", "ncaaf")
REG_S = {"nfl": 3600.0, "ncaaf": 3600.0, "nhl": 3600.0, "nba": 2880.0, "ncaamb": 2400.0}   # regulation seconds
PERIOD_S = {"nfl": 900.0, "ncaaf": 900.0, "nhl": 1200.0, "nba": 720.0, "ncaamb": 1200.0}
PERIODS = {"nfl": 4, "ncaaf": 4, "nhl": 3, "nba": 4, "ncaamb": 2}
KNOTS = (0.10, 0.30, 0.60)                    # time-left (share of regulation) knots of the margin spline
EXTRAS = {"nfl": ("poss", "fp"), "ncaaf": ("poss", "fp"), "nhl": ("pp", "shots"), "nba": ("pace",), "ncaamb": ("pace",)}
MAX_ROWS = 60000                              # rows used by one fit (a fixed-seed sample; pure python is slow)

ESPN_PATH = r"^/apis/site/v2/sports/basketball/(nba|mens-college-basketball)/(scoreboard|summary)$"
ALLOW = (                                     # (host, exact path regex, reachable directly?)
    ("github.com", r"^/nflverse/nflverse-data/releases/download/pbp/play_by_play_\d{4}\.csv\.gz$", True),
    ("objects.githubusercontent.com", r"^/.*$", False),               # where GitHub release downloads redirect to
    ("release-assets.githubusercontent.com", r"^/.*$", False),
    ("api-web.nhle.com", r"^/v1/(schedule/\d{4}-\d{2}-\d{2}|gamecenter/\d{10}/play-by-play)$", True),
    ("site.api.espn.com", ESPN_PATH, True),
    ("api.collegefootballdata.com", r"^/(games|plays)$", True),
)


class Unavailable(Exception):
    """A source or a step that cannot run here; the message says why in plain words."""


# ---------------------------------------------------------------- the polite fetcher
class Guard(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to an allowed host (GitHub release downloads hand off to its own file host)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        allowed(newurl, redirect=True)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            for h in [k for k in list(new.headers) + list(new.unredirected_hdrs) if k.lower() == "authorization"]:
                new.remove_header(h)               # a key meant for one host is never handed to another
        return new


def allowed(url, redirect=False):
    """Raises Unavailable unless the URL is https, on the allowlist (a redirect target may be a hand-off host)."""
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https":
        raise Unavailable("only https is allowed: " + u.scheme)
    for host, rx, direct in ALLOW:
        if u.hostname == host and (direct or redirect) and re.match(rx, u.path):
            return True
    raise Unavailable("that address is not on the allowlist: " + (u.hostname or "?"))


class Fetcher:
    """GET through the allowlist, at most one request a second, with a disk cache (a cached answer costs no request).
    `opener`, `sleep` and `clock` are injectable so tests never touch the network."""

    def __init__(self, cache, opener=None, sleep=time.sleep, clock=time.monotonic, key=None):
        self.cache = Path(cache)
        self.opener = opener or urllib.request.build_opener(Guard()).open
        self.sleep, self.clock, self.key = sleep, clock, key
        self.last = None
        self.requests = 0

    def path(self, name):
        if not re.fullmatch(r"[A-Za-z0-9._/-]+", name) or ".." in name:
            raise Unavailable("unsafe cache name")
        return self.cache / "raw" / name

    def get(self, url, name):
        p = self.path(name)
        if p.exists():
            return p.read_bytes()
        allowed(url)
        headers = {"User-Agent": USER_AGENT}
        if urllib.parse.urlsplit(url).hostname == "api.collegefootballdata.com":
            if not self.key:
                raise Unavailable("CollegeFootballData needs a key in the CFBD_API_KEY environment variable")
            headers["Authorization"] = "Bearer " + self.key
        data = None
        for attempt in range(2):
            if self.last is not None and self.clock() - self.last < GAP_S:
                self.sleep(GAP_S - (self.clock() - self.last))
            self.last = self.clock()
            self.requests += 1
            try:
                with self.opener(urllib.request.Request(url, headers=headers), timeout=60) as r:
                    data = r.read()
                break
            except urllib.error.HTTPError as err:
                if err.code in (429, 503) and attempt == 0:
                    self.sleep(30)
                    continue
                raise Unavailable("the source answered %d" % err.code)
            except (urllib.error.URLError, OSError) as err:
                raise Unavailable("the source could not be reached (%s)" % type(err).__name__)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(p.suffix + ".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)
        return data


# ---------------------------------------------------------------- parsing: raw -> game states
# A state: {"season", "game", "y" (home won), "m" (home margin), "t" (share of regulation left), + EXTRAS[sport]}
def secs_left(sport, period, remaining_s):
    return max(0.0, (PERIODS[sport] - period) * PERIOD_S[sport] + remaining_s) / REG_S[sport]


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def parse_nfl(raw, season):
    """nflverse play_by_play CSV (gzip bytes) -> states. Possession is +1 when the home team has the ball, fp is how close
    that team is to scoring from the home point of view (signed, 0..1)."""
    out, final = [], {}
    rd = csv.DictReader(io.TextIOWrapper(gzip.GzipFile(fileobj=io.BytesIO(raw)), encoding="utf-8", newline=""))
    for r in rd:
        g = r.get("game_id")
        if not g:
            continue
        if r.get("result") not in (None, "", "NA"):
            final[g] = num(r["result"])
        q, sec = num(r.get("qtr")), num(r.get("game_seconds_remaining"))
        h, a = num(r.get("total_home_score")), num(r.get("total_away_score"))
        if q is None or q > 4 or sec is None or h is None or a is None:
            continue
        poss = 1.0 if r.get("posteam") and r.get("posteam") == r.get("home_team") else -1.0 if r.get("posteam") else 0.0
        yl = num(r.get("yardline_100"))
        fp = 0.0 if yl is None else poss * (100.0 - yl) / 100.0
        out.append({"season": season, "game": g, "m": h - a, "t": min(1.0, max(0.0, sec / 3600.0)), "poss": poss, "fp": fp})
    return [dict(s, y=1.0 if final[s["game"]] > 0 else 0.0) for s in out if final.get(s["game"]) not in (None, 0.0)]


def parse_nhl(js, season, game):
    """api-web.nhle.com play-by-play JSON -> states. The score is the running count of goals, the shots the running
    count of shots on goal (home minus away), pp the home skaters minus the away skaters from the situation code."""
    plays = js.get("plays") or []
    home = (js.get("homeTeam") or {}).get("id")
    hs, as_ = num((js.get("homeTeam") or {}).get("score")), num((js.get("awayTeam") or {}).get("score"))
    if home is None or hs is None or as_ is None or hs == as_:
        return []
    y = 1.0 if hs > as_ else 0.0
    out, mh, ma, sh = [], 0, 0, 0
    for p in plays:
        per = num((p.get("periodDescriptor") or {}).get("number"))
        mm = re.fullmatch(r"(\d+):(\d+)", str(p.get("timeRemaining") or ""))
        det = p.get("details") or {}
        kind = p.get("typeDescKey")
        if kind == "goal":
            if det.get("eventOwnerTeamId") == home:
                mh += 1
            else:
                ma += 1
        elif kind in ("shot-on-goal",):
            sh += 1 if det.get("eventOwnerTeamId") == home else -1
        if per is None or per > 3 or not mm:
            continue
        sc = str(p.get("situationCode") or "")
        pp = (int(sc[2]) - int(sc[1])) if re.fullmatch(r"\d{4}", sc) else 0
        out.append({"season": season, "game": str(game), "y": y, "m": float(mh - ma), "t": secs_left("nhl", per, int(mm.group(1)) * 60 + int(mm.group(2))),
                    "pp": float(max(-2, min(2, pp))), "shots": float(sh)})
    return out


def clock_s(txt):
    t = str(txt or "")
    mm = re.fullmatch(r"(\d+):(\d+(?:\.\d+)?)", t)
    if mm:
        return int(mm.group(1)) * 60 + float(mm.group(2))
    return num(t)


def parse_espn_basket(js, season, sport):
    """ESPN game summary -> states (home margin, time left, scoring pace relative to a league-typical pace)."""
    comp = (((js.get("header") or {}).get("competitions") or [{}])[0]) or {}
    win = [c for c in comp.get("competitors") or [] if c.get("winner") is True]
    if len(win) != 1 or win[0].get("homeAway") not in ("home", "away"):
        return []
    y = 1.0 if win[0]["homeAway"] == "home" else 0.0
    typical = 4.0 if sport == "nba" else 3.4            # points a minute by both teams, only a scale for the pace feature
    out = []
    for p in js.get("plays") or []:
        per, rem = num((p.get("period") or {}).get("number")), clock_s((p.get("clock") or {}).get("displayValue"))
        h, a = num(p.get("homeScore")), num(p.get("awayScore"))
        if per is None or per > PERIODS[sport] or rem is None or h is None or a is None:
            continue
        t = secs_left(sport, per, rem)
        played = (1 - t) * REG_S[sport] / 60.0
        pace = 1.0 if played < 5 else min(1.3, max(0.7, ((h + a) / played) / typical))
        out.append({"season": season, "game": str((comp.get("id") or js.get("id") or "")), "y": y, "m": h - a, "t": t, "pace": pace})
    return out


def pick(d, *names):
    for n in names:
        if d.get(n) is not None:
            return d[n]
    return None


def parse_cfbd(plays, games, season):
    """CollegeFootballData plays + games -> states. Both snake_case and camelCase spellings are read."""
    gm = {}
    for g in games:
        gid, hp, ap = pick(g, "id"), num(pick(g, "home_points", "homePoints")), num(pick(g, "away_points", "awayPoints"))
        if gid is not None and hp is not None and ap is not None and hp != ap:
            gm[gid] = (pick(g, "home_team", "homeTeam"), 1.0 if hp > ap else 0.0)
    out = []
    for p in plays:
        gid = pick(p, "game_id", "gameId")
        if gid not in gm:
            continue
        per = num(p.get("period"))
        ck = p.get("clock") or {}
        sec = num(pick(ck, "minutes")), num(pick(ck, "seconds"))
        os_, ds = num(pick(p, "offense_score", "offenseScore")), num(pick(p, "defense_score", "defenseScore"))
        if per is None or per > 4 or None in sec or os_ is None or ds is None:
            continue
        home = gm[gid][0]
        off_home = pick(p, "offense") == home
        poss = 1.0 if off_home else -1.0
        ytg = num(pick(p, "yards_to_goal", "yardsToGoal"))
        out.append({"season": season, "game": str(gid), "y": gm[gid][1], "m": (os_ - ds) * poss, "t": secs_left("ncaaf", per, sec[0] * 60 + sec[1]),
                    "poss": poss, "fp": 0.0 if ytg is None else poss * (100.0 - ytg) / 100.0})
    return out


# ---------------------------------------------------------------- fetching (each returns states; all through Fetcher)
def fetch_nfl(f, season, max_games=None):
    url = "https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_%d.csv.gz" % season
    return parse_nfl(f.get(url, "nfl/play_by_play_%d.csv.gz" % season), season)


def fetch_nhl(f, season, max_games=None):
    """Season = the year it starts. Walks the schedule week by week from October to June, then each finished game."""
    ids, d = [], time.strptime("%d-10-01" % season, "%Y-%m-%d")
    day = time.mktime(d)
    end = time.mktime(time.strptime("%d-06-30" % (season + 1), "%Y-%m-%d"))
    seen = set()
    while day < end:
        ds = time.strftime("%Y-%m-%d", time.localtime(day))
        js = json.loads(f.get("https://api-web.nhle.com/v1/schedule/" + ds, "nhl/schedule_%s.json" % ds))
        for wk in js.get("gameWeek") or []:
            for g in wk.get("games") or []:
                if g.get("gameType") == 2 and g.get("gameState") in ("OFF", "FINAL") and g.get("id") not in seen:
                    seen.add(g["id"])
                    ids.append(g["id"])
        day += 7 * 86400
    out = []
    for gid in ids[:max_games]:
        js = json.loads(f.get("https://api-web.nhle.com/v1/gamecenter/%d/play-by-play" % gid, "nhl/pbp_%d.json" % gid))
        out.extend(parse_nhl(js, season, gid))
    return out


def fetch_espn(f, sport, season, max_games=None):
    """Season = the year it ends (ESPN's convention). Scoreboard per week of dates, then each finished game's summary."""
    path = "nba" if sport == "nba" else "mens-college-basketball"
    start = time.strptime("%d-10-15" % (season - 1), "%Y-%m-%d") if sport == "nba" else time.strptime("%d-11-01" % (season - 1), "%Y-%m-%d")
    end = time.strptime("%d-04-15" % season, "%Y-%m-%d") if sport == "nba" else time.strptime("%d-03-20" % season, "%Y-%m-%d")
    day, last = time.mktime(start), time.mktime(end)
    ids, seen = [], set()
    while day < last and (max_games is None or len(ids) < max_games):
        ds = time.strftime("%Y%m%d", time.localtime(day))
        url = "https://site.api.espn.com/apis/site/v2/sports/basketball/%s/scoreboard?dates=%s&limit=400" % (path, ds)
        js = json.loads(f.get(url, "%s/scoreboard_%s.json" % (sport, ds)))
        for e in js.get("events") or []:
            st = ((e.get("status") or {}).get("type") or {})
            if st.get("completed") and e.get("id") not in seen:
                seen.add(e["id"])
                ids.append(e["id"])
        day += 86400
    out = []
    for gid in ids[:max_games]:
        url = "https://site.api.espn.com/apis/site/v2/sports/basketball/%s/summary?event=%s" % (path, gid)
        js = json.loads(f.get(url, "%s/summary_%s.json" % (sport, gid)))
        out.extend(parse_espn_basket(js, season, sport))
    return out


def fetch_cfbd(f, season, max_games=None):
    if not f.key:
        raise Unavailable("CollegeFootballData needs a key in the CFBD_API_KEY environment variable")
    games = json.loads(f.get("https://api.collegefootballdata.com/games?year=%d&seasonType=regular" % season, "ncaaf/games_%d.json" % season))
    out = []
    for wk in range(1, 16):
        plays = json.loads(f.get("https://api.collegefootballdata.com/plays?year=%d&week=%d&seasonType=regular" % (season, wk), "ncaaf/plays_%d_%d.json" % (season, wk)))
        out.extend(parse_cfbd(plays, games, season))
    return out


def fetch_sport(f, sport, season, max_games=None):
    if sport == "nfl":
        return fetch_nfl(f, season, max_games)
    if sport == "nhl":
        return fetch_nhl(f, season, max_games)
    if sport in ("nba", "ncaamb"):
        return fetch_espn(f, sport, season, max_games)
    if sport == "ncaaf":
        return fetch_cfbd(f, season, max_games)
    raise Unavailable("unknown sport " + sport)


# ---------------------------------------------------------------- the cache of parsed states
def states_path(cache, sport, season):
    return Path(cache) / "states" / ("%s_%d.json.gz" % (sport, season))


def save_states(cache, sport, season, states):
    cols = ["season", "game", "y", "m", "t"] + list(EXTRAS[sport])
    p = states_path(cache, sport, season)
    p.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(p, "wt") as fh:
        json.dump({"cols": cols, "rows": [[s[c] for c in cols] for s in states]}, fh, separators=(",", ":"))


def load_states(cache, sport, seasons):
    out = []
    for se in seasons:
        p = states_path(cache, sport, se)
        if not p.exists():
            continue
        with gzip.open(p, "rt") as fh:
            d = json.load(fh)
        out.extend(dict(zip(d["cols"], r)) for r in d["rows"])
    return out


# ---------------------------------------------------------------- the model
def feature_names(sport):
    return (["m*u", "m"] + ["m*max(0,t-%.2f)" % k for k in KNOTS] + list(("poss", "poss*fp") if sport in ("nfl", "ncaaf")
            else ("pp", "pp*t", "shots/10") if sport == "nhl" else ("m*u*pace",)) + ["const"])


def features(sport, s):
    """The model's inputs for one state, from the HOME team's view: margin x time left (1/(sqrt(t)+0.1) and a hinge
    spline) plus the sport's extras, and a constant (home edge)."""
    m, t = s["m"], s["t"]
    u = 1.0 / (math.sqrt(t) + 0.1)
    x = [m * u, m] + [m * max(0.0, t - k) for k in KNOTS]
    if sport in ("nfl", "ncaaf"):
        x += [s["poss"], s["poss"] * s["fp"]]
    elif sport == "nhl":
        x += [s["pp"], s["pp"] * t, s["shots"] / 10.0]
    else:
        x += [m * u * s["pace"]]
    return x + [1.0]


def fit(sport, states, ridge=1.0, max_rows=MAX_ROWS, seed=1):
    """Coefficients (list, in feature_names order) from `states`, or None. A fixed-seed sample of at most max_rows."""
    rows = states
    if len(rows) > max_rows:
        rows = random.Random(seed).sample(rows, max_rows)
    return L.fit_logistic([features(sport, s) for s in rows], [s["y"] for s in rows], ridge=ridge)


def predict(sport, w, s):
    return L.sigmoid(sum(a * b for a, b in zip(w, features(sport, s))))


def fold_coef(sport, states, held, **kw):
    """The coefficients used to score season `held`: fitted on every OTHER season only."""
    return fit(sport, [s for s in states if s["season"] != held], **kw)


def loso(sport, states, **kw):
    """Leave-one-season-out. Returns {season: {"coef", "n", "brier", "logloss", "base_brier", "games"}} for each season."""
    out = {}
    for se in sorted({s["season"] for s in states}):
        w = fold_coef(sport, states, se, **kw)
        test = [s for s in states if s["season"] == se]
        if w is None or not test:
            continue
        tr_rate = sum(s["y"] for s in states if s["season"] != se) / max(1, sum(1 for s in states if s["season"] != se))
        ps = [predict(sport, w, s) for s in test]
        out[se] = {"coef": w, "n": len(test), "games": len({s["game"] for s in test}),
                   "brier": sum(L.sq(p, s["y"]) for p, s in zip(ps, test)) / len(test),
                   "logloss": sum(L.ll(p, s["y"]) for p, s in zip(ps, test)) / len(test),
                   "base_brier": sum(L.sq(tr_rate, s["y"]) for s in test) / len(test), "preds": ps, "test": test}
    return out


def calibration_table(preds, ys, bins=10):
    cells = {}
    for p, y in zip(preds, ys):
        c = cells.setdefault(min(int(p * bins), bins - 1), [0, 0.0, 0.0])
        c[0] += 1
        c[1] += p
        c[2] += y
    return [{"bin": "%d-%d%%" % (b * 100 // bins, (b + 1) * 100 // bins), "n": c[0], "mean_pred": round(c[1] / c[0], 4),
             "observed": round(c[2] / c[0], 4)} for b, c in sorted(cells.items())]


def run_fit(sport, cache, seasons, out_path, say=print, **kw):
    """Fit one sport from the cache; prints RESULT lines; returns its entry for live_q_coef.json or None."""
    seasons = seasons or sorted({int(p.stem.split("_")[1].split(".")[0]) for p in (Path(cache) / "states").glob(sport + "_*.json.gz")}) \
        if (Path(cache) / "states").is_dir() else []
    states = load_states(cache, sport, seasons)
    if not states:
        say("RESULT fit sport=%s SKIPPED no cached games (run: hist_bootstrap.py fetch --sport %s --seasons ...)" % (sport, sport))
        return None
    have = sorted({s["season"] for s in states})
    if len(have) < 2:
        say("RESULT fit sport=%s SKIPPED needs 2+ seasons for a leave-one-season-out test (have %d)" % (sport, len(have)))
        return None
    res = loso(sport, states, **kw)
    if not res:
        say("RESULT fit sport=%s SKIPPED the fit was not possible (too little data or one outcome only)" % sport)
        return None
    pooled_p = [p for r in res.values() for p in r["preds"]]
    pooled_t = [s for r in res.values() for s in r["test"]]
    n = len(pooled_t)
    br = sum(L.sq(p, s["y"]) for p, s in zip(pooled_p, pooled_t)) / n
    base = sum(r["base_brier"] * r["n"] for r in res.values()) / n
    say("RESULT fit sport=%s seasons=%d states=%d games=%d oos_brier=%.4f base_rate_brier=%.4f oos_logloss=%.4f (leave-one-season-out)"
        % (sport, len(res), n, sum(r["games"] for r in res.values()), br, base, sum(L.ll(p, s["y"]) for p, s in zip(pooled_p, pooled_t)) / n))
    for se, r in sorted(res.items()):
        say("RESULT fit_season sport=%s season=%d games=%d states=%d brier=%.4f base_rate_brier=%.4f" % (sport, se, r["games"], r["n"], r["brier"], r["base_brier"]))
    for lo, hi, name in L.BUCKETS:
        sub = [(p, s) for p, s in zip(pooled_p, pooled_t) if lo <= s["t"] < hi]
        if sub:
            say("RESULT fit_bucket sport=%s time_left=%s states=%d oos_brier=%.4f" % (sport, name, len(sub), sum(L.sq(p, s["y"]) for p, s in sub) / len(sub)))
    cal = calibration_table(pooled_p, [s["y"] for s in pooled_t])
    for c in cal:
        say("RESULT fit_calibration sport=%s bin=%s states=%d mean_pred=%.4f observed=%.4f" % (sport, c["bin"], c["n"], c["mean_pred"], c["observed"]))
    w = fit(sport, states, **kw)
    return {"features": feature_names(sport), "knots": list(KNOTS), "coef": [round(x, 6) for x in w], "seasons": have, "states": len(states),
            "oos_brier": round(br, 5), "base_rate_brier": round(base, 5), "calibration": cal,
            "form": "home win chance = sigmoid(sum(coef * features)); u = 1/(sqrt(t)+0.1), t = share of regulation left, margin from the home side"}


def write_coef(path, entries):
    """Merge `entries` ({sport: entry}) into live_q_coef.json (other sports already there are kept)."""
    p = Path(path)
    doc = {"version": 1, "note": "offline fit, nothing in the app reads this", "sports": {}}
    try:
        old = json.loads(p.read_text())
        if isinstance(old, dict) and isinstance(old.get("sports"), dict):
            doc["sports"].update(old["sports"])
    except (OSError, ValueError):
        pass
    doc["sports"].update(entries)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True))
    os.replace(tmp, p)


# ---------------------------------------------------------------- command line
def parse_seasons(s):
    out = []
    for part in str(s or "").split(","):
        if re.fullmatch(r"\d{4}-\d{4}", part):
            a, b = map(int, part.split("-"))
            out.extend(range(a, b + 1))
        elif re.fullmatch(r"\d{4}", part):
            out.append(int(part))
        elif part:
            raise SystemExit("--seasons: use 2022 or 2019-2023 or 2019,2021")
    return sorted(set(out))


def main(argv=None, fetcher=None, say=print):
    ap = argparse.ArgumentParser(description="Public game history -> a per-sport win chance fitted leave-one-season-out (offline).")
    ap.add_argument("cmd", choices=("fetch", "fit"))
    ap.add_argument("--sport", choices=SPORTS)
    ap.add_argument("--all", action="store_true", help="every sport")
    ap.add_argument("--seasons", help="2022 or 2019-2023 (basketball: the year the season ends; NHL: the year it starts)")
    ap.add_argument("--cache", default=str(CACHE_DEFAULT))
    ap.add_argument("--out", help="live_q_coef.json path (default: in the cache folder)")
    ap.add_argument("--max-games", type=int, help="fetch: stop a season after this many games (NHL, basketball)")
    ap.add_argument("--max-rows", type=int, default=MAX_ROWS)
    a = ap.parse_args(argv)
    if not (a.sport or a.all):
        ap.error("give --sport or --all")
    sports = SPORTS if a.all else (a.sport,)
    seasons = parse_seasons(a.seasons)
    cache = Path(a.cache).expanduser()
    if a.cmd == "fetch":
        if not seasons:
            ap.error("fetch needs --seasons")
        f = fetcher or Fetcher(cache, key=os.environ.get("CFBD_API_KEY") or None)
        for sp in sports:
            for se in seasons:
                if states_path(cache, sp, se).exists():
                    say("RESULT fetch sport=%s season=%d cached" % (sp, se))
                    continue
                try:
                    st = fetch_sport(f, sp, se, a.max_games)
                except Unavailable as err:
                    say("RESULT fetch sport=%s season=%d SKIPPED %s" % (sp, se, err))
                    continue
                if not st:
                    say("RESULT fetch sport=%s season=%d SKIPPED the source returned no usable games" % (sp, se))
                    continue
                save_states(cache, sp, se, st)
                say("RESULT fetch sport=%s season=%d states=%d games=%d requests=%d" % (sp, se, len(st), len({s["game"] for s in st}), f.requests))
        return 0
    entries = {}
    for sp in sports:
        e = run_fit(sp, cache, seasons, None, say=say, max_rows=a.max_rows)
        if e:
            entries[sp] = e
    if entries:
        out = Path(a.out).expanduser() if a.out else cache / "live_q_coef.json"
        write_coef(out, entries)
        say("RESULT wrote live_q_coef.json sports=%s" % ",".join(sorted(entries)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
