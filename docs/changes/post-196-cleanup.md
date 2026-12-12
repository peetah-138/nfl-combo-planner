# Post-196 cleanup from the release reviews

**Section:** Settings, Game page, Results, Autopilot, setup guide

Small fixes found in the reviews of release 196 and the two PRs before it. No new settings and no change to what the Mac buys or sells.

- The "Other live games" strip on a game page refetches the Games list when it is more than a minute old, and fills in without redrawing the page.
- The new Settings toggles are worded in plain English (no "pooled evidence gate", "evidence-scaled sizing" or "win-chance blend").
- The card shadows follow the app's own light/dark choice when one is set, not only the phone's.
- The value chart can be read with the keyboard: Tab to it, then Left and Right (Home and End jump to the ends).
- Done on the share sheet goes back to the closed-bet page instead of closing everything.
- A busy file lock (a timeout) no longer crashes the Undo and dismiss actions that did not handle it: they change nothing and log one count-only line.
- The Results day bar cannot fail on an unknown bet status.
- The evidence-pacing backstop restarts its clock after it hands a look to the old timer (it used to stay stale and never pace again).
- A double down's exploration spend is kept under its own key, so a sale's release on the same combo cannot drop it.
- FRIEND_SETUP.md says sharing will default on once it is built, and that it is not built yet.

ROADMAP: none
