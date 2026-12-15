#!/usr/bin/env python3
"""Do the resting sells need priority tuning? Quiet-pass report (MEASURE ONLY: reads text and, optionally, a history copy read-only; changes nothing).

    python3 tools/read_prod_logs.py --source console --since 1d --limit 500 --json > console.jsonl
    python3 tools/rts_quiet_report.py --log console.jsonl [--db combo_history.db]
    python3 tools/rts_quiet_report.py --from-prod --since 1d            # same, fetching the console tail itself (read-only access)

Background: with "Rest sells on every in-play single" ON, `rts_pass` (about every 5 s, `RTS["every"]`) goes QUIET while Kalshi is rate-limiting the
account (`cooldown`), a sizing balance read is waiting (`balance_wait`) or in flight (`balance_read`), or an order or sizing read is going out
(`money_prio`). A quiet pass sends no polls, re-prices, reconcile or new asks (take-downs and the opposite-bet check still run). `rts_quiet_count`
keeps a running total per cause (`RTS_ST["quiet_by"]`, reset when the watcher restarts) and prints one console line on the 1st, 21st, 41st ... quiet pass:
    resting sells: 41 quiet passes so far (cooldown 3, money_prio 38)
This report reads those lines. Input is a plain console text file or the JSON lines of `read_prod_logs.py --json` (which carry the time `t`).
It prints counts and shares only; never an amount, a ticker or a key.

HOW TO READ IT (assumptions stated, they are rules of thumb and not measurements of lost money):
  * A line is a running total since the last watcher start; a total that goes down is a restart. A run's quiet passes = its last total, which can
    lag the true count by up to 19 (a line is only printed every 20th).
  * Quiet share of passes = quiet passes per hour / 720 (one pass each 5 s, the loop's own wait, ignoring pass time). With the switch OFF there are
    no quiet passes, so a share is only a floor when the switch was off part of the time. It needs times (JSON input); plain text gives counts only.
  * VERDICT: NO DATA (no log lines at all), RARE (no quiet line in a log that had other lines, or share <= 5%: nothing to tune), WATCH (5-25%),
    TUNE PRIORITY (share > 25% and money_prio is over half of the quiet passes: the money path is starving the resting sells), RATE LIMIT
    (share > 25% but mostly cooldown / balance waits: Kalshi's own limit is the cause, priority tuning would not help).
    Counts alone (no times) can say only RARE / WATCH-by-cause, never TUNE PRIORITY. Under 6 timed hours the verdict says PROVISIONAL.
  * It cannot see how many placements were actually lost; `resting_sell_log` (placed / fill / cancel) is printed beside it, from --db, for context.
"""
import argparse
import json
import os
import re
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LINE = re.compile(r"resting sells: (\d+) quiet passes so far \(([^)]*)\)")
CAUSES = ("cooldown", "balance_wait", "balance_read", "money_prio")
PASSES_PER_HOUR = 3600.0 / 5.0
RARE_SHARE, TUNE_SHARE, TUNE_MONEY = 0.05, 0.25, 0.5
MIN_HOURS = 6.0              # under this many timed hours a rate is called provisional


def parse_lines(lines):
    """[(t or None, total, {cause: n})] from console lines (plain text, or JSON objects with t/text); also returns how many non-empty lines were read."""
    snaps, seen = [], 0
    for raw in lines:
        raw = raw.strip()
        if not raw:
            continue
        seen += 1
        t, text = None, raw
        if raw.startswith("{"):
            try:
                o = json.loads(raw)
                text = str(o.get("text", ""))
                t = o.get("t")
                t = float(t) if isinstance(t, (int, float)) else None
            except ValueError:
                pass
        m = LINE.search(text)
        if not m:
            continue
        by = {k: int(v) for k, v in re.findall(r"(\w+) (\d+)", m.group(2))}
        snaps.append((t, int(m.group(1)), by))
    return snaps, seen


def split_runs(snaps):
    """Group snapshots into watcher runs: a new run starts when the running total goes down (a restart reset the counter)."""
    runs, cur = [], []
    for s in snaps:
        if cur and s[1] < cur[-1][1]:
            runs.append(cur)
            cur = []
        cur.append(s)
    if cur:
        runs.append(cur)
    return runs


def analyse(snaps, seen):
    runs = split_runs(snaps)
    by = {c: 0 for c in CAUSES}
    total = 0
    hours = 0.0
    timed_quiet = 0
    for r in runs:
        last = r[-1]
        total += last[1]
        for c, n in last[2].items():
            by[c] = by.get(c, 0) + n
        times = [s[0] for s in r if s[0] is not None]
        if len(r) >= 2 and len(times) >= 2 and times[-1] > times[0]:
            hours += (times[-1] - times[0]) / 3600.0
            timed_quiet += r[-1][1] - r[0][1]
    rate = (timed_quiet / hours) if hours > 0 else None
    share = (rate / PASSES_PER_HOUR) if rate is not None else None
    money = (by.get("money_prio", 0) / total) if total else 0.0
    if not seen:
        v, why = "NO DATA", "no log lines were read"
    elif not snaps:
        v, why = "RARE", f"{seen} log lines read and none says quiet passes; the module has not been held back (or the switch is off)"
    elif share is None:
        v = "RARE" if total < 41 else "WATCH"
        why = "no times in the input, so only counts: " + ("under 41 quiet passes in all" if total < 41 else "re-run with --json input to get a rate")
    elif share <= RARE_SHARE:
        v, why = "RARE", f"about {share * 100:.1f}% of passes were quiet"
    elif share <= TUNE_SHARE:
        v, why = "WATCH", f"about {share * 100:.1f}% of passes were quiet"
    elif money > TUNE_MONEY:
        v, why = "TUNE PRIORITY", f"about {share * 100:.0f}% of passes were quiet and {money * 100:.0f}% of those were the money path (money_prio)"
    else:
        v, why = "RATE LIMIT", f"about {share * 100:.0f}% of passes were quiet, mostly Kalshi's rate limit / balance waits, not the money path"
    if share is not None and hours < MIN_HOURS:
        why += f" (only {hours:.1f} timed hours seen, under {MIN_HOURS:.0f}: provisional)"
    return {"verdict": v, "why": why, "runs": len(runs), "snapshots": len(snaps), "lines": seen, "quiet_total": total, "by_cause": by,
            "timed_hours": hours, "quiet_per_hour": rate, "quiet_share": share, "money_prio_share": money}


def db_context(path):
    """(placed, filled, cancelled) counts from resting_sell_log, read-only; None when unreadable or absent."""
    try:
        con = sqlite3.connect("file:%s?mode=ro" % os.path.abspath(os.path.expanduser(path)), uri=True)
    except sqlite3.Error:
        return None
    try:
        ev = dict(con.execute("select event, count(*) from resting_sell_log group by event").fetchall())
    except sqlite3.Error:
        return None
    finally:
        con.close()
    return ev.get("placed", 0), ev.get("fill", 0), ev.get("cancel", 0) + ev.get("canceled", 0)


def render(r, ctx=None):
    out = ["Resting-sell quiet passes (MEASURE ONLY)",
           f"  log lines read: {r['lines']}, quiet-pass lines: {r['snapshots']}, watcher runs seen: {r['runs']}"]
    if r["quiet_total"]:
        out.append(f"  quiet passes counted (last total of each run; can lag by up to 19 per run): {r['quiet_total']}")
        for c, n in sorted(r["by_cause"].items(), key=lambda x: -x[1]):
            if n:
                out.append(f"    {c:13s} {n:6d}  {n / r['quiet_total'] * 100:5.1f}%")
    if r["quiet_per_hour"] is not None:
        out.append(f"  rate over {r['timed_hours']:.1f} timed hours: {r['quiet_per_hour']:.1f} quiet passes/hour = {r['quiet_share'] * 100:.1f}% of ~{PASSES_PER_HOUR:.0f} passes/hour")
    elif r["quiet_total"]:
        out.append("  no times in the input, so no per-hour rate (use read_prod_logs.py --json)")
    if ctx:
        out.append(f"  resting_sell_log: placed {ctx[0]}, filled {ctx[1]}, cancelled {ctx[2]} (for context; lost placements are not observable)")
    out.append(f"VERDICT: {r['verdict']}: {r['why']}")
    out.append(f"RESULT rts_quiet verdict={r['verdict']} lines={r['lines']} snapshots={r['snapshots']} runs={r['runs']} quiet_total={r['quiet_total']} "
               + " ".join(f"{c}={r['by_cause'].get(c, 0)}" for c in CAUSES)
               + (f" share={r['quiet_share']:.3f}" if r["quiet_share"] is not None else ""))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", help="console text or read_prod_logs.py --json lines ('-' = stdin)")
    ap.add_argument("--from-prod", action="store_true", help="fetch the console tail through the read-only log access")
    ap.add_argument("--since", default="1d")
    ap.add_argument("--db", help="a COPY of combo_history.db (opened read-only) for the placed / filled / cancelled context")
    a = ap.parse_args(argv)
    if bool(a.log) == a.from_prod:
        ap.error("give exactly one of --log FILE or --from-prod")
    lines = []
    if a.log:
        try:
            lines = (sys.stdin if a.log == "-" else open(a.log, encoding="utf-8", errors="replace")).read().splitlines()
        except OSError as err:
            print(f"RESULT rts_quiet verdict=NO DATA cannot read the log ({type(err).__name__})")
            return 2
    else:
        import read_prod_logs as RP
        try:
            url, tok = RP.settings()
            ans = RP.fetch(url, tok, "console", RP.parse_since(a.since), 500)
        except SystemExit as err:
            print("RESULT rts_quiet verdict=NO DATA " + str(err.code).splitlines()[0])
            return 2
        except RP.Failed as err:
            print("RESULT rts_quiet verdict=NO DATA " + str(err).splitlines()[0])
            return 2
        lines = [json.dumps({"t": x.get("t"), "text": x.get("text")}) for x in ans.get("lines") or []]
        if ans.get("truncated"):
            print("# the Mac cut the oldest lines (500 max): counts are from the newest part only", file=sys.stderr)
    snaps, seen = parse_lines(lines)
    print("\n".join(render(analyse(snaps, seen), db_context(a.db) if a.db else None)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
