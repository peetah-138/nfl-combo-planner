# CHECK: group=engine
"""Account read resilience (issue #760): transient errors (429, 5xx, timeout, reset) get up to 2 quick retries with a
small total wait; 401 and other 4xx never retry; a hub RuntimeError becomes the normal failed-read tuple; a read that
never succeeds is still (None, None, note), which cap_bets turns into CapUnknown (fail closed, never $0)."""
import os, io, tempfile, contextlib, importlib.util
import requests
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)

E.hub_up = lambda: False
E.CFG["kalshi_key_id"] = "fake-key-id"
E.KEYFILE = os.path.join(tempfile.mkdtemp(), "k.pem"); open(E.KEYFILE, "w").write("x")
E.load_private_key = lambda text: object()
E.note_pots = lambda bal: None
sleeps = []
E._read_sleep = sleeps.append


def http(code, retry_after=None):
    r = requests.Response(); r.status_code = code
    if retry_after is not None:
        r.headers["Retry-After"] = str(retry_after)
    return requests.HTTPError(f"{code}", response=r)


calls = {"n": 0}


def install(errors):
    """Each read call pops the next scripted error (None = success)."""
    script = list(errors); calls["n"] = 0; sleeps.clear()
    E.acct_cooldown_clear()          # a 429 in an earlier case starts the shared Kalshi cooldown; each case starts fresh
    def step():
        calls["n"] += 1
        e = script.pop(0) if script else None
        if e is not None:
            raise e
    E.account_pages = lambda key, kid, path, field, params=None: (step(), [])[1]
    E.all_positions = lambda key, kid, strict=False: (step(), [])[1]
    E.account_get = lambda key, kid, path, params=None: (step(), {"balance": 5000})[1]


def run():
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        r = E._fetch_account()
    return r, buf.getvalue()


install([])
r, out = run()
ok("clean read: no retry, no wait, a real result", r[0] is not None and r[1] == 50.0 and not sleeps and calls["n"] == 4)

for label, err in (("429", http(429)), ("503", http(503)), ("timeout", requests.Timeout("t")),
                   ("connection reset", requests.ConnectionError("reset"))):
    E._READ_FAIL_TOLD.clear()
    install([err])
    r, out = run()
    ok(f"{label} then success: retried once and the read succeeds", r[0] is not None and r[1] == 50.0
       and len(sleeps) == 1 and sleeps[0] < 1 and calls["n"] == 5 and "retry" in out)

install([http(429), http(503)])
r, out = run()
ok("two failures then success: two retries, total wait under 3 s", r[0] is not None and len(sleeps) == 2 and sum(sleeps) < 3)

install([http(503)] * 10)
r, out = run()
ok("never succeeds: failed tuple with a note, bounded tries, not $0",
   r[0] is None and r[1] is None and "503" in r[2] and calls["n"] == 3 and sum(sleeps) < 3)

install([http(429, retry_after=60)])
r, out = run()
ok("Retry-After is honoured but capped at 2 s", r[0] is not None and sleeps == [2.0])

install([http(429, retry_after=2)] * 10)
r, out = run()
ok("the whole read never waits over the budget, and still fails closed",
   sum(sleeps) <= 2.5 and r[0] is None and r[1] is None)

for label, err in (("401", http(401)), ("403", http(403)), ("404", http(404)),
                   ("auth error", PermissionError("Kalshi didn't accept your API key."))):
    install([err])
    r, out = run()
    ok(f"{label} is never retried", r[0] is None and r[1] is None and r[2] and not sleeps and calls["n"] == 1)

install([RuntimeError("The Mac couldn't place that.")])
r, out = run()
ok("hub RuntimeError returns the failed tuple with a note, no crash, no retry",
   r[0] is None and r[1] is None and "Mac" in r[2] and "place" not in r[2] and not sleeps)
ok("it records which read failed", E.ACCT_FAIL["step"] == "fills")

# fail closed: cap_bets raises CapUnknown for every failure kind and never treats it as $0
for err in (RuntimeError("x"), http(503), http(401)):
    install([err] * 10)
    E.ACCT_CACHE.update(at=0, value=None)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            res = ("ok", E.cap_bets())
        except Exception as e:
            res = ("raise", type(e).__name__)
    ok(f"cap_bets fails closed when the read fails ({type(err).__name__})", res == ("raise", "CapUnknown"))

# the retry log line is rate limited
E._READ_FAIL_TOLD.clear()
install([http(503)])
r, out = run()
install([http(503)])
r, out2 = run()
ok("a repeat retry line within 10 minutes is not logged again", "retry" in out and out2 == "")
