# Slate manage shadow follow-ups (still record only)

**Section:** Weekly slate / The chooser

Review notes on slate PR 4a (`slate_manage_shadow`). Nothing here buys, sells, hedges or changes any number; no money code reads the table.

- Gate baseline: a slate row is now scored with the chooser row's own `gain_c`, so the baseline is what the rules really got (including a later rules sale, `nxt` in `chooser_resolve`), a real chooser sale against holding, and a double down against not buying. The chooser row's `rules_did`, `acted` and `rules_c` are copied onto the slate row (new columns, added to an older table by `_add_column`) and handed to `chooser_gate_rows` as they are: nothing is forced to HOLD or unacted. The saved-rows gate query keeps `kind='combo'` like `chooser_live_refresh`. Rows scored before this change have no `rules_did` and never count.
- Re-join: `slate_manage_resolve` only joins rows newer than the chooser's follow-up window (`follow_days` + 3 days) and the chooser row no longer has to be `rules_did = 'HOLD'`. A row still unscored past that window (its chooser row was pruned or never made) is stamped `scored = 0`: never joined again, never counted.
- Report: the skip set now also takes the panel's full-slate items and the engine's `fs_frozen`, as the engine's `_chooser_gate_skip` does (offline there are no held tickets, so frozen adds nothing the claims did not already name).
- Recorder: the settings read (`slate_manage` switch) now happens only after a row is known to be a held slate piece, so most chooser rows cost no settings read.
- Tests: `t_slate_manage_shadow.py` gains D9-D14, E14b/c and mutants H6 (reworded), H11 (give-up stamp) and H12 (combo filter); earlier mutants kept.
