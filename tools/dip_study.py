#!/usr/bin/env python3
"""Favorite-dip study (issue #1309): offline, measure-only, no trading, no keys.

Pete's hypothesis: a heavy pregame favorite that falls behind early (the opponent scores first, or it trails by N) has
its price pushed down further than the new game state warrants; buying the favorite at the dip and selling the recovery
with a RESTING sell (no wait for resolution) nets a profit after fees.

This tool never trades and holds no Kalshi key. Data comes from the watch-all recorder tables the production Mac already
keeps (`bp_mkt` and `bp_path`: a price path per market, with the score lead and the share of the game left), read over the
existing read-only, credential-scrubbed log window (docs/LOG_ACCESS.md, `tools/read_prod_logs.py`). Only those two tables
are ever asked for (enforced in `_sql_ok`); nothing about money, balances, bets or orders is read.

    python3 tools/dip_study.py fetch  [--db PATH]            # one-time/resumable copy of win-market paths to a local file
    python3 tools/dip_study.py report [--db PATH] [--out summary.json] [--boot N]

`fetch` is resumable and rate-limited (the window allows 30 answers a minute; this uses at most about 25). `report` reads
only the local file. The data file lives OUTSIDE the repo (`~/dev/research/dip-study/`); the repo keeps aggregate numbers
only. Python 3.9 compatible. See docs/design/favorite_dip_study.md for the model, the caveats and the findings.
"""
import argparse
import json
import math
import os
import random
import re
import sqlite3
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB = os.path.expanduser("~/dev/research/dip-study/dip.sqlite")
BP_SCALE = 1000.0                       # the recorder stores whole tenths of a cent (BP_SCALE in the engine)
FEE_RATE = 0.07                         # Kalshi standard taker fee: ceil(0.07 * n * p * (1 - p)) dollars-in-cents
N_CONTRACTS = 100                       # fee rounding is done on a 100-contract order, as in tools/kalshi_history_replay.py
FETCH_GAP = 2.4                         # seconds between answers: under the window's 30 a minute
TABLES_OK = ("bp_mkt", "bp_path")       # the only tables this tool may ask the Mac for

# ---- fetch (the only part that touches the network; read-only SELECTs on the two recorder tables) -----------------------


def _sql_ok(sql):
    """One SELECT that names only the recorder tables. Anything else is refused before a request is made."""
    s = " ".join(str(sql).split())
    if not re.match(r"^select\s", s, re.I) or ";" in s.rstrip(";") or "--" in s or "/*" in s:
        return False
    words = re.findall(r"\b(?:from|join)\s+([A-Za-z_][A-Za-z0-9_]*)", s, re.I)
    return bool(words) and all(w.lower() in TABLES_OK for w in words)


def ask(sql, fetch_db, creds, sleep=time.sleep, tries=6):
    """One read-only question; waits and retries on 429/503 (the window's own limits). `fetch_db(url, tok, sql=..., limit=...)`
    is tools/read_prod_logs.fetch_db (a fake one in the tests)."""
    if not _sql_ok(sql):
        raise ValueError("refused: only SELECTs on bp_mkt / bp_path are allowed")
    last = None
    for k in range(tries):
        try:
            return fetch_db(creds[0], creds[1], sql=sql, limit=1000)
        except Exception as err:            # read_prod_logs.Failed carries .again for worth-retrying
            last = err
            if not getattr(err, "again", False):
                raise
            sleep(20 * (k + 1))
    raise last


def open_db(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("create table if not exists mk(id integer primary key, ticker text, ev text, sp text, kick integer, "
               "first integer, result integer, rs integer)")
    db.execute("create table if not exists pp(m integer, ts integer, bid integer, ask integer, fb integer, fk integer, "
               "ld integer, pt integer, fr integer, st integer)")
    db.execute("create index if not exists pp_m on pp(m, ts)")
    db.execute("create table if not exists meta(k text primary key, v text)")
    return db


def _meta(db, k, default=None):
    r = db.execute("select v from meta where k=?", (k,)).fetchone()
    return r[0] if r else default


def _setmeta(db, k, v):
    db.execute("insert or replace into meta values(?,?)", (k, str(v)))
    db.commit()


def fetch_all(db, fetch_db, creds, sleep=time.sleep, log=print, max_requests=100000):
    """Copy every settled win market and its price path. Resumable: the market list and the (market, ts) cursor are kept."""
    n_req = 0
    while True:                                                      # 1. the market list (small)
        last = int(_meta(db, "mk_last", 0))
        ans = ask("select id, ticker, ev, sp, kick, first, result, rs from bp_mkt where kind='win' and result is not null "
                  f"and id > {last} order by id limit 1000", fetch_db, creds, sleep)
        n_req += 1
        rows = ans.get("rows") or []
        for r in rows:
            db.execute("insert or replace into mk values(?,?,?,?,?,?,?,?)", r)
        if rows:
            _setmeta(db, "mk_last", rows[-1][0])
        log(f"markets: +{len(rows)}")
        sleep(FETCH_GAP)
        if len(rows) < 1000 or n_req >= max_requests:
            break
    ids = [r[0] for r in db.execute("select id from mk order by id")]
    done = int(_meta(db, "pp_m", 0))
    cur_ts = int(_meta(db, "pp_ts", 0))
    todo = [i for i in ids if i >= done]
    k = 0
    while k < len(todo) and n_req < max_requests:
        chunk = todo[k:k + 12]
        lst = ",".join(str(i) for i in chunk)
        ans = ask("select m, ts, bid, ask, fb, fk, ld, pt, fr, st from bp_path where m in (" + lst + ") and "
                  f"(m > {chunk[0]} or ts > {cur_ts}) order by m, ts limit 1000",
                  fetch_db, creds, sleep)
        n_req += 1
        rows = ans.get("rows") or []
        for r in rows:
            db.execute("insert into pp values(?,?,?,?,?,?,?,?,?,?)", r)
        if rows and (ans.get("truncated") or len(rows) >= 1000):     # resume inside the chunk from the last row seen
            done, cur_ts = rows[-1][0], rows[-1][1]
            todo = [i for i in ids if i >= done]
            k = 0
        else:
            k += len(chunk)
            done, cur_ts = (todo[k] if k < len(todo) else (chunk[-1] + 1)), 0
        _setmeta(db, "pp_m", done)
        _setmeta(db, "pp_ts", cur_ts)
        if n_req % 20 == 0:
            log(f"paths: market id {done} of {ids[-1] if ids else 0} ({n_req} requests)")
        sleep(FETCH_GAP)
    db.commit()
    return n_req


def main_fetch(a):
    sys.path.insert(0, HERE)
    import read_prod_logs as R
    creds = R.settings()
    db = open_db(a.db)
    n = fetch_all(db, R.fetch_db, creds)
    print(f"done: {n} requests; markets {db.execute('select count(*) from mk').fetchone()[0]}, "
          f"path rows {db.execute('select count(*) from pp').fetchone()[0]}")
    return 0



# ---- public history lens: Kalshi's public candles (the cache tools/kalshi_history_replay.py fills) + ESPN's public score
# ---- timeline (one request per date and per game, 1 a second, no key). Used because the recorder only holds ~3 weeks.

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/"
ESPN_PATH = {"NBA": "basketball/nba", "NFL": "football/nfl", "NHL": "hockey/nhl", "MLB": "baseball/mlb"}
ESPN_URL_OK = re.compile(r"^https://site\.api\.espn\.com/apis/site/v2/sports/(basketball/nba|football/nfl|hockey/nhl|"
                         r"baseball/mlb)/(scoreboard\?dates=\d{8}|summary\?event=\d{1,12})$")
ESPN_UA = "dip-study/1.0 (offline research; public ESPN scoreboard and summary; <=1 req/s)"
ALIAS = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS", "PHO": "PHX", "TB": "TBL",
         "NJ": "NJD", "LA": "LAK", "SJ": "SJS", "MON": "MTL", "CLB": "CBJ", "CHW": "CWS", "AZ": "ARI", "ATH": "OAK",
         "KC": "KCR", "SD": "SDP", "SF": "SFG", "JAC": "JAX", "LVR": "LV", "WAS": "WAS"}
MONTHS = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
EVENT_RE = re.compile(r"^[A-Z0-9]+-(\d{2})([A-Z]{3})(\d{2})([A-Z0-9]+)$")


def canon(code):
    c = str(code or "").upper()
    return ALIAS.get(c, c)


def event_parts(event):
    """('YYYYMMDD', 'LALMIN') from a Kalshi game event ticker, or None."""
    m = EVENT_RE.match(event or "")
    if not m or m.group(2) not in MONTHS:
        return None
    return "20%s%02d%s" % (m.group(1), MONTHS[m.group(2)], m.group(3)), m.group(4)


def split_codes(code, abbrs):
    """The (a, b) split of a run-together team code whose two halves are both real abbreviations of one game, or None.
    Kalshi writes the pair as one run (LALMIN); both orders are tried, the halves are 2 to 4 letters."""
    for k in (3, 2, 4, 5):
        a, b = code[:k], code[k:]
        if canon(a) in abbrs and canon(b) in abbrs and canon(a) != canon(b):
            return a, b
    return None


def timeline(plays):
    """[(unix ts, home score, away score)] each time the score changes (and the first play), from ESPN plays with a
    wallclock; plus (start, end). Plays without a wallclock or numeric scores are skipped."""
    import datetime as dt
    out, prev, lo, hi = [], None, None, None
    for p in plays or ():
        w, h, a = p.get("wallclock"), p.get("homeScore"), p.get("awayScore")
        if not w or not isinstance(h, (int, float)) or not isinstance(a, (int, float)):
            continue
        try:
            t = int(dt.datetime.strptime(w[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp())
        except ValueError:
            continue
        lo = t if lo is None else min(lo, t)
        hi = t if hi is None else max(hi, t)
        if prev is None or (h, a) != prev:
            out.append((t, int(h), int(a)))
            prev = (h, a)
    out.sort()
    return out, lo, hi


def summary_plays(d):
    """The play list of an ESPN summary: top-level `plays` (basketball, hockey, baseball) or, for football, the plays inside
    each drive (`drives.previous` and `drives.current`), in order."""
    if d.get("plays"):
        return d["plays"]
    out = []
    dr = d.get("drives") or {}
    for blk in list(dr.get("previous") or ()) + ([dr["current"]] if isinstance(dr.get("current"), dict) else []):
        out.extend(blk.get("plays") or ())
    return out


class Espn:
    """A polite public GET client: only the two ESPN paths above, one request a second, every answer cached on disk."""

    def __init__(self, cache, opener=None, sleep=time.sleep, gap=1.0):
        self.cache, self.sleep, self.gap, self.last, self.requests = cache, sleep, gap, 0.0, 0
        if opener is None:
            import urllib.request
            opener = urllib.request.urlopen
        self.opener = opener

    def get(self, url):
        if not ESPN_URL_OK.match(url):
            raise ValueError("refused: not an allowed ESPN path")
        import urllib.request
        wait = self.gap - (time.time() - self.last)
        if wait > 0:
            self.sleep(wait)
        self.last = time.time()
        self.requests += 1
        req = urllib.request.Request(url, headers={"User-Agent": ESPN_UA, "Accept": "application/json"})
        with self.opener(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))


def _gz_write(path, obj):
    import gzip
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, path)


def _gz_read(path):
    import gzip
    with gzip.open(path, "rt") as f:
        return json.load(f)


def kalshi_events(kcache, sport):
    """{event: {"date", "code", "markets": [(ticker, suffix, result 1/0)]}} from the replay tool's cached market list."""
    path = os.path.join(kcache, "lists", "KX%sGAME.json.gz" % sport)
    if not os.path.exists(path):
        return {}
    out = {}
    for m in _gz_read(path):
        ev = m.get("event")
        if m.get("result") not in ("yes", "no") or not m.get("close") or not ev:
            continue
        ep = event_parts(ev)
        if not ep:
            continue
        e = out.setdefault(ev, {"date": ep[0], "code": ep[1], "markets": []})
        e["markets"].append((m["ticker"], m["ticker"].rsplit("-", 1)[-1], 1 if m["result"] == "yes" else 0))
    return out


def espn_day(cl, sport, ymd):
    path = os.path.join(cl.cache, "espn", sport, "sb_%s.json.gz" % ymd)
    if os.path.exists(path):
        return _gz_read(path)
    d = cl.get("%s%s/scoreboard?dates=%s" % (ESPN_BASE, ESPN_PATH[sport], ymd))
    games = []
    for e in d.get("events") or ():
        comp = (e.get("competitions") or [{}])[0].get("competitors") or []
        t = {c.get("homeAway"): (c.get("team") or {}).get("abbreviation") for c in comp}
        games.append({"id": str(e.get("id")), "home": t.get("home"), "away": t.get("away"),
                      "done": bool(((e.get("status") or {}).get("type") or {}).get("completed"))})
    _gz_write(path, games)
    return games


def espn_game(cl, sport, eid):
    path = os.path.join(cl.cache, "espn", sport, "g_%s.json.gz" % eid)
    if os.path.exists(path):
        rec = _gz_read(path)
        if rec.get("tl"):                      # an empty cached timeline is fetched again (an old failure or a format gap)
            return rec
    d = cl.get("%ssummary?event=%s" % (ESPN_BASE + ESPN_PATH[sport] + "/", eid))
    tl, lo, hi = timeline(summary_plays(d))
    rec = {"id": eid, "tl": tl, "start": lo, "end": hi}
    _gz_write(path, rec)
    return rec


def espn_fetch(cl, kcache, sport, log=print, limit=None, since=""):
    """For every cached Kalshi game of `sport`: find its ESPN game (same date +/- 1 day, both team codes) and keep its
    score timeline. Writes espn/<sport>/map.json.gz ({event: {"id", "home", "away"}}). Returns (matched, total)."""
    evs = kalshi_events(kcache, sport)
    mp_path = os.path.join(cl.cache, "espn", sport, "map.json.gz")
    mp = _gz_read(mp_path) if os.path.exists(mp_path) else {}
    for ev, g in sorted(mp.items()):             # mapped games whose score timeline never arrived get one more try
        gp = os.path.join(cl.cache, "espn", sport, "g_%s.json.gz" % g["id"]) if g else None
        if gp and (not os.path.exists(gp) or not _gz_read(gp).get("tl")):
            try:
                espn_game(cl, sport, g["id"])
            except Exception as err:
                log("espn %s game %s: %s" % (sport, g["id"], type(err).__name__))
    todo = [e for e in sorted(evs) if e not in mp and evs[e]["date"] >= since]
    if limit:
        todo = todo[:limit]
    for n, ev in enumerate(todo, 1):
        d, code = evs[ev]["date"], evs[ev]["code"]
        hit = None
        for shift in (0, -1, 1):
            import datetime as dt
            ymd = (dt.datetime.strptime(d, "%Y%m%d") + dt.timedelta(days=shift)).strftime("%Y%m%d")
            try:
                games = espn_day(cl, sport, ymd)
            except Exception as err:          # one bad day does not stop the rest; it is counted as unmatched
                log("espn %s %s: %s" % (sport, ymd, type(err).__name__))
                continue
            for g in games:
                ab = {canon(g["home"]), canon(g["away"])}
                sp = split_codes(code, ab)
                if sp and g["done"]:
                    hit = {"id": g["id"], "home": canon(g["home"]), "away": canon(g["away"])}
                    break
            if hit:
                break
        if hit:
            try:
                espn_game(cl, sport, hit["id"])
            except Exception as err:
                log("espn %s game %s: %s" % (sport, hit["id"], type(err).__name__))
                hit = None
        mp[ev] = hit or {}
        if n % 50 == 0:
            _gz_write(mp_path, mp)
            log("espn %s: %d/%d games (%d requests)" % (sport, n, len(todo), cl.requests))
    _gz_write(mp_path, mp)
    return sum(1 for v in mp.values() if v), len(mp)


def public_markets(kcache, ecache, sport):
    """Market paths for the public lens: Kalshi 1-minute candles joined to the ESPN score timeline by wall-clock time. One
    dict per market (both sides of a game are separate favourite candidates). Reads disk only."""
    sys.path.insert(0, HERE)
    import kalshi_history_replay as K
    mp_path = os.path.join(ecache, "espn", sport, "map.json.gz")
    if not os.path.exists(mp_path):
        return [], {"games": 0}
    mp = _gz_read(mp_path)
    evs = kalshi_events(kcache, sport)
    out, gate = [], {"games": len(evs), "matched": 0, "with_candles": 0, "no_timeline": 0}
    for ev, info in evs.items():
        g = mp.get(ev)
        if not g:
            continue
        gate["matched"] += 1
        gp = os.path.join(ecache, "espn", sport, "g_%s.json.gz" % g["id"])
        if not os.path.exists(gp):
            continue
        tl = _gz_read(gp)
        if not tl.get("tl") or tl.get("start") is None:
            gate["no_timeline"] += 1
            continue
        for ticker, suf, res in info["markets"]:
            cf = K.candle_file(Path(kcache), ticker)
            if not cf.exists():
                continue
            rows = K.read_gz(cf)["rows"]
            if not rows:
                continue
            side = "home" if canon(suf) == g["home"] else "away" if canon(suf) == g["away"] else None
            if side is None:
                continue
            gate["with_candles"] += 1
            out.append(path_from_candles(sport, ev, ticker, res, side, K.Series(rows), tl))
    return [m for m in out if m], gate


def path_from_candles(sport, game, ticker, res, side, s, tl):
    """Rows (ts, bid c, ask c, lead, total) from one candle series, only where both quotes are fresh (<=10 min)."""
    starts = [x[0] for x in tl["tl"]]
    t0, t1 = tl["start"], tl["end"] or tl["start"]
    rows = []
    import bisect
    for i, t in enumerate(s.ts):
        if s.bid[i] is None or s.ask[i] is None or t - s.bid_ts[i] > 600 or t - s.ask_ts[i] > 600:
            continue
        b, a = s.bid[i] / 100.0, s.ask[i] / 100.0
        if t < t0:
            rows.append((t, b, a, None, None))
        elif t <= t1 + 60:
            k = bisect.bisect_right(starts, t) - 1
            h, aw = (tl["tl"][k][1], tl["tl"][k][2]) if k >= 0 else (0, 0)
            rows.append((t, b, a, (h - aw) if side == "home" else (aw - h), h + aw))
    return make_market("public", sport, game, ticker, res, t0, rows)


class MPath:
    __slots__ = ("src", "sport", "game", "ticker", "res", "t0", "pre", "rows", "min_ld")


def make_market(src, sport, game, ticker, res, t0, rows):
    """A market path ready for the study: the pregame mid is the last two-sided quote in the hour before the start; rows
    before the start are dropped. None when there is no pregame quote or no in-play row with a known lead."""
    pre = None
    for r in rows:
        if r[0] <= t0 and r[0] >= t0 - 3600:
            pre = (r[1] + r[2]) / 2.0
    play = [r for r in rows if r[0] > t0 and r[3] is not None]
    if pre is None or len(play) < 5:
        return None
    m = MPath()
    m.src, m.sport, m.game, m.ticker, m.res, m.t0, m.pre, m.rows = src, sport, game, ticker, res, t0, pre, play
    m.min_ld = min(r[3] for r in play)
    return m


def recorder_markets(db, include_implied=False):
    """Market paths from the local copy of the recorder tables (prices are thousandths of a dollar -> cents)."""
    out, gate = [], {"markets": 0, "no_path": 0, "implied_dropped": 0}
    for (mid, ticker, ev, sp, kick, first, res, rs) in db.execute("select id, ticker, ev, sp, kick, first, result, rs from mk "
                                                                  "order by id").fetchall():
        gate["markets"] += 1
        if rs == 9 and not include_implied:
            gate["implied_dropped"] += 1
            continue
        raw = db.execute("select ts, bid, ask, ld, pt, st from pp where m=? order by ts", (mid,)).fetchall()
        rows, t0 = [], None
        for ts, b, a, ld, pt, st in raw:
            if st == 1 and t0 is None:
                t0 = ts
            rows.append((ts, b / 10.0 if b else None, a / 10.0 if a else None, ld if st == 1 else None, pt if st == 1 else None))
        if t0 is None:
            gate["no_path"] += 1
            continue
        if kick and kick < t0 and t0 - kick < 3 * 3600:
            t_pre = kick                       # the scheduled start; the first in-play row can be a few minutes later
        else:
            t_pre = t0
        rows = [r for r in rows if r[1] and r[2] and r[1] < r[2]]
        m = make_market("recorder", sp, ev, ticker, res, t_pre, rows)
        if m is None:
            gate["no_path"] += 1
            continue
        out.append(m)
    return out, gate


# ---- the study ---------------------------------------------------------------------------------------------------------

THRESHOLDS = (0.60, 0.65, 0.70, 0.80)          # pregame favourite probability (mid just before the start)
DROPS = (0, 5, 10, 15)                         # cents the price must be below the pregame mid at entry
TARGETS = (3, 5, 8, 12)                        # resting sell: entry price + this many cents
HORIZONS = (900, 2700, None)                   # seconds to wait for the sell (None = until the game ends)
MODES = ("A0", "A1", "M")                      # A0 taker at the ask now; A1 taker at the next row's ask; M resting bid
POLICIES = ("hold", "cut")                     # unfilled sell: hold to resolution, or sell at the bid when the horizon ends
TRIGGERS = {"basketball": (("first",), ("trail", 5), ("trail", 10)), "football": (("first",), ("trail", 7), ("trail", 14)),
            "hockey": (("first",), ("trail", 2)), "baseball": (("first",), ("trail", 2), ("trail", 3))}
FAMILY = {"nba": "basketball", "ncaamb": "basketball", "nfl": "football", "ncaaf": "football", "nhl": "hockey",
          "ahl": "hockey", "mlb": "baseball"}
ENTRY_MIN, ENTRY_MAX = 10.0, 95.0              # tradable ask range, cents
SCAN_S = 1200                                  # after the trigger, how long the price may take to reach the dip level
M_WAIT_S = 600                                 # how long the resting entry bid waits
HEADLINE = {"trig": ("first",), "drop": 5, "mode": "A1", "T": 5, "H": None, "pol": "hold"}   # fixed BEFORE looking at results
MIN_TRAIN, MIN_TEST_VERDICT, MIN_CI_GAMES = 15, 30, 20
XFEE = 1.0                                     # exit-fee multiplier (1 = taker fee on the sell too: the conservative choice)


def fee_c(p, mult=1.0):
    """Cents per contract of Kalshi's taker fee at price p (cents), rounded up to the cent on a 100-contract order."""
    q = p / 100.0
    return mult * math.ceil(round(7.0 * N_CONTRACTS * q * (1 - q), 6)) / N_CONTRACTS


def find_entry(m, trig, drop):
    """Row index of the entry, or None. 'first': the opponent has scored and the favourite trails at the first row with any
    points. ('trail', D): first row with lead <= -D. Then, within SCAN_S, the first row still behind whose mid is at least
    `drop` cents under the pregame mid and whose ask is tradable."""
    rows, k = m.rows, None
    if trig[0] == "first":
        for i, r in enumerate(rows):
            if r[4] and r[4] > 0:
                k = i if r[3] < 0 else None
                break
    else:
        for i, r in enumerate(rows):
            if r[3] <= -trig[1]:
                k = i
                break
    if k is None:
        return None
    for j in range(k, len(rows)):
        r = rows[j]
        if r[0] - rows[k][0] > SCAN_S:
            return None
        if r[3] < 0 and ENTRY_MIN <= r[2] <= ENTRY_MAX and m.pre - (r[1] + r[2]) / 2.0 >= drop:
            return j
    return None


def fill_entry(rows, i, mode):
    """(row index of the fill, price) or None."""
    if mode == "A0":
        return i, rows[i][2]
    if mode == "A1":
        j = i + 1
        if j < len(rows) and rows[j][0] - rows[i][0] <= 600 and ENTRY_MIN <= rows[j][2] <= ENTRY_MAX:
            return j, rows[j][2]
        return None
    p = rows[i][1]                                     # M: rest a bid at the current bid; filled when the ask comes down to it
    for j in range(i + 1, len(rows)):
        if rows[j][0] - rows[i][0] > M_WAIT_S:
            break
        if rows[j][2] <= p:
            return j, p
    return None


def make_trade(m, j, pe, state=None):
    """Everything needed to score any (target, horizon, policy) for one fill: when each target would have filled (resting
    sell fills on the first row whose bid reaches it) and the bid at each horizon's end."""
    rows, te = m.rows, m.rows[j][0]
    fills = {}
    for T in TARGETS:
        tgt = min(99.0, pe + T)
        fills[T] = None
        if tgt - pe >= 1.0:
            for r in rows[j + 1:]:
                if r[1] >= tgt:
                    fills[T] = (r[0] - te, tgt)
                    break
    cut = {}
    for H in HORIZONS:
        if H is None:
            cut[H] = None
            continue
        b = None
        for r in rows[j + 1:]:
            if r[0] - te > H:
                break
            b = r[1]
        cut[H] = b
    return {"game": m.game, "t": m.t0, "pe": pe, "res": m.res, "fills": fills, "cut": cut, "te": te - m.t0, "tk": m.ticker}


def net(tr, T, H, pol, xfee=XFEE):
    """(net cents per contract after fees, filled?) for one trade under one exit plan."""
    pe = tr["pe"]
    f = tr["fills"].get(T)
    if f is not None and (H is None or f[0] <= H):
        return f[1] - pe - fee_c(pe) - fee_c(f[1], xfee), True
    if pol == "cut" and H is not None and tr["cut"].get(H) is not None:
        b = tr["cut"][H]
        return b - pe - fee_c(pe) - fee_c(b, xfee), False
    return 100.0 * tr["res"] - pe - fee_c(pe), False


def treated_trades(markets, thr, trig, drop, mode):
    out = []
    for m in markets:
        if m.pre < thr * 100:
            continue
        i = find_entry(m, trig, drop)
        if i is None:
            continue
        f = fill_entry(m.rows, i, mode)
        if f is None:
            out.append(None)                            # signalled but the entry never filled: counts toward the fill rate
            continue
        out.append(make_trade(m, f[0], f[1]))
    return out


def valid_rows(m):
    return [i for i, r in enumerate(m.rows) if ENTRY_MIN <= r[2] <= ENTRY_MAX]


def control_trades(markets, thr, mode, elapsed, kind, drop, seed, k=4):
    """kind 'C1': favourites that never trailed (lead >= 0 on every row), entered at the same game time as the treated
    events (elapsed drawn from the treated list); 'C2': every favourite at a uniformly random valid in-play row;
    'C3': favourites currently NOT behind whose price is already `drop` cents under the pregame mid (needs drop > 0)."""
    rng = random.Random(seed)
    out = []
    for m in markets:
        if m.pre < thr * 100:
            continue
        if kind == "C1" and (m.min_ld < 0 or not elapsed):
            continue
        rows = valid_rows(m)
        if kind == "C3":
            if drop <= 0:
                return []
            for i in rows:
                r = m.rows[i]
                if r[3] >= 0 and m.pre - (r[1] + r[2]) / 2.0 >= drop:
                    f = fill_entry(m.rows, i, mode)
                    if f:
                        out.append(make_trade(m, f[0], f[1]))
                    break
            continue
        if not rows:
            continue
        for _ in range(k):
            if kind == "C1":
                e = rng.choice(elapsed)
                cand = [i for i in rows if m.rows[i][0] - m.t0 >= e]
                if not cand:
                    continue
                i = cand[0]
            else:
                i = rng.choice(rows)
            f = fill_entry(m.rows, i, mode)
            if f:
                out.append(make_trade(m, f[0], f[1]))
    return out


def summarize(trades, T, H, pol, boot=0, seed=1, xfee=XFEE):
    """n trades, games, mean net cents/contract, % of stake, win and fill rate, and a game-clustered bootstrap range."""
    rows = []
    for tr in trades:
        v, filled = net(tr, T, H, pol, xfee)
        rows.append((tr["game"], v, tr["pe"], filled, tr["res"]))
    n = len(rows)
    if not n:
        return {"n": 0, "games": 0}
    tot = sum(r[1] for r in rows)
    out = {"n": n, "games": len({r[0] for r in rows}), "mean_c": tot / n, "pct_stake": 100.0 * tot / sum(r[2] for r in rows),
           "fill": sum(1 for r in rows if r[3]) / n, "win": sum(1 for r in rows if r[1] > 0) / n,
           "res_rate": sum(r[4] for r in rows) / n, "avg_entry": sum(r[2] for r in rows) / n}
    if boot and out["games"] >= MIN_CI_GAMES:               # fewer games than this: no range is shown (it would look tighter than it is)
        by = {}
        for g, v, *_ in rows:
            a = by.setdefault(g, [0.0, 0])
            a[0] += v
            a[1] += 1
        out["ci"] = boot_ci(list(by.values()), boot, seed)
    return out


def boot_ci(groups, boot, seed):
    """95% range of sum/count over groups [(sum, n)] resampled with replacement (game-clustered)."""
    rng = random.Random(seed)
    k, vals = len(groups), []
    if k < 2:
        return None
    for _ in range(boot):
        s = c = 0
        for _ in range(k):
            g = groups[rng.randrange(k)]
            s += g[0]
            c += g[1]
        vals.append(s / c)
    vals.sort()
    return [vals[int(0.025 * boot)], vals[min(boot - 1, int(0.975 * boot))]]


def diff_ci(a, b, boot, seed):
    """Treated minus control, each resampled by game. None when either has fewer than 2 games."""
    def groups(trs, T, H, pol):
        by = {}
        for tr in trs:
            v, _ = net(tr, T, H, pol)
            x = by.setdefault(tr["game"], [0.0, 0])
            x[0] += v
            x[1] += 1
        return list(by.values())
    ga, gb = groups(*a), groups(*b)
    if len(ga) < 2 or len(gb) < 2:
        return None
    rng = random.Random(seed)
    vals = []
    for _ in range(boot):
        def one(g):
            s = c = 0
            for _ in range(len(g)):
                x = g[rng.randrange(len(g))]
                s += x[0]
                c += x[1]
            return s / c
        vals.append(one(ga) - one(gb))
    vals.sort()
    return [vals[int(0.025 * boot)], vals[min(boot - 1, int(0.975 * boot))]]


def split_time(markets, frac=0.7):
    """Time-based out-of-sample cut: games sorted by start, the first 70% are the selection ('train') period."""
    ts = sorted({(m.t0, m.game) for m in markets})
    if not ts:
        return None
    return ts[min(len(ts) - 1, int(len(ts) * frac))][0]


def verdict(test, c1, c2, d1, d2):
    """Plain-words verdict for one cell on its OUT-OF-SAMPLE games. A lead needs: >= MIN_TEST_VERDICT games, the test mean
    above zero with its range above zero, and the range of (treated minus control) above zero against BOTH controls."""
    if not test or test.get("games", 0) < MIN_TEST_VERDICT:
        return "n too small (%d test games, need %d)" % (test.get("games", 0) if test else 0, MIN_TEST_VERDICT)
    ci = test.get("ci")
    if not ci or ci[0] <= 0:
        return "no edge shown (mean %+.1fc, range does not clear zero)" % test["mean_c"]
    if not d1 or not d2 or d1[0] <= 0 or d2[0] <= 0:
        return "beats zero but not both controls: general drift, not a dip edge"
    return "LEAD (clears zero and both controls; still needs a second sample)"


def study_sport(markets, boot=300, seed=11, log=print):
    """The whole sweep for one sport's markets. Returns the aggregates only."""
    fam = FAMILY.get(markets[0].sport, "basketball") if markets else "basketball"
    cut = split_time(markets)
    res = {"games": len({m.game for m in markets}), "markets": len(markets), "cut": cut, "cells": [], "headline": []}
    cells, tcache = [], {}
    for thr in THRESHOLDS:
        for trig in TRIGGERS[fam]:
            for drop in DROPS:
                for mode in MODES:
                    trs = treated_trades(markets, thr, trig, drop, mode)
                    sig = len(trs)
                    got = [t for t in trs if t]
                    tcache[(thr, trig, drop, mode)] = got
                    if not got:
                        continue
                    for T in TARGETS:
                        for H in HORIZONS:
                            for pol in POLICIES:
                                if H is None and pol == "cut":
                                    continue
                                a = summarize([t for t in got if t["t"] < cut], T, H, pol)
                                cells.append({"thr": thr, "trig": list(trig), "drop": drop, "mode": mode, "T": T, "H": H,
                                              "pol": pol, "signals": sig, "filled_entries": len(got),
                                              "train": a, "n_all": len({t["game"] for t in got}),
                                              "test_games": len({t["game"] for t in got if t["t"] >= cut})})
    res["n_cells"] = len(cells)
    # --- pre-registered headline per threshold (all games, then the test period alone), with both controls
    for thr in THRESHOLDS:
        h = HEADLINE
        got = [t for t in treated_trades(markets, thr, h["trig"], h["drop"], h["mode"]) if t]
        if not got:
            res["headline"].append({"thr": thr, "games": 0})
            continue
        row = {"thr": thr, "all": summarize(got, h["T"], h["H"], h["pol"], boot, seed)}
        row["hold_only"] = summarize([dict(t, fills={T: None for T in TARGETS}) for t in got], h["T"], h["H"], "hold", boot, seed)
        el = [t["te"] for t in got]
        ctrl = {}
        for kind in ("C1", "C2", "C3"):
            ct = control_trades(markets, thr, h["mode"], el, kind, h["drop"], seed + {"C1": 1, "C2": 2, "C3": 3}[kind])
            ctrl[kind] = {"sell": summarize(ct, h["T"], h["H"], h["pol"], boot, seed),
                          "diff_sell": diff_ci((got, h["T"], h["H"], h["pol"]), (ct, h["T"], h["H"], h["pol"]), boot, seed)}
        row["controls"] = ctrl
        te_ = [t for t in got if t["t"] >= cut]
        row["test"] = summarize(te_, h["T"], h["H"], h["pol"], boot, seed)
        mt = [m for m in markets if m.t0 >= cut]
        c1 = control_trades(mt, thr, h["mode"], [t["te"] for t in te_], "C1", h["drop"], seed)
        c2 = control_trades(mt, thr, h["mode"], [t["te"] for t in te_], "C2", h["drop"], seed + 1)
        row["test_controls"] = {"C1": summarize(c1, h["T"], h["H"], h["pol"], boot, seed),
                                "C2": summarize(c2, h["T"], h["H"], h["pol"], boot, seed)}
        d1 = diff_ci((te_, h["T"], h["H"], h["pol"]), (c1, h["T"], h["H"], h["pol"]), boot, seed)
        d2 = diff_ci((te_, h["T"], h["H"], h["pol"]), (c2, h["T"], h["H"], h["pol"]), boot, seed)
        row["test_diff"] = {"vs_C1": d1, "vs_C2": d2}
        row["verdict"] = verdict(row["test"], c1, c2, d1, d2)
        res["headline"].append(row)
    # --- sweep: choose the best cell on the first 70% of games, score it on the last 30%
    # a cell can only be judged if it has enough train games to pick it AND enough test games to score it (sample sizes only, no
    # results, decide this), so the pick cannot be a one-off cell with a handful of games
    ok = [c for c in cells if c["train"].get("games", 0) >= MIN_TRAIN and c["test_games"] >= MIN_TEST_VERDICT]
    res["cells_eligible"] = len(ok)
    pos = [c for c in ok if c["train"]["mean_c"] > 0]
    res["train_positive"] = len(pos)
    stay = 0
    for c in pos:
        trs = [t for t in tcache[(c["thr"], tuple(c["trig"]), c["drop"], c["mode"])] if t["t"] >= cut]
        s = summarize(trs, c["T"], c["H"], c["pol"]) if trs else None
        if s and s["mean_c"] > 0:
            stay += 1
    res["train_positive_stay_positive_test"] = stay
    if ok:
        best = max(ok, key=lambda c: c["train"]["mean_c"])
        trs = tcache[(best["thr"], tuple(best["trig"]), best["drop"], best["mode"])]
        te_ = [t for t in trs if t["t"] >= cut]
        mt = [m for m in markets if m.t0 >= cut]
        el = [t["te"] for t in te_]
        c1 = control_trades(mt, best["thr"], best["mode"], el, "C1", best["drop"], seed)
        c2 = control_trades(mt, best["thr"], best["mode"], el, "C2", best["drop"], seed + 1)
        k = (best["T"], best["H"], best["pol"])
        d1 = diff_ci((te_,) + k, (c1,) + k, boot, seed)
        d2 = diff_ci((te_,) + k, (c2,) + k, boot, seed)
        test = summarize(te_, *k, boot=boot, seed=seed)
        res["picked"] = {"cell": {x: best[x] for x in ("thr", "trig", "drop", "mode", "T", "H", "pol")},
                         "train": best["train"], "test": test, "test_C1": summarize(c1, *k, boot=boot, seed=seed),
                         "test_C2": summarize(c2, *k, boot=boot, seed=seed), "diff": {"vs_C1": d1, "vs_C2": d2},
                         "verdict": verdict(test, c1, c2, d1, d2)}
    res["cells"] = sorted(ok, key=lambda c: -c["train"]["mean_c"])[:12]
    return res


# ---- report ---------------------------------------------------------------------------------------------------------------

def f1(x):
    return "  n/a" if x is None else "%+.1f" % x


def rng(ci):
    return "[%+.1f,%+.1f]" % (ci[0], ci[1]) if ci else "[n/a]"


def cell_line(s):
    if not s or not s.get("n"):
        return "no trades"
    if s["games"] < MIN_CI_GAMES:
        return "n=%d/%dg (under %d games: no range shown) mean %sc" % (s["n"], s["games"], MIN_CI_GAMES, f1(s["mean_c"]))
    return "n=%d/%dg mean %sc %s fill %d%% win %d%%" % (s["n"], s["games"], f1(s["mean_c"]), rng(s.get("ci")),
                                                       round(100 * s["fill"]), round(100 * s["win"]))


def print_sport(src, sport, r, out=print):
    out("")
    out("=== %s / %s: %d games, %d market paths, %d cells swept ===" % (src, sport.upper(), r["games"], r["markets"], r["n_cells"]))
    h = HEADLINE
    out("Pre-registered headline (fixed before any result was seen): opponent scores first, price >= %dc under the pregame "
        "mid, entry %s, resting sell +%dc held to the end, unfilled = hold to resolution. Cents per contract after both fees." %
        (h["drop"], "at the next row's ask" if h["mode"] == "A1" else h["mode"], h["T"]))
    for row in r["headline"]:
        if not row.get("all"):
            out("  fav >= %d%%: no events" % round(100 * row["thr"]))
            continue
        out("  fav >= %d%%: sell+%dc %s | hold-to-resolution %s | ctrl C1(never behind) %s | C2(random moment) %s | C3(price dip, "
            "not behind) %s" % (round(100 * row["thr"]), h["T"], cell_line(row["all"]), cell_line(row["hold_only"]),
                               cell_line(row["controls"]["C1"]["sell"]), cell_line(row["controls"]["C2"]["sell"]),
                               cell_line(row["controls"]["C3"]["sell"])))
        t = row["test"]
        out("      out-of-sample (last 30%% of games): %s -> %s" % (cell_line(t), row["verdict"]))
    p = r.get("picked")
    if p:
        c = p["cell"]
        out("Swept %d cells (%d judgeable: >= %d train and >= %d test games; %d positive on train, %d of those positive on test too)." %
            (r["n_cells"], r["cells_eligible"], MIN_TRAIN, MIN_TEST_VERDICT, r["train_positive"], r["train_positive_stay_positive_test"]))
        out("Best cell picked on the first 70%% of games: fav>=%d%% trigger %s drop>=%dc entry %s sell+%dc horizon %s unfilled=%s" %
            (round(100 * c["thr"]), "/".join(str(x) for x in c["trig"]), c["drop"], c["mode"], c["T"],
             "end" if c["H"] is None else "%dmin" % (c["H"] // 60), c["pol"]))
        out("      train %s" % cell_line(p["train"]))
        out("      TEST  %s | C1 %s | C2 %s | treated-minus-control C1 %s C2 %s" % (
            cell_line(p["test"]), cell_line(p["test_C1"]), cell_line(p["test_C2"]), rng(p["diff"]["vs_C1"]), rng(p["diff"]["vs_C2"])))
        out("      VERDICT: %s" % p["verdict"])
    else:
        out("Swept %d cells; none had %d train and %d test games: n too small to pick or judge anything." % (
            r["n_cells"], MIN_TRAIN, MIN_TEST_VERDICT))


def run_report(markets_by, boot, out=print):
    res = {}
    for (src, sport), ms in sorted(markets_by.items()):
        if not ms:
            continue
        r = study_sport(ms, boot=boot)
        res["%s/%s" % (src, sport)] = r
        print_sport(src, sport, r, out)
    return res


def cmd_report(a):
    out = {}
    markets = {}
    if os.path.exists(a.db):
        db = sqlite3.connect(a.db)
        ms, gate = recorder_markets(db, a.include_implied)
        by = {}
        for m in ms:
            by.setdefault(m.sport, []).append(m)
        for sp, lst in by.items():
            markets[("recorder", sp)] = lst
        out["recorder_gates"] = gate
        span = db.execute("select min(ts), max(ts), count(*) from pp").fetchone()
        print("RECORDER (production Mac watch-all tables, read-only copy): %d markets, %d path rows, %s to %s (UTC)" % (
            gate["markets"], span[2], time.strftime("%Y-%m-%d", time.gmtime(span[0] or 0)), time.strftime("%Y-%m-%d", time.gmtime(span[1] or 0))))
        print("  gates: %s" % gate)
    else:
        print("No recorder copy at %s (run `fetch` first); skipping that source." % a.db)
    kc, ec = os.path.expanduser(a.kalshi_cache), os.path.expanduser(a.espn_cache)
    for sp in a.public:
        ms, gate = public_markets(kc, ec, sp)
        out.setdefault("public_gates", {})[sp] = gate
        print("PUBLIC %s (Kalshi candles + ESPN score timeline): %s" % (sp, gate))
        if ms:
            markets[("public", sp.lower())] = ms
    out["studies"] = run_report(markets, a.boot)
    if not markets:
        print("No data to study.")
    print("")
    print(CAVEATS.replace("%d", str(MIN_TEST_VERDICT)))
    if a.out:
        with open(a.out, "w") as f:
            json.dump(out, f, indent=1, default=str)
    return 0


CAVEATS = """Caveats (read these):
- Prices are 1-minute samples (recorder) or 1-minute candle closes (public), not every tick. A resting sell is assumed to fill on
  the first sampled row whose BID reaches the target (a one-tick spike between samples is missed; a stale sampled bid may overstate).
- Fees: standard taker formula ceil(0.07 x n x p x (1-p)) on a 100-contract order, on the entry AND on a filled sell (the
  conservative choice: a resting sell is really a maker order, which can pay less). Entry at the ask; settlement is free.
- 'Opponent scores first' is read from rows ~1 minute apart: in high-scoring sports both sides often score inside one sample, so
  it means 'the favourite trails at the first sample with any points'. Larger deficits (trail N) are cleaner.
- The pregame mid is the last two-sided quote in the hour before the start (recorder: the scheduled start; public: ESPN's first
  play). Heavy favourites that are priced above the threshold only AFTER news are included.
- Control C1 (favourites that never trailed) is chosen using the future: a favourite that never trailed almost always won, so C1
  looks great and is NOT a fair bar. C2 (a random moment) and C3 (a price dip while not behind) are the fair baselines; the verdict
  still demands a win over C1 as well, which only makes it stricter.
- Many cells are swept, so a few look good by luck: the cell is picked on the first 70% of games (by start time) and scored on
  the last 30%, a verdict needs >= %d test games, a range above zero and a win over BOTH controls, and the report counts how many
  train-positive cells stay positive. One cell that looks good is a lead, not a result. The Kalshi mid usually beats our models."""


def cmd_espn(a):
    ec, kc = os.path.expanduser(a.espn_cache), os.path.expanduser(a.kalshi_cache)
    cl = Espn(ec)
    for sp in a.sports:
        m, n = espn_fetch(cl, kc, sp, limit=a.limit, since=a.since)
        print("%s: %d of %d Kalshi games matched to ESPN (%d requests)" % (sp, m, n, cl.requests), flush=True)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    f = sub.add_parser("fetch", help="copy the recorder's win-market paths (read-only) to a local file")
    f.add_argument("--db", default=DEFAULT_DB)
    e = sub.add_parser("espn", help="fetch ESPN score timelines for the cached Kalshi games (public, 1 request a second)")
    e.add_argument("--sports", nargs="+", default=["NBA", "NFL"], choices=sorted(ESPN_PATH))
    e.add_argument("--limit", type=int, default=0)
    e.add_argument("--since", default="", help="only games on or after YYYYMMDD")
    e.add_argument("--kalshi-cache", default="~/dev/research/kalshi-history")
    e.add_argument("--espn-cache", default="~/dev/research/dip-study")
    r = sub.add_parser("report", help="run the study on what is cached (offline)")
    r.add_argument("--db", default=DEFAULT_DB)
    r.add_argument("--out")
    r.add_argument("--boot", type=int, default=300)
    r.add_argument("--public", nargs="*", default=[], choices=sorted(ESPN_PATH))
    r.add_argument("--include-implied", action="store_true")
    r.add_argument("--kalshi-cache", default="~/dev/research/kalshi-history")
    r.add_argument("--espn-cache", default="~/dev/research/dip-study")
    a = ap.parse_args(argv)
    if a.cmd == "fetch":
        return main_fetch(a)
    if a.cmd == "espn":
        return cmd_espn(a)
    if a.cmd == "report":
        return cmd_report(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
