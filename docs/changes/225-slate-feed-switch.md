# Weekly slate PR 3b: the live feed switch (issue #172)

**Section:** Full auto (money path, needs an Opus money review before merge)

A new switch, **`slate_feed`** ("Weekly slate feed (Full auto)" in Settings), **OFF by default** and read strictly (only `true`, `"true"`
or `1` is on; missing, malformed or unreadable is off). With it off, Full auto behaves byte for byte as before.

## What it may do
Inside `_full_auto_pass`, after the candidates are fixed (`choose_panel` approved them, the learned filters kept them), the feed may:
1. **Reorder** them: bets the practice slate ranked first are tried first, so when the open-bet limit or the cap runs out, the slate's
   favourites get the slots.
2. **Resize** them: each bet is tried at its normal size times (its slate share / the average share), clamped to 0.5x to 1.25x, rounded
   down to the cent, never above the single-bet maximum, and the total of the resized bets never above the total of their normal sizes
   (otherwise no resize at all).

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
panel budget, open-bet slots, timing skip, CLV veto, and `panel_approve`/`panel_add` as any bet. If the slate's size would be refused or
would not fit room or bankroll, that bet is judged again at its **normal size**, exactly as with the feed off. The stake override
(`own`) is still compared against the panel's own stake.

## Audit trail
Every decision is a row in the new `slate_feed_log` table (and a plain console line): `approved` (with place moved from/to, normal and
slate size, slate rank and share), `left_to_checks`, `size_dropped`, and `not_used` with the reason (a league that has not qualified, a
stale slate, Pause, brake...; refusals are written at most once per 30 minutes per reason). A failing log write never stops a pass.

## Interpretations to confirm in review
- "master switch" = Full auto on (`st["on"] is True`). "Undo/freeze": the feed is not an autopilot-tuned setting, so there is nothing to
  undo or freeze; the switch itself is the off button.
- 15-minute staleness, 0.5x to 1.25x size band are new constants (`SLATE_FEED`).

Registered like `chooser_doubledown`: CFG default off, `SHARED_KEYS`, `WATCHER_SYNCED`, phone Settings switch, watcher `SYNCED` and set
list, web app `settings.js` row. No version bump.

Tests: `t_slate_feed_live.py` (strict parsing, off = byte-identical, QUALIFIES only, refusals, caps and guards still bind, size fallback,
log rows, source scans, 11 mutants). `t_slate_feed_gate.py` source scans re-scoped to the gate block.
