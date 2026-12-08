#!/usr/bin/env python3
"""Parity locks inside Kalshi crypto and index families: do the "above" ladder and the range brackets ever disagree by more than the fees? MEASURE ONLY.

    python3 tools/parity_report.py --estimate               # requests a recording session would use, then stop (sends nothing)
    python3 tools/parity_report.py --record                 # poll public market snapshots into a local sqlite file (bounded), then stop
    python3 tools/parity_report.py --report                 # read the sqlite file (no network at all) and print the report
    python3 tools/parity_report.py --record --families BTC,ETH --interval-s 300 --duration-min 120 --max-requests 300

Idea: Kalshi lists the same settlement twice, as a ladder of "above K" markets (KXBTCD, KXETHD, KXINXU, KXNASDAQ100U) and as range
brackets (KXBTC, KXETH, KXINX, KXNASDAQ100: "between a and b", plus two open-ended tails). Both settle on the same number, so
P(above a) - P(above b) must equal the bracket [a, b), the brackets of one event must sum to 1, and a ladder can never rise as the
strike rises. Four lock shapes are checked on every snapshot, all paid-out-or-not combinations of the SAME settlement (so each has a
guaranteed payoff):
  ladder_mono   buy YES above a and buy NO above b, a < b            (pays at least 100 cents)
  twin          the same edge in both families (an "or above" tail, or a "below" tail), one YES and one NO or both the same side
  bracket_diff  bracket [a, b) = above a minus above b: buy YES bracket + YES above b + NO above a (pays exactly 100); the mirror
                buys the three opposite sides (pays exactly 200)
  range_sum     every bracket of an event (the whole line, tails included): all YES (pays 100) or all NO (pays 100 x (n - 1))
Cost of a lock = the sum of its leg prices, each one an ask that could really be hit: a YES leg at the YES ask, a NO leg at 100 minus
the YES bid. Fee = 0.07 x P x (1 - P) per leg, all legs counted (as in tools/cryptofair_report.py). gross = payoff - cost,
net = gross - fees. A BREAK is a gross gap larger than the fees of all its legs (equivalently net > 0; for the usual two-leg lock that
is "more than two taker fees"). EXECUTABLE means every leg's market has a two-sided book (a bid above 0 and an ask below 100) with at
least 1 contract of size on the bid and on the ask; anything else is counted apart as a paper break.

PRE-REGISTERED, written before any data was looked at:
  H1: executable parity breaks (net > 0 after all leg fees) PERSIST at least one polling interval, and trading the next snapshot's
      price nets a POSITIVE amount per break on average (breaks that are gone by the next snapshot count as 0 cents: nothing to trade).
  H2 (the counter-hypothesis): breaks vanish inside one interval or never clear the fees; the families are kept in line.
  Only H1 gets a verdict. Every other cut (lock kind, family, how long a break lasted, paper breaks, how many sightings) prints
  counts and averages only.
Verdict (episode = first sighting of a break; day = UTC calendar day of that sighting, the resampling unit):
  PROVE = >= 14 observed days AND >= 50 episodes AND >= 30 of them persisted AND the day-bootstrap 5th percentile of the mean
          captured net cents per episode is above 0.
  KILL  = >= 14 observed days AND >= 200 polling rounds AND fewer than 5 episodes persisted (locks that last are not there to take).
  anything else = INCONCLUSIVE. An observed day has at least 12 rounds. A later live use needs this gate AND Pete's explicit go-ahead;
  this tool changes nothing and places nothing.

HARD RULES (a test enforces the network ones): same safety pattern as tools/cryptofair_report.py and tools/tempdead_report.py.
  * Only public, unauthenticated GETs of Kalshi's market list (api.elections.kalshi.com /trade-api/v2/markets); any other host or path
    is refused in code, including on redirects. No key, login, order, balance or account call; never imports trading code; never reads
    ~/combowatch; never starts or touches the app. --report sends nothing at all.
  * Polite and bounded: a gap between requests, Retry-After honoured, a few retries with doubling back-off, a HARD request budget
    (--max-requests), a hard time bound (--duration-min), a stop after repeated give-ups. A round that cannot be finished within the
    budget is not started. Cut short = INCOMPLETE, no PROVE or KILL.
  * The sqlite file lives outside the repo (the tool refuses a path inside it). Output is cents, fractions and counts only: no dollar
    amounts, balances or tickers.
Caveats: (1) the market list shows the best bid and best ask with their size, not the whole book; a one-contract top of book is
all "executable" means here, depth beyond that is unknown. (2) Quotes are snapshots minutes apart, and a lock that shows in two
snapshots may have flickered between them. (3) The fee is the smooth formula, the real one rounds up to a cent per order. (4) The
daily-max family named in the brief (a "max during the day" ladder next to the final-value ladder) has no open daily series on
Kalshi (the max series are monthly and yearly, with other windows), so it is not measured; add it when a daily one appears.
Design and how to read it: docs/changes/204-parity-report.md.
"""
import argparse
import json
import math
import random
import re
import sqlite3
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

KALSHI_HOST = "https://api.elections.kalshi.com"
KALSHI = KALSHI_HOST + "/trade-api/v2"
USER_AGENT = "parity-report/1.0 (offline research; public endpoints only)"
DEFAULT_DB = "~/dev/research/parity/parity.sqlite"
ALLOWED = {                       # host -> exact path regexes of the only requests this tool will ever send (all GET, all public)
    KALSHI_HOST: (r"/trade-api/v2/markets",),
}
# family: (ladder series "above K", range series "between a and b" + tails). Same event suffix = same settlement time and value.
FAMILIES = {
    "BTC": ("KXBTCD", "KXBTC"),
    "ETH": ("KXETHD", "KXETH"),
    "INX": ("KXINXU", "KXINX"),
    "NDX": ("KXNASDAQ100U", "KXNASDAQ100"),
}
FEE = 0.07                        # taker fee coefficient: FEE * p * (1 - p) per leg (smooth, as cryptofair_report)
MIN_SIZE = 1.0                    # a leg needs at least this much size at the touch
MIN_DAYS = 14
MIN_EPISODES = 50
MIN_PERSISTED = 30
MIN_ROUNDS = 200
KILL_MAX_PERSISTED = 5            # fewer persisted episodes than this, over the full sample, is a KILL
DAY_MIN_ROUNDS = 12               # rounds a UTC day needs to count as an observed day
NBOOT = 2000
MAX_REQUESTS = 400
MAX_GIVEUPS = 3
MIN_INTERVAL_S = 60               # never poll faster than this
DEFAULT_INTERVAL_S = 300
DEFAULT_MAX_GAP_S = 900           # two rounds further apart than this are not "consecutive"
PAGE_LIMIT = 1000
KINDS = ("ladder_mono", "twin", "bracket_diff", "range_sum")
REPO = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- math
def fee(p):
    """Taker fee for one contract at price p (dollars), smooth: FEE * p * (1 - p)."""
    return FEE * p * (1.0 - p)


def snap(x):
    """Strikes are listed a hair under the whole number (57749.99, 7749.9999): snap to the integer when within a cent, else keep."""
    r = round(x)
    return float(r) if abs(x - r) < 0.0101 else round(x, 4)


def interval(stype, floor, cap):
    """(lo, hi) of the settlement values for which the YES side pays: lo inclusive, hi exclusive, None = open ended. None if unreadable.
    Kalshi: 'greater' floor 57749.99 means 57750 and up; 'greater_or_equal' floor 7075 means 7075 and up; 'less' cap 7050 means
    below 7050; 'between' floor 57500 cap 57749.99 means 57500 up to (not including) 57750."""
    def num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    f, c = num(floor), num(cap)
    if stype == "greater" and f is not None:
        return snap(f + 0.01), None
    if stype == "greater_or_equal" and f is not None:
        return snap(f), None
    if stype == "less" and c is not None:
        return None, snap(c)
    if stype == "less_or_equal" and c is not None:
        return None, snap(c + 0.01)
    if stype == "between" and f is not None and c is not None and f <= c:
        return snap(f), snap(c + 0.01)
    return None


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


MAX_BODY_BYTES = 50_000_000       # one answer, raw and unzipped, is never read past this (#173; same as cryptofair_report)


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


class Client:
    """GET-only client with a hard request budget. opener(request, timeout) -> response; injectable for tests."""

    def __init__(self, gap=0.5, opener=None, sleep=time.sleep, clock=time.time, tries=4, budget=MAX_REQUESTS):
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


# ---------------------------------------------------------------- snapshot rows
def event_suffix(event):
    """KXBTCD-26DEC0817 -> 26DEC0817 (the part both families share), or None."""
    parts = str(event or "").split("-", 1)
    return parts[1] if len(parts) == 2 and parts[1] else None


def _cents(v):
    try:
        return round(float(v) * 100.0, 2)
    except (TypeError, ValueError):
        return None


def _size(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def parse_market(m, family, role):
    """One snapshot row from a Kalshi market object, or None if it cannot be used. Prices in cents, sizes in contracts."""
    suf = event_suffix(m.get("event_ticker"))
    iv = interval(m.get("strike_type"), m.get("floor_strike"), m.get("cap_strike"))
    ticker = m.get("ticker")
    if not suf or iv is None or not ticker:
        return None
    bid, ask = _cents(m.get("yes_bid_dollars")), _cents(m.get("yes_ask_dollars"))
    if bid is None or ask is None or (bid <= 0 and ask >= 100):       # no quote on either side: nothing to compare
        return None
    return dict(family=family, role=role, event=suf, ticker=ticker, stype=m.get("strike_type"), floor=m.get("floor_strike"),
                cap=m.get("cap_strike"), lo=iv[0], hi=iv[1], bid_c=bid, ask_c=ask, bsz=_size(m.get("yes_bid_size_fp")),
                asz=_size(m.get("yes_ask_size_fp")), close=str(m.get("close_time") or ""))


def fetch_open(client, series, max_close_ts):
    """All open markets of one series closing at or before max_close_ts (every page), raw objects."""
    out, cur = [], None
    while True:
        q = {"series_ticker": series, "status": "open", "limit": PAGE_LIMIT, "max_close_ts": int(max_close_ts)}
        if cur:
            q["cursor"] = cur
        txt = client.get(f"{KALSHI}/markets?{urllib.parse.urlencode(q)}")
        d = json.loads(txt) if txt else {}
        out += d.get("markets", [])
        cur = d.get("cursor")
        if not cur:
            return out


def fetch_family(client, family, now, horizon_h):
    """Parsed rows (both series) of the events that exist in BOTH families with the same settlement time."""
    lad_s, rng_s = FAMILIES[family]
    mx = now + horizon_h * 3600
    lad = [r for r in (parse_market(m, family, "ladder") for m in fetch_open(client, lad_s, mx) if str(m.get("ticker", "")).startswith(lad_s + "-")) if r]
    rng = [r for r in (parse_market(m, family, "range") for m in fetch_open(client, rng_s, mx) if str(m.get("ticker", "")).startswith(rng_s + "-")) if r]
    close = {r["event"]: r["close"] for r in rng}
    paired = {r["event"] for r in lad if close.get(r["event"]) == r["close"]}
    return [r for r in lad + rng if r["event"] in paired]


# ---------------------------------------------------------------- sqlite store (outside the repo)
SCHEMA = """CREATE TABLE IF NOT EXISTS snap (round INTEGER NOT NULL, ts INTEGER NOT NULL, family TEXT NOT NULL, role TEXT NOT NULL,
  event TEXT NOT NULL, ticker TEXT NOT NULL, stype TEXT, lo REAL, hi REAL, bid_c REAL, ask_c REAL, bsz REAL, asz REAL, close TEXT);
CREATE INDEX IF NOT EXISTS snap_round ON snap (round);
CREATE TABLE IF NOT EXISTS fam_round (round INTEGER NOT NULL, ts INTEGER NOT NULL, family TEXT NOT NULL, PRIMARY KEY (round, family));"""
COLS = ("round", "ts", "family", "role", "event", "ticker", "stype", "lo", "hi", "bid_c", "ask_c", "bsz", "asz", "close")


def db_path(path):
    """Resolved sqlite path; refuses anything inside the repo (research data never gets committed)."""
    p = Path(path).expanduser().resolve()
    try:
        p.relative_to(REPO)
    except ValueError:
        return p
    raise ValueError("the database must live outside the repo")


def open_db(path):
    p = db_path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.executescript(SCHEMA)
    return con


def next_round(con):
    return (con.execute("SELECT COALESCE(MAX(round), 0) FROM fam_round").fetchone()[0] or 0) + 1


def store(con, rnd, ts, family, rows):
    """One family's snapshot of one round, all or nothing. A family that answered with no paired events still gets its fam_round row,
    so 'no break because nothing was listed' is told apart from 'family missing from the round'."""
    with con:
        con.execute("INSERT OR REPLACE INTO fam_round (round, ts, family) VALUES (?, ?, ?)", (rnd, ts, family))
        con.executemany(f"INSERT INTO snap ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                        [(rnd, ts, r["family"], r["role"], r["event"], r["ticker"], r["stype"], r["lo"], r["hi"], r["bid_c"], r["ask_c"],
                          r["bsz"], r["asz"], r["close"]) for r in rows])


def load_rounds(con):
    """[(round, ts, {family: [rows]})] ascending; a family that answered with nothing listed has an empty list."""
    out = {}
    for rnd, ts, fam in con.execute("SELECT round, ts, family FROM fam_round ORDER BY round"):
        out.setdefault(rnd, (rnd, ts, {}))[2][fam] = []
    for row in con.execute(f"SELECT {','.join(COLS)} FROM snap ORDER BY round"):
        r = dict(zip(COLS, row))
        if r["round"] in out and r["family"] in out[r["round"]][2]:
            out[r["round"]][2][r["family"]].append(r)
    return [out[k] for k in sorted(out)]


# ---------------------------------------------------------------- the locks
def tradable(m):
    """A two-sided book with size at the touch: a bid above 0 and an ask below 100, each with at least MIN_SIZE."""
    return m["bid_c"] > 0 and m["ask_c"] < 100 and m["bsz"] >= MIN_SIZE and m["asz"] >= MIN_SIZE


def leg_price(m, side, strict):
    """Cents to pay to take this leg now: YES at the ask, NO at 100 minus the YES bid. None if there is no such price (or, strict, the
    market is not tradable)."""
    if strict and not tradable(m):
        return None
    if side == "Y":
        return m["ask_c"] if 0 < m["ask_c"] < 100 else None
    return 100.0 - m["bid_c"] if 0 < m["bid_c"] < 100 else None


def make_lock(kind, legs, payoff, strict):
    """legs [(market, side)]; the lock dict, or None when a leg has no price or the gap is not positive."""
    prices = [leg_price(m, s, strict) for m, s in legs]
    if any(p is None for p in prices):
        return None
    gross = payoff - sum(prices)
    if gross <= 0:
        return None
    fees = sum(100.0 * fee(p / 100.0) for p in prices)
    first = legs[0][0]
    key = (first["family"], first["event"], kind, tuple((m["ticker"], s) for m, s in legs))
    return dict(key=key, kind=kind, family=first["family"], event=first["event"], legs=len(legs), gross_c=gross, fee_c=fees, net_c=gross - fees)


def find_locks(rows, strict=True):
    """Every lock with a positive gross gap in the rows of ONE event pair (ladder + range markets, same settlement)."""
    lad = sorted((r for r in rows if r["role"] == "ladder" and r["lo"] is not None and r["hi"] is None), key=lambda r: r["lo"])
    rng = [r for r in rows if r["role"] == "range"]
    if strict:
        lad, rng = [r for r in lad if tradable(r)], [r for r in rng if tradable(r)]
    by_lo = {}
    for r in lad:
        by_lo.setdefault(r["lo"], r)
    out = []

    def add(kind, legs, payoff):
        lk = make_lock(kind, legs, payoff, strict)
        if lk:
            out.append(lk)
    for i, a in enumerate(lad):                         # a ladder never rises with the strike
        for b in lad[i + 1:]:
            if a["lo"] < b["lo"]:
                add("ladder_mono", [(a, "Y"), (b, "N")], 100.0)
    for r in rng:
        lo, hi = r["lo"], r["hi"]
        if hi is None and lo is not None and lo in by_lo:                       # "or above" tail = the ladder rung at the same edge
            add("twin", [(r, "Y"), (by_lo[lo], "N")], 100.0)
            add("twin", [(by_lo[lo], "Y"), (r, "N")], 100.0)
        elif lo is None and hi is not None and hi in by_lo:                     # "below" tail = the complement of the rung
            add("twin", [(r, "Y"), (by_lo[hi], "Y")], 100.0)
            add("twin", [(r, "N"), (by_lo[hi], "N")], 100.0)
        elif lo is not None and hi is not None and lo in by_lo and hi in by_lo:  # bracket = above lo minus above hi
            add("bracket_diff", [(r, "Y"), (by_lo[hi], "Y"), (by_lo[lo], "N")], 100.0)
            add("bracket_diff", [(r, "N"), (by_lo[hi], "N"), (by_lo[lo], "Y")], 200.0)
    chain = sorted((r for r in rng if r["lo"] is not None or r["hi"] is not None), key=lambda r: (-math.inf if r["lo"] is None else r["lo"]))
    if len(chain) >= 3 and chain[0]["lo"] is None and chain[-1]["hi"] is None and all(chain[k]["hi"] == chain[k + 1]["lo"] for k in range(len(chain) - 1)):
        add("range_sum", [(r, "Y") for r in chain], 100.0)                       # the brackets partition the line: they sum to 100
        add("range_sum", [(r, "N") for r in chain], 100.0 * (len(chain) - 1))
    return out


def round_breaks(fam_rows):
    """({key: lock} of executable breaks (net > 0), {key: lock} of paper-only breaks) over every paired event of one family's rows."""
    by_event = defaultdict(list)
    for r in fam_rows:
        by_event[r["event"]].append(r)
    ex, paper = {}, {}
    for rows in by_event.values():
        strict = {lk["key"]: lk for lk in find_locks(rows, True) if lk["net_c"] > 0}
        loose = {lk["key"]: lk for lk in find_locks(rows, False) if lk["net_c"] > 0}
        ex.update(strict)
        paper.update({k: v for k, v in loose.items() if k not in strict})
    return ex, paper


# ---------------------------------------------------------------- episodes (how long a break lasted)
def episodes(rounds, max_gap_s=DEFAULT_MAX_GAP_S):
    """Walk the rounds in order. One episode per first sighting of an executable break (the key was not a break in the previous
    round of that family). persisted = still a break in the NEXT round; captured_c = that round's net if so, else 0 (no trade).
    Censored (no usable next round: the last round, a gap over max_gap_s, or the family missing from it) = excluded from the sample and
    counted. dur_s = first to last consecutive sighting (a lower bound; a one-sighting break lasted less than an interval).
    Returns (episodes, stats)."""
    eps, runs, pending, censored = [], {}, {}, 0
    stats = dict(rounds=len(rounds), sightings=0, paper_sightings=0, censored=0)
    for _rnd, ts, fams in rounds:
        cur = {}
        for fam, rows in fams.items():
            cur[fam], paper = round_breaks(rows)
            stats["sightings"] += len(cur[fam])
            stats["paper_sightings"] += len(paper)
        for key, ep in pending.items():                       # resolve the episodes that started in the previous round
            fam = key[0]
            if ts - ep["ts"] > max_gap_s or fam not in fams:
                censored += 1
                ep["censored"] = True
                continue
            lk = cur[fam].get(key)
            ep["persisted"], ep["captured_c"] = lk is not None, (lk["net_c"] if lk else 0.0)
        eps += [e for e in pending.values() if not e.get("censored")]
        pending = {}
        for key in list(runs):                                # a run goes on only if the same break is seen in the very next round
            run, fam = runs[key], key[0]
            if fam in fams and key in cur[fam] and ts - run["last"] <= max_gap_s:
                run["last"], run["ep"]["polls"] = ts, run["ep"]["polls"] + 1
                run["ep"]["dur_s"] = ts - run["first"]
            else:
                del runs[key]
        for fam, ex in cur.items():
            for key, lk in ex.items():
                if key not in runs:
                    ep = dict(key=key, family=fam, kind=lk["kind"], day=datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d"), ts=ts,
                              first_net_c=lk["net_c"], legs=lk["legs"], dur_s=0, polls=1, persisted=False, captured_c=0.0)
                    runs[key] = dict(first=ts, last=ts, ep=ep)
                    pending[key] = ep
    stats["censored"] = censored + len(pending)
    return eps, stats


# ---------------------------------------------------------------- statistics
def day_bootstrap(clusters, key, boot=NBOOT):
    """(mean, 5th pct, 95th pct) of the pooled per-episode mean, resampling WHOLE days. Seeded, so the same data gives the same answer."""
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


def observed_days(rounds):
    """Number of UTC days with at least DAY_MIN_ROUNDS polling rounds."""
    per = defaultdict(int)
    for _, ts, _f in rounds:
        per[datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")] += 1
    return sum(1 for n in per.values() if n >= DAY_MIN_ROUNDS)


def verdict(days, n_rounds, n_ep, n_persisted, lo, incomplete=False):
    """H1 only. PROVE / KILL need the full gate sample; otherwise INCONCLUSIVE."""
    if incomplete or days < MIN_DAYS:
        return "INCONCLUSIVE"
    if n_ep >= MIN_EPISODES and n_persisted >= MIN_PERSISTED and lo > 0:
        return "PROVE"
    if n_rounds >= MIN_ROUNDS and n_persisted < KILL_MAX_PERSISTED:
        return "KILL"
    return "INCONCLUSIVE"


def summarize(eps):
    n = len(eps)
    pers = [e for e in eps if e["persisted"]]
    durs = sorted(e["dur_s"] for e in pers)
    return dict(n=n, persisted=len(pers), mean_c=(sum(e["captured_c"] for e in eps) / n) if n else None,
                mean_first_c=(sum(e["first_net_c"] for e in eps) / n) if n else None,
                med_dur_s=statistics.median(durs) if durs else None, max_dur_s=durs[-1] if durs else None)


def analyse(rounds, boot=NBOOT, incomplete=False, max_gap_s=DEFAULT_MAX_GAP_S):
    eps, st = episodes(rounds, max_gap_s)
    days = observed_days(rounds)
    s = summarize(eps)
    cl = defaultdict(list)
    for e in eps:
        cl[e["day"]].append(e["captured_c"])
    b = day_bootstrap(cl, "h1", boot)
    lo, hi = (b[1], b[2]) if b else (-math.inf, math.inf)
    res = dict(stats=st, eps=len(eps), days=days, all=s, lo=lo, hi=hi, incomplete=incomplete, boot=boot,
               verdict=verdict(days, len(rounds), s["n"], s["persisted"], lo, incomplete))
    res["kinds"] = [(k, summarize([e for e in eps if e["kind"] == k])) for k in KINDS]
    res["families"] = [(f, summarize([e for e in eps if e["family"] == f])) for f in FAMILIES]
    res["legs"] = [(n, summarize([e for e in eps if e["legs"] == n])) for n in sorted({e["legs"] for e in eps})]
    return res


# ---------------------------------------------------------------- report
def _c(x):
    return "n/a" if x is None else ("inf" if x == math.inf else "-inf" if x == -math.inf else f"{x:.2f}")


def _line(label, s):
    return (f"COUNT {label} episodes={s['n']} persisted={s['persisted']} mean_captured_net_c={_c(s['mean_c'])} "
            f"mean_first_sighting_net_c={_c(s['mean_first_c'])} median_lasted_s={_c(s['med_dur_s'])} longest_lasted_s={_c(s['max_dur_s'])}")


def render(res, info=None):
    s, st = res["all"], res["stats"]
    L = ["Parity locks between Kalshi's 'above' ladders and range brackets (BTC, ETH, S&P 500, Nasdaq-100). MEASURE ONLY: nothing here places an "
         "order or touches an account.",
         "Cents per lock. gross = guaranteed payoff - cost of every leg at an ask that could be hit; net = gross - 0.07 x P x (1 - P) on EVERY leg. "
         "A break is a gross gap larger than all leg fees (net > 0). Executable = every leg's market has a two-sided book with size >= 1 on both "
         "sides; the rest are paper breaks, counted apart.",
         f"Data: rounds={st['rounds']} observed_days={res['days']} (a day needs >= {DAY_MIN_ROUNDS} rounds). Market-list snapshots show the best bid and ask with "
         "size at the touch, not depth."]
    if info:
        L.append(f"File: {info.get('rows', 0)} snapshot rows, first round {info.get('first', 'n/a')}, last round {info.get('last', 'n/a')}.")
    if res["incomplete"]:
        L.append("INCOMPLETE: the recording was cut short; the verdict cannot be PROVE or KILL.")
    L.append("H1 (pre-registered): executable parity breaks (net > 0 after all leg fees) persist at least one polling interval and trading the next "
             "snapshot's price nets a positive amount per break on average (breaks gone by then count 0). H2 (counter): breaks vanish inside an "
             "interval or never clear the fees. Only H1 gets a verdict.")
    L.append(f"H1 sample: episodes={s['n']} persisted={s['persisted']} mean_captured_net_c={_c(s['mean_c'])} p5={_c(res['lo'])} p95={_c(res['hi'])} "
             f"(bootstrap {res['boot']}x over whole UTC days) censored={st['censored']} (no usable next snapshot)")
    L.append(f"Sightings: executable_break_sightings={st['sightings']} paper_break_sightings={st['paper_sightings']} (a sighting is one break in one round).")
    L.append(f"Gate for any later live use: >= {MIN_DAYS} observed days, >= {MIN_EPISODES} episodes of which >= {MIN_PERSISTED} persisted, a positive lower "
             f"(5th percentile) bound; KILL = >= {MIN_DAYS} days, >= {MIN_ROUNDS} rounds and under {KILL_MAX_PERSISTED} persisted episodes; and Pete's "
             "explicit go-ahead. This report changes nothing.")
    L.append("Counts and averages only below (no verdict):")
    for k, x in res["kinds"]:
        L.append(_line(f"kind={k}", x))
    for f, x in res["families"]:
        L.append(_line(f"family={f}", x))
    for n, x in res["legs"]:
        L.append(_line(f"legs={n}", x))
    L.append(f"RESULT: parity verdict={res['verdict']} episodes={s['n']} persisted={s['persisted']} days={res['days']} rounds={st['rounds']} "
             f"mean_captured_net_c={_c(s['mean_c'])} p5_c={_c(res['lo'])} p95_c={_c(res['hi'])} median_lasted_s={_c(s['med_dur_s'])} "
             f"paper_sightings={st['paper_sightings']} complete={'no' if res['incomplete'] else 'yes'}")
    return "\n".join(L)


# ---------------------------------------------------------------- record
def record(client, con, families, interval_s, duration_s, horizon_h, clock=time.time, sleep=time.sleep):
    """Poll every `interval_s` for up to `duration_s`, storing each family's paired snapshot. A round is not started unless the budget
    covers a round as big as the last one. Returns a stats dict (reason is empty when the session ended as planned)."""
    t_end = clock() + duration_s
    st = dict(rounds=0, rows=0, reason="")
    per_round, giveups = None, 0
    while True:
        t0 = clock()
        if per_round is not None and client.calls + per_round > client.budget:
            st["reason"] = "request budget used up"
            break
        calls0, rnd, stored, stop = client.calls, next_round(con), 0, False
        for fam in families:
            try:
                rows = fetch_family(client, fam, t0, horizon_h)
            except BudgetExceeded:
                st["reason"], stop = "request budget used up", True
                break
            except (RuntimeError, ValueError) as e:
                giveups += 1
                st["reason"] = f"data source would not answer ({str(e)[:40]})"
                if giveups >= MAX_GIVEUPS:
                    stop = True
                    break
                continue
            giveups = 0
            st["reason"] = ""
            store(con, rnd, int(t0), fam, rows)
            stored += 1
            st["rows"] += len(rows)
        st["rounds"] += 1 if stored else 0
        if stop:
            break
        per_round = max(client.calls - calls0, 1)
        nxt = t0 + interval_s
        if nxt >= t_end:
            break
        wait = nxt - clock()
        if wait > 0:
            sleep(wait)
    st["calls"], st["retries"], st["budget"] = client.calls, client.retries, client.budget
    return st


def estimate(families, interval_s, duration_s, budget, gap):
    rounds = max(1, int(duration_s // interval_s) + 1)
    per = len(families) * 2                       # two series a family, each one page unless a long ladder spills (Nasdaq-100 does)
    lo, hi = rounds * per, rounds * (per + len(families))
    return (f"A recording of {duration_s // 60:.0f} minutes every {interval_s} s is about {rounds} rounds. Each round reads {len(families)} families x 2 series "
            f"= {per} market-list requests, a few more when a ladder spills onto a second page: about {lo} to {hi} requests in all. Hard cap: "
            f"{budget}. At {gap}s a request plus the wait between rounds, it runs the full {duration_s // 60:.0f} minutes. Nothing was sent.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--record", action="store_true", help="poll public market snapshots into the sqlite file (bounded)")
    mode.add_argument("--report", action="store_true", help="read the sqlite file and print the report (sends nothing)")
    mode.add_argument("--estimate", action="store_true", help="print the request budget a recording would use, send nothing")
    ap.add_argument("--db", default=DEFAULT_DB, help="sqlite file, must be outside the repo (default %s)" % DEFAULT_DB)
    ap.add_argument("--families", default=",".join(FAMILIES), help="comma list from: " + ",".join(FAMILIES))
    ap.add_argument("--interval-s", type=int, default=DEFAULT_INTERVAL_S, help="seconds between polling rounds (min %d)" % MIN_INTERVAL_S)
    ap.add_argument("--duration-min", type=float, default=60.0, help="stop recording after this many minutes")
    ap.add_argument("--max-requests", type=int, default=MAX_REQUESTS, help="hard cap on requests sent (default %d)" % MAX_REQUESTS)
    ap.add_argument("--horizon-hours", type=float, default=8.0, help="only events closing within this many hours are recorded")
    ap.add_argument("--max-gap-s", type=int, default=DEFAULT_MAX_GAP_S, help="rounds further apart than this are not consecutive (report)")
    ap.add_argument("--gap", type=float, default=0.5, help="seconds between requests")
    ap.add_argument("--boot", type=int, default=NBOOT)
    a = ap.parse_args(argv)
    fams = [f.strip().upper() for f in a.families.split(",") if f.strip()]
    bad = [f for f in fams if f not in FAMILIES]
    if bad or not fams:
        ap.error("unknown family: " + ",".join(bad or ["(none)"]))
    if a.interval_s < MIN_INTERVAL_S:
        ap.error(f"--interval-s must be at least {MIN_INTERVAL_S}")
    if a.estimate:
        print(estimate(fams, a.interval_s, a.duration_min * 60, a.max_requests, a.gap))
        return 0
    try:
        if a.report and not db_path(a.db).exists():
            ap.error("no recording at that --db path yet: run --record first")
        con = open_db(a.db)
    except ValueError as e:
        ap.error(str(e))
    if a.report:
        rounds = load_rounds(con)
        rows = con.execute("SELECT COUNT(*), MIN(round), MAX(round) FROM snap").fetchone()
        print(render(analyse(rounds, max(200, a.boot), False, a.max_gap_s), dict(rows=rows[0], first=rows[1], last=rows[2])))
        return 0
    client = Client(gap=a.gap, budget=a.max_requests)
    try:
        st = record(client, con, fams, a.interval_s, a.duration_min * 60, a.horizon_hours)
    except KeyboardInterrupt:
        st = dict(rounds=0, rows=0, reason="stopped by hand", calls=client.calls, retries=client.retries, budget=client.budget)
    done = not st["reason"]
    print(f"RESULT: parity record rounds={st['rounds']} rows={st['rows']} requests={st['calls']} of {st['budget']} retries={st['retries']} "
          f"complete={'yes' if done else 'no'}" + ("" if done else f" reason={st['reason']}"))
    return 0 if done else 2


if __name__ == "__main__":
    sys.exit(main())
