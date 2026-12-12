#!/usr/bin/env python3
"""Proof board: one line per feature, PROVE / COLLECTING / KILL, from the gate reports that already exist.

Measure only. It runs each existing report as a separate process (or reads saved report text with --from-dir), reads the
`RESULT` lines, and normalizes each report's own gate vocabulary:

  PROVE       the report's gate says QUALIFIES or PASS on at least one cell
  KILL        every gated cell says FAILS, FAIL or REFUTED (the gate says no)
  COLLECTING  everything else: still collecting, INCONCLUSIVE, CANDIDATE, NOT_YET, no gate in that report, or the report
              could not run. A report with no gate verdict is never promoted: its numbers show, its verdict stays COLLECTING.

Net cents are the report's own cents per contract after its costs (fees and slippage as that report counts them), with the
range it prints when it prints one. Nothing here changes any setting, size or order; it opens nothing for writing and never
calls Kalshi. Counts, cents and percents only: no balance, price ladder or account value is read or printed.

Usage: python3 tools/proof_board.py [--db ~/combowatch/combo_history.db] [--ticks ~/combowatch/live_ticks.db]
                                    [--from-dir DIR] [--only name,name] [--timeout 300]
--from-dir DIR reads DIR/<feature>.txt (a saved report) instead of running that report.
Ends with RESULT proof_board lines (one per feature) and RESULT proof_board_summary.
"""
import argparse
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
YES = ("QUALIFIES", "PASS")
NO = ("FAILS", "FAIL", "REFUTED")
VOCAB = YES + NO + ("COLLECTING", "INCONCLUSIVE", "CANDIDATE", "NOT_YET", "PROVE", "KILL", "SKIPPED")
# PROVE and KILL are also accepted as a report's own words so a future report that speaks the board's language plugs in unchanged.
YES = YES + ("PROVE",)
NO = NO + ("KILL",)

# name -> (script, [args template], gate tags, (tag, key) for net cents, (tag, key_lo, key_hi) or None for range, note)
# {db} and {ticks} are filled from the command line. A feature whose report prints no gate has tags=() and stays COLLECTING.
FEATURES = [
    ("live_entry", "live_entry_report.py", ["--ticks", "{ticks}", "--history-db", "{db}"], ("live_entry_verdict",),
     ("live_entry_verdict", "net_c"), ("live_entry_verdict", "range_c"), "in-play entry strategies E1-E3"),
    ("live_q_stack", "live_q_stack_report.py", ["--ticks", "{ticks}", "--history-db", "{db}"], ("stack_verdict",),
     None, None, "live win-chance stack"),
    ("live_q", "live_q_report.py", ["--db", "{db}"], (), None, None, "live win-chance calibration (no gate in this report)"),
    ("slate_manage", "slate_manage_report.py", ["--db", "{db}"], ("slate_manage_verdict",),
     ("slate_manage_gain", "best_mean_cents"), None, "slate hold/sell/hedge/double management"),
    ("hold_veto", "hold_veto_report.py", ["--db", "{db}"], ("hold_veto_verdict",),
     ("hold_veto_gain", "best_mean_cents"), None, "hold veto on smart sell and loss cut"),
    ("chooser", "chooser_report.py", ["--db", "{db}"], ("chooser_verdict",),
     ("chooser_gain", "mean_cents"), ("chooser_gain", "boot_low_cents"), "exit chooser vs the fixed rules"),
    ("early_cut", "early_cut_report.py", ["--db", "{db}"], ("early_cut_verdict",),
     ("early_cut_h1", "mean_cents"), ("early_cut_h1", "boot_low_cents"), "early loss cut"),
    ("refused_offer", "refused_offer_report.py", ["--db", "{db}"], ("refused_offer_verdict",), None, None, "refused cash-out offers"),
    ("dd_split", "dd_split_report.py", ["--db", "{db}"], (), None, None, "double-down split accounting (no gate in this report)"),
    ("resting_sell", "resting_sell_report.py", ["--db", "{db}"], (), None, None, "resting sell orders (no gate in this report)"),
    ("single_vs_combo", "single_vs_combo_report.py", ["--db", "{db}"], (), None, None, "singles vs combos (no gate in this report)"),
    ("slate", "slate_report.py", ["--db", "{db}"], ("slate",), None, None, "weekly slate plan"),
]


def parse_results(text):
    """[(tag, rest)] for every RESULT line."""
    out = []
    for ln in (text or "").splitlines():
        m = re.match(r"\s*RESULT\s+(\S+)\s*(.*)$", ln)
        if m:
            out.append((m.group(1), m.group(2)))
    return out


def kv(rest):
    return dict(re.findall(r"(\w+)=(\"[^\"]*\"|\S+)", rest))


def verdict_of(rest):
    for tok in re.findall(r"[A-Z_]+", rest.split(" reason=")[0].split(" failed=")[0]):
        if tok in VOCAB:
            return tok
    return None


def to_num(s):
    try:
        return float(str(s).strip("c%"))
    except (TypeError, ValueError):
        return None


def judge(verdicts):
    """PROVE / KILL / COLLECTING from the raw gate words (see the module doc)."""
    vs = [v for v in verdicts if v]
    if any(v in YES for v in vs):
        return "PROVE"
    if vs and all(v in NO for v in vs):
        return "KILL"
    return "COLLECTING"


def aggregate(feat, text):
    """One board row from one report's text."""
    name, _script, _args, tags, net, rng, note = feat
    rows = parse_results(text)
    verdicts = [verdict_of(rest) for tag, rest in rows if tag in tags]
    v = judge(verdicts)
    n_net = None
    lo = hi = None
    if net:
        for tag, rest in rows:
            if tag == net[0]:
                n_net = to_num(kv(rest).get(net[1]))
                if n_net is not None:
                    break
    if rng:
        for tag, rest in rows:
            if tag == rng[0] and (not rng[1].endswith("_c") or rng[1] in kv(rest)):
                val = kv(rest).get(rng[1])
                if val and ".." in val:
                    a, b = val.split("..", 1)
                    lo, hi = to_num(a), to_num(b)
                elif val is not None:
                    lo = to_num(val)
                if lo is not None or hi is not None:
                    break
    detail = note
    if not tags:
        detail = note
    elif not [x for x in verdicts if x]:
        detail = "no gate verdict in the report yet; " + note
    return {"feature": name, "verdict": v, "net_c": n_net, "lo": lo, "hi": hi, "gates": len([x for x in verdicts if x]),
            "raw": sorted(set(x for x in verdicts if x)), "note": detail, "ran": bool(rows)}


def fmt_c(x):
    return "na" if x is None else "%+.2f" % x


def run_report(feat, db, ticks, timeout):
    """The report's stdout, or None when it could not run (the board then says COLLECTING)."""
    script = os.path.join(HERE, feat[1])
    if not os.path.exists(script):
        return None
    args = [a.replace("{db}", db).replace("{ticks}", ticks) for a in feat[2]]
    try:
        p = subprocess.run([sys.executable, script] + args, capture_output=True, text=True, timeout=timeout, cwd=os.path.dirname(HERE))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout


def board(feats, db, ticks, from_dir=None, timeout=300):
    out = []
    for feat in feats:
        text = None
        if from_dir:
            p = os.path.join(from_dir, feat[0] + ".txt")
            if os.path.exists(p):
                with open(p, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
        else:
            text = run_report(feat, db, ticks, timeout)
        row = aggregate(feat, text)
        if text is None:
            row["note"] = "report did not run; " + feat[6]
        out.append(row)
    return out


def render(rows):
    L = ["Proof board (measure only; reports read, nothing bought or sold). net = cents per contract after the report's own costs.", ""]
    L.append("%-16s %-11s %-9s %-19s %s" % ("feature", "verdict", "net_c", "range_c", "note"))
    for r in rows:
        rg = "na" if r["lo"] is None and r["hi"] is None else "%s..%s" % (fmt_c(r["lo"]), fmt_c(r["hi"]))
        L.append("%-16s %-11s %-9s %-19s %s" % (r["feature"], r["verdict"], fmt_c(r["net_c"]), rg, r["note"]))
    L.append("")
    for r in rows:
        L.append("RESULT proof_board feature=%s verdict=%s net_c=%s range_c=%s gates=%d raw=%s" % (
            r["feature"], r["verdict"], "na" if r["net_c"] is None else "%.2f" % r["net_c"],
            "na" if r["lo"] is None and r["hi"] is None else "%s..%s" % (fmt_c(r["lo"]), fmt_c(r["hi"])), r["gates"], ",".join(r["raw"]) or "none"))
    c = {k: sum(1 for r in rows if r["verdict"] == k) for k in ("PROVE", "COLLECTING", "KILL")}
    L.append("RESULT proof_board_summary features=%d prove=%d collecting=%d kill=%d" % (len(rows), c["PROVE"], c["COLLECTING"], c["KILL"]))
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.expanduser("~/combowatch/combo_history.db"))
    ap.add_argument("--ticks", default=os.path.expanduser("~/combowatch/live_ticks.db"))
    ap.add_argument("--from-dir", default=None, help="read DIR/<feature>.txt instead of running the report")
    ap.add_argument("--only", default=None, help="comma list of features")
    ap.add_argument("--timeout", type=int, default=300)
    a = ap.parse_args(argv)
    feats = FEATURES
    if a.only:
        want = set(a.only.split(","))
        feats = [f for f in FEATURES if f[0] in want]
    print(render(board(feats, os.path.expanduser(a.db), os.path.expanduser(a.ticks), a.from_dir, a.timeout)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
