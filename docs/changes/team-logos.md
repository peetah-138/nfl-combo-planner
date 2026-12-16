# Team logos on cards, Live and the share card

**Section:** Display (Games cards, Live legs, game page, share card). No money logic changed; nothing on the sell/buy path touches logos.

Where the app drew a coloured first-word mark for a team, it now shows the team's logo when ESPN's own address came with the data. The mark stays
underneath, so any failure looks exactly like before.

- **Where the address comes from.** The ESPN scoreboard and game responses the app already fetches carry `logo` / `logos[]` on each team. The server
  keeps only an https `a.espncdn.com` image address (`_logo_url`), adds `logo` and `opp_logo` to the score rows, and passes them through the existing
  payloads. No new request to ESPN and none on the sell/buy path. The page re-checks the address (`Logo.url`) before using it.
- **Display.** `watcher/spa/logos.js` + `logos.css`: a fixed-size box (width/height set, `loading="lazy"`, the large variant for retina) holding the
  mark; the image fades in on a white plate when it loads, and is removed if it fails. Zero layout shift, light and dark safe.
- **Small cache.** `cw_logos_v1` in localStorage remembers good and bad addresses, bounded (`LG_MAX`). A known-bad address is not requested again.
- **Share card.** Painted at once with marks, then repainted with logos loaded CORS-anonymous (2.5 s limit). If a logo taints the canvas, errors or
  times out, the card is repainted with marks only and still exports. Cards for closed bets (names only, no scores) keep marks.
- **Kill switch.** Plain constant `LOGOS_ON` in `logos.js`, plus a per-phone override: `localStorage cw_logos=off` or `?logos=off`.
- **Trademarks.** Logos are the teams' trademarks, shown through ESPN's own URLs; nothing is bundled or copied.
- **Tests.** `t_team_logos.py` (address validation, score rows) and `test_team_logos_ui.py` (cards, Live, fallbacks, cache bound, offline, kill
  switch, share card with a logo / tainting logo / none, both themes).
