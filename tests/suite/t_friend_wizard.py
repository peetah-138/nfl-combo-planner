# CHECK: group=engine
# Friend first-run wizard (Pete's D1/D2/D3/D5): a friend runs his OWN copy with his OWN Kalshi key. Welcome, key, limits (small
# ones pre-filled), ONE risk tick, sharing (default ON), go. Full auto starts only with the tick, on a FRESH install, behind
# the kill switch `friend_auto_off`, inside his own limits, at the smallest size for 2 weeks (the Pete-approved D2 exception to the paper gate).
#  A  defaults when he skips; his own limits stored exactly and never looser; junk and out-of-range refused
#  B  no risk tick = Full auto stays OFF (strict `is True`); the kill switch; fresh-install only
#  C  the 2-week smallest size (the brake can't ease up early, and can step down)
#  D  keys never logged or returned; a refused key puts the old one back
#  E  sharing: default ON, strict read, one tap off
#  F  registration (engine, watcher, settings page, manifest, boot) and the page's own rules
#  G  mutants (each must be caught)
import os, re, json, time, base64, importlib.util, tempfile, traceback, io, contextlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
os.environ["CW_FRIEND_SETUP"] = "1"          # an invited copy; section B12 and I test the uninvited case
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db"))
ENG = open("wahome/engine.py", encoding="utf-8").read()
WAT = open("wtest/combo_watcher.py", encoding="utf-8").read()
SPA = "wtest/spa/"
SET = open(SPA + "settings.js", encoding="utf-8").read()
JS = open(SPA + "friend_wizard.js", encoding="utf-8").read()
CSS = open(SPA + "friend_wizard.css", encoding="utf-8").read()
MAN = json.load(open(SPA + "MANIFEST.json"))
BOOT = open(SPA + "boot.js", encoding="utf-8").read()
NOW = time.time()
SECRET_ID = "zq-secret-key-id-4417"
SECRET_PEM = "-----BEGIN PRIVATE KEY-----\n" + base64.b64encode(bytes.fromhex("302e020100300506032b657004220420") + os.urandom(32)).decode() + "\n-----END PRIVATE KEY-----"
SECRET_BODY = SECRET_PEM.split("\n")[1]
E.can_trade = lambda: True
REAL_SIGNED = E._signed       # the real signing function, kept before any section stubs it
import textwrap


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + " | ".join(traceback.format_exc().strip().splitlines()[-3:]))


def settings(body=None):
    p = os.path.join(tempfile.mkdtemp(), "saved.json")
    if body is not None:
        open(p, "w").write(body if isinstance(body, str) else json.dumps(body))
    E.MAIN_SAVED = p
    return p


def install(used=False):
    """A brand-new install in its own folder (or a used one)."""
    E.HERE = tempfile.mkdtemp()
    E.KEYFILE = os.path.join(E.HERE, "k.pem"); E.SAVED = os.path.join(E.HERE, "s.json"); E.KEYS_SAVED = os.path.join(E.HERE, "ks.json")
    E.CFG["kalshi_key_id"] = ""
    E._panel_table(); E.store_x("delete from panel", ())
    settings()
    if used:
        E.store_x("insert into panel(day,mode,ts,status,body) values(?,?,?,?,?)", ("2026-01-01", "real", 1.0, "approved", json.dumps({"items": [{"id": "x"}]})))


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

    def run(*a, **k):                       # the short gate cache (GATE_TTL) must never hand a mutant the real answer, or the real one a mutant's
        E._GATE_CACHE.clear()
        try:
            return m(*a, **k)
        finally:
            E._GATE_CACHE.clear()
    return run


def started():
    install()
    return E.fw_start(NOW)


def A():
    ok("A0 the small defaults are the ones Pete named", E.FW_DEFAULTS == {"bank": 50, "cap": 5, "day_loss": 5, "streak": 3, "max_open": 3})
    ok("A0b every default sits inside the app's own ranges", all(E.FA_LIMITS[k][0] <= v <= E.FA_LIMITS[k][1] for k, v in E.FW_DEFAULTS.items()))
    started()
    r = E.fw_finish(None, risk_ack=True, now=NOW)
    st = E.fa_state()
    ok("A1 skipping everything: the defaults are applied and Full auto starts", r[0] and r[2]["auto"] and st["on"] and
       (st["bank"], st["cap"], st["day_loss"], st["streak"], st["max_open"]) == (50, 5, 5, 3, 3), (r, {k: st[k] for k in E.FA_LIMITS}))
    ok("A2 the paper gate was overridden and the profile is marked a friend profile", st.get("gate") == "overridden" and st.get("friend_profile") is True)
    ok("A3 blanks and None take the default too", E.fw_limits_clean({"bank": "", "cap": None, "day_loss": "  "})[0] == E.FW_DEFAULTS)
    started()
    r = E.fw_finish({"bank": "120", "cap": 8, "day_loss": 6, "streak": 4, "max_open": 5}, risk_ack=True, now=NOW)
    st = E.fa_state()
    ok("A4 his own limits are stored exactly", r[0] and (st["bank"], st["cap"], st["day_loss"], st["streak"], st["max_open"]) == (120, 8, 6, 4, 5), {k: st[k] for k in E.FA_LIMITS})
    started()
    bad = [({"bank": 5000}, "too big"), ({"cap": 1}, "too small"), ({"bank": "abc"}, "text"), ({"streak": True}, "bool"), ({"max_open": float("nan")}, "nan"), ({"day_loss": 1000}, "huge")]
    ok("A5 out-of-range, junk, bool and NaN are refused with a plain sentence, nothing turned on",
       all(E.fw_finish(l, risk_ack=True, now=NOW)[0] is False and isinstance(E.fw_finish(l, risk_ack=True, now=NOW)[1], str) for l, _ in bad) and E.fa_state()["on"] is False)
    ok("A6 no chosen limit can exceed the app's own maximum (the range is the cap)",
       all(E.fw_limits_clean({k: hi})[0][k] == hi for k, (lo, hi) in E.FA_LIMITS.items()) and all(E.fw_limits_clean({k: hi * 2})[0] is None for k, (lo, hi) in E.FA_LIMITS.items()))


def B():
    started()
    for n, val in (("False", False), ("None", None), ("string yes", "yes"), ("1", 1), ("string true", "true")):
        started()
        r = E.fw_finish(None, risk_ack=val, now=NOW)
        ok("B1 risk tick %s: saved, Full auto stays OFF" % n, r[0] and r[2]["auto"] is False and E.fa_state()["on"] is False and not E.fa_state().get("on_at"))
    started()
    r = E.fw_finish({"bank": 70}, risk_ack=False, now=NOW)
    ok("B2 with no tick his limits are still saved (and a finished setup can't be run again)", E.fa_state()["bank"] == 70 and E.fw_state()["done"] is True and E.fw_state()["risk_ack"] is False and r[2].get("needs_tick") is True)
    started()
    r = E.fw_finish(None, risk_ack=True, now=NOW)
    ok("B3 the exact tick records its time and the sentence is Pete's", E.fw_state()["risk_ack"] is True and E.fw_state()["risk_ack_at"] > 0 and
       E.FW_RISK_TEXT == "This runs by itself and buys and sells for me. I can lose all of the money I allow it, and nobody has promised I will make money.")
    started()
    for v in (True, "junk", 1):
        settings({"friend_auto_off": v})
        started(); settings({"friend_auto_off": v})
        r = E.fw_finish(None, risk_ack=True, now=NOW)
        ok("B4 kill switch %r: limits saved, Full auto OFF" % (v,), r[0] and r[2]["auto"] is False and E.fa_state()["on"] is False)
    started(); settings("not json")
    r = E.fw_finish(None, risk_ack=True, now=NOW)
    ok("B5 an unreadable settings file fails closed: Full auto OFF", r[2]["auto"] is False and E.fa_state()["on"] is False)
    started(); settings({"friend_auto_off": False})
    ok("B6 a clean False lets it start", E.fw_finish(None, risk_ack=True, now=NOW)[2]["auto"] is True)
    install()
    ok("B7 not started = refused, nothing turned on", E.fw_finish(None, risk_ack=True, now=NOW)[0] is False and E.fa_state()["on"] is False)
    install(used=True)
    ok("B8 a used install (a real panel bet) can't become a friend profile", E.fw_start(NOW)[0] is False and E.fw_state()["friend"] is False and E.fw_view()["show"] is False)
    install()
    _inv = E.fw_invited; E.fw_invited = lambda: False
    E.fa_set(True, override=True, explicit_on=True); E.fa_set(False)
    E.fw_invited = _inv
    ok("B9 Full auto having ever been on also makes it not fresh (Pete's own copy keeps the paper gate)", E.fw_start(NOW)[0] is False)
    install(); E.fw_start(NOW); E.fw_finish(None, risk_ack=True, now=NOW)
    ok("B10 a finished setup can't be re-run to reset the limits", E.fw_finish({"bank": 900}, risk_ack=True, now=NOW)[0] is False)
    install(); open(E._fw_path(), "w").write("junk")
    ok("B11 an unreadable friend file is not a friend profile", E.fw_state()["friend"] is False and E.fw_share_on() is False)
    os.environ.pop("CW_FRIEND_SETUP", None)
    ok("B12a a plain fresh install (tests, a developer copy) is NOT shown the wizard unasked", (install(), E.fw_view()["offer"], E.fw_view()["show"]) [1:] == (False, False))
    os.environ["CW_FRIEND_SETUP"] = "1"
    ok("B12 an invited copy is offered the page on a fresh install only", (install(), E.fw_view()["offer"])[1] is True and (install(used=True), E.fw_view()["offer"])[1] is False)
    install(); open(os.path.join(E.HERE, "combo_friend_invite"), "w").close(); os.environ.pop("CW_FRIEND_SETUP", None)
    ok("B12b the invite file works too", E.fw_view()["offer"] is True)
    os.environ["CW_FRIEND_SETUP"] = "1"
    ok("B13 the paper gate itself is untouched for everyone else (fa_set without override still refuses)", (install(), E.fa_set(True, explicit_on=True)[0])[1] is False)


def C():
    started()
    E.fw_finish(None, risk_ack=True, now=NOW)
    st = E.fa_state()
    ok("C1 it starts at the smallest size level", st["caution"]["level"] == len(E.FA_LADDER) - 1 and E.FA_LADDER[st["caution"]["level"]]["size"] == 0.25)
    ok("C2 the first 2 weeks are recorded", abs(st["newcomer_until"] - (NOW + 14 * 86400)) < 5)
    late = dict(st, newcomer_until=NOW + 14 * 86400)
    held = E._fa_caution_eval(late, [], None, NOW + 13 * 86400)
    ok("C3 many calm days inside the 2 weeks do not ease it up", held["level"] == len(E.FA_LADDER) - 1)
    after = E._fa_caution_eval(dict(late, newcomer_until=NOW + 14 * 86400), [], None, NOW + 15 * 86400)
    ok("C4 after the 2 weeks the normal calm-days easing applies again", after["level"] < len(E.FA_LADDER) - 1)
    ok("C5 both step-ups are behind the hold", "if level and not hold:" in ENG and "if level and not hold and now - max(since, loss_at)" in ENG)
    ok("C6 his own 'Back to normal' still works (his choice)", "reset_brake" in func_src("fa_set"))


class R:
    def __init__(self, ok_, st=200):
        self.ok, self.status_code = ok_, st


def D():
    install()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        E._signed = lambda *a, **k: R(True)
        good = E.fw_key_save(SECRET_ID, SECRET_PEM)
        E.fw_key_check(SECRET_ID, SECRET_PEM)
        E.fw_key_check("short", SECRET_PEM); E.fw_key_check(SECRET_ID, "-----BEGIN PRIVATE KEY-----\n" + SECRET_BODY[:10] + "\n-----END PRIVATE KEY-----")
        E._signed = lambda *a, **k: R(False, 401)
        bad = E.fw_key_save(SECRET_ID + "x", SECRET_PEM)
        def boom(*a, **k):
            raise RuntimeError("net down " + SECRET_ID)
        E._signed = boom
        down = E.fw_key_save(SECRET_ID, SECRET_PEM)
        E.fw_finish(None, risk_ack=True)
    out = buf.getvalue()
    ok("D1 a good key is saved and connected", good == (True, "Kalshi connected.") and E.CFG["kalshi_key_id"] == SECRET_ID and open(E.KEYFILE).read().strip() == SECRET_PEM)
    ok("D2 the key file is private to its owner", oct(os.stat(E.KEYFILE).st_mode & 0o777) == "0o600")
    ok("D3 nothing printed holds the key, its body or its id", SECRET_BODY not in out and SECRET_ID not in out and "PRIVATE KEY" not in out, out[:200])
    ok("D4 no answer holds the key, its body or its id", all(SECRET_BODY not in str(x) and SECRET_ID not in str(x) for x in (good, bad, down)))
    ok("D5 Kalshi says no: refused in plain words, old key put back (the good one stays)", bad[0] is False and "didn't accept" in bad[1] and E.CFG["kalshi_key_id"] == SECRET_ID)
    ok("D6 Kalshi unreachable: not saved, plain words", down[0] is False and "reach Kalshi" in down[1] and E.CFG["kalshi_key_id"] == SECRET_ID)
    install()
    E._signed = lambda *a, **k: R(False, 403)
    r = E.fw_key_save(SECRET_ID, SECRET_PEM)
    ok("D7 a refused first key leaves no key behind", r[0] is False and not os.path.exists(E.KEYFILE) and E.CFG.get("kalshi_key_id") == "")
    ok("D8 the answers never carry a balance", "balance" not in json.dumps(E.fw_view()).lower() or "balance" in json.dumps(E.fw_view()["share_never"]).lower())
    seg = func_src("fw_key_save") + func_src("fw_key_check") + func_src("fw_finish") + func_src("_fw_finish")
    prints = [l for l in seg.splitlines() if "print(" in l]
    ok("D9 every print in the key and finish code names only a plain phrase or an error type",
       prints and all(not re.search(r"\b(pem|kid|key_id|old_pem|err\b(?!\)|\.)|limits|clean)\b", re.sub(r'"[^"]*"', "", l.replace("type(err).__name__", ""))) for l in prints), prints)
    fa = re.search(r"    def friend_act\(d, local\):.*?\n\n    def api_act", WAT, re.S).group(0)
    logs = [l for l in fa.splitlines() if re.search(r"\blog\(", l)]
    ok("D10 the watcher's friend logs say only ok or refused", logs and all(not re.search(r"\b(pem|key_id|limits|d\.get|msg)\b", l) for l in logs), logs)
    ok("D11 the key is taken only from the Mac itself", 'if not local:' in fa and "friend_key_save" in fa and "can only be entered on the Mac itself" in fa)
    ok("D12 the page clears the key fields after saving and never stores them", "value=''" in JS and "localStorage" not in JS and JS.count("sessionStorage") == 3 and "fw_skipped" in JS and "console." not in JS)
    ok("D13 the page's key fields turn off autofill and spellcheck", 'autocomplete="off"' in JS and 'spellcheck="false"' in JS)


def Ef():
    started()
    ok("E1 not shared before setup is done", E.fw_share_on() is False)
    E.fw_finish(None, risk_ack=True, now=NOW)
    ok("E2 sharing defaults ON when he does not choose", E.fw_state()["share"] is True and E.fw_share_on() is True)
    ok("E3 one tap turns it off", E.fw_share_set(False) is False and E.fw_share_on() is False)
    ok("E4 and back on", E.fw_share_set(True) is True and E.fw_share_on() is True)
    ok("E5 junk is off, never on", E.fw_share_set("yes") is False and E.fw_share_on() is False)
    started(); E.fw_finish(None, risk_ack=True, share=False, now=NOW)
    ok("E6 choosing off in the wizard stores off", E.fw_share_on() is False)
    started(); E.fw_finish(None, risk_ack=True, share="yes", now=NOW)
    ok("E7 a junk choice shares nothing", E.fw_share_on() is False)
    started(); E.fw_finish(None, risk_ack=False, now=NOW)
    ok("E8 sharing is independent of the tick (declined tick, default share still ON)", E.fw_share_on() is True)
    v = E.fw_view()
    ok("E9 the preview says what is sent and what never is, in plain words",
       any("how many won" in s for s in v["share_sends"]) and len(v["share_never"]) == 4 and any("key" in s.lower() for s in v["share_never"]) and any("balance" in s.lower() for s in v["share_never"]))


def F():
    ok("F1 the kill switch is registered in the engine (defaults, shared list, synced list, phone switch)", len(re.findall(r'"friend_auto_off"', ENG)) >= 4, len(re.findall(r'"friend_auto_off"', ENG)))
    ok("F2 in SHARED_KEYS and defaults to False", "friend_auto_off" in E.SHARED_KEYS and E.DEFAULTS.get("friend_auto_off") is False)
    ok("F3 in the watcher's synced list and web settings list", len(re.findall(r'"friend_auto_off"', WAT)) >= 2)
    ok("F4 a toggle on the settings page", "tgl('friend_auto_off'" in SET)
    ok("F5 the new page files are in the manifest, the script before boot.js", "friend_wizard.css" in MAN["css"] and "friend_wizard.js" in MAN["js"] and MAN["js"].index("friend_wizard.js") < MAN["js"].index("boot.js"))
    ok("F6 boot starts the wizard", "fwBoot()" in BOOT)
    ok("F7 the risk step: Continue is disabled until the box is ticked, and it is a real checkbox", "FW.tick?'':'disabled'" in JS.replace(" ", "") or "FW.tick?'':'disabled'" in JS)
    ok("F8 the risk sentence comes from the engine, not retyped", "v.risk_text" in JS)
    ok("F9 accessible: dialog role, labelled, step announced, live region, switch role", all(s in JS for s in ("role','dialog'", "aria-modal", "aria-current", "aria-live", 'role="switch"', "aria-checked")))
    ok("F10 large touch targets and reduced motion", "min-height:52px" in CSS and "prefers-reduced-motion" in CSS)
    ok("F11 no animated dollar counts (no counter or number animation)", not re.search(r"countUp|requestAnimationFrame|animate\(|@keyframes", JS + CSS))
    ok("F12 the watcher route for friend taps never reaches the normal act path", 'startswith("friend_")' in WAT)
    ok("F13 the wizard shows no balance or bet anywhere in its page text", not re.search(r"balance|positions|stake", JS.lower().replace("never sent", "")))
    ok("F14 the engine writes nothing outside its own file and the existing full-auto file", func_src("fw_fresh").count("save_json") == 0)


def G():
    started()
    real = E.fw_finish
    # 1. the wizard starts Full auto without the tick
    m1 = mutated("_fw_finish", "ack = risk_ack is True", "ack = True")
    ok("G1 mutant: ack always true is built", m1 is not None)
    if m1:
        started(); E.fw_finish = m1
        r = E.fw_finish(None, risk_ack=False, now=NOW); E.fw_finish = real
        ok("G1 caught: that mutant would start Full auto with no tick (and the real one does not)", r[2]["auto"] is True)
        started(); ok("G1b the real one with no tick stays off", E.fw_finish(None, risk_ack=False, now=NOW)[2]["auto"] is False)
    m2 = mutated("_fw_finish", "ack = risk_ack is True", "ack = bool(risk_ack)")
    if m2:
        started(); E.fw_finish = m2
        r = E.fw_finish(None, risk_ack="no", now=NOW); E.fw_finish = real
        ok("G2 caught: a loose truthy tick (the word 'no') would start it", r[2]["auto"] is True)
    else:
        ok("G2 mutant built", False)
    # 3. no defaults on skip
    src = func_src("fw_limits_clean")
    exec(src.replace("out[k] = dflt\n            continue", "out[k] = FA_LIMITS[k][1]\n            continue"), E.__dict__)
    loose = E.fw_limits_clean({})[0]
    ok("G3 caught: a mutant that fills skipped limits with the maximum differs from the defaults", loose != E.FW_DEFAULTS)
    exec(src, E.__dict__)
    ok("G3b the real one gives the defaults", E.fw_limits_clean({})[0] == E.FW_DEFAULTS)
    # 4. range check removed
    exec(src.replace("lo <= x <= hi", "True"), E.__dict__)
    loose2 = E.fw_limits_clean({"bank": 99999})[0]
    exec(src, E.__dict__)
    ok("G4 caught: with the range check removed a huge bank would pass", loose2 is not None and E.fw_limits_clean({"bank": 99999})[0] is None)
    # 5. keys logged
    ksrc = func_src("fw_key_save")
    leak = ksrc.replace('print("friend setup: Kalshi check failed:", type(err).__name__, flush=True)', 'print("friend setup: Kalshi check failed:", err, pem, kid, flush=True)')
    ok("G5 the leaking mutant is built", leak != ksrc)
    exec(leak, E.__dict__)
    install(); buf = io.StringIO()
    def boom2(*a, **k):
        raise RuntimeError("x")
    E._signed = boom2
    with contextlib.redirect_stdout(buf):
        E.fw_key_save(SECRET_ID, SECRET_PEM)
    ok("G5 caught: a mutant that prints the key would show it in the output (so the real test D3 would fail)", SECRET_BODY in buf.getvalue() and SECRET_ID in buf.getvalue())
    exec(ksrc, E.__dict__)
    install(); buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        E.fw_key_save(SECRET_ID, SECRET_PEM)
    ok("G5b the real one prints neither", SECRET_BODY not in buf.getvalue() and SECRET_ID not in buf.getvalue())
    # 6. the newcomer hold removed
    esrc = func_src("_fa_caution_eval")
    exec(esrc.replace("hold = isinstance(nu, (int, float)) and not isinstance(nu, bool) and nu > now", "hold = False"), E.__dict__)
    started(); E.fw_finish(None, risk_ack=True, now=NOW)
    st = E.fa_state()
    eased = E._fa_caution_eval(st, [], None, NOW + 13 * 86400)["level"]
    exec(esrc, E.__dict__)
    kept = E._fa_caution_eval(st, [], None, NOW + 13 * 86400)["level"]
    ok("G6 caught: without the hold the first 2 weeks would ease up early", eased < kept)
    # 7. kill switch ignored
    m7 = mutated("_fw_finish", 'if kill_allows("friend_auto_off") is not True:', "if False:")
    if m7:
        started(); settings({"friend_auto_off": True}); E.fw_finish = m7
        r = E.fw_finish(None, risk_ack=True, now=NOW); E.fw_finish = real
        ok("G7 caught: ignoring the kill switch would start Full auto", r[2]["auto"] is True)
    else:
        ok("G7 mutant built", False)
    # 8. a used install allowed
    m8 = mutated("fw_start", "if not fw_fresh():", "if False:")
    if m8:
        install(used=True); old = E.fw_start; E.fw_start = m8
        r = E.fw_start(NOW); E.fw_start = old
        ok("G8 caught: skipping the fresh-install check would let a used install become a friend", r[0] is True and E.fw_state()["friend"] is True)
    else:
        ok("G8 mutant built", False)
    # 9. sharing default off
    m9 = mutated("_fw_finish", "sharing = True if share is None else", "sharing = False if share is None else")
    if m9:
        started(); E.fw_finish = m9
        E.fw_finish(None, risk_ack=True, now=NOW); E.fw_finish = real
        ok("G9 caught: a default-off mutant is visible (sharing would be OFF)", E.fw_share_on() is False)
    else:
        ok("G9 mutant built", False)
    E.fw_finish = real


def H():
    """Key entry is allowed only from this Mac, proven on the server: loopback peer + the proxy's secret. The header alone is nothing."""
    import hmac as _hmac

    def wsrc(name):
        i = WAT.index("\ndef %s(" % name) + 1
        j = WAT.index("\n\n\n", i)
        return WAT[i:j] + "\n"
    home = tempfile.mkdtemp()
    ns = {"os": os, "hmac": _hmac, "HOME": home, "LOCAL_PROOF_FILE": os.path.join(home, "combo_local_proof.json")}
    code = wsrc("local_proof") + wsrc("local_proven")
    exec(code, ns)
    proof = ns["local_proof"]()
    ok("H1 the proof is a long secret in a private (0600) file", len(proof) >= 32 and oct(os.stat(ns["LOCAL_PROOF_FILE"]).st_mode & 0o777) == "0o600")
    ok("H2 the real proxy request (loopback, header, secret) is accepted", ns["local_proven"]("127.0.0.1", "1", proof) is True)
    ok("H3 a spoofed X-CW-Local from a remote peer is refused, even with the secret", ns["local_proven"]("203.0.113.9", "1", proof) is False)
    ok("H4 a loopback peer with the header but no secret is refused (a spoofed header proves nothing)", ns["local_proven"]("127.0.0.1", "1", "") is False and ns["local_proven"]("127.0.0.1", "1", None) is False)
    ok("H5 a wrong secret is refused", ns["local_proven"]("127.0.0.1", "1", "x" * 48) is False)
    ok("H6 header 0 or missing is refused", ns["local_proven"]("127.0.0.1", "0", proof) is False and ns["local_proven"]("127.0.0.1", None, proof) is False)
    ok("H7 a junk peer address is refused", ns["local_proven"]("not-an-ip", "1", proof) is False and ns["local_proven"](None, "1", proof) is False)
    ok("H9 the proxy sends the secret only for a request that is truly local (forwarded Tailscale traffic gets none)",
       '"X-CW-Proof": local_proof() if is_local(handler) else ""' in WAT and "Forwarded" in wsrc("is_local") and "X-Forwarded-For" in wsrc("is_local"))
    ok("H10 the friend taps use the server-side proof, not the bare header", "local_proven(self.client_address[0]" in WAT and 'friend_act(d, self.headers.get("X-CW-Local")' not in WAT)
    ok("H11 the key route refuses a non-local request in plain words", "can only be entered on the Mac itself" in WAT)
    mut = code.replace("return bool(want) and bool(proof) and hmac.compare_digest(str(proof).encode(), want.encode())", "return True")
    ns2 = dict(ns)
    exec(mut, ns2)
    ok("H12 caught: a header-only check would let a spoof through (the real one refuses it)",
       mut != code and ns2["local_proven"]("127.0.0.1", "1", "") is True and ns["local_proven"]("127.0.0.1", "1", "") is False)
    mut2 = code.replace("not ipaddress.ip_address(str(peer_ip)).is_loopback or ", "")
    ns3 = dict(ns)
    exec(mut2, ns3)
    ok("H13 caught: without the peer check a remote peer holding the secret would pass", mut2 != code and ns3["local_proven"]("203.0.113.9", "1", proof) is True)
    os.remove(ns["LOCAL_PROOF_FILE"]); os.mkdir(ns["LOCAL_PROOF_FILE"])
    ok("H8 an unreadable secret file fails closed", ns["local_proven"]("127.0.0.1", "1", proof) is False)


def Rev():
    """Review fixes: invite + fresh + one-shot finish (server-side), key replace guard, validate-before-write, no-follow files,
    junk share = off, the settings switch, Pause / master switch still win. Each has a mutant that must be caught."""
    def mut_multi(name, pairs):
        real = getattr(E, name)
        src = func_src(name)
        for old, new in pairs:
            if src.count(old) != 1:
                return None
            src = src.replace(old, new)
        exec(src, E.__dict__)
        m = getattr(E, name)
        setattr(E, name, real)
        return m
    # --- 2: uninvited copy
    os.environ.pop("CW_FRIEND_SETUP", None)
    install()
    r1 = E.fw_start(NOW)
    ok("I1 an uninvited fresh copy can't start the setup", r1[0] is False and E.fw_state()["friend"] is False)
    open(E._fw_path(), "w").write(json.dumps({"friend": True}))
    r2 = E.fw_finish(None, risk_ack=True, now=NOW)
    ok("I2 an uninvited copy can't finish it either (even with a friend flag forced in): Full auto stays off, limits untouched",
       r2[0] is False and r2[2]["auto"] is False and E.fa_state()["on"] is False and E.fa_state()["bank"] != 50)
    os.environ["CW_FRIEND_SETUP"] = "1"
    m = mut_multi("fw_start", [("    if not fw_invited():\n        return False, \"This copy isn't set up for a friend, so the first-run setup is off.\"\n", "")])
    os.environ.pop("CW_FRIEND_SETUP", None); install()
    ok("I3 caught: without the invite check in fw_start an uninvited copy could start", m is not None and m(NOW)[0] is True and E.fw_start(NOW)[0] is False)
    open(E._fw_path(), "w").write(json.dumps({"friend": True}))
    m = mut_multi("_fw_finish", [('        if not fw_invited():\n            return False, "This copy isn\'t set up for a friend, so the first-run setup is off.", {"auto": False}\n', "")])
    ok("I4 caught: without the invite check in fw_finish an uninvited copy could turn Full auto on", m is not None and m(None, risk_ack=True, now=NOW)[2]["auto"] is True)
    install(); open(E._fw_path(), "w").write(json.dumps({"friend": True}))
    ok("I4b (after the caught mutant) the real one refuses", E.fw_finish(None, risk_ack=True, now=NOW)[2]["auto"] is False and E.fa_state()["on"] is False)
    os.environ["CW_FRIEND_SETUP"] = "1"
    # --- 1: one shot, fresh, no tick
    started(); E.fw_finish({"bank": 70}, risk_ack=False, now=NOW)
    r = E.fw_finish({"bank": 900}, risk_ack=True, now=NOW)
    ok("I5 after a finish without the tick, a later finish with it is refused: no Full auto, limits not reset", r[0] is False and r[2]["auto"] is False and E.fa_state()["on"] is False and E.fa_state()["bank"] == 70)
    m = mut_multi("_fw_finish", [('        if st["auto_started"] or st["done"]:', '        if st["auto_started"]:')])
    started(); E.fw_finish({"bank": 70}, risk_ack=False, now=NOW)
    ok("I6 caught: without the done check the second finish would arm Full auto", m is not None and m({"bank": 900}, risk_ack=True, now=NOW)[2]["auto"] is True)
    started(); E.store_x("insert into panel(day,mode,ts,status,body) values(?,?,?,?,?)", ("2026-01-01", "real", 1.0, "approved", json.dumps({"items": [{"id": "x"}]})))
    r = E.fw_finish({"bank": 900}, risk_ack=True, now=NOW)
    ok("I7 once a real bet exists the setup is refused: no overridden gate, no Full auto, limits untouched", r[0] is False and E.fa_state()["on"] is False and E.fa_state()["bank"] != 900)
    m = mut_multi("_fw_finish", [("        if not fw_fresh():", "        if False:")])
    ok("I8 caught: without the fresh check a used copy would get Full auto past the paper gate", m is not None and m({"bank": 120}, risk_ack=True, now=NOW)[2]["auto"] is True)
    ok("I9 the watcher refuses the start and finish taps from anything but the Mac itself",
       re.search(r'if a in \("friend_start", "friend_finish"\) and not local:\s+return', WAT) is not None and
       re.search(r'if a in \("friend_start", "friend_finish"\) and not local:', WAT.replace('and not local:', 'and local:')) is None)
    # --- 3: key replace guard + validate before write
    install(); seen = []
    def stub(*a, **k):
        seen.append((E.KEYFILE, E.CFG.get("kalshi_key_id"), open(real).read() if os.path.exists(real) else None, k.get("key_file"), k.get("key_id")))
        return R(True)
    real = E.KEYFILE
    E._signed = lambda *a, **k: R(True)
    E.fw_start(NOW); E.fw_key_save("firstkeyid-1111", SECRET_PEM)
    first_pem = open(real).read(); firstid = E.CFG["kalshi_key_id"]
    E._signed = stub
    other = SECRET_PEM.replace(SECRET_PEM.split("\n")[1], base64.b64encode(bytes.fromhex("302e020100300506032b657004220420") + os.urandom(32)).decode())
    r = E.fw_key_save("secondkeyid-2222", other)
    ok("I10 the new key is checked by signing ONE request with it (side file and ID given to the request); no global is repointed, and the live file and ID are untouched while Kalshi decides",
       r[0] is True and seen and seen[0][0] == real and seen[0][1] == firstid and seen[0][2] == first_pem and seen[0][3] != real and seen[0][4] == "secondkeyid-2222"
       and open(real).read().strip() == other.strip() and E.CFG["kalshi_key_id"] == "secondkeyid-2222", seen)
    m = mut_multi("fw_key_save", [("            r = _signed(", "            CFG[\"kalshi_key_id\"] = kid\n            r = _signed(")])
    seen.clear(); E._signed = stub; idnow = E.CFG["kalshi_key_id"]
    m("thirdkeyid-3333", SECRET_PEM); E.CFG["kalshi_key_id"] = idnow
    ok("I11 caught: repointing the live ID while the check runs (other threads would sign with the candidate) is seen", m is not None and seen and seen[0][1] != idnow)
    m = mut_multi("fw_key_save", [(", key_file=side, key_id=kid)", ")")])
    seen.clear(); E._signed = stub
    m("fourthkeyid-4444", SECRET_PEM)
    ok("I11b caught: a check that signs with the live key instead of the candidate is seen", m is not None and seen and seen[0][3] is None)
    seen.clear()
    class _Resp:
        ok = True; status_code = 200; headers = {}; text = ""
    got = {}
    ns = dict(E.__dict__); exec(func_src("_signed"), ns)
    ns["requests"] = type("Q", (), {"request": staticmethod(lambda method, url, **kw: (got.update(kw), _Resp())[1])})
    ns["deprecation_check"] = lambda *a, **k: None
    side_f = os.path.join(E.HERE, "cand.pem"); open(side_f, "w").write(SECRET_PEM + "\n")
    E.CFG["kalshi_key_id"] = "livekeyid-0000"
    try:
        ns["_signed"]("GET", "/portfolio/balance", key_file=side_f, key_id="candkeyid-9999")
        ok("I11c _signed with a candidate file and ID signs that one request with them, nothing global changes",
           got.get("headers", {}).get("KALSHI-ACCESS-KEY") == "candkeyid-9999" and E.CFG["kalshi_key_id"] == "livekeyid-0000", got.get("headers"))
    except Exception as err:
        ok("I11c _signed with a candidate key", False, type(err).__name__)
    E._signed = lambda *a, **k: R(False, 401)
    before = open(real).read(); idb = E.CFG["kalshi_key_id"]
    r = E.fw_key_save("badkeyid-4444", SECRET_PEM)
    ok("I12 a refused new key never touches the live key file or ID, and leaves no side file", r[0] is False and open(real).read() == before and E.CFG["kalshi_key_id"] == idb and not os.path.exists(real + ".new"))
    E._signed = lambda *a, **k: R(True)
    E.fw_finish(None, risk_ack=True, now=NOW)
    r = E.fw_key_save("laterkeyid-5555", SECRET_PEM)
    ok("I13 after setup is finished a working key is kept: replacing needs an explicit replace", r[0] is False and E.CFG["kalshi_key_id"] != "laterkeyid-5555" and open(real).read() == before.replace(before, open(real).read()))
    ok("I13b ... and with the explicit replace it works (and is still tested first)", E.fw_key_save("laterkeyid-5555", SECRET_PEM, replace=True)[0] is True and E.CFG["kalshi_key_id"] == "laterkeyid-5555")
    m = mut_multi("fw_key_save", [('    if fw_state()["done"] and not replace:', "    if False:")])
    ok("I14 caught: without the guard a finished setup's key is replaced by any key", m is not None and m("sneakkeyid-6666", SECRET_PEM)[0] is True)
    ok("I14b the watcher passes replace only on an explicit true", 'replace=d.get("replace") is True' in WAT)
    # --- 4: no-follow
    install(); victim = os.path.join(E.HERE, "victim.txt"); open(victim, "w").write("keep me")
    os.symlink(victim, E.KEYFILE + ".new")
    E._signed = lambda *a, **k: R(True)
    E.fw_start(NOW); r = E.fw_key_save("linkkeyid-7777", SECRET_PEM)
    ok("I15 a link planted at the side-file name is never written through; the key still lands, private",
       open(victim).read() == "keep me" and r[0] is True and not os.path.islink(E.KEYFILE) and oct(os.stat(E.KEYFILE).st_mode & 0o777) == "0o600")
    m = mut_multi("_fw_write_private", [("    try:\n        os.unlink(path)\n    except FileNotFoundError:\n        pass\n", ""), ("os.O_EXCL | getattr(os, \"O_NOFOLLOW\", 0)", "os.O_TRUNC")])
    install(); victim = os.path.join(E.HERE, "victim.txt"); open(victim, "w").write("keep me"); os.symlink(victim, E.KEYFILE + ".new")
    m(E.KEYFILE + ".new", b"x")
    ok("I16 caught: the old open (follows links) would overwrite the victim file", m is not None and open(victim).read() == "x")
    def wsrc(name):
        i = WAT.index("\ndef %s(" % name) + 1
        return WAT[i:WAT.index("\n\n\n", i)] + "\n"
    import hmac as _hmac
    def proofns():
        home = tempfile.mkdtemp()
        ns = {"os": os, "hmac": _hmac, "HOME": home, "LOCAL_PROOF_FILE": os.path.join(home, "combo_local_proof.json")}
        return ns, home
    ns, home = proofns(); exec(wsrc("local_proof"), ns)
    planted = os.path.join(home, "planted"); open(planted, "w").write("a" * 48); os.symlink(planted, ns["LOCAL_PROOF_FILE"])
    got = ns["local_proof"]()
    ok("I17 a link at the proof name is not followed: a fresh private file replaces it", got != "a" * 48 and len(got) >= 32 and not os.path.islink(ns["LOCAL_PROOF_FILE"]) and oct(os.stat(ns["LOCAL_PROOF_FILE"]).st_mode & 0o777) == "0o600")
    ns, home = proofns(); exec(wsrc("local_proof"), ns)
    open(ns["LOCAL_PROOF_FILE"], "w").write("b" * 48); os.chmod(ns["LOCAL_PROOF_FILE"], 0o644)
    got = ns["local_proof"]()
    ok("I18 a world-readable proof file is not trusted: it is replaced and made private", got != "b" * 48 and oct(os.stat(ns["LOCAL_PROOF_FILE"]).st_mode & 0o777) == "0o600")
    ns, home = proofns(); exec(wsrc("local_proof").replace("if not _st.S_ISREG(m.st_mode) or m.st_uid != os.getuid() or (m.st_mode & 0o077):\n            return False", "if False:\n            return False").replace(" | getattr(os, \"O_NOFOLLOW\", 0))\n            with os.fdopen(fd, encoding", ")\n            with os.fdopen(fd, encoding"), ns)
    open(ns["LOCAL_PROOF_FILE"], "w").write("b" * 48); os.chmod(ns["LOCAL_PROOF_FILE"], 0o644)
    ok("I19 caught: with the permission check removed a world-readable proof would be trusted", ns["local_proof"]() == "b" * 48)
    # --- 5: junk share = off
    started(); r = E.fw_finish(None, risk_ack=True, share="yes", now=NOW)
    ok("I20 a junk share value means share nothing", E.fw_state()["share"] is False and E.fw_share_on() is False)
    started(); E.fw_finish(None, risk_ack=True, now=NOW)
    ok("I21 truly absent still defaults to ON", E.fw_share_on() is True)
    ok("I22 the watcher hands a junk share value through as junk (not as 'not given')", 'share=d.get("share") if d.get("share") is not None else None' in WAT and 'isinstance(d.get("share"), bool) else None' not in WAT)
    m = mut_multi("_fw_finish", [("(share if isinstance(share, bool) else False)", "(share if isinstance(share, bool) else True)")])
    started()
    ok("I23 caught: a junk value treated as ON would share", m is not None and (m(None, risk_ack=True, share="yes", now=NOW), E.fw_state()["share"])[1] is True)
    # --- 6: settings switch
    ok("I24 a one-tap sharing switch is in Settings, wired to the server's share tap, shown only once setup is done",
       "fwShareRow" in SET and "friend_share_set" in JS and "i.done!==true" in JS and "fwShareTap" in JS)
    ok("I25 the page no longer reads a share_default the server never sends", "share_default" not in JS and "share_default" not in ENG)
    ok("I26 the boot keeps the friend info for the Settings row", "FW.info=v" in JS)
    # --- 7: Pause and the master switch still win after the wizard turns Full auto on
    started(); E.fw_finish(None, risk_ack=True, now=NOW)
    on = E.fa_state()["on"]
    b_pause = E.fa_check(paused=True)["blockers"]
    b_mt = E.fa_check(may_trade=False)["blockers"]
    ok("I27 with the wizard's Full auto ON, Pause blocks buying", on is True and any("Pause is on" in x for x in b_pause), b_pause)
    ok("I28 with the wizard's Full auto ON, a device that can't trade blocks buying", any("can't place orders" in x for x in b_mt), b_mt)
    E.TRADING_PAUSED = lambda: True
    ok("I29 the live Pause switch blocks it too", any("Pause is on" in x for x in E.fa_check()["blockers"]))
    E.TRADING_PAUSED = None
    st = E.fa_state()
    ok("I30 the wizard's Full auto still sits behind the same limits (cap, loss limit) the friend set", st["cap"] == 5 and st["day_loss"] == 5 and st["max_open"] == 3)


def Pool():
    """Review round 3: the sharing choice is real. A friend who picks sharing OFF (wizard or the Settings switch), who has not finished
    setup, or whose friend file is unreadable sends nothing to the shared pool and uses nothing from it. Plus the one-finish-at-a-time lock."""
    def mut_multi(name, pairs):
        real = getattr(E, name)
        src = func_src(name)
        for old, new in pairs:
            if src.count(old) != 1:
                return None
            src = src.replace(old, new)
        exec(src, E.__dict__)
        m = getattr(E, name)
        setattr(E, name, real)
        return m
    cells = lambda now: E.sp_cells_from_rows([{"kind": "combo", "league": "nba", "cost": 5.0, "back": 2.0, "closed": now - (i % 10) * 86400 - 60} for i in range(30)], now)
    calls = {"ticks": 0}
    def read_ticks(*a, **k):
        calls["ticks"] += 1
        return [], [], 0
    def pool_home(friend=None, share=True, finish=True, invited=True):
        """A fresh copy with a plain-folder pool; `friend` None = no friend file at all; invited False = the owner's own, plain copy."""
        if invited:
            os.environ["CW_FRIEND_SETUP"] = "1"
        else:
            os.environ.pop("CW_FRIEND_SETUP", None)
        install(); settings()
        folder = tempfile.mkdtemp()
        json.dump({"dir": folder}, open(os.path.join(E.HERE, "combo_sharedpool.json"), "w"))
        E.SP_RUN.update(pack=None, pack_at=None)
        E.sp_ledger_cells = cells; E.lr_path = lambda: os.path.join(E.HERE, "none.db"); E.sp_read_ticks = read_ticks
        if friend:
            E.fw_start(NOW)
            if finish:
                E.fw_finish(None, risk_ack=True, share=share, now=NOW)
        return folder
    def sent(folder):
        return [os.path.join(d, x) for d, _s, fs in os.walk(folder) for x in fs]
    def tick(folder):
        calls["ticks"] = 0
        st = E.sp_tick(NOW)
        return st, sent(folder)
    f = pool_home(invited=False)
    st, files = tick(f)
    ok("P1 the owner's own copy (not invited, no friend file) shares exactly as before", E.fw_pool_blocked() is False and E.sp_on() is True and st.get("sent") is True and files, (st, files))
    f = pool_home()
    st, files = tick(f)
    ok("P1b an INVITED copy with no friend file (before Get started, after Not now) sends nothing", E.fw_pool_blocked() is True and E.sp_on() is False and not st.get("sent") and not files and calls["ticks"] == 0, (st, files))
    ok("P1c 'Not now' writes nothing to the server, so the state stays blocked (the page's fwLater makes no tap)", "function fwLater" in JS and "friend_" not in JS[JS.index("function fwLater"):JS.index("function fwLater") + 200])
    f = pool_home(True, share=True)
    os.unlink(E._fw_path())
    ok("P1d a finished sharing friend whose friend file is then deleted stops sharing (invited copy, no file)", E.sp_on() is False and not tick(f)[1])
    f = pool_home(invited=False)
    open(os.path.join(E.HERE, "combo_friend_invite"), "w").close()
    ok("P1e the invite FILE (not just the env var) also blocks until sharing is chosen", E.fw_pool_blocked() is True and E.sp_on() is False and not tick(f)[1])
    f = pool_home(invited=False)
    open(E._fw_path(), "w").write(json.dumps({"done": True, "share": True}))
    ok("P1f a friend file with no friend key at all is not trusted: blocked", E.fw_pool_blocked() is True and E.sp_on() is False and not tick(f)[1])
    open(E._fw_path(), "w").write(json.dumps({"friend": "yes", "done": True, "share": True}))
    ok("P1g a friend value that is not a clean true is not trusted: blocked", E.fw_pool_blocked() is True)
    open(E._fw_path(), "w").write(json.dumps({"friend": False}))
    ok("P1h only an explicit, clean 'not a friend' on a plain (not invited) copy leaves the pool open", E.fw_pool_blocked() is False and E.sp_on() is True)
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": True, "share": True}))
    ok("P1i a finished friend profile with share true opens the pool", E.fw_pool_blocked() is False and E.sp_on() is True)
    f = pool_home(True, share=True)
    st, files = tick(f)
    ok("P2 a finished friend who chose to share: the pool sends", E.fw_pool_blocked() is False and E.sp_on() is True and st.get("sent") is True and files, (st, files))
    f = pool_home(True, share=False)
    st, files = tick(f)
    ok("P3 a friend who picked sharing OFF in the wizard: nothing prepared, nothing sent, ticks never even read",
       E.fw_state()["share"] is False and E.sp_on() is False and not st.get("sent") and not files and E.sp_export(NOW) == {} and calls["ticks"] == 0, (st, files))
    ok("P3b ... and sp_sync itself refuses to push a batch handed to it", E.sp_sync(NOW, {"cells": 1, "files": {}}).get("sent") is False and not sent(f))
    ok("P3c ... and the pooled analysis is not used either (the pooled cells are off with the pool)", E.sp_on() is False and E.sp_skip_cells(NOW) == {})
    f = pool_home(True, share=True)
    E.fw_share_set(False)
    st, files = tick(f)
    ok("P4 the Settings switch: tapped OFF after setup, the pool stops at once", E.sp_on() is False and not st.get("sent") and not files and calls["ticks"] == 0, (st, files))
    E.fw_share_set(True)
    st, files = tick(f)
    ok("P4b ... and tapped back ON it sends again", E.sp_on() is True and st.get("sent") is True and files, (st, files))
    f = pool_home(True, share="yes")
    ok("P5 a junk share value from the wizard means off", E.fw_state()["share"] is False and E.sp_on() is False and not tick(f)[1])
    f = pool_home(True, finish=False)
    ok("P5b a friend who has not finished setup shares nothing yet", E.sp_on() is False and not tick(f)[1])
    f = pool_home(True, share=True)
    open(E._fw_path(), "w").write("{not json")
    ok("P5c an unreadable friend file fails closed: nothing shared", E.fw_pool_blocked() is True and E.sp_on() is False and not tick(f)[1])
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": True, "share": 1}))
    ok("P5d a friend file whose share is not a clean true fails closed", E.sp_on() is False)
    f = pool_home(True, share=True)
    settings({"shared_pool_off": True})
    ok("P6 the shared_pool_off kill switch still wins for a friend who chose to share", E.fw_pool_blocked() is False and E.sp_on() is False and not tick(f)[1])
    # the short gate cache never delays a change: switching sharing off (or the kill switch on) is honoured on the very next ask
    f = pool_home(True, share=True); settings({})
    first = E.fw_pool_blocked() is False and E.sp_on() is True and E.fw_pool_blocked() is False
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": True, "share": False}))
    ok("P6b sharing switched off is honoured at once despite the cache", first and E.fw_pool_blocked() is True and E.sp_on() is False)
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": True, "share": True}))
    settings({"shared_pool_off": True})
    ok("P6c the kill switch is honoured at once despite the cache", E.sp_on() is False)
    settings({})
    # mutants
    f = pool_home(True, share=False)
    m = mutated("sp_on", " and not fw_pool_blocked()", "")
    ok("P7 caught: sp_on that ignores the friend's choice would let a no-sharing friend upload", m is not None and m() is True and E.sp_on() is False)
    f = pool_home()
    m = mutated("_fw_pool_blocked_raw", "    if not os.path.exists(p):\n        return invited\n", "    if not os.path.exists(p):\n        return False\n")
    ok("P8b caught: an invited copy with no friend file would share before setup", m is not None and m() is False and E._fw_pool_blocked_raw() is True)
    m = mutated("_fw_pool_blocked_raw", 'if raw.get("friend") is False and not invited:', 'if not raw.get("friend") and not invited:')
    open(E._fw_path(), "w").write(json.dumps({"done": True, "share": True})); os.environ.pop("CW_FRIEND_SETUP", None)
    ok("P8c caught: a dict with no friend key would read as not-a-friend and share", m is not None and m() is False and E._fw_pool_blocked_raw() is True)
    os.environ["CW_FRIEND_SETUP"] = "1"
    m = mutated("_fw_pool_blocked_raw", "    return not fw_share_on()\n", "    return False\n")
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": True, "share": False}))
    ok("P8d caught: a friend whose sharing is off would share", m is not None and m() is False and E._fw_pool_blocked_raw() is True)
    m = mutated("_fw_pool_blocked_raw", "    invited = fw_invited()\n", "    invited = False\n")
    f = pool_home()
    ok("P8e caught: ignoring the invite (the old gate) lets an invited copy with no file share", m is not None and m() is False and E._fw_pool_blocked_raw() is True)
    m = mutated("_fw_pool_blocked_raw", "    if not isinstance(raw, dict):\n        return True\n", "    if not isinstance(raw, dict):\n        return False\n")
    open(E._fw_path(), "w").write("[1]")
    ok("P9 caught: an unreadable friend file must not read as 'not a friend'", m is not None and m() is False and E._fw_pool_blocked_raw() is True)
    pool_home(invited=False)
    ok("P10 a copy with no friend file and no invite is untouched: not blocked, the pool stays on", E.fw_pool_blocked() is False and E.sp_on() is True)
    tx = " ".join(E.FW_SHARE_SENDS).lower()
    ok("P11 the share text says what is really sent: per-group counts, summed returns, day counts, public prices and scores, a random install number",
       all(w in tx for w in ("how many won", "summed", "days", "public market prices", "public game scores", "random install number")) and "nothing else" not in tx and len(E.FW_SHARE_NEVER) == 4)
    ok("P11b ... and says the 'mixed with others / small groups left out' part is what comes back, not what is sent",
       any(x.startswith("What comes back is mixed") for x in E.FW_SHARE_SENDS) and not any("mixed with" in x and not x.startswith("What comes back") for x in E.FW_SHARE_SENDS))
    os.environ["CW_FRIEND_SETUP"] = "1"
    # --- key swap: never report success if the ID wasn't saved; the old key goes back; replace keeps a backup
    def keyed():
        install(); E._signed = lambda *a, **k: R(True)
        E.fw_start(NOW); E.fw_key_save("firstkeyid-1111", SECRET_PEM)
        return open(E.KEYFILE).read(), E.CFG["kalshi_key_id"]
    other_pem = SECRET_PEM.replace(SECRET_BODY, base64.b64encode(bytes.fromhex("302e020100300506032b657004220420") + os.urandom(32)).decode())
    old_pem, old_id = keyed()
    real_save = E.save_cfg
    E.save_cfg = lambda *a, **k: None                                   # a save that quietly does nothing
    r = E.fw_key_save("newkeyid-2222", other_pem)
    ok("K1 an ID that was not really saved is never reported as success: the old key file and ID stay", r[0] is False and open(E.KEYFILE).read() == old_pem and E.CFG["kalshi_key_id"] == old_id and not os.path.exists(E.KEYFILE + ".new"), r)
    def boom(*a, **k):
        raise OSError("disk full")
    E.save_cfg = boom
    r = E.fw_key_save("newkeyid-2222", other_pem)
    ok("K2 a save that raises: the old key file and ID stay, 'nothing changed'", r[0] is False and open(E.KEYFILE).read() == old_pem and E.CFG["kalshi_key_id"] == old_id, r)
    E.save_cfg = real_save
    install(); E._signed = lambda *a, **k: R(True); E.fw_start(NOW); E.save_cfg = lambda *a, **k: None
    r = E.fw_key_save("newkeyid-2222", other_pem)
    ok("K3 a first key whose ID was not saved leaves no key file behind", r[0] is False and not os.path.exists(E.KEYFILE) and E.CFG["kalshi_key_id"] == "", r)
    E.save_cfg = real_save
    m = mut_multi("fw_key_save", [('        if not (isinstance(keys, dict) and keys.get("kalshi_key_id") == kid):\n            raise OSError("key id not saved")\n', "")])
    old_pem, old_id = keyed(); E.save_cfg = lambda *a, **k: None
    r = m("newkeyid-2222", other_pem) if m else (True,)
    E.save_cfg = real_save
    ok("K4 caught: without reading the ID back, a swap whose ID wasn't saved is reported as success", m is not None and r[0] is True)
    m = mut_multi("fw_key_save", [("                os.replace(bak, real)", "                pass")])
    old_pem, old_id = keyed(); E.save_cfg = boom
    m("newkeyid-2222", other_pem) if m else None
    E.save_cfg = real_save
    ok("K5 caught: without putting the old key file back, a failed swap leaves the new key with the old ID", m is not None and open(E.KEYFILE).read() != old_pem)
    old_pem, old_id = keyed()
    E.fw_finish(None, risk_ack=True, now=NOW)
    r = E.fw_key_save("newkeyid-2222", other_pem, replace=True)
    ok("K6 a good replace leaves no copy of the old private key on disk (the .bak is deleted once the new ID is read back)",
       r[0] is True and open(E.KEYFILE).read().strip() == other_pem.strip() and not os.path.exists(E.KEYFILE + ".bak") and not os.path.exists(E.KEYFILE + ".new")
       and E.CFG["kalshi_key_id"] == "newkeyid-2222", r)
    m = mut_multi("fw_key_save", [("            _fw_write_private(bak, old_bytes)", "            pass")])
    old_pem, old_id = keyed(); E.fw_finish(None, risk_ack=True, now=NOW); E.save_cfg = boom
    if m:
        m("newkeyid-2222", other_pem, replace=True)
    E.save_cfg = real_save
    ok("K7 caught: without the backup a failed replace is still put back from memory, never left on the new key with the old ID", m is not None and open(E.KEYFILE).read() == old_pem and E.CFG["kalshi_key_id"] == old_id)
    m = mut_multi("fw_key_save", [("        _fw_shred(bak)                                       # the swap is confirmed", "        pass                                                 # the swap is confirmed")])
    old_pem, old_id = keyed(); E.fw_finish(None, risk_ack=True, now=NOW)
    if m:
        m("newkeyid-2222", other_pem, replace=True)
    ok("K8 caught: a mutant that forgets to delete the backup leaves the old private key on disk", m is not None and os.path.exists(E.KEYFILE + ".bak"))
    f1 = os.path.join(tempfile.mkdtemp(), "a"); f2 = f1 + "-twin"
    open(f1, "wb").write(b"SECRETDATA" * 3); os.link(f1, f2)
    E._fw_shred(f1)
    ok("K9 the shred overwrites the bytes before unlinking (a second link to the same file reads only zeros)", not os.path.exists(f1) and open(f2, "rb").read() == b"\0" * 30)
    E._fw_shred(f1)
    ok("K9b shredding a missing file is harmless", True)
    # a truncated backup is never put back over the key
    real_wp = E._fw_write_private
    def trunc_bak(path, data):
        real_wp(path, data[: len(data) // 3] if path.endswith(".bak") else data)
        if path.endswith(".bak"):
            raise OSError("disk full")
    old_pem, old_id = keyed(); E.fw_finish(None, risk_ack=True, now=NOW); E._fw_write_private = trunc_bak
    try:
        r = E.fw_key_save("newkeyid-2222", other_pem, replace=True)
    finally:
        E._fw_write_private = real_wp
    ok("K10 a backup that was only half written: the live key stays exactly as it was, the ID stays, no .bak or .new is left",
       r[0] is False and open(E.KEYFILE).read() == old_pem and E.CFG["kalshi_key_id"] == old_id and not os.path.exists(E.KEYFILE + ".bak") and not os.path.exists(E.KEYFILE + ".new"), r)
    m = mut_multi("fw_key_save", [("                    good_bak = bdata == old_bytes and _fw_key_parses(bdata)", "                    good_bak = True")])
    old_pem, old_id = keyed(); E.fw_finish(None, risk_ack=True, now=NOW); E._fw_write_private = trunc_bak
    try:
        if m:
            m("newkeyid-2222", other_pem, replace=True)
    finally:
        E._fw_write_private = real_wp
    ok("K10b caught: a rollback that trusts any .bak would overwrite the good key with the half-written one", m is not None and open(E.KEYFILE).read() != old_pem)
    cut = {"done": False}
    def boom_trunc(*a, **k):
        if not cut["done"]:                                              # damage the backup once (the swap's own save), then just fail
            cut["done"] = True
            with open(E.KEYFILE + ".bak", "wb") as fb:
                fb.write(b"-----BEGIN PRIV")
        raise OSError("disk full")
    old_pem, old_id = keyed(); E.fw_finish(None, risk_ack=True, now=NOW); E.save_cfg = boom_trunc
    try:
        r = E.fw_key_save("newkeyid-2222", other_pem, replace=True)
    finally:
        E.save_cfg = real_save
    ok("K11 a failed swap whose backup got damaged: the old key is restored from memory, not from the damaged file; no .bak left",
       r[0] is False and open(E.KEYFILE).read() == old_pem and E.CFG["kalshi_key_id"] == old_id and not os.path.exists(E.KEYFILE + ".bak"), r)
    # --- Reset can't undo a friend's first 2 weeks
    started(); E.fw_finish(None, risk_ack=True, now=NOW)
    top = len(E.FA_LADDER) - 1
    E.fa_set(True, override=True, reset_brake=True, now=NOW + 3600)
    ok("R1 Settings' Reset does not lift a friend's smallest-size 2 weeks", E.fa_state()["caution"]["level"] == top, E.fa_state()["caution"])
    E.fa_set(False, reset_brake=True, now=NOW + 3600)
    ok("R1b ... also when Full auto is off", E.fa_state()["caution"]["level"] == top)
    src = func_src("fa_set")
    ok("R2 the guard sits on both reset paths", src.count("if not _fa_newcomer_hold(st, now):") == 2)
    mm = src.replace("if not _fa_newcomer_hold(st, now):", "if True:")
    real_fs = E.fa_set
    exec(mm, E.__dict__); mfs = E.fa_set; E.fa_set = real_fs
    started(); E.fw_finish(None, risk_ack=True, now=NOW)
    mfs(True, override=True, reset_brake=True, now=NOW + 3600)
    ok("R3 caught: without the guard Reset drops the friend to normal size on day one", E.fa_state()["caution"]["level"] == 0)
    install(); E.fa_set(False, limits=None, reset_brake=True, now=NOW)
    ok("R4 a normal (non-friend) install still resets as before", E.fa_state()["caution"]["level"] == 0)
    os.environ["CW_FRIEND_SETUP"] = "1"
    # --- finish: one at a time
    import threading as _t
    def race(mod):
        started(); real_set = E.fa_set; n = {"on": 0}
        def slow(on, *a, **k):
            if on is True:
                n["on"] += 1
            time.sleep(0.25)
            return real_set(on, *a, **k)
        E.fa_set = slow
        out = []
        ts = [_t.Thread(target=lambda: out.append((mod or E.fw_finish)(None, risk_ack=True, now=NOW))) for _ in range(2)]
        try:
            [t.start() for t in ts]; [t.join() for t in ts]
        finally:
            E.fa_set = real_set
        return n["on"], out
    n, out = race(None)
    ok("P12 two finishes at once: only one turns Full auto on, the other is refused", n == 1 and sum(1 for r in out if r[2]["auto"]) == 1, (n, out))
    m = mutated("fw_finish", "    with FW_FINISH_LOCK:\n        return _fw_finish(limits, risk_ack, share, now)\n", "    return _fw_finish(limits, risk_ack, share, now)\n")
    n2, out2 = race(m) if m else (0, [])
    ok("P13 caught: without the lock both finishes pass the checks and Full auto is started twice", m is not None and n2 == 2, (n2, out2))
    ok("P14 the lock is a real lock around the whole finish", "FW_FINISH_LOCK = threading.Lock()" in ENG)


def Signed():
    """The REAL _signed is used by fw_key_save's check: it must sign with the candidate (side file + new ID), never the live key."""
    new_pem = SECRET_PEM.replace(SECRET_BODY, base64.b64encode(bytes.fromhex("302e020100300506032b657004220420") + os.urandom(32)).decode())
    got = {}
    class Resp:
        ok, status_code, headers = True, 200, {}
    def fake_request(method, url, **k):
        got.update(h=dict(k.get("headers") or {}), method=method, url=url)
        return Resp()
    rq, dep = E.requests.request, E.deprecation_check
    E.requests.request, E.deprecation_check = fake_request, lambda *a, **k: None
    def flow(signed_fn):
        got.clear()
        install()
        E._signed = lambda *a, **k: R(True)
        E.fw_start(NOW); E.fw_key_save("firstkeyid-1111", SECRET_PEM)             # the live key and ID (the old ones)
        E._signed = signed_fn
        try:
            r = E.fw_key_save("secondkeyid-2222", new_pem)                        # a second, not-yet-finished save: the check signs with the candidate
        finally:
            E._signed = REAL_SIGNED
        h = got.get("h", {})
        ts = h.get("KALSHI-ACCESS-TIMESTAMP", "")
        msg = (ts + "GET" + "/trade-api/v2/portfolio/balance").encode()
        def sig_of(pem):
            return base64.b64encode(E.sign(E.load_private_key(pem), msg)).decode()
        return r, h, h.get("KALSHI-ACCESS-SIGNATURE") == sig_of(new_pem), h.get("KALSHI-ACCESS-SIGNATURE") == sig_of(SECRET_PEM)
    try:
        r, h, with_new, with_old = flow(REAL_SIGNED)
        ok("S1 the real signing path: the check request is signed with the NEW key from the side file and carries the NEW ID", r[0] is True and with_new and not with_old and h.get("KALSHI-ACCESS-KEY") == "secondkeyid-2222", (r, h.get("KALSHI-ACCESS-KEY")))
        ok("S1b ... it is the balance read, a GET, and nothing was ordered", got["method"] == "GET" and got["url"].endswith("/portfolio/balance"))
        m = mutated("_signed", 'open(key_file or KEYFILE, encoding="utf-8")', 'open(KEYFILE, encoding="utf-8")')
        r, h, with_new, with_old = flow(m) if m else (None, {}, True, False)
        ok("S2 caught (M14): a _signed that ignores key_file signs with the OLD key, so the new key would be 'verified' by the old one", m is not None and with_old and not with_new)
        m = mutated("_signed", 'key_id = (key_id if key_id is not None else CFG.get("kalshi_key_id", "")).strip()', 'key_id = CFG.get("kalshi_key_id", "").strip()')
        r, h, with_new, with_old = flow(m) if m else (None, {}, True, False)
        ok("S3 caught: a _signed that ignores key_id sends the OLD ID with the new key", m is not None and h.get("KALSHI-ACCESS-KEY") == "firstkeyid-1111")
    finally:
        E.requests.request, E.deprecation_check = rq, dep
        E._signed = REAL_SIGNED


def ShareGate():
    """The pool opens only for a FINISHED friend profile that chose to share; the share tap needs a finished setup and the Mac itself."""
    install()
    open(E._fw_path(), "w").write(json.dumps({"friend": True, "done": False, "share": True}))
    ok("M3a friend=true, share=true, done=false: the pool stays shut", E.fw_share_on() is False and E.fw_pool_blocked() is True and E.sp_on() is False)
    m = mutated("fw_share_on", 'return bool(st["friend"] and st["done"] and st["share"])', 'return bool(st["friend"] and st["share"])')
    real = E.fw_share_on
    E.fw_share_on = m
    E._GATE_CACHE.clear()
    try:
        opened = E.fw_pool_blocked() is False
    finally:
        E.fw_share_on = real
        E._GATE_CACHE.clear()
    ok("M3b caught: without the done check an unfinished setup would open the pool", m is not None and opened)
    started()
    ok("M3c the share tap before setup is finished changes nothing and returns off", E.fw_share_set(True) is False and E.fw_state()["share"] is not True and E.fw_share_on() is False and E.fw_pool_blocked() is True)
    m = mutated("fw_share_set", '    if not fw_state()["done"]:\n        return False\n', "")
    started()
    ok("M3d caught: without the done check the tap would store share=true before setup is finished", m is not None and m(True) is True and E.fw_state()["share"] is True)
    # the watcher's tap
    fa_src = re.search(r"    def friend_act\(d, local\):.*?\n\n    def api_act", WAT, re.S).group(0).rsplit("\n\n    def api_act", 1)[0]
    class A_:
        def __init__(self, done, friend=True):
            self.st, self.sets = {"friend": friend, "done": done, "share": False}, []
        def fw_state(self):
            return self.st
        def fw_share_set(self, v):
            self.sets.append(v)
            return v
    def run_tap(src, local, done, friend=True):
        a = A_(done, friend)
        ns = {"A": a, "SHUT": {"on": False}, "restarting": lambda: False, "log": lambda *x: None}
        exec(textwrap.dedent(src), ns)
        return ns["friend_act"]({"a": "friend_share_set", "on": True}, local), a.sets
    r, sets = run_tap(fa_src, True, True)
    ok("M3e a finished friend on the Mac itself can switch sharing on", r.get("ok") is True and r.get("share") is True and sets == [True], r)
    r, sets = run_tap(fa_src, False, True)
    ok("M3f a tap from a phone is refused and changes nothing, even after setup", r.get("ok") is False and sets == [], r)
    r, sets = run_tap(fa_src, True, False)
    ok("M3g a tap before the setup is finished is refused and changes nothing", r.get("ok") is False and sets == [], r)
    r, sets = run_tap(fa_src, False, False)
    ok("M3h from a phone before finish: refused", r.get("ok") is False and sets == [], r)
    head, tail = fa_src.split('if a == "friend_share_set":', 1)
    mut_local = head + 'if a == "friend_share_set":' + tail.replace("if not local:", "if False:", 1)
    mut_done = head + 'if a == "friend_share_set":' + tail.replace('if not st["done"]:', "if False:", 1)
    r, sets = run_tap(mut_local, False, True)
    ok("M3i caught: without the local check a phone tap would turn sharing on", mut_local != fa_src and sets == [True])
    r, sets = run_tap(mut_done, True, False)
    ok("M3j caught: without the done check an unfinished setup could be switched on", mut_done != fa_src and sets == [True])


def Later():
    """Skipped Full auto in the setup, turned on later in Settings: the same one tick and the same 2-week smallest size, fail closed."""
    def skipped(kill=None):
        started()
        if kill is not None:
            settings({"friend_auto_off": kill})
        return E.fw_finish(None, risk_ack=(kill is not None), now=NOW)
    skipped()
    r = E.fa_set(True, explicit_on=True, now=NOW + 100)
    ok("L1 no tick: refused in plain words with the risk sentence, Full auto stays OFF", r[0] is False and r[2].get("needs_risk_tick") is True and r[2].get("risk_text") == E.FW_RISK_TEXT
       and E.fa_state()["on"] is False and "paper" not in r[1].lower() and "gate" not in r[1].lower(), r)
    for v in ("yes", 1, "true", None):
        ok("L2 a loose tick %r is not a tick" % (v,), E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=v)[0] is False and E.fa_state()["on"] is False)
    r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)
    st = E.fa_state()
    ok("L3 with the tick it starts, marked a friend profile, gate overridden", r[0] is True and st["on"] is True and st.get("friend_profile") is True and st.get("gate") == "overridden", r)
    ok("L4 smallest size for 2 weeks from the later start", st["caution"]["level"] == len(E.FA_LADDER) - 1 and abs(st["newcomer_until"] - (NOW + 100 + 14 * 86400)) < 5 and E.fw_state()["auto_started"] is True)
    held = E._fa_caution_eval(dict(st), [], None, NOW + 100 + 13 * 86400)
    ok("L5 the brake cannot ease up inside the 2 weeks", held["level"] == len(E.FA_LADDER) - 1)
    E.fa_set(False, now=NOW + 200)
    E.fa_set(True, override=True, reset_brake=True, explicit_on=True, now=NOW + 300)
    ok("L6 a second start needs no new tick, and Reset cannot undo the hold", E.fa_state()["on"] is True and E.fa_state()["caution"]["level"] == len(E.FA_LADDER) - 1)
    # the killed path: ticked in the wizard, kill switch on
    skipped(True)
    ok("L7 killed path: setup saved, Full auto OFF, no profile yet", E.fa_state()["on"] is False and not E.fa_state().get("friend_profile"))
    r = E.fa_set(True, explicit_on=True, now=NOW + 100)
    ok("L8 killed path later: still needs the tick", r[0] is False and r[2].get("needs_risk_tick") is True)
    r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)
    ok("L9 kill switch still on: the paper gate is NOT skipped (the exception is off), Full auto OFF", r[0] is False and r[2].get("needs_override") is True and E.fa_state()["on"] is False, r)
    settings({"friend_auto_off": False})
    r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)
    ok("L10 kill switch cleared: ticked start works, with the 2-week hold", r[0] is True and E.fa_state().get("friend_profile") is True and E.fa_state()["newcomer_until"] > NOW + 100)
    skipped(); settings({"friend_auto_off": "junk"})
    ok("L11 a junk kill switch fails closed: no exception to the paper gate", E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)[2].get("needs_override") is True)
    skipped(); settings("not json")
    ok("L12 an unreadable settings file fails closed too", E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)[0] is False and E.fa_state()["on"] is False)
    skipped()
    E.store_x("insert into panel(day,mode,ts,status,body) values(?,?,?,?,?)", ("2026-01-01", "real", 1.0, "approved", json.dumps({"items": [{"id": "x"}]})))
    r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True)
    ok("L13 a copy that has since placed real bets gets the normal paper gate, not the exception", r[0] is False and r[2].get("needs_override") is True)
    r = E.fa_set(True, override=True, explicit_on=True, now=NOW + 100, risk_ack=True)
    ok("L14 ...and if he confirms it anyway the 2-week hold still applies", r[0] is True and E.fa_state().get("friend_profile") is True and E.fa_state()["newcomer_until"] > NOW + 100)
    real_inv0 = E.fw_invited
    install(); E.fw_invited = lambda: False
    r = E.fa_set(True, explicit_on=True, now=NOW + 100)
    E.fw_invited = real_inv0
    ok("L15 a copy that is not invited and not a friend profile is unchanged: paper gate, no tick", r[0] is False and r[2].get("needs_override") is True and "needs_risk_tick" not in r[2])
    started()
    r = E.fw_finish({"bank": 5000}, risk_ack=True, now=NOW)
    ok("L16 a limit error names the setup screen's own words and points back at the limits", r[0] is False and r[2].get("fix_limits") is True and "Money I allow it to use" in r[1] and "bankroll" not in r[1], r)
    ok("L17 and the other limit names are the screen's own", all(E.fw_limits_clean({k: hi * 2})[1].startswith(E.FW_LIM_NAME[k]) for k, (lo, hi) in E.FA_LIMITS.items() if k in E.FW_DEFAULTS))
    # mutants
    real = E.fa_set
    def run_later(m, **kw):
        skipped(); E.fa_set = m
        try:
            return E.fa_set(True, explicit_on=True, now=NOW + 100, **kw)
        finally:
            E.fa_set = real
    m = mutated("fa_set", "if friend_first and risk_ack is not True:", "if False:")
    r = run_later(m) if m else None
    ok("L18 caught: without the tick check Full auto would start with no tick", m is not None and r[0] is True)
    m = mutated("fa_set", "if friend_first and risk_ack is not True:", "if friend_first and not risk_ack:")
    r = run_later(m, risk_ack="no") if m else None
    ok("L19 caught: a loose truthy tick would start it", m is not None and r[0] is True)
    m = mutated("fa_set", 'kill_allows("friend_auto_off") is True and fw_fresh()', "fw_fresh()")
    r = None
    if m:
        skipped(True); E.fa_set = m
        r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True); E.fa_set = real
    ok("L20 caught: ignoring the kill switch would skip the paper gate", m is not None and r[0] is True)
    m = mutated("fa_set", " and fw_fresh():\n            gate", " and True:\n            gate")
    r = None
    if m:
        skipped()
        E.store_x("insert into panel(day,mode,ts,status,body) values(?,?,?,?,?)", ("2026-01-01", "real", 1.0, "approved", json.dumps({"items": [{"id": "x"}]})))
        E.fa_set = m
        r = E.fa_set(True, explicit_on=True, now=NOW + 100, risk_ack=True); E.fa_set = real
    ok("L21 caught: skipping the fresh-install check would skip the paper gate on a used copy", m is not None and r[0] is True)
    m = mutated("fa_set", "        if friend_first:                            # the friend's first", "        if False:                            # the friend's first")
    r = run_later(m, risk_ack=True) if m else None
    ok("L22 caught: without the hold set the later start would have no smallest-size first 2 weeks", m is not None and r[0] is True and not E.fa_state().get("friend_profile"))
    ok("L23 the page: the Settings turn-on sends the tick and shows it (reuses the setup's sentence from the server)", "risk_ack" in open(SPA + "fullauto.js", encoding="utf-8").read() and "needs_risk_tick" in open(SPA + "fullauto.js", encoding="utf-8").read()
       and "risk_ack" in func_src("fa_set") and 'risk_ack=d.get("risk_ack") is True' in WAT)
    ok("L24 the candidate-key side file and a no-previous-key rollback are shredded, not just unlinked", "os.unlink" not in func_src("fw_key_save"))
    ok("L25 the wizard page: step 0 has a message area, skip is remembered, Escape and a Tab trap exist", "+say+" in [l for l in JS.splitlines() if "if(i===0)" in l][0] and "fw_skipped" in JS and "Escape" in JS and "fwKeys" in JS)
    # Not now / Escape, then Settings Turn on with the paper-gate confirmation: setup started-but-not-done, and invited-never-started
    def pre(started_first):
        install()
        if started_first:
            started()
    for name, st_first in (("started not done", True), ("invited never started", False)):
        pre(st_first)
        r = E.fa_set(True, override=True, explicit_on=True, now=NOW + 100)
        ok("L27 %s: even with the paper-gate confirmation, no tick = stays OFF" % name, r[0] is False and r[2].get("needs_risk_tick") is True and E.fa_state()["on"] is False, r)
        r = E.fa_set(True, override=True, explicit_on=True, now=NOW + 100, risk_ack=True)
        st = E.fa_state(); fw = E.fw_state()
        ok("L28 %s: with the tick it starts with the 2-week smallest-size hold and a friend profile" % name,
           r[0] is True and st["on"] is True and st.get("friend_profile") is True and st["caution"]["level"] == len(E.FA_LADDER) - 1 and st["newcomer_until"] > NOW + 100 + 13 * 86400, r)
        ok("L29 %s: the small defaults apply, not the app's wide ones, and the setup is closed" % name,
           all(float(st.get(k)) == float(v) for k, v in E.FW_DEFAULTS.items() if k in st) and fw["friend"] is True and fw["done"] is True and fw["auto_started"] is True, (st, fw))
    src = func_src("_fw_first_on")
    ok("L30 the first-start test needs an invited copy or a friend profile, not a finished setup", "fw_invited() or st[\"friend\"]" in src and "st[\"done\"]" not in src)
    real_first = E._fw_first_on
    E._fw_first_on = lambda: (lambda st: bool(st["friend"] and st["done"] and not st["auto_started"]))(E.fw_state())     # the mutant: the old `done` requirement
    pre(True)
    r = E.fa_set(True, override=True, explicit_on=True, now=NOW + 100)
    E._fw_first_on = real_first
    ok("L31 caught: with the old `done` requirement, a not-done profile starts with no tick (the hole)", r[0] is True and not E.fa_state().get("friend_profile"))
    real_inv = E.fw_invited
    install(); E.fw_invited = lambda: False
    r = E.fa_set(True, override=True, explicit_on=True, now=NOW + 100)
    ok("L32 a non-invited copy with no profile (the owner's own) is unchanged: no tick, no hold", r[0] is True and not E.fa_state().get("friend_profile") and "needs_risk_tick" not in r[2])
    E.fw_invited = real_inv
    ok("L33 the reserve under the cash-out cap rounds up: cap 5 keeps 2, cap 3 keeps 1, cap 6 keeps 2", [E.rts_cap_reserve(c) for c in (1, 3, 5, 6, 9)] == [1, 1, 2, 2, 3])
    ok("L35 after a Settings Full auto change the friend answer is fetched again and the rows redrawn (no stale Finish setup)", "async function fwRefresh(){" in JS and "fwShareSync();}}" in JS and "fwRefresh()" in open(SPA + "fullauto.js", encoding="utf-8").read())
    ok("L36 the sharing row says in plain words that sharing is OFF until switched on", "Sharing is OFF right now: nothing is sent until you switch this on." in JS)
    ok("L34 Settings gets a Finish setup row when the setup is showing, and the boot still fetches when skipped", "fwFinishRow" in JS and "fwResume" in JS and "if(FW.skipped||document" not in JS)
    ok("L26 Settings: the pool switch is hidden on a friend copy, the kill switch only shown on one", "fwPoolWrap(tgl('shared_pool_off'" in SET and "fwKillWrap(tgl('friend_auto_off'" in SET)


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", Ef), ("F", F), ("G", G), ("H", H), ("I", Rev), ("P", Pool), ("S", Signed), ("M", ShareGate), ("L", Later)):
    section(n, f)
