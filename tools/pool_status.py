#!/usr/bin/env python3
"""Read-only status of the nightly shared-pool analysis (docs/SHARED_POOL.md). Run it on the analysis host:

  python3 tools/pool_status.py [--home ~/combowatch]

Reports when the last run was, how many installs it saw, how many cells it produced and how many of those are agreed losing, plus the pack in use
(built, expires). It only READS two small files under <home>/combo_sharedpool (`analysis_state.json`, `pack.json`), never through a link, and writes
nothing. Counts, days and plain words only: no pseudonyms, no balances, keys, stakes or identity. RESULT lines: `pool_analysis_last`, `pool_pack_in_use`.
"""
import argparse, json, os, stat, sys, time

WHY = {"ok", "switch off", "sharing off", "not the host", "backup copy", "no analysis tool", "no analyst key", "no pool", "already running", "pool busy",
       "timed out", "tool failed", "error", "not due"}


def read_json(path, limit=1_000_000):
    """The parsed JSON object of a regular file of at most `limit` bytes (never through a link), else None."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            v = json.loads(f.read(limit + 1).decode("utf-8"))
        return v if isinstance(v, dict) else None
    except Exception:
        return None
    finally:
        os.close(fd)


def count(v, hi=10 ** 9):
    return int(v) if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi else None


def when(ts, now):
    if not isinstance(ts, (int, float)) or isinstance(ts, bool) or not 1e9 <= ts <= 4e9:
        return "never"
    age = max(0, now - ts)
    return "%s UTC (%.1f hours ago)" % (time.strftime("%Y-%m-%d %H:%M", time.gmtime(ts)), age / 3600)


def report(home, now=None):
    """The list of lines to print. Pure apart from the two reads."""
    now = now or time.time()
    d = os.path.join(os.path.expanduser(home), "combo_sharedpool")
    st, pk = read_json(os.path.join(d, "analysis_state.json")), read_json(os.path.join(d, "pack.json"))
    out = []
    if st is None:
        out.append("RESULT pool_analysis_last never_ran (no analysis_state.json: this computer has not run the nightly analysis)")
    else:
        why = st.get("last_why") if st.get("last_why") in WHY else "unknown"
        out.append("RESULT pool_analysis_last ok_at=%s installs_seen=%s cells_produced=%s losing_agreed=%s files_ignored=%s pending_approval=%s pushed=%s last_attempt=%s last_result=%s tries_that_day=%s" % (
            when(st.get("ok_at"), now).replace(" ", "_"), count(st.get("installs")), count(st.get("cells")), count(st.get("losing_agreed")), count(st.get("ignored")),
            count(st.get("pending")), st.get("pushed") if isinstance(st.get("pushed"), bool) else None, when(st.get("try_at"), now).replace(" ", "_"), why.replace(" ", "_"),
            count(st.get("tries"), 100)))
    body = pk.get("body") if isinstance(pk, dict) and isinstance(pk.get("body"), dict) else None
    if body is None:
        out.append("RESULT pool_pack_in_use none")
    else:
        until = body.get("valid_until")
        cells = body.get("cells") if isinstance(body.get("cells"), list) else []
        out.append("RESULT pool_pack_in_use built=%s expires=%s expired=%s installs=%s cells=%d" % (
            when(body.get("built"), now).replace(" ", "_"), when(until, now).replace(" ", "_"),
            (now > until) if isinstance(until, (int, float)) and not isinstance(until, bool) else None, count(body.get("installs")), len(cells)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--home", default=os.environ.get("COMBOWATCH_HOME") or "~/combowatch")
    a = ap.parse_args(argv)
    for line in report(a.home):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
