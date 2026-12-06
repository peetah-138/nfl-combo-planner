# Release 170: three small clean-ups

Nothing here changes how money moves. Each fix only makes a failure louder or safer.

1. **Gate count report no longer runs code when imported.** `tools/gate_count_impact_report.py` used to load a helper script
   the moment anything imported it. That now happens only when the report actually runs. The report's output is unchanged.
2. **Freeze fails closed when the saved state can't be read.** If the saved full-auto file is damaged or unreadable, the
   Freeze (and Resume) button now says in plain English that it can't read the state and that nothing was frozen, and it
   leaves the damaged file exactly as it found it instead of writing over it.
3. **Lost alerts are now visible.** If the watcher's background checks run with no notifier set up, their phone alerts have
   nowhere to go. The watcher now logs one plain line each time that happens, and Settings > The Mac > Alerts shows a short
   heads-up. No alert is sent or held differently, and no new network requests are made.

Tests: `tests/suite/t_small_nits_170.py`.
