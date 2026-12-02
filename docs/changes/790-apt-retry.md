#### CI: the page-tests job no longer hangs on a slow apt mirror (#790)

Section: Testing. CI only; no product, trading or money-path change.

The step "Install the browsers' system libraries" (`.github/workflows/ci.yml`, job `pages`) now caps each attempt at 3 minutes, kills a hung apt, and tries up to 3 times (apt also gets its own download timeout and retries). The step has an 11-minute cap, under the job's 15. What is installed is unchanged.
