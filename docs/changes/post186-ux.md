# post186-ux: an unclear S2 trade reads "Not sure, check Kalshi"

- An S2 live-entry trade that goes `unclear` (order over, no fill count after 10 minutes) used to show a red "Skipped" tag on the panel. It now shows an amber "Not sure, check Kalshi" tag, the popup title says the same, and the note reads "Not sure this bought. Check Kalshi; its cost still counts toward today's loss limit."
- Display-only. The panel state is still `skipped` (so Full auto's slot logic is unchanged) and no accounting changed. `watcher/spa/build.js` keys the label off the note text (`/^Not sure this bought/`); the item is not offered the "reprice" tap.
- CLAUDE.md fix: the unclear stake stays in the loss room, but the Full auto daily spend cap no longer counts it.
- Tests: `t_live_entry_trade` (state stays `skipped`, new note, page label).
