# Friend install path: the first-run wizard now opens on a friend's Mac (issue #1293)

**Section:** Friend first-run wizard / installer (Combo Watcher)

Problem: `fw_invited()` needs `~/combowatch/combo_friend_invite` (or `CW_FRIEND_SETUP=1`, which never reaches the launchd watcher),
and nothing created the file, so a friend never saw the wizard. Fix, without making the owner's own copy a friend copy:

- New download `watcher/Combo-Watcher-Friend.zip`: the normal `Combo-Watcher.zip` byte for byte plus one empty file,
  `Combo Watcher.app/Contents/Resources/combo_friend_invite`. Built by `tools/build_friend_zip.py` (rerun it whenever
  `Combo-Watcher.zip` is rebuilt, in the release PR; `t_friend_install.py` fails if they drift). The launcher is identical in both,
  so the in-place app refresh in `install_mac.sh` never sees a difference; it now fetches the friend zip for an app that carries the file.
- `setup_wizard.py`: `bundle_is_friend()` looks for that file next to the `--icon` the launcher passes (Resources folder; a file next to
  the app would be invisible under macOS app translocation). `ensure_friend_marker()` writes `~/combowatch/combo_friend_invite`
  (empty, 0600) at start and again before an install, only for a friend bundle; a normal bundle, or no `--icon`, writes nothing.
  `friend_mode()` = friend bundle or marker already present (so a later app swap keeps it).
- Friend mode in the setup window: no Tailscale step, no "Your phone" step, no iPhone or ntfy cards, no pairing code sent
  (`CW_PAIR` empty; the installer still makes its own private pairing), no Tailscale card or pairing button on the dashboard; plain
  welcome and done copy. The owner's page is unchanged.
- Hub wizard (`friend_wizard.js`) key step: a file picker beside the paste box (the file is read in the browser into the box, checked for
  BEGIN and PRIVATE KEY, never uploaded; `friend_key_save` and the Mac-only rule are untouched).
- `docs/FRIEND_SETUP.md` rewritten to match: friend zip, Gatekeeper steps (System Settings, Privacy & Security, Open Anyway), the
  three installer screens, about 3 minutes in the wizard, the $50 lowest total limit (range 50 to 1000), key picker or paste, no project-page
  link, and "updates are automatic" (default `auto_update` on a Mac, checked about every 10 minutes).

Not changed: sharing pool, update policy, money paths, limits, kill switches (`friend_auto_off`, the sharing switch), fail-closed behaviour.
Note: `setup_wizard.py` and `install_mac.sh` are fetched from `main` by the app at run time, so the friend flow works for downloads only
once this reaches `main`; the bundled copies inside the zips refresh at the next release rebuild.

Tests: `t_friend_install.py` (normal bundle never writes the marker, friend bundle does, zips differ by exactly the marker, page and installer
checks, picker, mutants for always-write, any-icon-is-friend, friend-always-on).
