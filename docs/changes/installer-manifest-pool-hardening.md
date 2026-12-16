# Installer SHA-256 manifest and shared-pool invite hardening (release 207 follow-ups)

**Section:** Installers (friend download), Shared pool (invite)

No trading, sizing or money logic changed. This touches the pool key and pool handling: it needs an Opus security review before it merges.

- **Installer manifest (fails closed).** `tools/build_friend_zip.py` now also writes `watcher/install_manifest.json`: the SHA-256 of the two files
  `install_mac.sh` downloads, `nfl_combo_planner.py` and `watcher/combo_watcher.py`, read from the checkout. The installer downloads the manifest from the
  SAME commit as those files (`$AT`), checks both downloads against it (a small inline Python, no add-on package), and only then compiles and installs. A
  missing, cut-short, unreadable or non-matching manifest, an entry that is not 64 lowercase hex, or a mismatched file stops the install before anything is
  replaced: exit 4, the temp folder removed, and the plain message "The downloaded files did not pass the safety check, so nothing was installed ... Wait a
  few minutes and run setup again. If it keeps happening, tell Pete." The web app's own files (the spa folder) are still checked by the watcher against
  GitHub's blob hashes, unchanged. This protects against a cut-short or mixed-up download (a stale raw-file cache, a half-published release); it is not a
  defence against someone who controls the repo, because the manifest lives in it.
  **Release rule (release owner):** run `python3 tools/build_friend_zip.py` in EVERY release PR, after the version bump (the engine and the watcher change
  every release, so the manifest goes stale otherwise and every new install fails closed). `python3 tools/build_friend_zip.py --check` exits 1 when the
  manifest is stale: run it as the last step before opening the release PR. Feature PRs do not touch the manifest (it only has to be right on `main`).
  **Enforced:** CI runs `--check` as a step in the static job on pull requests whose base is `main` (and `t_install_manifest` runs it when `GITHUB_BASE_REF` is
  `main`); PRs into `develop` skip it. The rule is also step 2 of the Releasing list in CLAUDE.md.
  The bundled `install_mac.sh` changed, so `watcher/Combo-Watcher.zip` was rebuilt and `watcher/Combo-Watcher-Friend.zip` regenerated with
  `tools/build_friend_zip.py` in this PR.
- **File lock around the invite save.** `sp_invite_apply` already had a thread lock. It now also takes an exclusive, non-blocking `flock` on
  `combo_sharedpool.lock` (opened 0600, `O_NOFOLLOW`, regular files only) so two processes cannot overlap either (for example the old and the new web app
  during a restart). A busy lock refuses the second save with the existing plain "another invite save is in progress" message; a lock file that cannot be
  opened safely (a link, a folder) refuses the save with "Nothing was changed". Where `fcntl` does not exist the thread lock alone stays. The only caller
  is the web app's `friend_pool_invite` action (local-only, never from a phone); the watcher loop, `sp_sync` and the nightly analysis never call it, so the
  lock is belt and braces rather than a fix for a reachable race.
- **A different pool's invite leaves no stale copy.** `sp_sync` used to repoint `origin` only when the invite's ssh key was in use, and kept the old
  pool's clone either way: pulling unrelated history then failed for good, and a push could carry the old pool's commits into the new pool. Now it reads
  the STORED `origin` address (`git config --get remote.origin.url`; not `git remote get-url`, which applies the user's own `url.*.insteadOf` rewrites and would never match, so every sync would re-clone) and, when it differs from the configured address, sets the old copy aside, clones the new pool fresh, removes the old copy and clears the
  `delivered` list so this install's own files go to the new pool again. If the new pool cannot be cloned the old copy is put back and the next sync tries
  again. An address git cannot read keeps the old set-url behaviour. The same pool with a new key keeps its copy. `t_shared_pool` now simulates "the pool
  went away" by moving the pool aside, not by editing `origin` (a hand-edited `origin` is now repaired by a fresh clone).
- **`sp_view` "invite" flag.** It is worked out from the key file as it is now, never from the saved `problem` text (which lingered after a good save and kept
  the box up until the next sync), and only for an ssh pool (a loose key file means nothing to an https or folder pool). The box is still offered when no
  pool is set up (even with sharing off, so the invite can be pasted first) and for an ssh pool whose key is unusable or was hand-deleted. The failure
  fallback now carries `"invite": False`.
- Tests: new `t_install_manifest.py` (maker tool, shipped manifest shape, the verifier inside `install_mac.sh`, the real download step against a fake GitHub
  through a curl shim, mutants); `t_pool_invite.py` section J (file lock held by another process, link at the lock path, twelve overlapping saves, the one
  caller, stale remote cases, the view flag, mutants) and the lock mutants in H rewritten for the two-layer lock.
