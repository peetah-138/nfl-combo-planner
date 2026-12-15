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
#  H  mutants (each must be caught)
import os, sys, json, stat, importlib.util, tempfile, traceback, subprocess, io, contextlib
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
            rc = PI.main(["--name", "pal", "--analyst-pubkey", PUB.upper(), "--out", out])
        printed = buf.getvalue()
        ok("G maker: wrote the invite, mode 600, and it decodes to the pool address", rc == 0 and stat.S_IMODE(os.stat(out).st_mode) == 0o600
           and E.sp_invite_decode(open(out).read())["remote"] == REMOTE, (rc, printed))
        ok("G maker: registers a WRITE deploy key on the right repo, from a file that existed", seen["gh"][:4] == ["gh", "repo", "deploy-key", "add"] and "--allow-write" in seen["gh"]
           and "peetah-138/combo-shared-pool" in seen["gh"] and seen["pub_exists"], seen["gh"])
        ok("G maker: never prints the key", SENT not in printed and "BEGIN" not in printed)
        ok("G maker: the temp folder is gone", not [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("pool-invite-") and os.path.exists(os.path.join(tempfile.gettempdir(), d, "k"))])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc2 = PI.main(["--name", "pal", "--analyst-pubkey", PUB, "--out", out])
        ok("G maker: refuses to overwrite an existing invite", rc2 == 2)
        seen["gh_ok"] = False; out2 = os.path.join(tempfile.mkdtemp(), "inv2.txt")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc3 = PI.main(["--name", "pal", "--analyst-pubkey", PUB, "--out", out2])
        ok("G maker: if GitHub says no, no invite file is written", rc3 == 1 and not os.path.exists(out2) and SENT not in buf.getvalue())
        for bad in (["--name", "a b", "--analyst-pubkey", PUB], ["--name", "ok", "--analyst-pubkey", "zz"], ["--name", "ok", "--analyst-pubkey", PUB, "--repo=--evil"]):
            with contextlib.redirect_stdout(io.StringIO()):
                ok("G maker: bad arguments refused: " + " ".join(bad[:2]), PI.main(bad + ["--out", os.path.join(tempfile.mkdtemp(), "x")]) == 2)
        seen["gh_ok"] = True; seen.pop("gh")
        with contextlib.redirect_stdout(io.StringIO()):
            rc4 = PI.main(["--name", "pal", "--analyst-pubkey", PUB, "--dry-run"])
        ok("G maker: a dry run never calls GitHub", rc4 == 0 and "gh" not in seen)
    finally:
        PI.run = real_run
    # registration
    i = WAT.index('if a == "friend_pool_invite":')
    blk = WAT[i:i + 700]
    ok("G watcher: the invite action exists, is local-only and logs no text", "if not local:" in blk and "sp_invite_apply" in blk and 'log("shared pool invite", "ok" if ok else "refused")' in blk)
    ok("G watcher: friend_ actions are only taken with the local proof", 'startswith("friend_")' in WAT and "local_proven(" in WAT)
    ok("G settings: the invite box exists and posts to that action only", "function spInvite()" in SET and "a:'friend_pool_invite'" in SET and "a.invite?spInvite()" in SET)
    ok("G the key file name is git- and updater-safe (ignored by the repo)", E.SP_KEY_FILE.endswith(".key") and "*.key" in open(os.path.join(os.environ.get("REPO", "."), ".gitignore")).read())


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
            ("sp_invite_apply", '_fw_write_private(kp + ".new", inv["key"].encode("ascii"))', 'open(kp + ".new", "wb").write(inv["key"].encode("ascii"))',
             lambda h: stat.S_IMODE(os.stat(os.path.join(h, E.SP_KEY_FILE)).st_mode) != 0o600),
            ("sp_invite_apply", 'conf = {k: v for k, v in old.items() if k not in ("dir", "remote", "analyst_pubkey")}', 'conf = dict(old)',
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


for nm, fn in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_), ("F", F), ("G", G), ("H", H)):
    section(nm, fn)
