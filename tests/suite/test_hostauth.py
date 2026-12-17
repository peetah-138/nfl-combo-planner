# CHECK: group=page secs=20
"""Request authentication for the hub and the browser copy of the planner (hardening after a security review).
A) DNS rebinding: the hub answers only requests whose Host header is one it expects (loopback, a literal IP, this
   machine's own names, its Tailscale name), and is_local also needs a loopback Host, so a web page that points its own
   name at 127.0.0.1 cannot get a passcode-free session.
B) The web app on 8766 refuses any request without the hub proxy's per-process secret (constant-time compare, closed
   when no secret is known), a loopback Host, a cross-site Origin / Sec-Fetch-Site, and a POST that is not
   application/json (a text/plain form POST needs no CORS preflight).
Includes mutants: each check is switched off in turn and the test's own predicate must then fail.
Nothing here can order anything: the only action sent is an unknown one."""
import sys, os, time, threading, json, socket
exec(open("test_webapp_pw.py").read().split('sys.argv = ["combo_watcher.py", "--webapp"]')[0])
sys.argv = ["combo_watcher.py", "--webapp"]
import importlib.util
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
real_load = W.load_engine
AA = {}
def load():
    AA["A"] = real_load()
    return AA["A"]
W.load_engine = load
threading.Thread(target=W.webapp_main, daemon=True).start(); __import__("upwait").wait_up()
PORT = os.environ.get("CW_WEBAPP_PORT", "8766")
B = "http://127.0.0.1:" + PORT
bad_n = []
def ok(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: bad_n.append(name)

# the check suite waives the secret in a throwaway home; this test proves the check itself
os.environ.pop("CW_WEBAPP_TEST_OPEN", None)
os.environ.pop("CW_WEBAPP_SECRET", None)
W._WEBAPP_SECRET = ""
SECRET = W.webapp_secret()                      # what the hub would send (made once per process)
ok("the secret is long and random", len(SECRET) >= 32 and SECRET == W.webapp_secret())
J = {"Content-Type": "application/json"}
def H(**extra): return dict({"X-CW-Secret": SECRET, "X-CW": "x"}, **extra)
ACT = {"a": "no_such_action"}                   # reaches api_act and is answered "Unknown action": nothing is done
def post(body, headers, data=None):
    return requests.post(B + "/app/api/act", data=data if data is not None else json.dumps(body), headers=headers, timeout=60)

# ---- the web app
r = post(ACT, dict(J, **H()))
ok("web app: right secret, JSON, plain Host: the act runs", r.status_code == 200 and r.json().get("msg") == "Unknown action.")
PPS = {"a": "pool_status"}                      # the Pool setup panel's own call (read-only): same JSON POST the page's api() helper sends
r = post(PPS, dict(J, **H()))
ok("web app: the Pool setup panel's JSON POST works with the secret and a loopback Host", r.status_code == 200 and "ok" in r.json())
r = post(None, {"Content-Type": "text/plain", "X-CW-Secret": SECRET}, data=json.dumps(PPS))
ok("web app: the panel's call as text/plain is refused (415)", r.status_code == 415)
r = post(PPS, dict(J, **{"X-CW": "x"}))
ok("web app: the panel's call without the secret is refused (403)", r.status_code == 403 and r.content == b"")
r = post(PPS, dict(J, **H(Host="evil.example")))
ok("web app: the panel's call with a rebinding Host is refused (421)", r.status_code == 421)
r = requests.get(B + "/app/api/settings?lg=nba", headers=H(), timeout=60)
ok("web app: right secret GET works", r.status_code == 200 and "values" in r.json())
r = requests.get(B + "/app/api/settings?lg=nba", headers={"Host": f"localhost:{PORT}", "X-CW-Secret": SECRET}, timeout=60)
ok("web app: Host localhost:port is fine", r.status_code == 200)
r = post(ACT, dict(J, **{"X-CW": "x"}))
ok("web app: missing secret on a JSON POST is refused (403, empty)", r.status_code == 403 and r.content == b"")
r = post(ACT, dict(J, **H(**{"X-CW-Secret": "wrong" + SECRET})))
ok("web app: a wrong secret is refused", r.status_code == 403 and r.content == b"")
r = post(ACT, dict(J, **H(**{"X-CW-Secret": SECRET[:-1]})))
ok("web app: a near-miss secret is refused", r.status_code == 403)
r = requests.get(B + "/app/api/live", timeout=60)
ok("web app: GET /app/api/live without the secret is refused", r.status_code == 403 and r.content == b"")
r = requests.get(B + "/app", timeout=60)
ok("web app: the page itself needs the secret too", r.status_code == 403)
r = post(None, {"Content-Type": "text/plain", "X-CW-Secret": SECRET}, data=json.dumps({"a": "buy"}))
ok("web app: a text/plain POST (the no-preflight form trick) is refused even with the secret", r.status_code == 415)
r = post(None, {"Content-Type": "text/plain"}, data=json.dumps({"a": "buy"}))
ok("web app: a text/plain POST with no secret is refused", r.status_code in (403, 415) and r.content == b"")
r = post(None, {"X-CW-Secret": SECRET}, data=json.dumps(ACT))
ok("web app: a POST with no Content-Type is refused", r.status_code == 415)
r = post(None, {"Content-Type": "application/x-www-form-urlencoded", "X-CW-Secret": SECRET}, data="a=buy")
ok("web app: a urlencoded form POST is refused", r.status_code == 415)
r = post(ACT, dict(J, **H(**{"Content-Type": "application/json; charset=utf-8"})))
ok("web app: application/json with a charset is accepted", r.status_code == 200)
for host in ("evil.example", f"evil.example:{PORT}", "127.0.0.1.evil.example", "192.168.1.5", "", "localhost.evil.example"):
    r = post(ACT, dict(J, **H(**{"Host": host})))
    ok(f"web app: rebinding-style / wrong Host {host!r} is refused (421, empty)", r.status_code == 421 and r.content == b"")
r = post(ACT, dict(J, **H(Origin="http://evil.example")))
ok("web app: a cross-origin POST (Origin evil.example) is refused even with the secret", r.status_code == 403)
r = post(ACT, dict(J, **H(Origin="null")))
ok("web app: Origin null (sandboxed frame) is refused", r.status_code == 403)
r = post(ACT, dict(J, **H(**{"Sec-Fetch-Site": "cross-site"})))
ok("web app: Sec-Fetch-Site cross-site is refused", r.status_code == 403)
r = post(ACT, dict(J, **H(**{"Sec-Fetch-Site": "same-site"})))
ok("web app: Sec-Fetch-Site same-site (another subdomain) is refused", r.status_code == 403)
r = requests.get(B + "/app/api/live", headers=H(Origin="http://evil.example"), timeout=60)
ok("web app: a cross-origin GET of the API is refused", r.status_code == 403)
r = post(ACT, dict(J, **H(Origin=B, **{"Sec-Fetch-Site": "same-origin"})))
ok("web app: a same-origin browser POST (Origin = this host, Sec-Fetch-Site same-origin) passes", r.status_code == 200)
r = post(ACT, dict(J, **H(**{"X-CW-Secret": ""})))
ok("web app: an empty secret is refused", r.status_code == 403)

# fail closed: no secret known anywhere in the process
W._WEBAPP_SECRET = ""
r = post(ACT, dict(J, **H(**{"X-CW-Secret": ""})))
ok("web app: with no secret known, an empty header is refused (fail closed)", r.status_code == 403)
r = post(ACT, dict(J, **H(**{"X-CW-Secret": "anything"})))
ok("web app: with no secret known, any header is refused (fail closed)", r.status_code == 403)
W._WEBAPP_SECRET = SECRET
# the test-suite waiver works in a throwaway home and is ignored in a real install folder
os.environ["CW_WEBAPP_TEST_OPEN"] = "1"
r = requests.get(B + "/app/api/settings?lg=nba", timeout=60)
ok("waiver: in a throwaway home the check suite may skip the secret", r.status_code == 200)
real_home = W.HOME
W.HOME = os.path.expanduser("~/combowatch")
r = requests.get(B + "/app/api/settings?lg=nba", timeout=60)
ok("waiver: ignored in a real install folder (still refused)", r.status_code == 403)
W.HOME = real_home
os.environ.pop("CW_WEBAPP_TEST_OPEN")

# ---- mutants of the web app's checks: switch one off, the matching predicate must flip
def mutant(name, attr, fake, predicate):
    real = getattr(W, attr)
    setattr(W, attr, fake)
    try:
        caught = predicate()
    finally:
        setattr(W, attr, real)
    ok(f"mutant {name}: the test notices", caught)
ok("mutant sanity: nothing is mutated now", post(ACT, dict(J, **{"X-CW": "x"})).status_code == 403)
mutant("secret check always true", "webapp_secret_ok", lambda g: True, lambda: post(ACT, dict(J, **{"X-CW": "x"})).status_code == 200)
mutant("Host ignored", "host_of", lambda h: "127.0.0.1", lambda: post(ACT, dict(J, **H(Host="evil.example"))).status_code == 200)
mutant("cross-origin check off", "cross_origin", lambda h: False, lambda: post(ACT, dict(J, **H(Origin="http://evil.example"))).status_code == 200)
# (content-type has no function of its own: prove the 415 is the Content-Type, not the secret or the Host)
ok("content-type is the only thing refusing text/plain: the same request as JSON passes",
   post(None, {"Content-Type": "text/plain", "X-CW-Secret": SECRET}, data=json.dumps(ACT)).status_code == 415
   and post(ACT, dict(J, **H())).status_code == 200)

# ---- the Host and origin helpers
class FakeH:
    def __init__(s, host=None, peer="127.0.0.1", **hdrs):
        s.headers = {k.replace("_", "-"): v for k, v in hdrs.items()}
        if host is not None: s.headers["Host"] = host
        s.headers = type("Hd", (dict,), {"get": lambda self, k, d=None: next((v for kk, v in self.items() if kk.lower() == k.lower()), d)})(s.headers)
        s.client_address = (peer, 1234)
for host, want in (("127.0.0.1:8765", "127.0.0.1"), ("localhost", "localhost"), ("LOCALHOST:7373", "localhost"), ("[::1]:8765", "[::1]"),
                   ("[::1]", "[::1]"), ("Air.local.", "air.local"), ("evil.example:80", "evil.example"), ("a b", ""), ("x/y", ""),
                   ("a@b", ""), ("host:notaport", ""), ("[::1", ""), ("[::1]x", ""), ("", ""), (None, "")):
    ok(f"host_of({host!r}) == {want!r}", W.host_of(FakeH(host)) == want)
ok("is_local: from 127.0.0.1 with a loopback Host", W.is_local(FakeH("127.0.0.1:8765")) and W.is_local(FakeH("localhost")) and W.is_local(FakeH("[::1]:8765")))
ok("is_local: rebinding page (127.0.0.1 peer, Host evil.example) is NOT local", not W.is_local(FakeH("evil.example:8765")))
ok("is_local: no Host is NOT local", not W.is_local(FakeH(None)))
ok("is_local: the Mac's own name or LAN IP in Host is NOT local", not W.is_local(FakeH("192.168.1.5")) and not W.is_local(FakeH(socket.gethostname())))
ok("is_local: forwarding headers still make it not local", not W.is_local(FakeH("127.0.0.1", X_Forwarded_For="1.2.3.4")))
ok("is_local: a non-loopback peer is not local", not W.is_local(FakeH("127.0.0.1", peer="10.0.0.2")))
mutant("is_local ignores Host", "host_of", lambda h: "127.0.0.1", lambda: W.is_local(FakeH("evil.example")))
conf0 = {"https": {"state": "on", "url": "https://air.tail1234.ts.net"}, "hub_hosts": ["Pi.Home.Lan"]}
for host, want in (("127.0.0.1:8765", True), ("localhost:7373", True), ("[::1]:8765", True), ("100.101.102.103:7373", True),
                   ("192.168.1.20:8765", True), ("[fd7a:115c:a1e0::1]:8765", True),
                   ("air.tail1234.ts.net", True), ("air", True), ("pi.home.lan:8765", True),
                   (socket.gethostname().lower(), True), (socket.gethostname().split(".")[0].lower() + ".local", True),
                   ("evil.example", False), ("evil.example:8765", False), ("127.0.0.1.evil.example", False),
                   ("other.tail9999.ts.net", False), ("air.tail1234.ts.net.evil.example", False), ("", False), (None, False)):
    ok(f"hub_host_allowed({host!r}) is {want}", W.hub_host_allowed(FakeH(host), conf0) is want)
ok("hub_host_allowed: a *.ts.net name is accepted while this Mac's own Tailscale name is still unknown",
   W.hub_host_allowed(FakeH("air.tail1234.ts.net"), {}) and not W.hub_host_allowed(FakeH("evil.example"), {}))
ok("cross_origin: no headers = not cross-origin (phone app, proxy, curl)", not W.cross_origin(FakeH("127.0.0.1:1")))
ok("cross_origin: Origin on the same host (any scheme, port) = fine",
   not W.cross_origin(FakeH("air.tail1234.ts.net", Origin="https://air.tail1234.ts.net"))
   and not W.cross_origin(FakeH("100.1.2.3:8765", Origin="http://100.1.2.3:8765")))
ok("cross_origin: another host, null, cross-site and same-site are cross-origin",
   W.cross_origin(FakeH("a.ts.net", Origin="https://b.example")) and W.cross_origin(FakeH("a", Origin="null"))
   and W.cross_origin(FakeH("a", Sec_Fetch_Site="cross-site")) and W.cross_origin(FakeH("a", Sec_Fetch_Site="same-site"))
   and not W.cross_origin(FakeH("a", Sec_Fetch_Site="same-origin")) and not W.cross_origin(FakeH("a", Sec_Fetch_Site="none")))
ok("cross_origin: Origin null is refused whatever Sec-Fetch-Site says",
   all(W.cross_origin(FakeH("a", Origin="null", **sf)) for sf in ({}, {"Sec_Fetch_Site": "same-origin"}, {"Sec_Fetch_Site": "cross-site"},
                                                                    {"Sec_Fetch_Site": "same-site"}, {"Sec_Fetch_Site": "none"})))
ok("cross_origin: a real same-host Origin with no Sec-Fetch-Site (plain http) is fine; a foreign one is not",
   not W.cross_origin(FakeH("100.1.2.3:8765", Origin="http://100.1.2.3:8765")) and W.cross_origin(FakeH("a", Origin="https://evil.example", Sec_Fetch_Site="same-origin")))

# ---- the hub
s0 = socket.socket(); s0.bind(("127.0.0.1", 0)); HP = s0.getsockname()[1]; s0.close()
conf = {"topic": "t", "secret": "s", "hub_port": HP, "web_pass": "pass1234", "https_auto": False,
        "https": {"state": "on", "url": "https://air.tail1234.ts.net"}}
srv = W.start_hub(conf, AA["A"])
HB = f"http://127.0.0.1:{HP}"
HOST_MSG = b"This address isn't one your Mac recognises. Open the app from your Combo Watcher link.\n"     # spelled out here, not read from W: the test proves the words
ORIGIN_MSG = b"That request came from another web page, so it was refused. Open the app from your Combo Watcher link.\n"
def hub(method, path, headers=None, **kw):
    return requests.request(method, HB + path, headers=headers or {}, allow_redirects=False, timeout=90, **kw)
r = hub("GET", "/")
ok("hub: the Mac itself (loopback Host, no forwarding) still gets a session with no passcode",
   r.status_code == 303 and "cw=" in (r.headers.get("Set-Cookie") or ""))
ck = r.headers["Set-Cookie"].split("cw=")[1].split(";")[0]
r = hub("GET", "/", {"Cookie": f"cw={ck}", "Accept": "text/html"})
ok("hub: that session opens the app through the proxy (the proxy sends the secret)", r.status_code == 200 and b"__CWTOK__" not in r.content and len(r.content) > 1000)
r = hub("GET", "/app/api/settings?lg=nba", {"Cookie": f"cw={ck}", "X-CW": ck})
ok("hub: a proxied API call works end to end through the secret", r.status_code == 200 and "values" in r.json())
r = hub("POST", "/app/api/act", {"Cookie": f"cw={ck}", "X-CW": ck, "Content-Type": "application/json"}, data=json.dumps(ACT))
ok("hub: a proxied POST works end to end", r.status_code == 200 and r.json().get("msg") == "Unknown action.")
r = hub("POST", "/app/api/act", {"Cookie": f"cw={ck}", "X-CW": ck, "Origin": "http://evil.example", "Content-Type": "application/json"}, data=json.dumps(ACT))
ok("hub: a cross-origin POST through the proxy is refused (403, the short plain message)", r.status_code == 403 and r.content == ORIGIN_MSG)
r = hub("GET", "/app/api/settings?lg=nba", {"Cookie": f"cw={ck}", "X-CW": ck, "Sec-Fetch-Site": "cross-site"})
ok("hub: a cross-site fetch of the API is refused", r.status_code == 403)
r = hub("GET", "/", {"Cookie": f"cw={ck}", "Accept": "text/html", "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"})
ok("hub: a cross-site NAVIGATION (a tapped notification or link) still opens the app", r.status_code == 200)
for host in ("evil.example", f"evil.example:{HP}", "127.0.0.1.evil.example", "other.tail9999.ts.net", ""):
    for path in ("/", "/app/api/settings?lg=nba", "/once?t=x", "/sw.js", "/login"):
        r = hub("GET", path, {"Host": host, "Cookie": f"cw={ck}", "X-CW": ck})
        if not (r.status_code == 421 and r.content == HOST_MSG and "Set-Cookie" not in r.headers):
            ok(f"hub: rebinding Host {host!r} on GET {path} refused (421, the short plain message, no cookie)", False); break
    else:
        ok(f"hub: rebinding Host {host!r} is refused on every route (421, the short plain message, no cookie)", True)
r = hub("POST", "/v1", {"Host": "evil.example"}, data=b"x" * 40)
ok("hub: a rebinding Host on the phone app's own /v1 route is refused too", r.status_code == 421 and r.content == HOST_MSG)
r = hub("POST", "/login", {"Host": "evil.example", "Content-Type": "application/x-www-form-urlencoded"}, data="pass=pass1234")
ok("hub: a rebinding Host cannot log in even with the right passcode", r.status_code == 421 and "Set-Cookie" not in r.headers)
r = hub("GET", "/", {"Host": "evil.example"})
ok("hub: the rebinding page does NOT get the passcode-free local session", r.status_code == 421 and "Set-Cookie" not in r.headers)
for host in ("127.0.0.1", f"localhost:{HP}", "100.99.98.97:7373", "air.tail1234.ts.net", socket.gethostname()):
    r = hub("GET", "/nothing-here", {"Host": host})
    ok(f"hub: the phone's legitimate Host {host!r} is answered (not 421)", r.status_code != 421)
r = hub("POST", "/login", {"X-Forwarded-For": "1.2.3.4", "Host": "air.tail1234.ts.net", "Origin": "https://air.tail1234.ts.net",
                           "X-Forwarded-Proto": "https", "Content-Type": "application/x-www-form-urlencoded"}, data="pass=pass1234")
ok("hub: signing in through Tailscale's https name (same-origin Origin) works", r.status_code != 421 and r.status_code != 403)
r = hub("POST", "/login", {"X-Forwarded-For": "1.2.3.4", "Origin": "http://evil.example", "Content-Type": "application/x-www-form-urlencoded"}, data="pass=pass1234")
ok("hub: a cross-site login POST is refused", r.status_code == 403 and "Set-Cookie" not in r.headers)
mutant("hub Host allowlist off", "hub_host_allowed", lambda h, c: True,
       lambda: hub("GET", "/", {"Host": "evil.example"}).status_code != 421)   # (not 303: with the allowlist off the page still is not a local session)
mutant("hub is_local ignores Host", "host_of", lambda h: "127.0.0.1",
       lambda: hub("GET", "/", {"Host": "evil.example"}).status_code == 303)
mutant("hub cross-origin check off", "cross_origin", lambda h: False,
       lambda: hub("POST", "/app/api/act", {"Cookie": f"cw={ck}", "X-CW": ck, "Origin": "http://evil.example", "Content-Type": "application/json"},
                   data=json.dumps(ACT)).status_code == 200)
mutant("proxy sends no secret", "webapp_secret", lambda: "", lambda: hub("GET", "/app/api/settings?lg=nba", {"Cookie": f"cw={ck}", "X-CW": ck}).status_code != 200)
# ---- the secret is made once, even when threads race for it
import tempfile
def race():
    W._WEBAPP_SECRET = ""
    seen, gate = [], threading.Barrier(32)
    def go():
        gate.wait(); seen.append(W.webapp_secret())
    ts = [threading.Thread(target=go) for _ in range(32)]
    [t.start() for t in ts]; [t.join() for t in ts]
    return seen
vals = race()
ok("32 threads racing webapp_secret() all get one value", len(vals) == 32 and len(set(vals)) == 1 and len(vals[0]) >= 32)
ok("the secret already exists at import (made before the hub serves)", bool(importlib.util.module_from_spec(spec)) and
   "\nwebapp_secret()" in open("wtest/combo_watcher.py").read())
W._WEBAPP_SECRET = SECRET
import itertools
_n = itertools.count()
mutant("a secret made fresh on every call", "webapp_secret", lambda: "s%d" % next(_n), lambda: len({W.webapp_secret() for _ in range(3)}) > 1)

# ---- the waiver is an allowlist
os.environ["CW_WEBAPP_TEST_OPEN"] = "1"
tmp = tempfile.mkdtemp()
link = os.path.join(tmp, "reallink"); os.symlink(os.path.expanduser("~/combowatch"), link)
ok_home = os.path.join(tmp, "home"); os.makedirs(ok_home)
for label, path, want in (("a folder under the temp folder", ok_home, True),
                          ("the real install folder", os.path.expanduser("~/combowatch"), False),
                          ("a folder inside it", os.path.expanduser("~/combowatch/sub"), False),
                          ("a case variant of it", os.path.expanduser("~/COMBOWATCH"), False),
                          ("the Pi's folder", "/var/lib/combowatch", False),
                          ("a friend-style folder in the home", os.path.expanduser("~/combowatch-friend"), False),
                          ("a link in temp that points at the real folder", link, False),
                          ("a combodev.* name with no marker", os.path.expanduser("~/combodev.none"), False),
                          ("the filesystem root", "/", False)):
    W.HOME = path
    ok(f"waiver: {label} -> {want}", W.waiver_home_ok() is want and W.webapp_secret_ok("") is want)
W.HOME = real_home
os.environ.pop("CW_WEBAPP_TEST_OPEN")
os.environ["CW_WEBAPP_TEST_OPEN"] = "1"; W.HOME = os.path.expanduser("~/combowatch")
mutant("waiver as a denylist of one spelling", "waiver_home_ok", lambda: True, lambda: W.webapp_secret_ok(""))
W.HOME = real_home; os.environ.pop("CW_WEBAPP_TEST_OPEN")

# ---- a tap the web app refuses is answered as "starting, nothing done" (503), not a bare 403
os.environ["CW_WEBAPP_SECRET"] = "a-secret-from-before-a-restart"
r = hub("POST", "/app/api/act", {"Cookie": f"cw={ck}", "X-CW": ck, "Content-Type": "application/json"}, data=json.dumps(ACT))
ok("hub: a refused tap becomes the 503 'planner is starting, nothing was done'",
   r.status_code == 503 and "nothing was done" in r.json().get("msg", "") and r.json().get("check") is False)
r = hub("GET", "/app/api/settings?lg=nba", {"Cookie": f"cw={ck}", "X-CW": ck})
ok("hub: a refused API read in the restart gap is a 503 'starting' answer, not a bare {} (and not a 403 the page reads as signed out)",
   r.status_code == 503 and r.json().get("starting") is True and "starting" in r.json().get("msg", "") and r.headers.get("Referrer-Policy") == "same-origin")
r = hub("GET", "/", {"Cookie": f"cw={ck}", "Accept": "text/html"})
ok("hub: a refused page in the restart gap is the self-reloading 'starting' page (503)", r.status_code == 503 and b"starting on your Mac" in r.content and b"location.reload" in r.content)
os.environ.pop("CW_WEBAPP_SECRET")
# the web app's port refusing the connection altogether (it is restarting): an API read gets JSON with `error` set (never HTML the page
# cannot parse), a page gets the self-reloading page, and that page stops reloading by itself after a few tries
_wp = W.WEBAPP_PORT
_s = socket.socket(); _s.bind(("127.0.0.1", 0)); W.WEBAPP_PORT = _s.getsockname()[1]; _s.close()
r = hub("GET", "/app/api/live", {"Cookie": f"cw={ck}", "X-CW": ck})
ok("hub: a refused-connection API read is a 503 JSON with `starting` and `error` set (not HTML)",
   r.status_code == 503 and "json" in r.headers.get("Content-Type", "") and r.json().get("starting") is True and bool(r.json().get("error")))
r = hub("GET", "/", {"Cookie": f"cw={ck}", "Accept": "text/html"})
ok("hub: a refused-connection page is the 'starting' page, and it gives up reloading after a few tries",
   r.status_code == 503 and "html" in r.headers.get("Content-Type", "") and b"n<6" in r.content)
W.WEBAPP_PORT = _wp
r = hub("GET", "/", {"Host": "evil.example", "Cookie": f"cw={ck}"})
ok("hub: the refusal reply says nosniff", r.status_code == 421 and r.headers.get("X-Content-Type-Options") == "nosniff")
r = hub("POST", "/app/api/act", {"Cookie": f"cw={ck}", "X-CW": ck, "Content-Type": "application/json"}, data=json.dumps(ACT))
ok("hub: and the tap works again once the secrets match", r.status_code == 200)

# ---- the Host log: name only, once per name
logged = []
real_log = W.log
W.log = lambda *a: logged.append(" ".join(str(x) for x in a))
W._REFUSED_LOGGED.clear()
for _ in range(3): hub("GET", "/", {"Host": "evil.example"})
hub("GET", "/", {"Host": "evil<script>.example"})
W.log = real_log
ok("hub: a refused Host is logged once, name only, cleaned", sum("evil.example" in m for m in logged) == 1
   and all("<" not in m and "Cookie" not in m for m in logged) and any("evilscript.example" in m for m in logged))
# the path check uses the parsed path: a query string cannot hide /app/api
r = hub("POST", "/app/api/act?x=1", {"Cookie": f"cw={ck}", "X-CW": ck, "Origin": "http://evil.example", "Content-Type": "application/json"}, data=json.dumps(ACT))
ok("hub: a cross-origin POST with a query string is still refused", r.status_code == 403)
r = hub("GET", "/app/api/settings?lg=nba&u=/x", {"Cookie": f"cw={ck}", "X-CW": ck, "Origin": "http://evil.example"})
ok("hub: a cross-origin API GET with a query string is refused", r.status_code == 403)
# ---- the hub's pages say Referrer-Policy: same-origin (no-referrer made browsers send Origin: null on our own form POSTs)
FORM = {"Content-Type": "application/x-www-form-urlencoded", "X-Forwarded-For": "1.2.3.4"}
for label, rr in (("login page (the signed-out /)", hub("GET", "/", {"X-Forwarded-For": "1.2.3.4"})),
                  ("signed-in page (the proxied web app)", hub("GET", "/", {"Cookie": f"cw={ck}", "Accept": "text/html"})),
                  ("refused page", hub("GET", "/nothing-here", {"Cookie": f"cw={ck}", "Accept": "text/html"}))):
    ok(f"hub: the {label} carries Referrer-Policy: same-origin", rr.headers.get("Referrer-Policy") == "same-origin")
PLAIN = "http://100.99.98.97:7373"             # plain-http Tailscale IP: the browser sends the real Origin and NO Sec-Fetch-Site
r = hub("POST", "/login", dict(FORM, Host="100.99.98.97:7373", Origin=PLAIN), data="pass=pass1234")
ok("hub: /login with the real same-origin Origin and no Sec-Fetch-Site (plain http) signs in", r.status_code in (200, 302, 303) and "cw=" in (r.headers.get("Set-Cookie") or ""))
r = hub("POST", "/login", dict(FORM, Host="100.99.98.97:7373", Origin=PLAIN), data="pass=wrong-passcode")
ok("hub: the same request with a wrong passcode gets the normal failure, not 403", r.status_code not in (403, 421) and "cw=" not in (r.headers.get("Set-Cookie") or ""))
def gate_refused(r): return r.status_code == 403 and r.content == ORIGIN_MSG     # the gate's own short refusal, not the app's login page
def act_post(origin, **extra):
    return hub("POST", "/act", {"Cookie": f"cw={ck}", "Content-Type": "application/x-www-form-urlencoded", "Host": "100.99.98.97:7373",
                                "Origin": origin, **extra}, data=f"tok={ck}&do=no_such_action")   # a valid tok: past the gate the app answers 200, never its 'sign in again' 403 page
r = act_post(PLAIN)
ok("hub: /act form POST with the real same-origin Origin and no Sec-Fetch-Site passes the gate", r.status_code == 200 and r.content != ORIGIN_MSG)
for sf in ({}, {"Sec-Fetch-Site": "same-origin"}, {"Sec-Fetch-Site": "cross-site"}):
    r = hub("POST", "/login", dict(FORM, Origin="null", **sf), data="pass=pass1234")
    ok(f"hub: /login with Origin null is refused (Sec-Fetch-Site {sf.get('Sec-Fetch-Site', 'absent')})", r.status_code == 403 and "Set-Cookie" not in r.headers)
    ok(f"hub: /act with Origin null is refused (Sec-Fetch-Site {sf.get('Sec-Fetch-Site', 'absent')})", gate_refused(act_post("null", **sf)))
r = hub("POST", "/login", dict(FORM, Origin="http://evil.example", **{"Sec-Fetch-Site": "same-origin"}), data="pass=pass1234")
ok("hub: /login with a foreign Origin is refused even claiming same-origin", r.status_code == 403 and "Set-Cookie" not in r.headers)
r = act_post("http://evil.example")
ok("hub: /act with a foreign Origin is refused by the gate", gate_refused(r))
# mutants
import re as _re
real_cross = W.cross_origin
def accept_null(h):
    return False if (h.headers.get("Origin") or "").strip().lower() == "null" else real_cross(h)
mutant("hub accepts Origin null", "cross_origin", accept_null,
       lambda: hub("POST", "/login", dict(FORM, Origin="null"), data="pass=pass1234").status_code != 403)
mutant("hub accepts Origin null on /act", "cross_origin", accept_null, lambda: not gate_refused(act_post("null")))
mutant("hub refuses the real same-origin Origin", "cross_origin", lambda h: bool((h.headers.get("Origin") or "").strip()) or real_cross(h),
       lambda: hub("POST", "/login", dict(FORM, Host="100.99.98.97:7373", Origin=PLAIN), data="pass=pass1234").status_code == 403)
mutant("hub accepts a foreign Origin", "cross_origin", lambda h: False,
       lambda: hub("POST", "/login", dict(FORM, Origin="http://evil.example"), data="pass=pass1234").status_code != 403)
_src = open("wtest/combo_watcher.py").read()
ok("mutant: the test notices a no-referrer header in the source",
   'send_header("Referrer-Policy", "same-origin")' in _src and 'send_header("Referrer-Policy", "no-referrer")' not in _src
   and not (hub("GET", "/login", {"X-Forwarded-For": "1.2.3.4"}).headers.get("Referrer-Policy") == "no-referrer"))
print("PASS" if not bad_n else "FAIL: %d checks failed" % len(bad_n))
if bad_n: sys.exit(1)       # the runner reads the exit status too (a FAIL line alone used to leave CI green)
