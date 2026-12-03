# Kalshi asked us to slow down: one shared cooldown, and standing orders look again sooner

**Section:** Kalshi account reads / Standing orders. Touches the order posting path (money): Opus review required before merge.

## What was wrong

The app reads Kalshi's account with four requests in a row (fills, settlements, positions, balance). When Kalshi
answered "slow down" (HTTP 429) on the last one, the read failed, and a failed read was not remembered. Every part of
the app that wanted account numbers (the hub, the web app, panel sizing, spending-cap checks, Live, positions) then sent
the whole burst again straight away, which kept Kalshi throttling us. When the standing-orders spending check hit this,
it posted nothing ("none posted until it can be") and did not look again until the next 10-minute round.

Selling was not stopped by the guard read, but the live loop that drives auto cash-out would have been: its account
read was a background-style read, so during the cooldown it failed fast and the loop worked from a stale plan (or, behind
a web-app read, waited up to 45 seconds for the shared-read lock). That is fixed below.

## What changed

- **One shared cooldown.** When a read still fails with a 429 after its quick retries, the whole app stops sending
  background account reads for a while: 5 seconds, doubling on repeats, never more than 60 seconds in total (jitter
  included), with Kalshi's own Retry-After honoured up to that 60. During the cooldown those reads answer instantly
  "Kalshi asked us to slow down, showing what's saved" without touching Kalshi. A good read ends the cooldown. It runs
  on the monotonic clock (`time.monotonic`), so a wall clock set back an hour cannot stretch it, and any remaining wait
  is clamped to 75 seconds as a last defence.
- **Callers share one read.** Background callers asking at the same moment wait for one read and share its answer
  instead of each sending their own burst.
- **Selling and auto cash-out are never delayed.** The fresh read in front of a sale or a hedge (max age 0) ignores
  both the cooldown and the shared-read lock and still fails closed if Kalshi says no. So does the live loop's own
  account read while auto cash-out is on and the machine can trade (`sell_read_urgent`): it goes out during a cooldown
  and never queues behind another read. With auto cash-out off it behaves like any background read. A 429 on one of
  these urgent reads still starts the cooldown, so background callers slow down.
- **One cooldown for the watcher's two engine copies.** The watcher loads the engine twice (the live loop and the
  shadow/standing orders), both reading Kalshi straight from this machine. They now share one cooldown record and one
  read lock (`share_account_cooldown`), so a 429 seen by either slows both. The account cache stays per copy. The web
  app is another process; its reads go through the hub into the watcher's live-loop copy, so it is covered by the live-loop copy's cooldown, not a copy of its own. If the hub does not answer, the web app reads Kalshi directly and that read is outside the shared cooldown (see r160-kalshi-nits.md for the shorter hub wait that makes this rare).
- **Standing orders retry after the backoff.** A failed spending check now schedules one more look for when the
  cooldown ends (plus jitter), up to 5 tries, then it gives up until the next 10-minute round; the watcher runs it
  between rounds. The retry runs exactly the same `maker_pass` and the same spending check: if it fails again, nothing
  is posted. The retry clock is monotonic too, and with standing orders off the pending retry is dropped (nothing is
  spent either way).

## What did not change

What gets bought or sold, sizes, prices, caps, Pause, the Pi never trading and rule 8 (an unclear order is never
retried). The spending cap still fails closed (`CapUnknown`) when the last good read is too old. No safety gate was
loosened; the new code only sends fewer requests and looks again sooner at a check that still has to pass.

Tests: `t_kalshi_ratelimit.py` (fake Kalshi that answers 429: cooldown and Retry-After, zero requests during it, shared
read, guard read still goes, cap check fails closed, standing orders post nothing on a failed check and retry after the
cooldown); `t_read_retry.py` clears the cooldown between cases.
`t_kalshi_ratelimit_paths.py` (the real paths: 10 background reads after a 429 send 0 requests, where develop sent 30;
6 simultaneous callers send 4, develop 24; the live loop's read for auto cash-out ignores the cooldown and the lock and
its 429 still starts the cooldown; the watcher's `quick_rounds` / `maker_retry_round` run the retry after the backoff, at
most 5 times, then give up; a wall clock set back an hour does not extend the cooldown; the two engine copies share it).
