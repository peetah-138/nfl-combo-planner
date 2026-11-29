#### Release 153 delight nits (#726; display only)

**Section:** The Combo Hub screens (Live, motion M7)

No buy, sell, hedge, amount or money logic changed, and `press.js` is untouched. The loss ghost wording ("Lost", no old worth-now) and the leg-hit haptic from #726 are fixed in #730, not here.

- **Status line vs HOLD.** A live row whose score just changed (`.trow.burst`) popped its digits on an inline-block that sized to
  its text and ran under the HOLD pill. It is now a block that wraps inside its column (`polish3.css`).
- **Win ghost not clipped.** The settled-row ghost (`motion7.js` `makeGhost`) had a fixed height equal to the old row, and `.tbl`
  clips, so the new pill could cut off the PAID/PAYS row. It is now `min-height`, so it can grow.
- **Error card announced once.** `errCard` (`common.js`) puts `role="alert"` on only the first draw of a given message per
  screen (`S.errSaid`); a repaint no longer repeats it, and Try again or a new message announces again.

Tests: `t_nits_726.py`.
