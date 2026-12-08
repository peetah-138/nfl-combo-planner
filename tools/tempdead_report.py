#!/usr/bin/env python3
"""Observed-high lock on Kalshi daily high-temperature markets: once the day's high is mostly fixed, is the locked side still cheap? MEASURE ONLY.

    python3 tools/tempdead_report.py --estimate      # how many requests a full run would need, then stop (sends nothing)
    python3 tools/tempdead_report.py                  # backfill public history (cached on disk), then print the report
    python3 tools/tempdead_report.py --days 150 --cities NYC,CHI --max-requests 3000

Idea: by mid/late afternoon local time the day's high is largely fixed. The running maximum of the airport observations (Iowa
Environmental Mesonet archive, keyless) can already RULE OUT brackets ("between 70 and 71" once it has been 75) and already HIT
"or above" brackets. If the market still quotes the ruled-out bracket's YES bid above 3 cents (buy NO) or the hit bracket's YES ask
below 97 cents (buy YES), the sure side is for sale at a discount. The tool, for each local hour from 15:00 to 22:00, for about 8
cities over about 150 days, takes the last hourly Kalshi bid/ask candle, buys the locked side at its ask and settles it on the real
result, net of the taker fee 0.07 x P x (1 - P). Brackets whose edge is within 1 F of the observed max (the rounding risk zone)
are excluded from H1 and counted apart.

PRE-REGISTERED, written before any data was looked at:
  H1: buying the locked side (gap >= 2 F from the observed whole-degree max, quote at least 4c on the dead side or at most 96c on the
      hit side) nets a POSITIVE return per contract after the taker fee.
  H2 (the counter-hypothesis): the market already prices the lock, net <= 0.
  Only H1 gets a verdict. Every other cut (side, hour, city, the 1 F risk zone, first opportunity per bracket) prints counts and
  averages only.
Verdict (day = the market's local calendar day, the resampling unit): PROVE = >= 60 days AND >= 300 contracts AND the bootstrap 5th
percentile of mean net cents > 0; KILL = same sample size AND the 95th percentile < 0; anything else (including a cut-short
download) = INCONCLUSIVE. Contracts are bracket x hour entries and are heavily correlated inside a day (one high, many hours, many
cities with shared fronts), which is why whole days are resampled. A later live use needs this gate AND Pete's explicit go-ahead;
this tool changes nothing.

HARD RULES (a test enforces the network ones): same safety pattern as tools/cryptofair_report.py.
  * Offline research. Only public, unauthenticated GETs: Kalshi market data (api.elections.kalshi.com) and the IEM ASOS archive
    (mesonet.agron.iastate.edu); any other host or path is refused in code, including on redirects. No key, login, order, balance or
    account call; never imports trading code; never reads ~/combowatch; never starts or touches the app.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off, a HARD request budget
    (--max-requests), a stop after repeated give-ups. Cut short = INCOMPLETE, no PROVE or KILL. Answers are cached on disk (outside
    the repo), so a rerun resumes for free.
  * Output is cents per contract, fractions and counts only. No dollar amounts, balances or tickers.
Caveats: (1) Settlement is the NWS Daily Climate Report in whole degrees F over the local STANDARD-time day (midnight to midnight
standard time, i.e. 1am to 1am during daylight saving); the running max here is built from METAR/special observations (tenths of a
degree converted from Celsius) over that same window, so the two can differ by 1 F. METARs miss between-report peaks, which only
UNDERSTATES the max (a lock built on it stays true); the risk is the other way (a high that settles lower than the preliminary
reading, and Kalshi may delay settlement when the final report is lower), which is why the 1 F zone is excluded. (2) Hourly candles
are coarse and can be stale: a stale quote could not have been hit, and that FLATTERS H1 (the sure side was often cheaper earlier
in the day). The report prints median quote age and fresh-quote counts. (3) Whole-degree rounding of the observed max is
round-half-up of the highest reading. Design and how to read it: docs/changes/203-tempdead-report.md.
"""
import argparse
import bisect
import json
import math
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KALSHI_HOST = "https://api.elections.kalshi.com"
KALSHI = KALSHI_HOST + "/trade-api/v2"
IEM_HOST = "https://mesonet.agron.iastate.edu"
USER_AGENT = "tempdead-report/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/tempdead"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = {                       # host -> exact path regexes of the only requests this tool will ever send (all GET, all public)
    KALSHI_HOST: (
        r"/trade-api/v2/markets",
        r"/trade-api/v2/historical/markets",
        rf"/trade-api/v2/historical/markets/{ID}/candlesticks",
        rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks",
    ),
    IEM_HOST: (r"/cgi-bin/request/asos\.py",),
}
# city: (Kalshi series, IEM station id, IANA zone). Settlement is each city's NWS climate site (the airport, Central Park for NYC).
CITIES = {
    "NYC": ("KXHIGHNY", "NYC", "America/New_York"),
    "CHI": ("KXHIGHCHI", "MDW", "America/Chicago"),
    "MIA": ("KXHIGHMIA", "MIA", "America/New_York"),
    "AUS": ("KXHIGHAUS", "AUS", "America/Chicago"),
    "LAX": ("KXHIGHLAX", "LAX", "America/Los_Angeles"),
    "DEN": ("KXHIGHDEN", "DEN", "America/Denver"),
    "PHL": ("KXHIGHPHIL", "PHL", "America/New_York"),
    "HOU": ("KXHIGHTHOU", "HOU", "America/Chicago"),
}
FEE = 0.07                        # taker fee coefficient: FEE * p * (1 - p) per contract (smooth, as cryptofair_report)
HOURS = tuple(range(15, 23))      # local wall-clock entry hours, 15:00 to 22:00
DEAD_BID_MIN_C = 4                # buy NO on a ruled-out bracket only if its YES bid is above 3 cents
HIT_ASK_MAX_C = 96                # buy YES on a hit "or above" bracket only if its YES ask is below 97 cents
MIN_GAP_F = 2                     # H1: the observed whole-degree max is at least 2 F past the bracket edge (gap 1 = risk zone, counted apart)
MIN_DAYS = 60
MIN_CONTRACTS = 300
NBOOT = 2000
MAX_REQUESTS = 6000
MAX_GIVEUPS = 3
MAX_BODY_BYTES = 50_000_000       # one answer, raw and unzipped, is never read past this
MAX_QUOTE_AGE_S = 2 * 3600        # a candle older than this at the entry is not used
FRESH_AGE_S = 900                 # the "fresh quote" sensitivity subset (counts only)


# ---------------------------------------------------------------- math
def fee(p):
    """Taker fee for one contract at price p (dollars), smooth: FEE * p * (1 - p)."""
    return FEE * p * (1.0 - p)


def whole_f(x):
    """Whole degrees F, round half up (the NWS climate report is a whole-degree number)."""
    return int(math.floor(x + 0.5))


# ---------------------------------------------------------------- polite, bounded, public client
class BudgetExceeded(RuntimeError):
    pass


class AllowlistRedirect(urllib.request.HTTPRedirectHandler):
    """urllib follows redirects on its own; this re-runs Client.allowed() on every hop so a redirect can never leave the allowlist."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not Client.allowed(urllib.parse.urljoin(req.full_url, newurl)):
            raise urllib.error.HTTPError(req.full_url, code, "redirect refused (not on the public allowlist)", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


SAFE_OPENER = urllib.request.build_opener(AllowlistRedirect())



def _read_body(resp):
    """Body text of one response, never holding more than MAX_BODY_BYTES (the raw read AND the unzipped result). Too big = RuntimeError."""
    limit = MAX_BODY_BYTES
    raw = resp.read(limit + 1)
    if len(raw) > limit:
        raise RuntimeError(f"answer too big (over {limit // 1_000_000} MB), refused")
    if resp.headers.get("Content-Encoding") == "gzip":
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            raw = d.decompress(raw, limit + 1)
        except zlib.error:
            raise OSError("bad gzip answer")
        if len(raw) > limit or d.unconsumed_tail:
            raise RuntimeError(f"answer too big once unzipped (over {limit // 1_000_000} MB), refused")
        if not d.eof:
            raise OSError("cut-off gzip answer")
    return raw.decode()


def json_of(txt, empty, kind, what):
    """Parse an answer as JSON of the expected shape (dict or list); an empty answer is `empty`. Anything else = RuntimeError with a plain message."""
    if not txt:
        return empty
    try:
        data = json.loads(txt)
    except ValueError:
        raise RuntimeError(f"{what}: answer was not JSON")
    if not isinstance(data, kind):
        raise RuntimeError(f"{what}: expected a JSON {'object' if kind is dict else 'list'}, got {type(data).__name__}")
    return data


class Client:
    """GET-only client with a hard request budget. opener(request, timeout) -> response; injectable for tests."""

    def __init__(self, gap=0.4, opener=None, sleep=time.sleep, clock=time.time, tries=4, budget=MAX_REQUESTS):
        self.gap, self.sleep, self.clock, self.tries, self.budget = gap, sleep, clock, tries, budget
        self.opener = opener or (lambda req, timeout: SAFE_OPENER.open(req, timeout=timeout))
        self.last = 0.0
        self.calls = 0
        self.retries = 0

    @staticmethod
    def allowed(url):
        parts = urllib.parse.urlsplit(url)
        pats = ALLOWED.get(f"{parts.scheme}://{parts.netloc}", ())
        return any(re.fullmatch(p, parts.path) for p in pats)

    def get(self, url):
        """Body text, or None on 404. Raises BudgetExceeded at the cap, RuntimeError after the retries are used up."""
        if not self.allowed(url):
            raise ValueError("request refused (not on the public allowlist)")
        for attempt in range(self.tries):
            if self.calls >= self.budget:
                raise BudgetExceeded("request budget used up")
            wait = self.gap - (self.clock() - self.last)
            if wait > 0:
                self.sleep(wait)
            self.last = self.clock()
            self.calls += 1
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
            try:
                resp = self.opener(req, 45)
                return _read_body(resp)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if e.code not in (408, 425, 429) and e.code < 500:
                    raise RuntimeError(f"HTTP {e.code}")
                try:
                    ra = float(e.headers.get("Retry-After")) if e.headers else 0.0
                except (TypeError, ValueError):
                    ra = 0.0
                self.retries += 1
                self.sleep(min(90.0, max(ra, 2.0 * 2 ** attempt)))
            except (urllib.error.URLError, OSError, TimeoutError):
                self.retries += 1
                self.sleep(min(60.0, 2.0 * 2 ** attempt))
        raise RuntimeError("gave up after retries")


# ---------------------------------------------------------------- disk cache (outside the repo)
def cache_path(cache, *parts):
    safe = [re.sub(r"[^A-Za-z0-9._-]", "_", p) for p in parts]
    p = Path(cache).expanduser().joinpath(*safe)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def cached(path, producer, ttl=None):
    if path.exists() and (ttl is None or time.time() - path.stat().st_mtime < ttl):
        try:
            return json.loads(path.read_text())
        except ValueError:
            pass
    val = producer()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(val))
    tmp.replace(path)
    return val


# ---------------------------------------------------------------- fetch
def parse_ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _pages(client, path, params, stop_before=None):
    """All pages of a market list. stop_before: the historical list ignores min_close_ts but comes newest first, so stop once a page
    (read newest to oldest) has reached back before this epoch."""
    out, cur = [], None
    while True:
        q = dict(params, limit=1000)
        if cur:
            q["cursor"] = cur
        txt = client.get(f"{KALSHI}{path}?{urllib.parse.urlencode(q)}")
        d = json_of(txt, {}, dict, "market list")
        page = d.get("markets", [])
        if not isinstance(page, list):
            raise RuntimeError("market list: 'markets' is not a list")
        out += page
        cur = d.get("cursor")
        if not cur:
            return out
        if stop_before is not None and len(page) > 1:
            first, last = parse_ts(page[0].get("close_time")), parse_ts(page[-1].get("close_time"))
            if first is not None and last is not None and first >= last and last < stop_before:
                return out


KEEP = ("ticker", "event_ticker", "result", "close_time", "strike_type", "floor_strike", "cap_strike")


def fetch_markets(client, series, since_ts):
    """Settled markets of one series closing at or after since_ts, trimmed to the fields used."""
    ms = {}
    for path, extra, route in (("/historical/markets", {}, "hist"), ("/markets", {"status": "settled", "min_close_ts": int(since_ts)}, "live")):
        for m in _pages(client, path, dict(extra, series_ticker=series), since_ts if route == "hist" else None):
            if m.get("ticker", "").startswith(series + "-") and m.get("result") in ("yes", "no"):
                ms[m["ticker"]] = dict({k: m.get(k) for k in KEEP}, route=route)
    return [m for m in ms.values() if (parse_ts(m["close_time"]) or 0) >= since_ts]


def event_day(m):
    """KXHIGHNY-26DEC02-B70.5 -> date(2026, 12, 2) (the local day the market is about), or None."""
    parts = str(m.get("event_ticker") or m.get("ticker") or "").split("-")
    if len(parts) < 2:
        return None
    try:
        return datetime.strptime(parts[1], "%y%b%d").date()
    except ValueError:
        return None


def bracket(m):
    """(lo, hi) whole-degree range the settled high must fall in; None = open ended. Kalshi's convention: 'greater' = floor+1 and up,
    'less' = cap-1 and down, 'between' = floor..cap inclusive. Anything else (or unreadable) = None."""
    def num(v):
        try:
            return int(round(float(v)))
        except (TypeError, ValueError):
            return None
    st, fs, cs = str(m.get("strike_type") or ""), num(m.get("floor_strike")), num(m.get("cap_strike"))
    if st == "greater" and fs is not None:
        return fs + 1, None
    if st == "less" and cs is not None:
        return None, cs - 1
    if st == "between" and fs is not None and cs is not None and fs <= cs:
        return fs, cs
    return None


def parse_candles(txt):
    """[{t, ac, bc}] ascending by end time: YES ask close and YES bid close as dollars (None if absent)."""
    out = []
    rows = json_of(txt, {}, dict, "candles").get("candlesticks", [])
    if not isinstance(rows, list):
        raise RuntimeError("candles: 'candlesticks' is not a list")
    for c in rows:
        if not isinstance(c, dict):
            raise RuntimeError("candles: an entry is not an object")
        def px(side):
            v = c.get(side) or {}
            v = v.get("close_dollars", v.get("close"))
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        out.append({"t": c.get("end_period_ts"), "ac": px("yes_ask"), "bc": px("yes_bid")})
    return sorted((c for c in out if c["t"] is not None), key=lambda c: c["t"])


# ---------------------------------------------------------------- local time
def lst_start(day, tz):
    """Epoch of local STANDARD-time midnight starting the climate day (equals 1am wall-clock during daylight saving)."""
    off = tz.utcoffset(datetime(day.year, 1, 1))          # January: standard time in every zone used here
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone(off)).timestamp())


def entry_ts(day, hour, tz):
    """Epoch of local wall-clock hour:00 on that day."""
    return int(datetime(day.year, day.month, day.day, hour, tzinfo=tz).timestamp())


def fetch_candles(client, series, m, day, tz):
    t0, t1 = entry_ts(day, HOURS[0], tz) - MAX_QUOTE_AGE_S, entry_ts(day, HOURS[-1], tz)
    q = urllib.parse.urlencode({"start_ts": t0, "end_ts": t1, "period_interval": 60})
    if m["route"] == "hist":
        url = f"{KALSHI}/historical/markets/{m['ticker']}/candlesticks?{q}"
    else:
        url = f"{KALSHI}/series/{series}/markets/{m['ticker']}/candlesticks?{q}"
    return parse_candles(client.get(url))


# ---------------------------------------------------------------- observations (IEM ASOS archive)
def fetch_obs_month(client, station, y, mo):
    """[[epoch, tmpf]] of the routine and special observations of one UTC month (keyless IEM archive; 'M' = missing is dropped)."""
    a = date(y, mo, 1)
    b = date(y + (mo == 12), mo % 12 + 1, 1)
    q = urllib.parse.urlencode([("station", station), ("data", "tmpf"), ("sts", f"{a}T00:00Z"), ("ets", f"{b}T00:00Z"), ("tz", "Etc/UTC"),
                                ("format", "onlycomma"), ("latlon", "no"), ("missing", "M"), ("trace", "T"), ("direct", "no"),
                                ("report_type", "3"), ("report_type", "4")])
    txt = client.get(f"{IEM_HOST}/cgi-bin/request/asos.py?{q}") or ""
    out = []
    for line in txt.splitlines()[1:]:
        f = line.split(",")
        if len(f) < 3:
            continue
        try:
            ts = int(datetime.strptime(f[1].strip(), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc).timestamp())
            v = float(f[2])
        except ValueError:
            continue
        if -60.0 <= v <= 140.0:                           # a reading outside this is an instrument glitch
            out.append([ts, v])
    return sorted(out)


def running_max(obs_ts, obs_v, start, t):
    """Highest reading with start <= time <= t, or None. obs_ts ascending."""
    i, j = bisect.bisect_left(obs_ts, start), bisect.bisect_right(obs_ts, t)
    return max(obs_v[i:j]) if j > i else None


def months_between(lo_ts, hi_ts):
    a = datetime.fromtimestamp(lo_ts, timezone.utc)
    b = datetime.fromtimestamp(hi_ts, timezone.utc)
    out, y, mo = [], a.year, a.month
    while (y, mo) <= (b.year, b.month):
        out.append((y, mo))
        y, mo = y + (mo == 12), mo % 12 + 1
    return out


# ---------------------------------------------------------------- the lock rule and the entry rows
def lock(br, mi):
    """What the integer observed max `mi` has already decided for a bracket (lo, hi): ('NO', gap) once mi is `gap` >= 1 whole degrees
    above the bracket's top, ('YES', gap) once an open-topped 'or above' bracket has mi `gap` >= 1 degrees above its bottom edge (gap is
    measured from the edge: the last integer inside the bracket for NO, the first for YES, so gap >= 2 clears the 1 F rounding zone).
    None when the day can still go either way for this bracket."""
    lo, hi = br
    if hi is not None and mi - hi >= 1:
        return "NO", mi - hi
    if hi is None and lo is not None and mi - lo >= 1:
        return "YES", mi - lo
    return None


def entries(city, m, obs_ts, obs_v, candles, tz, max_age_s=MAX_QUOTE_AGE_S):
    """Rows for one settled bracket: one per local hour where the observed max has locked it and a quote at the sure side's cheap end
    exists. dict(city, day, key, hour, side, gap, price_c, win, net_c, age_s)."""
    day, br = event_day(m), bracket(m)
    if day is None or br is None or m.get("result") not in ("yes", "no") or not candles:
        return []
    start = lst_start(day, tz)
    rows = []
    for h in HOURS:
        t = entry_ts(day, h, tz)
        mx = running_max(obs_ts, obs_v, start, t)
        if mx is None:
            continue
        lk = lock(br, whole_f(mx))
        if lk is None:
            continue
        side, gap = lk
        last = [c for c in candles if c["t"] <= t]
        if not last or t - last[-1]["t"] > max_age_s:
            continue
        q = last[-1]
        if side == "NO":
            yb = q["bc"]
            if yb is None or yb <= 0 or round(yb * 100) < DEAD_BID_MIN_C:
                continue
            ask = 1.0 - yb                                # NO ask = 1 - YES bid
            won = m["result"] == "no"
        else:
            ask = q["ac"]
            if ask is None or ask >= 1.0 or ask <= 0 or round(ask * 100) > HIT_ASK_MAX_C:
                continue
            won = m["result"] == "yes"
        rows.append(dict(city=city, day=day.isoformat(), key=m["ticker"], hour=h, side=side, gap=gap, price_c=100.0 * ask,
                         win=1.0 if won else 0.0, age_s=t - q["t"], net_c=100.0 * ((1.0 if won else 0.0) - ask - fee(ask))))
    return rows


def lockable(m, obs_ts, obs_v, tz):
    """True if the observed max ever (by the last entry hour) locks this bracket: only those need a candle download. Uses observations
    only, never the settled result."""
    day, br = event_day(m), bracket(m)
    if day is None or br is None:
        return False
    mx = running_max(obs_ts, obs_v, lst_start(day, tz), entry_ts(day, HOURS[-1], tz))
    return mx is not None and lock(br, whole_f(mx)) is not None


# ---------------------------------------------------------------- statistics
def day_bootstrap(clusters, key, boot=NBOOT):
    """(mean, 5th pct, 95th pct) of the pooled per-contract mean, resampling WHOLE days. Seeded, so the same data gives the same answer."""
    cl = [(sum(v), len(v)) for v in clusters.values() if v]
    n = sum(k for _, k in cl)
    if not n:
        return None
    mean = sum(s for s, _ in cl) / n
    if len(cl) < 2:
        return mean, -math.inf, math.inf
    rng = random.Random(zlib.crc32(key.encode()))
    means = sorted(sum(s for s, _ in p) / sum(k for _, k in p) for p in (rng.choices(cl, k=len(cl)) for _ in range(boot)))
    return mean, means[int(0.05 * (boot - 1))], means[int(0.95 * (boot - 1))]


def by_day(rows, field="net_c"):
    d = defaultdict(list)
    for r in rows:
        d[r["day"]].append(r[field])
    return d


def verdict(days, n, lo, hi, incomplete=False):
    """H1 only. PROVE / KILL need the full gate sample; otherwise INCONCLUSIVE."""
    if incomplete or days < MIN_DAYS or n < MIN_CONTRACTS:
        return "INCONCLUSIVE"
    if lo > 0:
        return "PROVE"
    if hi < 0:
        return "KILL"
    return "INCONCLUSIVE"


def summarize(rows):
    n = len(rows)
    return dict(n=n, days=len({r["day"] for r in rows}), brackets=len({(r["day"], r["city"], r["key"]) for r in rows}),
                wrong=sum(1 for r in rows if r["win"] < 1.0), mean_c=(sum(r["net_c"] for r in rows) / n) if n else None)


def h1_rows(rows):
    return [r for r in rows if r["gap"] >= MIN_GAP_F]


def first_per_bracket(rows):
    """The earliest hour of each bracket and side (a de-duplicated view: one contract per bracket)."""
    seen = {}
    for r in sorted(rows, key=lambda r: r["hour"]):
        seen.setdefault((r["day"], r["city"], r["key"], r["side"]), r)
    return list(seen.values())


def analyse(rows, boot=NBOOT, incomplete=False):
    h1 = h1_rows(rows)
    s = summarize(h1)
    b = day_bootstrap(by_day(h1), "h1", boot)
    lo, hi = (b[1], b[2]) if b else (-math.inf, math.inf)
    res = dict(all_n=len(rows), incomplete=incomplete, h1=s, lo=lo, hi=hi, verdict=verdict(s["days"], s["n"], lo, hi, incomplete), boot=boot)
    res["zone"] = summarize([r for r in rows if r["gap"] < MIN_GAP_F])
    res["first"] = summarize(first_per_bracket(h1))
    res["sides"] = [(k, summarize([r for r in h1 if r["side"] == k])) for k in ("YES", "NO")]
    res["hours"] = [(k, summarize([r for r in h1 if r["hour"] == k])) for k in HOURS]
    res["cities"] = [(k, summarize([r for r in h1 if r["city"] == k])) for k in sorted({r["city"] for r in rows})]
    fresh = [r for r in h1 if r["age_s"] <= FRESH_AGE_S]
    res["fresh"] = summarize(fresh)
    ages = sorted(r["age_s"] for r in h1)
    res["median_age_min"] = ages[len(ages) // 2] / 60.0 if ages else None
    res["fresh_share"] = (len(fresh) / len(h1)) if h1 else None
    return res


# ---------------------------------------------------------------- report
def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def _line(label, s):
    return f"COUNT {label} contracts={s['n']} brackets={s['brackets']} days={s['days']} settled_against_lock={s['wrong']} mean_net_c={_c(s['mean_c'])}"


def render(res, stats=None):
    h1 = res["h1"]
    L = ["Observed-high lock on Kalshi daily high-temperature markets. MEASURE ONLY: nothing here places an order or touches an account.",
         "Cents per contract, net of the taker fee 0.07 x P x (1 - P). Resampling unit: whole local calendar days.",
         "Observed max: IEM airport observations over the local standard-time day (the NWS climate-report window, 1am to 1am in daylight "
         "saving), whole degrees F round-half-up. Settlement is the NWS Daily Climate Report in whole degrees; a METAR-derived max can differ "
         "by 1 F, and Kalshi can delay settlement when the final report is lower than the preliminary one, so brackets within 1 F of the "
         "observed max are excluded from H1 and counted apart.",
         f"Entries: local hours {HOURS[0]}:00 to {HOURS[-1]}:00, last hourly Kalshi bid/ask candle at or before the entry (median age of the H1 "
         f"quotes: {_c(res['median_age_min'])} min; fresh quotes <= {FRESH_AGE_S // 60} min: {res['fresh']['n']} of {h1['n']} contracts). A stale "
         "quote could not have been hit, and that flatters H1."]
    if stats:
        L.append(f"Requests sent: {stats['calls']} of {stats['budget']} allowed, retries: {stats['retries']}, markets read: {stats['markets']}, "
                 f"cities read: {stats['cities']}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the download was cut short (" + (stats or {}).get("reason", "unknown") + "). The numbers cover only what was "
                 "fetched and the verdict cannot be PROVE or KILL. Run again later; cached answers are reused, so it resumes.")
    L.append(f"H1 (pre-registered): buying the locked side (dead bracket's YES bid >= {DEAD_BID_MIN_C}c so buy NO, or hit 'or above' bracket's YES ask <= "
             f"{HIT_ASK_MAX_C}c so buy YES; observed max >= {MIN_GAP_F} F past the bracket edge) nets a positive return after the taker fee. "
             "H2 (counter): the market already prices the lock, net <= 0. Only H1 gets a verdict.")
    L.append(f"H1 sample: contracts={h1['n']} brackets={h1['brackets']} days={h1['days']} settled_against_lock={h1['wrong']} "
             f"mean_net_c={_c(h1['mean_c'])} p5={_c(res['lo'])} p95={_c(res['hi'])} (bootstrap {res['boot']}x over whole days)")
    L.append(f"Gate for any later live use: {MIN_DAYS}+ days, >= {MIN_CONTRACTS} contracts, a positive lower (5th percentile) bound, and Pete's "
             "explicit go-ahead. This report changes nothing.")
    L.append("Counts and averages only below (no verdict):")
    L.append(_line("h1 first_hour_per_bracket", res["first"]))
    L.append(_line(f"risk_zone gap<{MIN_GAP_F}F (excluded from H1)", res["zone"]))
    L.append(_line(f"h1 fresh_quote<={FRESH_AGE_S // 60}min", res["fresh"]))
    for k, s in res["sides"]:
        L.append(_line(f"h1 side={k} ({'buy NO on a ruled-out bracket' if k == 'NO' else 'buy YES on a hit or-above bracket'})", s))
    for k, s in res["hours"]:
        L.append(_line(f"h1 local_hour={k}", s))
    for k, s in res["cities"]:
        L.append(_line(f"h1 city={k}", s))
    L.append(f"RESULT: tempdead verdict={res['verdict']} contracts={h1['n']} days={h1['days']} mean_net_c={_c(h1['mean_c'])} "
             f"p5_c={_c(res['lo'])} p95_c={_c(res['hi'])} against_lock={h1['wrong']} median_quote_age_min={_c(res['median_age_min'])} "
             f"fresh_contracts={res['fresh']['n']} complete={'no' if res['incomplete'] else 'yes'}")
    return "\n".join(L)


# ---------------------------------------------------------------- run
def run(client, days, cache, cities=None, boot=NBOOT, now=None, max_age_s=MAX_QUOTE_AGE_S):
    now = time.time() if now is None else now
    since = now - days * 86400
    rows, stats, giveups, reason = [], {"markets": 0, "cities": 0}, 0, None

    def stop(e):
        nonlocal giveups, reason
        if isinstance(e, BudgetExceeded):
            reason = "request budget used up"
            return True
        giveups += 1
        reason = f"data source would not answer ({str(e)[:40]})"
        return giveups >= MAX_GIVEUPS

    for city in (cities or list(CITIES)):
        series, station, zone = CITIES[city]
        tz = ZoneInfo(zone)
        try:
            ms = cached(cache_path(cache, "markets", f"{series}-{int(days)}.json"), lambda: fetch_markets(client, series, since), ttl=6 * 3600)
        except (RuntimeError, ValueError) as e:
            if stop(e):
                break
            continue
        giveups = 0
        obs = []
        for y, mo in months_between(since - 2 * 86400, now):
            cur = (y, mo) == (datetime.fromtimestamp(now, timezone.utc).year, datetime.fromtimestamp(now, timezone.utc).month)
            try:
                obs += cached(cache_path(cache, "iem", station, f"{y}-{mo:02d}.json"), lambda: fetch_obs_month(client, station, y, mo),
                              ttl=3600 if cur else None)
                giveups = 0
            except (RuntimeError, ValueError) as e:
                if stop(e):
                    break
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
        obs.sort()
        obs_ts, obs_v = [o[0] for o in obs], [o[1] for o in obs]
        if not obs:
            continue
        stats["cities"] += 1
        for m in ms:
            if not lockable(m, obs_ts, obs_v, tz):
                continue
            day = event_day(m)
            try:
                cs = cached(cache_path(cache, "kalshi", series, f"{m['ticker']}.json"), lambda: fetch_candles(client, series, m, day, tz))
                giveups = 0
            except (RuntimeError, ValueError) as e:
                if stop(e):
                    break
                continue
            stats["markets"] += 1
            rows += entries(city, m, obs_ts, obs_v, cs, tz, max_age_s)
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
    stats.update(calls=client.calls, retries=client.retries, budget=client.budget, reason=reason or "")
    return analyse(rows, boot, bool(reason)), stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=150, help="how far back to look (default 150)")
    ap.add_argument("--cities", default=",".join(CITIES), help="comma list from: " + ",".join(CITIES))
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--max-quote-age-min", type=int, default=MAX_QUOTE_AGE_S // 60, help="oldest hourly candle still used as the quote (minutes)")
    ap.add_argument("--gap", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--estimate", action="store_true", help="print the request budget a full run could need, send nothing")
    a = ap.parse_args(argv)
    cities = [c.strip().upper() for c in a.cities.split(",") if c.strip()]
    bad = [c for c in cities if c not in CITIES]
    if bad or not cities:
        ap.error("unknown city: " + ",".join(bad or ["(none)"]))
    if a.estimate:
        months = a.days // 30 + 2
        print(f"A full run for {len(cities)} cities x {a.days} days needs about {len(cities) * 2} to {len(cities) * 4} Kalshi market-list pages, {len(cities) * months} IEM "
              f"observation-month downloads, plus one Kalshi candle request per bracket the observed max ever locks (roughly 2 to 4 a city-day, "
              f"so about {len(cities) * a.days * 2} to {len(cities) * a.days * 4}). Hard cap: {a.max_requests}. At {a.gap}s a request that is "
              "about an hour or two the first time, near-instant on a rerun (cached). Nothing was sent.")
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    res, stats = run(client, a.days, a.cache, cities, max(200, a.boot), max_age_s=a.max_quote_age_min * 60)
    print(render(res, stats))
    return 0 if not res["incomplete"] else 2


if __name__ == "__main__":
    sys.exit(main())
