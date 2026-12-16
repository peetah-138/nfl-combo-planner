#!/usr/bin/env python3
"""Builds watcher/Combo-Watcher-Friend.zip from watcher/Combo-Watcher.zip: the same app, byte for byte, plus one empty file,
Contents/Resources/combo_friend_invite. That file is what tells the setup window it is a copy for a friend (it then writes the
combo_friend_invite marker into ~/combowatch, which opens the friend's first-run wizard). The normal zip never has it.

It also writes watcher/install_manifest.json: the SHA-256 of the two files install_mac.sh downloads (the engine and the watcher), read from this
checkout. The installer fetches the manifest at the same commit as those files and refuses to install anything that does not match it (fails closed).
So run this in EVERY release PR (the engine and the watcher change every release), after the version bump.

Run it whenever Combo-Watcher.zip is rebuilt (the release PR); tests/suite/t_friend_install.py fails if the two drift.
    python3 tools/build_friend_zip.py            # writes the manifest and the friend zip
    python3 tools/build_friend_zip.py --check    # exits 1 if the manifest is out of date (release gate; changes nothing)
"""
import hashlib
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "watcher", "Combo-Watcher.zip")
DST = os.path.join(ROOT, "watcher", "Combo-Watcher-Friend.zip")
MARKER = "Combo Watcher.app/Contents/Resources/combo_friend_invite"
MANIFEST = os.path.join(ROOT, "watcher", "install_manifest.json")
MANIFEST_FILES = ("nfl_combo_planner.py", "watcher/combo_watcher.py")      # what install_mac.sh downloads; paths are repo-relative, with /


def manifest_text(root=ROOT):
    """The manifest as the exact text to write: {"files": {path: sha256 hex}} (sorted keys, one trailing newline)."""
    files = {}
    for rel in MANIFEST_FILES:
        with open(os.path.join(root, *rel.split("/")), "rb") as f:
            files[rel] = hashlib.sha256(f.read()).hexdigest()
    return json.dumps({"files": files}, sort_keys=True, indent=1) + "\n"


def write_manifest(root=ROOT, dst=MANIFEST):
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(manifest_text(root))
    return dst


def build(src=SRC, dst=DST):
    with zipfile.ZipFile(src) as zin:
        if MARKER in zin.namelist():
            raise SystemExit("the normal zip must not carry the friend marker")
        tmp = dst + ".tmp"
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                zout.writestr(info, zin.read(info), compress_type=info.compress_type)
            m = zipfile.ZipInfo(MARKER, date_time=(2026, 11, 17, 14, 59, 0))
            m.external_attr = (0o100644 << 16)
            m.create_system = 3
            zout.writestr(m, b"", compress_type=zipfile.ZIP_STORED)
    os.replace(tmp, dst)
    return dst


if __name__ == "__main__":
    if "--check" in sys.argv[1:]:
        try:
            with open(MANIFEST, encoding="utf-8") as f:
                cur = f.read()
        except OSError:
            cur = ""
        if cur != manifest_text():
            print("watcher/install_manifest.json is out of date: run python3 tools/build_friend_zip.py")
            sys.exit(1)
        print("install manifest is current")
        sys.exit(0)
    print("wrote", write_manifest())
    print("wrote", build())
    sys.exit(0)
