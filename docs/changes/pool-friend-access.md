# Friend access to the shared pool without a Terminal (#1294)

- New: an invite (`COMBOPOOL1.` line) made by `tools/pool_invite.py` on Pete's Air: a fresh repo-only GitHub deploy key plus the pool address and analyst public key. The friend pastes it in Settings (new box and file picker); no Terminal, no GitHub account, no collaborator.
- The key is stored owner-only and used only via a pinned ssh command (GitHub's published host key, that key only, no agent, no ssh config, no prompts). Every failure (bad key file, no developer tools on a Mac) sends nothing and shows a plain-words reason.
- Kill switch `shared_pool_off` and the friend-profile block (`fw_pool_blocked`) still decide first; the invite action is local-only and logs only ok or refused. https and folder pools behave as before.
- Honest limit: GitHub cannot scope a key to a folder; the pool's existing protections are unchanged.
- Docs: `docs/POOL_RUNBOOK.md` (new), `docs/SHARED_POOL.md`, `docs/FRIEND_SETUP.md`. Tests: `tests/suite/t_pool_invite.py` (with mutants).
