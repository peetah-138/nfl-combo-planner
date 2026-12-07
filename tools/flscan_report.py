#!/usr/bin/env python3
"""Favorite / longshot scan on Kalshi non-sports series (build spec A of docs/research/profit-sweep-2026-12-06-r2.md). MEASURE ONLY.

    python3 tools/flscan_report.py --estimate          # how many requests a full run would need, then stop (sends nothing)
    python3 tools/flscan_report.py                      # backfill public settled-market history, then print the report
    python3 tools/flscan_report.py --series KXFED,KXCPI --days 150 --max-requests 1500

What it does: for every settled market in a whitelist of recurring non-sports series it takes the last quote at 24h, 4h and 1h
before close (hourly bid/ask candles), and works out, per price band and side, what a taker (buy at the ask, pay Kalshi's
fee) and a resting maker (buy at bid + 1c, counted only if a later candle trades through it) would have made per contract.

HARD RULES (a test enforces the network ones):
  * Offline research. Only public, unauthenticated GETs of Kalshi market data (series metadata, settled markets, hourly
    candles), anything else refused in code. No key, login, order, balance or account call; never imports trading code
    (the fee rate is read from the engine file as TEXT); never reads ~/combowatch; never starts or touches the app.
  * NEVER run inside the app loops: it sleeps between requests and backs off, which would be a stall under odds.lock. It is a
    standalone command Pete runs by hand.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off on 429/5xx/network
    errors, a HARD request budget (--max-requests), and a stop after repeated give-ups. If anything was cut short the report
    says INCOMPLETE and no cell gets a verdict. Answers are cached on disk (outside the repo), so a rerun resumes for free.
  * Output is cents per contract, fractions and counts. No dollar amounts, balances or tickers (series names only).

The gate (the project's evidence gate, in net cents per contract): whole Eastern-time days are the resampling unit; a seeded
bootstrap gives the 5th percentile (1st when more than 10 cells were scanned, Bonferroni-style) of mean net cents. Candidate
cells are chosen from the OLDEST 70% of days only (mean above zero there, enough contracts); only those cells may get a verdict,
every other cell prints counts only. COLLECTING under 60 settled days; PROVE = low end above 0 AND >= 60 days AND >= 200
contracts AND the newest 30% of days agrees in sign; KILL = high end below 0; otherwise INCONCLUSIVE. The quarter-Kelly line is
informational only (a decision for Pete, never acted on here).
Design, caveats and how to read it: docs/changes/180-flscan-shadow.md.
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
USER_AGENT = "flscan-report/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/flscan"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = (  # exact path regexes of the only requests this tool will ever send (all GET, all public)
    rf"/trade-api/v2/series/{ID}",
    r"/trade-api/v2/markets",
    r"/trade-api/v2/historical/markets",
    r"/trade-api/v2/historical/cutoff",
    rf"/trade-api/v2/historical/markets/{ID}/candlesticks",
    rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks",
)
# Recurring non-sports series, best effort (names can change; a missing one is simply skipped). Override with --series.
WHITELIST = ("KXFED", "KXCPI", "KXPAYROLLS", "KXAAAGASD", "KXINXU", "KXNASDAQ100U", "KXBTCD", "KXETHD",
             "KXHIGHNY", "KXHIGHCHI", "KXHIGHMIA", "KXHIGHAUS", "KXHIGHLAX", "KXHIGHDEN")
EASTERN = ZoneInfo("America/New_York")
MARKS_H = (24, 4, 1)                  # hours before close at which the last quote is taken
STALE_S = 2 * 3600                    # a quote older than this at the mark is not used
BANDS = ((2, 10), (10, 35), (35, 65), (65, 90), (90, 98))   # entry price in cents; [lo, hi), the last one includes 98
MAKER_FEE_MULT = 0.25                 # a resting fill is charged a quarter of the taker fee (conservative; Kalshi's maker fee is lower or none)
MIN_DAYS = 60
MIN_CONTRACTS = 200
MIN_PICK = 100                        # contracts needed in the oldest 70% for a cell to be a candidate
OLD_FRAC = 0.70
BONF_CELLS = 10                       # more cells scanned than this: use the 1st percentile
NBOOT = 2000
MAX_REQUESTS = 2500
MAX_GIVEUPS = 3                       # consecutive failed requests (after retries) before the run stops, INCOMPLETE
REQ_PER_MARKET_EST = 1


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


KEEP = ("ticker", "event_ticker", "result", "close_time")


def fetch_markets(client, series, since_ts):
    """Settled markets of one series closing at or after since_ts: [{ticker, event_ticker, result, close_time, route}]."""
    ms = {}
    for path, extra, route in (("/historical/markets", {}, "hist"), ("/markets", {"status": "settled", "min_close_ts": int(since_ts)}, "live")):
        for m in _pages(client, path, dict(extra, series_ticker=series)):
            if m.get("ticker", "").startswith(series + "-") and m.get("result") in ("yes", "no"):
                ms[m["ticker"]] = dict({k: m.get(k) for k in KEEP}, route=route)
    return [m for m in ms.values() if (parse_ts(m["close_time"]) or 0) >= since_ts]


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


# ---------------------------------------------------------------- observations: one per (market, mark, side, mode)
def band_of(cents):
    for i, (lo, hi) in enumerate(BANDS):
        if lo <= cents < hi or (i == len(BANDS) - 1 and cents == hi):
            return f"{lo}-{hi}c"
    return None


def eastern_day(ts):
    return datetime.fromtimestamp(ts, timezone.utc).astimezone(EASTERN).date().isoformat()


def observations(series, mult, m, candles):
    """Per-contract net-cent rows for one settled market. Each: dict(series, day, mark, side, mode, band, net_c, smooth_c, win, cost,
    filled). A maker row with filled False is an unfilled resting order (kept only to count the fill rate)."""
    close = parse_ts(m["close_time"])
    if close is None or m.get("result") not in ("yes", "no") or not candles:
        return []
    day = eastern_day(close)
    yes_won = m["result"] == "yes"
    rows = []
    for mark in MARKS_H:
        t = close - mark * 3600
        last = [c for c in candles if c["t"] <= t and t - c["t"] <= STALE_S]
        if not last:
            continue
        q = last[-1]
        ya, yb = q["ac"], q["bc"]
        if ya is None or yb is None or yb > ya:        # no two-sided quote, or a crossed book
            continue
        after = [c for c in candles if t < c["t"] <= t + 3600]      # the next hourly candle (the nearest the data allows)
        for side in ("YES", "NO"):
            ask, bid = (ya, yb) if side == "YES" else (1 - yb, 1 - ya)
            won = yes_won if side == "YES" else not yes_won
            a_c = round(ask * 100)
            if 2 <= a_c <= 98:
                b = band_of(a_c)
                rows.append(dict(series=series, day=day, mark=mark, side=side, mode="taker", band=b, win=1.0 if won else 0.0,
                                 net_c=100 * ((1.0 if won else 0.0) - ask - fee_rounded(ask, mult)),
                                 smooth_c=100 * ((1.0 if won else 0.0) - ask - fee_smooth(ask, mult)),
                                 cost=ask + fee_rounded(ask, mult), filled=True))
            rest = round(bid + 0.01, 2)
            r_c = round(rest * 100)
            if 2 <= r_c <= 98 and rest < ask:            # a rest at or through the ask would be a taker order
                filled = any((c["al"] is not None and c["al"] <= rest) if side == "YES"
                             else (c["bh"] is not None and 1 - c["bh"] <= rest) for c in after)
                fee_m = fee_rounded(rest, mult * MAKER_FEE_MULT)
                rows.append(dict(series=series, day=day, mark=mark, side=side, mode="maker", band=band_of(r_c), win=1.0 if won else 0.0,
                                 net_c=100 * ((1.0 if won else 0.0) - rest - fee_m),
                                 smooth_c=100 * ((1.0 if won else 0.0) - rest - fee_smooth(rest, mult * MAKER_FEE_MULT)),
                                 cost=rest + fee_m, filled=filled))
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


def analyse(rows, boot=NBOOT, incomplete=False):
    """Scan every cell (series, mode, mark, side, band), pick candidates on the oldest 70% of days, apply the gate to those only."""
    days = sorted({r["day"] for r in rows})
    cut = days[max(0, math.ceil(OLD_FRAC * len(days)) - 1)] if days else None     # last day of the older part
    cells = defaultdict(list)
    for r in rows:
        cells[(r["series"], r["mode"], r["mark"], r["side"], r["band"])].append(r)
    res = {"days": len(days), "cells_scanned": 0, "cells": [], "counts": {}, "incomplete": incomplete}
    for k, rs in cells.items():
        live = [r for r in rs if r["filled"]]
        if live:
            res["cells_scanned"] += 1
        c = res["counts"].setdefault(k[0], {"contracts": 0, "days": set()})
        c["contracts"] += sum(1 for r in rs if r["mode"] == "taker")
        c["days"].update(r["day"] for r in rs)
    pct = 1 if res["cells_scanned"] > BONF_CELLS else 5
    for k, rs in sorted(cells.items(), key=lambda kv: kv[0]):
        live = [r for r in rs if r["filled"]]
        if not live:
            continue
        old = [r for r in live if r["day"] <= cut]
        new = [r for r in live if r["day"] > cut]
        pick = len(old) >= MIN_PICK and sum(r["net_c"] for r in old) / len(old) > 0
        if not pick:
            continue
        b = day_bootstrap(clusters_of(live, "net_c"), "|".join(map(str, k)), boot, pct)
        d = len({r["day"] for r in live})
        newest = sum(r["net_c"] for r in new) / len(new) if new else None
        v = verdict(d, len(live), b[1], b[2], newest)
        if incomplete:
            v = "INCOMPLETE"
        kq, qlb = kelly_quarter(live, boot, "kelly|" + "|".join(map(str, k)))
        res["cells"].append(dict(series=k[0], mode=k[1], mark=k[2], side=k[3], band=k[4], n=len(live), days=d, mean_c=b[0], lo=b[1], hi=b[2],
                                 smooth_c=sum(r["smooth_c"] for r in live) / len(live), fill_rate=len(live) / len(rs) if k[1] == "maker" else None,
                                 newest_c=newest, verdict=v, kelly=kq, q_lb=qlb, pct=pct))
    return res


# ---------------------------------------------------------------- report
def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def render(res, stats=None):
    L = ["Favorite/longshot scan on Kalshi non-sports series. MEASURE ONLY: nothing here places an order or touches an account.",
         "Cents per contract, net of Kalshi's fee. Resampling unit: whole Eastern-time days."]
    if stats:
        L.append(f"Requests sent: {stats['calls']} of {stats['budget']} allowed, retries: {stats['retries']}, series asked: {stats['series']}, "
                 f"series with data: {len(res['counts'])}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the download was cut short (" + (stats or {}).get("reason", "unknown") + "). The numbers below cover only "
                 "what was fetched and NO cell gets a verdict. Run again later; cached answers are reused, so it resumes.")
    for s, c in sorted(res["counts"].items()):
        L.append(f"COUNT series={s} taker_rows={c['contracts']} days={len(c['days'])}")
    L.append(f"RESULT fls_counts series={len(res['counts'])} days={res['days']} cells_scanned={res['cells_scanned']} "
             f"candidates={len(res['cells'])} complete={'no' if res['incomplete'] else 'yes'}")
    for c in res["cells"]:
        fr = "" if c["fill_rate"] is None else f" fill_rate={c['fill_rate']:.2f}"
        L.append(f"RESULT fls_cell series={c['series']} mode={c['mode']} mark={c['mark']}h side={c['side']} band={c['band']} n={c['n']} "
                 f"days={c['days']} mean_c={_c(c['mean_c'])} lo{c['pct']}={_c(c['lo'])} hi{100 - c['pct']}={_c(c['hi'])} "
                 f"smooth_c={_c(c['smooth_c'])} newest30_c={_c(c['newest_c'])}{fr} verdict={c['verdict']}")
        L.append(f"INFO kelly series={c['series']} mode={c['mode']} mark={c['mark']}h side={c['side']} band={c['band']} "
                 f"lower_bound_win_rate={_c(None if c['q_lb'] is None else c['q_lb'])} quarter_kelly_fraction={c['kelly']:.4f} (informational only)")
    vs = [c["verdict"] for c in res["cells"]]
    if res["incomplete"]:
        top = "INCOMPLETE"
    elif "PROVE" in vs:
        top = "PROVE"
    elif not vs:
        top = "COLLECTING" if res["days"] < MIN_DAYS else "NO_CANDIDATE"
    elif all(v == "KILL" for v in vs):
        top = "KILL"
    elif "INCONCLUSIVE" in vs:
        top = "INCONCLUSIVE"
    else:
        top = "COLLECTING"
    L.append(f"RESULT fls_verdict {top} (candidates {len(vs)}, scanned {res['cells_scanned']}, days {res['days']})")
    L.append("Only cells whose mean was above zero in the oldest 70% of days (and with enough contracts) can get a verdict; every other cell is "
             "left out of this list. Maker rows use hourly candles, a coarse proxy for fills: treat the fill rate and maker cents as optimistic. "
             f"Fees: Kalshi's rounded-up per-contract fee x the series multiplier; a resting fill pays {int(MAKER_FEE_MULT * 100)}% of it.")
    return "\n".join(L)


# ---------------------------------------------------------------- run
def run(client, series_list, days, cache, boot=NBOOT, now=None):
    now = time.time() if now is None else now
    since = now - days * 86400
    rows, stats, giveups, reason = [], {"series": 0}, 0, None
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
            rows += observations(s, mult, m, cs)
        if reason and (giveups >= MAX_GIVEUPS or "budget" in reason):
            break
    stats.update(calls=client.calls, retries=client.retries, budget=client.budget, reason=reason or "")
    incomplete = bool(reason) or stats["series"] < len(series_list)
    if incomplete and not reason:
        stats["reason"] = "some series could not be read"
    return analyse(rows, boot, incomplete), stats


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--series", default=",".join(WHITELIST), help="comma-separated series names")
    ap.add_argument("--days", type=int, default=180, help="how far back to look (default 180)")
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--gap", type=float, default=0.4, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--estimate", action="store_true", help="print the request budget a full run could need, send nothing")
    a = ap.parse_args(argv)
    series = [s.strip() for s in a.series.split(",") if s.strip()]
    if a.estimate:
        print(f"A full run asks about {len(series)} series x 2 list pages plus about one request per settled market "
              f"(roughly 20 to 400 a series over {a.days} days). Hard cap: {a.max_requests}. At {a.gap}s a request that is a few minutes to "
              "an hour. Nothing was sent.")
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    res, stats = run(client, series, a.days, a.cache, max(200, a.boot))
    print(render(res, stats))
    return 0 if not res["incomplete"] else 2


if __name__ == "__main__":
    sys.exit(main())
