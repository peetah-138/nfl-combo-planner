# CHECK: group=engine
"""Why the Kalshi account read failed is logged (issue #757): diagnostic only. The note is written to the log once per
10 minutes per call site and note; nothing it returns or decides changes; a logging error cannot break the caller."""
import os, io, time, tempfile, contextlib, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

NOTE = "Couldn't reach your Kalshi account just now (Kalshi asked us to slow down). Showing what's saved."
NOTE503 = "Couldn't reach your Kalshi account just now (Kalshi said 503). Showing what's saved."
state = {"v": (None, None, NOTE)}
E.fetch_account = lambda max_age=60, every_league=False: state["v"]
E.SIZING_FILE = os.path.join(tempfile.mkdtemp(), "sizing.json")


def run(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            r = ("ok", fn(*a, **k))
        except Exception as err:
            r = ("raise", type(err).__name__)
    return r, buf.getvalue()


# cap_bets: still raises CapUnknown, now with the reason in the log
E.ACCT_CACHE.update(at=0, value=None)
E.ACCT_FAIL["step"] = "balance"
r, out = run(E.cap_bets)
ok("cap_bets fails closed exactly as before (CapUnknown)", r == ("raise", "CapUnknown"))
ok("the failure note and the failed read are logged", "slow down" in out and "spending cap" in out and "balance" in out)
r, out = run(E.cap_bets)
ok("a repeat within 10 minutes is not logged again", r == ("raise", "CapUnknown") and out == "")
for k in list(E._READ_FAIL_TOLD):
    E._READ_FAIL_TOLD[k] -= 601
r, out = run(E.cap_bets)
ok("after 10 minutes it is logged again", "slow down" in out)

state["v"] = (None, None, NOTE503)
r, out = run(E.cap_bets)
ok("a different reason is logged", "503" in out)

# the cache fallback inside CAP_READ_AGE is unchanged, and a good read logs nothing
E.ACCT_CACHE.update(at=time.time(), value=([{"cost": 5}], 10, None))
r, out = run(E.cap_bets)
ok("a recent last-good read is still used", r == ("ok", [{"cost": 5}]))
state["v"] = ([{"cost": 7}], 50.0, None)
E.ACCT_CACHE.update(at=0, value=None)
r, out = run(E.cap_bets)
ok("a good read returns its bets and logs nothing", r == ("ok", [{"cost": 7}]) and out == "")

# sizing_base: same result as before (None, guess) plus the reason, once per 10 minutes
state["v"] = (None, None, NOTE)
E.SIZING_TOLD.clear()
r, out = run(E.sizing_base, None, False)
ok("sizing_base still returns (None, guess=True)", r[0] == "ok" and r[1][0] is None and r[1][1].get("guess") is True)
ok("its reason and the old line are both logged", "slow down" in out and "panel sizing" in out and "couldn't be read" in out)
E.SIZING_TOLD.clear()
r, out = run(E.sizing_base, None, False)
ok("a repeat within 10 minutes is quiet in the new line", "account read failed" not in out)


# logging can never break the caller
class Boom:
    def __str__(self):
        raise RuntimeError("boom")


ok("a note that cannot be turned into text is swallowed", run(E.log_read_failure, "x", Boom())[0] == ("ok", None))
good = E._READ_FAIL_TOLD
E._READ_FAIL_TOLD = None
ok("a broken limiter is swallowed", run(E.log_read_failure, "x", "n")[0] == ("ok", None))
state["v"] = (None, None, NOTE)
E.ACCT_CACHE.update(at=0, value=None)
r, out = run(E.cap_bets)
ok("cap_bets still raises CapUnknown (not the logging error) when logging is broken", r == ("raise", "CapUnknown"))
r, out = run(E.sizing_base, None, False)
ok("sizing_base still returns None when logging is broken", r[0] == "ok" and r[1][0] is None)
E._READ_FAIL_TOLD = good
E.print = None                                    # a print that fails
ok("a failing print is swallowed", run(E.log_read_failure, "x", "n2")[0] == ("ok", None))
del E.print
ok("no note (not set up) logs nothing", run(E.log_read_failure, "x", None)[1] == "")

# the step label: set by a local read failure, never stale on a hub-returned failure
import requests


class _Resp:
    status_code = 429


def _pages(key, kid, path, name, params=None):
    if name == "fills":
        return []
    raise requests.HTTPError(response=_Resp())


E.hub_up = lambda: False
E.CFG["kalshi_key_id"] = "k"
E.KEYFILE = os.path.abspath("t_read_fail_log.py")        # any file that exists
E.load_private_key = lambda _t: object()
E.account_pages = _pages
got = E._fetch_account()
ok("a local 429 on settlements returns the same kind of note as before", got[0] is None and "slow down" in (got[2] or ""))
ok("the failed read is recorded as settlements", E.ACCT_FAIL["step"] == "settlements")
E._READ_FAIL_TOLD = {}
r, out = run(E.log_read_failure, "x", got[2])
ok("the log line names the settlements read", "[while reading: settlements]" in out)
E.hub_up = lambda: True
E.hub_call = lambda *a, **k: {"value": [None, None, NOTE503]}
got = E._fetch_account()
ok("a hub-returned failure keeps its note", got == (None, None, NOTE503))
E._READ_FAIL_TOLD = {}
r, out = run(E.log_read_failure, "x", got[2])
ok("and carries no stale read label", "503" in out and "while reading" not in out)
E._READ_FAIL_TOLD = {}
ok("a huge note is cut, not split whole", len(run(E.log_read_failure, "x", "a b " * 500000)[1]) < 400)
