# CHECK: group=engine
# The Pool setup panel (Settings): a phone-safe, opt-in way to do the shared pool's setup steps (docs/POOL_RUNBOOK.md "From the phone").
#  A  registration: the kill switch `pool_panel_off` in all six places + the Settings toggle, files in the manifest, the watcher route
#  B  who may call: kill switch, opt-in off blocks a phone, only the Mac can turn the opt-in ON, junk opt-in file = off, backup role refuses
#  C  strict patterns (a trailing newline never passes) and fixed argv lists (no shell, -I, minimal env, no path from the request)
#  D  make key: never overwrites, records only the PUBLIC key, keeps the other settings, no secret in the answer
#  E  approve: two taps, single-use, id-bound, expiring; only the marker line is trusted
#  F  invite: name checked, gh must be signed in, existing file refused, only the path comes back, never the contents
#  G  rate limit and the value-free log line; no secret anywhere (responses, log, state file)
#  H  /api/logs stays read-only; mutants (each must be caught)
import os, sys, re, json, stat, importlib.util, tempfile, traceback, time
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
PPJ = open("wtest/spa/poolpanel.js", encoding="utf-8").read()
MAN = open("wtest/spa/MANIFEST.json", encoding="utf-8").read()
PUB = "ab" * 32
SECRET = "SENTINELPRIVATESEED"
INVITE_BODY = "SENTINELINVITEBODY"
PID = "0123456789abcdef"
REMOTE = "git@github.com:peetah-138/combo-shared-pool.git"
LOG = []
E.console_note = lambda m: LOG.append(str(m))


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


class Fake:
    """Stands in for subprocess: records argv, plays the three tools."""
    def __init__(self, home):
        self.home, self.calls, self.gh = home, [], 0
        self.approve_ok, self.invite_ok = True, True

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        if argv[0].endswith("gh"):
            return self.gh, "Logged in to github.com as " + SECRET
        if "--init-key" in argv:
            p = argv[argv.index("--init-key") + 1]
            fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, SECRET.encode()); os.close(fd)
            return 0, "RESULT analyst_key written; public key (share it): " + PUB + "\n"
        if "--pubkey" in argv:
            return 0, "RESULT analyst_pubkey " + PUB + "\n"
        if "--approve" in argv:
            return (0, "RESULT approved 1 install(s); 1 approved in total\n") if self.approve_ok else (1, "boom " + SECRET)
        if "--name" in argv:
            if not self.invite_ok:
                return 1, "x"
            n = argv[argv.index("--name") + 1]
            p = os.path.join(self.home, "combo-pool-invite-%s.txt" % n)
            try:
                fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            except FileExistsError:
                return 1, ""
            os.write(fd, INVITE_BODY.encode()); os.close(fd)
            return 0, "RESULT pool_invite written\nInvite file: " + p + "\n" + INVITE_BODY + "\n"
        return 1, ""


def fresh(off=False, remote=REMOTE, tools=True, backup=False):
    home = tempfile.mkdtemp()
    os.environ["HOME"] = home
    E.HERE = os.path.join(home, "app"); os.makedirs(E.HERE)
    saved = os.path.join(E.HERE, "saved.json")
    open(saved, "w").write(json.dumps({"pool_panel_off": True} if off else {}))
    E.MAIN_SAVED = saved
    E._GATE_CACHE.clear()
    E.ROLE_BACKUP = backup
    if remote:
        open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps({"remote": remote, "mode": "keep-me"}))
    if tools:
        d = os.path.join(home, "nfl-combo-planner", "tools"); os.makedirs(d)
        for n in ("pool_analyze.py", "pool_invite.py"):
            open(os.path.join(d, n), "w").write("# fake\n")
    fk = Fake(home)
    E.PP.update(runner=fk, gh_at=0.0, gh=False, confirm={})
    E.PP_GH = (sys.executable,)          # any executable file counts as "gh found"; the fake runner answers
    E.PP_GH = (os.path.join(home, "gh"),)
    open(E.PP_GH[0], "w").write("#!/bin/sh\n"); os.chmod(E.PP_GH[0], 0o755)
    del LOG[:]
    return home, fk


def opt_on():
    open(os.path.join(E.HERE, E.PP_STATE), "w").write(json.dumps({"phone": True}))


def everything(*objs):
    return json.dumps(objs, default=str) + "\n".join(LOG)


def func_src(name):
    i = ENG.index("\ndef %s(" % name) + 1
    j = ENG.index("\n\n\n", i)
    return ENG[i:j] + "\n"


def mutated(name, old, new):
    real = getattr(E, name)
    src = func_src(name)
    if src.count(old) != 1:
        return None
    exec(src.replace(old, new), E.__dict__)
    m = getattr(E, name)
    setattr(E, name, real)
    return m


def A():
    for where, txt in (("CFG", ENG), ("engine", ENG), ("watcher", WAT)):
        ok("A kill switch named in " + where, txt.count("pool_panel_off") >= 1)
    ok("A CFG default False", re.search(r'"pool_panel_off": False,', ENG) is not None)
    ok("A SHARED_KEYS + WATCHER_SYNCED", len(re.findall(r'"health_digest_off", "pool_panel_off"', ENG)) == 2)
    ok("A watcher SYNCED + SET_KEYS", len(re.findall(r'"health_digest_off", "pool_panel_off"', WAT)) == 2)
    ok("A engine settings page switch", 'switch("pool_panel_off"' in ENG)
    ok("A SPA toggle", "tgl('pool_panel_off'" in SET)
    ok("A manifest lists the panel files", '"poolpanel.js"' in MAN and '"poolpanel.css"' in MAN)
    ok("A watcher routes pool_ taps to pp_act", 'startswith("pool_")' in WAT and "A.pp_act(" in WAT)
    ok("A the phone opt-in is not a Settings key", "combo_poolpanel" not in WAT and '"phone"' not in re.search(r"SET_KEYS\s*=.*", WAT).group(0))


def B():
    fresh()
    ok("B phone refused when opt-in off", E.pp_act({"a": "pool_make_key"}, False)["ok"] is False)
    ok("B phone status says off, no detail", "can_act" in E.pp_act({"a": "pool_status"}, False) and E.pp_act({"a": "pool_status"}, False)["can_act"] is False)
    ok("B Mac may act with opt-in off", E.pp_gate(True) is None)
    r = E.pp_act({"a": "pool_phone_set", "on": True}, False)
    ok("B a phone can't turn the opt-in on", r["ok"] is False and E.pp_phone_on() is False)
    r = E.pp_act({"a": "pool_phone_set", "on": True}, True)
    ok("B the Mac turns it on", r.get("ok") is not False and E.pp_phone_on() is True)
    ok("B phone allowed once on", E.pp_gate(False) is None)
    r = E.pp_act({"a": "pool_phone_set", "on": False}, False)
    ok("B a phone can turn it off", E.pp_phone_on() is False)
    for junk in ("1", '"yes"', "[]", '{"phone": "true"}', '{"phone": 1}', "{not json"):
        open(os.path.join(E.HERE, E.PP_STATE), "w").write(junk)
        ok("B junk opt-in file = off: " + junk[:12], E.pp_phone_on() is False and E.pp_gate(False) is not None)
    fresh(off=True); opt_on()
    ok("B kill switch stops the Mac", E.pp_gate(True) is not None and E.pp_act({"a": "pool_make_key"}, True)["ok"] is False)
    ok("B kill switch stops a phone with opt-in on", E.pp_gate(False) is not None)
    ok("B kill switch blocks turning the opt-in on", E.pp_act({"a": "pool_phone_set", "on": True}, True)["ok"] is False)
    fresh(backup=True)
    ok("B the backup copy refuses", E.pp_gate(True) is not None)
    fresh(); open(E.MAIN_SAVED, "w").write("[1,2]")
    ok("B unreadable settings = refused", E.pp_gate(True) is not None)
    fresh()
    ok("B unknown tap refused", E.pp_act({"a": "pool_run", "cmd": "ls"}, True)["ok"] is False and not E.PP["runner"].calls)
    ok("B nothing raises on junk input", E.pp_act({"a": None}, True)["ok"] is False and E.pp_act({}, False)["ok"] is False)


def C():
    for good in (PID, "f" * 16):
        ok("C id ok " + good, E.PP_PSEUDO.fullmatch(good) is not None)
    for bad in (PID + "\n", PID[:-1], PID.upper(), PID + "0", "../" + PID, " " + PID, "", "g" * 16):
        ok("C id refused %r" % bad, E.PP_PSEUDO.fullmatch(bad) is None)
    for bad in ("a b", "a/b", "a\n", "", "x" * 31, "a;rm", "..", "a.b", "$(x)"):
        ok("C name refused %r" % bad, E.PP_NAME.fullmatch(bad) is None)
    ok("C name ok", E.PP_NAME.fullmatch("Bob_2-x") is not None)
    home, fk = fresh(); opt_on()
    for bad in (PID + "\n", "x", None, 5, ["a"]):
        ok("C ask refuses %r" % (bad,), E.pp_act({"a": "pool_approve_ask", "id": bad}, False)["ok"] is False)
    ok("C invite refuses a bad name, runs nothing", E.pp_act({"a": "pool_invite", "name": "a b"}, False)["ok"] is False and not fk.calls)
    E.pp_act({"a": "pool_make_key"}, False)
    E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    n = E.PP["confirm"]["nonce"]
    E.pp_act({"a": "pool_approve", "id": PID, "nonce": n}, False)
    fk.gh = 0
    E.pp_act({"a": "pool_invite", "name": "bob"}, False)
    argvs = [c for c in fk.calls if not c[0].endswith("gh")]
    ok("C argv lists are lists of plain strings", argvs and all(isinstance(c, list) and all(isinstance(x, str) for x in c) for c in fk.calls))
    ok("C own interpreter with -I", all(c[0] == sys.executable and c[1] == "-I" for c in argvs))
    ok("C tools come from the app-found checkout", all(c[2].startswith(os.path.join(home, "nfl-combo-planner", "tools")) for c in argvs))
    ok("C gh only asked for its exit code (auth status)", any(c[1:] == ["auth", "status"] for c in fk.calls if c[0].endswith("gh")))
    ok("C no shell and no --out in the source", "shell=True" not in func_src("pp_run") and '"--out"' not in func_src("pp_invite"))
    ok("C minimal env", set(E._pp_env()) <= {"PATH", "HOME", "LANG", "GIT_TERMINAL_PROMPT", "GH_PROMPT_DISABLED", "NO_COLOR", "TMPDIR"})
    ok("C the child gets -I env and a new session", "start_new_session=True" in func_src("pp_run") and "env=_pp_env()" in func_src("pp_run"))


def D():
    home, fk = fresh(); opt_on()
    r = E.pp_act({"a": "pool_make_key"}, False)
    cf = json.load(open(os.path.join(E.HERE, "combo_sharedpool.json")))
    ok("D key made, public key returned", r["ok"] and r["public_key"] == PUB)
    ok("D conf records the public key and keeps the rest", cf["analyst_pubkey"] == PUB and cf["mode"] == "keep-me" and cf["remote"] == REMOTE)
    ok("D conf points at the app-found tool", cf["analysis_tool"].endswith("nfl-combo-planner/tools/pool_analyze.py") and cf["analysis_key"].endswith("combo_analyst.key"))
    ok("D key file is 0600", stat.S_IMODE(os.stat(os.path.join(home, "combo_analyst.key")).st_mode) == 0o600)
    ok("D no secret in the answer, log or state", SECRET not in everything(r) and SECRET not in open(os.path.join(E.HERE, E.PP_STATE)).read())
    n = len(fk.calls)
    r2 = E.pp_act({"a": "pool_make_key"}, False)
    ok("D second tap changes nothing and runs nothing", r2["ok"] and len(fk.calls) == n)
    # overwrite refused: key exists, conf has no pubkey -> only reads the public half, never --init-key
    home, fk = fresh(); opt_on()
    kp = os.path.join(home, "combo_analyst.key"); open(kp, "w").write("OLDKEY"); os.chmod(kp, 0o600)
    r = E.pp_act({"a": "pool_make_key"}, False)
    ok("D existing key is never re-made", not any("--init-key" in c for c in fk.calls) and open(kp).read() == "OLDKEY")
    ok("D it only reads the public half", r["ok"] and any("--pubkey" in c for c in fk.calls))
    # a mismatch with a recorded key stops
    home, fk = fresh(); opt_on()
    kp = os.path.join(home, "combo_analyst.key"); open(kp, "w").write("OLDKEY"); os.chmod(kp, 0o600)
    c = json.load(open(os.path.join(E.HERE, "combo_sharedpool.json"))); c["analyst_pubkey"] = "cd" * 32
    open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps(c))
    r = E.pp_act({"a": "pool_make_key"}, False)
    ok("D a different recorded key stops, nothing rewritten", r["ok"] is False and json.load(open(os.path.join(E.HERE, "combo_sharedpool.json")))["analyst_pubkey"] == "cd" * 32)
    # a link or loose file at the key's place is refused
    home, fk = fresh(); opt_on()
    os.symlink("/etc/hosts", os.path.join(home, "combo_analyst.key"))
    ok("D a link at the key's place is refused", E.pp_act({"a": "pool_make_key"}, False)["ok"] is False and not any("--init-key" in c for c in fk.calls))
    home, fk = fresh(tools=False); opt_on()
    r = E.pp_act({"a": "pool_make_key"}, False)
    ok("D no tools folder: plain-English 'needs someone at the Air'", r["ok"] is False and r.get("need_person") is True and not fk.calls)
    home, fk = fresh(); opt_on()
    open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write("{junk")
    ok("D unreadable pool settings are not overwritten", E.pp_act({"a": "pool_make_key"}, False)["ok"] is False and open(os.path.join(E.HERE, "combo_sharedpool.json")).read() == "{junk")


def E_():
    home, fk = fresh(); opt_on()
    ok("E a bare approve without a first tap is refused", E.pp_act({"a": "pool_approve", "id": PID, "nonce": "x"}, False)["ok"] is False and not fk.calls)
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    ok("E ask changes nothing", a["ok"] and not fk.calls)
    ok("E wrong nonce refused", E.pp_act({"a": "pool_approve", "id": PID, "nonce": "0" * 24}, False)["ok"] is False and not fk.calls)
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    ok("E a different id with a good nonce is refused", E.pp_act({"a": "pool_approve", "id": "f" * 16, "nonce": a["nonce"]}, False)["ok"] is False and not fk.calls)
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    r = E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)
    ok("E confirmed approve runs the fixed argv", r["ok"] and fk.calls[-1][-2:] == ["--approve", PID])
    ok("E the confirmation is single-use", E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)["ok"] is False)
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False); E.PP["confirm"]["exp"] = time.time() - 1
    ok("E an old confirmation is refused", E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)["ok"] is False)
    fk.approve_ok = False
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    r = E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)
    ok("E a failed tool run is reported as not done and leaks nothing", r["ok"] is False and SECRET not in everything(r))
    fk.approve_ok = True
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, True)
    ok("E a Mac-made confirmation can't be used by a phone", E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)["ok"] is False)
    for _ in range(12):
        r = E.pp_act({"a": "pool_approve_ask", "id": PID}, False)
    ok("E asking is rate-limited", r["ok"] is False)
    import threading
    E.PP["asks"] = []
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False); res = []
    ts = [threading.Thread(target=lambda: res.append(E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)["ok"])) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    ok("E two requests at once: only one approval runs", res.count(True) == 1)
    ok("E temp files are made 0600 from the start", "O_EXCL" in func_src("pp_write_private") and "0o600" in func_src("pp_write_private"))
    ok("E timeout asks politely first", "SIGTERM" in func_src("pp_run") and "TMPDIR" in func_src("_pp_env"))
    E.PP["asks"] = []
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, True)
    ok("E the opt-in off still lets the Mac approve", E.pp_gate(True) is None and a["ok"])


def F():
    home, fk = fresh(); opt_on(); E.PP["runner"] = fk
    pub_conf = json.load(open(os.path.join(E.HERE, "combo_sharedpool.json"))); pub_conf["analyst_pubkey"] = PUB
    open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps(pub_conf))
    fk.gh = 1
    r = E.pp_act({"a": "pool_invite", "name": "bob"}, False)
    ok("F gh not signed in: says it needs someone at the Air, makes nothing", r["ok"] is False and r.get("need_person") and not os.path.exists(os.path.join(home, "combo-pool-invite-bob.txt")))
    fk.gh = 0; E.PP.update(gh_at=0.0)
    r = E.pp_act({"a": "pool_invite", "name": "bob"}, False)
    ok("F invite made, only the path returned", r["ok"] and r["path"] == "~/combo-pool-invite-bob.txt")
    ok("F the invite contents appear nowhere", INVITE_BODY not in everything(r) and INVITE_BODY not in open(os.path.join(E.HERE, E.PP_STATE)).read())
    ok("F invite argv uses the recorded key and repo, no path from the page", fk.calls[-1][-6:] == ["--name", "bob", "--analyst-pubkey", PUB, "--repo", "peetah-138/combo-shared-pool"])
    n = len(fk.calls)
    r = E.pp_act({"a": "pool_invite", "name": "bob"}, False)
    ok("F an existing invite is never overwritten", r["ok"] is False and len(fk.calls) == n and open(os.path.join(home, "combo-pool-invite-bob.txt")).read() == INVITE_BODY)
    r = E.pp_act({"a": "pool_invite", "name": "../x"}, False)
    ok("F a path-like name is refused", r["ok"] is False)
    home, fk = fresh(); opt_on()
    ok("F no public key yet: told to make the key first", E.pp_act({"a": "pool_invite", "name": "bob"}, False)["ok"] is False and not fk.calls)
    home, fk = fresh(remote="/some/folder"); opt_on()
    ok("F a pool that isn't on GitHub is refused", E.pp_repo() == "")
    ok("F repo parsing", E.PP_REMOTE_REPO.fullmatch("https://github.com/a/b.git").group(1) == "a/b" and E.PP_REMOTE_REPO.fullmatch("git@github.com:a/b").group(1) == "a/b" and E.PP_REMOTE_REPO.fullmatch("https://evil.com/a/b") is None)


def G():
    home, fk = fresh(); opt_on()
    for i in range(5):
        a = E.pp_act({"a": "pool_make_key"}, False)
    ok("G repeat taps on a finished step cost nothing", a["ok"] and E.pp_calls_left() == 4)
    for i in range(6):
        E.pp_rate_take()
    ok("G the sixth action in an hour is refused", E.pp_rate_take() is False)
    ok("G the limit holds across a restart (state file)", len(json.load(open(os.path.join(E.HERE, E.PP_STATE)))["calls"]) == 5)
    ok("G old entries age out", E.pp_rate_take(now=time.time() + 4000) is True)
    home, fk = fresh(); opt_on(); fk.gh = 0
    E.pp_act({"a": "pool_make_key"}, False)
    a = E.pp_act({"a": "pool_approve_ask", "id": PID}, False); E.pp_act({"a": "pool_approve", "id": PID, "nonce": a["nonce"]}, False)
    E.pp_act({"a": "pool_invite", "name": "carol"}, False)
    ok("G the log has the action names only", all(re.fullmatch(r"pool action ran: [a-z ]+ \((phone|Mac)\)", l) for l in LOG) and len(LOG) >= 2)
    ok("G no id, name, path or key in the log", PID not in "\n".join(LOG) and "carol" not in "\n".join(LOG) and PUB not in "\n".join(LOG))
    st = E.pp_act({"a": "pool_status"}, False)
    blob = json.dumps(st)
    ok("G status holds no secret, pubkey, path or address", SECRET not in blob and PUB not in blob and "github.com" not in blob and home not in blob)
    ok("G status carries yes/no answers", st["can_act"] and isinstance(st["gh"], bool) and isinstance(st["tools"], bool) and st["key"] in ("none", "ok", "bad"))
    ok("G phone off: status is only the switch state", set(E.pp_act({"a": "pool_status"}, False)) >= {"ok", "phone"} and E.pp_status(False).get("tools") is not None)
    fresh()
    ok("G phone off: status leaks no detail", "tools" not in E.pp_status(False) and "key" not in E.pp_status(False))


def H():
    i = WAT.find("/api/logs")
    ok("H /api/logs does not mention the panel", i >= 0 and "pp_act" not in WAT[i:i + 3000] and "pool_" not in WAT[i:i + 1500])
    ok("H the page never prints a secret field", "pem" not in PPJ and "private" not in PPJ.lower().replace("the private key never", ""))

    def caught(name, old, new, probe, setup=None):
        m = mutated(name, old, new)
        ok("H mutant caught: %s: %s -> %s" % (name, old[:45], new[:25]), m is not None and probe(m), "mutation did not apply" if m is None else "")
    home, fk = fresh()                                    # opt-in off
    caught("pp_gate", "if not local and not pp_phone_on():", "if False:", lambda m: m(False) is None)
    caught("pp_gate", 'kill_allows("pool_panel_off") is not True', "False", lambda m: (lambda: (open(E.MAIN_SAVED, "w").write('{"pool_panel_off": true}'), m(True))[1] is None)())
    caught("pp_phone_on", "is True", "", lambda m: (open(os.path.join(E.HERE, E.PP_STATE), "w").write('{"phone": "x"}'), bool(m()))[1] is True)
    caught("pp_phone_set", 'why = pp_gate(True) if local else "Only your Mac itself can turn on Pool setup from a phone."', "why = None", lambda m: (m(True, False).get("ok") is not False))
    caught("pp_approve_ask", "PP_PSEUDO.fullmatch(pid)", "PP_PSEUDO.match(pid)", lambda m: m(PID + "\n")["ok"] is True)
    def inv_ready():
        h, f = fresh(); opt_on()
        pc = json.load(open(os.path.join(E.HERE, "combo_sharedpool.json"))); pc["analyst_pubkey"] = PUB; open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps(pc))
        E.PP.update(gh_at=0.0)
        return h, f
    caught("pp_invite", "PP_NAME.fullmatch(name)", "PP_NAME.match(name)", lambda m: (inv_ready(), m("bob\n", False)["ok"])[1] is True)
    caught("pp_approve", 'PP["confirm"] = {}                  # read and cleared together under the lock: one use even with two requests at once', "pass",
           lambda m: (fresh(), opt_on(), (lambda a: (m(PID, a["nonce"], False), m(PID, a["nonce"], False)["ok"])[1])(E.pp_approve_ask(PID)))[2] is True)
    home, fk = fresh(); opt_on()
    pc = json.load(open(os.path.join(E.HERE, "combo_sharedpool.json"))); pc["analyst_pubkey"] = PUB; open(os.path.join(E.HERE, "combo_sharedpool.json"), "w").write(json.dumps(pc))
    open(os.path.join(home, "combo-pool-invite-z.txt"), "w").write("old")
    caught("pp_invite", "if os.path.lexists(out_path):", "if False:", lambda m: (fk.calls.clear(), E.PP.update(gh_at=0.0), m("z", False), any("--name" in c for c in fk.calls))[3])
    caught("pp_invite", '"path": "~/combo-pool-invite-%s.txt" % name,', '"path": "~/combo-pool-invite-%s.txt" % name, "leak": out,', lambda m: (os.remove(os.path.join(home, "combo-pool-invite-z.txt")), E.PP.update(gh_at=0.0), INVITE_BODY in json.dumps(m("z", False)))[2])
    caught("pp_rate_take", 'if len(calls) >= PP["per_hour"]:', "if False:", lambda m: (fresh(), [m() for _ in range(7)])[1][-1] is True)
    caught("pp_make_key", 'if state == "bad":', "if False:", lambda m: (lambda h: (os.symlink("/etc/hosts", os.path.join(h[0], "combo_analyst.key")), m(False))[1].get("ok") is True)(fresh()))
    caught("pp_key_state", "return \"ok\" if _pa_regular(p, private=True) else \"bad\"", 'return "ok"', lambda m: (lambda h: (open(os.path.join(h[0], "combo_analyst.key"), "w").write("x"), os.chmod(os.path.join(h[0], "combo_analyst.key"), 0o644), m())[2] == "ok")(fresh()))


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H)):
    section(nm, fn)
