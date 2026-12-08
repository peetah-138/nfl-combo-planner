#!/usr/bin/env python3
"""Offline simulation of the full-slate combo's exit policy (issue #204). Hand-run; trades nothing, reads no account, touches no network.

It plays many random weeks. Each week has N games; the combo holds one leg per game, each with a calibrated win chance, bought at the
model's fair price plus a small edge. As games settle in order, three ways of handling the ticket are compared on the same weeks:
  hold      keep it to the end;
  first     sell everything the first time the net bid is above what it cost (the naive "lock any profit");
  policy    the real fs_exit_decision from nfl_combo_planner (sell only when the net bid beats holding by the model-error margin and cost),
            evaluated before and during every game. It also prints, per state, what each sale gave up or gained against holding (true value).
The market's bid is modelled as a discount to fair value (default 88% before kickoff, 82% with the game on, with noise) less the selling fee.
The legs really are won at the stated chances, so holding is exactly fair apart from the buying edge: this measures what the selling rules
cost or save, not whether the model is right. Everything is printed as percent of the stake or cents per 100 cents staked. No dollars.

    python3 tools/fullslate_exit_sim.py [--weeks 20000] [--games 14] [--seed 204] [--pre 0.88] [--live 0.82] [--edge 0.01] [--share 0.02]
"""
import argparse, importlib.util, math, os, random, statistics as st


def load():
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("planner", os.path.join(here, "..", "nfl_combo_planner.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def fee(price, n):                                         # Kalshi's smooth taker fee, per contract 0.07 x P x (1 - P)
    return 0.07 * price * (1 - price) * n


def week(rng, n_games, edge):
    p = sorted((rng.uniform(0.55, 0.78) for _ in range(n_games)), reverse=True)
    wins = [rng.random() < x for x in p]
    order = list(range(n_games)); rng.shuffle(order)       # kickoff order is unrelated to how likely a side is
    P = math.prod(p)
    cost = 1.0
    pays = cost / (P * (1 + edge))                         # bought a little under fair value (the EV gate guarantees at least this)
    return p, wins, order, P, cost, pays


def bid_net(rng, qp, pays, disc_lo, disc_hi):
    d = rng.uniform(disc_lo, disc_hi)
    contracts = pays
    price = d * qp
    return max(0.0, (price - 0.07 * price * (1 - price)) * contracts)


def run(M, args):
    rng = random.Random(args.seed)
    res = {"hold": [], "first": [], "policy": []}
    sold_any = 0
    gain = {}                                              # state -> [sales, sum of (cash from the sale - what holding that part is truly worth)]
    for _ in range(args.weeks):
        p, wins, order, P, cost, pays = week(rng, args.games, args.edge)
        won_all = all(wins)
        res["hold"].append((pays if won_all else 0.0) / cost - 1)
        # sell at first profit: evaluate before and during every game, sell everything the first time the net bid beats the cost
        cash_first, rem_first = 0.0, 1.0
        # the policy
        cash, rem, sold = 0.0, 1.0, False
        alive = True
        for j, g in enumerate(order):
            left = [p[x] for x in order[j:]]
            qp = math.prod(left)
            for live in (0, 1):
                lo, hi = (args.live - 0.06, args.live + 0.06) if live else (args.pre - 0.06, args.pre + 0.06)
                b = bid_net(rng, qp, pays, lo, hi)
                if rem_first and b > cost * 1.0:
                    cash_first += rem_first * b; rem_first = 0.0
                if rem > 1e-9:
                    d = M.fs_exit_decision(dict(n_total=args.games, q=left, live_n=live, cost=cost * rem, pays=pays * rem, bid_net=b * rem,
                                                fresh=True, two_sided=True))
                    if d["action"] == "sell" and d["frac"] > 0:
                        f = min(1.0, d["frac"]); cash += rem * f * b; sold = True
                        gg = gain.setdefault(d["state"], [0, 0.0]); gg[0] += 1; gg[1] += rem * f * (b - qp * pays) / cost
                        rem *= (1 - f)
            if not wins[g]:
                alive = False
                break
        if alive and rem_first:
            cash_first += rem_first * pays
        if alive and rem > 1e-9:
            cash += rem * pays
        res["first"].append(cash_first / cost - 1)
        res["policy"].append(cash / cost - 1)
        sold_any += sold
    return res, sold_any, gain


def summary(name, xs, share):
    n = len(xs); mean = st.fmean(xs); sd = st.pstdev(xs)
    ce = (math.exp(st.fmean(math.log(1 + share * x) for x in xs)) - 1) / share       # log utility, the stake being `share` of the bankroll
    prof = sum(x > 1e-9 for x in xs) / n
    worst = sum(x <= -0.999 for x in xs) / n
    return (f"{name:7s} mean {100 * mean:+7.1f} c per 100c staked | sd {100 * sd:7.0f} c | risk-adjusted {100 * ce:+7.1f} c | "
            f"profit in {100 * prof:5.1f}% of weeks | whole stake lost in {100 * worst:5.1f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=20000); ap.add_argument("--games", type=int, default=14)
    ap.add_argument("--seed", type=int, default=204); ap.add_argument("--pre", type=float, default=0.88)
    ap.add_argument("--live", type=float, default=0.82); ap.add_argument("--edge", type=float, default=0.01)
    ap.add_argument("--share", type=float, default=0.02, help="the stake as a share of the bankroll, for the risk-adjusted column")
    args = ap.parse_args()
    M = load()
    for pre, live in ((args.pre, args.live), (0.95, 0.92), (0.82, 0.76), (1.0, 1.0), (1.04, 1.04)):
        a = argparse.Namespace(**vars(args)); a.pre, a.live = pre, live
        res, sold_any, gain = run(M, a)
        print(f"\n{a.games} games, {a.weeks} weeks, bid = {pre:.0%} of fair before kickoff / {live:.0%} live (+- 6 points), buying edge {a.edge:.1%}")
        for k in ("hold", "first", "policy"):
            print("  " + summary(k, res[k], a.share))
        d = [x - y for x, y in zip(res["policy"], res["first"])]
        print(f"  policy minus first-profit: {100 * st.fmean(d):+.1f} c per 100c staked (standard error {100 * st.pstdev(d) / math.sqrt(len(d)):.1f} c)")
        pw = sum(x > 0 for x in res["hold"]) / len(res["hold"])
        for k in sorted(gain):
            n, g = gain[k]
            print(f"  sales in state {k}: {n}, average {100 * g / n:+.1f} c per 100c staked against holding that part (before the end result)")
        print(f"  whole ticket wins in {100 * pw:.2f}% of weeks; the policy sold something in {100 * sold_any / a.weeks:.1f}% of weeks")


if __name__ == "__main__":
    main()
