# 820: CI page tests no longer die on the browsers' apt step (CI only, no product change)

Refs #820, #824 (f). Only `.github/workflows/ci.yml` (job `pages`) changes; no app, watcher, money path or permission is touched, and no new action is used.

- **Browser download is separate from apt.** On a cache miss the step runs `playwright install chromium webkit` (3 tries, 150 s each) instead of `--with-deps`; the system libraries always go through the next step.
- **The libraries step skips apt when it can.** It first launches chromium and webkit; if both start, no apt call is made at all.
- **Retries without racing dpkg (#824 f).** No more `pkill -9 apt-get` or deleting dpkg lock files. After a failed attempt it waits (up to 60 s) for apt/dpkg to finish, and only runs `dpkg --configure -a` when none is running, under its own 120 s timeout. apt waits for a held lock itself (`Dpkg::Lock::Timeout`), plus the existing `Acquire::Retries` and network timeouts.
- **Graceful fallback.** If all 3 attempts fail the step warns and lets the page tests run, so a genuinely missing library shows up as a clear browser-launch failure rather than an infrastructure error (if the browsers launch anyway, it just continues).
- Caps unchanged: attempt 3 min, step 11 min, job 15 min.
