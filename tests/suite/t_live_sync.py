# CHECK: group=engine
"""Live screen sync (display only): an alert/idea/advice/settled/score event marks the Live snapshot stale before
the event reaches open screens, so the refetch it triggers is not served a snapshot up to 5s (30s idle) old. No network."""
import os, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
path = os.path.join(REPO, "watcher/combo_watcher.py")
src = open(path).read()
spec = importlib.util.spec_from_file_location("W", path)
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)

ok("dirty kinds and gap", W.LIVE_DIRTY_KINDS == ("alert", "idea", "advice", "settled", "score") and W.LIVE_DIRTY_MIN_GAP_SECS == 1)
ok("snapshot ages and scores pacing untouched", (W.LIVE_FAST_SECS, W.LIVE_SLOW_SECS, W.SCORES_CALLS_PER_MIN_CAP) == (5, 30, 36))

# the real Bus: hooks run before the event is queued for screens, and a bad hook never blocks delivery
b = W.Bus(); q = b.sub(); seen = []
b.hooks.append(lambda ev: seen.append((ev["kind"], q.qsize())))
def bad(ev): raise RuntimeError("boom")
b.hooks.insert(0, bad)
b.publish({"kind": "alert", "text": "x"})
ok("hook sees the event before it is queued", seen == [("alert", 0)], seen)
ok("event still delivered despite a failing hook", q.qsize() == 1 and q.get()["kind"] == "alert")

# the wiring (the snapshot logic lives inside the web app's closure): marks only the display snapshot, nothing else
i = src.index("def live_moved():"); j = src.index("def api_live(")
blk = src[i:j]
ok("hook is registered and only sets the Live dirty stamp", "BUS.hooks.append(mark_live_dirty)" in blk and blk.count("LIVE[\"dirty\"] =") == 1
   and "A.ACCT_CACHE" not in blk and "fetch_scores" not in blk and "fetch_markets" not in blk)
ok("rebuild honours it only past the min gap and when newer than the build start",
   "d > (LIVE.get(\"from\") or 0)" in blk and "LIVE_DIRTY_MIN_GAP_SECS" in blk and "or live_dirty()" in blk)
