#!/usr/bin/env python3
"""Is the Mac that runs Combo Hub reachable right now? (issue #1165)

Run it from any machine on the same Tailscale network (the dev Mac, a laptop). It only asks the hub's public page
for an answer, so it needs no key and sends nothing but a plain GET. Exit 0 = answered, 1 = did not.

  python3 tools/check_air_reachable.py http://<mac-tailscale-name>:8765          # one check
  python3 tools/check_air_reachable.py http://<mac-tailscale-name>:8765 --watch   # every 60 s, prints when it goes down/up

When it says unreachable the usual causes are: the Mac is asleep (System Settings > Battery > prevent automatic
sleeping when the display is off), it dropped off Tailscale, or the watcher is not running. The watcher itself logs
"heartbeat: ..." lines (a gap line says the Mac slept for about N min), so the log tells the same story afterwards.
Standard library only; the address is yours to pass in, nothing is stored.
"""
import argparse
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("url")
    ap.add_argument("--watch", action="store_true", help="keep checking every 60 seconds and say when it changes")
    args = ap.parse_args(argv)
    if not args.url.startswith(("http://", "https://")):
        print("give the full address, starting with http:// or https://")
        return 2
    ok, info = reachable(args.url)
    print(f"reachable ({info}s)" if ok else f"UNREACHABLE ({info})")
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
