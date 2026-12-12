# Shared intelligence: two independent installs that learn together

Status: proposal, 2026-12-11, written against develop at f4279ec. No names, emails, balances or account amounts appear here. Design only; no money-path code changes in this PR.

## 0. Pete's mutual, two-way requirement (added)

Sharing is symmetric: every install both **contributes** and **consumes**, automatically and by default once the person has accepted the first-run explanation (opt-in screen shown in the wizard, **defaulted ON**, plain English, one-tap off; section 8). The friend's brand-new install starts from the pooled prior built mostly from Pete's history, not from zero (section 4.1). Pete's install gets the friend's evidence as it arrives. Each install has a visible **What I gave / What I got** screen (section 8.1). Everything below is built so no direction needs special code: Pete's install and the friend's install run the same exporter and importer.

## 1. Goal and constraints

Two people (Pete and a friend) each run their own copy on their own Mac with their own Kalshi key, limits and money (`docs/FRIEND_SETUP.md`). They want both copies to learn faster by pooling evidence that does not identify anyone. Constraints from CLAUDE.md that bind this design:

- Hard rule 1: the repo is public. No keys, history, settings or session files in it. Anything shared through the repo must already be safe for the whole internet.
- Hard rule 3: each device has its own revocable key. Nothing here moves a key.
- Hard rule 2: no new automatic money movement without Pete's opt-in. Shared evidence changes only how confident a feature is, and only through the existing evidence gate (pooled, out of sample, day-clustered bootstrap). It never places an order.
- The engine is one very large file; new work should be new files under `tools/` and `watcher/` so PRs stay parallel-safe.
- Honest context (NORTH_STAR.md): the repo's own measurements say we do not yet beat the Kalshi mid. Sharing is mainly a way to reach a PROVE or KILL verdict sooner (time-to-evidence), not an edge by itself. Two people double the evidence rate at best.

## 2. What is shared, and what never is

### Shared (opt-in per install, per category)

1. **Aggregate evidence counts**, one record per (feature, league, bucket, day):
   - `feature` is a graduated feature id from the Autopilot registry (chooser SELL/CUT/HEDGE, hold-veto, skip cells, buy bar steps, and so on).
   - `league`, a coarse bucket (price band, hours-before-start band, bet type), and a **UTC day**.
   - counts: `n` decisions, `wins`, `sum_pnl_cents_per_contract` and `sum_sq` (so a mean and standard error can be pooled), `n_shadow_better`. Cents per contract, never dollars, never stake.
2. **Recorder game-state ticks** that contain no account data: league, a salted-free public game id (the ESPN id, public), seconds into game, score, possession, and each market's top-of-book bid/ask (public Kalshi market data) and tick time. Held-combo leg recording (the recorder records legs of held combos, CLAUDE.md recorder item 4) is excluded: only markets in the public universe the recorder already scans are exported, so a held position cannot be inferred from which markets appear.
3. **Calibration tables**: per model, per decile, predicted versus realized counts (`calib_fair`, `live_model_chance`, chooser chance). Counts only.
4. **Replay results**: the printed verdict lines and numbers of report tools (already written for `docs/results/`), as aggregate rows.

### NEVER shared (enforced by an allowlist exporter, not by promises)

Kalshi key id or private key, pairing codes, passcodes, tokens, ntfy topics; balance, bankroll, cap values, P/L in dollars; any position, order, fill, stake or contract quantity; settings and limits; Tailscale name or IP; timestamps finer than the UTC day on any decision-derived record (ticks are public-market time, so fine); installation id (see 5, a random id used only to dedupe, rotating monthly); anything from `combo_*.json`, `combowatch*.json`, session files, or `combo_history.db` rows beyond the aggregate above.

Rules for the exporter, each tested in CI:
- **Allowlist by field**, not blocklist. Unknown fields are dropped. A test feeds a record full of fake secrets and amounts and asserts the output equals the allowlisted subset.
- **Small-cell suppression**: a cell with fewer than 20 decisions or fewer than 3 distinct days is not exported (it could identify a single bet, e.g. a rare bet type on one day).
- **No dollar-scale fields**: reject any record with a key matching stake, balance, cash, usd, dollars, qty, count_contracts, order.
- Export is a local file the user can open and read before anything leaves the machine ("Show me what would be sent"). First export always requires a tap.

## 3. Verification and poisoning resistance

Threat model: today two trusted people, so mostly accidents (a bug, a stale or half-day record, a replay run counted as live) plus the chance the repo or endpoint is public and someone submits junk. Defenses, cheapest first:

1. **Schema and range validation** on import: allowed feature ids and leagues, `0 <= wins <= n`, cents per contract in [-100, 100], day not in the future, versioned schema.
2. **Signed files**: each install makes an Ed25519 key once (stored locally, never the Kalshi key). Aggregate files are signed; the verifier has a short allowlist of public keys that Pete approves (add by pull request). An unsigned or unknown-signer file is ignored. Revocation = remove the key.
3. **Own data dominates**: a peer cannot move anything beyond the shrinkage weight in 4 (capped). A peer's data can never loosen a gate that needs minimum own evidence; it can only count toward the pooled total the gate already reads (LR5 invariant: no gate loosens on fewer than its minimum own evidence). Peers can tighten (skip) with less evidence than they can loosen, matching the existing rule that borrowed values only move the stricter way.
4. **Outlier and drift check**: before pooling, compare a peer's cell to own and to the other peers by a z-test on the difference of means; a cell more than 4 standard errors from the leave-one-out pool is quarantined and shown to Pete in plain words, not silently used. A peer whose quarantined share exceeds 20% over 14 days is auto-muted until reviewed.
5. **Provenance**: files carry the producer's engine version, schema version, and a hash of the feature's rule version; cells from a different `rule_v` than the local one are not pooled (a changed rule is a different experiment, already how `chooser_shadow` rows work).
6. **No replays counted as live**: records are tagged `live`, `paper`, or `replay`; only same-class cells pool.
7. **Idempotent and append-only**: records are keyed (producer, feature, league, bucket, day); a re-send replaces itself, so double counting needs a new key.

## 4. How each side pools it (hierarchical shrinkage with a "peers" prior)

The engine already shrinks a league toward the group (`_fal_shrunk`, weight n/(n+30)) and pools leagues. Add one level above own data:

```
estimate(cell) = w_own * own_mean + (1 - w_own) * prior
prior          = peers_mean(cell)  shrunk toward  league_mean (all peers + own, leave-one-out)
w_own          = n_own / (n_own + k)          k = 30 (same constant as today)
peer weight    = n_peers_eff / (n_peers_eff + k_peer)   k_peer = 60, n_peers_eff capped at 3 * n_own_needed_for_gate
```

- Peers are one more "group" in the existing three-level scheme (cell, league, everyone), so the code reuses `_fal_shrunk`. Peers alone can never satisfy a gate's own-evidence minimum (day-clusters, holdout games); they can only reduce the standard error the gate reads, and the gate still needs the newest-30% holdout to agree **on the local data**.
- **Different people, different execution**: stakes, fill quality, and time of day differ. Therefore the shared quantity for exits and selection is outcome in cents per contract against the Kalshi mid at decision time (not realized account P/L), and execution-dependent cells (fill rate, spread paid) are shared as information only, never pooled into a decision.
- **Heterogeneity guard**: estimate between-install variance (random effect). If installs disagree more than chance (variance component significantly above 0), the peer prior weight falls toward 0 automatically. This is the "are we even the same population" check.
- **Calibration tables** pool by adding counts per decile (exact for counting, no weighting needed), then re-fit isotonic or the existing calibrator on the pooled table.
- **Recorder ticks** pool as training rows for offline tools (`live_q_stack_report.py`, the replay labeller in NORTH_STAR PR 6). Ticks are data for offline research, not a live decision input, so they have no money gate.
- A report line "evidence: own 34 days, peers +21 days" is added next to each gate so the owner sees how much is borrowed. Kill switch (section 8) returns every cell to own-only instantly.

### 4.1 Bootstrapping a new install (starts smart, local evidence takes over)

A fresh install has n_own = 0, so `w_own = 0` and every estimate equals the pooled prior; as its own bets and ticks accumulate, `w_own = n_own/(n_own+k)` rises and local evidence takes over (at n_own = 30, half and half). Seeded from the shared bundle on first run (a `bootstrap.json` the importer reads, signed like any peer file):

1. **Prior per cell** (feature, league, bucket): pooled mean and standard error from peers, with `n_peers_eff` capped so a seed never looks like more than it is.
2. **Calibration tables**: pooled decile counts for each model, so the first fair-price and win-chance numbers are already calibrated.
3. **Selection and exit evidence**: which (league, bet type, price band) cells lose (skip cells) and which exit rules (SELL/CUT/HEDGE/hold-veto) beat or lose to hold. Carried as evidence with counts, never as switches: a gate still needs its own minimum local evidence to graduate. Seeded cells can only make a fresh install more cautious sooner (skip, smaller steps); they never loosen a gate by themselves. This is the "tighten with less evidence than loosen" rule.
4. **Recorder replay data**: the aggregate tick-derived tables (reaction and lead/lag numbers, state-model fit) are seeded as tables; raw tick files are optional later and are gated by the data-terms decision.
5. A cell the new install has no local data for shows "from peers, N days" so the owner can see what is borrowed. All fail closed: an unreadable or untrusted seed means start from the engine's current start numbers, as today.

The first-run wizard shows one line: "Starting with what the other planner has learned, which gets replaced by your own results as they come in."

## 5. Transport options

| | A. Shared GitHub repo of signed aggregate files | B. Small hosted endpoint | C. Peer to peer over Tailscale |
|---|---|---|---|
| How | A separate public or private repo `...-evidence`. Each install opens a PR (or pushes to its own branch/file) with one signed JSON per day; a CI job validates schema and signature and merges. Pull = `git fetch` on a timer. | A tiny serverless function (for example on a free tier) accepts signed POSTs, validates, stores aggregates, serves a merged file. | Each Mac exposes a read-only `/api/evidence` on the hub (like `docs/LOG_ACCESS.md`), reachable only inside a tailnet; each pulls the other's file. |
| Cost | $0 | Near $0 at this volume, but an account to run and a bill risk | $0 |
| Complexity | Low to medium: CI validation, key allowlist, rate of writes. No new server | Medium: auth, abuse limits, storage, uptime, secrets for the function | Medium: tailnet sharing (Tailscale "share a node" or same tailnet), per-peer tokens, both machines up at once |
| Privacy | Everything is public forever (git history). Must be safe by construction (allowlist + small cells). A mistake cannot be unpublished | Operator (Pete) sees all submissions; private by default; deletable | Strongest: data goes only machine to machine; nothing public |
| Trust | Public key allowlist by PR; Pete is the gatekeeper; transparent audit trail | Pete runs it; single point of failure | Trust = who is on the tailnet |
| Offline | Works with delays; no live coupling | Works with delays | Needs both Macs reachable; sync catches up when not |
| Scales to more friends | Good to dozens (rate limits on PRs) | Best | Poor (N pairs, tailnet admin) |
| Kill switch | Remove key / archive the repo | Disable function | Turn the endpoint off |

**Recommendation: A for aggregates now (private repo to start), C as an optional later add-on, B only if more than about 10 installs.**

- A needs no server and reuses the project's existing review and CI culture. Start with a **private** repo with only the two people as collaborators. Even though the data is allowlisted aggregate, private storage removes the "cannot unpublish" risk during the learning period. Move to public only after a month of clean exports.
- Tick data is large; do not put it in git history. Ship ticks as periodic compressed files in a release asset or store (C, or a cloud bucket in B). For two people, start by exchanging ticks over Tailscale (C) on request, and keep A aggregate-only.

## 5b. The shared pool, the analysis job, and how results drive the auto modes

Loop: both installs gather (recorder ticks, outcomes, evidence counts), contribute to the pool, a scheduled job analyses the pool, and signed results flow back to drive both auto modes (full auto and the Smart Sell/chooser auto modes) through the existing evidence-gated, kill-switchable path.

```
install A --\                                     /--> install A (consumes analysis pack)
             >-- pool (signed aggregates) --> analysis job --> signed analysis pack
install B --/                                     \--> install B (consumes analysis pack)
```

**Who runs the analysis and where.** Recommended: **one designated analyst install (Pete's Mac) runs it**, because it already holds the most history, and nothing new has to be hosted. It runs the existing read-only report tools over the pool only (`live_q_stack_report.py`, `model_vs_closing_line.py`, `tools/proof_board.py`, `ece_all.py`, the replay labeller, selection-cell and exit reports), never over anyone's raw account history. The job reads aggregates and public-market ticks; it never needs a key, a balance or a position. Alternatives: (a) a scheduled GitHub Actions job in the shared repo (free, public logs, only fine for aggregate tables, too heavy for ticks); (b) each install analyses the pool itself (no single point of failure, duplicated compute, results can differ slightly). Start with the analyst install, with (b) as the fallback so the loop never depends on one Mac: every consumer can recompute its own prior from the pool with the same tool.

**Cadence.** Contribution: hourly while games are live, otherwise daily (ticks batched per game day). Analysis: nightly after the last game day (calibration, proof board, selection and exit evidence), plus a weekly deep run (replay labels, heterogeneity, ECE sheet). Consumption: pull the latest pack on a timer (every 6 hours) and at start-up. No intra-game consumption: a pack is a daily or weekly artifact, never a live feed.

**Versioning and signing of outputs.** Each pack is `analysis_pack_<schema>_<date>.json` with: `schema_version`, `built_at`, `valid_until` (default 10 days), `pool_hash` (hash of the exact input files and signer keys used, so it can be reproduced), `engine_min_version`, per-cell priors (mean, SE, n_eff, producers count), calibration tables, skip-cell list, exit-timing evidence, and a `rule_v` per feature. It is signed with the analyst key; consumers verify against the same allowlist as contributions (section 3). A second analyst or consumer can reproduce a pack from the pool and compare hashes; a mismatch is quarantined and shown plainly.

**How the auto modes consume it (and never beyond their gates).** Consumption is by the same evidence-gated path as every other learning feature:
- *Posterior priors*: the pack's prior feeds the peers level of the shrinkage in 4. Full auto's and the chooser's posterior read `estimate(cell)`; local evidence takes over by `w_own`.
- *Graduated shares*: a feature that wants to use pack evidence starts at the existing graduated 10% exploration share (sha256 bucket of position id), judged by the same gate (pooled, out of sample, day-clustered bootstrap, newest 30% holdout agreeing locally). It reaches a larger share only by passing; Autopilot Undo and Freeze work unchanged.
- *Skip lists*: a pack skip cell becomes a candidate stricter-only skip, adopted through the existing skip-only graduated filter. It can never add or enlarge a bet.
- *Exit timing*: pack exit evidence only adds to the evidence a chooser/knob gate reads. It cannot create a new sell rule or loosen one without local evidence passing the gate.
- *Outer limits, Pause, the Pi rule, rule 8 and the brake* are unchanged and read last. A pack cannot change a limit.
- Each consuming feature has its own kill switch (`shared_flag(key, strict=True)`: malformed means OFF), plus the global one in section 8.

**Safe fallback.** The pack is advisory input only, so every failure resolves to today's behaviour:
- Pool unreachable: keep the last verified pack until `valid_until`.
- Pack stale (past `valid_until`) or schema newer than the engine: ignore it entirely; own-only evidence (the install behaves exactly as today). A plain card line says "Shared numbers are stale, using only your own results."
- Signature, hash or schema failure, quarantined cell, or heterogeneity too high: that cell or the whole pack is dropped, never partially trusted.
- Analyst Mac down: consumers recompute locally from the pool, or run own-only.
- Any exception in the pull, verify or consume path: own-only for that pass, logged in one plain line. Nothing on the money path ever waits on the network.

## 6. Versioning

- `schema_version` (integer) in every file; importers ignore newer major versions and log a plain line ("Peer data is from a newer version; update Combo Watcher to use it").
- `feature` ids and `rule_v` as in section 3.5. Add-only schema within a major version.
- A `MANIFEST.json` in the shared location lists current schema, allowed signer keys and minimum engine version, so a bad release of the exporter can be fenced by raising the minimum.
- Tests: a golden-file test for each schema version, and an import test that feeds the previous schema.

## 7. Where it lives in the code

New files only, so it is parallel-safe: `tools/evidence_export.py` (allowlist exporter and signer), `tools/evidence_import.py` (verifier, quarantine, shrinkage input), `watcher/` timer calling both with their own thread and no money locks (the recorder's pattern: "takes none of the money locks"). The only engine touch is a small read hook where `_fal_shrunk` and the gate readers ask for a peers prior (PR D, money-gated).

## 8. Kill switch and consent

- **Per install**: shown in the first-run wizard as one switch, **ON by default**, with the plain explanation of what leaves the computer and what never does, and a "Show me what would be sent" button. One tap turns it off. Two sub-switches in Settings: "Share" and "Use what others share" (symmetric by default; the two are linked so the app stays mutual, but either can be turned off alone). Default ON follows Pete's mutual-sharing decision; D5 records the consent wording and the privacy trade-off.
- **Central**: `MANIFEST.json` carries `disabled: true` and a message; installs check on each pull and drop all peer data from every calculation (own-only) with a plain notice. Importing a revoked signer key does the same for that peer.
- **Fail closed**: any error in export or import means "share nothing" and "use nothing", logged in one plain line. The kill switch is read by `shared_flag(strict=True)` style, a malformed value reads as OFF (existing convention for money switches).
### 8.1 "What I gave / What I got" screen

A read-only Settings page on every install (Combo Hub), in plain English with counts only:
- **Gave:** last upload time; records sent this week by kind (evidence cells, calibration rows, replay tables); the most recent file shown exactly as sent; "Stop sharing" button.
- **Got:** last pull time; which peers (shown as "Peer 1", not names); records used, records held back and why ("looked different from yours", "newer version", "too little data"); how much of each decision's evidence is borrowed ("own 34 days, peers +21 days"); "Stop using shared numbers" button.
- Both lists come from the same local log the exporter and importer write (`evidence_log` table), so the screen can never show something different from what moved.

- A "Forget what I shared" request is possible for A only by history rewrite; this is the reason for the private-first start.

## 9. Legal, terms and regulatory flags for Pete (not legal advice)

1. **Kalshi terms of service and API terms.** Check whether they allow (a) automated trading by users on their own accounts (the product's API exists for it, but read the current terms), (b) redistribution of Kalshi market data. Recorder ticks are Kalshi market data; redistributing them, even to one friend, may be restricted. Mitigation: share the minimum (aggregates first, ticks only after reading the terms; public ESPN fields are also third-party terms, which is a similar check).
2. **Giving trading advice or running a trading service.** Setting up a friend's automated trading, and especially pooling signals, can look like investment advice or operating a managed account in some jurisdictions. Mitigation: the friend runs it himself, holds his own key, sets his own limits, and nothing is sent that instructs trades. Shared numbers are information, not recommendations. Do not charge for it or take a share of results without legal advice. Do not hold or ever see his key.
3. **Event contract regulation.** Kalshi is a US-regulated exchange; availability, limits and taxes depend on the friend's state and age. The setup guide must say the friend confirms he is eligible. Possible tax reporting of gains is his responsibility (the planner does not give tax advice).
4. **Gambling-like risk and liability.** Fully automatic trading that is ON by default carries the biggest exposure. Mitigate with small outer limits, a plain-English acknowledgement tick, Pause one tap away, and no promise of profit (see decisions D2, D3). Consider whether the software license or a short written disclaimer should say it is provided as is.
5. **Privacy law.** The aggregate data contains no personal data by design, but an install id could be personal data in some regimes; keep it random and rotating, and document it.
6. **Public repo warning.** Hard rule 1 means a mistake in what goes to a public location is permanent. Hence the private-first transport and the allowlist tests.

## 10. Build list (phased PRs)

Money-gate Y means the PR can change what is bought or sold, and gets an Opus money review, a default-safe switch and a kill switch. All earlier PRs are read-only or UI only.

| Phase | PR | Scope | Files | Money gate |
|---|---|---|---|---|
| 0 | A. Friend first-run wizard | Guided connect in Combo Watcher: key file + ID, plain-English limits pre-filled small, risk tick, Pause tour, and the sharing opt-in screen (switch defaulted ON with explanation, preview button, one-tap off; the switch only stores the choice until PRs B to D exist). Limits only write the existing full-auto limit settings; the full-auto "on by default" write is in PR A2 | `watcher/setup_wizard.py`, `watcher/install_mac.sh`, `Combo-Watcher.zip`, wizard JS/CSS, tests | N (only writes existing limits; no new order code). The default-on question is decision D2 |
| 0 | A2. Full auto on for the friend profile | One flag, set only by the wizard after the tick, that turns full auto on with the overridden-gate record (`gate: "overridden"`), at the autopilot's lowest size level first | `nfl_combo_planner.py` (`fa_set` caller, small), test | **Y** (turns on automatic buying; Opus review, Pete's explicit opt-in per rule 2 and a documented override of rule 6 for this profile) |
| 1 | B. Evidence exporter | Allowlist, small-cell suppression, local preview, signing; writes a local file only. Nothing leaves the Mac yet | new `tools/evidence_export.py`, `tests/suite/t_evidence_export.py` | N |
| 1 | C. Evidence importer + quarantine | Verifies signatures and schema, z-test quarantine, stores peer cells in a new table; read-only report "own versus peers" | new `tools/evidence_import.py`, report, tests | N |
| 1 | C2. Seed bundle and bootstrap | Pete's install exports a signed `bootstrap.json` (pooled priors, calibration tables, selection/exit evidence, replay tables); a new install's importer seeds its cells (section 4.1) with weight capped; shows the wizard line | new `tools/evidence_bootstrap.py`, tests (fresh install equals prior; local data overtakes at the stated rate; tampered seed ignored) | N |
| 1 | C3. Continuous contribution | Timer in the watcher that exports evidence cells, outcomes and public-market recorder tick tables on the cadence above (own thread, no money locks); needs B and C | `watcher/evidence_sync.py` (shared with D), tests | N |
| 2 | D. Transport A | Private shared repo, CI validator, key allowlist, timer in the watcher to push own file and pull peers; kill switch via MANIFEST | new `watcher/evidence_sync.py`, repo workflow, tests | N (no order path touched) |
| 2 | E. Calibration pooling | Pooled decile tables for each model; one ECE line with and without peers | `tools/ece_all.py` extension | N |
| 2 | F. Recorder tick exchange | Compressed tick files over Tailscale (C) or a release asset, only after the Kalshi data-terms check (decision D6) | new `tools/ticks_pack.py` | N |
| 2 | I. Scheduled analysis job | Nightly and weekly runner on the analyst install: runs the existing read-only tools over the pool, builds and signs the analysis pack, writes `valid_until` and `pool_hash`; plus a reproduce-and-compare command | new `tools/pool_analyze.py`, launchd/cron entry, tests | N (read-only; produces files) |
| 2 | J. Pack consumer (display only) | Verify and store packs, show them next to each gate and on the Got screen, stale/fallback behaviour; nothing consumes yet | new `tools/evidence_pack.py`, `watcher/spa/shared.js` | N |
| 3 | G. Peers prior in gates | `_fal_shrunk` and gate readers accept the peers prior with the caps in section 4; tightening-first; own minimums unchanged | `nfl_combo_planner.py` (gate section), mutation tests, frozen gate tests | **Y** (can change what gates pass; Opus review; ship OFF with the evidence line visible first, then graduate on evidence) |
| 2 | D2. Gave / Got screen | Read-only Combo Hub page backed by the local `evidence_log`; Stop buttons | `watcher/spa/shared.js`, one read endpoint, tests | N |
| 3 | H. Heterogeneity guard + proof board lines | Between-install variance, auto-lowering peer weight, "own N days, peers +M days" on the proof board | `tools/proof_board.py` | N |

| 3 | K. Auto modes consume the pack, behind graduated shares | One PR per consumer, each shipped OFF then at the 10% share: (1) posterior priors, (2) skip lists, (3) exit-timing evidence, (4) graduated share ramp. Stricter-only first; per-feature kill switch; local holdout must agree | `nfl_combo_planner.py` (gate readers, one region per PR), mutation tests, frozen gate tests | **Y each** (Opus money review, default-safe, fail-closed, outer limits untouched) |

Order (contribution first, analysis second, consumption last): A, A2 (friend can start), then B, C, C2, C3 and D (contribution), then I, J, E, F, H (analysis and display), and only then G and K; G and K only after at least a month of exchanged data shows the peer cells agree with own (heterogeneity near 0).

## 11. Decisions for Pete

See `docs/design/pete_decisions_friend_and_sharing.md` (outer limits D1, full-auto-by-default versus hard rule 6 D2, risk tick D3, sharing default D5).
