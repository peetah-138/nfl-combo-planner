# CHECK: group=engine
# The friend's terminal-free way into the private shared pool (issue #1294): a one-line invite (a deploy key for the ONE pool repo), pasted in Settings.
# The key is stored owner-only, used only through a pinned, agent-free ssh command, never logged or shared; every failure is fail-closed; the kill switch
# `shared_pool_off` and the friend-profile block still decide first.
#  A  the invite text: round trip with the maker tool; every malformed variant refused whole
#  B  saving it: key 0600 and fresh, address + analyst key written, other fields kept, nothing changed on refusal, the key never in a message
#  C  the key file's state: missing / fine / loose mode / a link / not a key / foreign
#  D  the ssh transport: pinned host key, this key only, no agent, no ssh config, no prompts; https and no-key pools unchanged
#  E  sp_sync: the kill switch and the friend block still win, a bad key sends nothing, missing developer tools sends nothing, every network git call carries the transport
#  F  the key never appears in the pool folder, state, view, outbox, git arguments or the analysis environment
#  G  the maker tool (tools/pool_invite.py) and the registration (watcher action local-only, settings box)
#  I  hardening: a loose key file stops the nightly analysis cold (runner never called, no agent or ssh command in its environment); invite text, import and key-scan edge cases
#  J  the file lock around the save, a different pool's invite leaving no stale copy, the Settings card's invite flag
#  H  mutants (each must be caught)
import os, sys, re, json, stat, importlib.util, tempfile, traceback, subprocess, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SET = open("wtest/spa/settings.js", encoding="utf-8").read()
NOW = 1_800_000_000.0
sys.path.insert(0, os.path.join(os.environ.get("REPO", "."), "tools"))
import pool_invite as PI

PUB = "ab" * 32
SENT = "SENTINELKEYBODY"
KEYTXT = E.SP_KEY_HEAD + "\n" + "\n".join(SENT + "A" * 50 for _ in range(3)) + "\n" + E.SP_KEY_FOOT + "\n"
REMOTE = "git@github.com:peetah-138/combo-shared-pool.git"


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def fresh(on=True):
    E.HERE = tempfile.mkdtemp()
    p = os.path.join(E.HERE, "saved.json")
    open(p, "w").write(json.dumps({} if on else {"shared_pool_off": True}))
    E.MAIN_SAVED = p
    E._GATE_CACHE.clear()
    E.SP_RUN.update(pack=None, pack_at=None)
    return E.HERE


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


def invite(key=KEYTXT, remote=REMOTE, pub=PUB, **extra):
    return PI.build_invite(remote.split(":", 1)[1][:-4] if remote == REMOTE else "x/y", pub, key) if not extra and remote == REMOTE else None


def raw_invite(body):
    import base64
    return E.SP_INVITE_TAG + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")


GOOD = {"v": 1, "remote": REMOTE, "analyst_pubkey": PUB, "deploy_key": KEYTXT.strip()}


class Rec:
    """A stand-in for subprocess.run that records every call (argv, env) and says yes."""
    def __init__(self, fail=None):
        self.calls, self.fail = [], fail or (lambda argv: False)

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), dict(kw.get("env") or {})))
        return subprocess.CompletedProcess(argv, 1 if self.fail(argv) else 0, "", "")


def with_run(rec, fn):
    real = subprocess.run
    subprocess.run = rec
    try:
        return fn()
    finally:
        subprocess.run = real


def keyed(mode=0o600, text=KEYTXT, on=True, remote=REMOTE, extra=None):
    h = fresh(on)
    conf = {"remote": remote, "analyst_pubkey": PUB}
    conf.update(extra or {})
    json.dump(conf, open(os.path.join(h, "combo_sharedpool.json"), "w"))
    if text is not None:
        kp = os.path.join(h, E.SP_KEY_FILE)
        open(kp, "w").write(text)
        os.chmod(kp, mode)
    return h


def A():
    inv = PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT)
    d = E.sp_invite_decode(inv)
    ok("A round trip with the maker tool", d == {"remote": REMOTE, "analyst_pubkey": PUB, "key": KEYTXT}, d)
    ok("A whitespace and line wraps are ignored", E.sp_invite_decode("  " + inv[:30] + "\n" + inv[30:] + "  \n") == d)
    bad = {
        "no tag": inv[len(E.SP_INVITE_TAG):], "empty": "", "none": None, "huge": inv + "A" * 9000, "junk": E.SP_INVITE_TAG + "!!!",
        "extra field": raw_invite(dict(GOOD, extra=1)), "missing field": raw_invite({k: v for k, v in GOOD.items() if k != "analyst_pubkey"}),
        "version 2": raw_invite(dict(GOOD, v=2)), "version true": raw_invite(dict(GOOD, v=True)),
        "https remote": raw_invite(dict(GOOD, remote="https://github.com/a/b")), "other host": raw_invite(dict(GOOD, remote="git@evil.example:a/b.git")),
        "option-like remote": raw_invite(dict(GOOD, remote="git@github.com:--upload-pack=x/y")),
        "short pubkey": raw_invite(dict(GOOD, analyst_pubkey="ab" * 31)), "uppercase pubkey": raw_invite(dict(GOOD, analyst_pubkey="AB" * 32)),
        "key without header": raw_invite(dict(GOOD, deploy_key="hello")), "key with shell text": raw_invite(dict(GOOD, deploy_key=E.SP_KEY_HEAD + "\n$(touch x)\n" + E.SP_KEY_FOOT)),
        "key not a string": raw_invite(dict(GOOD, deploy_key=5)), "not an object": raw_invite([1, 2]),
    }
    for nm, t in bad.items():
        ok("A refused: " + nm, E.sp_invite_decode(t) is None)


def B():
    h = fresh()
    old = os.umask(0o022)
    try:
        json.dump({"dir": "/x/y", "remote": "https://github.com/a/b", "analysis_tool": "/t/pool_analyze.py", "analyst_pubkey": "cd" * 32}, open(os.path.join(h, "combo_sharedpool.json"), "w"))
        okk, msg = E.sp_invite_apply(PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT))
        kp = os.path.join(h, E.SP_KEY_FILE)
        ok("B saved", okk, msg)
        ok("B key file is 0600 and holds the key", stat.S_IMODE(os.stat(kp).st_mode) == 0o600 and open(kp).read() == KEYTXT)
        conf = json.load(open(os.path.join(h, "combo_sharedpool.json")))
        ok("B address and analyst key set, folder dropped, other fields kept", conf == {"remote": REMOTE, "analyst_pubkey": PUB, "analysis_tool": "/t/pool_analyze.py"}, conf)
        ok("B the conf file is not world-readable either", stat.S_IMODE(os.stat(os.path.join(h, "combo_sharedpool.json")).st_mode) == 0o600)
        ok("B no key text in the message", SENT not in msg and "BEGIN" not in msg)
        ok("B state key is ok and conf reads back through sp_conf", E.sp_key_state() == "ok" and E.sp_conf()["remote"] == REMOTE)
        before = open(kp).read()
        okk2, msg2 = E.sp_invite_apply("COMBOPOOL1.nonsense")
        ok("B a refused invite changes nothing", not okk2 and open(kp).read() == before and json.load(open(os.path.join(h, "combo_sharedpool.json"))) == conf and SENT not in msg2)
        # a link left at the key's name is replaced, never written through
        away = os.path.join(tempfile.mkdtemp(), "victim"); open(away, "w").write("keep")
        os.unlink(kp); os.symlink(away, kp)
        okk3, _ = E.sp_invite_apply(PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT))
        ok("B a symlink at the key path is not written through", okk3 and open(away).read() == "keep" and not os.path.islink(kp) and open(kp).read() == KEYTXT)
        # git tools missing on a Mac: the apply starts Apple's one-time install window (and says so), nothing else
        real_ready, real_popen = E.sp_git_ready, subprocess.Popen
        started = []
        E.sp_git_ready = lambda: False
        subprocess.Popen = lambda argv, **kw: started.append(argv)
        try:
            okk4, msg4 = E.sp_invite_apply(PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT))
        finally:
            E.sp_git_ready, subprocess.Popen = real_ready, real_popen
        ok("B no developer tools: the install window is started once and the message says what to click", okk4 and started == [["/usr/bin/xcode-select", "--install"]] and "Install" in msg4, (started, msg4))
    finally:
        os.umask(old)


def C():
    ok("C no file", keyed(text=None) and E.sp_key_state() == "none")
    keyed(); ok("C fine", E.sp_key_state() == "ok")
    keyed(mode=0o644); ok("C group/other readable = bad (and the mode is NOT silently repaired)", E.sp_key_state() == "bad" and stat.S_IMODE(os.stat(os.path.join(E.HERE, E.SP_KEY_FILE)).st_mode) == 0o644)
    keyed(mode=0o640); ok("C group readable = bad", E.sp_key_state() == "bad")
    keyed(text="not a key at all " * 20); ok("C not a key = bad", E.sp_key_state() == "bad")
    keyed(text=E.SP_KEY_HEAD); ok("C too small = bad", E.sp_key_state() == "bad")
    h = keyed(text=None); real = os.path.join(h, "real"); open(real, "w").write(KEYTXT); os.chmod(real, 0o600); os.symlink(real, os.path.join(h, E.SP_KEY_FILE))
    ok("C a link = bad", E.sp_key_state() == "bad")
    h = keyed(text=None); os.mkdir(os.path.join(h, E.SP_KEY_FILE)); ok("C a folder = bad", E.sp_key_state() == "bad")
    keyed(); real_uid = os.getuid; os.getuid = lambda: real_uid() + 1
    try:
        ok("C owned by someone else = bad", E.sp_key_state() == "bad")
    finally:
        os.getuid = real_uid


def D():
    keyed()
    okk, tx = E.sp_transport()
    cmd = tx.get("env", {}).get("GIT_SSH_COMMAND", "")
    ok("D transport made", okk and cmd.startswith(("/usr/bin/ssh", "ssh")), tx)
    for opt in ("-F /dev/null", "IdentitiesOnly=yes", "IdentityAgent=none", "BatchMode=yes", "StrictHostKeyChecking=yes", "GlobalKnownHostsFile=/dev/null", "HostKeyAlgorithms=ssh-ed25519",
                "ForwardAgent=no", "PasswordAuthentication=no", "-i " + os.path.join(E.HERE, E.SP_KEY_FILE)):
        ok("D ssh option: " + opt, opt in cmd, cmd)
    kh = os.path.join(E.sp_home(), "known_hosts")
    ok("D the host key is pinned in a private file", open(kh).read() == E.SP_GH_HOST and stat.S_IMODE(os.stat(kh).st_mode) == 0o600 and ("UserKnownHostsFile=" + kh) in cmd)
    ok("D pinned key is GitHub's published ed25519 key", E.SP_GH_HOST.split()[2] == "AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl")
    open(kh, "w").write("github.com ssh-ed25519 AAAATAMPERED\n"); E.sp_transport()
    ok("D a tampered known_hosts file is rewritten", open(kh).read() == E.SP_GH_HOST)
    keyed(remote="https://github.com/a/b"); ok("D https pool: unchanged (no transport)", E.sp_transport() == (True, {}))
    keyed(text=None); ok("D ssh pool with no key file: unchanged (the machine's own login)", E.sp_transport() == (True, {}))
    keyed(); E.sp_transport(); os.unlink(os.path.join(E.HERE, E.SP_KEY_FILE))
    ok("D a key file that WAS in use and is now hand-deleted: refused with a 'pool key missing' note, never the machine's own login",
       E.sp_transport() == (False, {"why": "pool key missing"}) and E.sp_key_state() == "none")
    keyed(); E.sp_transport(); os.unlink(os.path.join(E.HERE, E.SP_KEY_FILE)); _agent = os.environ.pop("SSH_AUTH_SOCK", None)
    try:
        ok("D the same on a Mac with no ssh agent: the pool problem line says the key is missing", E.sp_transport()[1].get("why") == "pool key missing")
    finally:
        if _agent is not None:
            os.environ["SSH_AUTH_SOCK"] = _agent
    ok("D after a hand-deletion the view offers the invite box again (a friend can recover without Terminal)", E.sp_view(NOW)["invite"] is True)
    keyed(mode=0o644); ok("D ssh pool with a loose key file: refused, not a silent fall back", E.sp_transport() == (False, {}))
    h = fresh(); json.dump({"dir": tempfile.mkdtemp()}, open(os.path.join(h, "combo_sharedpool.json"), "w")); ok("D folder pool: unchanged", E.sp_transport() == (True, {}))
    # the git runner: network calls with a transport use only that ssh command, and no agent or login helper
    keyed(); okk, tx = E.sp_transport()
    rec = Rec(); os.environ["SSH_AUTH_SOCK"] = "/tmp/agent.sock"; os.environ["GIT_SSH_COMMAND"] = "ssh -o StrictHostKeyChecking=no"
    try:
        with_run(rec, lambda: E._sp_git(["pull"], E.HERE, 30, tx))
        with_run(rec, lambda: E._sp_git(["status"], E.HERE, 30))
    finally:
        del os.environ["SSH_AUTH_SOCK"], os.environ["GIT_SSH_COMMAND"]
    (a1, e1), (a2, e2) = rec.calls
    ok("D with the transport: its command only, no agent, no login helper", e1.get("GIT_SSH_COMMAND") == tx["env"]["GIT_SSH_COMMAND"] and "SSH_AUTH_SOCK" not in e1 and "credential.helper=" in a1, (a1, e1.get("GIT_SSH_COMMAND")))
    ok("D without it: the old behaviour (environment untouched, no extra options)", "credential.helper=" not in a2 and e2.get("GIT_TERMINAL_PROMPT") == "0")


def E_():
    def run_sync(h_on=True, mode=0o600, ready=True, remote=REMOTE, text=KEYTXT, friend=False):
        h = keyed(mode=mode, on=h_on, remote=remote, text=text)
        if friend:
            open(os.path.join(h, "combo_friend_invite"), "w").close()
        rec = Rec()
        real_ready = E.sp_git_ready
        E.sp_git_ready = lambda: ready
        try:
            st = with_run(rec, lambda: E.sp_sync(NOW, None))
        finally:
            E.sp_git_ready = real_ready
        return st, rec
    st, rec = run_sync()
    nets = [(a, e) for a, e in rec.calls if any(x in a for x in ("clone", "pull", "push"))]
    ok("E a keyed sync runs", st["sent"] is True and nets, st)
    ok("E clone, pull and push each carry the ssh transport", {"clone", "pull", "push"} <= {x for a, _ in nets for x in a} and all("GIT_SSH_COMMAND" in e and "credential.helper=" in a for a, e in nets), [a for a, _ in nets])
    ok("E the clone address is the invite's", any(REMOTE in a for a, _ in nets))
    st, rec = run_sync(h_on=False)
    ok("E sharing switched off: no git call at all", st["why"] == "off" and rec.calls == [], (st, rec.calls))
    st, rec = run_sync(friend=True)
    ok("E an invited copy that has not finished setup: shut, no git call at all", st["why"] == "off" and rec.calls == [], (st, rec.calls))
    st, rec = run_sync(mode=0o644)
    ok("E a loose key file: nothing sent, plain reason, no git call", st["sent"] is False and st["why"] == "the pool key file is not usable" and rec.calls == [], (st, rec.calls))
    st, rec = run_sync(ready=False)
    ok("E no developer tools: nothing sent, plain reason, no git call", st["sent"] is False and "developer tools" in st["why"] and rec.calls == [], (st, rec.calls))
    st, rec = run_sync(remote="https://github.com/a/b", text=None)
    ok("E an https pool is untouched by all this", st["sent"] is True and all("GIT_SSH_COMMAND" not in e for _, e in rec.calls))
    # an existing clone gets the address refreshed (an invite can change it)
    keyed(); os.makedirs(os.path.join(E.sp_home(), "repo", ".git")); rec = Rec(); real_ready = E.sp_git_ready; E.sp_git_ready = lambda: True
    try:
        with_run(rec, lambda: E.sp_sync(NOW, None))
    finally:
        E.sp_git_ready = real_ready
    ok("E an existing copy is pointed at the invite's address", any(a[-4:] == ["remote", "set-url", "origin", REMOTE] or a[-3:] == ["set-url", "origin", REMOTE] for a, _ in rec.calls) and not any("clone" in a for a, _ in rec.calls))
    # sp_git_ready on a Mac
    real_plat, real_which, real_run = sys.platform, E.shutil.which, subprocess.run
    try:
        sys.platform = "darwin"; E.shutil.which = lambda n: "/usr/bin/git"
        subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1)
        a1 = E.sp_git_ready()
        subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0)
        a2 = E.sp_git_ready()
        E.shutil.which = lambda n: "/opt/homebrew/bin/git"; subprocess.run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1)
        a3 = E.sp_git_ready()
        subprocess.run = lambda argv, **kw: (_ for _ in ()).throw(OSError("x")); E.shutil.which = lambda n: "/usr/bin/git"
        a4 = E.sp_git_ready()
    finally:
        sys.platform, E.shutil.which, subprocess.run = real_plat, real_which, real_run
    ok("E sp_git_ready: Apple's stub without the tools = no; with them = yes; a real git = yes; an error = no", (a1, a2, a3, a4) == (False, True, True, False), (a1, a2, a3, a4))


def F():
    h = keyed(); rec = Rec(); real_ready = E.sp_git_ready; E.sp_git_ready = lambda: True
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            E.sp_sync(NOW, None)
            E.sp_note_problem({"sent": False, "why": "the pool key file is not usable"})
        out = buf.getvalue()
        with_run(rec, lambda: E.sp_sync(NOW, None))
    finally:
        E.sp_git_ready = real_ready
    hit = []
    for root, _, files in os.walk(E.sp_home()):
        for f in files:
            if SENT in open(os.path.join(root, f), errors="replace").read():
                hit.append(f)
    ok("F the key text is nowhere under the pool folder (state, outbox, repo, known_hosts)", not hit, hit)
    ok("F the key text is not in the view, git arguments, environments or console output", SENT not in json.dumps(E.sp_view(NOW)) and SENT not in json.dumps(rec.calls) and SENT not in out)
    ok("F the conf file does not carry the key", SENT not in open(os.path.join(h, "combo_sharedpool.json")).read())
    ok("F the view asks for an invite only when there is no pool or the key is bad", E.sp_view(NOW)["invite"] is False and E.sp_view(NOW)["problem"] == "the pool key file is not usable")
    fresh(); ok("F no pool yet: the view offers the invite box", E.sp_view(NOW)["invite"] is True)
    keyed(mode=0o644); ok("F a bad key file: the box is offered again", E.sp_view(NOW)["invite"] is True)
    keyed(); os.environ["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
    try:
        env = E._pa_env()
        ok("F the nightly analysis push uses the invite's key only", "GIT_SSH_COMMAND" in env and "SSH_AUTH_SOCK" not in env and SENT not in json.dumps(env), env)
        keyed(remote="https://github.com/a/b", text=None)
        env = E._pa_env()
        ok("F an https pool's analysis environment is unchanged", "GIT_SSH_COMMAND" not in env and env.get("SSH_AUTH_SOCK") == "/tmp/agent.sock")
    finally:
        del os.environ["SSH_AUTH_SOCK"]
    keyed(mode=0o644); os.environ["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
    try:
        ok("F a bad key file never falls back to the machine's ssh agent", "SSH_AUTH_SOCK" not in E._pa_env())
    finally:
        del os.environ["SSH_AUTH_SOCK"]
    ok("F an invite address with a trailing newline is refused", E.sp_invite_decode(raw_invite(dict(GOOD, remote=REMOTE + "\n"))) is None)
    keyed(mode=0o644)
    ok("F the nightly analysis refuses a bad key file (no pool)", E.sp_transport()[0] is False and "not E.sp_transport()[0]" not in ENG and "or not sp_transport()[0]" in ENG)
    ok("F problem line holds words only", E.sp_state().get("problem", "") == "" or SENT not in E.sp_state()["problem"])
    E.sp_note_problem({"sent": True, "why": ""}); ok("F a good sync clears the problem line", E.sp_state().get("problem", "") == "")


def G():
    # the maker tool, with GitHub and ssh-keygen faked
    out = os.path.join(tempfile.mkdtemp(), "inv.txt")
    seen = {}
    real_run = PI.run
    def fake_run(argv):
        if argv[0] == "ssh-keygen":
            f = argv[argv.index("-f") + 1]
            open(f, "w").write(KEYTXT); open(f + ".pub", "w").write("ssh-ed25519 AAAAPUBLIC combo-pool-pal\n")
            seen["keygen"] = argv
            return True, ""
        seen["gh"] = argv
        seen["pub_exists"] = os.path.exists(argv[4])
        return seen.get("gh_ok", True), ""
    PI.run = fake_run
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = PI.main(["--name", "pal", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", PUB.upper(), "--out", out])
        printed = buf.getvalue()
        ok("G maker: wrote the invite, mode 600, and it decodes to the pool address", rc == 0 and stat.S_IMODE(os.stat(out).st_mode) == 0o600
           and E.sp_invite_decode(open(out).read())["remote"] == REMOTE, (rc, printed))
        ok("G maker: registers a WRITE deploy key on the right repo, from a file that existed", seen["gh"][:4] == ["gh", "repo", "deploy-key", "add"] and "--allow-write" in seen["gh"]
           and "peetah-138/combo-shared-pool" in seen["gh"] and seen["pub_exists"], seen["gh"])
        ok("G maker: never prints the key", SENT not in printed and "BEGIN" not in printed)
        ok("G maker: the temp folder is gone", not [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("pool-invite-") and os.path.exists(os.path.join(tempfile.gettempdir(), d, "k"))])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc2 = PI.main(["--name", "pal", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", PUB, "--out", out])
        ok("G maker: refuses to overwrite an existing invite", rc2 == 2)
        seen["gh_ok"] = False; out2 = os.path.join(tempfile.mkdtemp(), "inv2.txt")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc3 = PI.main(["--name", "pal", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", PUB, "--out", out2])
        ok("G maker: if GitHub says no, no invite file is written", rc3 == 1 and not os.path.exists(out2) and SENT not in buf.getvalue())
        for bad in (["--name", "a b", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", PUB], ["--name", "ok", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", "zz"], ["--name", "ok", "--analyst-pubkey", PUB, "--repo=--evil"]):
            with contextlib.redirect_stdout(io.StringIO()):
                ok("G maker: bad arguments refused: " + " ".join(bad[:2]), PI.main(bad + ["--out", os.path.join(tempfile.mkdtemp(), "x")]) == 2)
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                PI.main(["--name", "pal", "--analyst-pubkey", PUB, "--dry-run"])
            req = False
        except SystemExit as e:
            req = e.code == 2
        ok("G maker: --repo is required (no silent default pool)", req)
        seen["gh_ok"] = True; seen.pop("gh")
        with contextlib.redirect_stdout(io.StringIO()):
            rc4 = PI.main(["--name", "pal", "--repo", "peetah-138/combo-shared-pool", "--analyst-pubkey", PUB, "--dry-run"])
        ok("G maker: a dry run never calls GitHub", rc4 == 0 and "gh" not in seen)
    finally:
        PI.run = real_run
    # registration
    i = WAT.index('if a == "friend_pool_invite":')
    blk = WAT[i:i + 700]
    ok("G watcher: the invite action exists, is local-only and logs no text", "if not local:" in blk and "sp_invite_apply" in blk and 'log("shared pool invite", "ok" if ok else "refused")' in blk)
    ok("G watcher: friend_ actions are only taken with the local proof", 'startswith("friend_")' in WAT and "local_proven(" in WAT)
    ok("G settings: the invite box exists and posts to that action only", "function spInvite()" in SET and "a:'friend_pool_invite'" in SET and "a.invite&&LOCAL?spInvite()" in SET)
    ok("G the key file name is git- and updater-safe (ignored by the repo)", E.SP_KEY_FILE.endswith(".key") and "*.key" in open(os.path.join(os.environ.get("REPO", "."), ".gitignore")).read())


def pa_setup(mode):
    """A friend's-host-like home: ssh pool with the key file at `mode`, a trusted analysis tool and analyst key, a pool clone folder, host flag on."""
    h = keyed(mode=mode, extra={})
    co = os.path.join(h, "co"); os.makedirs(co)
    tool = os.path.join(co, "pool_analyze.py"); open(tool, "w").write("#!/usr/bin/env python3\n"); os.chmod(tool, 0o644)
    akey = os.path.join(h, "analyst.key"); open(akey, "w").write("x"); os.chmod(akey, 0o600)
    os.makedirs(os.path.join(E.sp_home(), "repo", ".git"))
    json.dump({"remote": REMOTE, "analyst_pubkey": PUB, "analysis_tool": tool, "analysis_key": akey}, open(os.path.join(h, "combo_sharedpool.json"), "w"))
    json.dump({"pool_analysis_host": True}, open(E.MAIN_SAVED, "w"))
    return h


class PaSpy:
    def __init__(self):
        self.calls = []

    def __call__(self, argv, timeout):
        self.calls.append(argv)
        return 0, ""


def run_loose():
    """pa_run with the key file at 0644, a SSH agent present; returns (result, runner calls, the environment the tool would get)."""
    pa_setup(0o644); spy = PaSpy(); os.environ["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
    try:
        return E.pa_run(NOW, runner=spy), spy.calls, E._pa_env()
    finally:
        del os.environ["SSH_AUTH_SOCK"]


def race(inv, apply_fn=None):
    h, cp, kp, oc = apply_world(False)
    json.dump({"remote": "https://github.com/a/b", "analysis_tool": "/t/x"}, open(cp, "w"))
    real, st, out = os.replace, {"n": 0}, {}

    def hooked(src, dst, *a, **k):
        if dst == cp and st["n"] == 0:      # A's config replace: save B runs in full first
            st["n"] = 1
            os.replace = real
            try:
                out["B"] = (apply_fn or E.sp_invite_apply)(inv)
            finally:
                os.replace = hooked
        return real(src, dst, *a, **k)
    os.replace = hooked
    try:
        out["A"] = (apply_fn or E.sp_invite_apply)(inv)
    finally:
        os.replace = real
    return out, E.sp_conf()["remote"], E.sp_key_state(), E.sp_transport()


def I_():
    r, calls, env = run_loose()
    ok("I a 0644 key file: the nightly analysis says no pool and never calls the runner", r["why"] == "no pool" and r["ran"] is False and calls == [], r)
    ok("I ...and its environment has neither the agent nor the ssh command", "SSH_AUTH_SOCK" not in env and "GIT_SSH_COMMAND" not in env, sorted(env))
    pa_setup(0o600); spy = PaSpy(); E.pa_run(NOW, runner=spy)
    ok("I control: with a 0600 key file the same setup reaches the runner", len(spy.calls) == 1, spy.calls)
    inv = PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT)
    raw = inv[len(E.SP_INVITE_TAG):]
    ok("I invite: stray characters inside the base64 are refused (not skipped)", E.sp_invite_decode(E.SP_INVITE_TAG + raw[:20] + "!*!*" + raw[20:]) is None)
    ok("I invite: the version must be the integer 1 (1.0 refused)", E.sp_invite_decode(E.SP_INVITE_TAG + __import__("base64").urlsafe_b64encode(json.dumps(GOOD).replace('"v": 1', '"v": 1.0').encode()).decode()) is None
       and E.sp_invite_decode(raw_invite({k: (1.0 if k == "v" else v) for k, v in GOOD.items()})) is None)
    ok("I maker tool: a repo name with a trailing newline is refused", PI.REPO.match("a/b") and not PI.REPO.match("a/b\n"))
    ok("I maker tool: non-ASCII digits and letters are refused in a repo name", not PI.REPO.match("\u0663/b"))
    # the saved key file is not re-imported as a Kalshi key by the folder scan
    h = keyed(); E.KEYFILE = os.path.join(h, "kalshi_private_key.pem")
    real_save = E.save_private_key; saved = []
    E.save_private_key = lambda t: saved.append(t) or True
    try:
        open(os.path.join(h, E.SP_KEY_FILE), "w").write("-----BEGIN OPENSSH PRIVATE KEY-----\nx\n-----END OPENSSH PRIVATE KEY-----\n")
        E.import_key_file()
        ok("I the pool key file is never taken for a Kalshi key by import_key_file", saved == [], saved)
        open(os.path.join(h, "other.key"), "w").write("-----BEGIN PRIVATE KEY-----\nx\n-----END PRIVATE KEY-----\n"); E.import_key_file()
        ok("I control: another .key file in the folder still is imported", len(saved) == 1, saved)
    finally:
        E.save_private_key = real_save
    # the save order: KEY live first, config second; a config failure puts the old key back; a crash in between never leaves new config + old key
    for case in ("old key", "no old key"):
        h, cp, kp, oldconf = apply_world(case == "old key")
        okk, msg, _ = apply_with(inv, h, fail_dst=cp)
        keyok = (open(kp).read() == KEYTXT.replace(SENT, "OLDKEYBODY0000")) if case == "old key" else not os.path.exists(kp)
        ok("I config fails (%s): refused, old key back, old config kept, no .new left" % case, not okk and "Nothing was changed" in msg and keyok and open(cp).read() == oldconf
           and not os.path.exists(kp + ".new") and not os.path.exists(cp + ".new"), (okk, msg))
    h, cp, kp, oldconf = apply_world(True)
    okk, msg, _ = apply_with(inv, h, fail_dst=cp, fail_all_after_key=True)
    ok("I config fails and the key cannot be put back: a different message, never 'Nothing was changed'", not okk and "Nothing was changed" not in msg and "could not be put back" in msg and SENT not in msg, msg)
    h, cp, kp, oldconf = apply_world(True)
    okk, msg, crashed = apply_with(inv, h, fail_dst=cp, crash=True)
    ok("I a crash between the two replaces leaves the NEW key with the OLD config (never the new config with the old key)", crashed and open(kp).read() == KEYTXT and open(cp).read() == oldconf, (crashed,))
    h, cp, kp, oldconf = apply_world(False); os.unlink(cp); os.symlink("/nonexistent/x", cp)      # a link at the config name is not followed when reading it
    okk, msg = E.sp_invite_apply(inv)
    ok("I a link at the config path is not read through (old config treated as empty) and the save still works", okk and not os.path.islink(cp) and json.load(open(cp))["remote"] == REMOTE, (okk, msg))
    # a BAD old key (loose mode) + an ssh pool: a config failure must put it back untouched, so the pool stays fail-closed (never "no key file")
    h, cp, kp, oldconf = apply_world(True); os.chmod(kp, 0o644)
    json.dump({"remote": REMOTE, "analyst_pubkey": PUB, "analysis_tool": "/t/pool_analyze.py"}, open(cp, "w"))
    okk, msg, _ = apply_with(inv, h, fail_dst=cp)
    ok("I bad (0644) old key + config failure: the old file is back exactly, sync stays fail-closed", not okk and os.path.exists(kp) and stat.S_IMODE(os.stat(kp).st_mode) == 0o644
       and E.sp_transport() == (False, {}) and not os.path.exists(kp + ".old") and not os.path.exists(kp + ".new"), (okk, msg))
    h, cp, kp, oldconf = apply_world(False); os.symlink("/nonexistent/k", kp)
    okk, msg, _ = apply_with(inv, h, fail_dst=cp)
    ok("I an old LINK at the key name is put back as a link", not okk and os.path.islink(kp) and os.readlink(kp) == "/nonexistent/k" and E.sp_key_state() == "bad")
    h, cp, kp, oldconf = apply_world(False); os.mkdir(kp + ".old")
    okk, msg = E.sp_invite_apply(inv)
    ok("I a folder sitting at combo_sharedpool.key.old: a plain message that names it, nothing changed, the folder is left alone",
       not okk and ".key.old" in msg and "folder" in msg and "Nothing was changed" in msg and os.path.isdir(kp + ".old") and not os.path.exists(kp) and open(cp).read() == oldconf, msg)
    os.rmdir(kp + ".old")
    h, cp, kp, oldconf = apply_world(True)
    okk, msg = E.sp_invite_apply(inv)
    ok("I a good save leaves no .old or .new behind", okk and open(kp).read() == KEYTXT and not os.path.exists(kp + ".old") and not os.path.exists(kp + ".new"))
    h, cp, kp, oldconf = apply_world(True); os.unlink(cp); os.mkfifo(cp)
    import threading
    res = []
    t = threading.Thread(target=lambda: res.append(E.sp_invite_apply(inv)), daemon=True); t.start(); t.join(10)
    ok("I a FIFO at the config path is refused without hanging, key untouched", not t.is_alive() and res and not res[0][0] and "Nothing was changed" in res[0][1] and open(kp).read() != KEYTXT)
    h, cp, kp, oldconf = apply_world(True); open(cp, "w").write(json.dumps({"analysis_tool": "x" * 250000}))
    okk, msg = E.sp_invite_apply(inv)
    ok("I an oversized config is refused whole (not treated as empty), key untouched", not okk and "Nothing was changed" in msg and len(open(cp).read()) > 200000 and open(kp).read() != KEYTXT)
    h, cp, kp, oldconf = apply_world(True)
    okk, msg, _ = apply_with(inv, h, fail_dst=cp, fail_all_after_key=True)
    ok("I a failed rollback leaves no .new behind", not os.path.exists(kp + ".new") and not os.path.exists(cp + ".new"))
    gi = open(os.path.join(os.environ.get("REPO", "."), ".gitignore")).read().split("\n")
    ok("I .gitignore covers *.key.old", "*.key.old" in gi)
    # overlapping saves (the page server is threaded): a second save while one runs is refused, and the first still finishes with key AND config
    out, remote, ks, tr = race(inv)
    ok("I overlapping saves: B is refused, A completes with key and config", out["B"][0] is False and "in progress" in out["B"][1] and out["A"][0] is True and remote == REMOTE and ks == "ok" and "env" in tr[1], (out, remote, ks))
    ok("I the save lock is released afterwards", E.SP_INVITE_LOCK.acquire(blocking=False) and (E.SP_INVITE_LOCK.release() or True))
    # (a) a live link at the key name to a user-owned 0600 key-looking file comes back as a link
    h, cp, kp, oldconf = apply_world(False); tgt = os.path.join(h, "real.key"); open(tgt, "w").write(KEYTXT); os.chmod(tgt, 0o600); os.symlink(tgt, kp)
    okk, msg, _ = apply_with(inv, h, fail_dst=cp)
    ok("I a link to a good 0600 key file is restored as the same link on failure", not okk and os.path.islink(kp) and os.readlink(kp) == tgt and open(tgt).read() == KEYTXT and not os.path.exists(kp + ".old"))
    # (b) a stale .old from a crash does not make saves fail
    h, cp, kp, oldconf = apply_world(True); open(kp + ".old", "w").write("stale")
    okk, msg = E.sp_invite_apply(inv)
    ok("I a stale .old from a crash is replaced and the save works", okk and open(kp).read() == KEYTXT and not os.path.exists(kp + ".old"), msg)
    # (c) the key cannot go live: no .old left, old key and config untouched
    h, cp, kp, oldconf = apply_world(True)
    okk, msg, _ = apply_with(inv, h, fail_dst=kp)
    ok("I the key replace fails: refused, old key and config kept, no .old or .new", not okk and "Nothing was changed" in msg and open(kp).read() == KEYTXT.replace(SENT, "OLDKEYBODY0000") and open(cp).read() == oldconf
       and not os.path.exists(kp + ".old") and not os.path.exists(kp + ".new"), (okk, msg))
    # (d) junk configs are refused whole; a link or no file counts as empty
    for nm, body in (("malformed JSON", b"{not json"), ("not UTF-8", b"\xff\xfe{}"), ("not an object", b"[1,2]")):
        h, cp, kp, oldconf = apply_world(True); open(cp, "wb").write(body)
        okk, msg = E.sp_invite_apply(inv)
        ok("I a config that is %s is refused whole, key and config untouched" % nm, not okk and "Nothing was changed" in msg and open(cp, "rb").read() == body and open(kp).read() != KEYTXT, (okk, msg))
    gi = open(os.path.join(os.environ.get("REPO", "."), ".gitignore")).read().split("\n")
    ok("I .gitignore covers the interrupted-save leftovers", "*.key.new" in gi and "combo_*.json.new" in gi)


def apply_world(with_key):
    h = fresh(); cp = os.path.join(h, "combo_sharedpool.json"); kp = os.path.join(h, E.SP_KEY_FILE)
    json.dump({"remote": "https://github.com/a/b"}, open(cp, "w")); oldconf = open(cp).read()
    if with_key:
        open(kp, "w").write(KEYTXT.replace(SENT, "OLDKEYBODY0000")); os.chmod(kp, 0o600)
    return h, cp, kp, oldconf


class Crash(BaseException):
    pass


def apply_with(inv, h, fail_dst=None, fail_all_after_key=False, crash=False, fn=None):
    """Run sp_invite_apply (or `fn`) with os.replace failing on the config (or crashing there); optionally every replace after the key's fails too."""
    real, seen = os.replace, {"key": False}

    def rep(src, dst, *a, **k):
        if dst == fail_dst:
            if crash:
                raise Crash()
            raise OSError("boom")
        if seen["key"] and fail_all_after_key:
            raise OSError("boom")
        if dst.endswith(E.SP_KEY_FILE):
            seen["key"] = True
        return real(src, dst, *a, **k)
    os.replace = rep
    try:
        try:
            okk, msg = (fn or E.sp_invite_apply)(inv)
            return okk, msg, False
        except Crash:
            return None, "", True
    finally:
        os.replace = real


def H():
    def caught(name, old, new, probe):
        m = mutated(name, old, new)
        ok("H mutant caught: %s -> %s" % (old[:50], new[:30]), m is not None and probe(m), "mutation did not apply" if m is None else "")
    keyed(mode=0o644)
    caught("sp_key_state", "or st.st_mode & 0o077 ", "", lambda m: m() == "ok")
    h = keyed(text=None); real = os.path.join(h, "r"); open(real, "w").write(KEYTXT); os.chmod(real, 0o600); os.symlink(real, os.path.join(h, E.SP_KEY_FILE))
    caught("sp_key_state", "os.O_RDONLY | os.O_NOFOLLOW", "os.O_RDONLY", lambda m: m() == "ok")
    keyed()
    cmd = lambda m: m()[1]["env"]["GIT_SSH_COMMAND"]
    caught("sp_transport", '"StrictHostKeyChecking=yes"', '"StrictHostKeyChecking=no"', lambda m: "StrictHostKeyChecking=yes" not in cmd(m))
    caught("sp_transport", '"IdentitiesOnly=yes", ', "", lambda m: "IdentitiesOnly=yes" not in cmd(m))
    caught("sp_transport", '"-o", "IdentityAgent=none",', "", lambda m: "IdentityAgent=none" not in cmd(m))
    caught("sp_transport", '"-F", "/dev/null", ', "", lambda m: "-F /dev/null" not in cmd(m))
    caught("sp_transport", '"BatchMode=yes", ', "", lambda m: "BatchMode=yes" not in cmd(m))
    caught("sp_transport", '"GlobalKnownHostsFile=/dev/null", ', "", lambda m: "GlobalKnownHostsFile=/dev/null" not in cmd(m))
    keyed(mode=0o644)
    caught("sp_transport", "        if ks != \"ok\":\n            return False, {}", "        if ks != \"ok\":\n            return True, {}", lambda m: m()[0] is True)
    # _sp_git must drop the agent and the login helper
    keyed(); okk, tx = E.sp_transport(); os.environ["SSH_AUTH_SOCK"] = "/tmp/agent.sock"
    try:
        for old, new, probe in (('for k in ("SSH_AUTH_SOCK", "GIT_SSH", "GIT_SSH_COMMAND", "GIT_ASKPASS", "SSH_ASKPASS"):', "for k in ():", lambda e, a: "SSH_AUTH_SOCK" in e),
                                ('cfg = ["-c", "credential.helper="]', "cfg = []", lambda e, a: "credential.helper=" not in a)):
            m = mutated("_sp_git", old, new)
            rec = Rec()
            if m:
                with_run(rec, lambda: m(["pull"], E.HERE, 30, tx))
            ok("H mutant caught: _sp_git %s" % old[:40], m is not None and probe(rec.calls[0][1], rec.calls[0][0]))
    finally:
        del os.environ["SSH_AUTH_SOCK"]

    def sync_calls(fn, **kw):
        keyed(**kw); rec = Rec(); real = E.sp_sync; E.sp_sync = fn
        try:
            real_ready = E.sp_git_ready; E.sp_git_ready = lambda: True
            st = with_run(rec, lambda: fn(NOW, None))
        finally:
            E.sp_sync = real; E.sp_git_ready = real_ready
        return st, rec
    m = mutated("sp_sync", "if ROLE_BACKUP or not sp_on():", "if ROLE_BACKUP:")
    st, rec = sync_calls(m, on=False) if m else ({}, Rec())
    ok("H mutant caught: sync without the kill-switch gate", m is not None and rec.calls != [])
    m = mutated("sp_sync", '["push", "origin", "HEAD"], root, 180, tx)', '["push", "origin", "HEAD"], root, 180)')
    st, rec = sync_calls(m) if m else ({}, Rec())
    ok("H mutant caught: push without the transport", m is not None and any("push" in a and "GIT_SSH_COMMAND" not in e for a, e in rec.calls))
    m = mutated("sp_sync", '["pull", "--rebase", "--autostash"], repo, 120, tx)', '["pull", "--rebase", "--autostash"], repo, 120)')
    st, rec = sync_calls(m) if m else ({}, Rec())
    ok("H mutant caught: pull without the transport", m is not None and any("pull" in a and "GIT_SSH_COMMAND" not in e for a, e in rec.calls))
    m = mutated("sp_sync", "            if not tok:\n", "            if False:\n")
    st, rec = sync_calls(m, mode=0o644) if m else ({}, Rec())
    ok("H mutant caught: a bad key file no longer stops the sync", m is not None and rec.calls != [])
    m = mutated("sp_sync", "            if not sp_git_ready():\n", "            if False:\n")
    keyed(); rec = Rec(); real_ready = E.sp_git_ready; E.sp_git_ready = lambda: False
    try:
        if m:
            with_run(rec, lambda: m(NOW, None))
    finally:
        E.sp_git_ready = real_ready
    ok("H mutant caught: missing developer tools no longer stop the sync", m is not None and rec.calls != [])
    # the invite import
    old_mask = os.umask(0o022)
    try:
        for name, old, new, probe in (
            ("_sp_invite_apply", '_fw_write_private(kp + ".new", inv["key"].encode("ascii"))', 'open(kp + ".new", "wb").write(inv["key"].encode("ascii"))',
             lambda h: stat.S_IMODE(os.stat(os.path.join(h, E.SP_KEY_FILE)).st_mode) != 0o600),
            ("_sp_invite_apply", 'conf = {k: v for k, v in old.items() if k not in ("dir", "remote", "analyst_pubkey")}', 'conf = dict(old)',
             lambda h: "dir" in json.load(open(os.path.join(h, "combo_sharedpool.json")))),
        ):
            m = mutated(name, old, new)
            h = fresh(); json.dump({"dir": "/x/y"}, open(os.path.join(h, "combo_sharedpool.json"), "w"))
            if m:
                m(PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT))
            ok("H mutant caught: invite import %s" % old[:45], m is not None and probe(h))
    finally:
        os.umask(old_mask)
    m = mutated("sp_invite_decode", "not SP_SSH_REMOTE.match(rem) or ", "")
    ok("H mutant caught: the invite accepts any address", m is not None and m(raw_invite(dict(GOOD, remote="https://evil.example/a/b"))) is not None)
    m = mutated("sp_invite_decode", "or not SP_KEY_BODY.match", "or False and not SP_KEY_BODY.match")
    ok("H mutant caught: the invite accepts any key text", m is not None and m(raw_invite(dict(GOOD, deploy_key=E.SP_KEY_HEAD + "\n$(x)\n" + E.SP_KEY_FOOT))) is not None)
    m = mutated("sp_invite_decode", 'set(d) != {"v", "remote", "analyst_pubkey", "deploy_key"} or ', "")
    ok("H mutant caught: the invite accepts extra fields", m is not None and m(raw_invite(dict(GOOD, extra=1))) is not None)

    # I mutants
    def pa_probe(src_name, old, new, probe):
        m = mutated(src_name, old, new)
        if m is None:
            ok("H mutant caught: %s %s" % (src_name, old[:40]), False, "mutation did not apply"); return
        real = getattr(E, src_name); setattr(E, src_name, m)
        try:
            ok("H mutant caught: %s %s" % (src_name, old[:40]), probe(*run_loose()))
        finally:
            setattr(E, src_name, real)
    pa_probe("pa_run", "or not sp_transport()[0]", "", lambda r, calls, env: len(calls) > 0 or r["why"] != "no pool")
    pa_probe("_pa_env", "elif ok and os.environ.get", "elif os.environ.get", lambda r, calls, env: "SSH_AUTH_SOCK" in env)
    m = mutated("sp_invite_decode", "        if not SP_B64URL.match(raw):\n            return None\n", "")
    ok("H mutant caught: invite accepts stray base64 characters", m is not None and m(E.SP_INVITE_TAG + PI.build_invite("a/b", PUB, KEYTXT)[len(E.SP_INVITE_TAG):][:20] + "!*!*" + PI.build_invite("a/b", PUB, KEYTXT)[len(E.SP_INVITE_TAG):][20:]) is not None)
    m = mutated("sp_invite_decode", "type(d[\"v\"]) is not int or d[\"v\"] != 1", "d[\"v\"] != 1")
    ok("H mutant caught: invite accepts 1.0 or true as the version", m is not None and (m(raw_invite({k: (1.0 if k == "v" else v) for k, v in GOOD.items()})) is not None))
    m = mutated("import_key_file", "name not in (os.path.basename(KEYFILE), SP_KEY_FILE)", "name != os.path.basename(KEYFILE)")
    h = keyed(); E.KEYFILE = os.path.join(h, "kalshi_private_key.pem"); real_save = E.save_private_key; got = []
    E.save_private_key = lambda t: got.append(t) or True
    try:
        open(os.path.join(h, E.SP_KEY_FILE), "w").write("-----BEGIN OPENSSH PRIVATE KEY-----\nx\n-----END OPENSSH PRIVATE KEY-----\n")
        if m:
            m()
    finally:
        E.save_private_key = real_save
    ok("H mutant caught: import_key_file scans the pool key file", m is not None and got != [])
    # apply order and rollback mutants
    inv0 = PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT)
    m = mutated("_sp_invite_apply", "        key_live = True\n", "        key_live = False\n")
    h, cp, kp, oc = apply_world(True)
    r = apply_with(inv0, h, fail_dst=cp, fn=m) if m else (None, "", False)
    ok("H mutant caught: a config failure leaves the new key behind", m is not None and open(kp).read() == KEYTXT)
    m = mutated("_sp_invite_apply", "                else:\n                    os.unlink(kp)\n            except Exception:", "                else:\n                    pass\n            except Exception:")
    h, cp, kp, oc = apply_world(False)
    r = apply_with(inv0, h, fail_dst=cp, fn=m) if m else (None, "", False)
    ok("H mutant caught: a config failure with no old key leaves the new key", m is not None and os.path.exists(kp))
    m = mutated("_sp_invite_apply", "Couldn't save the invite, and the old key file could not be put back. Ask Pete for help before syncing.", "Couldn't save the invite on this Mac. Nothing was changed.")
    h, cp, kp, oc = apply_world(True)
    r = apply_with(inv0, h, fail_dst=cp, fail_all_after_key=True, fn=m) if m else (None, "Nothing was changed", False)
    ok("H mutant caught: a failed rollback still says nothing was changed", m is not None and "Nothing was changed" in r[1])
    m = mutated("_sp_invite_apply", '        os.replace(kp + ".new", kp)\n        key_live = True\n        os.replace(cp + ".new", cp)\n', '        os.replace(cp + ".new", cp)\n        os.replace(kp + ".new", kp)\n        key_live = True\n')
    h, cp, kp, oc = apply_world(True)
    seen = []
    real = os.replace
    def rep2(src, dst, *a, **k):
        seen.append(dst)
        if len(seen) == 2:
            raise Crash()
        return real(src, dst, *a, **k)
    os.replace = rep2
    try:
        try:
            if m:
                m(inv0)
        except Crash:
            pass
    finally:
        os.replace = real
    ok("H mutant caught: config goes live before the key (crash leaves new config + old key)", m is not None and open(cp).read() != oc and open(kp).read() != KEYTXT)
    m = mutated("_sp_invite_apply", "                if had_old:\n                    os.replace(ko, kp)\n                else:", "                if False:\n                    pass\n                else:")
    h, cp, kp, oc = apply_world(True); os.chmod(kp, 0o644)
    if m:
        apply_with(inv0, h, fail_dst=cp, fn=m)
    ok("H mutant caught: a bad old key is deleted on rollback (falls back to the user's ssh agent)", m is not None and E.sp_key_state() == "none")
    m = mutated("_sp_invite_apply", "st.st_size > 200000", "False")
    h, cp, kp, oc = apply_world(True); open(cp, "w").write('{"a": 1}' + " " * 250000)
    ok("H mutant caught: an oversized config is accepted", m is not None and m(inv0)[0] is True)
    m = mutated("_sp_invite_apply", ' | getattr(os, "O_NONBLOCK", 0)', "")
    h, cp, kp, oc = apply_world(True); os.unlink(cp); os.mkfifo(cp)
    import threading
    th = threading.Thread(target=lambda: m(inv0) if m else None, daemon=True); th.start(); th.join(3)
    hung = th.is_alive()
    if hung:       # free the blocked open so the thread ends
        try:
            fdw = os.open(cp, os.O_WRONLY | os.O_NONBLOCK); os.close(fdw)
        except OSError:
            pass
    ok("H mutant caught: a FIFO config blocks the save", m is not None and hung)
    def mut_front(pairs):
        src = func_src("sp_invite_apply")
        if any(src.count(o) != 1 for o, _ in pairs):
            return None
        real = E.sp_invite_apply
        for o, n in pairs:
            src = src.replace(o, n)
        exec(src, E.__dict__)
        m = E.sp_invite_apply
        E.sp_invite_apply = real
        return m
    TL = ("    if not SP_INVITE_LOCK.acquire(blocking=False):\n        return False, SP_BUSY_MSG\n", "")
    TR = ("        SP_INVITE_LOCK.release()", "        pass")
    FL = ("                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)", "                pass")
    m = mut_front([TL, TR, FL])
    if m:
        real_apply = E.sp_invite_apply; E.sp_invite_apply = m
        try:
            out, remote, ks, tr = race(inv0)
        finally:
            E.sp_invite_apply = real_apply
        ok("H mutant caught: without either lock overlapping saves end with an ssh config and no key", ks == "none" and tr == (True, {}), (ks, tr))
    else:
        ok("H mutant caught: lock mutant did not apply", False)
    m = mut_front([TL, TR])           # thread lock gone: the file lock alone must still stop the overlap
    if m:
        real_apply = E.sp_invite_apply; E.sp_invite_apply = m
        try:
            out, remote, ks, tr = race(inv0)
        finally:
            E.sp_invite_apply = real_apply
        ok("H the file lock alone also stops the overlap (the second save is refused, the first stays whole)", ks == "ok" and tr[0] is True and "in progress" in out["B"][1], (ks, tr, out))
    else:
        ok("H thread-lock-only mutant did not apply", False)
    m = mut_front([FL])               # file lock gone: another process holding it no longer stops a save
    if m:
        h, cp, kp, oc = apply_world(True)
        import fcntl
        hold = os.open(os.path.join(h, "combo_sharedpool.lock"), os.O_RDWR | os.O_CREAT, 0o600); fcntl.flock(hold, fcntl.LOCK_EX)
        try:
            real_apply = E.sp_invite_apply; E.sp_invite_apply = m
            try:
                r = E.sp_invite_apply(inv0)
            finally:
                E.sp_invite_apply = real_apply
        finally:
            os.close(hold)
        ok("H mutant caught: with the file lock removed a save goes ahead while another process holds it", r[0] is True)
    else:
        ok("H file-lock mutant did not apply", False)
    m = mutated("_sp_invite_apply", "os.link(kp, ko, follow_symlinks=False)", "os.link(kp, ko)")
    h, cp, kp, oc = apply_world(False); tgt = os.path.join(h, "real.key"); open(tgt, "w").write(KEYTXT); os.chmod(tgt, 0o600); os.symlink(tgt, kp)
    if m:
        apply_with(inv0, h, fail_dst=cp, fn=m)
    ok("H mutant caught: the old key link is followed by the snapshot", m is not None and (not os.path.islink(kp) or sys.platform != "darwin"))      # os.link never follows a link on Linux, so the mutant only differs on a Mac
    m = mutated("_sp_invite_apply", "        try:\n            os.unlink(ko)\n        except FileNotFoundError:\n            pass\n", "")
    h, cp, kp, oc = apply_world(True); open(kp + ".old", "w").write("stale")
    r = apply_with(inv0, h, fn=m) if m else (True, "", False)
    ok("H mutant caught: a stale .old makes the save fail", m is not None and r[0] is not True)
    m = mutated("_sp_invite_apply", "        old = json.loads((raw_old or b\"{}\").decode(\"utf-8\"))", "        try:\n            old = json.loads((raw_old or b\"{}\").decode(\"utf-8\"))\n        except ValueError:\n            old = {}")
    h, cp, kp, oc = apply_world(True); open(cp, "w").write("{junk")
    ok("H mutant caught: a malformed config is treated as empty", m is not None and m(inv0)[0] is True)
    m = mutated("_sp_invite_apply", 'os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)', "os.O_RDONLY")
    h, cp, kp, oc = apply_world(False); os.unlink(cp); tgt = os.path.join(h, "t.json"); json.dump({"remote": "x", "keep": 1}, open(tgt, "w")); os.symlink(tgt, cp)
    if m:
        m(inv0)
    ok("H mutant caught: the existing config is read through a link", m is not None and "keep" in json.load(open(cp)))


def J():
    import fcntl, threading
    inv1 = PI.build_invite("peetah-138/combo-shared-pool", PUB, KEYTXT)
    inv2 = PI.build_invite("peetah-138/other-pool", PUB, KEYTXT.replace(SENT, "SECONDKEYBODY"))
    # ---- the file lock around the save (the only caller is the web app's local-only friend_pool_invite action)
    h, cp, kp, oc = apply_world(True)
    lp = os.path.join(h, "combo_sharedpool.lock")
    hold = os.open(lp, os.O_RDWR | os.O_CREAT, 0o600); fcntl.flock(hold, fcntl.LOCK_EX)
    try:
        r = E.sp_invite_apply(inv1)
        ok("J another process holds the file lock: the save is refused plainly and changes nothing", r[0] is False and "in progress" in r[1] and open(cp).read() == oc
           and "OLDKEYBODY0000" in open(kp).read(), r)
        ok("J ...and the thread lock was let go (the busy answer does not leave the front door shut)", E.SP_INVITE_LOCK.acquire(blocking=False) and not E.SP_INVITE_LOCK.release())
    finally:
        os.close(hold)
    r = E.sp_invite_apply(inv1)
    ok("J once the other process lets go the save goes through", r[0] is True and E.sp_conf()["remote"] == REMOTE, r)
    ok("J the lock file is a normal 0600 file and is not held after the save", stat.S_IMODE(os.stat(lp).st_mode) == 0o600 and stat.S_ISREG(os.stat(lp).st_mode))
    fd = os.open(lp, os.O_RDWR); ok("J ...(the save released it: it can be taken again)", fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB) is None); os.close(fd)
    # a link at the lock's name is never followed: the save is refused, the target untouched, nothing changed
    h, cp, kp, oc = apply_world(True)
    away = os.path.join(tempfile.mkdtemp(), "victim"); open(away, "w").write("keep")
    os.symlink(away, os.path.join(h, "combo_sharedpool.lock"))
    r = E.sp_invite_apply(inv1)
    ok("J a link at the lock file's name: refused, target untouched, config and key unchanged", r[0] is False and "Nothing was changed" in r[1] and open(away).read() == "keep"
       and open(cp).read() == oc and "OLDKEYBODY0000" in open(kp).read(), r)
    ok("J ...and the thread lock was let go", E.SP_INVITE_LOCK.acquire(blocking=False) and not E.SP_INVITE_LOCK.release())
    # many overlapping saves in one process: whatever wins, the key and the address always belong to the same invite
    h, cp, kp, oc = apply_world(False)
    res, ths = [], []
    gate = threading.Event()

    def go(inv):
        gate.wait()
        res.append(E.sp_invite_apply(inv)[0])
    for i in range(12):
        ths.append(threading.Thread(target=go, args=(inv1 if i % 2 else inv2,)))
    for t in ths:
        t.start()
    gate.set()
    for t in ths:
        t.join(20)
    key = open(kp).read()
    rem = E.sp_conf()["remote"]
    ok("J twelve overlapping saves: at least one wins, and key and address belong to the same invite",
       any(res) and ((SENT in key and rem == REMOTE) or ("SECONDKEYBODY" in key and rem == "git@github.com:peetah-138/other-pool.git")) and E.sp_key_state() == "ok", (res, rem))
    # who can call it: only the web app's local-only action (never the sync, the watcher loop or a phone)
    uses = [ln for ln in (ENG + "\n" + WAT).splitlines() if re.search(r"(?<![\w])sp_invite_apply\(", ln) and "def " not in ln]
    ok("J the only non-test caller of the save is the web app's local-only action", len(uses) == 1 and "A.sp_invite_apply(" in uses[0] and 'if a == "friend_pool_invite":\n            if not local:' in WAT, uses)

    # ---- a different pool's invite must not leave the old pool's copy behind (stale remote)
    OLD, NEW = "git@github.com:peetah-138/old-pool.git", REMOTE

    def world(origin=OLD, remote=NEW, clone_fail=False, text=KEYTXT):
        keyed(remote=remote, text=text)
        repo = os.path.join(E.sp_home(), "repo")
        os.makedirs(os.path.join(repo, ".git"))
        open(os.path.join(repo, "old_pool_marker"), "w").write("x")
        E.sp_state_save({"delivered": ["cells_20260101.json", "ticks_20260101.json"]})
        calls = []

        def run(argv, **kw):
            calls.append(list(argv))
            a = argv
            if "config" in a and "remote.origin.url" in a:
                return subprocess.CompletedProcess(argv, 0, origin + "\n", "")
            if "clone" in a:
                if clone_fail:
                    return subprocess.CompletedProcess(argv, 1, "", "no")
                os.makedirs(os.path.join(a[-1], ".git"), exist_ok=True)
            return subprocess.CompletedProcess(argv, 0, "", "")
        real_ready = E.sp_git_ready
        E.sp_git_ready = lambda: True
        try:
            st = with_run(run, lambda: E.sp_sync(NOW, None))
        finally:
            E.sp_git_ready = real_ready
        return st, calls, repo

    st, calls, repo = world()
    flat = [" ".join(c) for c in calls]
    ok("J a copy of another pool is not pulled or pushed: the new pool is cloned fresh", any("clone -- " + NEW in f for f in flat) and not any("push" in f and flat.index(f) < next(i for i, g in enumerate(flat) if "clone" in g) for f in flat), flat)
    ok("J ...the old copy is gone (nothing of the old pool is left in the new clone) and no .stale folder remains",
       not os.path.exists(os.path.join(repo, "old_pool_marker")) and not os.path.exists(repo + ".stale"), os.listdir(repo))
    ok("J ...the delivered list is cleared so our own files go to the new pool again", "cells_20260101.json" not in (E.sp_state().get("delivered") or []))
    ok("J ...and the sync went on to finish", st["sent"] is True, st)
    st, calls, repo = world(origin=NEW)
    flat = [" ".join(c) for c in calls]
    ok("J the same pool again (a new key for it): no re-clone, the old copy and its delivered list are kept",
       not any("clone" in f for f in flat) and os.path.exists(os.path.join(repo, "old_pool_marker")) and "cells_20260101.json" in (E.sp_state().get("delivered") or []), flat)
    st, calls, repo = world(clone_fail=True)
    ok("J the new pool cannot be reached: the old copy is put back, nothing is sent, the delivered list is kept, the next sync tries again",
       st["sent"] is False and st["why"] == "can't reach the pool" and os.path.exists(os.path.join(repo, "old_pool_marker")) and not os.path.exists(repo + ".stale")
       and "cells_20260101.json" in (E.sp_state().get("delivered") or []), (st, os.listdir(repo)))
    st, calls, repo = world(remote="https://github.com/a/new", text=None, origin="https://github.com/a/old")
    flat = [" ".join(c) for c in calls]
    ok("J an https pool with no key (the case the old code missed) is also cloned fresh when its address changed", any("clone -- https://github.com/a/new" in f for f in flat)
       and not os.path.exists(os.path.join(repo, "old_pool_marker")), flat)
    st, calls, repo = world(origin="")
    flat = [" ".join(c) for c in calls]
    ok("J an address that cannot be read keeps the old behaviour (set-url, no re-clone)", any("set-url origin " + NEW in f for f in flat) and not any("clone" in f for f in flat), flat)
    # the whole path: a friend re-pastes an invite for a different pool, the next sync moves to it
    h = keyed(remote=OLD, text=KEYTXT)
    repo = os.path.join(E.sp_home(), "repo"); os.makedirs(os.path.join(repo, ".git"))
    ok("J re-pasting an invite for a different pool saves it", E.sp_invite_apply(inv2)[0] is True and E.sp_conf()["remote"] == "git@github.com:peetah-138/other-pool.git")

    # ---- REAL git with the user's own url.*.insteadOf rewrite (the stored address is compared, not the rewritten one `git remote get-url` prints)
    base = tempfile.mkdtemp()
    gg = lambda *a, cwd=base: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@invalid"] + list(a), cwd=cwd, capture_output=True, text=True)
    for nm in ("poolA", "poolB"):
        bare = os.path.join(base, nm + ".git"); seed = os.path.join(base, "seed_" + nm); os.makedirs(seed)
        gg("init", "--bare", "-b", "main", bare); gg("init", "-b", "main", cwd=seed)
        open(os.path.join(seed, "README"), "w").write(nm); gg("add", "-A", cwd=seed); gg("commit", "-m", "s", cwd=seed); gg("remote", "add", "origin", bare, cwd=seed); gg("push", "origin", "main", cwd=seed)
    gcfg = os.path.join(base, "gitconfig")
    open(gcfg, "w").write('[url "%s/"]\n\tinsteadOf = https://github.com/rewritten/\n' % base)
    saved_env = {k: os.environ.get(k) for k in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM")}
    os.environ["GIT_CONFIG_GLOBAL"] = gcfg; os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
    try:
        ADDR_A, ADDR_B = "https://github.com/rewritten/poolA.git", "https://github.com/rewritten/poolB.git"
        keyed(remote=ADDR_A, text=None)
        repo = os.path.join(E.sp_home(), "repo")
        st = E.sp_sync(NOW, None)
        if not os.path.isdir(os.path.join(repo, ".git")):
            raise AssertionError("first sync did not clone: %r" % (st,))
        shown = subprocess.run(["git", "remote", "get-url", "origin"], cwd=repo, capture_output=True, text=True).stdout.strip()
        stored = subprocess.run(["git", "config", "--get", "remote.origin.url"], cwd=repo, capture_output=True, text=True).stdout.strip()
        ok("J real git: the rewrite is live (get-url shows the rewritten address, the stored one is the pool address)", shown != ADDR_A and stored == ADDR_A, shown, stored)
        open(os.path.join(repo, "old_pool_marker"), "w").write("x")
        E.sp_state_save({"delivered": ["cells_20260101.json"]})
        E.sp_sync(NOW, None)
        ok("J real git: an unchanged address under an insteadOf rewrite is NOT re-cloned (copy and delivered list kept)",
           os.path.exists(os.path.join(repo, "old_pool_marker")) and "cells_20260101.json" in (E.sp_state().get("delivered") or []), os.listdir(repo))
        json.dump({"remote": ADDR_B, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
        E.sp_sync(NOW, None)
        ok("J real git: a truly different pool address is re-cloned fresh under the same rewrite",
           not os.path.exists(os.path.join(repo, "old_pool_marker")) and open(os.path.join(repo, "README")).read() == "poolB"
           and subprocess.run(["git", "config", "--get", "remote.origin.url"], cwd=repo, capture_output=True, text=True).stdout.strip() == ADDR_B, os.listdir(repo))
        # mutant: reading the rewritten address (the old code) re-clones every time
        src = func_src("sp_sync")
        old = '["config", "--get", "remote.origin.url"]'
        if src.count(old) == 1:
            real = E.sp_sync
            exec(src.replace(old, '["remote", "get-url", "origin"]'), E.__dict__)
            m = E.sp_sync; E.sp_sync = real
            json.dump({"remote": ADDR_A, "analyst_pubkey": PUB}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
            E.sp_sync(NOW, None)                      # moves the copy to pool A
            open(os.path.join(repo, "old_pool_marker"), "w").write("x")
            m(NOW, None)
            ok("J mutant caught: reading the rewritten address re-clones an unchanged pool", not os.path.exists(os.path.join(repo, "old_pool_marker")))
        else:
            ok("J mutant did not apply (stored address)", False)
    finally:
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    # ---- the Settings card's invite flag (sp_view)
    fresh(); ok("J view: no pool = box offered, and the failure fallback also carries the field", E.sp_view(NOW)["invite"] is True)
    real_conf = E.sp_conf; E.sp_conf = lambda: (_ for _ in ()).throw(OSError("x"))
    try:
        v = E.sp_view(NOW)
    finally:
        E.sp_conf = real_conf
    ok("J view: an unreadable view still has a boolean invite field (False)", v.get("invite") is False, v)
    keyed(); ok("J view: ssh pool with a good key = no box", E.sp_view(NOW)["invite"] is False)
    keyed(); st0 = E.sp_state(); st0["problem"] = "pool key missing"; E.sp_state_save(st0)
    ok("J view: a stale 'pool key missing' note does not keep the box up once the key is fine", E.sp_view(NOW)["invite"] is False and E.sp_view(NOW)["problem"] == "pool key missing")
    keyed(remote="https://github.com/a/b", text=KEYTXT, mode=0o644)
    ok("J view: an https pool does not care about a loose key file (no box)", E.sp_view(NOW)["invite"] is False)
    h = fresh(); json.dump({"dir": tempfile.mkdtemp()}, open(os.path.join(h, "combo_sharedpool.json"), "w"))
    ok("J view: a folder pool is linked, no box", E.sp_view(NOW)["invite"] is False and E.sp_view(NOW)["linked"] is True)
    keyed(); E.sp_transport(); os.unlink(os.path.join(E.HERE, E.SP_KEY_FILE))
    ok("J view: ssh pool whose key was hand-deleted = box offered", E.sp_view(NOW)["invite"] is True)
    keyed(mode=0o644); ok("J view: ssh pool with a loose key = box offered", E.sp_view(NOW)["invite"] is True)
    keyed(on=False); ok("J view: sharing switched off with a good key = no box", E.sp_view(NOW)["invite"] is False and E.sp_view(NOW)["on"] is False)
    fresh(on=False); ok("J view: sharing off and no pool = box still offered (the invite can be pasted before sharing is switched on)", E.sp_view(NOW)["invite"] is True)

    # ---- mutants
    src = func_src("sp_sync")
    old = 'cur.strip() != conf["remote"]'
    if src.count(old) == 1:
        real = E.sp_sync
        exec(src.replace(old, "False"), E.__dict__)
        m = E.sp_sync; E.sp_sync = real
        real_ready = E.sp_git_ready
        E.sp_git_ready = lambda: True
        try:
            keyed(remote=NEW); repo = os.path.join(E.sp_home(), "repo"); os.makedirs(os.path.join(repo, ".git")); open(os.path.join(repo, "old_pool_marker"), "w").write("x")
            def run(argv, **kw):
                return subprocess.CompletedProcess(argv, 0, OLD + "\n" if "remote.origin.url" in argv else "", "")
            with_run(run, lambda: m(NOW, None))
        finally:
            E.sp_git_ready = real_ready
        ok("J mutant caught: a changed pool address is ignored and the old copy is kept", os.path.exists(os.path.join(repo, "old_pool_marker")))
    else:
        ok("J mutant did not apply (stale remote)", False)
    src = func_src("sp_view")
    old = "(ssh_pool and ("
    if src.count(old) == 1:
        real = E.sp_view
        exec(src.replace(old, "(True and ("), E.__dict__)
        m = E.sp_view; E.sp_view = real
        keyed(remote="https://github.com/a/b", text=KEYTXT, mode=0o644)
        ok("J mutant caught: the box is offered for an https pool over a loose key", m(NOW)["invite"] is True)
    else:
        ok("J mutant did not apply (view)", False)


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("I", I_), ("J", J), ("H", H)):
    section(nm, fn)
