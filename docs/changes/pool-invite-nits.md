# Pool invite hardening (follow-up to #1294)

- `sp_invite_apply`: both new files (key, config) are written before either goes live; the config goes live first and is put back exactly if the key cannot follow, so "Nothing was changed" is true. Leftover `.new` files are removed on any failure.
- `import_key_file()` skips `combo_sharedpool.key`, so the pool deploy key is never taken for a Kalshi key.
- Invite decoding: the base64 part must be strictly URL-safe characters (stray characters were silently skipped); the version must be the integer 1 (`type(d["v"]) is int`); the maker tool's repo pattern is ASCII-only and ends with `\Z` (no trailing newline).
- Behaviour pinned: a key file open to others (0644) means the nightly analysis returns "no pool", never calls its runner, and its environment carries neither `SSH_AUTH_SOCK` nor `GIT_SSH_COMMAND`.
- Tests: `tests/suite/t_pool_invite.py` section I plus a mutant for each.
