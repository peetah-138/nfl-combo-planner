# Shared intelligence pool: setup

Both planners (Pete's and the friend's) swap anonymous "what worked" numbers and public market prices, and download one signed analysis. Design: `docs/design/shared_intelligence.md`. Sharing is ON by default; the Settings page has one switch (`shared_pool_off`) to turn it off. With the switch off, or with no pool set up below, nothing leaves the computer.

## What leaves (and what never does)
- Per league and bet type (combo or single), over the last 90 days: how many bets settled, how many won, on how many days, and the sum and sum of squares of each bet's return as a fraction of its own stake. A cell with fewer than 20 bets or 3 days is not sent at all.
- Public market prices (bid and ask per market) and public scores, only from games where this install never held anything, only after 6 hours, never combo tickers.
- Never: keys, balances, positions, stakes, dollar amounts, identity, account or order ids, or exact times of anything personal. The upload is rebuilt field by field from an allow-list and a test fails if any other field appears.
- The install's name in the pool is a random 16-character id made once on that machine (`combo_sharedpool/id.json`). It is not derived from the account or the machine. Delete the file to get a new one (the old files stay in the pool, so do not do this casually).

## One-time setup (Pete)
1. Make a PRIVATE GitHub repo, for example `peetah-138/combo-shared-pool`. Do NOT add the friend as a collaborator: he joins with an invite file instead (next section, `docs/POOL_RUNBOOK.md`).
2. On the Air (the analyst), make the signing key once: `python3 tools/pool_analyze.py --init-key ~/combo_analyst.key`. It prints the PUBLIC key. The private file stays on the Air; never put it in a repo.
3. In each install's `~/combowatch/combo_sharedpool.json` (git-ignored, like the other `combo_*.json`):
   `{"remote": "https://github.com/<you>/combo-shared-pool", "analyst_pubkey": "<the printed public key>"}`
   The machine needs a way to push to that repo: either the usual `gh auth login` (the Air), or an invite pasted into Settings (a repo-only deploy key; this is how a friend joins with no Terminal and no GitHub account; see `docs/POOL_RUNBOOK.md`). Instead of `remote` you may set `"dir": "/path/to/a/synced/folder"` (any shared folder); the same layout is used.
4. Approve installs. The analyst trusts ONLY pseudonyms you approve, kept in `~/combo_pool_known.json` on the Air (never in the pool repo). Each night's run prints `RESULT pending_approval <id>` for any new folder; check it is your friend's or yours, then `python3 tools/pool_analyze.py --approve <id>`. Unapproved folders are ignored entirely, so a stranger who somehow got write access to the pool cannot steer anything.
5. Nightly analysis (automatic, on ONE computer only). On the analysis host, clone the pool repo and add two absolute paths to `combo_sharedpool.json` next to the planner: `"analysis_tool": "<checkout>/tools/pool_analyze.py"` (the updater does not ship `tools/`, so point it at a git checkout) and optionally `"analysis_key"` (default `~/combo_analyst.key`; must be owner-only, mode 600). Then set `pool_analysis_host` to true on that computer only (Settings, shared pool section). It defaults to false, so friends' copies never analyze. The watcher then runs the tool once a day at a jittered time after 09:00 UTC, in a low-priority separate process with a 15 minute limit, holding the same lock as the hourly sync. A failed night leaves the previous pack in place (it ages out at its own expiry); nothing is deleted. It logs one line of counts per run. Kill switch: `pool_analysis_off` (default off = job allowed; anything unreadable counts as off). Check on it with the read-only `python3 tools/pool_status.py` (last run, installs seen, cells produced). Manual run, if wanted: `python3 tools/pool_analyze.py --pool ~/combo-shared-pool --key ~/combo_analyst.key --push`.
   The tool is trusted only if it is owned by this user, not group/other-writable (nor its folder), and outside the pool folder; it runs with a minimal environment in its own process group (a timeout kills the whole group). An install's newest cells file older than 14 days (`MAX_AGE_DAYS` in `pool_analyze.py`) is ignored, so stale numbers are never renewed by the nightly run. A run only counts as done once the engine has accepted the pack it wrote.
   Money rule unchanged: the nightly run only refreshes the pack; pooled cells still only ADD skips through `cell_table` and never overwrite an install's own entry.

## Inviting a friend (no Terminal, no GitHub account)
`python3 tools/pool_invite.py --name friend --analyst-pubkey <public key from step 2>` (run on the Air, logged in to `gh`) makes a fresh key, registers its public half on the pool repo as a read/write DEPLOY KEY, and writes one `COMBOPOOL1.` line to a file. The friend pastes that line (or picks the file) in Settings, shared pool section. His copy then stores the key owner-only (`combo_sharedpool.key`, never logged, never in the pool folder) and uses it only through a pinned ssh command: GitHub's published host key, that one key, no ssh agent, no ssh config, no prompts. If the key file is missing, loose, a link or not a key, nothing is sent (fail closed). The kill switch `shared_pool_off` and the friend-profile block still decide first. To cancel: delete the deploy key on the repo's Settings, Deploy keys page.
Honest limit: GitHub cannot restrict a key to a folder, so this key can write anywhere in the private pool repo, as a collaborator could. The pool's protections (approved pseudonyms only, signed pack, 2+ installs, weight caps, the planner only ever leaving bets out) are unchanged.

## Layout of the pool
- `contrib/<id>/<day>.json`: that install's evidence cells (newest file per install is used; the 90-day windows overlap, so older ones are not added again).
- `ticks/<id>/<day>_<time>.json.gz`: public prices and scores.
- `pack/analysis_pack.json`: the analyst's signed result (only the analyst writes it).

## What comes back, and the money rule
The pack lists, per league and bet type, the pooled counts and a mean return with its uncertainty. The planner re-decides every cell itself: a cell is added to the cell skip only if there are at least 40 bets on 5 days from at least 2 installs, every contributing install loses in it, and the mean is clearly negative with a margin. That can only make Full auto leave OUT more bets (the same recovery share as the cell skip applies). It never adds a bet, raises a stake, or loosens any gate, and each person's own outer limits and kill switches stay in charge. A pack that is unsigned, signed by another key, malformed in any field, from a newer version, or older than its expiry is ignored. Turning the switch on Settings off drops pooled numbers immediately (the cell cache is rebuilt the moment the switch changes, so no pooled skip outlives it).

## Poisoning guards (analyst side)
- Approved installs only (above). A cell is called "agreed losing" only when at least 2 approved installs, each with 20+ bets, all lose in it; one install alone can never produce a skip.
- Per-install weight cap: one install counts for at most 300 bets and 90 days in a cell (its sums are scaled to match), and at most 20,000 tick rows per file, so an inflated claim cannot dominate.
- The planner re-checks everything itself (signature, exact fields, 40+ bets, 5+ days, 2+ installs, clearly negative) and the only effect is leaving out more bets.
- File identity: a file's name must be a valid date equal to the day written inside it; the newest is chosen by that validated day. Tick files are read as a stream (stopped at 20 MB unpacked, so a compressed bomb is refused) and one row budget covers all of an install's files.
- Residual risk: there is no per-install signature. An approved pseudonym is trusted by its folder name, so anyone who can write to the private pool repo AS an approved folder could submit data. Mitigations: private repo with only two collaborators, the approve step, 2+ agreeing installs, the weight cap, and the planner re-checking and only ever leaving bets out. A per-install key pinned at approval time is the next step if the pool ever grows beyond people you know.

- Forged sums: a cell is refused (analyst and planner) unless -n <= sum_r <= 10n, sum_r2 <= 100n and sum_r2 >= sum_r^2/n; a pack cell with a zero uncertainty and more than one bet is refused.
- The analyst never follows links in the pool: folders are opened by directory handle without following symlinks, only regular files are read, the pack is written to a fresh exclusive temp file and renamed, and git runs with symlinks off. It pulls (fast-forward only) before analysing and stops if it cannot.

## Privacy note: what is missing is visible
Price files only cover games where this install held nothing. So anyone who can read the private pool could infer that a game with no price rows from an install was one that install had a position in (or had unknown status). Timestamps are coarse (day plus a cursor), no market ids or amounts are sent, and the pool is a private repo, but this absence is not hidden. If that matters, turn sharing off for the day or add noise before it is relied on.

## Housekeeping
The local outbox keeps only the last few days (files older than the keep window are deleted) and a file already delivered is not copied again; only today's cells file is refreshed.
