# 15-minute commodity window log (measure only)

**Section:** Fair prices and data (record-only). Places no order, holds no stake, reads no account, needs no key, and nothing decides
from it. No dollar amounts anywhere in this note or in the report. It can become a live feature only later, through the shared evidence
gate (the same bar the chooser and the other learning features pass) and only after an Opus review of the money path.

**The idea being measured.** Kalshi lists a 15-minute up/down market for several commodities. Pete's observation: one side drifts to about
20 cents mid-window. If that is real, buying there and leaving a resting sell a few cents higher could collect small returns without
holding to the end. This change only records the markets and reports what a rule like that WOULD have returned, after Kalshi's fee and
the spread. It buys and sells nothing.

**What Kalshi has (read from the public API, 8 December 2026).** One window per series at a time, a new one every 15 minutes (cadence
`fifteen_min`, category Commodities). YES means "up" (`strike_type` greater_or_equal; `floor_strike` is the window-start price,
`expiration_value` the final one). Fee type `quadratic`, multiplier 1 on every series: taker fee 0.07 x p x (1 - p) per contract, and a
resting (maker) order pays no fee on this fee type. Tick: `tapered_deci_cent` on gold, silver and WTI; `linear_cent` on the rest.

| Series | Commodity | Tick | Open now |
|---|---|---|---|
| `KXGOLD15M` | Gold | tapered_deci_cent | yes |
| `KXSILVER15M` | Silver | tapered_deci_cent | yes |
| `KXWTI15M` | WTI oil | tapered_deci_cent | yes |
| `KXBRENT15M` | Brent oil | linear_cent | yes |
| `KXNATGAS15M` | Natural gas | linear_cent | yes |
| `KXCOPPER15M` | Copper | linear_cent | yes |
| `KXPLATINUM15M` | Platinum | linear_cent | yes |
| `KXPALLADIUM15M` | Palladium | linear_cent | yes |
| `KXCOFFEE15M` | Coffee | not listed | series exists, no market open (not recorded until one opens) |

Looked for and not found: corn and other grains, sugar, cocoa, a hogs or cattle 15-minute series. Discovery is generic, so any new
`fifteen_min` Commodities series is picked up within an hour with no code change.

**How it records.** `c15_discover` reads `/series?category=Commodities` at most hourly and keeps every `fifteen_min` series (falls back to
the seed list in `C15["seed"]` when the read fails). `c15_run` (called every 15 s by the watcher thread `c15shadow`, `c15_shadow_loop`)
reads each series' one open market through the shared `fetch_series_raw` (fails fast on a 429, no pause held), at most once per 15 s per
series, and `c15_write` stores one row per open window in table `c15_snap`: best yes bid and ask, no bid and ask, last price, volume,
strike, seconds into the window (`tin`) and seconds to close (`tleft`). A crossed book, a closed or not-yet-open window or a priceless
market writes nothing. `c15_resolve` (every 10 minutes, one batched read) copies Kalshi's result into `c15_result` (1 = up, 0 = down; a
window never settled after 3 days is marked -1 and ignored). Every failure is swallowed; no history file means no request at all; a
refused read rests the recorder 1, 2, 4 ... up to 5 minutes. It skips its pass while the account-read cooldown (`shadow_cooling`) is
active and waits the shared random 0 to 5 s (`shadow_jitter`) once per pass, with no lock held. Rows older than 21 days are pruned and
the table is capped at 800,000 rows (about 46,000 rows a day with 8 series, so the cap bites near 17 days). **Kill switch
`commodity15_shadow`, default ON**, also read from the shared settings file. Listed in `FAL_NOT_WIRED` ("15-minute commodity practice
run"), deliberately NOT in `AP_REG`.

**Rate budget.** 8 series x one small request per 15 s is about 32 requests a minute of public market reads, plus one discovery an hour
and one batched resolve read every 10 minutes. It backs off on the account-read cooldown like the other shadows.

**The report.** `python3 tools/commodity15_report.py --db <copy of combo_history.db>` (repeat `--db` to add the backfill file; read-only, no
network, cents per contract only, never a balance). RESULT lines per series and pooled: counts, price path by minute of the window, how
often each side touches 15, 20, 25 and 30 cents in minutes 4 to 11, and the strategy grid. Method, fixed in advance: enter at the ASK of the
first snapshot in minutes 4 to 11 where a side's ask is between 5 cents and the threshold (nothing from a later snapshot is used); a
resting sell at +3, +5, +8, +10 or +15 cents fills only if a LATER snapshot's bid reaches it; a sell that never fills is held to settlement
(counted, not dropped); the entry pays the taker fee and the resting sell pays none (a second column also charges a taker fee on the
exit, the worst case). "Always buy at 20 cents" is compared with the settlement base rate to say whether 20 cents is fairly priced
(`RESULT calib`). The interval is a bootstrap that resamples whole Eastern-time days (windows within a day are correlated), with a
70/30 train and holdout split by day. Only the one pre-registered cell (pooled, either side, 20 cents, sell +5) gets a verdict:
COLLECTING under 30 settled days, PROVE (low end above 0 and a positive holdout), KILL, INCONCLUSIVE. Everything else, including the
per-series ranking and the best-cell lines, is EXPLORATORY: with this many cells a best one picked after looking is not evidence.

**First backfill (labelled coarse).** `tools/commodity15_backfill.py` reads Kalshi's public settled history and one-minute candlesticks
(public GETs only, an allowlist of three paths, cached, spaced out) into the same two tables. The candles carry only each minute's
CLOSING bid, ask and last, so the path has 15 points a window instead of about 60 and a fill that happened inside a minute is missed. That
is conservative for the entry and the exit, so it understates how often the thing happens; it is a first look, never a verdict. The
15-second live recorder is the real test.

**Not changed.** No order, sizing, cap, buying or selling code, no account read, no web-app file. The engine outside the block never
mentions the tables; the watcher outside its loop never mentions them.

**Tests.** `t_commodity15_shadow.py`: discovery parsing, exact row shape and skipped markets, writes, cap and age prune, kill switch,
the per-series 15 s clock, the cooldown skip, failure rest, the settlement join (1, 0, void, never twice), isolation (no order, account
or dollar words), the real watcher loop on a fake clock, the report maths (fee exact, entry rule, no look-ahead, missed fill held, NO side,
day bootstrap, holdout, verdicts), report lines end to end and read-only, the backfill allowlist and candle rows, and the engine and
backfill tables matching column for column.
