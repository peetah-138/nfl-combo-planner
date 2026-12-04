# CI: the page-test jobs get 25 minutes instead of 15

CI only. No app code, test, version or money path changed.

On PR #878 the "page tests" job was cancelled by its 15-minute limit twice. The step that installs the browsers' system
libraries took about 10 minutes (a slow download mirror on GitHub's side), leaving about 4.5 minutes for the page tests,
which normally need 9 to 13 minutes in total.

**What changed.** The page-test job's time limit is now 25 minutes (`.github/workflows/ci.yml`, job `pages`). The library
step keeps its own 11-minute cap, so a stuck install is still cut off early and a normal run is unchanged.

**Why not a faster install.** The browsers themselves are already cached between runs (keyed on the Playwright version).
The slow step is the system libraries (apt packages), which cannot be cached safely, and installing only Chromium's
libraries would drop the WebKit ones that the iPhone haptics test needs. The other jobs (static, engine, sim, checks) have
no such step, so nothing else needed the same change.
