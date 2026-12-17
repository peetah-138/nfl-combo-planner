# Log noise and review nits (cell skip line, 208 shadow read, known_hosts read path, pool-settings lock, combo shadow cache)

**Section:** Full auto console, shared pool (Settings card, Pool setup), measure-only shadows. No buy, sell, sizing or limit change.

- **`cell skip` console line.** `full auto cell skip: left out N bets from a losing cell` printed on every Full auto pass (about every 2 minutes) with the
  same count. `cell_log_due(n, now)` now prints it when the count changes, else at most once per `CELL_LOG["every"]` (30 minutes); a pass that leaves nothing
  out resets it so the next skip prints at once. Log text only: `cell_skip_filter` and what is left out are untouched.
- **208 extreme-price shadow read.** `recorder_extreme_rows` streams the cursor and keeps only the first row per (market, side, band) (the only rows
  `sp_xh_cells_from_rows` counts), through one shared pure `sp_xh_entries(bid, ask)`. Same cells, far fewer rows held. The 300000-row limit still bounds the
  rows scanned and still drops the cut-off market whole.
- **`sp_view` no longer writes `known_hosts`.** `sp_transport(conf, write=False)` gives the same verdict but never creates or rewrites the pinned file; the
  Settings card uses it. The sync and analysis paths still pin it.
- **`_pp_write_conf` takes the shared-pool save lock.** The thread-plus-file lock moved out of `sp_invite_apply` into `_sp_save_take` / `_sp_save_drop`
  (the invite save behaves exactly as before: a second save is refused as busy). The pool-settings writer waits up to 5 s for it, so it can no longer
  interleave with an invite save on `combo_sharedpool.json`; if it cannot get it, "Couldn't save the pool settings" and nothing changes.
- **Combo shadow cache.** `live_posterior(..., store=False)` still reads the shared `LVP_CACHE` but never writes or clears it; `cps_legs` uses it.

Review note: touches known_hosts and save-lock code (security-adjacent), so an Opus review of those two hunks is worth it.

Tests: `tests/suite/t_log_noise_nits.py` (new), `t_xhold_shadow.py` (limit case now keeps one row per market), `t_pool_invite.py` (lock mutants aim at the new helper),
`t_combo_post_shadow.py` (stand-ins accept the new keyword).
