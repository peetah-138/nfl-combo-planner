# Release 201 review nits (issue #1277)

**Section:** crypto minute recorder (#1267) and the profit harvest scoreboard line (#1266). Recorder-only and display-only; no money-path change.

- Crypto recorder disk: `CRYP["max_rows"]` for `cryp_tob` 1,500,000 -> 400,000, in line with the other recorders' caps. Tests and the retention check follow.
- `cryp_resolve` now reads through `_get_429_paused` (fail-fast, no pause held, so a 429 is noted for the shared recorder back-off) instead of a bare `requests.get`. It also honours `CRYP["pause_until"]` and sets it after a refused read, like the main pass. Still runs on its own 600 s cadence behind the `shadow_cooling` gate.
- `tools/crypto_rec_report.py` opens the history file with `Path.as_uri()` (paths with spaces or `?`/`#` no longer break the read-only URI), like `spring_brake_report`.
- Scoreboard line "Profit harvest": one name everywhere ("Profit harvest (selling a live bet early for a profit)", also the Settings switch label). The "(it adjusts itself)" subtitle is dropped when the harvest is switched off. The line stays hidden until one harvest has finished (`n>0`), unless the switch is off (the view now carries `off`). "; no change." is now "; nothing is being adjusted."
- Wording: Settings crypto recorder text says "the app's own price estimate" instead of "fair-price model"; the friend sharing note reads "Sharing is ON: only anonymous counts are sent."
