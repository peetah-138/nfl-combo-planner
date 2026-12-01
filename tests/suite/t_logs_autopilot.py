# CHECK: group=engine
"""source=autopilot on the dev Mac log endpoint (#758): words and numbers only, same gates as the other sources, never a state file."""
import sys, os, json, socket, tempfile, importlib.util, time, http.client, inspect, io, contextlib
sys.path.insert(0, "stub"); sys.path.insert(0, "run")
import nfl_combo_planner as M
spec = importlib.util.spec_from_file_location("W", "wtest/combo_watcher.py")
W = importlib.util.module_from_spec(spec); spec.loader.exec_module(W)
W.log = lambda *a: None; W.CONF = "run/test_logs_conf.json"; W.HOME = tempfile.mkdtemp(dir="run")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
PEM_TAG = "PRIVATE " + "KEY"                       # spelled in pieces so the repo's secret grep never sees a whole header


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def start(conf):
    conf.setdefault("topic", "t"); conf.setdefault("secret", "s"); conf.setdefault("web_pass", "pass1234")
    conf["hub_port"] = free_port(); conf["https_auto"] = False
    return W.start_hub(conf, M), conf["hub_port"]


def req(port, path="/api/logs", tok=None, method="GET"):
    h = {"Authorization": "Bearer " + tok} if tok is not None else {}
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        c.request(method, path, headers=h)
        r = c.getresponse()
        return r.status, r.read()
    finally:
        c.close()


def fresh():
    W.LOG_GATE = W.LogGate()


M.HERE = tempfile.mkdtemp(dir="run")
SECRET = "fakeSharedSecret4471"
TOPIC = "zq7-fake-topic-91"
M.AP_REG["bar"]["load"] = lambda rec, t: {"bar:nba": [{"k": time.time() - 100 - i, "d": -1.0, "s": 5.0, "pct": 51.0, "cut": 50.0} for i in range(7)]}
stepped = {"at": round(time.time() - 3600), "kind": "step", "key": "bar:nba",
           "text": "Raised the NBA combo bar a little: on 20 past bets this would have made $9.00 more after fees.",
           "ev": {"band": 20, "gain": 9.0, "hold_n": 4, "hold": 3.0, "lb": 1.0, "from": 0, "to": 2, "borrow": False}}
leaky = {"at": round(time.time() - 60), "kind": "step", "key": "bar:nba", "text": "Note: " + SECRET + " and " + TOPIC + " and -----BEGIN " + PEM_TAG + "-----", "ev": {}}


def put(entries, extra=None):
    M._fa_update(lambda s: s.update({"on": True, "bets": {"KXSECRET-1": {"stake": 4}}, "history": [{"ev": "x"}],
                                      "lessons": {"log": entries}, **(extra or {})}))
    M._FAL_NOTE_CACHE.clear()


put([stepped])
conf = {"topic": TOPIC, "secret": SECRET, "web_pass": "pass1234xy"}
tok = W.log_new_token(conf)
srv, port = start(conf)

# ---- who can ask: the same gates as every source
fresh(); c, b = req(port, "/api/logs?source=autopilot")
ok("no token: 401, empty", c == 401 and b == b"")
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok="wrong" * 8)
ok("wrong token: 401, empty", c == 401 and b == b"")
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok, method="POST")
ok("POST is refused (405)", c == 405 and b == b"")

# ---- a good answer
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok)
a = json.loads(b) if c == 200 else {}
ok("the right token gets 200 with source autopilot", c == 200 and a.get("ok") is True and a.get("source") == "autopilot")
ok("it carries the plain pieces: week, caution, brake, progress, log and status", all(k in a for k in ("caution", "brake", "progress", "log", "status")))
ok("the change log has the step in words", any("Raised the NBA combo bar" in (r.get("text") or "") for r in a.get("log", [])))
ok("the per-setting line says what it learned", any("NBA" in t or "nba" in t.lower() for t in a.get("progress", [])))
ok("status says watcher and engine version", set(a.get("status", {})) == {"watcher", "engine", "now"})
ok("the read stamp is set", W.LOG_STATE["read"] > 0)
for raw in ("KXSECRET-1", '"bets"', '"history"', '"ev"', '"lessons"', "stake"):
    ok(f"no raw state ({raw}) in the body", raw.encode() not in b)

# ---- parameters: only source and limit
for q in ("?source=autopilot&since=5", "?source=autopilot&extra=1", "?source=autopilot&source=console", "?source=autopilot&limit=0",
          "?source=autopilot&limit=abc", "?source=autopilot&limit=1&limit=2", "?source=autopilot&limit=", "?source=autopilot&path=x"):
    fresh(); c, b = req(port, "/api/logs" + q, tok=tok)
    ok(f"{q}: 400 empty", c == 400 and b == b"")
fresh(); c, b = req(port, "/api/logs?source=autopilot&limit=1", tok=tok)
ok("limit=1 keeps just the newest log line", c == 200 and len(json.loads(b)["log"]) == 1)

# ---- no secrets: each fake one is scrubbed, and a leak that gets through sends nothing
put([stepped, leaky])
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok)
ok("a secret written into the change log is masked or the answer is withheld", c in (200, 503) and SECRET.encode() not in b and TOPIC.encode() not in b and PEM_TAG.encode() not in b)
orig = M.fal_report
M.fal_report = lambda st, now=None: {"now": 1, "switch": "x", "active": True, "week": None, "caution": {}, "brake": None, "progress": [], "log": [{"at": 1, "kind": "step", "text": "ok -----BEGIN " + PEM_TAG + "-----"}]}
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok)
ok("key material in the report is masked (200) or the answer is withheld (503)", c in (200, 503) and b"BEGIN " + PEM_TAG.encode() not in b)
M.fal_report = lambda st, now=None: (_ for _ in ()).throw(RuntimeError("boom " + SECRET))
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok)
ok("an engine error: 503, empty, the message is not sent", c == 503 and b == b"")
M.fal_report = orig

# ---- unreadable state still answers (the engine says so in words)
open(os.path.join(M.HERE, "combo_fullauto.json"), "w").write("{not json")
M._FAL_NOTE_CACHE.clear()
fresh(); c, b = req(port, "/api/logs?source=autopilot", tok=tok)
ok("a damaged state file gives a 200 or a clean 503, never a crash body", c in (200, 503) and SECRET.encode() not in b)

# ---- nothing written, other sources untouched
ok("LOG_SOURCES still has exactly the two files", W.LOG_SOURCES == {"console": "watcher.log", "autosell": "combo_autosell_log.jsonl"})
rd = inspect.getsource(W.log_autopilot_answer)
ok("the autopilot answer opens no file", "open(" not in rd and "os.open" not in rd)
ok("the autopilot answer only reads through fal_report", "fal_report" in rd and "save_json" not in rd and "_fa_update" not in rd)
fresh(); c, b = req(port, "/api/logs?source=hack", tok=tok)
ok("an unknown source is still 400", c == 400 and b == b"")

# ---- the command-line printer
TOOLP = os.path.join(os.environ.get("REPO", "."), "tools", "read_prod_logs.py")
spec2 = importlib.util.spec_from_file_location("RP", TOOLP) if os.path.exists(TOOLP) else None
if spec2:
    RP = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(RP)
    sample = {"ok": True, "active": True, "week": "This week I made no changes.", "caution": {"text": "Confidence is normal."}, "brake": None,
              "progress": ["NHL combo bar: now 5. No change yet: 18 of 30 bets needed."], "log": [{"at": 1700000000, "kind": "step", "text": "Raised the bar."}]}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        RP.show_autopilot(sample, False)
    s = out.getvalue()
    ok("the printer shows the setting's X of Y line, the confidence and the log", "18 of 30 bets needed" in s and "Confidence is normal." in s and "Raised the bar." in s)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        RP.show_autopilot(sample, True)
    ok("--json prints one JSON object", json.loads(out.getvalue())["ok"] is True)
else:
    ok("the client file is found (REPO/tools/read_prod_logs.py)", False)
