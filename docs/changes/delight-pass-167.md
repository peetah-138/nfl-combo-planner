# Delight pass 167: winning-day streaks and livelier day controls

Plain English summary of what changed on the phone (and in the Mac's browser view). Nothing here touches money: no price, bet,
cap, Pause, setting or rule is read or changed, and nothing new is fetched.

## What was already there (so we did not build it twice)
Winning-day moment ("Day in the green" toast, glow and confetti), milestone cheers ("Today passed +$25"), first-win and first-green-week
cheers, leg-landed pops, the new-lesson toast, the count-up on the Live hero numbers, loading skeletons for every tab, pressed states on
buttons and rows, and a no-motion test mode all existed. Dollar amounts deliberately never count up (your rule), so the Today strip's
profit figure stays as plain text from the first frame.

## What is new
1. **"N days up" chip on the Today strip.** From two winning days in a row, a small green chip sits in the strip's top line
   ("🔥 4 days up"). A winning day is a day with at least one settled bet and a profit above zero. Days with no settled bets are skipped
   (an off day does not break a streak); a losing or flat day ends it. Today counts once it is up, and while today is still empty it neither
   adds to nor breaks the streak. A losing today shows no chip (no guilt trip). It uses the day rows the Results screen already loads, so it
   appears once Results has been opened on that phone.
2. **Streak milestone toast.** At 3, 5, 7, 14 and 30 winning days in a row the app says "5 winning days in a row" once, with a small
   confetti burst when motion is allowed. It waits a few seconds so it never lands on top of the "Day in the green" toast. A phone's first
   look is silent (it only remembers where the streak stands), and a reload never replays one. The memory holds keys only, no money.
3. **Pressed feel on the day controls.** The Week/Day switch and the day chips on Results now shrink slightly when pressed, like the rest of
   the app. With reduced motion there is no shrink and no transition.
4. **Gentle pop when the chip changes.** When the streak count changes while you are looking, the chip gives one small pop (scale and fade only).

## Safe by design
- No layout shift: the chip lives inside the Today strip's existing top line, never wraps, and the strip's height and position are
  unchanged with or without it (tested at 390 px and 360 px wide).
- Reduced motion (the phone setting or `?nomo=1`): words still appear, but no pop, no confetti, no shrink.
- Display only; errors in the new code are swallowed and the page stays as drawn.

## Tests
- `tests/suite/t_streak.py` (engine): exact-value tests of the streak math, chip words and milestone memory under node, plus static
  checks on the css and manifest.
- `tests/suite/test_streak_ui.py` (page): chip words and place, no layout shift, 360 px fit, first look silent, one toast per streak, a
  losing day removes the chip, reduced motion, pressed state. Takes phone screenshots when `SHOTS` is set.
- New file `watcher/spa/streak.js` is listed in `MANIFEST.json` right after `today.js`.
