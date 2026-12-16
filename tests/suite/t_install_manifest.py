# CHECK: group=engine
# The installer's SHA-256 manifest. install_mac.sh downloads the engine and the watcher; it now also downloads watcher/install_manifest.json
# (made by tools/build_friend_zip.py at release time) from the SAME commit and refuses to install anything that does not match it, with a plain message.
#  A  the maker tool: right hashes, stable text, --check passes when current and fails when stale or missing
#  B  the shipped manifest is well formed and names exactly the two downloaded files
#  C  the verifier inside install_mac.sh: good, tampered, missing entry, bad hex, empty, not JSON, missing manifest, missing file
#  D  the real download step against a fake GitHub (curl shim): good installs, tampered/cut/missing manifest stop with exit 4 and a plain message, nothing installed
#  E  mutants (each must be caught) and the order of the steps
import os, sys, re, json, hashlib, subprocess, tempfile

here = os.path.dirname(os.path.abspath(__file__))
repo = os.environ.get("REPO") or os.path.abspath(os.path.join(here, "..", ".."))
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else ": " + "; ".join(map(str, why))))
rd = lambda *p: open(os.path.join(repo, *p), encoding="utf-8").read()
sha = lambda b: hashlib.sha256(b).hexdigest()
INST = rd("watcher", "install_mac.sh")
TOOL = rd("tools", "build_friend_zip.py")
PYV = sys.executable


def tree():
    """A throwaway copy of the layout the tool expects (tools/, the engine, the watcher, watcher/Combo-Watcher.zip)."""
    t = tempfile.mkdtemp()
    os.makedirs(os.path.join(t, "tools")); os.makedirs(os.path.join(t, "watcher"))
    open(os.path.join(t, "tools", "build_friend_zip.py"), "w").write(TOOL)
    open(os.path.join(t, "nfl_combo_planner.py"), "wb").write(b"engine v1\n")
    open(os.path.join(t, "watcher", "combo_watcher.py"), "wb").write(b"watcher v1\n")
    return t


def run_tool(t, *args):
    return subprocess.run([PYV, "-I", os.path.join(t, "tools", "build_friend_zip.py")] + list(args), capture_output=True, text=True, cwd=t)


# ---------------------------------------------------------------- A
t = tree()
r = run_tool(t, "--check")
ok("A1 --check fails when there is no manifest", r.returncode == 1 and "out of date" in r.stdout, r.stdout, r.stderr)
import zipfile
with zipfile.ZipFile(os.path.join(t, "watcher", "Combo-Watcher.zip"), "w") as z:
    z.writestr("Combo Watcher.app/x", b"x")
r = run_tool(t)
mp = os.path.join(t, "watcher", "install_manifest.json")
m = json.load(open(mp))
ok("A2 the tool writes the SHA-256 of the engine and the watcher", r.returncode == 0 and m == {"files": {"nfl_combo_planner.py": sha(b"engine v1\n"), "watcher/combo_watcher.py": sha(b"watcher v1\n")}}, r.stderr, m)
ok("A3 --check passes when current", run_tool(t, "--check").returncode == 0)
before = open(mp).read()
run_tool(t)
ok("A4 the text is stable (rebuilding changes nothing) and ends with one newline", open(mp).read() == before and before.endswith("}\n"))
open(os.path.join(t, "nfl_combo_planner.py"), "wb").write(b"engine v2\n")
r = run_tool(t, "--check")
ok("A5 --check fails once a downloaded file changed, and changes nothing", r.returncode == 1 and open(mp).read() == before)

# ---------------------------------------------------------------- B
shipped = json.load(open(os.path.join(repo, "watcher", "install_manifest.json")))
ok("B1 the shipped manifest names exactly the two downloaded files, each a 64-hex SHA-256",
   set(shipped) == {"files"} and set(shipped["files"]) == {"nfl_combo_planner.py", "watcher/combo_watcher.py"}
   and all(re.fullmatch(r"[0-9a-f]{64}", v) for v in shipped["files"].values()), shipped)
ok("B2 the installer downloads exactly those two files (the manifest covers every download)",
   'curl -fsSL "$AT/nfl_combo_planner.py"' in INST and 'curl -fsSL "$AT/watcher/combo_watcher.py"' in INST and 'curl -fsSL "$AT/watcher/install_manifest.json"' in INST)

# ---------------------------------------------------------------- C
def verifier(src=INST):
    a, b = src.index("# MANIFEST-VERIFY-BEGIN"), src.index("# MANIFEST-VERIFY-END")
    body = src[a:b]
    i = body.index("<<'PYV'")
    return body[body.index("\n", i) + 1:body.index("\nPYV")] + "\n"


def verify(manifest_text, eng=b"E", wat=b"W", src=INST, drop=None):
    d = tempfile.mkdtemp()
    mp, ep, wp = (os.path.join(d, n) for n in ("m.json", "e.py", "w.py"))
    if manifest_text is not None:
        open(mp, "w").write(manifest_text)
    if eng is not None:
        open(ep, "wb").write(eng)
    open(wp, "wb").write(wat)
    prog = os.path.join(d, "v.py")
    open(prog, "w").write(verifier(src))
    return subprocess.run([PYV, "-I", prog, mp, "nfl_combo_planner.py=" + ep, "watcher/combo_watcher.py=" + wp], capture_output=True, text=True).returncode


good = json.dumps({"files": {"nfl_combo_planner.py": sha(b"E"), "watcher/combo_watcher.py": sha(b"W")}})
ok("C1 matching files pass", verify(good) == 0)
ok("C2 a changed engine fails", verify(good, eng=b"E!") == 1)
ok("C3 a changed watcher fails", verify(good, wat=b"W!") == 1)
ok("C4 a manifest with no entry for a file fails", verify(json.dumps({"files": {"nfl_combo_planner.py": sha(b"E")}})) == 1)
ok("C5 an entry that is not 64 lowercase hex fails", verify(good.replace(sha(b"E"), sha(b"E").upper())) == 1 and verify(good.replace(sha(b"E"), "abc")) == 1)
ok("C6 an empty files list, junk, wrong shape and an empty file all fail", all(verify(x) == 1 for x in ('{"files": {}}', "not json", "[]", '{"files": []}', "", '{"files": 3}')))
ok("C7 no manifest file at all fails", verify(None) == 1)
ok("C8 a missing downloaded file fails", verify(good, eng=None) == 1)

# ---------------------------------------------------------------- D
def fragment(src=INST):
    a = src.index("tmp=$(mktemp -d)")
    b = src.index('"$PY" -m py_compile "$tmp/engine.py" "$tmp/combo_watcher.py"')
    return src[a:b]


def shim_world(eng=b"ENGINE", wat=b"WATCHER", manifest="good", extra_fragment=None, src=INST):
    w = tempfile.mkdtemp()
    sha40 = "a" * 40
    srv = os.path.join(w, "srv"); os.makedirs(os.path.join(srv, "watcher"))
    open(os.path.join(srv, "nfl_combo_planner.py"), "wb").write(eng)
    open(os.path.join(srv, "watcher", "combo_watcher.py"), "wb").write(wat)
    gm = json.dumps({"files": {"nfl_combo_planner.py": sha(b"ENGINE"), "watcher/combo_watcher.py": sha(b"WATCHER")}})
    if manifest == "good":
        open(os.path.join(srv, "watcher", "install_manifest.json"), "w").write(gm)
    elif manifest == "cut":
        open(os.path.join(srv, "watcher", "install_manifest.json"), "w").write(gm[:20])
    bindir = os.path.join(w, "bin"); os.makedirs(bindir)
    shim = os.path.join(bindir, "curl")
    open(shim, "w").write('#!/bin/bash\nurl=""; out=""\nwhile [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift;; http*) url="$1";; esac; shift; done\n'
                          'case "$url" in *api.github.com*) printf "%s" "' + sha40 + '"; exit 0;; esac\n'
                          'p="${url#*/' + sha40 + '/}"; f="' + srv + '/$p"; [ -f "$f" ] || exit 22\ncp "$f" "$out"\n')
    os.chmod(shim, 0o755)
    script = os.path.join(w, "run.sh")
    open(script, "w").write("set -euo pipefail\nREPO=https://raw.githubusercontent.com/peetah-138/nfl-combo-planner/main\nPY='" + PYV + "'\nDIR='" + os.path.join(w, "home") + "'\n"
                            "GUI=0; AUTO=0\n" + src[src.index("say() {"):src.index("\n}\n", src.index("say() {")) + 3] + "\nmkdir -p \"$DIR\"\n" + fragment(src) + 'echo INSTALLED > "$DIR/engine.py"\necho "TMPLEFT:$(ls -d "$tmp" 2>/dev/null || true)"\n')
    r = subprocess.run(["bash", script], capture_output=True, text=True, env=dict(os.environ, PATH=bindir + ":" + os.environ["PATH"]))
    return r, os.path.exists(os.path.join(w, "home", "engine.py"))


r, installed = shim_world()
ok("D1 matching files pass the check and the install goes on", r.returncode == 0 and installed, r.stdout[-200:], r.stderr[-200:])
r, installed = shim_world(eng=b"TAMPERED")
ok("D2 a tampered engine stops the install (exit 4), with a plain message, nothing installed, temp folder removed",
   r.returncode == 4 and not installed and "did not pass the safety check" in r.stdout and "nothing was installed" in r.stdout and "TMPLEFT:" not in r.stdout, r.returncode, r.stdout[-300:])
r, installed = shim_world(wat=b"CUT")
ok("D3 a tampered watcher stops the install", r.returncode == 4 and not installed)
r, installed = shim_world(manifest="none")
ok("D4 a manifest that cannot be downloaded stops the install (no silent skip)", r.returncode == 4 and not installed and "safety check" in r.stdout)
r, installed = shim_world(manifest="cut")
ok("D5 a cut-short manifest stops the install", r.returncode == 4 and not installed)

# ---------------------------------------------------------------- E
def mutant(old, new):
    n = INST.count(old)
    return INST.replace(old, new) if n == 1 else None

m1 = mutant("!= want:", "== want:")
ok("E1 mutant 'hash comparison inverted' is caught", m1 is not None and verify(good, src=m1) != 0)
m2 = mutant("  exit 4\n", "  true\n")
r, installed = shim_world(eng=b"TAMPERED", src=m2) if m2 else (None, False)
ok("E2 mutant 'a failed check does not stop the script' is caught", m2 is not None and installed)
m3 = mutant("except Exception:\n    sys.exit(1)", "except Exception:\n    sys.exit(0)")
r, installed = shim_world(eng=b"TAMPERED", src=m3) if m3 else (None, False)
ok("E3 mutant 'any error counts as a pass' is caught", m3 is not None and installed and verify("not json", src=m3) == 0)
# the release rule: on a release PR (base = main) the shipped manifest must be current. Feature PRs into develop skip this on purpose.
if os.environ.get("GITHUB_BASE_REF") == "main":
    r = subprocess.run([PYV, "-I", os.path.join(repo, "tools", "build_friend_zip.py"), "--check"], capture_output=True, text=True, cwd=repo)
    ok("F release PR (base main): the installer manifest is current (run python3 tools/build_friend_zip.py)", r.returncode == 0, r.stdout[-200:], r.stderr[-200:])
ok("E4 the check runs before the compile and before anything is installed", INST.index("MANIFEST-VERIFY-END") < INST.index('"$PY" -m py_compile "$tmp/engine.py"') < INST.index('install -m 600 "$tmp/engine.py"'))
CI = rd(".github", "workflows", "ci.yml")
ok("F CI runs the manifest --check on PRs into main only", "build_friend_zip.py --check" in CI and "github.base_ref == 'main'" in CI and "github.event_name == 'pull_request'" in CI)
ok("F the installer's failure message goes through say (a dialog in the app), not echo", 'say "ERROR: The downloaded files did not pass the safety check' in INST)
