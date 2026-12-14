# Post-#1220 review follow-ups (issue #1258)

Tightening and wording only. No money gate is loosened.

- `pr_body.txt` (stray root file from the wizard PR) removed.
- `friend_share_set` (watcher `friend_act`): needs the Mac itself (same server-side local proof as the other wizard taps) AND a finished
  friend setup (`done`). The engine's `fw_share_set` also changes nothing and returns off before `done`. `fw_share_on` already required
  `friend and done and share`; t_friend_wizard now pins that (friend=true, share=true, done=false keeps the pool shut) with mutants.
- `fw_key_save` check: a test runs the REAL `_signed(..., key_file=side, key_id=kid)` and verifies the signature is the new key's and the
  header ID is the new ID (mutants: `_signed` ignoring `key_file` or `key_id`).
- Key swap: after the new ID is read back OK the old key's `.bak` is overwritten with zeros and unlinked (`_fw_shred`). Rollback only
  restores a `.bak` that equals the old bytes and parses as a key; otherwise the old key is restored from memory and the `.bak` is shredded.
- `pa_run` (nightly pool analysis): an exception after the tool ran now goes through `_pa_note`, so the try counter and retry spacing apply
  and `pa_due` cannot re-run every tick all day. Test with a mutant in t_pool_nightly.
- `c15_shadow_loop` docstring: real cadence (gold about 8-12 s, others about 10-20 s, incl. jitter). No behavior change.

Kill switches untouched: `friend_auto_off`, `shared_pool_off`, `pool_analysis_off`, `scalp15_record_off`, `commodity15_shadow`.
