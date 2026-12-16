# Release 206 wording cleanup (no behaviour change)

**Section:** Selling, Settings page, Shared pool (docs, tests and one missing settings switch)

Nothing here changes what is bought or sold.

- `tools/pool_invite.py` usage line shows `--repo OWNER/NAME` as required (it already was in code).
- `t_harvest_evidence.py`: the mutant count in `CLAUDE.md` is 6, not 12; E15 now asserts the real answer (a crashing evidence read never raises and never sells);
  A2 now checks the watcher `SYNCED` tuple and the watcher `SET_KEYS` tuple separately instead of counting the key twice anywhere in the file.
- `CLAUDE.md`: the folded #1326 text no longer says the ramp-evidence change is deferred; it shipped in 206 (#1328). The `sell_evidence` docstring and docs say the
  league's SELL record is its own table, or the pooled table when pooled evidence is on.
- Settings page: the `harvest_evidence_off` help text ends "go back to judging from the loss-cutting record".
- Settings page and engine settings switches: `refused_tol_off` had the key in its code places but no toggle; it now has a `tgl` row in `settings.js` and a `switch` in the
  engine page (no change to the key, its default False, or `rtl_on()`).

ROADMAP: none
