#!/usr/bin/env python3
"""Is the Mac that runs Combo Hub reachable right now? (issue #1165)

Run it from any machine on the same Tailscale network (the dev Mac, a laptop). It only asks the hub's public page
for an answer, so it needs no key and sends nothing but a plain GET. Exit 0 = answered, 1 = did not.

  python3 tools/check_air_reachable.py http://<mac-tailscale-name>:8765          # one check
  python3 tools/check_air_reachable.py http://<mac-tailscale-name>:8765 --watch   # every 60 s, prints when it goes down/up

When it says unreachable the usual causes are: the Mac is asleep (System Settings > Battery > prevent automatic
sleeping when the display is off), it dropped off Tailscale, or the watcher is not running. The watcher itself logs
"heartbeat: ..." lines (a gap line says the Mac slept for about N min), so the log tells the same story afterwards.

Off-machine alert (issue #1165, part 2). The Air cannot tell you it is asleep, so something else must watch it. Run this from the
dev Mac (or any always-on machine on the tailnet) on a schedule, e.g. a launchd job every 5 minutes:

  python3 tools/check_air_reachable.py http://<mac-tailscale-name>:8765 --state ~/.air_state.json --notify-macos

--state remembers the last answer in a small file, so you hear ONCE when it goes down (after --fails misses in a row, default 3) and
once when it is back, not every run. --notify-macos shows a normal Mac notification on the machine running the check. --ntfy-env NAME
also sends the message to the ntfy topic held in environment variable NAME (a topic you choose and subscribe to; it is never put on
the command line, in the state file or in the repo). No new account or key is needed for either. Exit code 0/1 as before.
Standard library only; the address is yours to pass in, nothing else is stored.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request


def reachable(url, timeout=5.0):
    """(True, seconds) when the address answers with any HTTP status (even 403: the hub is up), else (False, reason)."""
    t0 = time.time()
    try:
        urllib.request.urlopen(url, timeout=timeout).close()
    except urllib.error.HTTPError:
        pass                                     # an answer of any kind means the Mac and the hub are alive
    except (urllib.error.URLError, OSError, ValueError) as err:
        return False, type(getattr(err, "reason", err)).__name__
    return True, round(time.time() - t0, 2)


def step(state, ok, now, fails_needed=3):
    """Pure: fold one check into the saved state. Returns (new_state, message or None). A message is produced only on the
    transition: down after `fails_needed` misses in a row, or back up after a reported outage."""
    st = {"misses": int(state.get("misses", 0)), "down_since": state.get("down_since"), "alerted": bool(state.get("alerted"))}
    if ok:
        msg = None
        if st["alerted"]:
            mins = int((now - (st["down_since"] or now)) / 60)
            msg = f"Combo Hub on the Air is back after about {mins} min."
        return {"misses": 0, "down_since": None, "alerted": False}, msg
    st["misses"] += 1
    if st["down_since"] is None:
        st["down_since"] = now
    msg = None
    if st["misses"] >= fails_needed and not st["alerted"]:
        st["alerted"] = True
        msg = "Combo Hub on the Air is not answering. See docs/AIR_RUNBOOK.md (asleep? off Tailscale? watcher stopped?)."
    return st, msg


def load_state(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(path, st):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f)
        os.replace(tmp, path)
    except OSError as err:
        print(f"could not save the state file ({type(err).__name__}); the next run will not remember this answer", file=sys.stderr)


def notify(msg, macos=False, ntfy_env=None):
    """Best effort, never raises. Only the plain message text is sent (no address, no key)."""
    if macos:
        try:
            subprocess.run(["osascript", "-e", 'on run argv\ndisplay notification (item 1 of argv) with title "Combo Hub"\nend run', msg],
                           timeout=10, check=False)
        except Exception:
            pass
    topic = os.environ.get(ntfy_env or "") if ntfy_env else None
    if topic:
        try:
            req = urllib.request.Request("https://ntfy.sh/" + topic, data=msg.encode("utf-8"), headers={"Title": "Combo Hub", "Priority": "high"})
            urllib.request.urlopen(req, timeout=10).close()
        except Exception:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("url")
    ap.add_argument("--watch", action="store_true", help="keep checking every 60 seconds and say when it changes")
    ap.add_argument("--state", help="file that remembers the last answer; alert only when it changes (for scheduled runs)")
    ap.add_argument("--fails", type=int, default=3, help="misses in a row before the down alert (default 3)")
    ap.add_argument("--notify-macos", action="store_true", help="show a Mac notification on a change")
    ap.add_argument("--ntfy-env", help="name of an environment variable holding your ntfy topic; also send the alert there")
    args = ap.parse_args(argv)
    if not args.url.startswith(("http://", "https://")):
        print("give the full address, starting with http:// or https://")
        return 2
    ok, info = reachable(args.url)
    print(f"reachable ({info}s)" if ok else f"UNREACHABLE ({info})")
    if args.state:
        args.state = os.path.expanduser(args.state)      # launchd leaves "~" literal, so the save would silently fail
        if args.watch:
            print("--state and --watch were both given; --watch is ignored (--state is for scheduled single checks)", file=sys.stderr)
        st, msg = step(load_state(args.state), ok, time.time(), max(1, args.fails))
        save_state(args.state, st)
        if msg:
            print(msg)
            notify(msg, args.notify_macos, args.ntfy_env)
        return 0 if ok else 1
    if not args.watch:
        return 0 if ok else 1
    down_since = None if ok else time.time()
    while True:
        time.sleep(60)
        ok, info = reachable(args.url)
        if not ok and down_since is None:
            down_since = time.time()
            print(time.strftime("%H:%M:%S"), f"went unreachable ({info})")
        elif ok and down_since is not None:
            print(time.strftime("%H:%M:%S"), f"back after about {int((time.time() - down_since) / 60)} min")
            down_since = None


if __name__ == "__main__":
    sys.exit(main())
