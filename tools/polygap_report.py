#!/usr/bin/env python3
"""Kalshi vs Polymarket non-sports price gap, offline shadow (idea 3 of docs/research/profit-sweep-2026-12-06-r2.md). MEASURE ONLY.

    python3 tools/polygap_report.py --estimate          # how many requests a full run would need, then stop (sends nothing)
    python3 tools/polygap_report.py                      # read public history of both venues, then print the report
    python3 tools/polygap_report.py --days 120 --max-requests 3000 --per-event 6 --slip-c 1.5

Matched family (hand-built, exact): the daily "Bitcoin / Ethereum above X on <date>, 7PM ET" ladders. Polymarket lists them as one
event per day and asset; Kalshi lists the same instant as its 19:00 ET hourly ladder (series KXBTCD, KXETHD, "above" strikes). A pair
is one Polymarket threshold and the Kalshi strike within one dollar of it, closing at the same minute. Resolution wording differs
(Polymarket: Binance 1h candle close; Kalshi: CF Benchmarks real-time index), so a pair can settle differently; that disagreement
rate is printed, and the Kalshi result is what the Kalshi trade is scored on. Fed, CPI and jobs markets are NOT matched: their
titles are not reliably pairable by code (see docs/changes/182-polygap-shadow.md).

Pre-registered H1: when Polymarket's last price is above Kalshi's YES ask by more than Kalshi's fee plus a slippage allowance, buying
Kalshi YES at the ask has positive realized net return (and the mirror for NO when Polymarket is below Kalshi's YES bid). Polymarket's
price is used as a fair-price signal, NOT as an arbitrage lock; nothing is ever bought on Polymarket. Only H1 gets a verdict.

HARD RULES (a test enforces the network ones): same safety pattern as tools/flscan_report.py and tools/wxtail_report.py.
  * Offline research. Only public, unauthenticated GETs of Kalshi market data and Polymarket public market data (Gamma events, CLOB
    price history), anything else refused in code. No key, login, order, balance or account call on either venue; never imports
    trading code (the fee rate is read from the engine file as TEXT); never reads ~/combowatch; never starts or touches the app.
  * NEVER run inside the app loops: it sleeps between requests and backs off, which would be a stall under odds.lock. It is a
    standalone command Pete runs by hand. This tool never trades, on either venue.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off on 429/5xx/network
    errors, a HARD request budget (--max-requests), and a stop after repeated give-ups. If anything was cut short the report says
    INCOMPLETE, exits 2 and no verdict is printed. Answers are cached on disk (outside the repo, ~/dev/research/polygap), so a rerun resumes.
  * Output is cents per contract, fractions and counts. No dollar amounts, balances or tickers (series names only).

Gate (net cents per contract after Kalshi's fee and the slippage allowance; whole Eastern-time days are the resampling unit): H1 is
tested at the 50-minute and the 20-minute entry (Kalshi's hourly ladder only exists for the last hour). For each: COLLECTING under 60
days; PROVE needs a pick from the OLDEST 70% of days (mean above zero, enough contracts), bootstrap 5th percentile above 0, >= 60 days,
>= 200 contracts, and the NEWEST 30% positive. Overall: PROVE only if both entries PROVE, KILL if the high end is below 0 at both,
else INCONCLUSIVE. Quarter Kelly on the lower-bound win rate is an INFO line only. If Polymarket's public history is too thin to reach
the gate, the report says so (INFO polygap_thin) instead of inventing numbers. Design, caveats: docs/changes/182-polygap-shadow.md.
"""
import argparse
import gzip
import hashlib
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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
KALSHI_HOST = "https://api.elections.kalshi.com"
POLY_HOSTS = ("https://gamma-api.polymarket.com", "https://clob.polymarket.com")
KALSHI = KALSHI_HOST + "/trade-api/v2"
GAMMA, CLOB = POLY_HOSTS
USER_AGENT = "polygap-report/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/polygap"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = {  # host -> exact path regexes of the only requests this tool will ever send (all GET, all public)
    KALSHI_HOST: (rf"/trade-api/v2/series/{ID}", r"/trade-api/v2/markets", r"/trade-api/v2/historical/markets",
                  r"/trade-api/v2/historical/cutoff", rf"/trade-api/v2/historical/markets/{ID}/candlesticks",
                  rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks"),
    GAMMA: (r"/events",),
    CLOB: (r"/prices-history",),
}
# Matched families: (name, Kalshi series, Polymarket slug word).
FAMILIES = (("btc", "KXBTCD", "bitcoin"), ("eth", "KXETHD", "ethereum"))
EASTERN = ZoneInfo("America/New_York")
CLOSE_HOUR_ET = 19                    # both venues settle this ladder at 7 PM Eastern
MARKS_MIN = (50, 20)                  # minutes before close at which the last quotes are taken (Kalshi's ladder opens an hour before)
KALSHI_STALE_S = 15 * 60              # a Kalshi minute quote older than this at the mark is not used
POLY_STALE_S = 30 * 60                # a Polymarket price older than this at the mark is not used
MIN_POLY_VOLUME = 100.0               # Polymarket's own lifetime-volume figure a threshold needs before its price counts (thin books quote junk mids)
PER_EVENT = 5                         # thresholds per day and asset, the central ones of Polymarket's ladder (chosen before any price is read)
STRIKE_TOL = 1.0                      # Kalshi strikes sit a cent under the round number ("95299.99" vs "95,300")
SLIP_C = 1.0                          # conservative slippage allowance per contract, cents (no book depth in history)
ASK_LO, ASK_HI = 2, 98                # cents: only trade sides priced inside this band
MIN_DAYS = 60
MIN_CONTRACTS = 200
MIN_PICK = 100                        # contracts needed in the oldest 70% for the pick
OLD_FRAC = 0.70
NBOOT = 2000
MAX_REQUESTS = 2500
MAX_GIVEUPS = 3                       # consecutive failed requests (after retries) before the run stops, INCOMPLETE
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
SOURCES = ("binance", "coinbase", "chainlink", "kraken", "cf benchmarks")


def engine_fee_rate():
    """Kalshi's fee rate from the engine's own FEE_RATE line (read as text: importing the engine would run trading code)."""
    for src in (HERE.parent / "nfl_combo_planner.py", HERE / "nfl_combo_planner.py"):
        try:
            hit = re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", src.read_text(errors="ignore"), re.M)
        except OSError:
            continue
        if hit:
            return float(hit.group(1))
    return 0.07


FEE_RATE = engine_fee_rate()


def fee_rounded(p, mult=1.0):
    """Kalshi's fee for ONE contract at price p (dollars), rounded UP to the cent, as dollars: ceil_to_cent(rate x mult x p x (1-p))."""
    return math.ceil(round(FEE_RATE * mult * p * (1 - p) * 100, 6)) / 100


# ---------------------------------------------------------------- polite, bounded, public client
class BudgetExceeded(RuntimeError):
    pass


class AllowlistRedirect(urllib.request.HTTPRedirectHandler):
    """urllib follows redirects on its own; this re-runs Client.allowed() on every hop so a redirect can never leave the public allowlist."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not Client.allowed(urllib.parse.urljoin(req.full_url, newurl)):
            raise urllib.error.HTTPError(req.full_url, code, "redirect refused (not on the public allowlist)", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


SAFE_OPENER = urllib.request.build_opener(AllowlistRedirect())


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
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body.decode()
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


def token_cache_name(token):
    """Cache file name for one Polymarket price history: a hash of the WHOLE token, so two tokens that share a prefix never share a
    file. Only [A-Za-z0-9._-]. Files an older run named from the token's first 40 characters are simply never matched (the history is
    fetched again and cached under the new name)."""
    return "h" + hashlib.sha256(str(token).encode()).hexdigest()[:32] + ".json"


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


# ---------------------------------------------------------------- time and naming helpers
def parse_ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def eastern_day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(EASTERN).date().isoformat()


def close_ts_of(day):
    """UTC timestamp of 7 PM Eastern on a date (daylight saving handled)."""
    return int(datetime(day.year, day.month, day.day, CLOSE_HOUR_ET, tzinfo=EASTERN).timestamp())


def kalshi_event(series, day):
    return f"{series}-{day:%y}{day:%b}{day:%d}{CLOSE_HOUR_ET}".upper()


def poly_slug(word, day):
    return f"{word}-above-on-{MONTHS[day.month - 1]}-{day.day}-{day.year}-7pm-et"


# ---------------------------------------------------------------- fetch and parse
def fetch_series_mult(client, series):
    """The series' fee multiplier (default 1.0)."""
    txt = client.get(f"{KALSHI}/series/{series}")
    s = (json.loads(txt) if txt else {}).get("series", {}) or {}
    try:
        m = float(s.get("fee_multiplier"))
        return m if m > 0 else 1.0
    except (TypeError, ValueError):
        return 1.0


def fetch_cutoff(client):
    """Unix time before which settled Kalshi markets live under /historical, 0 if unknown."""
    txt = client.get(f"{KALSHI}/historical/cutoff")
    return parse_ts((json.loads(txt) if txt else {}).get("market_settled_ts")) or 0


def source_label(text):
    t = str(text or "").lower()
    return next((s for s in SOURCES if s in t), "unknown")


def parse_poly_event(txt):
    """Polymarket event JSON text -> [{threshold, token, result, end, source, rule}] for the 'above' threshold markets (cached form)."""
    evs = json.loads(txt) if txt else []
    out = []
    for m in (evs[0].get("markets", []) if evs else []):
        try:
            outcomes, prices, tokens = (json.loads(m[k]) for k in ("outcomes", "outcomePrices", "clobTokenIds"))
            thr = float(str(m.get("groupItemTitle") or "").replace(",", ""))
        except (KeyError, TypeError, ValueError):
            continue
        if " above " not in str(m.get("question", "")).lower() or not outcomes or str(outcomes[0]).lower() != "yes":
            continue
        try:
            res = {1.0: "yes", 0.0: "no"}.get(float(prices[0]))     # a resolved market pays exactly 1 or 0
        except (TypeError, ValueError, IndexError):
            res = None
        end = parse_ts(m.get("endDate"))
        if res is None or end is None or not tokens:
            continue
        try:
            vol = float(m.get("volumeNum") or m.get("volume") or 0)
        except (TypeError, ValueError):
            vol = 0.0
        out.append(dict(threshold=thr, token=str(tokens[0]), result=res, end=end, volume=vol,
                        source=source_label(str(m.get("resolutionSource") or "") + " " + str(m.get("description") or "")[:600])))
    return out


def fetch_poly_event(client, slug):
    return parse_poly_event(client.get(f"{GAMMA}/events?{urllib.parse.urlencode({'slug': slug})}"))


KEEP = ("ticker", "event_ticker", "result", "close_time", "strike_type", "floor_strike")


def fetch_kalshi_markets(client, event, route):
    """Settled markets of one Kalshi event ladder: [{ticker, ..., rules (source label), route}]."""
    out, cur = [], None
    while True:
        q = {"event_ticker": event, "limit": 1000}
        if route == "live":
            q["status"] = "settled"
        if cur:
            q["cursor"] = cur
        path = "/historical/markets" if route == "hist" else "/markets"
        txt = client.get(f"{KALSHI}{path}?{urllib.parse.urlencode(q)}")
        d = json.loads(txt) if txt else {}
        for m in d.get("markets", []):
            if m.get("result") in ("yes", "no") and m.get("strike_type") == "greater" and m.get("floor_strike") is not None:
                out.append(dict({k: m.get(k) for k in KEEP}, route=route, source=source_label(m.get("rules_primary"))))
        cur = d.get("cursor")
        if not cur:
            return out


def parse_candles(txt):
    """[{t, ac, bc}] ascending by end time: yes ask close and yes bid close as dollars (None if absent)."""
    out = []
    for c in (json.loads(txt) if txt else {}).get("candlesticks", []):
        def px(side):
            v = c.get(side) or {}
            try:
                return float(v.get("close_dollars", v.get("close")))
            except (TypeError, ValueError):
                return None
        out.append({"t": c.get("end_period_ts"), "ac": px("yes_ask"), "bc": px("yes_bid")})
    return sorted((c for c in out if c["t"] is not None), key=lambda c: c["t"])


def fetch_candles(client, series, m):
    close = parse_ts(m["close_time"])
    q = urllib.parse.urlencode({"start_ts": close - (max(MARKS_MIN) * 60 + KALSHI_STALE_S), "end_ts": close, "period_interval": 1})
    if m["route"] == "hist":
        return parse_candles(client.get(f"{KALSHI}/historical/markets/{m['ticker']}/candlesticks?{q}"))
    return parse_candles(client.get(f"{KALSHI}/series/{series}/markets/{m['ticker']}/candlesticks?{q}"))


def fetch_poly_history(client, token, close):
    """[[t, p]] ascending: Polymarket's public price history for one outcome token over the window before close."""
    q = urllib.parse.urlencode({"market": token, "startTs": close - 4 * 3600, "endTs": close, "fidelity": 1})
    txt = client.get(f"{CLOB}/prices-history?{q}")
    pts = [[int(h["t"]), float(h["p"])] for h in (json.loads(txt) if txt else {}).get("history", []) if "t" in h and "p" in h]
    return sorted(pts)


# ---------------------------------------------------------------- matching and observations
def match_pairs(poly, kalshi, per_event=PER_EVENT):
    """Pair Polymarket thresholds with Kalshi strikes (same close minute, strike within STRIKE_TOL). Only the `per_event` central
    Polymarket thresholds (by rank, chosen from the ladder alone, before any price or result is read) are considered.
    Returns (pairs, unmatched_count): pairs [{poly, kalshi}]."""
    ladder = sorted(poly, key=lambda p: p["threshold"])
    if per_event and len(ladder) > per_event:
        lo = (len(ladder) - per_event) // 2
        ladder = ladder[lo:lo + per_event]
    pairs, miss = [], 0
    for p in ladder:
        hit = [k for k in kalshi if abs(float(k["floor_strike"]) - p["threshold"]) <= STRIKE_TOL
               and abs((parse_ts(k["close_time"]) or 0) - p["end"]) <= 300]
        if hit:
            pairs.append(dict(poly=p, kalshi=min(hit, key=lambda k: abs(float(k["floor_strike"]) - p["threshold"]))))
        else:
            miss += 1
    return pairs, miss


def last_at(seq, t, stale, key):
    """Last element of seq (ascending, time = key(x)) at or before t and no older than `stale` seconds, else None."""
    best = None
    for x in seq:
        if key(x) <= t:
            best = x
        else:
            break
    return best if best is not None and t - key(best) <= stale else None


def observations(family, mult, pair, candles, hist, slip_c=SLIP_C):
    """One dict per mark where BOTH venues have a fresh, sane price. Fields: family, day, mark, gap_c (Polymarket price minus Kalshi mid, cents),
    k_mid, p, yes_won, agree (Polymarket result == Kalshi result), side (YES / NO / None), and for a trade: ask_c, win, net_c, cost.
    A trade needs the Polymarket price to beat Kalshi's ask (YES) or fall under its bid (NO) by more than Kalshi's fee plus slip_c; it is
    scored on the Kalshi result."""
    k, p = pair["kalshi"], pair["poly"]
    close = parse_ts(k["close_time"])
    if close is None or k.get("result") not in ("yes", "no") or not candles or not hist:
        return []
    day, yes_won = eastern_day(close), k["result"] == "yes"
    rows = []
    for mark in MARKS_MIN:
        t = close - mark * 60
        kc = last_at(candles, t, KALSHI_STALE_S, lambda c: c["t"])
        pp = last_at(hist, t, POLY_STALE_S, lambda h: h[0])
        if kc is None or pp is None:
            continue
        ya, yb, pm = kc["ac"], kc["bc"], pp[1]
        if ya is None or yb is None or yb > ya or not 0.0 <= pm <= 1.0:      # no two-sided quote, a crossed book, or a bad price
            continue
        row = dict(family=family, day=day, mark=mark, gap_c=100 * (pm - (ya + yb) / 2), k_mid=(ya + yb) / 2, p=pm, yes_won=yes_won,
                   agree=(p["result"] == k["result"]), src=(p["source"], k["source"]), side=None)
        for side, price, edge, won in (("YES", ya, pm - ya, yes_won), ("NO", 1 - yb, yb - pm, not yes_won)):
            ask_c = round(price * 100)
            fee = fee_rounded(price, mult)
            if ASK_LO <= ask_c <= ASK_HI and 100 * (edge - fee) - slip_c > 0:
                w = 1.0 if won else 0.0
                row.update(side=side, ask_c=ask_c, win=w, net_c=100 * (w - price - fee) - slip_c, cost=price + fee + slip_c / 100)
        rows.append(row)
    return rows


# ---------------------------------------------------------------- statistics
def day_bootstrap(clusters, key, boot=NBOOT, pct=5):
    """(mean, low, high) of the pooled per-contract mean of `key` resampling whole days; low/high at pct and 100-pct. Seeded."""
    cl = [(sum(v), len(v)) for v in clusters.values() if v]
    n = sum(k for _, k in cl)
    if not n:
        return None
    mean = sum(s for s, _ in cl) / n
    if len(cl) < 2:
        return mean, -math.inf, math.inf
    rng = random.Random(zlib.crc32(key.encode()))
    means = sorted(sum(s for s, _ in p) / sum(k for _, k in p) for p in (rng.choices(cl, k=len(cl)) for _ in range(boot)))
    return mean, means[int(pct / 100 * (boot - 1))], means[int((100 - pct) / 100 * (boot - 1))]


def clusters_of(rows, field):
    d = defaultdict(list)
    for r in rows:
        d[r["day"]].append(r[field])
    return d


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def kelly_quarter(rows, boot=NBOOT, key="k"):
    """Informational: quarter Kelly (fraction of bankroll) at the bootstrap 5th-percentile win rate. 0 when q_lb <= cost."""
    cl = [(sum(v), len(v)) for v in clusters_of(rows, "win").values()]
    n = sum(k for _, k in cl)
    if not n or len(cl) < 2:
        return 0.0, None
    rng = random.Random(zlib.crc32(key.encode()))
    qs = sorted(sum(s for s, _ in p) / sum(k for _, k in p) for p in (rng.choices(cl, k=len(cl)) for _ in range(boot)))
    q_lb = qs[int(0.05 * (boot - 1))]
    c = sum(r["cost"] for r in rows) / len(rows)
    f = (q_lb - c) / (1 - c) if q_lb > c and c < 1 else 0.0
    return 0.25 * f, q_lb


def h1_mark(rows, boot, incomplete):
    """Gate for ONE entry time on the H1 sample (every triggered Kalshi trade, both sides)."""
    days = sorted({r["day"] for r in rows})
    cut = days[max(0, math.ceil(OLD_FRAC * len(days)) - 1)] if days else None
    old, new = [r for r in rows if r["day"] <= cut], [r for r in rows if r["day"] > cut]
    old_m = mean([r["net_c"] for r in old])
    pick = len(old) >= MIN_PICK and old_m is not None and old_m > 0
    out = dict(n=len(rows), days=len(days), pick=pick, mean_c=None, lo=None, hi=None, newest_c=mean([r["net_c"] for r in new]),
               win=mean([r["win"] for r in rows]), cost_c=None if not rows else 100 * mean([r["cost"] for r in rows]), kelly=0.0, q_lb=None)
    if rows:
        b = day_bootstrap(clusters_of(rows, "net_c"), "h1", boot, 5)
        out.update(mean_c=b[0], lo=b[1], hi=b[2])
        out["kelly"], out["q_lb"] = kelly_quarter(rows, boot, "h1kelly")
    if incomplete:
        out["verdict"] = "INCOMPLETE"
    elif len(days) < MIN_DAYS:
        out["verdict"] = "COLLECTING"
    elif pick and out["lo"] > 0 and len(rows) >= MIN_CONTRACTS and out["newest_c"] is not None and out["newest_c"] > 0:
        out["verdict"] = "PROVE"
    elif out["hi"] is not None and out["hi"] < 0:
        out["verdict"] = "KILL"
    else:
        out["verdict"] = "INCONCLUSIVE"
    return out


def brier(rows, field):
    return mean([(r[field] - (1.0 if r["yes_won"] else 0.0)) ** 2 for r in rows])


def analyse(obs, boot=NBOOT, incomplete=False, coverage=None):
    """H1 gate at both entries (verdicts) plus count-only gap and calibration lines. obs: observation rows from all pairs."""
    cov = dict(coverage or {})
    res = {"incomplete": incomplete, "h1": {}, "cov": cov, "compared": len(obs), "compared_days": len({r["day"] for r in obs}), "marks": {}}
    for mark in MARKS_MIN:
        allm = [r for r in obs if r["mark"] == mark]
        trades = [r for r in allm if r["side"]]
        res["h1"][mark] = h1_mark(trades, boot, incomplete)
        res["marks"][mark] = dict(n=len(allm), days=len({r["day"] for r in allm}), signals=len(trades),
                                  mean_gap_c=mean([r["gap_c"] for r in allm]), mean_abs_gap_c=mean([abs(r["gap_c"]) for r in allm]),
                                  brier_kalshi=brier([dict(r, v=r["k_mid"]) for r in allm], "v"), brier_poly=brier(allm, "p"),
                                  disagree=None if not allm else 1 - mean([1.0 if r["agree"] else 0.0 for r in allm]))
    res["sources"] = defaultdict(int)
    for r in obs:
        res["sources"][r["src"]] += 1
    res["thin"] = res["compared_days"] < MIN_DAYS or res["compared"] < MIN_CONTRACTS
    return res


def overall(res):
    vs = [res["h1"][m]["verdict"] for m in MARKS_MIN]
    if res["incomplete"]:
        return "INCOMPLETE"
    if "COLLECTING" in vs:
        return "COLLECTING"
    if all(v == "PROVE" for v in vs):
        return "PROVE"
    if all(v == "KILL" for v in vs):
        return "KILL"
    return "INCONCLUSIVE"


# ---------------------------------------------------------------- report
def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def render(res, stats=None, slip_c=SLIP_C):
    cov = res["cov"]
    L = ["Kalshi vs Polymarket gap on matched non-sports ladders (BTC and ETH above a threshold at 7 PM ET). MEASURE ONLY: nothing here "
         "places an order or touches an account on either venue.",
         f"Cents per contract, net of Kalshi's fee and a {slip_c:g}c slippage allowance. Resampling unit: whole Eastern-time days.",
         "H1 (pre-registered): when Polymarket's price beats Kalshi's ask (or undercuts its bid) by more than fee plus slippage, buying that "
         "Kalshi side has positive realized net return. Polymarket is a fair-price signal, never a place to buy. Only H1 gets a verdict."]
    if stats:
        L.append(f"Requests sent: {stats['calls']} of {stats['budget']} allowed, retries: {stats['retries']}, days asked: {stats['days']}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the download was cut short (" + (stats or {}).get("reason", "unknown") + "). The numbers below cover only "
                 "what was fetched and NO verdict is given. Run again later; cached answers are reused, so it resumes.")
    L.append(f"RESULT polygap_counts day_asset_pairs={cov.get('day_assets', 0)} with_polymarket_event={cov.get('poly_events', 0)} "
             f"matched_pairs={cov.get('matched_any', 0)} scored_pairs={cov.get('pairs', 0)} skipped_thin_polymarket_volume={cov.get('low_volume', 0)} unmatched_thresholds={cov.get('unmatched', 0)} comparable_pair_marks={res['compared']} "
             f"comparable_days={res['compared_days']} complete={'no' if res['incomplete'] else 'yes'}")
    for m in MARKS_MIN:
        h = res["h1"][m]
        L.append(f"RESULT polygap_h1 mark={m}m n={h['n']} days={h['days']} win_rate={_c(h['win'])} cost_c={_c(h['cost_c'])} mean_c={_c(h['mean_c'])} "
                 f"lo5={_c(h['lo'])} hi95={_c(h['hi'])} newest30_c={_c(h['newest_c'])} picked_on_oldest70={'yes' if h['pick'] else 'no'} verdict={h['verdict']}")
        L.append(f"INFO kelly mark={m}m lower_bound_win_rate={_c(h['q_lb'])} quarter_kelly_fraction={h['kelly']:.4f} (informational only)")
    for m in MARKS_MIN:
        k = res["marks"][m]
        L.append(f"COUNT polygap_gap mark={m}m pair_marks={k['n']} days={k['days']} signals={k['signals']} mean_gap_c={_c(k['mean_gap_c'])} "
                 f"mean_abs_gap_c={_c(k['mean_abs_gap_c'])} brier_kalshi_mid={_c(k['brier_kalshi'])} brier_polymarket={_c(k['brier_poly'])} "
                 f"outcome_disagree_fraction={_c(k['disagree'])} (count-only, no verdict)")
    for (ps, ks), n in sorted(res["sources"].items()):
        L.append(f"COUNT polygap_wording polymarket_source={ps} kalshi_source={ks} pair_marks={n} (resolution wording differs by venue; audit by hand)")
    if res["thin"]:
        L.append(f"INFO polygap_thin yes comparable_days={res['compared_days']} (gate needs {MIN_DAYS}) comparable_pair_marks={res['compared']} "
                 f"(gate needs {MIN_CONTRACTS} triggered): Polymarket's public history for these markets is too thin to reach the gate; "
                 f"no verdict is invented. Pairs without a fresh Polymarket price, or with thin Polymarket volume, are counted, not scored.")
    else:
        L.append("INFO polygap_thin no (public history covers enough days and pair-marks to test the gate)")
    L.append(f"RESULT polygap_verdict {overall(res)} (H1; triggered days at the 50m entry {res['h1'][MARKS_MIN[0]]['days']}; PROVE needs both entries)")
    L.append("PROVE needs: picked from the oldest 70% of days (mean above zero), 5th percentile above 0, at least "
             f"{MIN_DAYS} days, {MIN_CONTRACTS} contracts, newest 30% positive. Polymarket history is last-trade prices without a book and history "
             "has no Kalshi depth: a PROVE only justifies a forward shadow, never a trade. Trading Polymarket needs eligibility checks "
             "(docs/changes/182-polygap-shadow.md); this tool never trades.")
    return "\n".join(L)


# ---------------------------------------------------------------- run
class Stop(Exception):
    pass


def run(client, families, days, cache, boot=NBOOT, now=None, per_event=PER_EVENT, slip_c=SLIP_C, min_vol=MIN_POLY_VOLUME):
    now = time.time() if now is None else now
    today = datetime.fromtimestamp(now, timezone.utc).astimezone(EASTERN).date()
    state = dict(giveups=0, reason=None)

    def get(path, producer, ttl=None):
        try:
            val = cached(path, producer, ttl)
            state["giveups"] = 0
            return val
        except BudgetExceeded:
            state["reason"] = "request budget used up"
        except (RuntimeError, ValueError) as e:
            state["giveups"] += 1
            state["reason"] = f"a venue would not answer ({str(e)[:40]})"
            if state["giveups"] < MAX_GIVEUPS:
                return None
        raise Stop

    obs, cov = [], defaultdict(int)
    try:
        cutoff = get(cache_path(cache, "cutoff.json"), lambda: fetch_cutoff(client), ttl=6 * 3600)
        for name, series, word in families:
            mult = get(cache_path(cache, "series", series + ".json"), lambda: fetch_series_mult(client, series), ttl=7 * 86400)
            if mult is None:
                continue
            for back in range(days, 0, -1):                      # oldest first
                day = today - timedelta(days=back)
                close = close_ts_of(day)
                cov["day_assets"] += 1
                pevs = get(cache_path(cache, "poly_event", poly_slug(word, day) + ".json"), lambda: fetch_poly_event(client, poly_slug(word, day)))
                if not pevs:
                    continue
                cov["poly_events"] += 1
                route = "hist" if close < (cutoff or 0) else "live"
                ev = kalshi_event(series, day)
                kms = get(cache_path(cache, "kmarkets", route, ev + ".json"), lambda: fetch_kalshi_markets(client, ev, route))
                if kms is None:
                    continue
                pairs, miss = match_pairs(pevs, kms, per_event)
                cov["unmatched"] += miss
                cov["matched_any"] += len(pairs)
                cov["low_volume"] += sum(1 for pr in pairs if pr["poly"].get("volume", 0) < min_vol)
                pairs = [pr for pr in pairs if pr["poly"].get("volume", 0) >= min_vol]
                cov["pairs"] += len(pairs)
                for pr in pairs:
                    cs = get(cache_path(cache, "candles", series, pr["kalshi"]["ticker"] + ".json"), lambda: fetch_candles(client, series, pr["kalshi"]))
                    hs = get(cache_path(cache, "phist", token_cache_name(pr["poly"]["token"])), lambda: fetch_poly_history(client, pr["poly"]["token"], close))
                    if cs is None or hs is None:
                        continue
                    obs += observations(name, mult, pr, cs, hs, slip_c)
    except Stop:
        pass
    stats = dict(calls=client.calls, retries=client.retries, budget=client.budget, days=days, reason=state["reason"] or "")
    incomplete = bool(state["reason"])
    return analyse(obs, boot, incomplete, cov), stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--days", type=int, default=90, help="how far back to look (default 90)")
    ap.add_argument("--per-event", type=int, default=PER_EVENT, help="central Polymarket thresholds per day and asset (default %d)" % PER_EVENT)
    ap.add_argument("--slip-c", type=float, default=SLIP_C, help="slippage allowance in cents per contract (default %g)" % SLIP_C)
    ap.add_argument("--min-poly-volume", type=float, default=MIN_POLY_VOLUME, help="Polymarket lifetime volume a threshold needs to be scored (default %g)" % MIN_POLY_VOLUME)
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--gap", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--estimate", action="store_true", help="print the request budget a full run could need, send nothing")
    a = ap.parse_args(argv)
    if a.estimate:
        per_day = 2 + 2 + 2 * a.per_event
        print(f"A full run asks about {len(FAMILIES)} assets x {a.days} days x (1 Polymarket event + 1 or 2 Kalshi ladder reads + 2 requests per matched "
              f"threshold, {a.per_event} thresholds): up to about {len(FAMILIES) * a.days * per_day} requests. Hard cap: {a.max_requests}. At {a.gap}s a "
              "request that is a few minutes to an hour; days without a Polymarket event cost one request. Nothing was sent.")
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    res, stats = run(client, FAMILIES, a.days, a.cache, max(200, a.boot), per_event=a.per_event, slip_c=a.slip_c, min_vol=a.min_poly_volume)
    print(render(res, stats, a.slip_c))
    return 0 if not res["incomplete"] else 2


if __name__ == "__main__":
    sys.exit(main())
