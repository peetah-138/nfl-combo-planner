# CHECK: group=page secs=40
"""Learning safety switches, end to end through the real /app/api/act: full_auto_switch turns chal_confirm / sbwin / clv_veto off and on
(an explicit bool in the saved full-auto file, one plain autopilot-log line), refuses a bad key or a non-bool with nothing written, never
touches the limits, and the Autopilot card (fullauto.js) really lists the switches with a 44px tap, a confirm before turning one off and
no dollar text. Kalshi is faked; nothing can be ordered."""
import sys, os, time, threading, json, re
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine
AA = {}


def load():
    A = real_load()
    A.fetch_account = lambda max_age=60, every_league=False: ([], 211.03, "test")
    A.fetch_results = lambda t: {}
    A.resting_sells = lambda: {}
    AA["A"] = A
    return A


W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
B = "http://127.0.0.1:" + os.environ.get("CW_WEBAPP_PORT", "8766")
problems = []
def bad(m): problems.append(m); print("PROBLEM:", m)
post = lambda body: requests.post(B + "/app/api/act", json=body, headers={"X-CW": "x"}, timeout=60).json()

A = AA["A"]
if not A.STORE.get("db"):
    A.store_open()
A._fa_update(lambda s: s.update(on=True, gate="passed", bank=250, cap=25, max_open=9, streak=3, day_loss=15))
LIM = ("bank", "cap", "max_open", "streak", "day_loss")
before = {k: A.fa_state()[k] for k in LIM}
raw = lambda: json.load(open(A._fa_path()))

for key in ("chal_confirm", "sbwin", "clv_veto", "edge_decay"):
    r = post({"a": "full_auto_switch", "key": key, "on": False})
    if not r.get("ok") or raw().get(key) is not False: bad(f"{key} off over the real route: {r}")
    sw = {x["key"]: x for x in ((r.get("full_auto") or {}).get("lessons") or {}).get("switches") or []}
    if key not in sw or sw[key]["on"] is not False: bad(f"{key} off must show in the answer's card data: {sw}")
    if "$" in json.dumps(r.get("msg", "")): bad("reply must carry no dollar text")
    r = post({"a": "full_auto_switch", "key": key, "on": True})
    if not r.get("ok") or raw().get(key) is not True: bad(f"{key} on over the real route: {r}")

snap = open(A._fa_path()).read()
for body in ({"a": "full_auto_switch", "key": "bankroll", "on": False}, {"a": "full_auto_switch", "key": "paused", "on": True},
             {"a": "full_auto_switch", "key": "chal_confirm", "on": "false"}, {"a": "full_auto_switch", "key": "chal_confirm"},
             {"a": "full_auto_switch", "on": False}, {"a": "full_auto_switch", "key": ["sbwin"], "on": False},
             {"a": "full_auto_switch", "key": "clv_veto", "on": 0}):
    r = post(body)
    if r.get("ok"): bad(f"must refuse {body}: {r}")
if open(A._fa_path()).read() != snap: bad("a refused switch must write nothing")

post({"a": "full_auto_switch", "key": "chal_confirm", "on": False}); post({"a": "full_auto_switch", "key": "sbwin", "on": False})
st = A.fa_state()
if {k: st[k] for k in LIM} != before: bad("limits must never change: " + repr({k: st[k] for k in LIM}))
if st.get("on") is not True or "paused" in raw(): bad("master switch / Pause untouched")
if not any(e.get("kind") == "switch" for e in (st.get("lessons") or {}).get("log", [])): bad("each change must be in the autopilot log")

js = open("wtest/spa/fullauto.js").read()
for need in ("full_auto_switch", "faSwitches", "faSwitchSet", "L.switches", "min-height:44px", "confirm(", "edge_decay"):
    if need not in js: bad("fullauto.js must contain " + need)
seg = js[js.find("function faSwitches"):js.find("function faSwitchSet")]
if "$" in re.sub(r"\$\{", "", seg): bad("switch card text must hold no dollar amounts")
if re.search(r"animation|transition|@keyframes", seg): bad("switch rows add no new motion")

print("PROBLEMS:", problems) if problems else print("ALL GOOD")
