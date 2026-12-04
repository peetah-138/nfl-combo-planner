#!/usr/bin/env python3
"""Model vs closing line, OFFLINE: does the planner's win-probability model beat the de-vigged closing moneyline?

Run (from the app folder; first run downloads one public CSV, later runs are fully offline):

    python3 tools/model_vs_closing_line.py

What it does, in order:
  1. Reads nflverse's public games file (closing spread and moneylines, final scores, every NFL game back to 1999)
     and keeps seasons 2018-2025 that have both moneylines, the spread and a final score. Ties are counted and left out.
  2. MARKET = the closing moneylines de-vigged (proportional method, the same as the planner's _devig): fair home-win
     probability.
  3. MODEL = the planner's own NFL margin model read off the closing spread: the home winning margin is normal around
     the spread with the planner's MARGIN_SD["nfl"] (13.5 points), so P(home wins) = Phi(spread / 13.5). This is how
     nfl_combo_planner.line_fair() prices a "wins by more than 0" market from the sportsbook line.
  4. Scores both on the same games: log loss and Brier (lower is better), and a seeded game-level bootstrap 90%
     interval on the log-loss difference (model minus market; below zero = the model is better).
  5. Splits the games in kickoff order, the OLDER 70% and the NEWEST 30%, and reports each separately.
  6. Prints a plain verdict: PROVE / KILL / INCONCLUSIVE.

Verdict rule: PROVE only if the model beats the market on log loss with the 90% interval entirely below zero on BOTH
the older 70% and the newest 30%. KILL if the model is worse on both (difference above zero in both). Anything else,
or fewer than the minimum number of games, is INCONCLUSIVE.

Faithfulness (said plainly, and again in the report): the live planner cannot be run on a historical game offline (it
needs a live ESPN/Kalshi feed and its learned line tables), so this uses the closest equivalent: the planner's base
normal margin curve at its NFL width, with no learned reshaping and no live spread-price anchoring. The market side and
the model side both come from the SAME closing line, so this tests whether turning the spread into a win chance with a
fixed 13.5-point width is as good as the books' own moneyline, not whether the planner has information the books lack.

Hard rules: the only network call is the one-time public CSV download; no orders, no keys, no account data, no dollar
figures anywhere (counts, probabilities and ratios only).

Data: nflverse games file, CC-BY-4.0 (credit nflverse):
    https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv
Cached at ~/dev/research/model-vs-line/games.csv (outside the repo). If you are offline, download that URL in a
browser and save it to that path (or pass --games /path/to/games.csv).
"""
import argparse
import csv
import math
import random
import sys
import urllib.error
import urllib.request
from pathlib import Path

GAMES_URL = "https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv"
CACHE_DEFAULT = Path("~/dev/research/model-vs-line").expanduser()
FIRST_SEASON, LAST_SEASON = 2018, 2025
MARGIN_SD = 13.5                    # the planner's MARGIN_SD["nfl"] in nfl_combo_planner.py
OLDER_FRAC = 0.70
MIN_GAMES = 300                     # whole sample
MIN_SEGMENT = 80                    # each of the two segments
BOOT = 2000
SEED = 11
CI = 0.90
EPS = 1e-4


# ------------------------------------------------------------------------------------------------ probabilities
def implied(ml):
    """American moneyline -> raw implied probability (still includes the book's margin)."""
    ml = float(ml)
    return 100.0 / (ml + 100.0) if ml > 0 else -ml / (-ml + 100.0)


def devig(home_ml, away_ml):
    """Proportional de-vig of a two-way moneyline pair: fair home-win probability."""
    h, a = implied(home_ml), implied(away_ml)
    return h / (h + a)


def phi(z):
    return 0.5 * math.erfc(-z / math.sqrt(2))


def model_home_prob(spread_line, sd=MARGIN_SD):
    """Planner margin model: home margin ~ Normal(spread_line, sd). nflverse spread_line is positive when the home
    team is favored, which is the planner's mu = -spread_home."""
    return phi(float(spread_line) / sd)


# ------------------------------------------------------------------------------------------------ data
def load_games(path, first=FIRST_SEASON, last=LAST_SEASON):
    """Games in kickoff order with market prob, model prob and the home result. Returns (games, counts)."""
    cnt = {"rows_in_range": 0, "no_lines": 0, "no_score": 0, "ties": 0, "used": 0}
    out = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            try:
                season = int(r["season"])
            except (KeyError, TypeError, ValueError):
                continue
            if not first <= season <= last:
                continue
            cnt["rows_in_range"] += 1
            try:
                hm, am, sp = float(r["home_moneyline"]), float(r["away_moneyline"]), float(r["spread_line"])
            except (KeyError, TypeError, ValueError):
                cnt["no_lines"] += 1
                continue
            try:
                hs, as_ = float(r["home_score"]), float(r["away_score"])
            except (KeyError, TypeError, ValueError):
                cnt["no_score"] += 1
                continue
            if hs == as_:
                cnt["ties"] += 1
                continue
            out.append({"id": r.get("game_id", ""), "day": r.get("gameday", ""), "season": season,
                        "market": devig(hm, am), "model": model_home_prob(sp), "y": 1.0 if hs > as_ else 0.0})
    out.sort(key=lambda g: (g["day"], g["id"]))
    cnt["used"] = len(out)
    return out, cnt


def fetch_games(path):
    """The one network call: download the public CSV. Clean error plus the manual path when it cannot."""
    path = Path(path)
    try:
        req = urllib.request.Request(GAMES_URL, headers={"User-Agent": "model-vs-closing-line-research/1.0"})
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


# ------------------------------------------------------------------------------------------------ scoring
def ll1(p, y):
    p = min(1 - EPS, max(EPS, p))
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def br1(p, y):
    return (p - y) ** 2


def mean(xs):
    return sum(xs) / len(xs)


def scores(games):
    """Mean log loss and Brier for model and market on the same games."""
    return {"n": len(games),
            "ll_model": mean([ll1(g["model"], g["y"]) for g in games]),
            "ll_market": mean([ll1(g["market"], g["y"]) for g in games]),
            "br_model": mean([br1(g["model"], g["y"]) for g in games]),
            "br_market": mean([br1(g["market"], g["y"]) for g in games])}


def boot_diff(games, n_boot=BOOT, seed=SEED, ci=CI):
    """Seeded game-level bootstrap of mean(logloss_model - logloss_market). Returns (point, low, high) or None."""
    if not games:
        return None
    d = [ll1(g["model"], g["y"]) - ll1(g["market"], g["y"]) for g in games]
    rng = random.Random(seed)
    n = len(d)
    vals = sorted(sum(d[rng.randrange(n)] for _ in range(n)) / n for _ in range(n_boot))
    a = (1 - ci) / 2
    return mean(d), vals[int(a * (n_boot - 1))], vals[int(round((1 - a) * (n_boot - 1)))]


def split_games(games, frac=OLDER_FRAC):
    """Older frac of games in kickoff order, then the newest rest. Depends on the games only."""
    n = int(len(games) * frac)
    return games[:n], games[n:]


def verdict(older, newest, n_total, n_older, n_newest):
    """older/newest are (point, low, high) or None. PROVE needs both upper ends below zero."""
    if older is None or newest is None or n_total < MIN_GAMES or min(n_older, n_newest) < MIN_SEGMENT:
        return "INCONCLUSIVE"
    if older[2] < 0 and newest[2] < 0:
        return "PROVE"
    if older[0] > 0 and newest[0] > 0:
        return "KILL"
    return "INCONCLUSIVE"


def calibration(games, key, width=0.1):
    """Per probability bucket: n, mean predicted, observed home-win rate."""
    nb = int(round(1 / width))
    b = [[] for _ in range(nb)]
    for g in games:
        b[min(nb - 1, int(g[key] / width))].append(g)
    return [(i * width, (i + 1) * width, len(x), mean([g[key] for g in x]), mean([g["y"] for g in x]))
            for i, x in enumerate(b) if x]


def evaluate(games, n_boot=BOOT, seed=SEED):
    older, newest = split_games(games)
    res = {"all": scores(games) if games else None, "n": len(games), "n_older": len(older), "n_newest": len(newest),
           "older": scores(older) if older else None, "newest": scores(newest) if newest else None,
           "boot_all": boot_diff(games, n_boot, seed), "boot_older": boot_diff(older, n_boot, seed),
           "boot_newest": boot_diff(newest, n_boot, seed)}
    res["verdict"] = verdict(res["boot_older"], res["boot_newest"], len(games), len(older), len(newest))
    return res


# ------------------------------------------------------------------------------------------------ report
def fmt_boot(b):
    return "n/a" if b is None else "%+.4f (90%% interval %+.4f to %+.4f)" % b


def report(games, cnt, n_boot=BOOT, seed=SEED, out=print):
    out("MODEL VS CLOSING LINE (offline; nflverse %d-%d closing lines)" % (FIRST_SEASON, LAST_SEASON))
    out("games in range: %d | no lines: %d | no score: %d | ties left out: %d | scored: %d" %
        (cnt["rows_in_range"], cnt["no_lines"], cnt["no_score"], cnt["ties"], cnt["used"]))
    out("model = planner NFL margin curve Phi(closing spread / %.1f); market = closing moneyline, de-vigged" % MARGIN_SD)
    out("FAITHFULNESS: not the live planner (needs live feeds and learned line tables); the base normal curve at its"
        " NFL width, no reshaping, no spread-price anchoring. Both sides read the same closing line.")
    res = evaluate(games, n_boot, seed)
    if not games:
        out("")
        out("VERDICT: INCONCLUSIVE - no scorable games.")
        return res
    out("")
    out("1. Scores on the same games (lower is better)")
    out("   %-22s %6s | %-15s | %-15s" % ("segment", "games", "model LL / Brier", "market LL / Brier"))
    for name, key in (("all", "all"), ("older %d%%" % round(OLDER_FRAC * 100), "older"),
                      ("newest %d%%" % round(100 - OLDER_FRAC * 100), "newest")):
        s = res[key]
        if s:
            out("   %-22s %6d | %.4f / %.4f | %.4f / %.4f" %
                (name, s["n"], s["ll_model"], s["br_model"], s["ll_market"], s["br_market"]))
    out("")
    out("2. Log-loss difference, model minus market (below zero = the model beats the market)")
    out("   all:         %s" % fmt_boot(res["boot_all"]))
    out("   older 70%%:   %s  [%d games, %s to %s]" % (fmt_boot(res["boot_older"]), res["n_older"],
                                                     games[0]["day"], games[res["n_older"] - 1]["day"]))
    if res["n_newest"]:
        out("   newest 30%%:  %s  [%d games, %s to %s]" % (fmt_boot(res["boot_newest"]), res["n_newest"],
                                                         games[res["n_older"]]["day"], games[-1]["day"]))
    out("")
    out("3. Calibration of each side (all games): bucket | n predicted / home won")
    cm, ck = calibration(games, "model"), {round(a, 2): (n, p, y) for a, _, n, p, y in calibration(games, "market")}
    for a, b, n, p, y in cm:
        k = ck.get(round(a, 2))
        out("   %2d-%3d%% | model %3d  %.2f / %.2f | market %s" %
            (a * 100, b * 100, n, p, y, "%3d  %.2f / %.2f" % k if k else "-"))
    out("")
    v = res["verdict"]
    why = {"PROVE": "the model's log loss is below the market's with the 90% interval entirely below zero on both "
                    "the older 70% and the newest 30%",
           "KILL": "the model is worse than the market on both the older 70% and the newest 30%",
           "INCONCLUSIVE": "the model did not clear the market with an interval below zero on both parts (or the sample "
                           "is below the minimum: %d games, %d per part)" % (MIN_GAMES, MIN_SEGMENT)}[v]
    out("VERDICT: %s - %s." % (v, why))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cache", default=str(CACHE_DEFAULT), help="cache folder (default %(default)s)")
    ap.add_argument("--games", help="nflverse games.csv (default <cache>/games.csv, downloaded if missing)")
    ap.add_argument("--boot", type=int, default=BOOT)
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args(argv)
    path = Path(a.games).expanduser() if a.games else Path(a.cache).expanduser() / "games.csv"
    if not path.exists():
        if a.games:
            raise SystemExit("games file not found: %s" % path)
        print("downloading the public nflverse games file once: %s" % GAMES_URL)
        fetch_games(path)
    games, cnt = load_games(path)
    report(games, cnt, a.boot, a.seed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
