# Parity-lock report (issue #172)

**Section:** Research tools (measure only; next to `tools/cryptofair_report.py` and `tools/tempdead_report.py`)

`tools/parity_report.py` is an offline, hand-run command that asks one question about Kalshi's crypto and index families (BTC, ETH,
S&P 500, Nasdaq-100): do the "above" ladders (KXBTCD, KXETHD, KXINXU, KXNASDAQ100U) and the range brackets (KXBTC, KXETH, KXINX,
KXNASDAQ100) ever disagree by more than the fees, for long enough to act on? P(above K1) - P(above K2) should equal the range bracket
between them, and the brackets of one event should sum to about 1. It changes no trading code, places no order, reads no account and
never starts the app.

**Two modes.** `--record` polls the public market list every few minutes (default 300 s, never under 60 s) into a local sqlite file
outside the repo (`~/dev/research/parity/parity.sqlite`; a path inside the repo is refused), bounded by `--max-requests` (hard cap, default
400) and `--duration-min`. The market list carries best bid, best ask and the size at each, so no per-market orderbook calls are needed.
`--report` reads the file and prints the verdict; `--estimate` prints the request count and sends nothing.

**Lock kinds** (events pair when the ladder and range series share the event suffix and the same close time):

- `ladder_mono`: buy YES above a and NO above b (a < b); pays at least 100.
- `twin`: the same edge in both families (an "or above" tail, or a "below" tail); YES/NO combinations pay exactly 100.
- `bracket_diff`: YES bracket + YES above b + NO above a pays 100; the mirror (three opposite sides) pays 200.
- `range_sum`: all brackets of an event, all YES (pays 100) or all NO (pays 100 x (n - 1)).

**Money rules.** A YES leg costs the YES ask; a NO leg costs 100 minus the YES bid. Fee per leg is 100 x 0.07 x P x (1 - P) cents, on
ALL legs. gross = payoff - cost, net = gross - fees; a break is net > 0, i.e. a gross gap larger than every leg's fee. **Executable** means
every leg's market has a two-sided book (bid > 0, ask < 100) with size >= 1 on both sides; anything else is a paper break, counted apart
and never in the verdict.

**Episodes.** An episode is the first sighting of an executable break (the key was not a break in the previous round of that family).
It persisted if the same break is still there in the next consecutive round (gap <= 900 s); captured net is that next round's net if so,
and 0 if not (no look-ahead, nothing is traded on a vanished break). No usable next round (last round, a gap, the family missing) is
censored and counted. `lasted` is first to last consecutive sighting (a lower bound).

**Pre-registered.** H1: executable parity breaks (net > 0 after all leg fees) persist at least one polling interval, and trading the next
snapshot's price nets a positive amount per break on average. H2 (counter): breaks vanish inside an interval or never clear the fees.
Only H1 gets a verdict. **PROVE** = >= 14 observed UTC days (a day needs >= 12 rounds) AND >= 50 episodes AND >= 30 persisted AND the 5th
percentile of the whole-day bootstrap (seeded) of mean captured net cents > 0. **KILL** = >= 14 days AND >= 200 rounds AND fewer than 5
persisted episodes. Everything else, and any incomplete recording, is INCONCLUSIVE. Episodes are clustered by UTC day. Counts and cents
only, no dollars. The last line is a paste-able `RESULT: parity verdict=... episodes=... persisted=... days=... rounds=...
mean_captured_net_c=... p5_c=... p95_c=... median_lasted_s=... paper_sightings=... complete=yes|no`.

**Daily-max is not measured.** No open daily-max series exists on Kalshi's public list for these families, so the "ladder versus
daily-max" comparison in the issue is out of scope here; only the ladder, bracket and twin-edge identities are tested.

**Gate for any later live use** (a decision for Pete, never acted on here): the PROVE thresholds above plus Pete's explicit go-ahead; any
live step starts as a tiny smoke test only. This report changes nothing.

**Safety (copied from `cryptofair_report` and `tempdead_report`).** GET only; the allowlist is the single path
`https://api.elections.kalshi.com/trade-api/v2/markets`, re-checked on every redirect; a polite gap (0.5 s) between requests, Retry-After
honoured, doubling back-off, a hard request budget, a stop after 3 give-ups (INCOMPLETE). Data goes to a sqlite file outside the repo.
Run it by hand, never from the app loops.

**Live smoke.** One real round: 376 BTC rows (36 with a two-sided book) and 599 ETH rows (20), zero locks, as expected for efficient,
thin books.

**Tests:** `tests/suite/t_parity_report.py` (fee, strike edges, parsing, hand-worked numbers for every lock kind with all legs' fees, the
executable-book rule, episodes (persisted, not, censored, gap, family missing), bootstrap and verdict thresholds, sqlite store and the
repo-path refusal, allowlist and redirects, retry/Retry-After/budget, a full faked recording, isolation), each key rule paired with a
mutant that must be caught. No network.
