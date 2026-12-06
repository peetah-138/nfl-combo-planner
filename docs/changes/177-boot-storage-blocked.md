# App boots with browser storage blocked (issue 177)

Some browsers (certain private windows, "block all site data") throw an error on every read and write of the phone's saved settings. The phone app then
showed nothing at all: the console said `Cannot access 'S' before initialization`.

- **Cause.** `watcher/spa/common.js` read the saved tab and league straight from `localStorage` while building the app's main state object (`S`), with no
  safety net. When that read threw, `S` was never created, and every later file that uses `S` failed.
- **Fix.** Those two reads now go through a tiny helper that returns nothing when storage throws (same pattern the rest of the app already uses for its
  other reads and writes). With storage working, nothing changes. With storage blocked, the app opens on Live and the NBA/default league, and choices
  (tab, filters) simply are not remembered after a reload.

Display and settings only: nothing here buys, sells or sizes anything. No version bump.

Test: `test_boot_storage_blocked` (every storage call throws; the app must render, switch tabs, and raise no uncaught page errors).
