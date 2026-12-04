# Motion pass 4: three grounded moments on the Today strip and Day by day

**Section:** Motion (Live page Today strip, Results page Day by day)

Display only. Nothing here reads, sends, delays or changes an order, a sale, a price, a stake, a balance, a cap, Pause or the
Full-auto state, and nothing fetches. Transform and opacity only, tokens only (`--dur-3`, `--spring`, `--stag`), nothing loops,
no layout shift, no dollar text is ever counted up or animated. New files `watcher/spa/motion9.js` and `motion9.css` (in
`MANIFEST.json` after `motion_results.*`, so `delight.css` / `delight.js, boot.js` stay last). `motion9.js` wraps `todayFx` (the
original runs first, every hook is in try/catch) and uses the same `Motion.ok` gate, `Motion.claim` single owner and `Motion.pop`
as the earlier passes.

1. **Settled count pop (Live Today strip).** The whole-number settled count (won + cashed + lost, `settledCount`) pops once when it
   really rose between two consecutive fresh pictures at most 90 s apart (`countRise`, `MAX_GAP_MS`), with the feed not stale
   (`lvStale`) and the tab visible (`Motion.ok({live:true, stale})`). First sight, a fall (a new day) or a long gap is nothing.
2. **Day chip pop (Results Day view).** The picked day's chip pops once when the day really changed (`dayChanged`), never on the
   first paint of the view.
3. **Verdict stagger (Results Day view).** On the same real day change the first six bet verdict pills pop in 30 ms apart
   (`.tdl2.m9in .hrow2 .verdict`, reuses the `p4pop` keyframes, class removed after 900 ms; `rowCount`, `MAX_ROWS`).
4. **Press feedback on the day controls.** `.tdc` and `.tdsw button` scale to .95 while pressed (transform only).

Reduced motion, `:root[data-motion=off]` and a hidden tab (`html.mhide`) switch all of it off.

Tests: `t_motion_pass4.py` (exact-value tests of `countRise`, `dayChanged`, `rowCount`, `settledCount` under node; guarded hooks;
no fetch, no digit animation, no money words; no new keyframes or loops; transform/opacity only; reduced-motion, kill-switch and
hidden-tab blocks; manifest placement). `t_motion_rules.py` also covers the new css and js file automatically.

ROADMAP: removes "Motion pass 4: more motion polish."
