# Pool setup panel (Settings)

**Section:** Shared pool / Settings (`docs/POOL_RUNBOOK.md`, "Pete, from the phone").

**What shipped.** A **Pool setup** panel in Settings so the shared-pool setup can be done from a phone while Pete is away from the Air. It runs a short FIXED list of actions, never a generic runner (no shell, our own interpreter with `-I`, minimal environment, tools found by the app itself in fixed checkout folders, only an id or a name taken from a request and both strictly pattern-checked with `fullmatch`):
- **Status** (read-only, yes/no and counts): GitHub signed in (exit code only), tools found and trusted (same checks as the nightly job), key present with mode 600, public key recorded, pool is a GitHub repo, host switch, number of pending installs.
- **Make the signing key** through `pool_analyze.py --init-key` (O_EXCL, 0600, never overwrites). Records only the PUBLIC key plus the tool and key paths in `combo_sharedpool.json`, keeping other fields. A key made earlier is read with the new read-only `--pubkey KEYFILE`.
- **Approve an install id** (`--approve`): two taps, server-enforced (single-use, id-bound nonce that expires in 2 minutes).
- **Make an invite** (`pool_invite.py`): needs GitHub signed in, refuses an existing file, returns only `~/combo-pool-invite-<name>.txt`, never the contents.

**Who may call it.** The Air's own Settings (`local_proven`) always. A phone only while the opt-in `phone` in `combo_poolpanel.json` is True: off by default, only the Air can turn it ON (a phone can turn it off), not a Settings key. Kill switch `pool_panel_off` (default False) in all six places refuses everyone. NOTE: `pool_panel_off` is a synced Settings key, so a phone with settings access can flip it; it is a brake, not the remote lock. The remote lock is the opt-in file `combo_poolpanel.json`, which no Settings call can write and only a proven-local request can turn on. Backup (Pi) role refuses. At most 5 actions an hour (kept in the state file). The log line is `pool action ran: <name> (phone|Mac)`: no values. Nothing returns or logs the analyst private key, a deploy key or invite text. `/api/logs` is untouched.

**Hardening.** The approve confirmation is read-and-cleared under a lock, tied to who asked (Mac or phone), and asks are limited to 10 an hour. A timed-out tool gets SIGTERM, a short grace period, then SIGKILL; an invite timeout tells the user to delete the `combo-pool-<name>` deploy key on GitHub. The panel's own files are created 0600 from the start.

**Needs a person at the Air** (the panel says so in plain words): putting the checkout in the home folder, `gh auth login`, the nightly host switch, and moving the invite file to the friend.

**Approve** takes the id typed from the friend's screen (the nightly state still keeps only a count of pending installs, never a pseudonym).

**Tests.** `tests/suite/t_pool_panel.py` (registration, opt-in gating, strict patterns, no overwrite, no secret anywhere, two-tap approve, rate limit, mutants).

**Needs an Opus security review before merge** (runs subprocesses on the production Mac from a phone path).
