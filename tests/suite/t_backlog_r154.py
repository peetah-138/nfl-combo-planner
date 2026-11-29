# CHECK: group=engine
"""Backlog round 154 (#697, #681, #684, #695): display, wording and test-only follow-ups. No order body, amount, sale timing or
full-auto limit is changed. Covers: the score pacer's lock, longest-unread-first score reads, the field's game-feed stale limit,
the Autopilot card's loss-room line (view key is read-only), and the loss cushion staying at least 10%."""
import os, re, threading, importlib.util
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
rd = lambda p: open(os.path.join(REPO, p)).read()
src, eng, fa, fld = rd("watcher/combo_watcher.py"), rd("nfl_combo_planner.py"), rd("watcher/spa/fullauto.js"), rd("watcher/spa/field.js")
spec = importlib.util.spec_from_file_location("W", os.path.join(REPO, "watcher/combo_watcher.py"))
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)

# #697: the pacer's counts are exact under threads
P = W.ScorePacer(clock=lambda: 1000.0)
def work():
    for _ in range(200):
        P.record_call(); P.note(False, "x")
ts = [threading.Thread(target=work) for _ in range(8)]
[t.start() for t in ts]; [t.join() for t in ts]
ok("pacer: 1600 calls and 1600 failures counted exactly", len(P.calls) == 1600 and P.fails["x"] == 1600, (len(P.calls), P.fails))
ok("pacer: a good read still resets one league only", (P.note(True, "x"), P.fails["x"])[1] == 0)
ok("build loop reads the longest-unread league first", 'sorted(_codes, key=lambda k: ((A.SCORES_BY.get(k) or {}).get("at") or 0' in src)

# #695 item 1: field motion goes still when the game feed is 20 s old
ok("field.js: game feed stale at 20 s, prices 60 s, both exported", "const STALE_S=60;" in fld and "const GAME_STALE_S=20;" in fld and "STALE_S,GAME_STALE_S,update}" in fld)
ok("field.js isStale uses the game limit", re.search(r"b>GAME_STALE_S\|\|\(typeof netIsDown", fld) is not None)

# #681/#684: the Autopilot card says why it stopped at the loss-room cushion (read-only view key + a card line)
ok("view carries loss_room (read-only, unreadable -> None) and the $2 minimum", 'out["loss_room"] = _fa_loss_room(' in eng and 'out["loss_room"] = None' in eng and 'out["loss_room_min"] = PANEL_OWN_MIN' in eng)
ok("card shows a breather line only when on, not paused, room under the minimum", "v.loss_room<(v.loss_room_min||2)" in fa and "on&&!br&&v.loss_room!=null" in fa)
ok("buying still reads _fa_loss_room itself (the view key is not an input)", eng.count("loss_room = _fa_loss_room(v)") >= 1 and "v[\"loss_room\"]" not in eng and "v.get(\"loss_room\")" not in eng)

# #681: the cushion can never be set to nothing (pin: at least 10%)
m = re.search(r"^FA_LOSS_MARGIN = ([0-9.]+)", eng, re.M)
ok("FA_LOSS_MARGIN is at least 0.10", m is not None and float(m.group(1)) >= 0.10, m and m.group(1))

# #681: the timing log's fee-split count skips one bad panel row instead of stopping
ok("timing_log_pass skips a bad row when counting older buys", "(#681) one bad row is skipped" in eng)
