# Kalshi asked us to slow down: one shared cooldown, and standing orders look again sooner

**Section:** Kalshi account reads / Standing orders. Touches the order posting path (money): Opus review required before merge.

## What was wrong

The app reads Kalshi's account with four requests in a row (fills, settlements, positions, balance). When Kalshi
answered "slow down" (HTTP 429) on the last one, the read failed, and a failed read was not remembered. Every part of
the app that wanted account numbers (the hub, the web app, panel sizing, spending-cap checks, Live, positions) then sent
the whole burst again straight away, which kept Kalshi throttling us. When the standing-orders spending check hit this,
it posted nothing ("none posted until it can be") and did not look again until the next 10-minute round.

Selling and auto cash-out were not stopped by it: they keep running, and a sell's own fresh read still fails closed
(no sale on a read that failed). What was delayed is new standing orders (buys), by up to about 10 minutes each time.

## What changed

- **One shared cooldown.** When a read still fails with a 429 after its quick retries, the whole app stops sending
  background account reads for a while: 5 seconds, doubling on repeats up to 60 seconds, a little random jitter added,
  and Kalshi's own Retry-After honoured when it is longer. During the cooldown those reads answer instantly "Kalshi
  asked us to slow down, showing what's saved" without touching Kalshi. A good read ends the cooldown.
- **Callers share one read.** Background callers asking at the same moment now wait for one read and share its answer
  instead of each sending their own burst.
- **Guard reads are never held back.** The fresh read in front of a sale or a hedge (max age 0) ignores the cooldown and
  still fails closed if Kalshi says no.
- **Standing orders retry after the backoff.** A failed spending check now schedules one more look for when the
  cooldown ends (plus jitter), up to 5 tries; the watcher runs it between rounds. The retry runs exactly the same
  `maker_pass` and the same spending check: if it fails again, nothing is posted.

## What did not change

What gets bought or sold, sizes, prices, caps, Pause, the Pi never trading and rule 8 (an unclear order is never
retried). The spending cap still fails closed (`CapUnknown`) when the last good read is too old. No safety gate was
loosened; the new code only sends fewer requests and looks again sooner at a check that still has to pass.

Tests: `t_kalshi_ratelimit.py` (fake Kalshi that answers 429: cooldown and Retry-After, zero requests during it, shared
read, guard read still goes, cap check fails closed, standing orders post nothing on a failed check and retry after the
cooldown); `t_read_retry.py` clears the cooldown between cases.
