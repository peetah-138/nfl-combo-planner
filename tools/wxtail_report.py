#!/usr/bin/env python3
"""Weather tail-band / tick-size shadow on Kalshi daily-high-temperature markets (build spec B of docs/research/profit-sweep-2026-12-06-r2.md). MEASURE ONLY.

    python3 tools/wxtail_report.py --estimate          # how many requests a full run would need, then stop (sends nothing)
    python3 tools/wxtail_report.py                      # backfill public settled-market history, then print the report
    python3 tools/wxtail_report.py --series KXHIGHNY,KXHIGHCHI --days 150 --max-requests 3000 --ladder

Pre-registered H1: the cheapest tail brackets ("far below" / "far above", YES ask 2 to 6 cents) settle YES more often than their ask
plus fee, so buying the tail YES at the ask has positive net return. Counter-hypothesis H2: the tail is correctly priced and selling it
(buying NO) returns under 1 cent net, nothing to harvest. ONLY H1 gets a verdict; every other slice (1c asks, 2c, 3 to 6c, tail low
vs high, 12h and 1h entries, the NO side, the overround) prints counts and averages only.

HARD RULES (a test enforces the network ones): same safety pattern as tools/flscan_report.py.
  * Offline research. Only public, unauthenticated GETs of Kalshi market data (series metadata, settled markets, hourly
    candles), anything else refused in code. No key, login, order, balance or account call; never imports trading code
    (the fee rate is read from the engine file as TEXT); never reads ~/combowatch; never starts or touches the app.
  * NEVER run inside the app loops: it sleeps between requests and backs off, which would be a stall under odds.lock. It is a
    standalone command Pete runs by hand.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off on 429/5xx/network
    errors, a HARD request budget (--max-requests), and a stop after repeated give-ups. If anything was cut short the report
    says INCOMPLETE, exits 2 and no verdict is printed. Answers are cached on disk (outside the repo), so a rerun resumes for free.
  * Output is cents per contract, fractions and counts. No dollar amounts, balances or tickers (series names only).

Gate (net cents per contract; whole Eastern-time days are the resampling unit because a day's cities share weather fronts): the H1
sample is YES taker buys on tail brackets with ask 2 to 6 cents (1-cent asks are reported apart and never count). It is tested at
the 24h and the 4h entry. For each: COLLECTING under 60 days; PROVE needs a candidate pick from the OLDEST 70% of days (mean above
zero, enough contracts), bootstrap 5th percentile above 0, >= 60 days, >= 200 contracts, and the NEWEST 30% positive. The overall
H1 verdict is PROVE only if BOTH entries PROVE, KILL if the bootstrap high end is below 0 at both, else INCONCLUSIVE. The quarter-Kelly line (on the
lower-bound win rate) is informational only. History has no order-book depth, so a PROVE here is a reason to start a forward shadow
that logs depth at the touch, never a reason to trade. Design, caveats: docs/changes/181-wxtail-shadow.md.
"""
import argparse
import gzip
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
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
USER_AGENT = "wxtail-report/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/wxtail"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = (  # exact path regexes of the only requests this tool will ever send (all GET, all public)
    rf"/trade-api/v2/series/{ID}",
    r"/trade-api/v2/markets",
    r"/trade-api/v2/historical/markets",
    r"/trade-api/v2/historical/cutoff",
    rf"/trade-api/v2/historical/markets/{ID}/candlesticks",
    rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks",
)
# Daily-high series of the major US cities, best effort (names can change; a missing one is simply skipped). Override with --series.
WHITELIST = ("KXHIGHNY", "KXHIGHCHI", "KXHIGHMIA", "KXHIGHAUS", "KXHIGHLAX", "KXHIGHDEN", "KXHIGHPHIL", "KXHIGHTBOS")
EASTERN = ZoneInfo("America/New_York")
MARKS_H = (24, 12, 4, 1)              # hours before close at which the last quote is taken
GATE_MARKS = (24, 4)                  # H1 must pass at both
STALE_S = 2 * 3600                    # a quote older than this at the mark is not used
TAIL_LO, TAIL_HI = 2, 6               # H1 sample: YES ask in cents, inclusive (1c asks are reported apart, never counted)
MIN_DAYS = 60
MIN_CONTRACTS = 200
MIN_PICK = 100                        # contracts needed in the oldest 70% for the pick
OLD_FRAC = 0.70
NBOOT = 2000
MAX_REQUESTS = 2500
MAX_GIVEUPS = 3                       # consecutive failed requests (after retries) before the run stops, INCOMPLETE
H2_LIMIT_C = 1.0                      # H2: buying the tail NO returns under this many cents net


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


def fee_smooth(p, mult=1.0):
    return FEE_RATE * mult * p * (1 - p)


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
        return (f"{parts.scheme}://{parts.netloc}" == "https://api.elections.kalshi.com"
                and any(re.fullmatch(p, parts.path) for p in ALLOWED))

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
def _pages(client, path, params):
    out, cur = [], None
    while True:
        q = dict(params, limit=1000)
        if cur:
            q["cursor"] = cur
        txt = client.get(f"{KALSHI}{path}?{urllib.parse.urlencode(q)}")
        d = json.loads(txt) if txt else {}
        out += d.get("markets", [])
        cur = d.get("cursor")
        if not cur:
            return out


def fetch_series_mult(client, series):
    """The series' fee multiplier (default 1.0)."""
    txt = client.get(f"{KALSHI}/series/{series}")
    s = (json.loads(txt) if txt else {}).get("series", {}) or {}
    try:
        m = float(s.get("fee_multiplier"))
        return m if m > 0 else 1.0
    except (TypeError, ValueError):
        return 1.0


KEEP = ("ticker", "event_ticker", "result", "close_time", "strike_type")


def fetch_markets(client, series, since_ts):
    """Settled markets of one series closing at or after since_ts: [{ticker, event_ticker, result, close_time, strike_type, route}]."""
    ms = {}
    for path, extra, route in (("/historical/markets", {}, "hist"), ("/markets", {"status": "settled", "min_close_ts": int(since_ts)}, "live")):
        for m in _pages(client, path, dict(extra, series_ticker=series)):
            if m.get("ticker", "").startswith(series + "-") and m.get("result") in ("yes", "no"):
                ms[m["ticker"]] = dict({k: m.get(k) for k in KEEP}, route=route)
    return [m for m in ms.values() if (parse_ts(m["close_time"]) or 0) >= since_ts]


def kind_of(m):
    """tail_low / tail_high / middle / other, from the market's strike type."""
    st = str(m.get("strike_type") or "")
    if st.startswith("less"):
        return "tail_low"
    if st.startswith("greater"):
        return "tail_high"
    if st == "between":
        return "middle"
    return "other"


def parse_ts(s):
    try:
        return int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def parse_candles(txt):
    """[{t, ab, ah, al, bb, bh, bl}] ascending by end time: ask/bid close, high, low as dollars (None if absent)."""
    out = []
    for c in (json.loads(txt) if txt else {}).get("candlesticks", []):
        def px(side, k):
            v = c.get(side) or {}
            v = v.get(k + "_dollars", v.get(k))
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        out.append({"t": c.get("end_period_ts"), "ac": px("yes_ask", "close"), "al": px("yes_ask", "low"),
                    "bc": px("yes_bid", "close"), "bh": px("yes_bid", "high")})
    return sorted((c for c in out if c["t"] is not None), key=lambda c: c["t"])


def fetch_candles(client, series, m):
    close = parse_ts(m["close_time"])
    q = urllib.parse.urlencode({"start_ts": close - (max(MARKS_H) * 3600 + STALE_S), "end_ts": close, "period_interval": 60})
    if m["route"] == "hist":
        url = f"{KALSHI}/historical/markets/{m['ticker']}/candlesticks?{q}"
    else:
        url = f"{KALSHI}/series/{series}/markets/{m['ticker']}/candlesticks?{q}"
    return parse_candles(client.get(url))


def eastern_day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(EASTERN).date().isoformat()



# ---------------------------------------------------------------- observations: one per (market, mark, side)
def bucket_of(ask_c):
    """Tick-size split of a YES ask in cents: 1c (the tick floor), 2c, 3 to 6c; None outside 1 to 6."""
    if ask_c == 1:
        return "1c"
    if ask_c == 2:
        return "2c"
    return "3-6c" if 3 <= ask_c <= TAIL_HI else None


def observations(series, mult, m, candles):
    """(rows, quotes) for one settled market. quotes: [dict(event, mark, ask_c)] for EVERY bracket kind with a clean two-sided quote
    (feeds the overround). rows (tail brackets only, YES ask 1 to 6c): dict(series, event, day, mark, side, kind, ask_c, win, net_c,
    smooth_c, cost); a YES row is a taker buy of YES at the ask, a NO row a taker buy of NO at 1 - yes_bid (same tail quote)."""
    close = parse_ts(m["close_time"])
    if close is None or m.get("result") not in ("yes", "no") or not candles:
        return [], []
    day, kind, yes_won = eastern_day(close), kind_of(m), m["result"] == "yes"
    rows, quotes = [], []
    for mark in MARKS_H:
        t = close - mark * 3600
        last = [c for c in candles if c["t"] <= t and t - c["t"] <= STALE_S]
        if not last:
            continue
        ya, yb = last[-1]["ac"], last[-1]["bc"]
        if ya is None or yb is None or yb > ya:        # no two-sided quote, or a crossed book
            continue
        ask_c = round(ya * 100)
        quotes.append(dict(event=m.get("event_ticker"), mark=mark, ask_c=ask_c))
        if kind not in ("tail_low", "tail_high") or not 1 <= ask_c <= TAIL_HI:
            continue
        for side, price, won in (("YES", ya, yes_won), ("NO", 1 - yb, not yes_won)):
            if not 0.005 < price < 1.0:
                continue
            w = 1.0 if won else 0.0
            rows.append(dict(series=series, event=m.get("event_ticker"), day=day, mark=mark, side=side, kind=kind, ask_c=ask_c, win=w,
                             net_c=100 * (w - price - fee_rounded(price, mult)), smooth_c=100 * (w - price - fee_smooth(price, mult)),
                             cost=price + fee_rounded(price, mult)))
    return rows, quotes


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


def verdict(days, n, lo, hi, newest_mean):
    if days < MIN_DAYS:
        return "COLLECTING"
    if lo > 0 and n >= MIN_CONTRACTS and newest_mean is not None and newest_mean > 0:
        return "PROVE"
    if hi < 0:
        return "KILL"
    return "INCONCLUSIVE"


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




def mean(xs):
    return sum(xs) / len(xs) if xs else None


def h1_mark(rows, boot, incomplete):
    """Gate for ONE entry time on the H1 sample (YES taker, tail brackets, ask 2 to 6c)."""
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
    elif pick and verdict(len(days), len(rows), out["lo"], out["hi"], out["newest_c"]) == "PROVE":
        out["verdict"] = "PROVE"
    elif out["hi"] is not None and out["hi"] < 0:
        out["verdict"] = "KILL"
    else:
        out["verdict"] = "INCONCLUSIVE"
    return out


def analyse(rows, boot=NBOOT, incomplete=False, overround=None):
    """H1 gate at the 24h and 4h entries (verdicts), H2 line, and count-only slices. overround: {mark: [cents per event]}."""
    res = {"incomplete": incomplete, "h1": {}, "slices": [], "h2": {}, "overround": {}, "days": len({r["day"] for r in rows}), "rows": len(rows)}
    for mark in GATE_MARKS:
        res["h1"][mark] = h1_mark([r for r in rows if r["mark"] == mark and r["side"] == "YES" and TAIL_LO <= r["ask_c"] <= TAIL_HI], boot, incomplete)
    for mark in MARKS_H:
        for kind in ("tail_low", "tail_high"):
            for bk in ("1c", "2c", "3-6c"):
                rs = [r for r in rows if r["mark"] == mark and r["side"] == "YES" and r["kind"] == kind and bucket_of(r["ask_c"]) == bk]
                if rs:
                    res["slices"].append(dict(mark=mark, kind=kind, bucket=bk, n=len(rs), days=len({r["day"] for r in rs}),
                                              win=mean([r["win"] for r in rs]), cost_c=100 * mean([r["cost"] for r in rs]), mean_c=mean([r["net_c"] for r in rs])))
        no = [r for r in rows if r["mark"] == mark and r["side"] == "NO" and TAIL_LO <= r["ask_c"] <= TAIL_HI]
        if no:
            b = day_bootstrap(clusters_of(no, "net_c"), "h2", boot, 5)
            res["h2"][mark] = dict(n=len(no), days=len({r["day"] for r in no}), mean_c=b[0], hi=b[2])
        ov = (overround or {}).get(mark)
        if ov:
            res["overround"][mark] = dict(events=len(ov), mean_c=mean(ov))
    return res


def overall(res):
    vs = [res["h1"][m]["verdict"] for m in GATE_MARKS]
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


def render(res, stats=None):
    L = ["Weather tail-band / tick-size scan on Kalshi daily-high markets. MEASURE ONLY: nothing here places an order or touches an account.",
         "Cents per contract, net of Kalshi's fee. Resampling unit: whole Eastern-time days (a day's cities are one cluster).",
         f"H1 (pre-registered): buying the tail YES at an ask of {TAIL_LO} to {TAIL_HI}c has positive net return. H2: the tail is fair and buying NO "
         f"returns under {H2_LIMIT_C:g}c. Only H1 gets a verdict."]
    if stats:
        L.append(f"Requests sent: {stats['calls']} of {stats['budget']} allowed, retries: {stats['retries']}, series asked: {stats['series']}, "
                 f"markets read: {stats.get('markets', 0)}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the download was cut short (" + (stats or {}).get("reason", "unknown") + "). The numbers below cover only "
                 "what was fetched and NO verdict is given. Run again later; cached answers are reused, so it resumes.")
    L.append(f"RESULT wx_counts rows={res['rows']} days={res['days']} complete={'no' if res['incomplete'] else 'yes'}")
    for m in GATE_MARKS:
        h = res["h1"][m]
        L.append(f"RESULT wx_h1 mark={m}h n={h['n']} days={h['days']} win_rate={_c(h['win'])} cost_c={_c(h['cost_c'])} mean_c={_c(h['mean_c'])} "
                 f"lo5={_c(h['lo'])} hi95={_c(h['hi'])} newest30_c={_c(h['newest_c'])} picked_on_oldest70={'yes' if h['pick'] else 'no'} verdict={h['verdict']}")
        L.append(f"INFO kelly mark={m}h lower_bound_win_rate={_c(h['q_lb'])} quarter_kelly_fraction={h['kelly']:.4f} (informational only)")
    for m in MARKS_H:
        if m in res["h2"]:
            h = res["h2"][m]
            L.append(f"INFO wx_h2 mark={m}h n={h['n']} days={h['days']} buy_no_mean_c={_c(h['mean_c'])} hi95={_c(h['hi'])} "
                     f"under_{H2_LIMIT_C:g}c={'yes' if h['hi'] < H2_LIMIT_C else 'no'} (count-only, no verdict)")
    for s in res["slices"]:
        L.append(f"COUNT wx_slice mark={s['mark']}h kind={s['kind']} ask={s['bucket']} n={s['n']} days={s['days']} win_rate={_c(s['win'])} "
                 f"cost_c={_c(s['cost_c'])} mean_c={_c(s['mean_c'])}" + (" (1c asks are often not fillable; never counted toward PROVE)" if s["bucket"] == "1c" else ""))
    for m in MARKS_H:
        if m in res["overround"]:
            o = res["overround"][m]
            L.append(f"COUNT wx_overround mark={m}h events={o['events']} mean_overround_c={_c(o['mean_c'])} (sum of YES asks minus 100c, complete ladders only)")
    L.append(f"RESULT wx_verdict {overall(res)} (H1; days {res['days']}; PROVE needs both the 24h and the 4h entry)")
    L.append("PROVE needs: picked from the oldest 70% of days (mean above zero), 5th percentile above 0, at least "
             f"{MIN_DAYS} days, {MIN_CONTRACTS} contracts, newest 30% positive. Hourly candles carry no book depth: a PROVE only justifies a forward "
             f"shadow that logs depth at the touch. Fees: Kalshi's rounded-up per-contract fee x the series multiplier.")
    return "\n".join(L)


# ---------------------------------------------------------------- run
def run(client, series_list, days, cache, boot=NBOOT, now=None, ladder=False):
    """ladder=True also reads the middle brackets so the overround can be computed (many more requests)."""
    now = time.time() if now is None else now
    since = now - days * 86400
    rows, quotes, size, stats, giveups, reason = [], [], defaultdict(int), {"series": 0, "markets": 0}, 0, None
    for s in series_list:
        try:
            mult = cached(cache_path(cache, "series", s + ".json"), lambda: fetch_series_mult(client, s), ttl=7 * 86400)
            ms = cached(cache_path(cache, "markets", f"{s}-{int(days)}.json"), lambda: fetch_markets(client, s, since), ttl=6 * 3600)
        except BudgetExceeded:
            reason = "request budget used up"
            break
        except (RuntimeError, ValueError) as e:
            giveups += 1
            reason = f"Kalshi would not answer ({str(e)[:40]})"
            if giveups >= MAX_GIVEUPS:
                break
            continue
        stats["series"] += 1
        for m in ms:
            size[m["event_ticker"]] += 1
        for m in ms:
            if not ladder and kind_of(m) not in ("tail_low", "tail_high"):
                continue
            try:
                cs = cached(cache_path(cache, "candles", s, m["ticker"] + ".json"), lambda: fetch_candles(client, s, m))
                giveups = 0
            except BudgetExceeded:
                reason = "request budget used up"
                break
            except (RuntimeError, ValueError) as e:
                giveups += 1
                reason = f"Kalshi would not answer ({str(e)[:40]})"
                if giveups >= MAX_GIVEUPS:
                    break
                continue
            stats["markets"] += 1
            r, q = observations(s, mult, m, cs)
            rows += r
            quotes += q
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
    overround = None
    if ladder:
        by = defaultdict(list)
        for q in quotes:
            by[(q["event"], q["mark"])].append(q["ask_c"])
        overround = defaultdict(list)
        for (ev, mark), asks in by.items():
            if len(asks) == size[ev]:
                overround[mark].append(sum(asks) - 100)
    stats.update(calls=client.calls, retries=client.retries, budget=client.budget, reason=reason or "")
    incomplete = bool(reason) or stats["series"] < len(series_list)
    if incomplete and not reason:
        stats["reason"] = "some series could not be read"
    return analyse(rows, boot, incomplete, overround), stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--series", default=",".join(WHITELIST), help="comma-separated daily-high series names")
    ap.add_argument("--days", type=int, default=120, help="how far back to look (default 120)")
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--gap", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--ladder", action="store_true", help="also read the middle brackets to compute the overround (about 3x the requests)")
    ap.add_argument("--estimate", action="store_true", help="print the request budget a full run could need, send nothing")
    a = ap.parse_args(argv)
    series = [s.strip() for s in a.series.split(",") if s.strip()]
    if a.estimate:
        per = 8 if a.ladder else 2
        print(f"A full run asks about {len(series)} series x 3 list requests plus one request per settled bracket read "
              f"({'every bracket, roughly 8' if a.ladder else 'the two tail brackets only, 2'} a day a city): about "
              f"{len(series) * (3 + per * a.days)} requests over {a.days} days. Hard cap: {a.max_requests}. At {a.gap}s a request that is a few "
              "minutes to an hour. Nothing was sent.")
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    res, stats = run(client, series, a.days, a.cache, max(200, a.boot), ladder=a.ladder)
    print(render(res, stats))
    return 0 if not res["incomplete"] else 2


if __name__ == "__main__":
    sys.exit(main())
