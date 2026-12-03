# Motion polish 4: tasteful cheers (display only)

**Section:** Delight (watcher/spa). Nothing here reads or changes a price, bet, cap, Pause, setting or rule; it fetches nothing.

## What Pete sees

A small cheer, once, only when something good really changed since this phone last looked:

- **A combo won while you were away:** a soft green ring and a few sparks on its row, plus one toast ("Giants + Saints won, with the profit"). If the row is hidden under Settled, the Settled chip gets the ring.
- **A leg landed while you were away:** that leg pops and sparkles, with one toast ("A leg landed while you were away").
- **Today or this week passed a profit step** (today: 10, 25, 50, 100, 250, 500; week: 25, 100, 250, 500, 1000): a glow on the top numbers and one toast ("Today passed +$25"). Steps of 100 and up also get light confetti. A week turning green has its own moment ("Week in the green"). A day turning green stays with the existing "Day in the green" glow, so there is never a second one.
- **First of a kind:** the first win, and the first green week, this phone has seen are a little bigger and worded "First win on this phone". It is the same event, never a second cheer.
- **A Full auto step landing:** sparks on the status tag of the Full auto card.

## Rules it keeps

- One cheer per event: every effect claims its element (`Motion.claim`), and every event key is remembered on the phone (`cw_cheer`) so a reload never replays it.
- The first look ever only seeds the memory. A page load, a re-render or a stale picture (old numbers) never cheers, and a skipped win is kept for when the picture is fresh. A hidden tab never cheers.
- Never a loss, and nothing that could look like money moved. Dollar amounts in toasts are plain text, they never count up.
- Only transform and opacity, nothing loops, the overlays are see-through and take no taps. With reduced motion or motion off you still get the words, never the motion.

## Fix found on the way

The big-hit sheet counted its dollar amount up from zero. It now shows the final amount from the first frame (`test_makeover2` follows).

## Already there, so nothing was added

Press feedback (`press.js`), list and card entrances (stagger, `m3`, `mbuild`) and tab transitions (`motion8`).

## Files and tests

`watcher/spa/cheer.js`, `cheer.css` (both in `MANIFEST.json`, `cheer.js` before `boot.js`). Tests: `t_motion_polish4.py` (exact values of the pure rules under node, manifest order, css rules), `test_cheer_ui.py` (real page, scripted Live answers, reload, stale, loss, reduced motion, phone and desktop).

ROADMAP: none.
