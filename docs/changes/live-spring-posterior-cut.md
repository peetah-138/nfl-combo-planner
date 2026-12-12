# Live spring: one live win chance, a live-state loss cut, a quick sale retry

**Section:** Selling (loss cuts, failed-sale retries) and the live model

Pete's direction (2026-12-11): the engine should be nimble, "a little spring", reacting each second per game, with no fixed clocks. Three pieces, all
ON by default, each behind its own kill switch (Settings key ending `_off`, default False; killed, junk or an unreadable settings file all mean the OLD
behaviour). Switches: `live_posterior_off`, `live_cut_off`, `sell_retry_spring_off` (Settings page and the web app, shared keys).

**(a) One live win chance per pick (`live_posterior`).** The live model's chance (`_ecs_model`, calibrated like the live sellers) is blended with the
Kalshi mid of the pick's side: `p = w * model + (1 - w) * mid`. `w` starts at `LVP["w0"]` (0.50) and grows to `LVP["wmax"]` (0.85, never 1) with the
league's pooled CUT evidence (`lv_evidence`, from `chooser_live_fraction(league, "CUT")`: 0 at the day-one share, 1 on the strict gate). So the mid, the
better judge today, dominates until the model's own record earns trust. It reads memory only (a held `BOOK_DEPTH` copy no older than 15 s (`LVP["book_age"]`), two-sided,
no wider than `LIVE_SPREAD`), is cached one second (so it moves with every 5 s manage tick) and returns None for a game not in play, no book, the
kill switch, the backup copy (Pi) or any error; with no model for the bet it returns the mid with model weight 0.

**(b) Live-state loss cut (`live_cut_leg`) replaces the half-game clock for a graduated share.** `stop_loss_leg` used to refuse every cut before
`SL_DEFAULT["prog"]` (50%) of the game. Now, for a position in the chooser's CUT share (`chooser_grad_member`: a stable hash bucket; 10% from day one, up
to 50% as pooled evidence grows, everything on a league's strict gate), a cut may go early when the posterior hold value of one contract is clearly
under what a sale nets after Kalshi's fee: `p <= bid - FEE_RATE*bid*(1-bid) - edge`, with `edge = 0.02 + 0.03 * (1 - evidence)` (`live_cut_cond`).
Everything else stays: a fresh score, in play, not at a break, under 50% and far enough below the pregame chance, Pause off, the daily cap
(`chooser_grad_act_ok` with the weekly budget off: it is not a buy; includes Full auto on and not braked, i.e. the loss limit), and a model for the bet
(the mid alone never opens the clock). A cut that got there through the live rule confirms on a short run (`LVP["confirm"]`: 2 checks over 10 s, never
longer than the usual 3 over 3 minutes: `live_confirm`) because the posterior moves every tick; any other path keeps the usual confirmation. The old
clock (and the #193 early-cut rule) remain for everyone not in the share and for every unreadable input. Past the half-game mark nothing changes.
Known: on day one the shrink toward the mid makes the live cut rare (the model must sit well under the book); it loosens as evidence accumulates.

**(c) Quick sale retry.** A failed combo loss cut was retried on a fixed 5-minute clock (`LOSSCUT_CLOCK_SECS`, max 6) and a failed single sale waited
10 minutes then an hour. With the spring on: the retry waits `retry_backoff_secs(spread, n)` = 15 + 600 x spread seconds (15 to 90), doubling per
further try up to 600 s; combos allow 12 such tries (`RETRY["combo_tries"]`), and the move triggers (score, price, line) are unchanged. For singles,
`SELL_FAIL_MAX` (3 refusals in a row) still starts the wait, but it is the short one, doubling per round; after `RETRY["move_tries"]` rounds the old hour
returns; a wait ends early (at most `move_tries` times) when the bid has moved by the larger of 2c and the spread since the refusal
(`sell_backoff_left(..., bid=)`). A 429 cooldown (`acct_cooldown_left`) always holds. Kill switch off: the old constants, text and waits (still in source).

Tests: new `t_live_spring.py` (blend, rule edge, member / non-member, every switch and unreadable settings, stale / one-sided / missing book, the act-time
limits, `stop_loss_leg` wiring, short confirmation, retry backoff, move trigger, 429, caps); `t_losscutclock.py` and `t_ledgersales.py` now pin the
old waits with the retry switch off.

ROADMAP: none
