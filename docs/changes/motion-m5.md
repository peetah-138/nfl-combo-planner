# In-game field, round 2 (package M5)

**Section:** Live page (game sheet field strip)

Display only: nothing here reads or changes a price, bet, cap, Pause or rule 8; it fetches nothing. Only
`watcher/spa/field.js` and `field.css` changed (game.js, game_tabs.js, game.css and every money or server file are
untouched; the strip is still drawn by `fieldStrip()` and decorated by `Field.update`). NFL only: the app has no court,
rink or diamond view for basketball, baseball or hockey, so there is nothing to animate there.

- **Ball arc.** A play of 15 yards or more flies in an arc (8 to 20 px high, half a pixel per yard) with a spin, and a
  shadow stays on the grass and shrinks while the ball is high. Shorter plays still slide.
- **Gliding markers.** A thin line-of-scrimmage line sits under the ball; it and the gold first-down marker (now with a
  knob) glide to their new spot instead of jumping. On a change of possession they fade in at the new spot.
- **Possession arrow** swings around (old way for an instant, then the new way) on a turnover or a change of ball.
- **Red zone glow** on the attacked end zone's last 20 yards, and a soft glow in the offence's colour on the end zone
  being attacked. Both are static, and breathe only while the game is live and the feed is fresh.
- **Team end zones**: stripes in the team's alternate colour and a shade toward the outer edge.
- **Scoring burst.** A TD sends 24 seeded particles out of the end zone in the scorer's colour (a field goal 14), with
  the existing wash, banner, ball flight and uprights. **When the other team scores** (the opponent of the pick on this
  game; no pick side on a game total) it is sober: a quiet grey tag, no wash, no crowd, no burst, no end zone pulse (the
  ball still flies so the play is shown). A turnover or change of ball that favours the opponent is grey too.
- **Down-and-distance chip** rolls in: up for the next down, down with a small pop for a new first down, a fade for any
  other change; the ball-spot text slides in.
- **Crowd band** along the bottom of the grass swells twice (team colour) when the win chance moves 4 points or more
  toward the pick between two consecutive fresh snapshots, bigger for a bigger swing (full at 20 points); a swing against
  it is one slow grey dip.
- **Rules kept.** Transform and opacity only, `--elev-1` for the knob. One-shot motion only between two real
  consecutive snapshots (not after a 90 s gap, not while stale, not across live/replay); every loop is under
  `.fxlive`; loops pause when hidden or offscreen (`.fxpaused`); reduced motion gets the final state only.

Tests: `t_field_m5.py` (arc height, pick side and tone, swing, chip change, seeded capped burst, consecutive rule, loop
gating and the sober branch). Existing `t_field_motion.py` and `test_fieldstrip.py` still pass.
