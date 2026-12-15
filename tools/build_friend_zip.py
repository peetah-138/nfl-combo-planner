#!/usr/bin/env python3
"""Builds watcher/Combo-Watcher-Friend.zip from watcher/Combo-Watcher.zip: the same app, byte for byte, plus one empty file,
Contents/Resources/combo_friend_invite. That file is what tells the setup window it is a copy for a friend (it then writes the
combo_friend_invite marker into ~/combowatch, which opens the friend's first-run wizard). The normal zip never has it.

Run it whenever Combo-Watcher.zip is rebuilt (the release PR); tests/suite/t_friend_install.py fails if the two drift.
    python3 tools/build_friend_zip.py
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "watcher", "Combo-Watcher.zip")
DST = os.path.join(ROOT, "watcher", "Combo-Watcher-Friend.zip")
MARKER = "Combo Watcher.app/Contents/Resources/combo_friend_invite"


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
    print("wrote", build())
    sys.exit(0)
