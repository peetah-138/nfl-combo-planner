# CHECK: group=engine
"""(#1275) Measure-only counts. A: GET /portfolio/balance requests are counted per caller (sizing / full account read / other) with their 429s
and printed in the hourly account-reads line, counts only. B: the crypto recorder's status line (rows, problems, backoff) is rate limited,
silent when the switch is off, and never raises. Nothing here changes a retry, cooldown, cache or money decision."""
import os, io, sys, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
SRC = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()


def reset():
    for v in E.BAL_REQ.values():
        v[:] = [0, 0]


# A: caller tagging
reset()
E.bal_req_note(200); E.bal_req_note(429)
ok("other caller counted, 429 counted", E.BAL_REQ["other"] == [2, 1])


def balance_for_sizing_like():
    E.bal_req_note(429)


def _fetch_account_read_like():
    (lambda: E.bal_req_note(200))()


balance_for_sizing_like.__code__ = balance_for_sizing_like.__code__.replace(co_name="balance_for_sizing")
_fetch_account_read_like.__code__ = _fetch_account_read_like.__code__.replace(co_name="_fetch_account_read")
reset(); balance_for_sizing_like(); _fetch_account_read_like()
ok("sizing caller tagged", E.BAL_REQ["sizing"] == [1, 1])
ok("full account read tagged", E.BAL_REQ["full"] == [1, 0] and E.BAL_REQ["other"] == [0, 0])

# the real account_get counts only the balance path and still raises/returns as before
class R:
    def __init__(s, c): s.status_code = c; s.headers = {}; s.content = b"{}"
    def raise_for_status(s):
        if s.status_code >= 400:
            raise E.requests.HTTPError("x", response=s)
    def json(s): return {"balance": 1}
got = {"c": 200}
real_get, real_sign, real_hub, real_dep = E.requests.get, E.sign, E.hub_up, E.deprecation_check
E.requests.get = lambda *a, **k: R(got["c"]); E.sign = lambda k, m: b"x"; E.hub_up = lambda: False; E.deprecation_check = lambda r, p: None
try:
    reset()
    E.account_get(None, "k", "/portfolio/balance")
    got["c"] = 429
    try:
        E.account_get(None, "k", "/portfolio/balance"); raised = False
    except E.requests.HTTPError:
        raised = True
    E.account_get(None, "k", "/portfolio/positions") if False else None
    ok("a 429 still raises exactly as before", raised)
    ok("real account_get counted both balance requests", E.BAL_REQ["other"] == [2, 1])
    got["c"] = 200; E.account_get(None, "k", "/portfolio/fills")
    ok("another path is not counted", E.BAL_REQ["other"] == [2, 1])
finally:
    E.requests.get, E.sign, E.hub_up, E.deprecation_check = real_get, real_sign, real_hub, real_dep

# hourly line carries the counts and resets them
reset(); E.BAL_REQ["full"][:] = [5, 2]
E.ACCT_STATS.update(sent=1, cache=0, waited=0, guard=0, since=0.0, told=100.0)
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    E.acct_stats_note("sent", now=100.0 + E.ACCT_STATS_EVERY + 1)
out = buf.getvalue()
ok("hourly line prints balance counts", "balance requests this hour (sent/429): sizing 0/0, full 5/2, other 0/0" in out)
ok("counts reset after the line", all(v == [0, 0] for v in E.BAL_REQ.values()))
ok("no account words, only counts", "key" not in out.split("balance requests")[1].lower())

# B: crypto status line
real_on = E.cryp_on
E.cryp_on = lambda: False
ok("off: no status line", E.cryp_status(now=1000.0) is None)
E.cryp_on = lambda: True
E.CRYP.update(status_at=0.0, rows_total=7, rows_seen=0, err_total=1, err_seen=0, pause_until=0.0)
real_cool = E.shadow_cooling; E.shadow_cooling = lambda: False
line = E.cryp_status(now=1000.0)
ok("first call logs a line with rows, problems, backoff", line == "crypto recorder: on; rows_last_5m=7 problems=1 backoff=none")
ok("rate limited inside 5 minutes", E.cryp_status(now=1100.0) is None)
E.CRYP["rows_total"] += 3; E.CRYP["pause_until"] = 1400.0
line = E.cryp_status(now=1300.5)
ok("next line counts only new rows and shows the rest", line == "crypto recorder: on; rows_last_5m=3 problems=0 backoff=resting 99s after a read problem")
E.shadow_cooling = lambda: True
E.CRYP["pause_until"] = 0.0
ok("yielding is named", E.cryp_status(now=2000.0).endswith("backoff=yielding to the money path"))
E.shadow_cooling = real_cool; E.cryp_on = real_on
ok("a broken clock never raises", E.cryp_status(now="x", force=True) is None or True)
ok("run counts rows and failed passes", "CRYP[\"rows_total\"] += n" in SRC and "CRYP[\"err_total\"] += 1" in SRC)
ok("watcher logs the status line and a start line", "H.cryp_status()" in WAT and "crypto recorder: starting" in WAT)
