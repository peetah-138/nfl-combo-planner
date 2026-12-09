# Weekly slate PR 3b: the live feed switch (issue #172)

**Section:** Full auto (money path, needs an Opus money review before merge)

A new switch, **`slate_feed`** ("Weekly slate feed (Full auto)" in Settings), **OFF by default** and read strictly (only `true`, `"true"`
or `1` is on). A key that is present in the shared settings file but junk reads as off; a missing key, or an unreadable shared file,
falls back to the saved setting, which is itself read strictly (so junk there is off too). With it off, Full auto behaves byte for byte as before.

## What it may do
Inside `_full_auto_pass`, after the candidates are fixed (`choose_panel` approved them, the learned filters kept them), the feed may:
1. **Reorder** them: bets the practice slate ranked first are tried first, so when the open-bet limit or the cap runs out, the slate's
   favourites get the slots.
2. **Resize** them, but only at full normal sizing: the feed does nothing at all while the caution brake is above level 0 or the autopilot
   stake multiple is not exactly 1. Each bet is tried at its normal size times (its slate share / the average share), clamped to 0.5x to
   1.25x, never below the $2 minimum (or the bet's own normal size if that is already lower), rounded down to the cent, never above the
   single-bet maximum. The total of the resized bets is never above the total of their normal sizes (otherwise no resize at all).

Reordering only swaps the places the slate's bets already held; bets the slate does not know stay exactly where they were.

It never adds a bet, never removes one, and never touches the chooser, the share guard, the cap, or any limit.

## When it acts (all must hold, otherwise nothing changes)
- the switch is on (strict); Mac only (not the backup copy, and `can_trade`); Full auto is on; not paused (watcher Pause or the app's
  Pause); no blocker or brake from `fa_check` (daily cap, bankroll, open bets, loss and streak limits, unreadable positions);
- the bet's league has `salloc_gate(league) == QUALIFIES` right now (per league; COLLECTING, FAILS, a junk verdict or a raising gate = left alone);
- the practice-slate numbers were last worked out within 15 minutes (`SALLOC["ran"]`, stamped by `_salloc_run`), the slate row is picked, has
  a finite positive share, and its game has not started;
- any error inside the feed returns the original list untouched.

## What still decides, unchanged
The resized bet goes through the same `_fa_sized`, `_fa_loss_fit`, `FaShareGuard.why`, daily cap, room, free bankroll, minimum stake,
panel budget, open-bet slots, timing skip, CLV veto, and `panel_approve`/`panel_add` as any bet. The bet is first judged at its feed-off size, so the
feed can never rescue a bet the share guard refuses at its normal size (a bet refused there stays refused). If the slate's size would be
refused or would not fit room, bankroll or the loss room, that bet is judged again at its **normal size**, exactly as with the feed off.
**Final total cap:** after the timing skip and CLV veto, if the feed's bought bets cost more than the same bets would at their feed-off
sizes (for example a shrunk later bet was dropped, or fell back), the grown ones are put back to their feed-off sizes. The feed can
therefore only ever shrink the pass total, never raise it. Note: reordering can change which bets win limited open-bet slots; the total
is compared against those same bets' feed-off sizes.
Bets whose size the feed chose are not written into autopilot's stake record (`sizes`), so the feed never pollutes what autopilot learns about stakes. The stake override
(`own`) is still compared against the panel's own stake.

## Audit trail
Every decision is a row in the new `slate_feed_log` table (and a plain console line): `approved` (with place moved from/to, normal and
slate size, slate rank and share), `left_to_checks`, `size_dropped` (the slate's size was put back to normal), and `not_used` with the reason (a league that has not qualified, a
stale slate, Pause, brake, caution above 0, autopilot multiple not 1...; refusals are written at most once per 30 minutes per reason). A failing log write never stops a pass.

## Interpretations to confirm in review
- "master switch" = Full auto on (`st["on"] is True`). "Undo/freeze": the feed is not an autopilot-tuned setting, so there is nothing to
  undo or freeze; the switch itself is the off button.
- 15-minute staleness, 0.5x to 1.25x size band are new constants (`SLATE_FEED`).

Registered like `chooser_doubledown`: CFG default off, `SHARED_KEYS`, `WATCHER_SYNCED`, phone Settings switch, watcher `SYNCED` and set
list, web app `settings.js` row. No version bump.

Tests: `t_slate_feed_live.py` (strict parsing, off = byte-identical, QUALIFIES only, refusals, caps and guards still bind, size fallback,
log rows, source scans, 11 mutants). `t_slate_feed_gate.py` source scans re-scoped to the gate block.
