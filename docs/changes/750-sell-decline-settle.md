# Declined sales: reasons, batching, and what holding really paid (issues #750, #751, #752, #735)

**Section:** Selling (record only)

Smart Sell now keeps an honest record of the sales it turned down, and after the game is over writes down what holding
actually paid compared with the offer it declined. This answers "was declining right?" with a real dollar number per
league and per reason. **It only records and shows. No sell decision, threshold, timing or cap changes, nothing is
bought or sold, and nothing that trades reads any of it.** The sale bar stays record-only and `HEDGE_RAISE_LIVE` stays
False. `combo_sell_declined.json` stays record-only too.

**Reason tags (#750).** Every declined offer gets a tag from `sell_decline_tag` (a list, `DECL_TAGS`, of words found in
the skip's own text). Only three tags are a real "no", where Smart Sell saw an offer and judged it not worth taking:
`below_cost` (under what you paid), `below_line` (under the Smart Sell line) and `no_rule` (no sell rule fired). Pauses
are tagged but never counted as a "no": `daily_cap`, `too_small` (under one contract), `retry_guard` (below 97% of the
first offer), `estimate_only` (the real offer was not asked), `manual_tap`, `unreadable`, `gone`, `waiting`. Words nobody
listed are `other` and never real.

**One real bug fixed (#751).** In the single-bet hold branch of `smart_sell_singles` the offer maths for the log now sits
inside a try/except, so a bad number in a record-only log can never skip a bet's sale check. The note also now carries
the contracts (`pays`), which settling needs.

**Batched, locked writes (#752).** `sell_declined_note` no longer rewrites the whole file for every decline. The
once-per-gap check and the mark are made under one lock (`SELLDEC["lock"]`), declines wait in a bounded list
(`SELLDEC["buf"]`, 500 at most) and `sell_declined_flush` writes them all in one file pass and one history transaction at
most every 30 seconds (`flush_gap`). A saved file that can't be read is still never rewritten (the #665 pattern).

**What holding paid.** New history table `sell_decline` (ts, ticker, side, kind, league, tag, real, offer, cost, pays,
frac, chance, mins_left, lead, why, outcome, held_payout, delta, done). It is kept 90 days and 20,000 rows.
`sell_decline_settle` runs at the end of `sale_outcomes` (its existing 10-minute pass; no new loop): for each unsettled
row older than 10 minutes and under 60 days it reads Kalshi's public `/markets` results (up to 200 markets, 50 a call,
no key) and writes `outcome` (won, lost, void), `held_payout` (pays x the share still held, only if the side won) and
`delta` = held_payout minus the declined offer. Above 0 means declining was right. A failed read just waits for the next
pass; void markets get no dollars.

**Shown.** `analytics()["sell_declined"]` now carries `summary` (`sell_declined_summary`): real declines, how many
finished, how many times waiting was right, total offered vs total held paid, the net, a list per league and per reason,
how many pauses were left out, and one plain sentence (`words`). The Smart Sell card on the profit scoreboard shows it
(`pbDecl` in `watcher/spa/scoreboard.js`) under the sale bar, as "Offers Smart Sell turned down (record only)". Only real
declines that have finished are scored.

**Looking at it from the dev Mac.** `tools/read_prod_logs.py --source db --table sell_decline --since <unix>` (or
`--sql "select league, tag, count(*), sum(delta) from sell_decline where real=1 group by 1,2"`). No code change needed.

**Never touches:** any sell, hedge or buy decision, a threshold, a timing, Pause, caps, rule 8, the knobs, or any
settings or learning file. The new functions are only called by `log_decision`, `smart_sell_singles` (recording),
`sale_outcomes` (settling) and `analytics`; the source-scan test fails if a decision function mentions them.

Tests: `t_selldecline.py` (reason tags, batching and its bound, the dedupe under 30 threads, #751's try, settling won,
lost, void and a NO bet, a second pass changing nothing, a failed read, the summary numbers and words, and the
record-only source scan).

ROADMAP: none
