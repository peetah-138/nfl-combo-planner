### Polish round 3 (display only)

Results, Your Combos, notifications, empty/loading/error states and sheets got the same care as Build and Settings.

- **Pressed and working buttons:** a press is held at least 130 ms so a quick tap still shows; a busy button stays solid with a slow light sweep instead of going grey; summaries, section heads, ghost buttons and the +/- steppers have 44 px hit areas.
- **Empty, error, loading:** empty icons pop in once; the error card is an alert that settles in calmly (no shake); skeleton cards cascade in 30 ms apart.
- **Calm numbers:** numbers no longer roll or flash when the feed is over 60 s old, the link is down or the page is hidden (`calmNow` in `common.js`), so nothing looks live when it is not.
- **Results:** with no scoreboard history but older totals, the scoreboard is one compact line instead of a full hero above the numbers.
- **Live:** the status line (for example tennis "serving") wraps inside its column rather than running under the HOLD pill; the legend and "Change vs paid" bar share one spacing rhythm.

Files: `watcher/spa/polish3.css` (new, in `MANIFEST.json`), `common.js`, `scoreboard.js`. Test: `t_polish_r3.py`. No buy, sell, size or Pause path is touched.
