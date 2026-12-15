# Post-205 follow-ups from release reviews (issue #1326)

**Section:** History size guard, Live page, Shared pool, Selling (docs and cleanup only)

Small measure, hygiene, display and doc items from the release reviews. None changes what is bought or sold.

- **Cross-venue recorder under the history size guard (#1321).** `xv_write` now stops writing at guard level 2 (`not dbg_record_ok()`), and so does the
  Polymarket read (`xv_poly_read` makes no request while paused). `xv_resolve` is left running on purpose: the guard's rule is that a resolver only writes
  small answer rows and is never paused. `_dbg_specs` now prunes `xvenue` by `XVE["keep_days"]` and `XVE["max_rows"]`; the sizing note above DBG names it.
  Tests: `t_db_guard.py` (gated set, specs, pause, prune, mutants), `t_xvenue.py` (paused write and read, isolation count, mutants).
- **Settings page.** `dbgLine()` moved so the shared-pool card's comment sits above `spLine` again.
- **Live card headline.** When the per-game chooser holds because it cannot judge (unknown league, spread or total pick, no fresh score, no chance known,
  smart sell off or its risk scale unknown, cost unknown) the card says "The smart check can't judge this one yet - the backup rules decide when to sell".
  Traced: `chooser_live_pick`, `_grad_decide` and `hvl_review` all need real SELL and HOLD numbers, so in these cases the chooser never sells and only
  the fixed rules (`take_profit_reason`, loss cuts) can. `cantJudge()` in `live.js` is display only; `st_live_why_row.py` checks every engine reason is covered.
- **#1319 doc note and one `harvest_post` call per pass.** One shared spring brake (`spring_brake_extra`, read in `harvest_cond`) judges both the profit-line
  sale and the harvest sale (note on `harvest_spring`). `single_sell_reason` now asks `harvest_post` once and the bars-spring check reuses the answer
  (same inputs, memory only, so the same answer). `t_bars_spring.py` mutants follow the new call site.
- **Nits.** `tools/pool_invite.py --repo` is required (tests and runbook updated); invite file input is cleared after a save, settings refresh after a
  successful save, and a file-read error is shown; `sp_tick` reports "nothing to share" through `sp_note_problem`; runbook says "Choose File"; friend setup
  says "Open" then "Open Combo Hub"; the setup wizard only mentions the iPhone when not a friend copy; the friend wizard words the key message differently
  when the Key ID is already filled in.

Deferred: the ramp-evidence change (use the SELL/harvest evidence record instead of the loss-cut record `lv_evidence`) needs an Opus review; design is in the PR.
