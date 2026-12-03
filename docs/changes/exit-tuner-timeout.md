# The exit tuner finishes on time, and negative dollars read "-$0.20"

**Section:** Selling (smart sell's weekly self-tuning, the knob stepper) and Autopilot's "What I learned this week" text.

Touches the knob stepper (money gate): Opus review required before merge. No gate, bar, evidence rule or limit changed.

## The exit tuner ran out of time

Pete's Full auto card said the exit tuner was stuck: its last run ran out of time and it had not finished since Dec 1.

**Why.** The weekly run replays smart sell over the last 60 days of settled bets, once for every trial setting. Almost all
of its time went into the judging replay, not into reading the bets: for every recorded price, every bet and every trial
setting it looked up the same fixed facts again (which sport a ticker belongs to, how far through the game a score line
says it is, how much a pick's sport swings). On a big pile of bets that is millions of repeated lookups, so the 60 second
clock (60, 120, 240, 480 s over retries) ran out before the tuner could step.

**Fix (same evidence, same gates).** Those facts are now worked out once and reused (`_sl_played` remembers its answers,
a ticker's sport and swing weight are looked up once per bet, not once per price), and the recorded prices are read once
per game (`_tick_cache`, capped at 400,000 prices in memory) instead of once per bet. The answers are identical, so the
tuner judges exactly the same evidence and every bar stays where it was. A synthetic 40-bet fixture needed about 1,060,000
sport lookups before and about 6,000 now.

**Still fails closed.** A run that runs out of time still takes no step, saves why, and tries again after a day with a
longer clock, as before.

## The health message

The card still says "stuck" only after the problem has lasted a day and a half, and it clears by itself as soon as a
run finishes. The reason now says which stage ran out of time ("reading the settled bets" or "judging the settled bets").
The "it last finished" date now means the last time a weekly run really finished (`_done_at`), not the day the monitor
first noticed the problem.

## Negative dollars

A negative amount in the learning text printed as "$-0.20" (for example "no extra bar to $-0.20"). All the learning and
autopilot sentences that print a gain, a net or an expected-dollar bar now use one helper, `usd_signed`, which writes
"-$0.20" (and "+$0.10" where a plus is wanted). The changes are wording only.

## Tests

`t_exit_tuner_timeout.py` (a real `knob_tune` over a large fixture; counts the repeated lookups, so it fails on the old
code; cached reads equal plain reads; a cut-short run takes no step; the health card flags, names the stage and clears),
`t_signed_dollars.py` (the helper, every dial level's text, and a scan of the engine source for the old "$-" form).

One shared helper, `usd_signed`, now writes every signed dollar amount in the autopilot and learning text. Sentences where the verb already carries the sign ("lost", "would have lost") show the plain size, so they never read "lost -$5.00".
