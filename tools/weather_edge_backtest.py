#!/usr/bin/env python3
"""Walk-forward test: do free weather forecasts beat Kalshi's daily high-temperature prices after fees? Offline research.

    python3 tools/weather_edge_backtest.py fetch --estimate     # how many requests, then stop
    python3 tools/weather_edge_backtest.py fetch                # download + cache public data (resumable)
    python3 tools/weather_edge_backtest.py report               # the walk-forward test, offline, from the cache

HARD RULES (a test enforces the network ones):
  * Only public, unauthenticated GETs: Kalshi market data (series metadata, settled markets, hourly bid/ask candles) and
    the Iowa Environmental Mesonet (archived NWS NBS forecasts, NWS climate reports). No key, login, order or account data.
    Anything off the allowlist is refused in code. One identity string, no personal details.
  * Polite: a gap between requests (--gap, default 0.3 s), Retry-After honoured, exponential back-off on 429/5xx, every
    answer cached on disk, so a rerun costs nothing and an interrupted fetch resumes.
  * The cache lives OUTSIDE the repo (default ~/dev/research/weather-edge/, --cache to move it): the repo has no data/
    folder and is public. Nothing from it is committed.
  * Touches no trading code, never reads ~/combowatch or any history file, never starts the watcher.
  * The output holds cents per $1 of stake, fractions and counts. No dollar amounts, balances or tickers.

Design, pre-registered rules and caveats: docs/changes/weather-edge-backtest.md.
"""
import argparse
import csv
import gzip
import io
import json
import math
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
IEM = "https://mesonet.agron.iastate.edu"
USER_AGENT = "weather-edge-backtest/1.0 (offline research; public endpoints only)"
DEFAULT_CACHE = "~/dev/research/weather-edge"
ID = r"[A-Za-z0-9._-]+"
ALLOWED = (  # (host prefix, exact path regex): the only requests this tool will ever send
    (KALSHI, rf"/trade-api/v2/series/{ID}"),
    (KALSHI, r"/trade-api/v2/markets"),
    (KALSHI, r"/trade-api/v2/historical/markets"),
    (KALSHI, r"/trade-api/v2/historical/cutoff"),
    (KALSHI, rf"/trade-api/v2/historical/markets/{ID}/candlesticks"),
    (KALSHI, rf"/trade-api/v2/series/{ID}/markets/{ID}/candlesticks"),
    (IEM, r"/cgi-bin/request/mos\.py"),
    (IEM, r"/json/cli\.py"),
)

# ---------------------------------------------------------------- pre-registered parameters (docs/changes)
# city: (Kalshi series, NBS/CLI station). Settlement station is the NWS climate site named in each market's rules
# (CLINYC = Central Park, CLIMDW = Chicago Midway, CLIMIA = Miami Intl, CLIAUS = Austin Bergstrom), published through
# The Weather Company (series metadata settlement_sources). The forecast station is the same airport/park.
CITIES = {
    "NYC": ("KXHIGHNY", "KNYC"),
    "CHI": ("KXHIGHCHI", "KMDW"),
    "MIA": ("KXHIGHMIA", "KMIA"),
    "AUS": ("KXHIGHAUS", "KAUS"),
}
CLI_CODE = {"NYC": "CLINYC", "CHI": "CLIMDW", "MIA": "CLIMIA", "AUS": "CLIAUS"}
START_DEFAULT = "2025-09-01"
DECISION_HOUR_UTC = 18                 # decide at 18:00 UTC the day BEFORE the event day (1 pm Eastern)
RUN_HOURS = (12, 13)                   # NBS run used: the 12 UTC run of that day (issued well before 18 UTC)
LOOKBACK_H = 6                         # candle window before the decision
MAX_QUOTE_AGE_S = 2 * 3600             # a quote older than this at the decision is not used
WINDOW_DAYS, MIN_ERR, SIGMA_FLOOR = 60, 20, 1.5
LAG_DAYS = 2                           # errors used for day d come only from days <= d - 2 (d-1 is not published yet)
TRAIN_FRAC = 0.70
X_GRID = (3, 5, 8)                     # cents of edge over the price
MIN_TRAIN_TRADES = 30
ORDER_N = 10                           # contracts per order for the fee rounding (a typical small order)
CLIP = 0.01
NBOOT, SEED = 10000, 1
MIN_REGIME_ROWS, MIN_REGIME_TRADES = 100, 30
PROVE_CENTS = 1.0
MDE_Z = 2.49                           # 1.645 (5% one-sided) + 0.84 (80% power)
FEE_NOTE = None


def engine_fee_rate():
    """Kalshi's fee rate from the engine's own FEE_RATE line (read as text: importing the engine would run it)."""
    for src in (HERE.parent / "nfl_combo_planner.py", HERE / "nfl_combo_planner.py"):
        try:
            hit = re.search(r"^FEE_RATE\s*=\s*([0-9.]+)", src.read_text(errors="ignore"), re.M)
        except OSError:
            continue
        if hit:
            return float(hit.group(1))
    return None


FEE_RATE = engine_fee_rate()
if FEE_RATE is None:
    FEE_RATE, FEE_NOTE = 0.07, "engine file not found: used Kalshi's standard 0.07 fee rate"


def fee_total(n, p):
    """Taker fee for an order of n contracts at price p (dollars): the engine's rule, rounded UP to the cent, in dollars."""
    return math.ceil(round(FEE_RATE * n * p * (1 - p) * 100, 6)) / 100


# ---------------------------------------------------------------- polite public client
class Client:
    """GET-only client. opener(request, timeout) -> response with .read(), .headers; injectable for tests."""

    def __init__(self, gap=0.3, opener=None, sleep=time.sleep, clock=time.time, tries=6):
        self.gap, self.sleep, self.clock, self.tries = gap, sleep, clock, tries
        self.opener = opener or (lambda req, timeout: urllib.request.urlopen(req, timeout=timeout))
        self.last = 0.0
        self.calls = 0
        self.retries = 0

    @staticmethod
    def allowed(url):
        parts = urllib.parse.urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}{parts.path}"
        return any(base.startswith(host) and re.fullmatch(pat, parts.path) for host, pat in ALLOWED)

    def get(self, url):
        """Body text, or None on 404. Raises RuntimeError after the retries are used up."""
        if not self.allowed(url):
            raise ValueError("request refused (not on the public allowlist)")
        for attempt in range(self.tries):
            wait = self.gap - (self.clock() - self.last)
            if wait > 0:
                self.sleep(wait)
            self.last = self.clock()
            self.calls += 1
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
            try:
                resp = self.opener(req, 60)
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
                self.sleep(min(120.0, max(ra, 2.0 * 2 ** attempt)))
            except (urllib.error.URLError, OSError, TimeoutError):
                self.retries += 1
                self.sleep(min(60.0, 2.0 * 2 ** attempt))
        raise RuntimeError("gave up after retries")


# ---------------------------------------------------------------- cache helpers
def cache_file(cache, *parts):
    safe = [re.sub(r"[^A-Za-z0-9._-]", "_", p) for p in parts]
    p = Path(cache).expanduser().joinpath(*safe)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def cached_json(path, producer, ttl=None, now=None):
    """Return the cached JSON at path (younger than ttl seconds when given), else produce, save and return it."""
    now = time.time() if now is None else now
    if path.exists() and (ttl is None or now - path.stat().st_mtime < ttl):
        try:
            return json.loads(path.read_text())
        except ValueError:
            pass
    val = producer()
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(val))
    tmp.replace(path)
    return val


# ---------------------------------------------------------------- fetch stages
def kalshi_pages(client, path, params):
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


KEEP = ("ticker", "event_ticker", "strike_type", "floor_strike", "cap_strike", "result", "expiration_value", "close_time")


def fetch_markets(client, series):
    ms = {}
    for path, extra in (("/historical/markets", {}), ("/markets", {"status": "settled"})):
        for m in kalshi_pages(client, path, dict(extra, series_ticker=series)):
            if m.get("ticker", "").startswith(series + "-"):
                ms[m["ticker"]] = {k: m.get(k) for k in KEEP}
    return list(ms.values())


def event_day(event_ticker):
    """KXHIGHNY-26DEC02 -> 2026-12-02, or None."""
    try:
        return datetime.strptime(event_ticker.rsplit("-", 1)[-1], "%y%b%d").date()
    except ValueError:
        return None


def decision_ts(day):
    d = datetime(day.year, day.month, day.day, DECISION_HOUR_UTC, tzinfo=timezone.utc) - timedelta(days=1)
    return int(d.timestamp())


def parse_candles(txt):
    """[[end_ts, yes_ask_close, yes_bid_close], ...] from either the cents-string or the *_dollars shape; None = absent."""
    out = []
    for c in (json.loads(txt) if txt else {}).get("candlesticks", []):
        def px(side):
            v = c.get(side) or {}
            v = v.get("close_dollars", v.get("close"))
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        out.append([c.get("end_period_ts"), px("yes_ask"), px("yes_bid")])
    return out


def fetch_candles(client, series, ticker, day, hist_first):
    t = decision_ts(day)
    q = urllib.parse.urlencode({"start_ts": t - LOOKBACK_H * 3600, "end_ts": t, "period_interval": 60})
    urls = [f"{KALSHI}/historical/markets/{ticker}/candlesticks?{q}", f"{KALSHI}/series/{series}/markets/{ticker}/candlesticks?{q}"]
    if not hist_first:
        urls.reverse()
    for u in urls:
        c = parse_candles(client.get(u))
        if c:
            return c
    return []


def fetch_nbs_month(client, station, y, m):
    """Filtered NBS rows [[runtime, ftime, txn]] for the 12 UTC run and the 00 UTC valid time (the day's max)."""
    a = date(y, m, 1)
    b = date(y + (m == 12), m % 12 + 1, 1)
    url = f"{IEM}/cgi-bin/request/mos.py?station={station}&model=NBS&sts={a}T00:00Z&ets={b}T00:00Z&format=csv"
    txt = client.get(url) or ""
    rows = []
    for r in csv.DictReader(io.StringIO(txt)):
        if r.get("txn") and r["ftime"][11:13] == "00" and int(r["runtime"][11:13]) in RUN_HOURS:
            rows.append([r["runtime"], r["ftime"], float(r["txn"])])
    return rows


def fetch_cli(client, station, year):
    txt = client.get(f"{IEM}/json/cli.py?station={station}&year={year}")
    out = {}
    for r in (json.loads(txt) if txt else {}).get("results", []):
        try:
            out[r["valid"][:10]] = float(r["high"])
        except (TypeError, ValueError, KeyError):
            pass
    return out


def months(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield y, m
        y, m = y + (m == 12), m % 12 + 1


def fetch_all(client, cache, start, end, estimate=False, log=print):
    """Resumable. With estimate=True: list/metadata requests only, then print the candle request count and stop."""
    cache = Path(cache).expanduser()
    cutoff = cached_json(cache_file(cache, "cutoff.json"), lambda: json.loads(client.get(f"{KALSHI}/historical/cutoff")), ttl=6 * 3600)
    cut = (cutoff.get("market_settled_ts") or "")[:10]
    todo = []
    for city, (series, station) in CITIES.items():
        cached_json(cache_file(cache, "meta", series + ".json"), lambda s=series: json.loads(client.get(f"{KALSHI}/series/{s}")), ttl=24 * 3600)
        ms = cached_json(cache_file(cache, "markets", series + ".json"), lambda s=series: fetch_markets(client, s), ttl=12 * 3600)
        for m in ms:
            d = event_day(m["event_ticker"])
            if d and start <= d <= end and m.get("result") in ("yes", "no") and not cache_file(cache, "candles", m["ticker"] + ".json").exists():
                todo.append((city, series, m, d))
    log(f"candle requests still to make: {len(todo)} (about {len(todo) * (client.gap + 0.3) / 60:.0f} minutes at the current gap)")
    if estimate:
        return {"todo": len(todo)}
    if not estimate:
        for city, (series, station) in CITIES.items():
            for y, mo in months(start - timedelta(days=WINDOW_DAYS + 5), end):
                cached_json(cache_file(cache, "nbs", f"{station}-{y}-{mo:02d}.json"), lambda s=station, y=y, mo=mo: fetch_nbs_month(client, s, y, mo),
                            ttl=None if (y, mo) < (end.year, end.month) else 12 * 3600)
            for y in sorted({start.year, end.year}):
                cached_json(cache_file(cache, "cli", f"{station}-{y}.json"), lambda s=station, y=y: fetch_cli(client, s, y), ttl=24 * 3600)
        bad = 0
        for i, (city, series, m, d) in enumerate(sorted(todo, key=lambda x: x[3], reverse=True), 1):
            try:
                cached_json(cache_file(cache, "candles", m["ticker"] + ".json"),
                            lambda: fetch_candles(client, series, m["ticker"], d, hist_first=(m["close_time"] or "")[:10] < cut))
                bad = 0
            except RuntimeError as e:
                bad += 1
                log(f"skipped one market ({e}); it will be retried on the next run")
                if bad >= 8:
                    log("too many failures in a row: stopping (rerun later; the cache keeps what is done)")
                    break
            if i % 250 == 0:
                log(f"  candles {i}/{len(todo)} (retries so far {client.retries})")
    return {"todo": len(todo)}


# ---------------------------------------------------------------- the model
def ncdf(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def bracket_prob(m, mu, sd):
    """P(the integer high lands in this bracket) for a normal(mu, sd) high, with a continuity correction.
    greater = floor+1 and up; less = cap-1 and down; between = floor..cap inclusive (Kalshi's strike convention)."""
    F = lambda k: ncdf((k + 0.5 - mu) / sd)
    st = m["strike_type"]
    if st == "greater":
        return 1 - F(m["floor_strike"])
    if st == "less":
        return F(m["cap_strike"] - 1)
    return F(m["cap_strike"]) - F(m["floor_strike"] - 1)


def fit_params(fc, obs, day):
    """(bias, sd) of observed-minus-forecast from the most recent WINDOW_DAYS days up to day - LAG_DAYS. None when fewer
    than MIN_ERR pairs. fc / obs map date -> value for ONE city. Nothing dated after day - LAG_DAYS is read."""
    last = day - timedelta(days=LAG_DAYS)
    errs = []
    for dd in sorted((k for k in fc if k <= last and k in obs), reverse=True)[:WINDOW_DAYS]:
        errs.append(obs[dd] - fc[dd])
    if len(errs) < MIN_ERR:
        return None
    mean = sum(errs) / len(errs)
    sd = math.sqrt(sum((e - mean) ** 2 for e in errs) / (len(errs) - 1))
    return mean, max(sd, SIGMA_FLOOR)


def quote_at(candles, t):
    """(ask, bid) from the last candle ending at or before t and not older than MAX_QUOTE_AGE_S. An ask of 1.00 or a bid of
    0.00 means that side has no quote and comes back as None."""
    best = None
    for end, ask, bid in candles:
        if end is not None and end <= t and (best is None or end > best[0]):
            best = (end, ask, bid)
    if not best or t - best[0] > MAX_QUOTE_AGE_S:
        return None
    _, ask, bid = best
    ask = ask if ask is not None and ask < 0.995 else None
    bid = bid if bid is not None and bid > 0.005 else None
    return ask, bid


def season(day):
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(day.month, "fall")


def build_rows(events, forecasts):
    """One row per bracket market with a model probability and a market quote.
    events[city][day] = {"obs": float, "markets": [{strike_type, floor_strike, cap_strike, result, candles}]}
    forecasts[city][day] = the 12 UTC NBS high forecast for that day."""
    rows = []
    for city, days in events.items():
        fc = forecasts.get(city, {})
        obs = {d: e["obs"] for d, e in days.items() if e.get("obs") is not None}
        for day in sorted(days):
            if day not in fc:
                continue
            par = fit_params(fc, obs, day)
            if not par:
                continue
            mu, sd = fc[day] + par[0], par[1]
            for m in days[day]["markets"]:
                if m.get("result") not in ("yes", "no"):
                    continue
                q = quote_at(m["candles"], decision_ts(day))
                rows.append({"city": city, "day": day, "season": season(day), "p": bracket_prob(m, mu, sd),
                             "ask": q[0] if q else None, "bid": q[1] if q else None, "y": 1 if m["result"] == "yes" else 0})
    return rows


# ---------------------------------------------------------------- trades and scores
def clip(p):
    return min(1 - CLIP, max(CLIP, p))


def scored(rows):
    """Rows with both sides quoted: the market's probability is the mid. Same rows for model and market."""
    out = []
    for r in rows:
        if r["ask"] is not None and r["bid"] is not None and r["ask"] >= r["bid"]:
            out.append(dict(r, mid=(r["ask"] + r["bid"]) / 2))
    return out


def log_loss(rows, key):
    return sum(-math.log(clip(r[key]) if r["y"] else 1 - clip(r[key])) for r in rows) / len(rows) if rows else float("nan")


def brier(rows, key):
    return sum((clip(r[key]) - r["y"]) ** 2 for r in rows) / len(rows) if rows else float("nan")


def calibration(rows, key, nb=10):
    """[(bucket, n, mean prediction, observed frequency)] in equal-width probability buckets."""
    b = defaultdict(list)
    for r in rows:
        b[min(nb - 1, int(clip(r[key]) * nb))].append(r)
    return [(i, len(v), sum(clip(r[key]) for r in v) / len(v), sum(r["y"] for r in v) / len(v)) for i, v in sorted(b.items())]


def trade(r, x_cents, maker=False, n=ORDER_N):
    """The one trade the rule makes on a row, or None. Taker buys at the ask (YES) or at 1 - bid (NO) and pays the fee.
    Maker (optimistic: always filled) rests at the bid (YES) or at 1 - ask (NO), fee 0 per the series metadata.
    Returns (net, cost) in dollars for n contracts; used only as a ratio."""
    if r["ask"] is None or r["bid"] is None:
        return None
    edge = x_cents / 100.0
    if maker:
        opts = (("yes", r["bid"], r["p"] - r["bid"]), ("no", 1 - r["ask"], (1 - r["p"]) - (1 - r["ask"])))
    else:
        opts = (("yes", r["ask"], r["p"] - r["ask"]), ("no", 1 - r["bid"], (1 - r["p"]) - (1 - r["bid"])))
    best = max(opts, key=lambda o: o[2])
    side, price, gap = best
    if gap < edge - 1e-9 or not 0.01 <= price <= 0.99:
        return None
    fee = 0.0 if maker else fee_total(n, price)
    win = r["y"] == (1 if side == "yes" else 0)
    cost = n * price + fee
    return (n if win else 0) - cost, cost


def by_date(rows, x_cents, maker=False):
    d = defaultdict(lambda: [0.0, 0.0, 0])
    for r in rows:
        t = trade(r, x_cents, maker)
        if t:
            d[r["day"]][0] += t[0]
            d[r["day"]][1] += t[1]
            d[r["day"]][2] += 1
    return d


def ratio_cents(bd):
    cost = sum(v[1] for v in bd.values())
    return 100.0 * sum(v[0] for v in bd.values()) / cost if cost else float("nan")


def bootstrap(bd, nboot=NBOOT, seed=SEED):
    """Resample whole dates (cities on one day move together). Returns (lo5, hi95, se) of net cents per $1 staked."""
    days = sorted(bd)
    if not days:
        return float("nan"), float("nan"), float("nan")
    rnd = random.Random(seed)
    res = []
    for _ in range(nboot):
        net = cost = 0.0
        for _ in days:
            v = bd[days[rnd.randrange(len(days))]]
            net += v[0]
            cost += v[1]
        res.append(100.0 * net / cost if cost else 0.0)
    res.sort()
    mean = sum(res) / len(res)
    se = math.sqrt(sum((v - mean) ** 2 for v in res) / (len(res) - 1))
    return res[int(0.05 * nboot)], res[min(nboot - 1, int(0.95 * nboot))], se


def split_days(days, frac=TRAIN_FRAC):
    ds = sorted(set(days))
    k = int(len(ds) * frac)
    return ds[:k], ds[k:]


def choose_x(train_rows, grid=X_GRID, min_trades=MIN_TRAIN_TRADES):
    """X (cents) with the best taker net per $1 on the TRAIN days, among those with enough trades; None when none."""
    best = None
    for x in grid:
        bd = by_date(train_rows, x)
        n = sum(v[2] for v in bd.values())
        if n >= min_trades:
            val = ratio_cents(bd)
            if best is None or val > best[1]:
                best = (x, val, n)
    return best


def evaluate(rows, nboot=NBOOT, seed=SEED):
    """The whole walk-forward verdict on already-built rows. Pure: no network, no files."""
    sc = scored(rows)
    days = sorted({r["day"] for r in sc})
    train_days, test_days = split_days(days)
    cut = test_days[0] if test_days else None
    train = [r for r in sc if cut and r["day"] < cut]
    test = [r for r in sc if cut and r["day"] >= cut]
    res = {"rows": len(sc), "city_days": len({(r["city"], r["day"]) for r in sc}), "train_days": len(train_days), "test_days": len(test_days),
           "test_city_days": len({(r["city"], r["day"]) for r in test}), "test_rows": len(test), "cut": cut}
    res["score_all"] = {k: (log_loss(sc, k), brier(sc, k)) for k in ("p", "mid")}
    res["score_test"] = {k: (log_loss(test, k), brier(test, k)) for k in ("p", "mid")}
    res["calib"] = {k: calibration(sc, k) for k in ("p", "mid")}
    res["train_grid"] = {x: (ratio_cents(by_date(train, x)), sum(v[2] for v in by_date(train, x).values())) for x in X_GRID}
    ch = choose_x(train)
    res["chosen"] = ch
    res["regime_family"] = None
    res["regimes"] = {}
    res["overall"] = None
    if ch:
        x = ch[0]
        bd = by_date(test, x)
        lo, hi, se = bootstrap(bd, nboot, seed)
        res["overall"] = {"x": x, "trades": sum(v[2] for v in bd.values()), "net": ratio_cents(bd), "lo": lo, "hi": hi, "se": se, "mde": MDE_Z * se}
        mk = by_date(test, x, maker=True)
        mlo, mhi, _ = bootstrap(mk, nboot, seed)
        res["maker"] = {"trades": sum(v[2] for v in mk.values()), "net": ratio_cents(mk), "lo": mlo, "hi": mhi}
    seas = {s: [r for r in test if r["season"] == s] for s in ("winter", "spring", "summer", "fall")}
    seas = {s: v for s, v in seas.items() if len(v) >= MIN_REGIME_ROWS}
    fam, groups = "season", seas
    if len(seas) < 2:
        cit = {c: [r for r in test if r["city"] == c] for c in CITIES}
        fam, groups = "city", {c: v for c, v in cit.items() if len(v) >= MIN_REGIME_ROWS}
    res["regime_family"] = fam
    for name, rs in groups.items():
        g = {"rows": len(rs), "city_days": len({(r["city"], r["day"]) for r in rs}), "ll_model": log_loss(rs, "p"), "ll_market": log_loss(rs, "mid")}
        if ch:
            bd = by_date(rs, ch[0])
            g["trades"] = sum(v[2] for v in bd.values())
            g["net"] = ratio_cents(bd)
            g["lo"], g["hi"], _ = bootstrap(bd, nboot, seed) if g["trades"] else (float("nan"),) * 3
        res["regimes"][name] = g
    res["verdict"], res["why"] = verdict(res)
    return res


def verdict(res):
    """PROVE: out-of-sample 90% lower end above PROVE_CENTS in >= 2 regimes (each with enough trades) AND pooled lower end
    above 0. KILL: the market's log loss is at or below the model's in every regime with enough rows. Else INCONCLUSIVE."""
    reg = res["regimes"]
    if not reg:
        return "INCONCLUSIVE", "too few out-of-sample rows to form two regimes"
    if all(g["ll_market"] <= g["ll_model"] for g in reg.values()):
        return "KILL", f"the market's log loss is at or below the model's in all {len(reg)} {res['regime_family']} regimes"
    ov = res["overall"]
    good = [n for n, g in reg.items() if g.get("trades", 0) >= MIN_REGIME_TRADES and g["lo"] > PROVE_CENTS]
    if ov and len(good) >= 2 and ov["lo"] > 0:
        return "PROVE", f"lower end above {PROVE_CENTS:g}c per $1 in {len(good)} {res['regime_family']} regimes"
    if not ov:
        return "INCONCLUSIVE", "no edge threshold had enough training trades"
    return "INCONCLUSIVE", "the model beats the market in some regime but the lower end clears the bar in fewer than two"


# ---------------------------------------------------------------- loading the cache (offline) and the report
def load_events(cache, start, end):
    cache = Path(cache).expanduser()
    events = {}
    for city, (series, station) in CITIES.items():
        mp = cache / "markets" / (series + ".json")
        if not mp.exists():
            continue
        ev = defaultdict(lambda: {"obs": None, "markets": []})
        for m in json.loads(mp.read_text()):
            d = event_day(m["event_ticker"])
            cp = cache_file(cache, "candles", m["ticker"] + ".json")
            if not d or not start <= d <= end or not cp.exists() or m.get("result") not in ("yes", "no"):
                continue
            try:
                ev_obs = float(m["expiration_value"])
            except (TypeError, ValueError):
                ev_obs = None
            e = ev[d]
            e["obs"] = ev_obs if ev_obs is not None else e["obs"]
            e["markets"].append(dict(m, candles=json.loads(cp.read_text())))
        events[city] = dict(ev)
    return events


def load_forecasts(cache):
    """forecasts[city][day] from the cached NBS rows: the 12 UTC run on the day before, valid 00 UTC the day after."""
    out = {}
    for city, (series, station) in CITIES.items():
        best = {}
        for p in sorted((Path(cache).expanduser() / "nbs").glob(f"{station}-*.json")):
            for rt, ft, x in json.loads(p.read_text()):
                r = datetime.strptime(rt, "%Y-%m-%d %H:%M:%S")
                tgt = datetime.strptime(ft, "%Y-%m-%d %H:%M:%S").date() - timedelta(days=1)
                if r.date() == tgt - timedelta(days=1) and (tgt not in best or r > best[tgt][0]):
                    best[tgt] = (r, x)
        out[city] = {d: v[1] for d, v in best.items()}
    return out


def station_check(cache, events):
    """Kalshi's own settlement value vs the NWS climate report (IEM CLI) at the mapped station, per city."""
    out = {}
    for city, (series, station) in CITIES.items():
        cli = {}
        for p in (Path(cache).expanduser() / "cli").glob(f"{station}-*.json"):
            cli.update(json.loads(p.read_text()))
        pairs = [(e["obs"], cli[d.isoformat()]) for d, e in events.get(city, {}).items() if e.get("obs") is not None and d.isoformat() in cli]
        if pairs:
            out[city] = (len(pairs), sum(a == b for a, b in pairs) / len(pairs), sum(a - b for a, b in pairs) / len(pairs))
    return out


def fmt(v, nd=2):
    return "n/a" if v is None or v != v else f"{v:.{nd}f}"


def report(cache, start, end, out_path=None, nboot=NBOOT, log=print):
    cache = Path(cache).expanduser()
    events = load_events(cache, start, end)
    fc = load_forecasts(cache)
    n_ev = sum(len(v) for v in events.values())
    if not n_ev:
        log("nothing cached yet: run the fetch step first")
        return None
    rows = build_rows(events, fc)
    res = evaluate(rows, nboot)
    log("=== Weather edge backtest (Kalshi daily high temperature) ===")
    log(f"window {start} to {end}; decision 18:00 UTC the day before; 12 UTC NBS run; fee rate {FEE_RATE:g} (engine) on {ORDER_N}-contract orders" + (f"; {FEE_NOTE}" if FEE_NOTE else ""))
    for city, (series, station) in CITIES.items():
        mp = cache / "meta" / (series + ".json")
        if mp.exists():
            s = json.loads(mp.read_text()).get("series", {})
            src = ", ".join(x.get("name", "?") for x in s.get("settlement_sources", []))
            log(f"  {city}: {series} settles on {CLI_CODE[city]} via {src}; fee_type {s.get('fee_type')} x{s.get('fee_multiplier')}; forecast station {station}")
    for city, (n, same, diff) in station_check(cache, events).items():
        log(f"  settlement value vs NWS climate report at {CIT_STATION[city]}: {n} days, equal {same:.0%}, mean difference {diff:+.2f} F")
    log(f"city-days with a model and a two-sided quote: {res['city_days']} (brackets {res['rows']}); train days {res['train_days']}, test days {res['test_days']} from {res['cut']}")
    log(f"test sample: {res['test_city_days']} city-days, {res['test_rows']} brackets")
    for tag in ("score_all", "score_test"):
        s = res[tag]
        log(f"{tag.replace('_', ' ')}: log loss model {fmt(s['p'][0], 4)} vs market {fmt(s['mid'][0], 4)}; Brier model {fmt(s['p'][1], 4)} vs market {fmt(s['mid'][1], 4)}")
    log("calibration (bucket: n, mean predicted -> observed frequency), model | market")
    cm, ck = dict((b[0], b) for b in res["calib"]["p"]), dict((b[0], b) for b in res["calib"]["mid"])
    for i in range(10):
        a, b = cm.get(i), ck.get(i)
        log(f"  {i / 10:.1f}-{(i + 1) / 10:.1f}: " + (f"{a[1]:5d} {a[2]:.3f}->{a[3]:.3f}" if a else "    -") + "  |  " + (f"{b[1]:5d} {b[2]:.3f}->{b[3]:.3f}" if b else "    -"))
    log("edge threshold on the train days (net cents per $1 after taker fee, trades): " + "; ".join(f"X={x}c {fmt(v[0])}c n={v[1]}" for x, v in res["train_grid"].items()))
    ov = res["overall"]
    if res["chosen"]:
        log(f"chosen X = {res['chosen'][0]}c (best net per $1 on the train days, {res['chosen'][2]} trades)")
    if ov:
        log(f"OUT-OF-SAMPLE taker: {ov['trades']} trades, net {fmt(ov['net'])}c per $1, 90% interval [{fmt(ov['lo'])}, {fmt(ov['hi'])}]c; "
            f"minimum detectable edge {fmt(ov['mde'])}c per $1 (80% power)")
        mk = res["maker"]
        log(f"maker variant (optimistic: every resting order fills; fee 0 per series metadata, CONFIRM ON LIVE FEE PAGE): {mk['trades']} trades, "
            f"net {fmt(mk['net'])}c per $1, 90% interval [{fmt(mk['lo'])}, {fmt(mk['hi'])}]c")
    log(f"regimes ({res['regime_family']}):")
    for name, g in res["regimes"].items():
        extra = f"; taker net {fmt(g.get('net'))}c per $1 [{fmt(g.get('lo'))}, {fmt(g.get('hi'))}] on {g.get('trades', 0)} trades" if "net" in g else ""
        log(f"  {name}: {g['city_days']} city-days, log loss model {fmt(g['ll_model'], 4)} vs market {fmt(g['ll_market'], 4)}{extra}")
    log(f"VERDICT: {res['verdict']} - {res['why']}")
    log("(bootstrap: whole dates resampled, seed %d, %d draws; the rule picks X on the first 70%% of days and scores the last 30%% once)" % (SEED, nboot))
    if out_path:
        Path(out_path).expanduser().write_text(json.dumps({k: v for k, v in res.items() if k not in ("calib",)}, default=str, indent=1))
    return res


CIT_STATION = {c: s[1] for c, s in CITIES.items()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", choices=("fetch", "report", "all"))
    ap.add_argument("--cache", default=DEFAULT_CACHE)
    ap.add_argument("--start", default=START_DEFAULT)
    ap.add_argument("--end", default=None, help="last event day (default: yesterday UTC)")
    ap.add_argument("--gap", type=float, default=0.3, help="seconds between requests")
    ap.add_argument("--estimate", action="store_true", help="fetch: count requests and stop")
    ap.add_argument("--boot", type=int, default=NBOOT)
    ap.add_argument("--out", default=None, help="also write the summary JSON here")
    a = ap.parse_args(argv)
    start = date.fromisoformat(a.start)
    end = date.fromisoformat(a.end) if a.end else (datetime.now(timezone.utc).date() - timedelta(days=1))
    if a.step in ("fetch", "all"):
        fetch_all(Client(gap=a.gap), a.cache, start, end, estimate=a.estimate)
        if a.estimate:
            return 0
    if a.step in ("report", "all"):
        report(a.cache, start, end, a.out, a.boot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
