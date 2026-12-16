# Share the live loop's account read with the other engine copy (issue #1334)

**Section:** Fair prices and data (account reads, #1253 sizing balance, #1287 share between copies, #1303 merge)

Why Kalshi was slowing us down (Air logs, release 205, about an hour): 438 full balance reads went out and 78 came back "slow down"
(about 18%). The #1303 "merged into an in-flight read" counter was 0 in every block, and that is by design, not a bug: the live loop's
urgent reads are serial (about one every 10 s), the join window is `GF_SLACK` 0.5 s, so two reads never overlap; a sell-confirm read
(`max_age` 0, "fresh") never joins an urgent one. The biggest source is the live loop's own urgent read (about 357 an hour, several
requests each). Those never published an offer (#1287 offers background reads only), so the other copy (panel sizing, cap checks,
standing orders) paid for its own reads. A 429 starts the shared cooldown and silences panel sizing ("your Kalshi balance couldn't be
read, so no panel bet is sized or bought"), and a just-restarted copy has no balance at all.

What changed: the live loop's urgent read (`fetch_account(urgent=True, max_age>0)`, no `since`) now publishes its good full read through
the existing `acct_share_publish`, and panel sizing (`balance_for_sizing` via `bal_borrow_for_sizing`) tries `acct_share_borrow(BAL_TTL)`
before it sends a request, so it takes the other copy's fresh read instead of asking Kalshi. Cap checks (`cap_bets`, `max_age` 60) already
borrowed once an offer existed, so they now find one. Nothing else about the reads changed.

Safety (unchanged rules, reused): an offer is adopted only if the money generation and the cross-process money stamp are unchanged since it
began, it is younger than the borrower's own bound (sizing uses its 60 s `BAL_TTL`, never the 600 s fallback), it came from the other copy and
carries its positions memory; it keeps its original stamp (never re-stamped) and is taken back if money moves while writing. A sell-confirm
read (`max_age` 0) never publishes, nor does a failed or held-back read, nor a read that began before a money move. Pause, the daily cap,
limits and the sell side are untouched; every sell still takes its own fresh read.

Kill switch `guard_share_off` (default False = on; True, junk or unreadable settings = off, `guard_share_on()`): off means no live-loop offer
and no sizing borrow, exactly the old behaviour. Registered in all six places (CFG default, `SHARED_KEYS`, `WATCHER_SYNCED`, the engine
settings-page switch, the watcher `SYNCED` and `SET_KEYS`, `watcher/spa/settings.js`). `bal_share_off` also stops it.

Not changed (a design decision, reported): the live loop's own ~357 urgent reads an hour. Cutting them changes sell-decision freshness.

Tests: `t_guard_share.py` (switch, offer and borrow by a cap read and by sizing with one request in total, age/generation/money/sell-confirm
refusals, switch-off parity, no amounts printed, 12 mutants).

ROADMAP: none
