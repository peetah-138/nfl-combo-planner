# Small cleanups from the #999 / #1001 reviews (no new money behaviour)

**Section:** Selling (loss guards, Autopilot status)

- Undo of a loosening step, refused at the locked re-check because Pete turned loosening off in the gap, now says so plainly
  ("it would loosen a loss guard, and loosening is turned off") instead of "no longer where autopilot left it".
- The early-cut status line now has plain words for the small "too few results but losing" window (`fresh: "LOSING"`): it is named
  in the Autopilot status view when the overall verdict is against acting early.
- The step-log line for a force-off revert that was not taken back no longer appends an empty string.
- `lg_force_off_pass` no longer creates an empty `lat` record for a group that had none.
