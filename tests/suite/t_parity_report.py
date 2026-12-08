# CHECK: group=engine
# tools/parity_report.py (offline parity locks between Kalshi's "above" ladders and range brackets, measure only) on canned data with
# hand-worked numbers: the taker fee, the strike edges, the four lock shapes (ladder_mono, twin, bracket_diff, range_sum) with every
# leg's fee, the executable-book rule (two-sided, size >= 1), break episodes and persistence, the day-clustered bootstrap, the H1
# verdict logic, the sqlite store (outside the repo only), the network allowlist (Kalshi public market list only, redirects too), the
# retry / budget / duration rules and a clean recording on faked data. Each rule also has a mutant that must be caught. No network.
import os, json, math, tempfile, importlib.util, traceback, urllib.error, urllib.request, urllib.parse, email.message
from datetime import datetime, timezone
from pathlib import Path
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("T", os.path.join(REPO, "tools", "parity_report.py"))
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
near = lambda a, b, t=1e-6: abs(a - b) < t
TMP = Path(tempfile.mkdtemp())
UTC = timezone.utc
ep = lambda y, mo, d, h=0, mi=0: int(datetime(y, mo, d, h, mi, tzinfo=UTC).timestamp())


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def swap(name, new):
    """Replace a module function; returns the real one so the caller can put it back."""
    real = getattr(T, name)
    setattr(T, name, new)
    return real


def mk(role, ticker, lo, hi, bid, ask, bsz=5.0, asz=5.0, event="E1", family="BTC"):
    """A snapshot row straight from numbers (cents)."""
    return dict(family=family, role=role, event=event, ticker=ticker, stype="x", floor=None, cap=None, lo=lo, hi=hi, bid_c=float(bid), ask_c=float(ask),
                bsz=bsz, asz=asz, close="2026-12-08T22:00:00Z")


def math_checks():
    ok("fee 50c = 1.75c per 100 (0.0175 dollars)", near(T.fee(0.5), 0.0175), T.fee(0.5))
    ok("fee 90c = 0.63c, zero at 0 and 1", near(T.fee(0.9), 0.0063) and T.fee(0.0) == 0 and T.fee(1.0) == 0)
    real = swap("fee", lambda p: 0.0)
    ok("mutant: a zero fee is caught (the 50c fee would not be 1.75c)", not near(T.fee(0.5), 0.0175))
    T.fee = real
    ok("snap: 57750.0099 -> 57750, 7749.9999+0.01 -> 7750, 0.62 stays", T.snap(57749.99 + 0.01) == 57750.0 and T.snap(7749.9999 + 0.01) == 7750.0 and T.snap(0.62) == 0.62)
    I = T.interval
    ok("'greater' 57749.99 means 57750 and up; 7749.9999 means 7750 and up", I("greater", 57749.99, None) == (57750.0, None) and I("greater", 7749.9999, None) == (7750.0, None))
    ok("'greater_or_equal' 7075 means 7075 and up", I("greater_or_equal", 7075, None) == (7075.0, None))
    ok("'less' cap 7050 means below 7050; 'less_or_equal' 7049.99 means below 7050", I("less", None, 7050) == (None, 7050.0) and I("less_or_equal", None, 7049.99) == (None, 7050.0))
    ok("'between' 57500..57749.99 is [57500, 57750), exactly the rung edges above 57499.99 and 57749.99",
       I("between", 57500, 57749.99) == (57500.0, 57750.0) and I("greater", 57499.99, None)[0] == 57500.0 and I("greater", 57749.99, None)[0] == 57750.0)
    ok("unreadable strikes give None", I("custom", 1, 2) is None and I("between", 5, 4) is None and I("greater", None, None) is None and I(None, None, None) is None)
    ok("event suffix: both families share it", T.event_suffix("KXBTCD-26DEC0817") == "26DEC0817" == T.event_suffix("KXBTC-26DEC0817") and T.event_suffix("KXBTCD") is None)
    m = T.parse_market({"ticker": "KXBTC-26DEC0817-B57625", "event_ticker": "KXBTC-26DEC0817", "strike_type": "between", "floor_strike": 57500, "cap_strike": 57749.99,
                        "yes_bid_dollars": "0.0100", "yes_ask_dollars": "0.0300", "yes_bid_size_fp": "12.00", "yes_ask_size_fp": "3.00", "close_time": "2026-12-08T22:00:00Z"}, "BTC", "range")
    ok("parse_market: cents, sizes, interval and suffix", m and m["bid_c"] == 1.0 and m["ask_c"] == 3.0 and m["bsz"] == 12.0 and m["asz"] == 3.0 and (m["lo"], m["hi"]) == (57500.0, 57750.0) and m["event"] == "26DEC0817", m)
    ok("a market with no quote at all (bid 0, ask 100) or an unreadable strike is dropped",
       T.parse_market({"ticker": "A-1", "event_ticker": "A-1", "strike_type": "greater", "floor_strike": 1, "yes_bid_dollars": "0.0000", "yes_ask_dollars": "1.0000"}, "BTC", "ladder") is None
       and T.parse_market({"ticker": "A-1", "event_ticker": "A-1", "strike_type": "weird", "yes_bid_dollars": "0.5", "yes_ask_dollars": "0.6"}, "BTC", "ladder") is None)


def book_checks():
    good = mk("ladder", "L", 100, None, 40, 42)
    ok("two-sided book with size 5 on both sides is tradable", T.tradable(good))
    ok("no bid, no ask (100) or a size under 1 on either side is not tradable",
       not T.tradable(mk("ladder", "L", 100, None, 0, 42)) and not T.tradable(mk("ladder", "L", 100, None, 40, 100)) and not T.tradable(mk("ladder", "L", 100, None, 40, 42, bsz=0.5))
       and not T.tradable(mk("ladder", "L", 100, None, 40, 42, asz=0.0)) and T.tradable(mk("ladder", "L", 100, None, 40, 42, bsz=1.0, asz=1.0)))
    ok("prices: YES at the ask (42), NO at 100 - bid (60)", T.leg_price(good, "Y", True) == 42.0 and T.leg_price(good, "N", True) == 60.0)
    thin = mk("ladder", "L", 100, None, 40, 42, asz=0.0)
    ok("strict refuses a thin market, loose still prices it", T.leg_price(thin, "Y", True) is None and T.leg_price(thin, "Y", False) == 42.0)
    ok("no ask below 100 means no YES price; no bid above 0 means no NO price even loose", T.leg_price(mk("ladder", "L", 100, None, 40, 100), "Y", False) is None and T.leg_price(mk("ladder", "L", 100, None, 0, 42), "N", False) is None)


def lock_checks():
    a, b = mk("ladder", "LA", 100, None, 38, 40), mk("ladder", "LB", 110, None, 50, 52)
    locks = T.find_locks([a, b], True)
    ok("ladder_mono: bid above the lower strike's ask is a lock: buy YES 40 + NO 50 = 90 for at least 100 -> gross 10", len(locks) == 1 and locks[0]["kind"] == "ladder_mono" and near(locks[0]["gross_c"], 10.0), locks)
    want_fee = 100 * (0.07 * 0.4 * 0.6 + 0.07 * 0.5 * 0.5)
    ok("ladder_mono fee counts both legs: 1.68 + 1.75 = 3.43, net 6.57", near(locks[0]["fee_c"], want_fee) and near(want_fee, 3.43) and near(locks[0]["net_c"], 6.57), locks[0])
    ok("no lock when the higher strike's bid is at or under the lower strike's ask", T.find_locks([a, mk("ladder", "LB", 110, None, 40, 52)], True) == [] and T.find_locks([a, mk("ladder", "LB", 110, None, 30, 52)], True) == [])
    ok("a ladder lock key carries the family, event, kind and the legs", locks[0]["key"] == ("BTC", "E1", "ladder_mono", (("LA", "Y"), ("LB", "N"))), locks[0]["key"])
    # twin: "or above" tail vs the rung at the same edge
    tail, rung = mk("range", "RT", 100, None, 30, 32), mk("ladder", "LA", 100, None, 36, 38)
    tw = [x for x in T.find_locks([tail, rung], True) if x["kind"] == "twin"]
    ok("twin above-tail: YES range 32 + NO rung 64 = 96 for exactly 100 -> gross 4, net 0.864", len(tw) == 1 and near(tw[0]["gross_c"], 4.0) and near(tw[0]["net_c"], 4.0 - 100 * (0.07 * 0.32 * 0.68 + 0.07 * 0.64 * 0.36)), tw)
    ok("twin legs: YES on the range tail, NO on the rung", tw[0]["key"][3] == (("RT", "Y"), ("LA", "N")))
    below = mk("range", "RB", None, 100, 60, 62)                              # "below 100" is the complement of the rung at 100
    tw2 = [x for x in T.find_locks([below, mk("ladder", "LA", 100, None, 30, 36)], True) if x["kind"] == "twin" and x["key"][3][0][1] == "Y"]
    ok("twin below-tail: YES below 62 + YES rung 36 = 98 for exactly 100 -> gross 2", len(tw2) == 1 and near(tw2[0]["gross_c"], 2.0), tw2)
    tw3 = [x for x in T.find_locks([mk("range", "RB", None, 100, 70, 72), mk("ladder", "LA", 100, None, 80, 82)], True) if x["kind"] == "twin" and x["key"][3][0][1] == "N"]
    ok("twin below-tail, NO side: NO 30 + NO 20 = 50 for exactly 100 (one of the two complementary NOs wins) -> gross 50, never 150", len(tw3) == 1 and near(tw3[0]["gross_c"], 50.0), tw3)
    # bracket_diff
    br = mk("range", "RX", 100, 110, 18, 20)
    lb = mk("ladder", "LB", 110, None, 28, 30)
    la = mk("ladder", "LA", 100, None, 56, 58)
    bd = [x for x in T.find_locks([br, lb, la], True) if x["kind"] == "bracket_diff"]
    f3 = 100 * (0.07 * 0.2 * 0.8 + 0.07 * 0.3 * 0.7 + 0.07 * 0.44 * 0.56)
    ok("bracket_diff buy: YES bracket 20 + YES above-110 30 + NO above-100 44 = 94 for exactly 100 -> gross 6", len(bd) == 1 and near(bd[0]["gross_c"], 6.0) and bd[0]["legs"] == 3, bd)
    ok("bracket_diff fee counts ALL THREE legs: 1.12 + 1.47 + 1.7248 = 4.3148, net 1.6852", near(bd[0]["fee_c"], f3) and near(f3, 4.3148) and near(bd[0]["net_c"], 100 - 94 - f3), bd[0])
    real = swap("fee", lambda p: 0.0 if p < 0.25 else 0.07 * p * (1 - p))
    wrong = T.find_locks([br, lb, la], True)
    T.fee = real
    ok("mutant: a fee that skips a leg (the 20c YES) changes the bracket_diff fee (caught)", not near([x for x in wrong if x["kind"] == "bracket_diff"][0]["fee_c"], f3))
    sell = [x for x in T.find_locks([mk("range", "RX", 100, 110, 60, 62), mk("ladder", "LB", 110, None, 70, 72), mk("ladder", "LA", 100, None, 0.5, 44)], True) if x["kind"] == "bracket_diff"]
    ok("bracket_diff mirror: NO 40 + NO 30 + YES above-100 44 = 114 for exactly 200 -> gross 86 (tradable books only)", len(sell) == 1 and sell[0]["key"][3][0][1] == "N" and near(sell[0]["gross_c"], 86.0), sell)
    far = [x for x in T.find_locks([br, mk("ladder", "LB", 120, None, 28, 30), la], True) if x["kind"] == "bracket_diff"]
    ok("a bracket whose upper edge has no rung gives no bracket_diff", far == [])
    # range_sum
    chain = [mk("range", "R1", None, 100, 28, 30), mk("range", "R2", 100, 110, 28, 30), mk("range", "R3", 110, None, 28, 30)]
    rs = [x for x in T.find_locks(chain, True) if x["kind"] == "range_sum"]
    ok("range_sum all YES: 30 x 3 = 90 for exactly 100 -> gross 10, fee 3 x 1.47 = 4.41, net 5.59", len(rs) == 1 and rs[0]["legs"] == 3 and near(rs[0]["gross_c"], 10.0) and near(rs[0]["net_c"], 5.59), rs)
    ok("range_sum all NO is checked too: bids of 60 give cost 3 x 40 = 120 against 200 -> gross 80",
       any(near(x["gross_c"], 80.0) for x in T.find_locks([mk("range", "R1", None, 100, 60, 62), mk("range", "R2", 100, 110, 60, 62), mk("range", "R3", 110, None, 60, 62)], True) if x["kind"] == "range_sum"))
    ok("a chain with a hole (100..110 missing) or no open tail is not a partition: no range_sum",
       [x for x in T.find_locks([chain[0], chain[2]], True) if x["kind"] == "range_sum"] == [] and [x for x in T.find_locks(chain[:2], True) if x["kind"] == "range_sum"] == [])
    # executable book rule
    thin_leg = [a, mk("ladder", "LB", 110, None, 50, 52, bsz=0.5)]
    ok("a leg with size under 1 on the bid is not executable: strict finds nothing, loose finds the paper lock", T.find_locks(thin_leg, True) == [] and len(T.find_locks(thin_leg, False)) == 1)
    one_sided = [a, mk("ladder", "LB", 110, None, 50, 100)]
    ok("a one-sided book (no ask) is not executable", T.find_locks(one_sided, True) == [])
    real = swap("tradable", lambda m: True)
    leak = T.find_locks(thin_leg, True)
    T.tradable = real
    ok("mutant: skipping the book rule lets the thin lock through strict mode (caught)", len(leak) == 1 and T.find_locks(thin_leg, True) == [])
    ex, paper = T.round_breaks(thin_leg)
    ok("round_breaks: the thin lock is a paper break, not an executable one", ex == {} and len(paper) == 1)
    ex2, paper2 = T.round_breaks([a, b])
    ok("round_breaks: a net-positive executable lock is a break; a gross-positive lock inside the fees is not",
       len(ex2) == 1 and paper2 == {} and T.round_breaks([mk("ladder", "LA", 100, None, 49, 50), mk("ladder", "LB", 110, None, 51, 53)])[0] == {})
    ok("two events are never mixed: the same rows under two events give one lock each", len(T.round_breaks([a, b, dict(a, event="E2", ticker="LA2"), dict(b, event="E2", ticker="LB2")])[0]) == 2)


def rows_round(brk, family="BTC", net_hi=True):
    """Rows of one event with (brk) or without a ladder_mono break: lower rung ask 40, higher rung bid 50 (break, net 6.57) or 40 (none)."""
    return [mk("ladder", "LA", 100, None, 38, 40, family=family), mk("ladder", "LB", 110, None, 50 if brk else 40, 52, family=family)]


def rounds_from(pattern, step=300, start=ep(2026, 1, 1), family="BTC"):
    return [(i + 1, start + i * step, {family: rows_round(b, family)}) for i, b in enumerate(pattern)]


def episode_checks():
    eps, st = T.episodes(rounds_from([1, 1, 0, 1, 0, 1]))
    ok("episodes: break in rounds 1-2 persists (one episode), a new break in round 4 is gone in round 5, the last round's break is censored",
       len(eps) == 2 and [e["persisted"] for e in eps] == [True, False] and st["censored"] == 1, ([(e["persisted"], e["captured_c"]) for e in eps], st))
    ok("captured net = the NEXT round's net (6.57) when it persisted, 0 when it did not", near(eps[0]["captured_c"], 6.57) and eps[1]["captured_c"] == 0.0 and near(eps[0]["first_net_c"], 6.57))
    ok("lasted: a two-round break lasted 300 s; a one-round break 0 s (less than an interval)", eps[0]["dur_s"] == 300 and eps[1]["dur_s"] == 0 and eps[0]["polls"] == 2)
    eps3, _ = T.episodes(rounds_from([1, 1, 1, 1, 0]))
    ok("a break that lasts four rounds is ONE episode (first sighting only), lasted 900 s", len(eps3) == 1 and eps3[0]["dur_s"] == 900 and eps3[0]["polls"] == 4 and eps3[0]["persisted"], eps3)
    gap = rounds_from([1, 1])
    gap[1] = (2, gap[1][1] + 5000, gap[1][2])
    e4, s4 = T.episodes(gap)
    ok("rounds further apart than the max gap are not consecutive: both sightings censored, no episode in the sample", e4 == [] and s4["censored"] == 2, (e4, s4))
    miss = rounds_from([1, 1])
    miss[1] = (2, miss[1][1], {})
    e5, s5 = T.episodes(miss)
    ok("the family missing from the next round (data source down) is censored, not counted as a break that vanished", e5 == [] and s5["censored"] == 1)
    empty = rounds_from([1, 1])
    empty[1] = (2, empty[1][1], {"BTC": []})
    e6, _ = T.episodes(empty)
    ok("the family present with nothing listed IS a vanished break (persisted False, captured 0)", len(e6) == 1 and not e6[0]["persisted"] and e6[0]["captured_c"] == 0.0)
    two = [(1, ep(2026, 1, 1), {"BTC": rows_round(1, "BTC"), "ETH": rows_round(1, "ETH")}), (2, ep(2026, 1, 1) + 300, {"BTC": rows_round(1, "BTC"), "ETH": rows_round(0, "ETH")})]
    e7, _ = T.episodes(two)
    ok("families are tracked separately: BTC persists, ETH does not", {e["family"]: e["persisted"] for e in e7} == {"BTC": True, "ETH": False}, e7)
    # paper sightings
    thin = [(1, ep(2026, 1, 1), {"BTC": [mk("ladder", "LA", 100, None, 38, 40), mk("ladder", "LB", 110, None, 50, 52, bsz=0.0)]})]
    _, s8 = T.episodes(thin)
    ok("a thin-book break is a paper sighting, never an episode", s8["paper_sightings"] == 1 and s8["sightings"] == 0)
    # mutant: counting every sighting (not just first sightings) as an episode inflates the sample
    eps_all = len(T.episodes(rounds_from([1, 1, 1, 1, 1, 0]))[0])
    ok("a five-round break counts once (mutant that counted every sighting would give 5)", eps_all == 1)
    days = T.observed_days(rounds_from([1] * 12) + rounds_from([1] * 11, start=ep(2026, 1, 2)))
    ok("observed days need at least 12 rounds: 12 counts, 11 does not", days == 1, days)


def synth(n_days, pattern, step=300):
    rounds, rid = [], 0
    for d in range(n_days):
        for k, b in enumerate(pattern):
            rid += 1
            rounds.append((rid, ep(2026, 1, 1) + d * 86400 + k * step, {"BTC": rows_round(b)}))
    return rounds


def verdict_checks():
    V = T.verdict
    ok("PROVE: 14 days, 50 episodes, 30 persisted, lower bound above 0", V(14, 168, 50, 30, 0.5) == "PROVE")
    ok("a lower bound at or under 0 is not PROVE", V(30, 400, 90, 60, 0.0) == "INCONCLUSIVE" and V(30, 400, 90, 60, -1.0) == "INCONCLUSIVE")
    ok("13 days, 49 episodes or 29 persisted: INCONCLUSIVE even with a great bound", V(13, 400, 90, 60, 5.0) == "INCONCLUSIVE" and V(30, 400, 49, 60, 5.0) == "INCONCLUSIVE" and V(30, 400, 90, 29, 5.0) == "INCONCLUSIVE")
    ok("KILL: 14 days, 200 rounds and fewer than 5 persisted", V(14, 200, 3, 0, -math.inf) == "KILL" and V(14, 200, 80, 4, -1.0) == "KILL")
    ok("5 persisted is not a KILL; 199 rounds is not a KILL; short days is not a KILL", V(14, 200, 80, 5, -1.0) == "INCONCLUSIVE" and V(14, 199, 3, 0, -1.0) == "INCONCLUSIVE" and V(13, 500, 3, 0, -1.0) == "INCONCLUSIVE")
    ok("an incomplete recording never PROVEs or KILLs", V(30, 400, 90, 60, 5.0, True) == "INCONCLUSIVE" and V(30, 400, 3, 0, -1.0, True) == "INCONCLUSIVE")
    cl = {f"d{i}": [1.0, 1.0, 1.0, 1.0] for i in range(10)}
    cl.update({f"e{i}": [-1.0, -1.0, -1.0, -1.0] for i in range(10)})
    m, lo, hi = T.day_bootstrap(cl, "k", 1000)
    ok("bootstrap mean is the pooled mean, its range brackets it and is deterministic", near(m, 0.0) and lo < 0 < hi and T.day_bootstrap(cl, "k", 1000) == (m, lo, hi))
    ok("one day only: infinite range; no data: None", T.day_bootstrap({"d": [1.0, 2.0]}, "k", 100)[1:] == (-math.inf, math.inf) and T.day_bootstrap({}, "k", 100) is None)
    pat = [1, 1, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0]                                 # four persisting breaks a day, 12 rounds
    win = T.analyse(synth(16, pat), boot=300)
    ok("16 days x 4 breaks that all persist at 6.57c: PROVE", win["verdict"] == "PROVE" and win["all"]["n"] == 64 and win["all"]["persisted"] == 64 and win["days"] == 16 and near(win["all"]["mean_c"], 6.57), (win["verdict"], win["all"], win["lo"]))
    lose = T.analyse(synth(18, [1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0]), boot=300)
    ok("18 days (216 rounds) of breaks that never survive one interval: KILL", lose["verdict"] == "KILL" and lose["all"]["n"] == 72 and lose["all"]["persisted"] == 0, (lose["verdict"], lose["all"]))
    short = T.analyse(synth(5, pat), boot=300)
    ok("5 days of the same persisting breaks: INCONCLUSIVE (too few days)", short["verdict"] == "INCONCLUSIVE" and short["days"] == 5)
    ok("incomplete flag forces INCONCLUSIVE", T.analyse(synth(16, pat), boot=300, incomplete=True)["verdict"] == "INCONCLUSIVE")
    real = swap("verdict", lambda days, nr, n, p, lo, incomplete=False: "PROVE" if days >= 14 and n >= 50 else "INCONCLUSIVE")
    bad = T.analyse(synth(16, [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0]), boot=300)
    T.verdict = real
    ok("mutant: a verdict that skips the persisted and lower-bound tests would PROVE locks that never persist (caught)", bad["verdict"] == "PROVE" and T.analyse(synth(16, [1, 0, 1, 0, 1, 0, 1, 0, 1, 0, 1, 0]), boot=300)["verdict"] != "PROVE")
    txt = T.render(win, dict(rows=10, first=1, last=192))
    last = txt.splitlines()[-1]
    ok("last line is a RESULT: line with verdict, episodes, persisted, days, rounds, p5/p95, complete", last.startswith("RESULT: parity verdict=PROVE episodes=64 persisted=64 days=16 rounds=192 ") and " p5_c=" in last and " p95_c=" in last and last.endswith("complete=yes"), last)
    ok("report names the gate, H1 and H2, executable rule, cents only, no dollar sign", "14 observed days" in txt and "H1 (pre-registered)" in txt and "H2 (counter)" in txt and "Only H1 gets a verdict" in txt and "size >= 1" in txt and "$" not in txt)
    ok("report has no failure-word lines and one count line per lock kind and family", "FAIL" not in txt.upper() and sum(ln.startswith("COUNT kind=") for ln in txt.splitlines()) == 4 and sum(ln.startswith("COUNT family=") for ln in txt.splitlines()) == 4)
    ok("incomplete recordings say INCOMPLETE and end complete=no", T.render(T.analyse(synth(2, pat), boot=100, incomplete=True)).splitlines()[-1].endswith("complete=no") and "INCOMPLETE" in T.render(T.analyse(synth(2, pat), boot=100, incomplete=True)))


def store_checks():
    p = TMP / "db" / "p.sqlite"
    con = T.open_db(str(p))
    rows = rows_round(1)
    T.store(con, 1, 1000, "BTC", rows)
    T.store(con, 1, 1000, "ETH", [])
    T.store(con, 2, 1300, "BTC", rows_round(0))
    ok("next_round counts on from the stored rounds", T.next_round(con) == 3)
    rs = T.load_rounds(con)
    ok("load_rounds: 2 rounds, round 1 has BTC rows and an empty ETH (answered, nothing listed)", [r[0] for r in rs] == [1, 2] and len(rs[0][2]["BTC"]) == 2 and rs[0][2]["ETH"] == [] and "ETH" not in rs[1][2], rs)
    ok("a stored row comes back with its prices and interval", rs[0][2]["BTC"][1]["bid_c"] == 50.0 and rs[0][2]["BTC"][1]["lo"] == 110 and rs[0][2]["BTC"][1]["hi"] is None)
    ok("a reopened file keeps the rounds", len(T.load_rounds(T.open_db(str(p)))) == 2)
    try:
        T.open_db(os.path.join(REPO, "tools", "parity.sqlite")); inside = False
    except ValueError:
        inside = True
    ok("a database path inside the repo is refused (research data is never committed)", inside and not os.path.exists(os.path.join(REPO, "tools", "parity.sqlite")))
    try:
        T.db_path(os.path.join(REPO, "x", "..", "tools", "y.sqlite")); inside2 = False
    except ValueError:
        inside2 = True
    ok("a path that climbs back into the repo is refused too", inside2)
    ok("a path outside the repo is fine", T.db_path(str(p)) == p.resolve())


class Resp:
    def __init__(self, body, headers=None): self.body, self.headers = (body if isinstance(body, bytes) else body.encode()), headers or {}
    def read(self, n=-1): return self.body if n is None or n < 0 else self.body[:n]


def http_err(url, code, retry_after=None):
    hdr = email.message.Message()
    if retry_after is not None:
        hdr["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(url, code, "x", hdr, None)


def kmarket(series, event, strike, bid, ask, stype="greater", floor=None, cap=None, close="2026-12-08T22:00:00Z", bsz="10.00", asz="10.00"):
    return {"ticker": f"{series}-{event}-{strike}", "event_ticker": f"{series}-{event}", "strike_type": stype, "floor_strike": floor, "cap_strike": cap, "close_time": close,
            "yes_bid_dollars": f"{bid / 100:.4f}", "yes_ask_dollars": f"{ask / 100:.4f}", "yes_bid_size_fp": bsz, "yes_ask_size_fp": asz}


def fake_list(series, event="26DEC0817", close="2026-12-08T22:00:00Z"):
    if series == "KXBTCD":
        return [kmarket(series, event, "T100", 38, 40, floor=99.99, close=close), kmarket(series, event, "T110", 50, 52, floor=109.99, close=close)]
    if series == "KXBTC":
        return [kmarket(series, event, "T50", 10, 12, "less", cap=100, close=close), kmarket(series, event, "B105", 20, 22, "between", 100, 109.99, close=close)]
    return []


def network():
    A = T.Client.allowed
    ok("allowlist: the Kalshi market list is ok", A(T.KALSHI + "/markets") and A(T.KALSHI + "/markets?series_ticker=KXBTCD&status=open"))
    bad = (T.KALSHI + "/portfolio/balance", T.KALSHI + "/portfolio/orders", T.KALSHI + "/portfolio/positions", T.KALSHI + "/communications/rfqs",
           T.KALSHI + "/markets/KXBTCD-26DEC0817-T100/orderbook", T.KALSHI + "/historical/markets", T.KALSHI + "/markets/../portfolio/balance",
           "https://example.com/trade-api/v2/markets", "http://api.elections.kalshi.com/trade-api/v2/markets", "https://api.elections.kalshi.com.evil.com/trade-api/v2/markets",
           "https://api.elections.kalshi.com/markets", "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py")
    ok("allowlist: account, order, orderbook, other-path, other-host and plain http refused", not any(A(u) for u in bad), [u for u in bad if A(u)])
    try:
        T.Client().get(T.KALSHI + "/portfolio/balance"); refused = False
    except ValueError:
        refused = True
    ok("a refused path raises before any request", refused)
    h = T.AllowlistRedirect()
    req = urllib.request.Request(T.KALSHI + "/markets")
    out = []
    for dest in ("https://evil.example.com/x", T.KALSHI + "/portfolio/balance"):
        try:
            h.redirect_request(req, None, 302, "x", email.message.Message(), dest); out.append(False)
        except urllib.error.HTTPError:
            out.append(True)
    ok("a redirect off the allowlist, or to a Kalshi account path, is refused", out == [True, True])
    real = T.Client.allowed
    T.Client.allowed = staticmethod(lambda url: True)
    caught = T.Client.allowed("https://example.com/x")
    T.Client.allowed = staticmethod(real)
    ok("mutant: an allow-everything check is caught (it would pass example.com; the real one does not)", caught and not T.Client.allowed("https://example.com/x"))
    clock, sleeps, n = [0.0], [], [0]

    def op(r, timeout):
        n[0] += 1
        if n[0] == 1:
            raise http_err(r.full_url, 429, 7)
        return Resp('{"markets": []}')
    cl = T.Client(gap=1.0, opener=op, sleep=lambda s: (sleeps.append(s), clock.__setitem__(0, clock[0] + s)), clock=lambda: clock[0])
    ok("429 retried, answer returned, Retry-After of 7s honoured", cl.get(T.KALSHI + "/markets") == '{"markets": []}' and cl.calls == 2 and 7.0 in sleeps, sleeps)
    cl.get(T.KALSHI + "/markets")
    ok("polite gap between requests: the next call waits out the 1s gap", sleeps[-1] > 0, sleeps)
    n2 = [0]

    def always(r, timeout):
        n2[0] += 1; raise http_err(r.full_url, 429)
    cl = T.Client(gap=0, opener=always, sleep=lambda s: None, tries=4, budget=100)
    try:
        cl.get(T.KALSHI + "/markets"); gave = False
    except RuntimeError:
        gave = True
    ok("endless 429: gives up after exactly 4 tries", gave and n2[0] == 4, n2[0])
    # (#173) a body cap: a huge raw answer or a gzip bomb is refused, a normal gzip answer still reads
    import gzip as _gz
    small_cap = T.MAX_BODY_BYTES
    T.MAX_BODY_BYTES = 1000
    try:
        for nm_, body_, hd_ in (("a huge raw answer", b"x" * 5000, {}), ("a gzip bomb", _gz.compress(b"0" * 100000), {"Content-Encoding": "gzip"})):
            try:
                T.Client(gap=0, opener=lambda r, t, b=body_, h=hd_: Resp(b, h), sleep=lambda s: None).get(T.KALSHI + "/markets"); refused = False
            except RuntimeError as e_:
                refused = "too big" in str(e_)
            ok(nm_ + " is refused, not read", refused)
        got_ = T.Client(gap=0, opener=lambda r, t: Resp(_gz.compress(b'{"a": 1}'), {"Content-Encoding": "gzip"}), sleep=lambda s: None).get(T.KALSHI + "/markets")
        ok("a normal gzip answer still reads", got_ == '{"a": 1}')
    finally:
        T.MAX_BODY_BYTES = small_cap
    cl = T.Client(gap=0, opener=lambda r, t: Resp("{}"), sleep=lambda s: None, budget=2)
    cl.get(T.KALSHI + "/markets"); cl.get(T.KALSHI + "/markets")
    try:
        cl.get(T.KALSHI + "/markets"); stopped = False
    except T.BudgetExceeded:
        stopped = True
    ok("hard request budget stops the third request", stopped and cl.calls == 2)
    seen = []
    pages = [json.dumps({"markets": [{"ticker": "S-1"}], "cursor": "c1"}), json.dumps({"markets": [{"ticker": "S-2"}], "cursor": ""})]

    def pg(r, timeout):
        seen.append(r.full_url); return Resp(pages[len(seen) - 1])
    got = T.fetch_open(T.Client(gap=0, opener=pg, sleep=lambda s: None), "KXBTCD", 1234)
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(seen[0]).query)
    ok("fetch_open follows the cursor and asks for open markets of one series closing by max_close_ts", len(got) == 2 and "cursor=c1" in seen[1] and q["status"] == ["open"] and q["series_ticker"] == ["KXBTCD"] and q["max_close_ts"] == ["1234"], seen)


def pairing_checks():
    def op(r, timeout):
        s = urllib.parse.parse_qs(urllib.parse.urlsplit(r.full_url).query)["series_ticker"][0]
        extra = fake_list(s, "26DEC0900", "2026-12-09T22:00:00Z") if s == "KXBTCD" else []                       # a ladder event with no range twin
        return Resp(json.dumps({"markets": fake_list(s) + extra, "cursor": ""}))
    rows = T.fetch_family(T.Client(gap=0, opener=op, sleep=lambda s: None), "BTC", 1000, 8)
    ok("fetch_family keeps only events present in BOTH series (the unpaired ladder event is dropped)", {r["event"] for r in rows} == {"26DEC0817"} and {r["role"] for r in rows} == {"ladder", "range"} and len(rows) == 4, len(rows))

    def op2(r, timeout):
        s = urllib.parse.parse_qs(urllib.parse.urlsplit(r.full_url).query)["series_ticker"][0]
        return Resp(json.dumps({"markets": fake_list(s, close="2026-12-08T21:00:00Z" if s == "KXBTC" else "2026-12-08T22:00:00Z"), "cursor": ""}))
    ok("an event whose two families settle at different times is not paired", T.fetch_family(T.Client(gap=0, opener=op2, sleep=lambda s: None), "BTC", 1000, 8) == [])
    ok("the paired fake data holds a real lock: rung 100 bid 38 / 110 bid 50 vs asks 40 / 52", len(T.round_breaks(rows)[0]) >= 1)


def record_checks():
    log = []

    def op(r, timeout):
        log.append(r.full_url)
        s = urllib.parse.parse_qs(urllib.parse.urlsplit(r.full_url).query)["series_ticker"][0]
        return Resp(json.dumps({"markets": fake_list(s), "cursor": ""}))
    clock, sleeps = [10_000.0], []

    def sl(s):
        sleeps.append(s); clock[0] += s
    con = T.open_db(str(TMP / "rec" / "a.sqlite"))
    cl = T.Client(gap=0, opener=op, sleep=sl, clock=lambda: clock[0], budget=1000)
    st = T.record(cl, con, ["BTC"], 300, 1000, 8, clock=lambda: clock[0], sleep=sl)
    ok("record: a 1000 s session at 300 s polls runs 4 rounds (t=0, 300, 600, 900), 2 requests each, sleeping between", st["rounds"] == 4 and cl.calls == 8 and st["reason"] == "" and sleeps.count(300.0) + sum(1 for s in sleeps if s) >= 3, (st, sleeps))
    ok("record: everything stored, all requests allowlisted, no account path", len(T.load_rounds(con)) == 4 and st["rows"] == 16 and log and all(T.Client.allowed(u) for u in log) and not any("portfolio" in u for u in log), (st, len(log)))
    ok("record: the timestamps stored are the poll times, 300 s apart", [r[1] for r in T.load_rounds(con)] == [10_000, 10_300, 10_600, 10_900], [r[1] for r in T.load_rounds(con)])
    clock[0] = 20_000.0
    con2 = T.open_db(str(TMP / "rec" / "b.sqlite"))
    cl2 = T.Client(gap=0, opener=op, sleep=sl, clock=lambda: clock[0], budget=5)
    st2 = T.record(cl2, con2, ["BTC"], 300, 100_000, 8, clock=lambda: clock[0], sleep=sl)
    ok("record: a budget of 5 requests (rounds of 2) stops before a round it cannot finish: 2 rounds, 4 requests, reason says budget", st2["rounds"] == 2 and cl2.calls == 4 and "budget" in st2["reason"], (st2, cl2.calls))
    clock[0] = 30_000.0
    con3 = T.open_db(str(TMP / "rec" / "c.sqlite"))
    cl3 = T.Client(gap=0, opener=op, sleep=sl, clock=lambda: clock[0], budget=2)
    st3 = T.record(cl3, con3, ["BTC", "ETH"], 300, 100_000, 8, clock=lambda: clock[0], sleep=sl)
    ok("record: a budget that dies in the middle of a round keeps what was fully read, says budget, stops", st3["rounds"] == 1 and "budget" in st3["reason"] and cl3.calls == 2 and [list(r[2]) for r in T.load_rounds(con3)] == [["BTC"]], (st3, [list(r[2]) for r in T.load_rounds(con3)]))
    real = swap("fetch_family", lambda c, f, n, h: [])
    clock[0] = 40_000.0
    con4 = T.open_db(str(TMP / "rec" / "d.sqlite"))
    st4 = T.record(T.Client(gap=0, opener=op, sleep=sl, clock=lambda: clock[0]), con4, ["BTC"], 300, 700, 8, clock=lambda: clock[0], sleep=sl)
    T.fetch_family = real
    ok("record: a family with nothing listed still gets a round row (so 'nothing listed' is not 'missing')", len(T.load_rounds(con4)) == 3 and all(r[2] == {"BTC": []} for r in T.load_rounds(con4)) and st4["rows"] == 0)

    def down(r, timeout):
        raise http_err(r.full_url, 429)
    clock[0] = 50_000.0
    con5 = T.open_db(str(TMP / "rec" / "e.sqlite"))
    cl5 = T.Client(gap=0, opener=down, sleep=sl, clock=lambda: clock[0], tries=2, budget=200)
    st5 = T.record(cl5, con5, ["BTC", "ETH", "INX", "NDX"], 300, 100_000, 8, clock=lambda: clock[0], sleep=sl)
    ok("record: 429 forever gives up after 3 give-ups (bounded: 3 families x 2 tries = 6 requests), nothing stored, reason says so", cl5.calls == 6 and st5["rounds"] == 0 and "would not answer" in st5["reason"] and T.load_rounds(con5) == [], (cl5.calls, st5))
    ok("--estimate sends nothing and exits 0", T.main(["--estimate"]) == 0)
    for argv in (["--estimate", "--families", "ZZZ"], ["--estimate", "--interval-s", "10"], ["--record", "--report"], []):
        try:
            T.main(argv); bad = False
        except SystemExit:
            bad = True
        ok(f"bad arguments are refused before any request: {' '.join(argv) or '(none)'}", bad)
    try:
        T.main(["--record", "--db", os.path.join(REPO, "tools", "p.sqlite")]); inside = False
    except SystemExit:
        inside = True
    ok("--record with a database inside the repo is refused before any request", inside)
    try:
        T.main(["--report", "--db", str(TMP / "none" / "missing.sqlite")]); nofile = False
    except SystemExit:
        nofile = True
    ok("--report on a file that was never recorded is refused (it does not create one)", nofile and not (TMP / "none" / "missing.sqlite").exists())
    T.store(con, 9, 20_000, "BTC", rows_round(1))
    ok("--report on a recording prints a RESULT line and sends nothing", T.main(["--report", "--db", str(TMP / "rec" / "a.sqlite"), "--boot", "200"]) == 0)


def isolation():
    src = open(os.path.join(REPO, "tools", "parity_report.py")).read()
    ok("never imports the engine, requests, or trading code", "import nfl_combo_planner" not in src and "from nfl_combo_planner" not in src and "import requests" not in src)
    ok("no order, account or orderbook path in the allowlist", "portfolio" not in src.split("FAMILIES =")[0].split("ALLOWED = {")[1] and "/orders" not in src.split("FAMILIES =")[0] and list(T.ALLOWED) == [T.KALSHI_HOST] and len(T.ALLOWED[T.KALSHI_HOST]) == 1)
    ok("the fee matches the other reports", T.FEE == 0.07 and "0.07 x P x (1 - P)" in open(os.path.join(REPO, "tools", "nonsports_shadow_report.py")).read())
    ok("four families, each a ladder series and a range series", len(T.FAMILIES) == 4 and all(len(v) == 2 and v[0] != v[1] for v in T.FAMILIES.values()) and T.FAMILIES["BTC"] == ("KXBTCD", "KXBTC") and T.FAMILIES["ETH"] == ("KXETHD", "KXETH"))
    ok("no failure word in the tool's own report strings or check names", "FAIL" not in src.upper().replace("FAILURE", ""))
    ok("the verdict thresholds are the pre-registered ones", (T.MIN_DAYS, T.MIN_EPISODES, T.MIN_PERSISTED, T.MIN_ROUNDS, T.KILL_MAX_PERSISTED, T.DAY_MIN_ROUNDS) == (14, 50, 30, 200, 5, 12))


for n, fn in (("math", math_checks), ("book", book_checks), ("locks", lock_checks), ("episodes", episode_checks), ("verdict", verdict_checks), ("store", store_checks),
              ("network", network), ("pairing", pairing_checks), ("record", record_checks), ("isolation", isolation)):
    section(n, fn)
