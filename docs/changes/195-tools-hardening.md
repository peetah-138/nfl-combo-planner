# Tools hardening from the Release 170 reviews (issue #195)

**Section:** Measure-only tools, the autopilot status view

Four small, non-blocking findings from the Release 170 security and code reviews. Nothing here changes a money decision, a stake,
a buy, a sell or any setting autopilot moves; it is tools and words only.

**What changed.**
- **Redirects stay on the allowlist.** `tools/flscan_report.py`, `wxtail_report.py`, `macro_report.py` and `polygap_report.py` checked
  only the first URL against their public allowlist, and urllib follows redirects to any host on its own. Each now installs an
  `AllowlistRedirect` handler (the default opener is `SAFE_OPENER`) that re-runs `Client.allowed()` on every hop. A redirect off the
  list is refused as a plain HTTP 3xx give-up after one request (no retries); an on-list redirect is followed as before.
- **Polygap price-history cache names.** The file was named from the first 40 characters of the Polymarket token, so two tokens that
  share a prefix shared a file. It is now `h<first 32 hex of sha256(whole token)>.json` (`token_cache_name`), always inside
  `[A-Za-z0-9._-]`. Old prefix-named files are never matched: the history is fetched again and cached under the new name, and the old
  file is left alone (safe to delete by hand).
- **Kelly typical stake (checked, no leak found).** `lessons["kelly"]["base"]` (a dollar figure: a typical stake per multiplier,
  written for the quarter-Kelly check on a bet-size increase) lives only in the local full-auto state file. `fal_view` and the Settings card view
  (`full_auto_view`), `ap_status_view` and `ap_status_lines` (the read-only log source) copy named fields out of the lessons record and
  never the record itself; the learner-health row reads only timestamps and counts. No path shows it, so it is NOT changed (storing a
  ratio would change how the quarter-Kelly check reacts when the bankroll moves). A test now plants a marker value and fails if
  any of those views ever carries it.
- **Stale early-cut evidence is said out loud.** The early-cut verdict that lets a league's loss-cut floor sit under 50% is refreshed
  only from `ecs_tick`. If `ecs_tick` keeps exiting early (for example, the history database is unavailable) the saved verdict
  ages past its 6 hours and every floor silently returns to 50%. The autopilot status view's loss-guard "Early-cut check" line now says
  "the early-cut evidence is stale (last refreshed about N hours ago)" in that case (the line still starts "no fresh look", as before). A verdict never read keeps the old "no fresh look
  yet" words. Words only: `more_prog_floor` and the sell path behave exactly as before.

**Tests.** `tests/suite/t_tools_hardening195.py`: redirect refusals (other host, http, account path, scheme-relative, look-alike host)
and the allowed hop for all four tools, one-request give-up, default opener carries the check; the cache names (shared prefix,
stable, safe, old file ignored); the Kelly marker never appears in any view while the stake check still reads it; the stale note
appears, the fresh and never-read notes do not, and the sell-path floor stays 50%.
