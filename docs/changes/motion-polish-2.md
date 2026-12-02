#### Motion polish 2: Release 159 delight-review fixes (display only)

No money path, price or poll timing is touched; nothing is fetched.

- **Build, one entrance.** When real data replaces a skeleton, `Mbuild.after` no longer adds its own rise-in or chip pops (the earlier
  picture had no keyed items); the page's own fade (`motion6.js`) is the single entrance.
- **Live prices, one ticker.** A price with the soft wash (`.mlf`) keeps the number roll but no longer also runs the `fl-up`/`fl-down`
  colour flash (`motion_live.css`).
- **Game sheet chart, one entrance.** The clip-path line draw (`motion_results.js`) skips the open game sheet, where `m3chart` already
  plays; the clip-path draw stays for combo-sheet charts because that is their only entrance.
- **Full auto heading** no longer shifts 16 px sideways: the off dot is `opacity:0`, not `display:none`.
- **Dead rules** `swl`/`swr` removed from `app.css`; `motion8.css` (`m8l`/`m8r`) owns the tab slide.
- **Bought lock-in** now finds the card by `data-bought` (the bought card markup in `build.js`); the old selector matched nothing reliable.
  The ring is `pointer-events:none` and only plays after the confirmation sheet closes, so nothing is delayed or blocked.
- **Sheet flick-to-close** (`motion8.js`): only browse sheets (game, combo, idea) close on a short fast flick; buy, confirm and approve
  sheets need the long drag (over 110 px), so a scroll flick cannot dismiss a confirmation.
- **Sheet pull backdrop** fades only the backdrop (a `--m8bd` variable on the modal background), no longer the whole modal, so the sheet
  content does not dim during a long pull.
- **Fixed elements during the tab slide:** the slide animates `main`'s transform for about 200 ms; no `position:fixed` element lives
  inside `main` (slip bar, ghosts, toasts and sheets are all in `body`), so nothing jumps. Noted, no change.

Tests: `t_motion_rules.py` (static checks for each), `t_motion_pkg1.py` (a short flick closes a browse sheet but not a confirm sheet),
`test_motion_build.py` (skeleton-to-data gives no entrance; the Bought lock-in plays, never blocks the confirmation or a tap; none with
reduced motion or off).
