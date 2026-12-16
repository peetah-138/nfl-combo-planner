# UX wording pass: friend wizard and pool invite

**Section:** Friend setup, Shared pool, Web app. No money logic changed.

- **Engine reason text.** "risk scale" in the smart sell hold reason now reads "smart sell is off, or it cannot tell yet how risky this bet is".
- **Installer "All done" screen** (`watcher/setup_wizard.py`): a friend copy shows one next step ("Last step: click Open Combo Hub"); "You can close this tab" shows only on Pete's own copy.
- **Invite wording** is neutral ("the pool invite you were sent"), no "Pete sent".
- **Pool invite box** shows only when the copy is local (`LOCAL`), not gated on `fw_invited()`. Its textarea now uses a `.spinvt` style that matches the app's fields.
- **`FRIEND_SETUP.md`** gains a line on the "Something went wrong" message.
- **`tbSet`** (`watcher/spa/common.js`) runs at most about every 80 ms for scroll/resize calls (one trailing run is queued); a reading handed in still counts at once.
- Installer files changed, so `watcher/Combo-Watcher.zip` and the friend zip were rebuilt.
