# CHECK: group=engine
# (#172) tools/rank_shadow_report.py (read-only scoring of the rank shadow) on canned rows: the top sets and which earned more, the
# day-clustered bootstrap, the 70/30 PROVE / KILL / INCONCLUSIVE verdict (fails closed), the per-decile and per-bucket blocks, a read-only
# open, and an output with counts, cents and percent only (no dollar sign anywhere). Each rule has a mutant that must be caught.
import os, random, sqlite3, tempfile, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
spec = importlib.util.spec_from_file_location("R", os.path.join(REPO, "tools", "rank_shadow_report.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)


def synth(days=40, per=10, edge=0.4, seed=3, flip=False):
    """per candidates a day. Price rank j+1; calibrated rank rotates, so the two top-3 sets are disjoint. The calibrated top set earns
    `edge` more per $1 (or `edge` less when flip)."""
    rng, out, i = random.Random(seed), [], 0
    for d in range(days):
        for j in range(per):
            rc = (j + 5) % per + 1
            good = rc <= 3
            net = (edge if good != flip else -edge) * 0.5 + rng.gauss(0, 0.3)
            i += 1
            out.append({"id": i, "ts": 1_700_000_000 + d * 86400 + j, "day": "d%03d" % d, "price_edge_rank": j + 1, "cal_ev_rank": rc, "n_cands": per,
                        "odds_bucket": "6-12x" if j % 2 else "<3x", "hit": 1 if net > 0 else 0, "chance_books": 0.2, "chance_cal": 0.22,
                        "ev_per_dollar_cal": 0.05, "net_per_dollar": net, "bought": j % 3 == 0})
    return out


rows = synth()
v, det = R.verdict(rows, boot=300)
ok("a clear calibrated-EV edge in both the 70% and the 30% proves", v == "PROVE")
ok("the reverse (calibrated set worse) is killed", R.verdict(synth(flip=True), boot=300)[0] == "KILL")
ok("pure noise is inconclusive", R.verdict(synth(edge=0.0, seed=9), boot=300)[0] == "INCONCLUSIVE")
ok("too few days fails closed even with a big edge", R.verdict(synth(days=8), boot=300)[0] == "INCONCLUSIVE")
ok("empty input fails closed", R.verdict([], boot=50)[0] == "INCONCLUSIVE")
a, b = R.top_sets(rows[:10], 0.3)
ok("top sets: 3 of 10 by each order, and they differ", len(a) == 3 and len(b) == 3 and {r["id"] for r in a} != {r["id"] for r in b})
d = R.diff(rows, 0.3)
ok("diff = mean net of the calibrated set minus the price-edge set", d is not None and d > 0.1)
# a verdict that only looked at the old 70% would prove a result that reverses in the newest 30%
mixed = synth(days=40, edge=0.4)
cut = int(len(mixed) * 0.7)
for r in mixed[cut:]:
    r["net_per_dollar"] = -r["net_per_dollar"] if r["cal_ev_rank"] <= 3 else r["net_per_dollar"]
ok("an edge that does not hold in the newest 30% is not proven", R.verdict(mixed, boot=300)[0] != "PROVE")
real = R.boot_t
R.boot_t = lambda rows_, top, boot=300, seed=7: real(rows_ if seed == 7 else mixed[:cut], top, boot, seed)
ok("mutant: scoring the old 70% twice would wrongly prove, so the holdout check matters", R.verdict(mixed, boot=300)[0] == "PROVE")
R.boot_t = real
real_top = R.top_sets
R.top_sets = lambda rows_, top: (rows_, rows_)
ok("mutant: identical top sets give no difference and are caught", R.diff(rows, 0.3) == 0)
R.top_sets = real_top

text = R.render(rows, boot=200)
ok("the output has a paste-able RESULT line", "RESULT rank_shadow_verdict PROVE" in text)
ok("the output names both orders, the buckets and which set earned more", "price-edge decile" in text and "calibrated-EV decile" in text and "odds bucket" in text
   and "set earned more" in text and "UNVERIFIED" in text)
ok("no dollar sign and no dollar amount anywhere in the output", "$" not in text.replace("per $1", "").replace("$1", ""))
ok("deciles split by rank (10 groups of 40)", [g[1] for g in R.block(rows, R.decile("price_edge_rank"))] == [40] * 10)
ok("per-bucket block carries hit rate beside the books' chance and the calibrated chance", all(g[3] is not None and g[4] is not None for g in R.block(rows, lambda r: r["odds_bucket"])))

# read-only open, and a missing table is just empty
p = os.path.join(tempfile.mkdtemp(), "h.db")
c = sqlite3.connect(p); c.execute("create table other(x)"); c.commit(); c.close()
con = R.connect(p)
try:
    con.execute("create table t(x)"); wrote = True
except sqlite3.Error:
    wrote = False
ok("the history file is opened read-only", wrote is False)
ok("a file with no rank_shadow table scores as empty (and the verdict is inconclusive)", R.load(con) == [] and R.verdict([], boot=20)[0] == "INCONCLUSIVE")
