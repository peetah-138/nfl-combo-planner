# Test date-dependence audit (issue #257; test only)

**Section:** Testing

Audit of `tests/suite` for tests that depend on the real date, time, weekday or season, and could fail on a future date. No engine, watcher or web-app change; one test changed.

**How it was checked.** All 372 engine tests (`t_*.py`) were run in the normal harness (`CHECK_GROUPS=engine`) with a faked clock (`time.time`, `time.localtime`/`gmtime`/`strftime`, `datetime.now`/`utcnow`/`today`, `date.today`, and file modification times shifted to match), `TZ=America/Los_Angeles`, started at: 2027-01-01 00:00:10 Pacific (year rollover), 2027-03-14 01:59:50 Pacific (DST starts 10 seconds later), and 2027-09-09 16:30 Pacific (NFL season start). A second sweep ran the 218 tests that read the real clock or the panel day, each started 8 seconds before: the winter and summer panel-day rollovers (12:00 / 11:00 UTC), Pacific midnight, the DST jump, the Monday-night to Tuesday NFL week end, and 2028-02-29. Ten date-sensitive page tests (`test_realdate`, `test_today_results`, `test_settled`, `test_oddscredits`, `test_moneyrefresh`, `test_toast_coord_201`, `test_ux_polish_194`, `test_gamedetail_api`, ...) were run the same way with the browser's clock set too, at 2027-01-01 and 2027-09-09.

**Result.** Hard-coded dates in tests (about 120 files carry 2026 dates) are fixtures: nothing aged out at those instants. One real date-dependence found and fixed:

- `t_sbgate.py`: `build_panel` reads the real clock, so a run that straddled the 04:00 Pacific panel-day rollover (11:59:52 UTC in winter, 10:59:52 UTC in summer) built the ungated and gated panels on two panel days and "a subset of the ungated panel" and "the bets under the bar are gone" failed (same class as #938). The test now waits out a rollover that is under 90 seconds away before taking `now` (at most 90 seconds, a few times a year). Passes at all the instants above.

**Not date bugs (harness artifacts of faking time, left alone).** Faking `time.time` without moving file times made five file-age tests fail until file times were shifted too; `t_moneyflag`'s `os.utime(.., (1, 1))` is incompatible with a shifted clock; `test_record_ui` fails with the browser clock installed even at the real current time. `t_auto_ride_replay` failed in 4 of 6 boundary runs started together (6 runs at once) but passed in 12 serial or 4-at-once reruns at the same instants, so it looks load-sensitive (it floors `NOW` to the hour); not changed, worth a watch if it flakes on CI.
