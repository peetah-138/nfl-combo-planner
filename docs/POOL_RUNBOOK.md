# Shared pool runbook (plain English)

Goal: Pete's Air and one friend share anonymous "what worked" numbers through a private GitHub repo, with the friend needing no Terminal and no GitHub account. Keys, balances and identity never go in the pool.

## Blockers (only Pete can do these)
- Pete's GitHub login (`gh auth status` on the Air) for step 3. Nobody else can create the deploy key.
- Pete's choice of where the Air keeps its checkout (step 1).
- The friend's pseudonym (his copy shows it) for step 6. His GitHub username is NOT needed.
- Pete's own copy joins the pool as in `docs/SHARED_POOL.md` step 3 (its own `combo_sharedpool.json`), or with an invite made the same way (`--name air`).

## Pete, on the Air (once)
1. Keep a git checkout of this repo (the updater does not ship `tools/`). Note its path, for example `~/nfl-combo-planner`.
2. Make the signing key: `python3 tools/pool_analyze.py --init-key ~/combo_analyst.key` (must end up mode 600; it prints the PUBLIC key, 64 hex characters; the private file never leaves the Air). Copy the public key.
3. Make the invite: `python3 tools/pool_invite.py --name friend --analyst-pubkey <the 64 hex> --repo peetah-138/combo-shared-pool`. It writes `~/combo-pool-invite-friend.txt` (deliberately not on the Desktop, so iCloud does not copy the key) and prints the path, never the key. (The private repo `peetah-138/combo-shared-pool` already exists; do not add anyone as a collaborator.)
4. In `~/combowatch/combo_sharedpool.json` on the Air set `"analysis_tool": "<checkout>/tools/pool_analyze.py"` and `"analysis_key": "~/combo_analyst.key"` (use the full path), plus `remote` and `analyst_pubkey` as in `docs/SHARED_POOL.md` step 3.
5. In Settings, shared pool section, turn on `pool_analysis_host` (this computer only). It runs once a day after 09:00 UTC.
6. Send him the invite file by AirDrop or iMessage, then delete your copy and the message.
7. Approve the friend once his first data shows up: the friend's copy shows his pseudonym; on the Air run `python3 tools/pool_analyze.py --pool <pool checkout> --dry-run` to list new ids as `pending_approval <id>` (the status tool only shows a count), check the id matches his, then `python3 tools/pool_analyze.py --approve <id>`. Until then his data is ignored.

## The friend (no Terminal)
1. Install the Combo Watcher app as usual and finish the setup wizard.
2. Open Settings, shared pool section, paste the invite line (or press **Choose File** under the box and pick the invite file) and save.
3. If the Mac shows an "install developer tools" window, click Install and wait for it to finish (one time; needed for git). Sync starts by itself afterwards.
4. Delete the invite file and message. Sharing can be switched off in one tap in the same section; nothing is sent while it is off.

## Cancelling or rotating
Delete the deploy key (named `combo-pool-<name>`) on GitHub: repo Settings, Deploy keys. His copy then stops syncing and shows a plain-words problem line. Make a new invite to rejoin.

## What to check
- Settings shows a problem line if the key file is unusable. Never edit or share the key file (`combo_sharedpool.key`).
- `python3 tools/pool_status.py` on the Air shows the last run and installs seen.
