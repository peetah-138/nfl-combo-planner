# CHECK: group=engine
# Proof board (MEASURE ONLY): tools/proof_board.py turns each gate report's own verdict into PROVE / COLLECTING / KILL.
#  A  vocabulary: QUALIFIES and PASS give PROVE; FAILS, FAIL and REFUTED give KILL only when every gated cell says no; the rest stay COLLECTING
#  B  a report with no gate is never promoted: COLLECTING, its number shown, no PROVE invented
#  C  net cents and ranges are read from the report's own RESULT lines
#  D  a report that did not run (no text, a missing file) is COLLECTING, never raises
#  E  the board source opens nothing for writing, imports no engine and touches no order path
import os, io, contextlib, importlib.util, tempfile, traceback
REPO = os.environ.get("REPO") or os.path.abspath("../..")
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
SRC = os.path.join(REPO, "tools", "proof_board.py")
spec = importlib.util.spec_from_file_location("PB", SRC); PB = importlib.util.module_from_spec(spec); spec.loader.exec_module(PB)
F = {f[0]: f for f in PB.FEATURES}


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])


def A():
    ok("A1 QUALIFIES is PROVE", PB.judge(["QUALIFIES"]) == "PROVE")
    ok("A2 one yes cell beats the no cells", PB.judge(["FAIL", "PASS", "REFUTED"]) == "PROVE")
    ok("A3 all no is KILL", PB.judge(["FAILS", "FAIL", "REFUTED"]) == "KILL")
    ok("A4 a collecting cell keeps it COLLECTING", PB.judge(["FAIL", "COLLECTING"]) == "COLLECTING")
    ok("A5 INCONCLUSIVE, CANDIDATE, NOT_YET are COLLECTING", all(PB.judge([v]) == "COLLECTING" for v in ("INCONCLUSIVE", "CANDIDATE", "NOT_YET")))
    ok("A6 no verdicts is COLLECTING", PB.judge([]) == "COLLECTING" and PB.judge([None]) == "COLLECTING")
    ok("A7 a reason that mentions PASS is not read as a verdict", PB.verdict_of("COLLECTING reason=needs PASS later") == "COLLECTING")


def B():
    r = PB.aggregate(F["dd_split"], "RESULT dd_split_counts original=5 addon=5\nRESULT dd_split_hold_share a=50%")
    ok("B1 no-gate report is COLLECTING", r["verdict"] == "COLLECTING" and r["gates"] == 0)
    r = PB.aggregate(F["single_vs_combo"], "RESULT single_vs_combo_cell type=single path=all bets=900 return_pct=+40.0 p_above_zero=0.99")
    ok("B2 a strong-looking number with no gate is still COLLECTING", r["verdict"] == "COLLECTING")


def C():
    txt = ("RESULT chooser_gain n=40 agree=9 mean_cents=1.25 boot_low_cents=0.40 train_cents=1.0 hold_cents=0.1\n"
           "RESULT chooser_verdict QUALIFIES")
    r = PB.aggregate(F["chooser"], txt)
    ok("C1 chooser PROVE with cents", r["verdict"] == "PROVE" and r["net_c"] == 1.25 and r["lo"] == 0.40, r)
    txt = ("RESULT live_entry_verdict league=nfl strategy=E1 PASS cells_tried=3 net_c=2.10 range_c=0.50..3.70 null95_c=0.2\n"
           "RESULT live_entry_verdict league=nba strategy=E1 FAIL cells_tried=3 net_c=-1.00 range_c=-2..0")
    r = PB.aggregate(F["live_entry"], txt)
    ok("C2 live_entry reads the first cell's net and range", r["verdict"] == "PROVE" and r["net_c"] == 2.10 and (r["lo"], r["hi"]) == (0.50, 3.70), r)
    r = PB.aggregate(F["live_entry"], "RESULT live_entry_verdict COLLECTING reason=no joined games yet")
    ok("C3 collecting line has no number", r["verdict"] == "COLLECTING" and r["net_c"] is None)
    r = PB.aggregate(F["refused_offer"], "RESULT refused_offer_verdict FAILS")
    ok("C4 refused_offer KILL", r["verdict"] == "KILL")
    out = PB.render([PB.aggregate(F["chooser"], txt), PB.aggregate(F["dd_split"], "")])
    ok("C5 render has a RESULT line per feature and a summary", out.count("RESULT proof_board feature=") == 2 and "RESULT proof_board_summary features=2" in out)
    ok("C6 render shows no dollar sign", "$" not in out)


def D():
    r = PB.aggregate(F["chooser"], None)
    ok("D1 no text is COLLECTING", r["verdict"] == "COLLECTING" and not r["ran"])
    d = tempfile.mkdtemp()
    open(os.path.join(d, "chooser.txt"), "w").write("RESULT chooser_verdict FAILS\n")
    rows = PB.board([F["chooser"], F["early_cut"]], "x.db", "y.db", from_dir=d)
    ok("D2 --from-dir reads saved text and marks a missing one", rows[0]["verdict"] == "KILL" and rows[1]["verdict"] == "COLLECTING" and "did not run" in rows[1]["note"], rows)
    ok("D3 a missing script is None, not a raise", PB.run_report(("x", "no_such_report.py", [], (), None, None, ""), "a", "b", 5) is None)
    with contextlib.redirect_stdout(io.StringIO()):
        rc = PB.main(["--from-dir", d, "--only", "chooser"])
    ok("D4 main --from-dir runs", rc == 0)


def E_():
    s = open(SRC, encoding="utf-8").read()
    ok("E1 no write-mode open, no engine import, no network", not any(t in s for t in ('"w"', "'w'", "nfl_combo_planner", "import requests", "urllib", "/portfolio/orders")))
    ok("E2 every report named exists", all(os.path.exists(os.path.join(REPO, "tools", f[1])) for f in PB.FEATURES))


for n, f in (("A", A), ("B", B), ("C", C), ("D", D), ("E", E_)):
    section(n, f)
