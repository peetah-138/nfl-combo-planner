# Pool invite hardening (follow-up to #1294)

- `sp_invite_apply`: both new files (key, config) are written before either goes live; the KEY goes live first and the config second, so a crash between them leaves the new key with the old config (harmless), never a new config with a missing key (which would let git fall back to the user's own ssh agent). A config failure puts the old key back (or removes the new one); if even that fails the message says so instead of "Nothing was changed". The old config is read with O_NOFOLLOW. `.gitignore` covers `*.key.new` and `combo_*.json.new`. Leftover `.new` files are removed on any failure.
- `import_key_file()` skips `combo_sharedpool.key`, so the pool deploy key is never taken for a Kalshi key.
- Invite decoding: the base64 part must be strictly URL-safe characters (stray characters were silently skipped); the version must be the integer 1 (`type(d["v"]) is int`); the maker tool's repo pattern is ASCII-only and ends with `\Z` (no trailing newline).
- Behaviour pinned: a key file open to others (0644) means the nightly analysis returns "no pool", never calls its runner, and its environment carries neither `SSH_AUTH_SOCK` nor `GIT_SSH_COMMAND`.
- Tests: `tests/suite/t_pool_invite.py` section I plus a mutant for each.
