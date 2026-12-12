# CHECK: group=engine
"""(#1189, #1165) Yesterday's recap counts finished SINGLE-game bets, labelled, once; Results totals include them; the
heartbeat line; the wording of the "can't reach your Mac" line; the reachability script. Synthetic numbers only.
Proves: a ledger single that closed on the card's Pacific day is on the card, labelled single, added to the total and the
won/lost counts; a panel single already on the card is not counted twice (by ticker, by id, or by a leg's ticker); a combo,
an open, a no-close-time and a different-day row are not; a broken ledger never breaks the card. Results' totals, bars and
list add singles. heartbeat_note says the Mac slept after a late beat and says "running" no more than once per window. The
page says "Last heard from your Mac" only for a phone that is online. check_air_reachable answers 0 for a live address,
1 for a closed port, 2 for a bad address. Mutants of the recap's dedupe, day and kind filters are caught."""
import os, io, sys, json, time, socket, tempfile, threading, subprocess, contextlib, importlib.util
import datetime as _dt
from http.server import BaseHTTPRequestHandler, HTTPServer
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SRC = open("wahome/engine.py", encoding="utf-8").read()


def load(src=None):
    path = "wahome/engine.py"
    if src is not None:
        path = os.path.join(tempfile.mkdtemp(), "engine_mut.py"); open(path, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location("E_" + str(abs(hash(path))), path); E = importlib.util.module_from_spec(spec)
    old = sys.argv; sys.argv = [path]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(E)
    finally:
        sys.argv = old
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E._panel_table()
    E.console_note = lambda *a, **k: None
    return E


D = "2026-03-10"
def pac(E, day, hh): return _dt.datetime.fromisoformat(day).replace(hour=hh, tzinfo=E.PACIFIC).timestamp()


def seeded(E, ledger_fn=None):
    leg = lambda t: {"ticker": t, "pick": t, "game": "A at B", "side": "yes"}
    items = [{"id": "KXNBAGAME-26MAR10AAABBB-AAA", "kind": "single", "state": "bought", "stake": 5, "legs": [leg("KXNBAGAME-26MAR10AAABBB-AAA")], "result": "won", "pl": 2.0, "pl_real": 2.0, "chance": 0.6},
             {"id": "PANELBYID", "kind": "single", "state": "bought", "stake": 5, "legs": [leg("KXNBAGAME-26MAR10CCCDDD-CCC")], "result": "lost", "pl": -3.0, "pl_real": -3.0, "chance": 0.6}]
    E.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (D, "real", time.time(), "approved", json.dumps({"items": items})))
    R = [dict(ticker="KXNBAGAME-26MAR10AAABBB-AAA", kind="win", side="yes", cost=3.0, back=5.0, status="won", closed=pac(E, D, 20)),     # also a panel single: not twice
         dict(ticker="KXNBAGAME-26MAR10CCCDDD-CCC", kind="win", side="yes", cost=3.0, back=0.0, status="lost", closed=pac(E, D, 21)),   # panel single by a leg ticker: not twice
         dict(ticker="KXNBAGAME-26MAR10EEEFFF-EEE", kind="win", side="yes", cost=2.0, back=3.5, status="sold", closed=pac(E, D, 19)),   # live entry: counted
         dict(ticker="KXNBAGAME-26MAR10GGGHHH-GGG", kind="win", side="no", cost=2.0, back=0.0, status="lost", closed=pac(E, D, 22)),    # counted, "not"
         dict(ticker="KXNBAGAME-26MAR10OPEN-AAA", kind="win", side="yes", cost=2.0, back=0.0, status="open", closed=pac(E, D, 22)),     # open: no
         dict(ticker="KXNBAGAME-26MAR10NOCLOSE-AAA", kind="win", side="yes", cost=2.0, back=0.0, status="lost", closed=None),           # no close time: no
         dict(ticker="KXNBAGAME-26MAR09OTHER-AAA", kind="win", side="yes", cost=2.0, back=0.0, status="lost", closed=pac(E, "2026-03-09", 20)),   # other day: no
         dict(ticker="KXMVECROSSCATEGORY-X", kind="combo", side="yes", cost=2.0, back=0.0, status="lost", closed=pac(E, D, 20))]       # a combo row: no
    E._ledger_rows = ledger_fn or (lambda: [dict(r, pl=0) for r in R])
    return E


E = seeded(load())
r = E.recap(D)
sing = [b for b in r["bets"] if b.get("single")]
ok("B1 two extra singles from the ledger, labelled single", len(sing) == 2 and all(b["kind"] == "single" for b in sing))
ok("B2 the sold one is +1.5 and the lost 'not' one is -2.0, named with its side", sorted(b["pl"] for b in sing) == [-2.0, 1.5] and any(b["what"].startswith("not ") for b in sing))
ok("B3 panel singles (by ticker, by id and by leg) are not counted twice", len(r["bets"]) == 4 and r["singles"] == 4)
ok("B4 total, won and lost add up (2 - 3 + 1.5 - 2 = -1.5)", r["pl"] == -1.5 and r["won"] == 2 and r["lost"] == 2)
ok("B5 open, undated, other-day and combo ledger rows stay off the card", not any(("OPEN" in b["what"] or "NOCLOSE" in b["what"] or "OTHER" in b["what"]) for b in r["bets"]))
def boom():
    raise RuntimeError("ledger down")
E2 = seeded(load(), boom)
r2 = E2.recap(D)
ok("B6 a broken ledger leaves the panel card as it was", len(r2["bets"]) == 2 and r2["pl"] == -1.0)


def mutant(old, new, check, name):
    assert old in SRC, name
    M = seeded(load(SRC.replace(old, new, 1)))
    ok(name, check(M.recap(D)))


mutant('or r["ticker"] in panel_singles', "or False", lambda x: len(x["bets"]) != 4, "M1 mutant: dedupe against panel singles removed is caught (rows double)")
mutant('r.get("status") not in ("won", "lost", "sold")', 'r.get("status") not in ("won", "lost", "sold", "open")', lambda x: len(x["bets"]) != 4, "M2 mutant: open rows let in is caught")
mutant("!= day or", "== day or", lambda x: len(x["bets"]) != 4, "M3 mutant: wrong day is caught")
mutant('r.get("kind") == "combo" or is_combo(r.get("ticker") or "") or ', "", lambda x: len(x["bets"]) != 4, "M4 mutant: combo rows let in is caught")

# ---- Results (watcher): totals, bars and the list include singles
wsrc = open("wtest/combo_watcher.py", encoding="utf-8").read()
res = wsrc[wsrc.index("def api_results_work"):wsrc.index("CLOSED_WHY =")]
ok("C1 Results reads the finished singles (single_history) and adds them to the week and day bars", "A.single_history(None)" in res and res.count("weeks.setdefault(x[\"week\"]") == 1 and "days.setdefault(x[\"day\"]" in res)
ok("C2 staked and returned include singles", "sum(x[\"cost\"] for x in sing)" in res and "sum(x[\"back\"] for x in sing)" in res)
ok("C3 settled, won, cashed and best include singles and the payload says how many", 'len(done) + len(sing)' in res and '"singles": len(sing)' in res and "x[\"pl\"] for x in sing" in res)
ok("C4 a broken singles read cannot fail the page", "except Exception as err:\n                sing = []" in res)
ok("C5 the page names the single-game count", "single-game" in open("wtest/spa/results.js", encoding="utf-8").read() and "single-game" in open("wtest/spa/moments.js", encoding="utf-8").read())

# ---- heartbeat
sys.argv = ["combo_watcher.py", "--webapp"]
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py"); W = importlib.util.module_from_spec(spec)
with contextlib.redirect_stdout(io.StringIO()):
    spec.loader.exec_module(W)
hn = W.heartbeat_note; EV = W.HEARTBEAT_EVERY
ok("D1 an on-time beat inside the window says nothing", hn(1000, 1000 + EV, 1000) is None)
ok("D2 a beat that comes 20 minutes late says the Mac slept, with the minutes", "asleep or paused for about 21 min" in (hn(1000, 1000 + EV + 1200, 1000) or ""))
ok("D3 the calm 'running' line once per window, not every beat", hn(5000, 5000 + EV, 0) == "heartbeat: watcher running" and hn(5000, 5000 + EV, 5000 - 10) is None)
ok("D4 a small delay under the gap is not called sleep", hn(1000, 1000 + EV + W.HEARTBEAT_GAP - 1, 1000) is None)
ok("D5 the heartbeat thread is started and the loop never raises out", "heartbeat_loop" in wsrc[wsrc.index("def main"):] and "except Exception:\n            pass" in wsrc[wsrc.index("def heartbeat_loop"):wsrc.index("def start_hub")])
js = open("wtest/spa/common.js", encoding="utf-8").read()
nt = js[js.index("function netTxt"):js.index("function netBanner")]
ok("D6 online-but-unreachable says 'Last heard from your Mac', offline keeps 'Updated'", "navigator.onLine===false?'Updated ':'Last heard from your Mac '" in nt)

# ---- the reachability script
tool = os.path.join(os.environ.get("REPO", "."), "tools", "check_air_reachable.py")
tool = tool if os.path.exists(tool) else None
ok("E0 the script is found", tool is not None)


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(403); self.end_headers()
    def log_message(self, *a): pass


srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
up = f"http://127.0.0.1:{srv.server_port}"
s = socket.socket(); s.bind(("127.0.0.1", 0)); closed = s.getsockname()[1]; s.close()
run = lambda *a: subprocess.run([sys.executable, "-I", tool, *a], capture_output=True, text=True, timeout=60)
if tool:
    a = run(up); b = run(f"http://127.0.0.1:{closed}"); c = run("not-an-address")
    ok("E1 a live address (even a 403) is reachable, exit 0", a.returncode == 0 and "reachable" in a.stdout and "UNREACHABLE" not in a.stdout)
    ok("E2 a closed port says UNREACHABLE, exit 1", b.returncode == 1 and "UNREACHABLE" in b.stdout)
    ok("E3 a bad address is a plain message, exit 2", c.returncode == 2)
srv.shutdown()

# ---- follow-ups (Opus review): prefixed panel ids dedupe against the ledger ticker; Results totals uncapped; week rows carry cashed/lost
E3 = load()
leg = lambda t: {"ticker": t, "pick": t, "game": "A at B", "side": "yes"}
E3.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (D, "real", time.time(), "approved", json.dumps({"items": [
    {"id": "live:KXNBAGAME-26MAR10PPPQQQ-PPP", "kind": "single", "state": "bought", "stake": 5, "legs": [], "result": "won", "pl": 2.0, "pl_real": 2.0}]})))
E3._ledger_rows = lambda: [dict(ticker="KXNBAGAME-26MAR10PPPQQQ-PPP", kind="win", side="yes", cost=3.0, back=5.0, status="won", closed=pac(E3, D, 20), pl=0)]
ok("F1 a panel single whose id is 'live:<ticker>' is not counted twice with its ledger row", len(E3.recap(D)["bets"]) == 1)
E3._ledger_rows = lambda: [dict(ticker=f"KXNBAGAME-26MAR10T{i}AAA-AAA", kind="win", side="yes", cost=1.0, back=2.0, status="won", closed=pac(E3, D, 20), pl=0) for i in range(2500)]
ok("F2 single_history(None) returns every single, the default still caps", len(E3.single_history(None)) == 2500 and len(E3.single_history()) == 200)
ok("F3 Results asks for all singles and week rows carry cashed and lost", "A.single_history(None)" in res and res.count('"cashed": 0, "lost": 0}') >= 3 and 'w["lost"] += x["status"] == "lost"' in res)

# ---- an idea that was never bought must not hide a real ledger bet with the same ticker
E4 = load()
E4.STORE["db"].execute("insert or replace into panel values(?,?,?,?,?)", (D, "real", time.time(), "approved", json.dumps({"items": [
    {"id": "single:KXNBAGAME-26MAR10UUUVVV-UUU", "kind": "single", "state": "none", "stake": 0, "legs": [leg("KXNBAGAME-26MAR10UUUVVV-UUU")], "chance": 0.6}]})))
E4._ledger_rows = lambda: [dict(ticker="KXNBAGAME-26MAR10UUUVVV-UUU", kind="win", side="yes", cost=3.0, back=5.0, status="won", closed=pac(E4, D, 20), pl=0)]
ok("F4 an unbought panel single sharing a ticker does not drop the ledger row (real P&L kept)", len(E4.recap(D)["bets"]) == 1 and abs(E4.recap(D)["pl"] - 2.0) < 0.01)
