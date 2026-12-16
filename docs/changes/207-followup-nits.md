# Release 207 follow-up nits

**Section:** Selling (refused-offer tolerance text), Fair prices and data (account-read sharing), Shared pool (invite)

Small wording and robustness fixes after release 207. No money logic changed.

- **Refused-offer tolerance text.** The `refused_tol_off` switch (Settings row in `watcher/spa/settings.js` and the engine's switch text) now says
  "accept a slightly lower offer" instead of "small price give", "the app's minimum price" instead of "its bar", "up to about ten times a day per
  league" (the real allowance ceiling is 10), and that the league's own record is blended with the pooled all-leagues record.
- **`gf_take`.** The `deepcopy` of the leader's answer is now inside a `try`; if it ever fails the joiner sends its own read (the function's existing
  "send your own read" answer, fail closed) instead of raising. New `t_guard_merge.py` check B9 and a mutant cover the positions-memory recency guard
  (an older read never overwrites a newer positions memory).
- **Pool invite.** A folder sitting at `combo_sharedpool.key.old` now gets a plain message naming it, still "Nothing was changed". `sp_transport` for an
  ssh pool whose key file was in use (the pinned `known_hosts` file exists) and has since been hand-deleted now fails closed with `{"why": "pool key
  missing"}`, shown as the pool's problem line, instead of silently returning `(True, {})`. A pool that never had a key behaves exactly as before.
  Tests in `t_pool_invite.py`.
- Docs: `docs/POOL_RUNBOOK.md` has no line 107 (31 lines) and `docs/FRIEND_SETUP.md`'s Applications wording is not stale, so no change.
