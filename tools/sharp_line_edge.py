#!/usr/bin/env python3
"""Sharp-line edge test, OFFLINE: does the free nflverse moneyline beat Kalshi's NFL winner price by more than fees?

Run (from the app folder; first run downloads one public CSV, later runs are fully offline):

    python3 tools/sharp_line_edge.py

What it does, in order:
  1. Reads nflverse's public games file (moneylines, kickoff date/time, scores; every NFL game back to 1999) and
     de-vigs each game's two moneylines into a fair home-win probability (proportional method).
  2. Matches each game to Kalshi's settled winner markets in the cache written by tools/kalshi_history_replay.py
     (default ~/dev/research/kalshi-history/, outside the repo, never committed) and reads the market's price at
     60, 15 and 0 minutes before the REAL kickoff (nflverse kickoff time, not the replay tool's estimate).
  3. Scores both prices against settled results (Brier, log-loss, calibration by price bucket).
  4. Tests the rule "buy YES when the sharp fair price is at least X cents above Kalshi's ask" for X in 3, 5, 8,
     AFTER Kalshi's fee (the same ceil(0.07 x n x p x (1-p)) order fee the replay tools use). X is chosen on the first
     70% of games in time order; the last 30% is scored ONCE, for that X only.
  5. Prints net cents per $1 of stake with a seeded game-level bootstrap 95% range, the sample size, the minimum
     detectable edge, and a plain verdict: PROVE / KILL / INCONCLUSIVE.

The minimum detectable edge is stated on purpose: a few hundred games can only see a BIG edge, so "no edge found"
means "no big edge", not "no edge".

Hard rules: the only network call is the one-time public CSV download (below); no orders, no keys, no account data,
no live path, no dollar balances in any output (cents per $1, counts and ranges only).

Data: nflverse games file, CC-BY-4.0 (credit nflverse):
    https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
Cached at <cache>/nflverse/games.csv. If you are offline, download that URL in a browser and save it to that path
(or pass --games /path/to/games.csv). The lines are a closing-ish consensus snapshot, not necessarily Pinnacle.
"""
import argparse
import csv
import datetime as dt
import math
import random
import re
import statistics
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import kalshi_history_replay as K  # noqa: E402  (the replay tool's cache reader, quote series and fee function)

GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
GAMES_REL = Path("nflverse") / "games.csv"
SERIES = "KXNFLGAME"
THRESHOLDS = (3, 5, 8)               # "cheap by X cents" rules
TIMES = (60, 15, 0)                  # minutes before real kickoff
TRAIN_FRAC = 0.70
MIN_TRAIN_TRADES = 10                # a rule needs at least this many training trades to be chosen
BOOT = 2000
SEED = 7
ORDER_N = K.ORDER_N                  # fee rounding is per order of this many contracts
ET = ZoneInfo("America/New_York")
MONTHS = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
ALIASES = {"JAX": ("JAX", "JAC"), "LA": ("LA", "LAR"), "WAS": ("WAS", "WSH"), "ARI": ("ARI", "ARZ"),
           "LV": ("LV", "LVR", "OAK")}
TICKER_RE = re.compile(r"^KXNFLGAME-(\d\d)([A-Z]{3})(\d\d)([A-Z]+)-([A-Z]+)$")


# ------------------------------------------------------------------------------------------------ lines
def implied(ml):
    """American moneyline -> raw implied probability (still includes the book's margin)."""
    ml = float(ml)
    return 100.0 / (ml + 100.0) if ml > 0 else -ml / (-ml + 100.0)


def devig(home_ml, away_ml):
    """Proportional de-vig of a two-way moneyline pair: fair home-win probability."""
    h, a = implied(home_ml), implied(away_ml)
    return h / (h + a)


def kickoff_epoch(gameday, gametime):
    """nflverse gives the kickoff as Eastern local date + HH:MM. Returns UTC epoch seconds, or None."""
    try:
        d = dt.datetime.strptime(gameday + " " + gametime, "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    except (TypeError, ValueError):
        return None
    return int(d.timestamp())


def load_games(path):
    """nflverse rows that have both moneylines, a kickoff time and a final score. Fair home probability attached."""
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            try:
                hm, am = float(r["home_moneyline"]), float(r["away_moneyline"])
            except (KeyError, TypeError, ValueError):
                continue
            kick = kickoff_epoch(r.get("gameday"), r.get("gametime"))
            if kick is None or r.get("home_score", "") == "":
                continue
            out.append({"home": r["home_team"], "away": r["away_team"], "day": r["gameday"], "kick": kick,
                        "fair_home": devig(hm, am), "season": r.get("season")})
    return out


def fetch_games(path):
    """The one network call: download the public CSV. Clean error plus the manual path when it cannot."""
    path = Path(path)
    try:
        req = urllib.request.Request(GAMES_URL, headers={"User-Agent": "sharp-line-edge-research/1.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read()
    except (urllib.error.URLError, OSError, TimeoutError) as e:
        raise SystemExit("Could not download the nflverse games file (%s).\nDownload it yourself from\n  %s\nand save "
                         "it as\n  %s\n(or pass --games /path/to/games.csv), then run this again." % (e, GAMES_URL, path))
    if not body.startswith(b"game_id"):
        raise SystemExit("The download did not look like the nflverse games CSV; nothing saved.")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(body)
    tmp.replace(path)


# ------------------------------------------------------------------------------------------------ matching
def alias_set(team):
    return ALIASES.get(team, (team,))


def parse_ticker(t):
    """KXNFLGAME-25SEP07DALPHI-DAL -> (date 'YYYY-MM-DD', 'DALPHI', 'DAL') or None."""
    g = TICKER_RE.match(t or "")
    if not g or g.group(2) not in MONTHS:
        return None
    day = "20%s-%02d-%s" % (g.group(1), MONTHS[g.group(2)], g.group(3))
    return day, g.group(4), g.group(5)


def match_games(markets, games, get_rows):
    """Join Kalshi settled winner markets to nflverse games by date (+-1 day) and the AWAY+HOME team string.
    Returns (records sorted by kickoff, counts). A record: kick, fair_home, home/away side dicts holding the
    candle Series, the settled value (0..1) per side. Markets with no candles are counted, never guessed."""
    by_event = {}
    for m in markets:
        p = parse_ticker(m.get("ticker"))
        if p and m.get("result") in ("yes", "no"):
            by_event.setdefault((p[0], p[1]), []).append((p[2], m))
    cnt = {"games_in_file": len(games), "kalshi_events": len(by_event), "matched": 0, "no_candles": 0}
    recs = []
    used = set()
    for g in games:
        day = dt.date.fromisoformat(g["day"])
        keys = [(str(day + dt.timedelta(days=o)), a + h) for o in (0, -1, 1)
                for a in alias_set(g["away"]) for h in alias_set(g["home"])]
        key = next((k for k in keys if k in by_event and k not in used), None)
        if key is None:
            continue
        used.add(key)
        sides = {}
        for team, m in by_event[key]:
            which = "home" if team in alias_set(g["home"]) else "away" if team in alias_set(g["away"]) else None
            rows = get_rows(m["ticker"]) if which else None
            if rows:
                sides[which] = {"series": K.Series(rows), "settle": m["settle"] / 10000.0}
        if not sides:
            cnt["no_candles"] += 1
            continue
        cnt["matched"] += 1
        recs.append({"kick": g["kick"], "fair_home": g["fair_home"], "sides": sides,
                     "key": "%s_%s_%s" % (g["day"], g["away"], g["home"])})
    recs.sort(key=lambda r: (r["kick"], r["key"]))
    return recs, cnt


# ------------------------------------------------------------------------------------------------ prices
def quote(series, t):
    """(bid, ask) in dollars of the last candle at or before t, only if fresh (the replay tool's FRESH_S rule)."""
    i = series.idx(t)
    if i is None:
        return None, None
    bid = series.bid[i] / 10000.0 if series.bid_fresh(i, t) else None
    ask = series.ask[i] / 10000.0 if series.ask_fresh(i, t) else None
    return bid, ask


def home_outcome(rec):
    s = rec["sides"]
    return s["home"]["settle"] if "home" in s else 1.0 - s["away"]["settle"]


def home_price(rec, minutes):
    """Kalshi's mid price for the HOME team winning at T-minutes (home market, else the away market flipped)."""
    t = rec["kick"] - minutes * 60
    for which, flip in (("home", False), ("away", True)):
        if which in rec["sides"]:
            b, a = quote(rec["sides"][which]["series"], t)
            if b is not None and a is not None and a > 0:
                mid = (b + a) / 2.0
                return 1.0 - mid if flip else mid
    return None


# ------------------------------------------------------------------------------------------------ scoring
def brier(pairs):
    return sum((p - y) ** 2 for p, y in pairs) / len(pairs)


def logloss(pairs):
    eps = 1e-4
    return -sum(y * math.log(min(1 - eps, max(eps, p))) + (1 - y) * math.log(min(1 - eps, max(eps, 1 - p)))
                for p, y in pairs) / len(pairs)


def calibration(pairs, width=0.1):
    """Per price bucket: n, mean predicted, observed rate."""
    nb = int(round(1 / width))
    b = [[] for _ in range(nb)]
    for p, y in pairs:
        b[min(nb - 1, int(p / width))].append((p, y))
    return [(i * width, (i + 1) * width, len(x), sum(p for p, _ in x) / len(x), sum(y for _, y in x) / len(x))
            for i, x in enumerate(b) if x]


def score_prices(recs, minutes):
    """Both prices on the same games, so the comparison is like for like."""
    kal, fair = [], []
    for r in recs:
        p = home_price(r, minutes)
        if p is None:
            continue
        y = home_outcome(r)
        kal.append((p, y))
        fair.append((r["fair_home"], y))
    return kal, fair


# ------------------------------------------------------------------------------------------------ the rule
def fee_dollars_per_contract(p):
    return K.fee_cents(ORDER_N, p) / 100.0 / ORDER_N


def trades_at(recs, minutes, x_cents):
    """One trade per side where fair - ask >= X cents at T-minutes. Returns a list of (game key, stake, net) per
    contract in dollars; stake = ask + fee, net = payout - stake (payout 1 for a win, 0.5 for a tie, else 0)."""
    out = []
    for r in recs:
        t = r["kick"] - minutes * 60
        for which in ("home", "away"):
            if which not in r["sides"]:
                continue
            _, ask = quote(r["sides"][which]["series"], t)
            if ask is None or ask <= 0 or ask >= 1:
                continue
            fair = r["fair_home"] if which == "home" else 1.0 - r["fair_home"]
            if fair - ask >= x_cents / 100.0 - 1e-12:
                stake = ask + fee_dollars_per_contract(ask)
                out.append((r["key"], stake, r["sides"][which]["settle"] - stake))
    return out


def net_cents(trades):
    """Net cents per $1 of stake (ratio of sums), None when there is no stake."""
    stake = sum(t[1] for t in trades)
    return None if stake <= 0 else 100.0 * sum(t[2] for t in trades) / stake


def boot_range(trades, n_boot=BOOT, seed=SEED):
    """Seeded game-level bootstrap (a game's two sides move together). Returns (point, low, high, sd, n_games)."""
    by_game = {}
    for k, s, n in trades:
        g = by_game.setdefault(k, [0.0, 0.0])
        g[0] += s
        g[1] += n
    games = list(by_game.values())
    if not games:
        return None
    point = 100.0 * sum(g[1] for g in games) / sum(g[0] for g in games)
    rng = random.Random(seed)
    vals = []
    for _ in range(n_boot):
        pick = [games[rng.randrange(len(games))] for _ in games]
        st = sum(g[0] for g in pick)
        if st > 0:
            vals.append(100.0 * sum(g[1] for g in pick) / st)
    vals.sort()
    lo, hi = vals[int(0.025 * (len(vals) - 1))], vals[int(round(0.975 * (len(vals) - 1)))]
    return point, lo, hi, statistics.pstdev(vals), len(games)


def split_games(recs, frac=TRAIN_FRAC):
    """First frac of games in kickoff order = train, the rest = test. The split depends on the games only."""
    n = int(len(recs) * frac)
    return recs[:n], recs[n:]


def mde(sd):
    """Minimum detectable edge at 80% power, 5% two-sided: about 2.8 standard errors."""
    return None if sd is None else 2.8 * sd


def choose_threshold(train, minutes, thresholds=THRESHOLDS, n_boot=BOOT, seed=SEED):
    """Best X on the training games by net cents per $1 (needs MIN_TRAIN_TRADES trades). Returns (x, table)."""
    table = []
    for x in thresholds:
        tr = trades_at(train, minutes, x)
        table.append((x, len(tr), net_cents(tr) if len(tr) >= MIN_TRAIN_TRADES else None))
    ok = [t for t in table if t[2] is not None]
    return (max(ok, key=lambda t: (t[2], -t[0]))[0] if ok else None), table


def verdict(res):
    """PROVE if the out-of-sample low end is above zero; KILL if the point estimate is below zero; else INCONCLUSIVE."""
    if res is None:
        return "INCONCLUSIVE"
    point, lo = res[0], res[1]
    if lo > 0:
        return "PROVE"
    if point < 0:
        return "KILL"
    return "INCONCLUSIVE"


def evaluate(recs, minutes=15, n_boot=BOOT, seed=SEED):
    """The whole test on a list of matched records. The test slice is scored once, for the chosen X only."""
    train, test = split_games(recs)
    x, table = choose_threshold(train, minutes)
    out = {"n_games": len(recs), "n_train": len(train), "n_test": len(test), "x": x, "train_table": table,
           "test": None, "test_trades": 0}
    if x is not None:
        tr = trades_at(test, minutes, x)                 # the single look at the held-out games
        out["test_trades"] = len(tr)
        out["test"] = boot_range(tr, n_boot, seed)
    out["verdict"] = verdict(out["test"])
    return out


def blind_mde(recs, minutes, n_boot=BOOT, seed=SEED):
    """The yardstick for sample size: the range if EVERY matched game's home side were bought at the ask."""
    tr = []
    for r in recs:
        if "home" in r["sides"]:
            _, ask = quote(r["sides"]["home"]["series"], r["kick"] - minutes * 60)
            if ask and 0 < ask < 1:
                stake = ask + fee_dollars_per_contract(ask)
                tr.append((r["key"], stake, r["sides"]["home"]["settle"] - stake))
    res = boot_range(tr, n_boot, seed)
    return (len(tr), mde(res[3])) if res else (0, None)


# ------------------------------------------------------------------------------------------------ report
def fc(x):
    return "n/a" if x is None else "%+.1fc" % x


def report(recs, cnt, minutes, n_boot, seed, out=print):
    out("SHARP-LINE EDGE TEST (offline; nflverse moneylines vs Kalshi NFL winner markets)")
    out("games in nflverse file with lines: %d | Kalshi winner events: %d | matched with candles: %d | no candles: %d"
        % (cnt["games_in_file"], cnt["kalshi_events"], cnt["matched"], cnt["no_candles"]))
    if recs:
        d = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")
        out("matched range: %s to %s (%d games)" % (d(recs[0]["kick"]), d(recs[-1]["kick"]), len(recs)))
    out("")
    out("1. Which price predicts better? (same games for both; lower is better)")
    out("   %-7s %6s | %-14s | %-14s" % ("time", "games", "Kalshi mid", "sharp fair"))
    out("   %-7s %6s | %-6s %-7s | %-6s %-7s" % ("", "", "Brier", "logloss", "Brier", "logloss"))
    for m in TIMES:
        kal, fair = score_prices(recs, m)
        if kal:
            out("   T-%-5d %6d | %.4f %.4f  | %.4f %.4f" % (m, len(kal), brier(kal), logloss(kal), brier(fair),
                                                          logloss(fair)))
        else:
            out("   T-%-5d      0 | no quotes" % m)
    kal, fair = score_prices(recs, minutes)
    out("")
    out("2. Calibration by price bucket at T-%d (predicted vs how often the home team really won)" % minutes)
    out("   %-9s | %-26s | %-26s" % ("bucket", "Kalshi n / pred / won", "sharp n / pred / won"))
    ck, cf = calibration(kal), calibration(fair)
    fmap = {round(a, 2): (n, p, y) for a, _, n, p, y in cf}
    for a, b, n, p, y in ck:
        f = fmap.get(round(a, 2))
        fs = "%3d / %.2f / %.2f" % f if f else "-"
        out("   %2d-%3d%%   | %3d / %.2f / %.2f          | %s" % (a * 100, b * 100, n, p, y, fs))
    out("")
    res = evaluate(recs, minutes, n_boot, seed)
    out("3. Rule: buy YES when sharp fair price - Kalshi ask >= X cents, entry T-%d, after Kalshi fees" % minutes)
    out("   split by kickoff time: first %d games = choose X, last %d games = scored once" %
        (res["n_train"], res["n_test"]))
    out("   training games only:")
    for x, n, v in res["train_table"]:
        out("     X=%dc: %3d trades, net %s per $1 staked%s" % (x, n, fc(v), "" if v is not None else
                                                              " (fewer than %d trades, not eligible)" % MIN_TRAIN_TRADES))
    out("   chosen X: %s" % ("none" if res["x"] is None else "%dc" % res["x"]))
    n_all, md_all = blind_mde(recs, minutes, n_boot, seed)
    t = res["test"]
    out("")
    out("4. OUT-OF-SAMPLE RESULT (last 30%, scored once)")
    if t is None:
        out("   no trades to score (no eligible rule on the training games, or none fired in the test games)")
        md_rule = None
    else:
        point, lo, hi, sd, ng = t
        md_rule = mde(sd)
        out("   X=%dc: %d trades in %d games; net %s per $1 staked, 95%% range %s to %s" %
            (res["x"], res["test_trades"], ng, fc(point), fc(lo), fc(hi)))
        out("   minimum detectable edge for this test (80%% power): about %.1fc per $1" % md_rule)
    if md_all is not None:
        out("   yardstick: with all %d matched games bought blind the minimum detectable edge is about %.1fc per $1"
            % (n_all, md_all))
    out("   A few hundred games can only detect a BIG edge. 'No edge found' means 'no BIG edge', not 'no edge'.")
    out("")
    v = res["verdict"]
    why = {"PROVE": "the out-of-sample low end is above zero", "KILL": "the out-of-sample point estimate is below zero",
           "INCONCLUSIVE": "the range includes zero and the point estimate is not negative (or nothing to score)"}[v]
    out("VERDICT: %s - %s." % (v, why))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cache", default=str(K.CACHE_DEFAULT), help="Kalshi history cache (default %(default)s)")
    ap.add_argument("--games", help="nflverse games.csv (default <cache>/nflverse/games.csv, downloaded if missing)")
    ap.add_argument("--entry-min", type=int, default=15, choices=TIMES, help="minutes before kickoff for the rule")
    ap.add_argument("--boot", type=int, default=BOOT)
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args(argv)
    cache = Path(a.cache).expanduser()
    path = Path(a.games).expanduser() if a.games else cache / GAMES_REL
    if not path.exists():
        if a.games:
            raise SystemExit("games file not found: %s" % path)
        print("downloading the public nflverse games file once: %s" % GAMES_URL)
        fetch_games(path)
    lst = cache / "lists" / (SERIES + ".json.gz")
    if not lst.exists():
        raise SystemExit("No Kalshi NFL cache at %s. Run: python3 tools/kalshi_history_replay.py fetch --sports NFL" % lst)
    markets, _ = K.prep(K.read_gz(lst))

    def get_rows(ticker):
        f = cache / "candles" / (K.check_id(ticker) + ".json.gz")
        if not f.exists():
            return None
        d = K.read_gz(f)
        return d.get("rows") if isinstance(d, dict) else None

    recs, cnt = match_games(markets, load_games(path), get_rows)
    report(recs, cnt, a.entry_min, a.boot, a.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
