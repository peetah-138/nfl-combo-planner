#!/usr/bin/env python3
"""Kalshi liquidity-incentive scan (profit research, shadow only). READ-ONLY: it makes public GET requests only (no login,
no key, no order, no cancel, no money movement), never imports the engine, and changes no live behavior. The optional
history file is opened through resting_bid_replay's private read-only copy (source opened with Path.as_uri() + mode=ro).

    python3 tools/incentive_scan.py [--db ~/combowatch/combo_history.db] [--size 100] [--top 15] [--max-markets 3000] [--json]

What it answers: Kalshi's liquidity incentive program pays members for resting orders, even unfilled. Is that worth
anything per dollar resting, compared with the maker fee and the price drift we measured on our own resting fills?

1. It asks Kalshi's public GET /incentive_programs (paged). If that works, each active program (market, target size, reward
   for a period) is scored. If it does not (error, empty, not public) the tool SAYS SO and falls back to a PROXY: open
   markets ranked by 24h volume and spread. The proxy has no reward numbers; it only shows where a quote would be busy.
2. For the top markets it reads the public order book and applies the published rule: reference price = walk down from the
   best bid until 1/5 of the target size is covered; orders at or better than the reference get full credit. We assume we
   post --size contracts (capped at the target) at the reference on BOTH sides, the pool is split half per side, and our
   share on a side = our size / (our size + the size already at or better than the reference).
3. Cost if a resting order fills = maker fee + the adverse drift seen after our real replayed fills (maker_drift_report).
   Output: reward in cents per dollar resting per day, and "fill room": the share of the resting size that could fill each
   day before the cost eats the reward.

ASSUMPTIONS (printed): period_reward is in 1/100 of a cent; the pool is split evenly across the two sides; the per-tick
discount for orders worse than the reference is ignored (we post AT the reference); the maker fee is the observed ratio from
our real resting fills if there are enough, else the taker formula (cautious: most Kalshi series charge makers nothing).

Output is cents, ratios and counts only: no account amount and no dollar balance. Market tickers are public. Three RESULT
lines at the end are for pasting back. Exit code 0 even when Kalshi is unreachable (the output says so); 2 if --db is unreadable.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
USER_AGENT = "incentive-scan/1.0 (read-only)"
REFERENCE_FRACTION = 5            # reference price: cover 1/5 of the target size walking down from the best bid
PAGE_LIMIT = 20                   # pages per listing, a hard cap on calls
PAUSE_S = 0.15                    # between order book reads
RENEWAL_CUTOFF = datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp()
MIN_DRIFT_FILLS = 20              # fewer replayed fills than this: drift is not used


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, HERE / fname)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("resting_bid_replay_for_incentive", "resting_bid_replay.py")


# ---------------------------------------------------------------- public REST (GET only)
class PublicApi:
    """GET-only client for Kalshi's public endpoints. get(path, params) returns parsed JSON or raises ApiError."""
    def __init__(self, base=KALSHI, timeout=20, sleep=time.sleep):
        self.base, self.timeout, self.sleep = base, timeout, sleep

    def get(self, path, params=None):
        url = self.base + path + ("?" + urllib.parse.urlencode(params) if params else "")
        for attempt in range(2):
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, method="GET")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:   # nosec: fixed https base, GET only
                    return json.loads(r.read().decode("utf-8", "replace"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt == 0:
                    self.sleep(2)
                    continue
                raise ApiError(f"HTTP {e.code}")
            except (urllib.error.URLError, OSError, ValueError) as e:
                raise ApiError(type(e).__name__)
        raise ApiError("rate limited")


class ApiError(Exception):
    pass


def paged(api, path, key, params, cap=PAGE_LIMIT):
    out, cursor = [], None
    for _ in range(cap):
        p = dict(params)
        if cursor:
            p["cursor"] = cursor
        data = api.get(path, p)
        if not isinstance(data, dict):
            raise ApiError("unexpected response")
        out += data.get(key) or []
        cursor = data.get("cursor")
        if not cursor:
            break
    return out


# ---------------------------------------------------------------- parsing (tolerant of cents and dollar-string shapes)
def num(d, *names):
    for n in names:
        v = d.get(n)
        if v is None or v == "":
            continue
        try:
            return float(v)
        except (TypeError, ValueError):
            continue
    return None


def price_cents(d, cents_name, dollars_name):
    c = num(d, cents_name)
    if c is not None:
        return c
    v = num(d, dollars_name)
    return None if v is None else v * 100


def ts_of(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def parse_levels(raw, dollars):
    """[(price in cents, qty)] best bid first. raw: [[cents, qty], ...] or, for dollar books, [["0.5600", "300.00"], ...]."""
    out = []
    for lv in raw or []:
        try:
            p, q = float(lv[0]), float(lv[1])
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        out.append((round(p * 100, 4) if dollars else p, q))
    return sorted(out, key=lambda x: -x[0])


def parse_book(data):
    """(yes bids, no bids), each [(cents, qty)] best first. Empty lists when the book has no usable shape."""
    ob = (data or {}).get("orderbook") or {}
    fp = (data or {}).get("orderbook_fp") or {}
    if ob.get("yes") is not None or ob.get("no") is not None:
        return parse_levels(ob.get("yes"), False), parse_levels(ob.get("no"), False)
    return parse_levels(fp.get("yes_dollars"), True), parse_levels(fp.get("no_dollars"), True)


def reference_price(levels, target):
    """Walk down from the best bid until 1/5 of the target size is covered. (price cents, size at or better than it)."""
    need = max(target / REFERENCE_FRACTION, 1.0)
    got = 0.0
    for p, q in levels:
        got += q
        if got >= need:
            ref = p
            return ref, sum(qq for pp, qq in levels if pp >= ref)
    return None, 0.0     # the book never reaches 1/5 of the target: the program has no reference price right now


def parse_program(p, now):
    """Normalised dict for one program row, or None when it is not an active liquidity program with a reward."""
    kind = str(p.get("incentive_type") or p.get("type") or "liquidity").lower()
    ticker = p.get("market_ticker") or p.get("ticker")
    reward = num(p, "period_reward")
    reward_c = reward / 100 if reward is not None else (num(p, "period_reward_dollars") or 0) * 100
    start, end = ts_of(p.get("start_date")), ts_of(p.get("end_date"))
    if kind != "liquidity" or not ticker or reward_c <= 0:
        return None
    if end is not None and end < now:
        return None
    secs = (end - start) if (start is not None and end is not None and end > start) else 86400.0
    return {"ticker": ticker, "target": num(p, "target_size", "target") or 0.0, "reward_c_period": reward_c,
            "reward_c_day": reward_c * 86400.0 / secs, "ends": end}


# ---------------------------------------------------------------- scoring
def fee_cents(price_c, ratio):
    p = min(max(price_c / 100.0, 0.0), 1.0)
    return 100 * ratio * R.FEE_RATE * p * (1 - p)


def score_program(prog, book, size, ratio, adverse_c):
    """Reward economics for one program on both sides, or {'why': reason} when it cannot be scored."""
    yes, no = parse_book(book)
    target = prog["target"]
    if target <= 0:
        return {"why": "no target size"}
    mine = min(float(size), target)
    sides, capital, reward, cost_per_fill = [], 0.0, 0.0, 0.0
    for levels in (yes, no):
        ref, comp = reference_price(levels, target)
        if ref is None:
            return {"why": "book too thin for a reference price"}
        share = mine / (mine + comp)
        sides.append({"ref": ref, "ahead": comp, "share": share})
        reward += prog["reward_c_day"] * 0.5 * share
        capital += mine * ref / 100.0            # dollars resting on this side
        cost_per_fill += fee_cents(ref, ratio) + adverse_c
    cost_per_fill /= 2.0
    per_dollar = reward / capital if capital > 0 else None
    reward_per_contract = reward / (2 * mine)
    room = 100 * reward_per_contract / cost_per_fill if cost_per_fill > 0 else None
    return {"size": mine, "share_yes": round(sides[0]["share"], 3), "share_no": round(sides[1]["share"], 3),
            "ref_yes": sides[0]["ref"], "ref_no": sides[1]["ref"], "reward_c_day": round(reward, 2),
            "reward_c_per_dollar_day": round(per_dollar, 2) if per_dollar is not None else None,
            "cost_c_per_fill": round(cost_per_fill, 3),
            "fill_room_pct": None if room is None else round(room, 1)}


def proxy_rank(markets):
    """No incentive data: rank open markets by 24h volume per cent of spread. Returns rows best first."""
    rows = []
    for m in markets:
        bid = price_cents(m, "yes_bid", "yes_bid_dollars")
        ask = price_cents(m, "yes_ask", "yes_ask_dollars")
        vol = num(m, "volume_24h", "volume_24h_fp") or 0.0
        oi = num(m, "open_interest", "open_interest_fp") or 0.0
        if bid is None or ask is None or ask <= bid or not m.get("ticker"):
            continue
        spread = ask - bid
        rows.append({"ticker": m["ticker"], "bid": bid, "ask": ask, "spread_c": round(spread, 1), "vol24h": vol,
                     "open_interest": oi, "proxy": round(vol / spread, 1)})
    return sorted(rows, key=lambda r: -r["proxy"])


def history_cost(db_path):
    """(drift cents per fill adverse part, fee ratio, notes). Uses the private read-only copy and maker_drift_report."""
    notes = []
    try:
        db, cleanup, _ = R.open_copy(db_path)
    except (FileNotFoundError, R.sqlite3.Error) as e:
        return None, None, None, "cannot open the history file: " + str(e)
    try:
        fee = R.resting_fee(db)
    finally:
        cleanup()
    ratio = fee.get("ratio_to_taker")
    drift = _load("maker_drift_for_incentive", "maker_drift_report.py")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code, summ = drift.run(db_path, boot=200)
    h15 = (summ.get("overall") or {}).get("15m") or {}
    n = (summ.get("overall") or {}).get("n_filled") or 0
    d = h15.get("mean_drift_cents")
    if d is None or n < MIN_DRIFT_FILLS:
        notes.append(f"only {n} replayed resting fills (need {MIN_DRIFT_FILLS}): adverse drift NOT used (assumed 0)")
        return None, ratio, n, "; ".join(notes)
    return max(0.0, -d), ratio, n, f"adverse 15-minute drift {max(0.0, -d):.2f}c per fill from {n} replayed fills"


# ---------------------------------------------------------------- run
def run(api, db_path=None, size=100, top=15, max_markets=3000, now=None, out=None, pause=PAUSE_S):
    """(exit code, summary). Prints the table, assumptions and three RESULT lines."""
    now = time.time() if now is None else now
    summary = {"api": {}, "assumptions": []}
    adverse, ratio, hist_n, hist_note = 0.0, None, None, "no --db: adverse drift assumed 0, maker fee assumed same as taker"
    if db_path:
        adverse_h, ratio, hist_n, hist_note = history_cost(db_path)
        if hist_n is None and adverse_h is None and ratio is None and "cannot open" in hist_note:
            print("incentive_scan: " + hist_note)
            return 2, {}
        adverse = adverse_h or 0.0
    ratio_used = 1.0 if ratio is None else ratio
    summary["assumptions"] = [
        "period_reward is read as 1/100 of a cent (verify on a market page)",
        "pool split evenly across the two sides; per-tick discount ignored (we post AT the reference price)",
        f"we rest {size} contracts (capped at the target) on both sides",
        "maker fee: " + (f"observed ratio {ratio_used} of the taker formula on real resting fills" if ratio is not None else
                         "ASSUMED same as the taker formula (cautious; most series charge makers nothing)"),
        "history: " + hist_note]

    programs, why = [], None
    try:
        try:
            raw = paged(api, "/incentive_programs", "incentive_programs", {"status": "active", "type": "liquidity", "limit": 1000})
        except ApiError:
            raw = paged(api, "/incentive_programs", "incentive_programs", {})
        programs = [p for p in (parse_program(r, now) for r in raw) if p]
        public = "yes" if raw else "empty"
        if not programs:
            why = "the endpoint answered but listed no active liquidity program"
    except ApiError as e:
        public, why = "no", f"{e} from GET /incentive_programs (not public, moved, or Kalshi unreachable)"
    summary["api"] = {"incentive_programs_public": public, "active_liquidity_programs": len(programs), "note": why}
    past = sum(1 for p in programs if p["ends"] is not None and p["ends"] >= RENEWAL_CUTOFF)
    rows, scanned, mode = [], 0, "incentive"
    if programs:
        programs.sort(key=lambda p: -p["reward_c_day"])
        for i, prog in enumerate(programs[:max(top, 1)]):
            try:
                if i:
                    time.sleep(pause)
                book = api.get(f"/markets/{urllib.parse.quote(prog['ticker'], safe='')}/orderbook", {"depth": 50})
            except ApiError as e:
                rows.append({"ticker": prog["ticker"], "why": f"order book: {e}"})
                continue
            scanned += 1
            rows.append({"ticker": prog["ticker"], "pool_c_day": round(prog["reward_c_day"], 1), "target": prog["target"],
                         **score_program(prog, book, size, ratio_used, adverse)})
        rows.sort(key=lambda r: -(r.get("reward_c_per_dollar_day") or -1))
    else:
        mode = "proxy"
        try:
            ms = paged(api, "/markets", "markets", {"status": "open", "limit": 1000}, cap=max(1, max_markets // 1000))
            scanned = len(ms)
            rows = proxy_rank(ms)[:max(top, 1)]
        except ApiError as e:
            summary["api"]["markets_error"] = str(e)
    summary["mode"], summary["rows"] = mode, rows
    scored = [r for r in rows if r.get("reward_c_per_dollar_day") is not None]
    clearing = sum(1 for r in scored if (r.get("fill_room_pct") or 0) >= 100)
    thin = sum(1 for r in scored if min(r["share_yes"], r["share_no"]) >= 0.5)
    if mode == "incentive" and scored:
        verdict = "WORTH_A_LOOK" if clearing else "NOT_WORTH_IT_AS_MODELLED"
    elif mode == "proxy" and rows:
        verdict = "PROXY_ONLY_NO_REWARD_DATA"
    else:
        verdict = "INCONCLUSIVE"
    summary["verdict"] = verdict
    lines = render(summary, mode)
    lines += [
        f"RESULT incentive_api: public={public} active_programs={len(programs)} renewed_past_2027_01_01={past} markets_scanned={scanned}",
        f"RESULT incentive_scored: ranked={len(rows)} scored={len(scored)} fill_room_at_least_100pct={clearing} thin_competition={thin}"
        f" history_fills={hist_n if hist_n is not None else 'none'}",
        f"RESULT incentive_verdict: {verdict}"]
    text = "\n".join(lines)
    print(text)
    if out:
        Path(out).write_text(text + "\n")
    return 0, summary


def render(summary, mode):
    api = summary["api"]
    L = ["Kalshi incentive scan (read-only, public data, no orders)", ""]
    L.append(f"Incentive endpoint public: {api['incentive_programs_public']}; active liquidity programs: {api['active_liquidity_programs']}"
             + (f" ({api['note']})" if api.get("note") else ""))
    if mode == "proxy":
        L.append("NO public incentive field was usable, so this is a PROXY ranking (volume per cent of spread). It shows where a quote would be")
        L.append("busy, NOT what a reward would pay. Pool sizes appear only on each market page on kalshi.com.")
        L += ["", f"{'ticker':44} {'bid':>5} {'ask':>5} {'spr':>5} {'vol24h':>9} {'proxy':>8}"]
        for r in summary["rows"]:
            L.append(f"{r['ticker'][:44]:44} {r['bid']:5.0f} {r['ask']:5.0f} {r['spread_c']:5.1f} {r['vol24h']:9.0f} {r['proxy']:8.1f}")
    else:
        L += ["", f"{'ticker':36} {'pool c/d':>8} {'target':>7} {'shY':>5} {'shN':>5} {'rwd c/d':>8} {'c/dlr/day':>8} {'cost c/fill':>11} {'fill room %':>11}"]
        for r in summary["rows"]:
            if r.get("why"):
                L.append(f"{r['ticker'][:36]:36} not scored: {r['why']}")
                continue
            L.append(f"{r['ticker'][:36]:36} {r['pool_c_day']:8.1f} {r['target']:7.0f} {r['share_yes']:5.2f} {r['share_no']:5.2f} "
                     f"{r['reward_c_day']:8.2f} {r['reward_c_per_dollar_day']:8.2f} {r['cost_c_per_fill']:11.2f} "
                     f"{'n/a' if r['fill_room_pct'] is None else format(r['fill_room_pct'], '.0f'):>11}")
        L.append("fill room % = how much of the resting size could fill each day before fee + adverse drift eat the reward (100+ = reward covers it).")
    L += ["", "Assumptions:"] + ["  - " + a for a in summary["assumptions"]]
    return L + [""]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=None, help="history file (a copy of combo_history.db) for the fee ratio and adverse drift")
    ap.add_argument("--size", type=int, default=100, help="contracts we would rest per side (default 100)")
    ap.add_argument("--top", type=int, default=15, help="markets to read order books for (default 15)")
    ap.add_argument("--max-markets", type=int, default=3000, help="proxy mode: open markets to read (default 3000)")
    ap.add_argument("--out", default=None, help="also write the report to this file")
    ap.add_argument("--json", action="store_true", help="also print the summary as JSON")
    a = ap.parse_args(argv)
    code, summ = run(PublicApi(), a.db, a.size, a.top, a.max_markets, out=a.out)
    if a.json and summ:
        print(json.dumps(summ, indent=2, default=str))
    return code


if __name__ == "__main__":
    sys.exit(main())
