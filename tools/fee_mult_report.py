#!/usr/bin/env python3
"""Which sports series charge something other than the standard Kalshi fee? The app assumes 7% x price x (1 - price)
everywhere (FEE_RATE); Kalshi gives each series a fee_type and a fee_multiplier. Reads the public series endpoint only:
no key, no settings, no history, no orders. Changes nothing.

    python3 tools/fee_mult_report.py
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = "https://api.elections.kalshi.com/trade-api/v2"
KINDS = ("GAME", "SPREAD", "TOTAL")


def series_list(source):
    """Every league's game series named in the engine, with its spread and total twins."""
    out = set()
    for s in re.findall(r"\bKX[A-Z0-9]+?(?:GAME|FIGHT)\b", source):
        if s.endswith("GAME"):
            out.update(s[:-4] + k for k in KINDS)
        else:
            out.add(s)
    return sorted(out)


def read_series(ticker, opener=urllib.request.urlopen):
    """(fee_type, multiplier), None when Kalshi has no such series, "error" when it couldn't be read."""
    try:
        with opener(urllib.request.Request(f"{API}/series/{ticker}", headers={"User-Agent": "fee-report"}), timeout=15) as r:
            s = json.load(r).get("series") or {}
        return str(s.get("fee_type") or "?"), float(s.get("fee_multiplier"))
    except urllib.error.HTTPError as err:
        return None if err.code == 404 else "error"
    except (OSError, ValueError, TypeError, AttributeError):
        return "error"


def report(rows):
    """rows: {ticker: result of read_series}. Series that match the app's assumption are only counted."""
    found = {t: v for t, v in rows.items() if isinstance(v, tuple)}
    odd = {t: v for t, v in found.items() if v != ("quadratic", 1.0)}
    bad = sorted(t for t, v in rows.items() if v == "error")
    out = [f"{len(found)} series read, {len(found) - len(odd)} charge the standard taker fee with no maker fee."]
    out += [f"  {t}: fee_type {v[0]}, multiplier {v[1]:g}" for t, v in sorted(odd.items())]
    if bad:
        out.append(f"Couldn't read {len(bad)}: {', '.join(bad)}")
    if not found:
        out.append("Nothing was read, so nothing can be said about fees.")
    return "\n".join(out)


def main():
    with open(os.path.join(ROOT, "nfl_combo_planner.py"), encoding="utf-8") as f:
        names = series_list(f.read())
    print(report({t: read_series(t) for t in names}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
