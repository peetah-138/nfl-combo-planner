# t_ap_chal day-boundary flake (test only)

**Section:** Tests / Autopilot champion-challenger

`tests/suite/t_ap_chal.py` used the wall clock for `NOW` and built rows at `NOW - 1 day + 0..41 s`, then re-ran the pass at
`NOW + 2`. The panel day is the Pacific date minus 4 hours, so it rolls over at 12:00 UTC in winter and 11:00 UTC in summer.
Within about 40 seconds before a rollover the rows landed on two different panel days and "a recent day is rewritten with late
results" failed (seen on CI for PR #937, about 11:59 UTC on Dec 6).

- **Fix.** `NOW` is now the current time snapped to 12:00 Pacific of that date, 8 hours from either rollover, so no row or re-run
  can straddle a day change. All existing checks keep their meaning.
- **Regression.** The test replays the scenario at fixed instants 20 s and 5 s before, at, and 5 s after the rollover, for both
  the winter and the summer offset, and also checks that an unpinned clock 5 s before a rollover does split the rows.
- **No engine or money behavior change.** Test only.
- **Other tests.** Other tests that use `NOW = time.time()` with `_panel_day` (for example `t_autopilot_share`, `t_autopilot_stake`)
  compute the day from the same instant they stamp the row with, so they do not have this split; not changed.
