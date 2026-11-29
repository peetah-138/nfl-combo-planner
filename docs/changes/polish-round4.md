# Polish and motion, round 4 (tab bar, Results, toasts, empty states, skeletons)

**Section:** Web app look and feel (display only; no money path, request or amount is touched)

New `watcher/spa/polish4.css` (listed after `motion7.css` in `MANIFEST.json`), plus two small edits in `common.js`.
Transform and opacity only, tokens only (`--t-*`, `--s*`, `--r-*`, `--dur-*`, `--elev-*`), one `prefers-reduced-motion` block
that switches every new transition and animation off. `press.js` is untouched.

- **Bottom tab bar.** The active-tab bar never slid: `chrome()` rebuilt `#tabbar.innerHTML` on every screen change, which
  destroyed the bar, and `segInd()` moved it with `left`/`width`. `chrome()` now keeps the buttons (it only toggles `.on`; it
  rebuilds only if the tab count changes) and `segInd()` sets `transform: translateX(...)`, so the bar springs from tab to tab
  (first placement is instant). A press shows a soft pill behind the icon on the first frame (`:active` and `.prs`) and the
  icon sinks.
- **Results.** The profit tile gets a soft green or red wash and `--elev-1`; a pressed history row shows a 3px accent edge and
  nudges its text; filter chips, Day/Week, sort buttons sink when pressed; verdict pills pop in with a stagger after the screen
  arrives (`main.arrived` only, so repaints do not replay it).
- **Notifications.** The web app has no separate notifications list: the in-app notification is the toast, and the settings
  rows are Settings > Notifications. Toasts lift on `--elev-2`, leave faster than they arrive, a good one gets a green hairline,
  a tappable one sinks under a thumb; settings rows show a pressed background.
- **Empty states and skeletons.** An empty block eases up once on arrival and its button sinks when pressed. The Results answer
  skeleton and Settings skeleton get the shared `m6sweep` highlight (paused when the page is hidden) and all skeleton blocks
  cascade in with `p3rise`.

Tests: `t_polish_r4.py` (source-level: manifest order, transform-only indicator, `chrome()` keeps its buttons, reduced motion,
only transform/opacity/color animated, no money words in the css). Screenshots: `~/dev/wt/screens/polish-r4/`.
