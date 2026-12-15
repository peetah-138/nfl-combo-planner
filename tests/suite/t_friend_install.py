# CHECK: group=static
# Friend install path (#1293): the first-run wizard opens only where fw_invited() finds ~/combowatch/combo_friend_invite, and
# nothing used to create it. Now the FRIEND download (watcher/Combo-Watcher-Friend.zip = the normal app plus one empty file,
# Contents/Resources/combo_friend_invite) makes the setup window write that marker; the NORMAL download never does, so the
# owner's own install never becomes a friend copy.
#  A  the normal zip has no marker entry; the friend zip has exactly one extra entry, empty, and every other file is identical
#  B  a normal bundle writes no marker (and an owner's existing copy stays unmarked); a friend bundle writes it, kept on later runs
#  C  friend mode: the marker alone is enough (the app was replaced later); the marker's name and place match the engine's
#  D  the setup page: friend copies skip Tailscale and the iPhone steps; the owner's page keeps them
#  E  the installer keeps a friend's app on the friend download; the Hub key step has a file picker beside the paste box
#  F  mutants: "always write the marker" and "any bundle counts as friend" are both caught
import os, sys, re, zipfile, tempfile, importlib.util

here = os.path.dirname(os.path.abspath(__file__))
repo = os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", ".."))
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else ": " + "; ".join(map(str, why))))
MARK = "combo_friend_invite"
APP = "Combo Watcher.app/Contents/Resources/"

def rd(*p):
    with open(os.path.join(repo, *p), encoding="utf-8") as f:
        return f.read()

# ---------------------------------------------------------------- A
zn = zipfile.ZipFile(os.path.join(repo, "watcher", "Combo-Watcher.zip"))
zf = zipfile.ZipFile(os.path.join(repo, "watcher", "Combo-Watcher-Friend.zip"))
ok("A1 the normal download has no friend marker", not any(MARK in n for n in zn.namelist()))
extra = set(zf.namelist()) - set(zn.namelist())
ok("A2 the friend download has exactly one extra file, the marker, empty", extra == {APP + MARK} and zf.read(APP + MARK) == b"", extra)
ok("A3 every other file in the friend download is identical to the normal one (the launcher is byte-identical, so an in-place app refresh never changes it)",
   set(zn.namelist()) <= set(zf.namelist()) and all(zn.read(n) == zf.read(n) for n in zn.namelist() if not n.endswith("/")))
info = {i.filename: i for i in zf.infolist()}
ok("A4 the launcher stays executable in the friend download", (info["Combo Watcher.app/Contents/MacOS/ComboWatcher"].external_attr >> 16) & 0o111 == 0o111)

# ---------------------------------------------------------------- B, C
SRC = rd("watcher", "setup_wizard.py")
real_home = os.environ.get("HOME")

def load(src, home, res_dir=None, tag="a"):
    """Loads setup_wizard.py (or a mutated copy) with HOME and --icon pointing into temp folders."""
    os.environ["HOME"] = home
    old = sys.argv
    sys.argv = ["setup_wizard.py"] + (["--icon", os.path.join(res_dir, "AppIcon.icns")] if res_dir else [])
    try:
        path = os.path.join(tempfile.mkdtemp(), "setup_wizard_%s.py" % tag)
        with open(path, "w") as f:
            f.write(src)
        spec = importlib.util.spec_from_file_location("sw_" + tag, path)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return m
    finally:
        sys.argv = old
        os.environ["HOME"] = real_home

def bundle(friend):
    d = tempfile.mkdtemp()
    open(os.path.join(d, "AppIcon.icns"), "w").close()
    if friend:
        open(os.path.join(d, MARK), "w").close()
    return d

def scenario(src, friend_bundle, tag):
    home = tempfile.mkdtemp()
    m = load(src, home, bundle(friend_bundle), tag)
    wrote = m.ensure_friend_marker()
    return m, home, wrote, os.path.exists(os.path.join(home, "combowatch", MARK))

m, home, wrote, exists = scenario(SRC, False, "normal")
ok("B1 a normal bundle writes no marker", not wrote and not exists)
ok("B2 a normal bundle is not friend mode", m.friend_mode() is False and m.bundle_is_friend() is False)
m, home, wrote, exists = scenario(SRC, True, "friend")
ok("B3 a friend bundle writes the marker in ~/combowatch", wrote and exists)
ok("B4 the marker is private (owner only) and empty", (os.stat(m.MARKER).st_mode & 0o077) == 0 and os.path.getsize(m.MARKER) == 0)
ok("B5 a friend bundle is friend mode, and running again is harmless", m.friend_mode() is True and m.ensure_friend_marker() is True and os.path.exists(m.MARKER))
home = tempfile.mkdtemp()
m = load(SRC, home, None, "nobundle")           # no --icon at all (a terminal run, or the owner's own copy)
ok("B6 no icon argument: no marker, not friend mode", m.ensure_friend_marker() is False and not os.path.exists(os.path.join(home, "combowatch", MARK)) and m.friend_mode() is False)
home = tempfile.mkdtemp()
os.makedirs(os.path.join(home, "combowatch"))
m = load(SRC, home, bundle(False), "owner")
ok("B7 an owner's existing install stays unmarked after the setup window starts", m.ensure_friend_marker() is False and not os.path.exists(m.MARKER))
# C: the marker alone keeps friend mode (the app was swapped for a normal build, or the window is run from a temp folder)
home = tempfile.mkdtemp()
os.makedirs(os.path.join(home, "combowatch"))
open(os.path.join(home, "combowatch", MARK), "w").close()
m = load(SRC, home, bundle(False), "marker_only")
ok("C1 a copy already carrying the marker stays in friend mode", m.friend_mode() is True)
eng = rd("nfl_combo_planner.py")
ok("C2 the marker name is the engine's", os.path.basename(m.MARKER) == MARK and 'os.path.join(HERE, "combo_friend_invite")' in eng)
ok("C3 it sits next to engine.py, where the engine looks (HERE) and the installer puts the engine",
   os.path.dirname(m.MARKER) == m.DIR and 'install -m 600 "$tmp/engine.py" "$DIR/engine.py"' in rd("watcher", "install_mac.sh"))

# ---------------------------------------------------------------- D
PAGE = m.PAGE
ok("D1 the page is told friend or not at serve time", "const FR=__FRIEND__;" in PAGE and 'replace("__FRIEND__"' in SRC)
ok("D2 a friend's steps list has no Tailscale or phone step", "const STEPS=FR?['Welcome','Kalshi key','Install']" in PAGE)
ok("D3 the owner's steps are unchanged", ":['Welcome','Tailscale','Kalshi key','Your phone','Install']" in PAGE)
ok("D4 a friend goes from the key straight to install (no pairing code step), and sends no pairing code",
   "on:FR?'install()':'phone()'" in PAGE and '"CW_PAIR": "" if friend_mode()' in SRC)
ok("D5 a friend sees no iPhone, ntfy alert or pairing-code card, and no Tailscale card on the dashboard",
   "!FR&&(r.changed==='yes'||r.topic)" in PAGE and "!FR&&r.topic" in PAGE and "${FR?'':`<div class=\"card\"><div class=\"row\"><div class=\"grow\"><h3>Tailscale" in PAGE
   and "${FR?'':'<button class=\"btn\" onclick=\"showCode()\">" in PAGE)
import shutil, subprocess
if shutil.which("node"):
    for fr in ("true", "false"):
        js = PAGE.replace("__TOKEN__", "t").replace("__FRIEND__", fr)
        js = js[js.index("<script>") + 8:js.index("</script>")]
        jp = os.path.join(tempfile.mkdtemp(), "page.js")
        open(jp, "w").write(js)
        r = subprocess.run(["node", "--check", jp], capture_output=True, text=True)
        ok("D7 the setup page's script parses (friend=%s)" % fr, r.returncode == 0, r.stderr[:300])
ok("D6 the marker is written before the install runs", SRC.index("ensure_friend_marker()\n            env = {") < SRC.index("threading.Thread(target=run_installer"))

# ---------------------------------------------------------------- E
inst = rd("watcher", "install_mac.sh")
ok("E1 an installed friend app is refreshed from the friend download, a normal one from the normal download",
   '[ -f "$app/Contents/Resources/combo_friend_invite" ] && zipname="Combo-Watcher-Friend.zip"' in inst and 'zipname="Combo-Watcher.zip"' in inst and '"$REPO/watcher/$zipname"' in inst)
fw = rd("watcher", "spa", "friend_wizard.js")
ok("E2 the Hub key step offers a key file picker (read in the browser, nothing uploaded) and keeps the paste box",
   'id="fwfile" type="file"' in fw and "function fwPick(" in fw and "f.text()" in fw and 'id="fwpem"' in fw and "fetch(" not in fw[fw.index("function fwPick("):fw.index("function fwGo(")])
ok("E3 the picker refuses a file that is not a private key", "BEGIN" in fw[fw.index("function fwPick("):fw.index("function fwGo(")] and "isn't a private key" in fw)

# ---------------------------------------------------------------- F  mutants
def caught(name, old, new, probe):
    assert SRC.count(old) == 1, (name, SRC.count(old))
    try:
        mm = load(SRC.replace(old, new), tempfile.mkdtemp(), bundle(False), "mut_" + re.sub(r"\W", "", name)[:12])
        good = probe(mm)
    except Exception:
        good = False
    ok("F %s is caught (the normal-install check fails)" % name, not good)

caught("always writing the marker", "    if not bundle_is_friend():\n        return False\n", "", lambda mm: mm.ensure_friend_marker() is False and not os.path.exists(mm.MARKER))
caught("any icon argument counting as friend", 'return bool(ICON) and os.path.exists(os.path.join(os.path.dirname(ICON), "combo_friend_invite"))', "return bool(ICON)",
       lambda mm: mm.bundle_is_friend() is False and mm.friend_mode() is False)
caught("friend mode always on", "return bundle_is_friend() or os.path.exists(MARKER)", "return True", lambda mm: mm.friend_mode() is False)
