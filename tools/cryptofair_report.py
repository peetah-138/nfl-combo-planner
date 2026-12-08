#!/usr/bin/env python3
"""Crypto fair-value check: does a plain Black-Scholes fair price beat Kalshi's KXBTCD / KXETHD asks? MEASURE ONLY.

    python3 tools/cryptofair_report.py --estimate      # how many requests a full run would need, then stop (sends nothing)
    python3 tools/cryptofair_report.py                  # backfill public history (cached on disk), then print the report
    python3 tools/cryptofair_report.py --days 120 --vol-window 60 --candle-minutes 60

What it does: for every settled KXBTCD / KXETHD market of the last 120 days it takes four entry snapshots (60, 30, 10 and 5
minutes before close). At each one: spot = Coinbase Exchange 1-minute close, vol = stdev of 1-minute log returns over the prior
60 minutes (--vol-window 1440 is the 24h variant), fair = N(d2) with zero drift (d2 = (ln(spot/strike) - s^2/2) / s, s = vol x
sqrt(minutes left)). Strikes within 0.05% of spot are dropped. Quote = Kalshi bid/ask candle (YES ask; NO ask = 1 - YES bid).

PRE-REGISTERED, written before any data was looked at:
  H1: buying the side whose model fair beats its ask by >= 5 cents nets a POSITIVE return per contract after the taker fee
      0.07 x P x (1 - P) (the same smooth fee as tools/nonsports_shadow_report.py).
  H2 (the counter-hypothesis): the market is efficient, net <= 0.
  Only H1 gets a verdict. Every other cut (edge >= 3 / 5 / 10 cents, minutes to expiry, BTC vs ETH, YES vs NO, the calibration
  table) prints counts and averages only.
Verdict (day = Eastern-time calendar day, the resampling unit): PROVE = >= 60 days AND >= 300 contracts AND the bootstrap 5th
percentile of mean net cents > 0; KILL = same sample size AND the 95th percentile < 0; anything else (including a cut-short
download) = INCONCLUSIVE. Contracts are market x snapshot entries, so they are correlated inside a day; that is why whole days are
resampled. A later live use needs this gate AND Pete's explicit go-ahead; this tool changes nothing.

HARD RULES (a test enforces the network ones):
  * Offline research. Only public, unauthenticated GETs: Kalshi market data (api.elections.kalshi.com) and Coinbase Exchange
    candles (api.exchange.coinbase.com); any other host or path is refused in code, including on redirects. No key, login, order,
    balance or account call; never imports trading code; never reads ~/combowatch; never starts or touches the app.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off, a HARD request
    budget (--max-requests), a stop after repeated give-ups. Cut short = INCOMPLETE, no PROVE or KILL. Answers are cached on disk
    (outside the repo), so a rerun resumes for free.
  * Output is cents per contract, fractions and counts only. No dollar amounts, balances or tickers.
Caveats: Kalshi settles on the CF Benchmarks BRTI (a 60-second average across several venues); spot here is Coinbase alone, so
there is a basis (usually a few dollars on BTC) that blurs strikes near spot. Hourly Kalshi candles are coarse: at the 30, 10 and
5 minute snapshots the quote can be up to an hour old, and a stale ask is not one anybody could have hit (the report prints the
quote age; --candle-minutes 1 uses minute candles for a fair test, at many more requests).
Design and how to read it: docs/changes/202-cryptofair-report.md.
"""
import argparse
import json
import math
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

KALSHI_HOST = "https://api.elections.kalshi.com"
KALSHI = KALSHI_HOST + "/trade-api/v2"
COINBASE_HOST = "https://api.exchange.coinbase.com"
USER_AGENT = "cryptofair-report/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/cryptofair"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = {                       # host -> exact path regexes of the only requests this tool will ever send (all GET, all public)
    KALSHI_HOST: (
        r"/trade-api/v2/markets",
        r"/trade-api/v2/historical/markets",
        rf"/trade-api/v2/historical/markets/{ID}/candlesticks",
        rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks",
    ),
    COINBASE_HOST: (r"/products/(?:BTC|ETH)-USD/candles",),
}
SERIES = {"KXBTCD": "BTC-USD", "KXETHD": "ETH-USD"}
EASTERN = ZoneInfo("America/New_York")
FEE = 0.07                        # taker fee coefficient: FEE * P * (1 - P) per contract (smooth, as ns_shadow)
MARKS_MIN = (60, 30, 10, 5)       # minutes before close of the entry snapshots
EDGE_MIN_C = 5.0                  # H1 edge threshold, cents
EDGE_BUCKETS_C = (3.0, 5.0, 10.0)
EXCLUDE_NEAR = 0.0005             # strikes within 0.05% of spot are dropped
MIN_DAYS = 60
MIN_CONTRACTS = 300
NBOOT = 2000
MAX_REQUESTS = 15000
MAX_GIVEUPS = 3
MAX_BODY_BYTES = 50_000_000       # one answer, raw and unzipped, is never read past this
CB_CHUNK = 300                    # Coinbase returns at most 300 candles per request
MAX_MONEYNESS = 0.05              # skip Kalshi candle downloads for strikes more than 5% from spot (>10 sigma at 60 min; ask ~ 1c or 99c)
FRESH_AGE_S = 900                 # the "fresh quote" sensitivity subset (counts only)


# ---------------------------------------------------------------- math
def fee(p):
    """Taker fee for one contract at price p (dollars), smooth: FEE * p * (1 - p)."""
    return FEE * p * (1.0 - p)


def norm_cdf(x):
    return 0.5 * math.erfc(-x / math.sqrt(2.0))


def fair_above(spot, strike, sigma_1m, minutes):
    """P(price at close >= strike): N(d2), zero drift. None when the inputs cannot give a price."""
    s = sigma_1m * math.sqrt(minutes)
    if not (spot > 0 and strike > 0 and s > 0 and minutes > 0):
        return None
    return norm_cdf((math.log(spot / strike) - 0.5 * s * s) / s)


def vol_1m(closes, t, window_min):
    """Sample stdev of 1-minute log returns over the window_min minutes before t. closes: {minute start ts: close}. None when too thin."""
    rets = []
    for k in range(t - window_min * 60 + 60, t, 60):
        a, b = closes.get(k - 60), closes.get(k)
        if a and b and a > 0 and b > 0:
            rets.append(math.log(b / a))
    if len(rets) < max(10, window_min // 2):
        return None
    return statistics.stdev(rets)


def spot_at(closes, t):
    """Close of the last COMPLETED 1-minute candle before t (the candle that started at t - 60)."""
    return closes.get(t - 60)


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


def _pages(client, path, params):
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


KEEP = ("ticker", "result", "close_time", "strike_type", "floor_strike", "cap_strike")


def fetch_markets(client, series, since_ts):
    """Settled markets of one series closing at or after since_ts, trimmed to the fields used."""
    ms = {}
    for path, extra, route in (("/historical/markets", {}, "hist"), ("/markets", {"status": "settled", "min_close_ts": int(since_ts)}, "live")):
        for m in _pages(client, path, dict(extra, series_ticker=series)):
            if m.get("ticker", "").startswith(series + "-") and m.get("result") in ("yes", "no"):
                ms[m["ticker"]] = dict({k: m.get(k) for k in KEEP}, route=route)
    return [m for m in ms.values() if (parse_ts(m["close_time"]) or 0) >= since_ts]


def parse_strike(m):
    """('above' | 'below', strike) for a threshold market, else None (range markets and anything unreadable are skipped)."""
    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    st, fs, cs = m.get("strike_type"), num(m.get("floor_strike")), num(m.get("cap_strike"))
    if st in ("greater", "greater_or_equal") and fs:
        return "above", fs
    if st in ("less", "less_or_equal") and cs:
        return "below", cs
    if st is None:
        hit = re.search(r"-T([0-9]+(?:\.[0-9]+)?)$", m.get("ticker", ""))
        if hit and float(hit.group(1)) > 0:
            return "above", float(hit.group(1))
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


def fetch_candles(client, series, m, candle_minutes):
    close = parse_ts(m["close_time"])
    span = (max(MARKS_MIN) + 2 * candle_minutes) * 60
    q = urllib.parse.urlencode({"start_ts": close - span, "end_ts": close, "period_interval": candle_minutes})
    if m["route"] == "hist":
        url = f"{KALSHI}/historical/markets/{m['ticker']}/candlesticks?{q}"
    else:
        url = f"{KALSHI}/series/{series}/markets/{m['ticker']}/candlesticks?{q}"
    return parse_candles(client.get(url))


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_cb_chunk(client, product, idx):
    """{minute start ts: close} for the 300 minutes starting at idx * 300 * 60 (Coinbase Exchange public candles, granularity 60)."""
    start = idx * CB_CHUNK * 60
    q = urllib.parse.urlencode({"granularity": 60, "start": iso(start), "end": iso(start + (CB_CHUNK - 1) * 60)})
    txt = client.get(f"{COINBASE_HOST}/products/{product}/candles?{q}")
    data = json_of(txt, [], list, "Coinbase candles")
    if any(not isinstance(r, (list, tuple)) for r in data):
        raise RuntimeError("Coinbase candles: a row is not a list")
    return {str(int(r[0])): float(r[4]) for r in data if len(r) >= 5}


def cb_chunks_needed(close, vol_window):
    lo = close - (max(MARKS_MIN) + vol_window + 2) * 60
    hi = close - min(MARKS_MIN) * 60
    return range(lo // (CB_CHUNK * 60), hi // (CB_CHUNK * 60) + 1)


# ---------------------------------------------------------------- entries: one per (market, snapshot, side)
def eastern_day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(EASTERN).date().isoformat()


def entries(asset, m, closes, candles, vol_window=60, max_age_s=3600):
    """Rows for one settled market: dict(asset, day, mark, side, fair, fair_yes, yes_won, ask, edge_c, net_c, age_s, win)."""
    close = parse_ts(m["close_time"])
    ps = parse_strike(m)
    if close is None or ps is None or m.get("result") not in ("yes", "no") or not candles:
        return []
    kind, strike = ps
    yes_won = m["result"] == "yes"
    day = eastern_day(close)
    rows = []
    for mark in MARKS_MIN:
        t = close - mark * 60
        spot = spot_at(closes, t)
        sig = vol_1m(closes, t, vol_window)
        if not spot or sig is None or abs(spot - strike) / spot < EXCLUDE_NEAR:
            continue
        p_above = fair_above(spot, strike, sig, mark)
        if p_above is None:
            continue
        fair_yes = p_above if kind == "above" else 1.0 - p_above
        last = [c for c in candles if c["t"] <= t]
        if not last or t - last[-1]["t"] > max_age_s:
            continue
        q = last[-1]
        ya, yb = q["ac"], q["bc"]
        if ya is None or yb is None or yb > ya:          # no two-sided quote, or a crossed book
            continue
        for side in ("YES", "NO"):
            ask = ya if side == "YES" else 1.0 - yb
            fair = fair_yes if side == "YES" else 1.0 - fair_yes
            won = yes_won if side == "YES" else not yes_won
            a_c = round(ask * 100)
            if not 2 <= a_c <= 98:
                continue
            rows.append(dict(asset=asset, day=day, mark=mark, side=side, fair=fair, fair_yes=fair_yes, yes_won=yes_won, ask=ask,
                             edge_c=100.0 * (fair - ask), win=1.0 if won else 0.0, age_s=t - q["t"],
                             net_c=100.0 * ((1.0 if won else 0.0) - ask - fee(ask))))
    return rows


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
    return dict(n=n, days=len({r["day"] for r in rows}), mean_c=(sum(r["net_c"] for r in rows) / n) if n else None)


def h1_rows(rows):
    return [r for r in rows if round(r["edge_c"], 6) >= EDGE_MIN_C]


def analyse(rows, boot=NBOOT, incomplete=False):
    h1 = h1_rows(rows)
    s = summarize(h1)
    b = day_bootstrap(by_day(h1), "h1", boot)
    lo, hi = (b[1], b[2]) if b else (-math.inf, math.inf)
    res = dict(all_n=len(rows), all_days=len({r["day"] for r in rows}), incomplete=incomplete, h1=s, lo=lo, hi=hi,
               verdict=verdict(s["days"], s["n"], lo, hi, incomplete), boot=boot)
    res["buckets"] = [(e, summarize([r for r in rows if round(r["edge_c"], 6) >= e])) for e in EDGE_BUCKETS_C]
    res["marks"] = [(k, summarize([r for r in h1 if r["mark"] == k])) for k in MARKS_MIN]
    res["assets"] = [(k, summarize([r for r in h1 if r["asset"] == k])) for k in sorted({r["asset"] for r in rows})]
    res["sides"] = [(k, summarize([r for r in h1 if r["side"] == k])) for k in ("YES", "NO")]
    fresh = [r for r in h1 if r["age_s"] <= FRESH_AGE_S]
    res["fresh"] = summarize(fresh)
    ages = sorted(r["age_s"] for r in h1)
    res["median_age_min"] = ages[len(ages) // 2] / 60.0 if ages else None
    cal = []
    yes_rows = [r for r in rows if r["side"] == "YES"]      # one row per (market, snapshot): the YES fair against the YES outcome
    for d in range(10):
        part = [r for r in yes_rows if d / 10 <= r["fair_yes"] < (d + 1) / 10 or (d == 9 and r["fair_yes"] == 1.0)]
        cal.append((d, len(part), (sum(r["fair_yes"] for r in part) / len(part)) if part else None,
                    (sum(1.0 for r in part if r["yes_won"]) / len(part)) if part else None))
    res["calibration"] = cal
    return res


# ---------------------------------------------------------------- report
def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def _line(label, s):
    return f"COUNT {label} contracts={s['n']} days={s['days']} mean_net_c={_c(s['mean_c'])}"


def render(res, stats=None, vol_window=60, candle_minutes=60):
    h1 = res["h1"]
    L = ["Crypto fair-value check, KXBTCD and KXETHD against a Black-Scholes N(d2). MEASURE ONLY: nothing here places an order or touches an account.",
         "Cents per contract, net of the taker fee 0.07 x P x (1 - P). Resampling unit: whole Eastern-time calendar days.",
         f"Spot and vol: Coinbase Exchange 1-minute candles (vol window {vol_window} min, zero drift). Kalshi settles on CF Benchmarks BRTI "
         "(a 60-second multi-venue average), so Coinbase differs by a basis that blurs strikes near spot; strikes within 0.05% of spot are dropped.",
         f"Kalshi quotes: {candle_minutes}-minute bid/ask candles, last completed candle at the snapshot (median age of the H1 quotes: "
         f"{_c(res['median_age_min'])} min). With hourly candles the 30/10/5-minute quotes can be stale; a stale ask is not one that could be hit."]
    if stats:
        L.append(f"Requests sent: {stats['calls']} of {stats['budget']} allowed, retries: {stats['retries']}, markets read: {stats['markets']}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the download was cut short (" + (stats or {}).get("reason", "unknown") + "). The numbers cover only what was "
                 "fetched and the verdict cannot be PROVE or KILL. Run again later; cached answers are reused, so it resumes.")
    L.append("H1 (pre-registered): buying the side where model fair beats the ask by >= 5 cents nets a positive return after the taker fee. "
             "H2 (counter): the market is efficient, net <= 0. Only H1 gets a verdict.")
    L.append(f"H1 sample: contracts={h1['n']} days={h1['days']} mean_net_c={_c(h1['mean_c'])} "
             f"p5={_c(res['lo'])} p95={_c(res['hi'])} (bootstrap {res['boot']}x over whole days)")
    L.append(f"Gate for any later live use: {MIN_DAYS}+ days, >= {MIN_CONTRACTS} contracts at the 5-cent edge, a positive lower (5th percentile) "
             "bound, and Pete's explicit go-ahead. This report changes nothing.")
    L.append("Counts and averages only below (no verdict):")
    for e, s in res["buckets"]:
        L.append(_line(f"edge>={e:g}c", s))
    for k, s in res["marks"]:
        L.append(_line(f"h1 minutes_to_close={k}", s))
    for k, s in res["assets"]:
        L.append(_line(f"h1 asset={k}", s))
    for k, s in res["sides"]:
        L.append(_line(f"h1 side={k}", s))
    L.append(_line(f"h1 fresh_quote<={FRESH_AGE_S // 60}min", res["fresh"]))
    L.append("Calibration (all YES-side snapshots, model fair vs realized YES rate, by model decile):")
    for d, n, mf, rr in res["calibration"]:
        L.append(f"CAL decile={d + 1} model_range={d * 10}-{(d + 1) * 10}% n={n} model_mean={_c(None if mf is None else 100 * mf)}% "
                 f"realized={_c(None if rr is None else 100 * rr)}%")
    L.append(f"RESULT: cryptofair verdict={res['verdict']} contracts={h1['n']} days={h1['days']} mean_net_c={_c(h1['mean_c'])} "
             f"p5_c={_c(res['lo'])} p95_c={_c(res['hi'])} edge_min_c={EDGE_MIN_C:g} vol_window_min={vol_window} "
             f"candle_min={candle_minutes} complete={'no' if res['incomplete'] else 'yes'}")
    return "\n".join(L)


# ---------------------------------------------------------------- run
def run(client, days, cache, vol_window=60, candle_minutes=60, boot=NBOOT, now=None, max_moneyness=MAX_MONEYNESS):
    now = time.time() if now is None else now
    since = now - days * 86400
    max_age = candle_minutes * 60
    rows, stats, giveups, reason = [], {"markets": 0}, 0, None

    def stop(e):
        nonlocal giveups, reason
        if isinstance(e, BudgetExceeded):
            reason = "request budget used up"
            return True
        giveups += 1
        reason = f"data source would not answer ({str(e)[:40]})"
        return giveups >= MAX_GIVEUPS

    for series, product in SERIES.items():
        try:
            ms = cached(cache_path(cache, "markets", f"{series}-{int(days)}.json"), lambda: fetch_markets(client, series, since), ttl=6 * 3600)
        except (RuntimeError, ValueError) as e:
            if stop(e):
                break
            continue
        giveups = 0
        closes = {}
        for idx in sorted({i for m in ms for i in cb_chunks_needed(parse_ts(m["close_time"]), vol_window)}):
            fresh = (idx + 1) * CB_CHUNK * 60 > now - 3600
            try:
                chunk = cached(cache_path(cache, "coinbase", product, f"{idx}.json"), lambda: fetch_cb_chunk(client, product, idx),
                               ttl=600 if fresh else None)
                giveups = 0
            except (RuntimeError, ValueError) as e:
                if stop(e):
                    break
                continue
            closes.update({int(k): v for k, v in chunk.items()})
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
        for m in ms:
            close = parse_ts(m["close_time"])
            ps = parse_strike(m)
            spot = spot_at(closes, close - max(MARKS_MIN) * 60)
            if ps is None or not spot or abs(math.log(spot / ps[1])) > max_moneyness:
                continue
            try:
                cs = cached(cache_path(cache, "kalshi", series, f"{m['ticker']}-{candle_minutes}.json"),
                            lambda: fetch_candles(client, series, m, candle_minutes))
                giveups = 0
            except (RuntimeError, ValueError) as e:
                if stop(e):
                    break
                continue
            stats["markets"] += 1
            rows += entries(product, m, closes, cs, vol_window, max_age)
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
    stats.update(calls=client.calls, retries=client.retries, budget=client.budget, reason=reason or "")
    return analyse(rows, boot, bool(reason)), stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=120, help="how far back to look (default 120)")
    ap.add_argument("--vol-window", type=int, default=60, choices=(60, 1440), help="minutes of 1-minute returns for vol (60, or 1440 for the 24h variant)")
    ap.add_argument("--candle-minutes", type=int, default=60, choices=(1, 60), help="Kalshi candle width; 1 gives fresh quotes at many more requests")
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--gap", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--estimate", action="store_true", help="print the request budget a full run could need, send nothing")
    a = ap.parse_args(argv)
    if a.estimate:
        cb = len(SERIES) * math.ceil(a.days * 1440 / CB_CHUNK)
        print(f"A full run needs about {len(SERIES) * 12} Kalshi market-list pages, up to {cb} Coinbase candle requests "
              f"({a.days} days x 1440 minutes / {CB_CHUNK} per request, per coin), plus one Kalshi candle request per settled strike within "
              f"{MAX_MONEYNESS:.0%} of spot (roughly 1,000 to 6,000 a coin). Hard cap: {a.max_requests}. At {a.gap}s a request that is "
              "one to three hours the first time, near-instant on a rerun (cached). Nothing was sent.")
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    res, stats = run(client, a.days, a.cache, a.vol_window, a.candle_minutes, max(200, a.boot))
    print(render(res, stats, a.vol_window, a.candle_minutes))
    return 0 if not res["incomplete"] else 2


if __name__ == "__main__":
    sys.exit(main())
