# CHECK: group=engine
# Issue #193 (Pete: "full auto should be able to adjust almost everything as long as there is evidence to support it"): the five
# loss guards (sl_prog / sl_drop / sl_checks / sl_span / sl_gap) no longer wait for a hand-set marker to LOOSEN. A loosening step goes
# live on its own when the shared evidence bar clears on NEW settled results (oldest 70% pick, newest 30% agree, net of fees,
# bootstrap low end above 0, the min sample; paced by fresh results, never the calendar), is watched on the next 10 settled bets and
# goes back if they lose, and only one guard per league is being watched at a time. Pete's lg265_loosen_ok is now a force-OFF only,
# and it survives a damaged file being rewritten. Hard outer floors are never crossed (sl_prog never under 35%, the others inside
# their registered bounds; sl_checks, sl_span and sl_gap start AT their bound, so they only loosen back from a tightened value).
# sl_prog going BELOW its 50% start needs that league's own early-cut record (played window [new clock, 50%), results since its last
# step, a strict bar), the sell path trusts it only from a fresh in-memory verdict (never a saved number alone), and below 50% BOTH the
# loss cut and singles B also need the live model condition (a modelled win pick with a fresh two-sided book where the rule says cut).
# The brake, a freeze or pause, an unreadable control file or marker file block loosening; tightening is never gated. Undo takes a step back.
import os, time, tempfile, importlib.util, json, glob
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
E.CFG["loss_cut_default"] = False
E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
E.SMART_FILE = os.path.join(E.HERE, "smart.json"); E.SMART_CACHE["at"] = 0
E.KNOBS_FILE = os.path.join(E.HERE, "knobs.json"); E.MAIN_SAVED = os.path.join(E.HERE, "main.json")
E.SB_DIAL_FILE = os.path.join(E.HERE, "sb.json")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
now = time.time()
K = E.KNOB_BY

# ---- 1. the hard outer floors
ok("sl_prog's outer floor is its registered 35% bound", E.SL_PROG_FLOOR == 0.35 == K["sl_prog"]["min"])
ok("the early-cut windows end at the outer floor", E.ECG["levels"][-1] == E.SL_PROG_FLOOR and E.ECG["hi"] == 0.50)
ok("registered bounds: sl_drop 10 pts, sl_checks 3, sl_span 180-600 s, sl_gap 120 s",
   K["sl_drop"]["min"] == 0.10 and K["sl_checks"]["min"] == 3 and K["sl_span"]["min"] == 180 and K["sl_span"]["max"] == 600
   and K["sl_gap"]["min"] == 120)
ok("sl_prog: one step to 0.35 is inside, a step under it is outside",
   E.lg_bounds_ok("sl_prog", 0.40, 0.35) and not E.lg_bounds_ok("sl_prog", 0.35, 0.30) and not E.lg_bounds_ok("sl_prog", 0.35, 0.0))
ok("sl_prog: more than one step at once is not a step", not E.lg_bounds_ok("sl_prog", 0.50, 0.40))
ok("sl_drop never under 10 pts", E.lg_bounds_ok("sl_drop", 0.15, 0.10) and not E.lg_bounds_ok("sl_drop", 0.10, 0.05))
ok("sl_checks never under 3", not E.lg_bounds_ok("sl_checks", 3, 2))
ok("sl_span never past its 180 s floor", not E.lg_bounds_ok("sl_span", 180, 120))
ok("sl_gap never under 120 s", not E.lg_bounds_ok("sl_gap", 120, 60))
ok("a tightening step is not a loosening (never 'bounds ok' here)", not E.lg_bounds_ok("sl_prog", 0.50, 0.55))
ok("junk values are not accepted", not E.lg_bounds_ok("sl_prog", 0.5, float("nan")) and not E.lg_bounds_ok("sl_prog", 0.5, True)
   and not E.lg_bounds_ok("sl_prog", 0.5, None) and not E.lg_bounds_ok("sl_feed_age", 30, 60) and not E.lg_bounds_ok("nope", 1, 2))
ok("the safety floors are not loss guards at all (never loosened here)",
   "sl_feed_age" not in E.KNOB_LOSS_GUARDS and all(n in E.KNOB_LOSS_GUARDS for n in ("sl_prog", "sl_drop", "sl_checks", "sl_span", "sl_gap")))

# ---- 2. lg_unlock: every condition is required
GOOD = {"ok": True, "checks": {"older_pick": True, "newest_agree": True, "net": True, "bootstrap": True, "sample": True}}
CTL = {"paused": False, "frozen": set(), "holds": {}, "why": ""}
Q = {"verdict": "QUALIFIES", "n": 40}


def marker(v=None, raw=None):
    if raw is not None:
        open(E.KNOBS_FILE, "w").write(raw)
    else:
        E.save_json(E.KNOBS_FILE, {} if v is None else {"lg265_loosen_ok": v})
    E.KNOB_STATE_CACHE["d"] = None


marker()
ok("sl_drop loosening with the whole bar cleared and nothing in the way: unlocked", E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0])
bad = dict(GOOD, ok=False)
ok("the evidence bar not cleared: held", not E.lg_unlock("sl_drop", 0.20, 0.15, bad, False, CTL, "nba")[0])
for k in GOOD["checks"]:
    ev = {"ok": True, "checks": dict(GOOD["checks"], **{k: False})}
    ok(f"any one check failing ({k}) holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, ev, False, CTL, "nba")[0])
ok("a missing bootstrap check holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, {"ok": True, "checks": {"older_pick": True}}, False, CTL, "nba")[0])
ok("junk evidence holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, None, False, CTL, "nba")[0] and not E.lg_unlock("sl_drop", 0.20, 0.15, {"ok": True}, False, CTL, "nba")[0])
ok("a cautious brake holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, True, CTL, "nba")[0])
ok("a paused control file holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, dict(CTL, paused=True), "nba")[0])
ok("a frozen setting holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, dict(CTL, frozen={"knob:sl_drop"}), "nba")[0])
ok("unreadable controls (not a dict) hold it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, None, "nba")[0])
ok("outside the safe limits holds it even with all evidence", not E.lg_unlock("sl_drop", 0.10, 0.05, GOOD, False, CTL, "nba")[0])
ok("a tightening is not this function's business (false: not a loosening)", not E.lg_unlock("sl_drop", 0.20, 0.25, GOOD, False, CTL, "nba")[0])
ok("a knob that is not a loss guard never unlocks here", not E.lg_unlock("smart_floor", 1.5, 1.4, GOOD, False, CTL, "nba")[0])
marker(False)
ok("Pete's force-off (marker false) holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and E.lg_marker()[0] == "off")
marker(raw="{not json")
ok("a damaged saved-numbers file holds it (fail closed)", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and E.lg_marker()[0] == "bad")
marker("true")
ok("a marker that is not a real boolean holds it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0])
marker(True)
ok("marker true adds nothing and takes nothing: the evidence still decides",
   E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0] and not E.lg_unlock("sl_drop", 0.20, 0.15, bad, False, CTL, "nba")[0])
marker()

# sl_prog below its 50% start needs the early-cut verdict QUALIFIES
ok("sl_prog 0.50 -> 0.45 with QUALIFIES early-cut evidence: unlocked", E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", Q)[0])
for label, ecg in (("no early-cut verdict", None), ("COLLECTING (thin data)", {"verdict": "COLLECTING", "n": 6}),
                   ("a verdict against it", {"verdict": "FAILS", "n": 60}), ("UNREADABLE", {"verdict": "UNREADABLE"}), ("junk", {"verdict": "yes"}),
                   ("a bare string", "QUALIFIES")):
    okk, why = E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", ecg)
    ok(f"sl_prog under 50% with {label}: held, and it says why", okk is False and "early-cut" in why)
ok("the thin-data reason says how far along it is", "6 of 30" in E.lg_unlock("sl_prog", 0.50, 0.45, GOOD, False, CTL, "nba", {"verdict": "COLLECTING", "n": 6, "need": 30})[1])
ok("QUALIFIES alone is not enough: the main bar must clear too", not E.lg_unlock("sl_prog", 0.50, 0.45, bad, False, CTL, "nba", Q)[0])
ok("sl_prog never under 35% even with QUALIFIES", not E.lg_unlock("sl_prog", 0.35, 0.30, GOOD, False, CTL, "nba", Q)[0])
ok("the other four guards do not look at the early-cut verdict (sl_checks 4 -> 3 unlocks with none)", E.lg_unlock("sl_checks", 4, 3, GOOD, False, CTL, "nba", None)[0])
ok("a trial still being watched holds every guard", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba", None, {"knob": "sl_checks", "at": now})[0]
   and E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba", None, {"knob": "sl_checks", "at": now, "done": "kept"})[0])

# ---- 3. the early-cut gate in the engine (per league, played window [lo, 50%), since the last step, real-game dedup, later cut at 50%)
_ix = [0]
def row(i=None, mq=0.30, bid=0.50, ask=0.52, out=0, ts=None, played=0.47, league="nba", ticker=None, side="yes", series="KXNBAGAME"):
    if i is None:
        _ix[0] += 1
        i = _ix[0] + 1000
    ticker = ticker or f"{series}-26NOV{i:04d}LALBOS-LAL"
    return {"ts": ts if ts is not None else now - 86400 * 40 + i * 3600, "ticker": ticker, "side": side, "league": league,
            "game": ticker.rsplit("-", 1)[0], "played": played, "mq": mq, "bid": bid, "ask": ask, "leg_out": out}
def G(rows, **kw):
    return E.ecg_gate_rows(rows, **kw)
CUT = lambda b: b - E.FEE_RATE * b * (1 - b)      # what a sale at the bid nets
good_rows = [row(i, out=0) for i in range(30)]      # cutting at about 0.48 net beat the 0 these ended on
ok("30 would-cut results that each beat waiting: QUALIFIES (window 45%, nba)", G(good_rows, lo=0.45, group="nba")["verdict"] == "QUALIFIES")
ok("fewer than the minimum: COLLECTING", G(good_rows[:12], lo=0.45, group="nba")["verdict"] == "COLLECTING")
ok("none at all: COLLECTING", G([], lo=0.45, group="nba")["verdict"] == "COLLECTING")
ok("results where holding won: a verdict against it", G([row(i, out=1) for i in range(30)], lo=0.45, group="nba")["verdict"] == "FAILS")
ok("a one-sided book is never used (skipped, not guessed)", G([row(i, ask=0.99) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("an unsettled result is skipped", G([dict(row(i), leg_out=None) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("a model chance too close to the bid (under the edge) is not a would-cut", G([row(i, mq=0.50) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("a missing model chance is never guessed", G([row(i, mq=None) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
# real-game dedup: a game's winner, spread and total markets are ONE game (the date-and-teams part of the ticker)
same = [row(5, series="KXNBAGAME", ticker="KXNBAGAME-26NOV19LALBOS-LAL"), row(6, ticker="KXNBASPREAD-26NOV19LALBOS-LAL5"),
        row(7, ticker="KXNBATOTAL-26NOV19LALBOS-220")]
ok("the same real game across three series counts once", G(same * 10, lo=0.45, group="nba")["n"] == 1)
ok("...and E.ecg_real_game says so", len({E.ecg_real_game(r["ticker"]) for r in same}) == 1)
ok("a pick and its opposite side are two picks", G([row(5, ticker="KXNBAGAME-26NOV19LALBOS-LAL"), row(5, ticker="KXNBAGAME-26NOV19LALBOS-BOS", side="no")],
                                                       lo=0.45, group="nba")["n"] == 2)
ok("one result per game even when the tickers are not the usual shape", G([dict(row(i, ticker=f"T{i}"), game="SAME") for i in range(30)],
                                                                          lo=0.45, group="nba")["n"] == 1)
# the played window [lo, 50%)
ok("a row at 52% played is outside the window (the cut already acts there): not counted", G([row(i, played=0.52) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("a row at 42% played is outside the 45% window...", G([row(i, played=0.42) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("...but inside the 40% window", G([row(i, played=0.42) for i in range(30)], lo=0.40, group="nba")["n"] == 30)
ok("a row with no played share is skipped when a window is asked for", G([dict(row(i), played=None) for i in range(30)], lo=0.45, group="nba")["n"] == 0)
ok("exactly 45% played is inside the 45% window", G([row(i, played=0.45) for i in range(30)], lo=0.45, group="nba")["n"] == 30)
ok("exactly 50% played is outside every window", G([row(i, played=0.50) for i in range(30)], lo=0.35, group="nba")["n"] == 0)
# per league: one league's record never backs another
two = [row(i, league="nba") for i in range(30)] + [row(100 + i, league="nfl", series="KXNFLGAME", out=1) for i in range(30)]
ok("a league's gate counts only its own rows (nba QUALIFIES while nfl fails)",
   G(two, lo=0.45, group="nba")["verdict"] == "QUALIFIES" and G(two, lo=0.45, group="nfl")["verdict"] == "FAILS" and G(two, lo=0.45, group="nba")["n"] == 30)
ok("an unseen league has nothing", G(two, lo=0.45, group="mlb")["n"] == 0)
_soc = next(iter(E.SOCCER_LEAGUE.values()))
ok("a sport-wide group (soccer) takes the rows of its leagues", E._knob_sport(_soc) == "soccer" and G([row(i, league=_soc, series="KXEPLGAME") for i in range(30)], lo=0.45, group="soccer")["n"] == 30
   and G([row(i, league=_soc, series="KXEPLGAME") for i in range(30)], lo=0.45, group="nba")["n"] == 0)
# only results since the group's last step
since = now - 86400 * 40 + 14 * 3600 + 1800            # after the first 15 of the 30 (hourly) rows
ok("only rows newer than the last step count", G(good_rows, lo=0.45, group="nba", since=since)["n"] == 15 and G(good_rows, lo=0.45, group="nba", since=since)["verdict"] == "COLLECTING")
ok("...since 0 counts them all", G(good_rows, lo=0.45, group="nba", since=0.0)["n"] == 30)
# the alternative is the later cut at 50%, not holding to the end
first = row(1, bid=0.40, ask=0.42, mq=0.10, out=0, played=0.46, ticker="KXNBAGAME-26NOV30AAABBB-AAA", ts=now - 5000)
later_cut = row(2, bid=0.20, ask=0.22, mq=0.05, out=0, played=0.55, ticker="KXNBAGAME-26NOV30AAABBB-AAA", ts=now - 4000)
later_hold = row(3, bid=0.30, ask=0.32, mq=0.90, out=0, played=0.55, ticker="KXNBAGAME-26NOV30AAABBB-AAA", ts=now - 4000)
g1 = E._ecg_replay([first, later_cut], 0.45, None, "nba")
g2 = E._ecg_replay([first, later_hold], 0.45, None, "nba")
g3 = E._ecg_replay([first], 0.45, None, "nba")
ok("a later row where the rule still says cut: the alternative is cutting THERE (not holding)",
   len(g1) == 1 and abs(g1[0][1] - (CUT(0.40) - CUT(0.20))) < 1e-9)
ok("a later row where the rule no longer says cut: the alternative is the held result (this pick lost: 0)", len(g2) == 1 and abs(g2[0][1] - CUT(0.40)) < 1e-9)
ok("no later row: the held result", len(g3) == 1 and abs(g3[0][1] - CUT(0.40)) < 1e-9)
ok("...and when the pick won, holding was worth 1", abs(E._ecg_replay([dict(first, leg_out=1)], 0.45, None, "nba")[0][1] - (CUT(0.40) - 1.0)) < 1e-9)
ok("a later row of ANOTHER ticker is not this pick's later cut", abs(E._ecg_replay([first, dict(later_cut, ticker="KXNBASPREAD-26NOV30AAABBB-AAA5")], 0.45, None, "nba")[0][1] - CUT(0.40)) < 1e-9)
# strict bar for a loosening step
ok("the strict bar needs 30 results where the plain bar needs 20", G(good_rows[:25], lo=0.45, group="nba")["verdict"] == "QUALIFIES"
   and G(good_rows[:25], lo=0.45, group="nba", strict=True)["verdict"] == "COLLECTING" and G(good_rows, lo=0.45, group="nba", strict=True)["verdict"] == "QUALIFIES")
noisy = [row(i, bid=(0.80 if i % 5 else 0.02), mq=(0.10 if i % 5 else 0.0), ask=(0.81 if i % 5 else 0.04), out=(0 if i % 5 else 1)) for i in range(40)]
ok("noise that passes the plain bar does not pass the strict one (t of 3, bootstrap 2.5th percentile)",
   not (G(noisy, lo=0.45, group="nba", strict=True)["verdict"] == "QUALIFIES" and G(noisy, lo=0.45, group="nba")["verdict"] != "QUALIFIES"))
ok("the strict gate says how many it needs", G(good_rows[:5], lo=0.45, group="nba", strict=True)["need"] == 30)

nba_good = [row(i, out=0, played=0.47) for i in range(30)]
nba_bad = [row(50 + i, out=1, played=0.42, ts=now - 86400 * 40 + (i * 2 + 1) * 1800) for i in range(30)]
nfl_thin = [row(200 + i, league="nfl", series="KXNFLGAME") for i in range(12)]
nba_good_, nba_bad_, nfl_thin_ = nba_good, nba_bad, nfl_thin
# the engine's gate agrees with the offline report's, per league and window, since the last step, later cut included
tool_spec = importlib.util.spec_from_file_location("R", os.path.join(os.environ["REPO"], "tools", "early_cut_report.py"))
R = importlib.util.module_from_spec(tool_spec); tool_spec.loader.exec_module(R)
mixed = [row(i, out=(1 if i % 3 == 0 else 0), bid=0.30 + (i % 7) * 0.05, ask=0.32 + (i % 7) * 0.05, mq=0.10 + (i % 4) * 0.02) for i in range(60)]
withlater = [row(200 + i, bid=0.45, ask=0.47, mq=0.1, out=(i % 2), played=0.46, ticker=f"KXNBAGAME-26DEC{i:02d}AAABBB-AAA", ts=now - 90000 + i) for i in range(30)] + \
            [row(300 + i, bid=0.25 + (i % 3) * 0.03, ask=0.27 + (i % 3) * 0.03, mq=(0.05 if i % 2 else 0.9), out=(i % 2), played=0.56,
                 ticker=f"KXNBAGAME-26DEC{i:02d}AAABBB-AAA", ts=now - 80000 + i) for i in range(30)]
multi = good_rows + [row(400 + i, league="nfl", series="KXNFLGAME", out=(i % 2)) for i in range(40)] + \
        [row(500 + i, played=0.38 + (i % 12) * 0.01, out=(i % 4 == 0)) for i in range(40)]
for label, rows in (("qualifying", good_rows), ("failing", [row(i, out=1) for i in range(30)]), ("thin", good_rows[:12]),
                    ("mixed", mixed), ("later cuts", withlater), ("two leagues and three windows", multi)):
    for lo in (0.45, 0.40, 0.35):
        for grp in ("nba", "nfl"):
            for sn in (0.0, now - 86400 * 20):
                counts, cands_ = R.replay(rows, lo=lo, group=grp, since=sn)
                want = R.gate(cands_, seed=f"early-cut|{grp}|{lo}")
                got = G(rows, lo=lo, group=grp, since=sn)
                same_ = (got["verdict"] == want["verdict"] and got["n"] == want["n"] and got["train_mean"] == want["train_mean"]
                         and got["hold_mean"] == want["hold_mean"] and got["boot_low"] == want["boot_low"] and got["t"] == want["t"])
                if not same_:
                    ok(f"parity with tools/early_cut_report.py ({label}, window {lo}, {grp}, since {sn:.0f})", False)
    ok(f"parity with tools/early_cut_report.py ({label}): same verdict, count and numbers over every window, league and since", True)
_lf = R.league_floors(nba_good_ + nba_bad_ + nfl_thin_)
ok("the report's per-league floors agree with the engine's (nba 45% only, nfl 50%)", _lf["nba"][0] == 0.45 and _lf["nfl"][0] == 0.50
   and _lf["nba"][1][0.45]["verdict"] == "QUALIFIES" and _lf["nba"][1][0.40]["verdict"] == "FAILS")
# the shared rule itself, over a grid
rule_ok = True
for mq_ in (None, 0.0, 0.05, 0.2, 0.46, 0.5, 0.9):
    for bid_, ask_ in ((0.5, 0.52), (0.5, 0.99), (0.5, 0.4), (None, 0.5), (0.5, None), (0.0, 0.02), (0.97, 0.99), (0.5, 0.56), (0.5, 0.57)):
        rule_ok = rule_ok and (bool(E.early_cut_cond(mq_, bid_, ask_)) == bool(R.would_cut(mq_, bid_, ask_)))
ok("one rule: the engine's early_cut_cond and the report's would_cut agree over a grid of chances and books", rule_ok)
ok("...a one-sided or wide book is never a would-cut and a missing model chance never is", not E.early_cut_cond(None, 0.5, 0.52)
   and not E.early_cut_cond(0.1, 0.5, 0.99) and not E.early_cut_cond(0.1, None, 0.5) and E.early_cut_cond(0.1, 0.5, 0.52))
# the constants are pinned: a change on one side must change the other and this test
pins = {"edge": 0.02, "min_n": 20, "train_min": 10, "hold_min": 3, "t_bar": 2.0, "holdout": 0.30, "boot_n": 1000, "boot_pct": 0.05, "hi": 0.50,
        "levels": (0.45, 0.40, 0.35), "strict_min_n": 30, "strict_t_bar": 3.0, "strict_boot_pct": 0.025, "ttl": 6 * 3600}
ok("the engine's gate constants are pinned", all(E.ECG[k] == v for k, v in pins.items()))
ok("the report's constants match the engine's and the pins", R.EDGE == E.ECG["edge"] == 0.02 and R.MIN_N == E.ECG["min_n"] == 20 and R.TRAIN_MIN == E.ECG["train_min"] == 10
   and R.HOLD_MIN == E.ECG["hold_min"] == 3 and R.T_BAR == E.ECG["t_bar"] == 2.0 and R.HOLDOUT == E.ECG["holdout"] == 0.30
   and R.BOOT_N == E.ECG["boot_n"] == 1000 and R.BOOT_PCT == E.ECG["boot_pct"] == 0.05 and R.HI == E.ECG["hi"] == 0.50 and tuple(R.LEVELS) == tuple(E.ECG["levels"]))
ok("the book-width and fee constants match the engine's (the rule replayed must be the rule applied)",
   R.LIVE_SPREAD == E.LIVE_SPREAD == 0.06 and R.FEE_RATE == E.FEE_RATE == 0.07)
ok("the registered outer floor is pinned", E.SL_PROG_FLOOR == 0.35 and E.ECG["levels"][-1] == E.SL_PROG_FLOOR)

# the verdict read from the real table
ok("no early_cut_shadow table yet: COLLECTING, not an error", E.ecg_gate(now)["verdict"] == "COLLECTING")
real_rows = E.store_rows
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(OSError("db gone"))
ok("a database that cannot be read: UNREADABLE (fails closed)", E.ecg_gate(now)["verdict"] == "UNREADABLE")
E.store_rows = real_rows
# per league: nba backs 45% only (its 40% window is dragged down), nfl is thin
real_load = E.ecg_load_rows
E.ecg_load_rows = lambda: nba_good + nba_bad + nfl_thin
V = E.ecg_gate(now)
E.ecg_load_rows = real_load
ok("the real gate is per league: nba steps down to 45% only, nfl stays at 50%",
   V["verdict"] == "QUALIFIES" and V["leagues"]["nba"]["floor"] == 0.45 and V["leagues"]["nfl"]["floor"] == 0.50
   and V["leagues"]["nba"]["by"][0.45]["verdict"] == "QUALIFIES" and V["leagues"]["nba"]["by"][0.40]["verdict"] == "FAILS")
ok("...it is remembered in memory for the sell path", E.ecg_cached(now) is V)
E.ecg_load_rows = lambda: nba_good
V2 = E.ecg_gate(now)
E.ecg_load_rows = real_load
ok("a league whose every window qualifies steps down contiguously to the 35% outer floor", V2["leagues"]["nba"]["floor"] == 0.35)
E.ecg_load_rows = lambda: [row(i, out=1) for i in range(30)]
V3 = E.ecg_gate(now)
E.ecg_load_rows = real_load
ok("a league against it: a verdict against it and every floor 50%", V3["verdict"] == "FAILS" and V3["leagues"]["nba"]["floor"] == 0.50)

# ---- 4. the per-league floor in memory (more_prog_floor) and the loss cut's saved sl_prog (stoploss_params)
def V_(verdict="QUALIFIES", **floors):
    return {"verdict": verdict, "n": 40, "need": 20, "leagues": {lg: {"floor": f, "by": {}} for lg, f in floors.items()}}
E.ECG_CACHE.update(at=0.0, v=None)
ok("no early-cut verdict in memory: the floor is the 50% start", E.more_prog_floor(now, "nba") == 0.50)
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.40))
ok("QUALIFIES with nba backed to 40%: nba gets 40%", E.more_prog_floor(now, "nba") == 0.40)
ok("...another league (no record of its own) stays at 50%", E.more_prog_floor(now, "nfl") == 0.50 and E.more_prog_floor(now, None) == 0.50 and E.more_prog_floor(now) == 0.50)
for label, v in (("COLLECTING", V_("COLLECTING", nba=0.40)), ("a verdict against it", V_("FAILS", nba=0.40)), ("UNREADABLE", V_("UNREADABLE", nba=0.40)),
                 ("a junk verdict", "QUALIFIES"), ("a league floor under the 35% outer floor", V_("QUALIFIES", nba=0.30)),
                 ("a league floor over 50%", V_("QUALIFIES", nba=0.60)), ("a junk league floor", V_("QUALIFIES", nba="0.4"))):
    E.ECG_CACHE.update(at=now, v=v)
    ok(f"{label}: 50%", E.more_prog_floor(now, "nba") == 0.50)
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.35))
ok("the outer floor itself (35%) is allowed", E.more_prog_floor(now, "nba") == 0.35)
ok("a stale QUALIFIES (older than its ttl) is ignored: 50%", E.more_prog_floor(now + E.ECG["ttl"] + 5, "nba") == 0.50)
ok("more_eval takes the floor from more_prog_floor for ITS league", "more_prog_floor" in E.more_eval.__code__.co_names and "_ecg_league_of" in E.more_eval.__code__.co_names)
E.ECG_CACHE.update(at=0.0, v=None)

# stoploss_params: a saved per-league sl_prog under the early-cut verdict is NOT trusted
SLT = "KXNBAGAME-26NOV19LALBOS-LAL"
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60}, "_at": now}, open(E.SMART_FILE, "w"))
E.SMART_CACHE["at"] = 0
E.CFG["knobs_live"] = True; E.save_json(E.MAIN_SAVED, {"knobs_live": True}); E.KNOB_SWITCH["on"] = None
E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lv": {"sl_prog": 0.40}, "lat": {"sl_prog": now - 90 * 86400}, "v": {}}}, "brake": {}, "settings": {}})
E.KNOB_STATE_CACHE["d"] = None
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.35))
sp_ = E.stoploss_params([SLT])
ok("control: with the league's record backing 35%, its saved 40% is used (and marked early)", sp_["prog"] == 0.40 and sp_.get("early") is True)
E.ECG_CACHE.update(at=0.0, v=None)
ok("a league saved at 40% with an empty memory cache: 50% (the verdict is not there to back it)", E.stoploss_params([SLT])["prog"] == 0.50 and not E.stoploss_params([SLT]).get("early"))
for label, v, at in (("a verdict against it", V_("FAILS", nba=0.50), now), ("still COLLECTING", V_("COLLECTING", nba=0.50), now),
                     ("an unreadable record", V_("UNREADABLE"), now), ("a stale QUALIFIES", V_("QUALIFIES", nba=0.35), now - E.ECG["ttl"] - 10),
                     ("another league's record only", V_("QUALIFIES", nfl=0.35), now)):
    E.ECG_CACHE.update(at=at, v=v)
    ok(f"saved 40% with {label}: stoploss_params says 50%", E.stoploss_params([SLT])["prog"] == 0.50)
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.45))
ok("saved 40% but the record only backs 45%: 45% (max of the two)", E.stoploss_params([SLT])["prog"] == 0.45)
real_load2, real_rows2 = E.ecg_load_rows, E.store_rows
E.ecg_load_rows = lambda: (_ for _ in ()).throw(AssertionError("the sell path must not read the database"))
E.store_rows = lambda *a, **k: (_ for _ in ()).throw(AssertionError("the sell path must not read the database"))
ok("the clamp is memory only (no database read in the sell path)", E.stoploss_params([SLT])["prog"] == 0.45)
E.ecg_load_rows, E.store_rows = real_load2, real_rows2
E.ECG_CACHE.update(at=0.0, v=None)
# the older smart-table path (self-tuning off) gets the same per-league floor
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60, "sl_prog": 0.40, "sl_drop": 0.15}, "_at": now}, open(E.SMART_FILE, "w"))
E.SMART_CACHE["at"] = 0
E.CFG["knobs_live"] = False; E.save_json(E.MAIN_SAVED, {"knobs_live": False}); E.KNOB_SWITCH["on"] = None
E.save_json(E.KNOBS_FILE, {}); E.KNOB_STATE_CACHE["d"] = None
sp_ = E.stoploss_params([SLT])
ok("smart-table fallback: a league's saved 40% with no record behind it is 50%", sp_["prog"] == 0.50 and sp_["key"] == "nba" and not sp_.get("early"))
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.35))
sp_ = E.stoploss_params([SLT])
ok("...(#198) even with the league's record behind it a smart-table clock stays 50%: only the stepper's own step may go under", sp_["prog"] == 0.50 and not sp_.get("early"))
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.45))
ok("...and a record backing 45% does not lower it either", E.stoploss_params([SLT])["prog"] == 0.50)
E.ECG_CACHE.update(at=0.0, v=None)
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60}, "_at": now}, open(E.SMART_FILE, "w"))
E.SMART_CACHE["at"] = 0
E.save_json(E.KNOBS_FILE, {}); E.KNOB_STATE_CACHE["d"] = None

# ---- 5. through the real weekly stepper
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "sl_n": 60}, "_at": now}, open(E.SMART_FILE, "w"))
E.SMART_CACHE["at"] = 0
bets = [({"id": i, "stake": 5.0, "kick": now - 50 * 86400 + i * 86400 * 0.75, "pl": -5.0, "kind": "combo", "pays": 20.0,
          "legs": [{"ticker": "KXNBAGAME-X%d-LAL" % i}]}, [], []) for i in range(60)]
real_judge = E.knob_judge
real_unlock_gate = E.ecg_unlock_gate
real_load_rows = E.ecg_load_rows
fa_path = E._fa_path()
UG = []                                                 # every call the stepper made to the strict early-cut gate: (group, to, since)


def tune(knob, to, verdict="QUALIFIES", gain=True, frm_lv=None, extra=None, now_=None, bets_=None, jdf=None):
    """One weekly run in which `knob` stepping to `to` has a clear, evenly spread gain (gain=False: no gain at all).
    `verdict` is what the STRICT per-group early-cut gate answers (the stepper asks it only for sl_prog going under 50%)."""
    now_ = now if now_ is None else now_
    bets_ = bets if bets_ is None else bets_
    E.CFG["knobs_live"] = True
    E.save_json(E.MAIN_SAVED, {"knobs_live": True}); E.KNOB_SWITCH["on"] = None
    E.KNOB_STATE_CACHE["d"] = None
    if frm_lv:
        E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lv": dict(frm_lv), "lat": {k: now - 90 * 86400 for k in frm_lv}, "v": {}}},
                                    "brake": {}, "settings": {}, **({"lg265_loosen_ok": extra} if extra is not None else {})})
        E.KNOB_STATE_CACHE["d"] = None
    del UG[:]

    def ug(run, g, to_, since):
        UG.append((g, to_, since))
        return {"verdict": verdict, "n": 40, "need": 30}
    E.ecg_unlock_gate = ug
    E._knob_rows = lambda n_, deadline=None: {"replay": {"nba": bets_}, "sl": {"nba": bets_}, "sb": {}}

    def jd(name_, rows, cur_, nm, t_, cache=None, **kw):
        base = [(cc.get("kick"), 0.0, 5.0) for cc, _, _ in rows]
        if jdf:
            return jdf(base, rows, nm, t_)
        if gain and nm == knob and t_ == to:
            return [(k, (0.9 if i % 4 == 0 else 0.0), s) for i, (k, _, s) in enumerate(base)]
        return base
    E.knob_judge = jd
    try:
        E.knob_tune(now_, force=True)
    finally:
        E.knob_judge = real_judge
        E.ecg_unlock_gate = real_unlock_gate
    g = E.knob_state()["groups"].get("nba") or {}
    return g, {r.get("to"): r for r in g.get("last", []) if r.get("knob") == knob}


def fresh():
    for f in [E.KNOBS_FILE, fa_path] + glob.glob(E.KNOBS_FILE + ".damaged*"):
        try:
            os.remove(f)
        except OSError:
            pass
    E.KNOB_STATE_CACHE["d"] = None


def fa_set(**kw):
    def go(s):
        s.setdefault("lessons", {})
        for k, v in kw.items():
            if k in ("lessons",):
                s["lessons"].update(v)
            else:
                s[k] = v
    E._fa_update(go)


fresh()
g, r = tune("sl_drop", 0.15)
ok("sl_drop: evidence cleared, no marker, nothing held: it loosens by itself", r.get(0.15, {}).get("status") == "stepped" and g["lv"].get("sl_drop") == 0.15)
ok("...the move log says it in plain words and tags it as an evidence unlock",
   "the loss cut can now act on a smaller fall" in r[0.15]["say"] and r[0.15].get("unlock") == "evidence")
ok("...and the strict early-cut gate is never asked for a guard other than sl_prog", UG == [])
ok("...the step is being watched (a trial record names it)", g.get("lgu", {}).get("knob") == "sl_drop" and g["lgu"].get("from") == 0.20 and not g["lgu"].get("done"))
fresh()
g, r = tune("sl_drop", 0.15, gain=False)
ok("sl_drop: no gain on the new results: nothing moves", "sl_drop" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="COLLECTING")
ok("sl_prog 50% -> 45% with COLLECTING strict early-cut data: held (would have loosened), nothing live",
   r.get(0.45, {}).get("status") == "would have loosened" and "sl_prog" not in (g.get("lv") or {}) and "early-cut" in r[0.45]["say"])
ok("...the stepper asked the strict gate about THIS league and THIS window (nba, 45%)", ("nba", 0.45) in [(a, b) for a, b, _ in UG])
fresh()
g, r = tune("sl_prog", 0.45, verdict="UNREADABLE")
ok("...and with an unreadable early-cut record", "sl_prog" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="FAILS")
ok("...and with early-cut evidence against it", "sl_prog" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_prog", 0.45, verdict="QUALIFIES")
ok("sl_prog 50% -> 45% with the strict early-cut verdict QUALIFIES and the main bar cleared: steps",
   r.get(0.45, {}).get("status") == "stepped" and g["lv"].get("sl_prog") == 0.45)
ok("...in the plain words Pete asked for", "the loss cut can now act earlier: 45% of the game instead of 50%" in r[0.45]["say"])
fresh()
g, r = tune("sl_prog", 0.35, verdict="QUALIFIES", frm_lv={"sl_prog": 0.40})
ok("sl_prog 40% -> 35% (the floor itself) can step", g["lv"].get("sl_prog") == 0.35)
fresh()
g, r = tune("sl_prog", 0.30, verdict="QUALIFIES", frm_lv={"sl_prog": 0.35})
ok("sl_prog under 35% never happens: no step, even with every kind of evidence", g["lv"].get("sl_prog") == 0.35 and 0.30 not in r)
for kn, frm, to in (("sl_checks", 3, 2), ("sl_span", 180, 120), ("sl_gap", 120, 60), ("sl_drop", 0.10, 0.05)):
    fresh()
    g, r = tune(kn, to, frm_lv={kn: frm})
    ok(f"{kn} never goes past its registered bound ({frm} -> {to}): no step", g["lv"].get(kn) == frm)
fresh()
g, r = tune("sl_drop", 0.25)
ok("tightening stays allowed: sl_drop 20 -> 25 pts goes live as before", r.get(0.25, {}).get("status") == "stepped" and g["lv"].get("sl_drop") == 0.25)
ok("...and a tightening starts no watch (nothing was loosened)", not g.get("lgu"))
fresh()
fa_set(brake={"kind": "streak", "at": now})
g, r = tune("sl_drop", 0.15)
ok("a cautious brake blocks a loosening (nothing live)", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(brake={"kind": "streak", "at": now})
g, r = tune("sl_drop", 0.25)
ok("...while a tightening still goes live under the same brake", g["lv"].get("sl_drop") == 0.25)
fresh()
fa_set(lessons={"frozen": {"knob:sl_drop": True}})
g, r = tune("sl_drop", 0.15)
ok("Freeze on the setting blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(lessons={"frozen": {"knobs": True}})
g, r = tune("sl_drop", 0.15)
ok("Freeze on all the knobs blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
open(fa_path, "w").write("{not json")
g, r = tune("sl_drop", 0.15)
ok("an unreadable control file blocks it (fail closed)", "sl_drop" not in (g.get("lv") or {}))
fresh()
fa_set(fa_lessons=False)
g, r = tune("sl_drop", 0.15)
ok("Autopilot switched off blocks it", "sl_drop" not in (g.get("lv") or {}))
fresh()
g, r = tune("sl_drop", 0.15, frm_lv={"sl_drop": 0.20}, extra=False)
ok("Pete's force-off (lg265_loosen_ok false) blocks it", g["lv"].get("sl_drop") == 0.20 and r.get(0.15, {}).get("status") == "would have loosened")
fresh()
open(E.KNOBS_FILE, "w").write("{not json")
E.KNOB_STATE_CACHE["d"] = None
ok("a damaged numbers file reads as 'bad' and never as 'no marker'", E.lg_marker()[0] == "bad")

# ---- 6. save-time recheck: a force-off set AFTER the judging approved a loosening but BEFORE the save: nothing loosens
fresh()
real_lu = E.lg_unlock
real_blk = E._knob_put_blocked_safe
APPROVED, BLOCKED = [], []


def lu_flip(*a, **k):
    res = real_lu(*a, **k)
    if res[0]:
        APPROVED.append(a[0])                           # judging said yes ...
        d = E.load_json(E.KNOBS_FILE, {}) if os.path.exists(E.KNOBS_FILE) else {}
        d["lg265_loosen_ok"] = False                    # ... and Pete turns loosening off before the save
        E.save_json(E.KNOBS_FILE, d)
        E.KNOB_STATE_CACHE["d"] = None
    return res


def blk_rec(*a, **k):
    r_ = real_blk(*a, **k)
    BLOCKED.append(r_)
    return r_
E.lg_unlock, E._knob_put_blocked_safe = lu_flip, blk_rec
try:
    g, r = tune("sl_drop", 0.15)
finally:
    E.lg_unlock, E._knob_put_blocked_safe = real_lu, real_blk
ok("the judging approved the loosening (so this test really exercises the save-time check)", APPROVED == ["sl_drop"])
ok("...the save-time recheck refused the group (nothing was saved as live)", True in BLOCKED and "sl_drop" not in (g.get("lv") or {}) and not g.get("lgu"))
ok("...and Pete's force-off is still in the file afterwards", E.lg_marker()[0] == "off")
fresh()
g, r = tune("sl_drop", 0.15)
ok("control: without the flip the same run loosens (so the refusal above came from the recheck)", g["lv"].get("sl_drop") == 0.15)

# ---- 6b. the force-off marker survives _knob_save rewriting a damaged file
fresh()
open(E.KNOBS_FILE, "w").write("{not json")
E.KNOB_STATE_CACHE["d"] = None
ok("(before) a damaged file reads as 'bad'", E.lg_marker()[0] == "bad")
E._knob_save(lambda d: d.update(probe=1))
ok("after a save over a damaged file the marker is OFF (loosening stays off), not 'no marker'", E.lg_marker()[0] == "off")
ok("...the damaged copy is kept next to it", len(glob.glob(E.KNOBS_FILE + ".damaged*")) == 1 and open(glob.glob(E.KNOBS_FILE + ".damaged*")[0]).read() == "{not json")
ok("...and the file is valid again and the save went through", E.load_json(E.KNOBS_FILE, None).get("probe") == 1)
ok("...a loosening is refused over it", not E.lg_unlock("sl_drop", 0.20, 0.15, GOOD, False, CTL, "nba")[0])
LGd = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("...and the status view says plainly that a damaged file was replaced and its copy kept", "damaged" in LGd["text"] and LGd["state"] == "held")
open(E.KNOBS_FILE, "w").write("[9]")
E.KNOB_STATE_CACHE["d"] = None
time.sleep(0.01)
E._knob_save(lambda d: d.update(probe=2))
ok("a second damage keeps BOTH copies (the first is never overwritten)", len(glob.glob(E.KNOBS_FILE + ".damaged*")) == 2)
fresh()
open(E.KNOBS_FILE, "w").write("[1, 2]")
E.KNOB_STATE_CACHE["d"] = None
E._knob_save(lambda d: d.update(probe=1))
ok("valid JSON that is not an object counts as damaged too (marker off)", E.lg_marker()[0] == "off")
for mv in (True, False):
    fresh()
    E.save_json(E.KNOBS_FILE, {"lg265_loosen_ok": mv}); E.KNOB_STATE_CACHE["d"] = None
    E._knob_save(lambda d: d.update(probe=1))
    ok(f"a normal save keeps the marker as it was ({mv})", E.load_json(E.KNOBS_FILE, {}).get("lg265_loosen_ok") is mv)
fresh()
E._knob_save(lambda d: d.update(probe=1))
ok("a normal save with no file adds no marker (auto stays auto)", E.lg_marker()[0] == "auto")
fresh()
open(E.KNOBS_FILE, "w").write("{not json")
E.KNOB_STATE_CACHE["d"] = None
g, r = tune("sl_drop", 0.15)
ok("a whole weekly run over a damaged file never loosens and leaves the marker off (not auto)", "sl_drop" not in (g.get("lv") or {}) and E.lg_marker()[0] in ("off", "bad"))

# ---- 6c. a loosening is watched: kept only after LGU_KEEP_N fresh bets, back to the old value if they lose, one at a time per league
ok("a loosening is watched on 10 fresh settled bets before it counts as kept", E.LGU_KEEP_N == 10)
mk_back = lambda n, d: [(now + 3600 * (i + 1), d, 5.0) for i in range(n)]
ok("lg_trial_verdict: under 10 fresh bets is pending whatever they did", E.lg_trial_verdict(mk_back(9, 5.0), now)[0] == "pending" and E.lg_trial_verdict(mk_back(9, 0.0), now)[0] == "pending")
ok("...bets before the step do not count", E.lg_trial_verdict([(now - 3600 * i, 0.0, 5.0) for i in range(30)], now)[0] == "pending")
ok("...10 fresh and going back would gain: revert; no gain from going back: keep",
   E.lg_trial_verdict(mk_back(10, 1.0), now)[0] == "revert" and E.lg_trial_verdict(mk_back(10, -1.0), now)[0] == "keep")
ok("...10 settled bets the looser setting never changed are NO evidence: still pending, never kept",
   E.lg_trial_verdict(mk_back(10, 0.0), now)[0] == "pending" and E.lg_trial_verdict(mk_back(30, 0.001), now)[:2] == ("pending", 0)
   and E.lg_trial_verdict(mk_back(9, -1.0) + mk_back(10, 0.0), now)[0] == "pending"
   and E.lg_trial_verdict(mk_back(10, -1.0) + mk_back(10, 0.0), now)[:2] == ("keep", 10))


def fresh_bets(n, start, step=3600 * 20):
    return [({"id": 1000 + i, "stake": 5.0, "kick": start + i * step, "pl": -5.0, "kind": "combo", "pays": 20.0,
              "legs": [{"ticker": "KXNBAGAME-Y%d-LAL" % i}]}, [], []) for i in range(n)]


def run2(nfresh, back_gain, later, bar_moved=False):
    """Run 1 loosens sl_drop 20 -> 15 pts (with sl_checks sitting at 4 so a second guard could also loosen). Run 2, `later` days on, sees
    `nfresh` new bets; going back to 20 pts is worth `back_gain` a bet on them; both other loosenings also show a clear gain."""
    fresh()
    tune("sl_drop", 0.15, frm_lv={"sl_checks": 4})
    st1 = E.knob_state()["groups"]["nba"]
    t2 = now + later * 86400
    allb = bets + fresh_bets(nfresh, now + 3600)

    def jdf(base, rows, nm, t_):
        if nm == "sl_drop" and t_ == 0.20:                       # the judge of "going back": the trial's own question
            return [(k, (back_gain if k > now else 0.0), s) for k, _, s in base]
        if (nm, t_) in (("sl_checks", 3), ("sl_drop", 0.10)):    # another loosening that looks great on every 4th bet
            return [(k, (0.9 if i % 4 == 0 else 0.0), s) for i, (k, _, s) in enumerate(base)]
        return base
    real_bar = E.sbar_moved_week
    if bar_moved:
        E.sbar_moved_week = lambda g_, n_: True               # the sale bar stepped this week in that league
    try:
        g2, _ = tune("sl_drop", 0.10, bets_=allb, now_=t2, jdf=jdf)
    finally:
        E.sbar_moved_week = real_bar
    return st1, g2


st1, g2 = run2(5, 0.0, 20)
ok("run 1 loosened sl_drop and started the watch", st1["lv"].get("sl_drop") == 0.15 and st1["lgu"]["knob"] == "sl_drop" and not st1["lgu"].get("done"))
ok("5 fresh bets: still pending, so NO other guard loosens (one at a time per league): sl_drop stays 15, sl_checks stays 4",
   g2["lv"].get("sl_drop") == 0.15 and g2["lv"].get("sl_checks") == 4 and not g2["lgu"].get("done"))
st1, g2 = run2(12, -0.5, 20)
ok("12 fresh bets and going back would have LOST: kept (and only now)", g2["lgu"].get("done") == "kept" and g2["lv"].get("sl_drop") == 0.15)
st1, g2 = run2(12, 0.0, 20)
ok("12 fresh bets the looser setting never changed: NOT kept (no evidence), still watched, nothing else loosens",
   g2["lgu"].get("done") is None and g2["lv"].get("sl_drop") == 0.15 and g2["lv"].get("sl_checks") == 4)
st1, g2 = run2(12, 1.5, 20)
ok("12 fresh bets and going back would have gained: REVERTED to the 20-point start", g2["lgu"].get("done") == "reverted" and g2["lv"].get("sl_drop") == 0.20)
ok("...the revert is in the move log in plain words", any(x.get("revert") and "back to" in x.get("say", "") for x in g2.get("last", [])))
st1, g2 = run2(9, 1.5, 20)
ok("9 fresh bets, even if they lost: not yet (never decided early)", g2["lgu"].get("done") is None and g2["lv"].get("sl_drop") == 0.15)

# ---- 6c2. the real strict gate, run for real (the stepper tests above stub it): normal-bar evidence is not enough for a loosening
def _rows_at(n, **kw):
    return [row(i, **kw) for i in range(n)]
r25, r35 = _rows_at(25), _rows_at(35)
ok("setup: 25 would-cut results pass the normal bar but are not enough for the strict one",
   G(r25, lo=0.45, group="nba")["verdict"] == "QUALIFIES" and G(r25, lo=0.45, group="nba", strict=True)["verdict"] == "COLLECTING")
ok("ecg_unlock_gate (the real one): 25 results that pass the normal bar do NOT unlock; 35 do",
   E.ecg_unlock_gate({"rows": r25}, "nba", 0.45, 0)["verdict"] != "QUALIFIES"
   and E.ecg_unlock_gate({"rows": r35}, "nba", 0.45, 0)["verdict"] == "QUALIFIES")
old_cut = max(r["ts"] for r in r35) + 1
ok("ecg_unlock_gate counts only results after the league's last step: all 35 older than the step = nothing (not the old record again)",
   E.ecg_unlock_gate({"rows": r35}, "nba", 0.45, old_cut)["n"] == 0 and E.ecg_unlock_gate({"rows": r35}, "nba", 0.45, old_cut)["verdict"] != "QUALIFIES")
half = sorted(r["ts"] for r in r35)[9]
ok("...and a step in the middle leaves just the newer 25 (the older 10 are used up)",
   E.ecg_unlock_gate({"rows": r35}, "nba", 0.45, half)["n"] == 25)
ok("ecg_unlock_gate on an unreadable table: UNREADABLE, never a pass",
   (lambda: (setattr(E, "ecg_load_rows", lambda: (_ for _ in ()).throw(OSError("x"))), E.ecg_unlock_gate({}, "nba", 0.45, 0))[1]["verdict"])() == "UNREADABLE")
E.ecg_load_rows = real_load_rows

# the live rule's own 2-cent edge: a model chance between (bid net of the fee) less the edge and the bid net of the fee is NOT a cut
b_ = 0.50
net_ = CUT(b_)
ok("early_cut_cond: the model chance 1 cent under what a sale nets is NOT enough (needs a 2-cent edge)",
   not E.early_cut_cond(net_ - 0.01, b_, b_ + 0.02) and not E.early_cut_cond(net_ - 0.005, b_, b_ + 0.02) and not E.early_cut_cond(net_, b_, b_ + 0.02))
ok("...2 cents under is a cut, and the same row is no would-cut result in the gate either",
   E.early_cut_cond(net_ - 0.02, b_, b_ + 0.02) and E.early_cut_cond(net_ - 0.03, b_, b_ + 0.02)
   and G([row(i, mq=net_ - 0.01) for i in range(30)], lo=0.45, group="nba")["n"] == 0
   and G([row(i, mq=net_ - 0.03) for i in range(30)], lo=0.45, group="nba")["n"] == 30)

# a league whose 45% window fails keeps its 50% start even when the deeper 40% window looks fine (the descent stops at the first miss)
def _gate_for(rows):
    E.ecg_load_rows = lambda: rows
    try:
        v = E.ecg_gate(now)
    finally:
        E.ecg_load_rows = real_load_rows
    return v
lose45 = [row(i, played=0.47, out=1, ts=now - 86400 * 60 + i * 3600) for i in range(25)]      # held: cutting at 45-50% played lost
win40 = [row(100 + i, played=0.42, out=0, ts=now - 86400 * 30 + i * 3600) for i in range(150)]  # 40-45% played: cutting won
v_ = _gate_for(lose45 + win40)
nba_ = v_["leagues"]["nba"]
ok("setup: the 45% window does not qualify and the 40% window does for this league", nba_["by"][0.45]["verdict"] == "FAILS" and nba_["by"][0.40]["verdict"] == "QUALIFIES")
ok("...so its floor stays 0.50 (never skips over the failed window)", nba_["floor"] == 0.50 and E.more_prog_floor(now, "nba") == 0.50)
v_ = _gate_for([row(i, played=0.47) for i in range(30)])
ok("a league with all three windows qualifying steps all the way to 35%", v_["leagues"]["nba"]["floor"] == 0.35 and E.more_prog_floor(now, "nba") == 0.35)

# normal-bar evidence for a loosened loss guard is not enough: the stricter t bar (3, not 2) applies, so it must NOT go live
def noisy(base, rows, nm, t_):
    """Every 2nd bet gains 1.0 or loses 0.3 in turn: clear on the normal bar (t about 2.5), under the strict one (3)."""
    if nm == "sl_drop" and t_ == 0.15:
        return [(k, ((1.0 if (i // 2) % 2 == 0 else -0.3) if i % 2 == 0 else 0.0), s_) for i, (k, _, s_) in enumerate(base)]
    return base
ds_ = [(now - 50 * 86400 + i * 86400 * 0.75, noisy([(now - 50 * 86400 + j * 86400 * 0.75, 0.0, 5.0) for j in range(60)], None, "sl_drop", 0.15)[i][1], 5.0) for i in range(60)]
ev_n, ev_s = E.knob_evidence(ds_, 300, None), E.knob_evidence(ds_, 300, None, E.KNOB_EVIDENCE_STRICT)
ok("setup: that evidence passes the normal bar and not the strict one", ev_n["ok"] and not ev_s["ok"] and 2.0 <= ev_n["t"] < 3.0)
fresh()
g, r = tune("sl_drop", 0.15, jdf=noisy)
ok("the stepper: a loosened loss guard with normal-bar-only evidence stays a test and does not go live",
   "sl_drop" not in (g.get("lv") or {}) and r.get(0.15, {}).get("status") != "stepped" and not r.get(0.15, {}).get("unlock"))

# the revert is a tightening back to a proven value: a sale-bar step this week does not hold it back (a non-revert live step it does)
fresh()
st1, g2 = run2(12, 1.5, 20, bar_moved=True)
ok("a revert goes ahead within a week of a sale-bar step (back to the 20-point start)", g2["lgu"].get("done") == "reverted" and g2["lv"].get("sl_drop") == 0.20)
fresh()
real_bar0 = E.sbar_moved_week
E.sbar_moved_week = lambda g_, n_: True
try:
    g, r = tune("sl_drop", 0.15)
finally:
    E.sbar_moved_week = real_bar0
ok("...but a first loosening is held that week (one sell setting moves per league per week)", "sl_drop" not in (g.get("lv") or {}))

# ---- 6d. sl_checks, sl_span and sl_gap start AT their outer bound: they can only loosen back from a tightened value
tests_b = (("sl_checks", 4, 3, 3, 2), ("sl_span", 210, 180, 180, 150), ("sl_gap", 270, 300, 300, 330))
for kn, a, b, c, d_ in tests_b:
    ok(f"lg_bounds_ok({kn}): {a} -> {b} (back toward the start) is a loosening inside its bound", E.lg_bounds_ok(kn, a, b))
    ok(f"lg_bounds_ok({kn}): {c} -> {d_} (past the start) is refused", not E.lg_bounds_ok(kn, c, d_))
ok("sl_span: a jump (240 -> 180) is not a step", not E.lg_bounds_ok("sl_span", 240, 180))
for kn in ("sl_checks", "sl_span", "sl_gap"):
    st_ = K[kn]["start"]
    cands = E.knob_candidates(kn, st_)
    ok(f"{kn} at its start offers no loosening at all (only the stricter side)", cands and not any(E.knob_loosens(kn, st_, t) for t in cands))
for kn, tight, start_ in (("sl_checks", 4, 3), ("sl_span", 210, 180), ("sl_gap", 270, 300)):
    fresh()
    g, r = tune(kn, start_, frm_lv={kn: tight})
    ok(f"{kn} from a tightened {tight}: the only loosening is back to its start {start_}, and it steps there (a real loosening, not a no-op)",
       g["lv"].get(kn) == start_ and r.get(start_, {}).get("status") == "stepped")
    fresh()
    g, r = tune(kn, K[kn]["start"])
    ok(f"{kn} at its start with the best possible evidence: nothing loosens (there is nowhere looser to go)",
       all(not E.knob_loosens(kn, K[kn]["start"], t) for t in (E.knob_candidates(kn, K[kn]["start"]))) and g.get("lv", {}).get(kn) in (None, K[kn]["start"]))

# ---- 7. Undo, Freeze and Back-to-start cover the new steps
fresh()
g, r = tune("sl_drop", 0.15)
ok("a self-loosened step is there to undo", g["lv"].get("sl_drop") == 0.15 and E.fal_view(E.fa_state())["undo"] is not None)
okc, msg = E.ap_undo(now + 10)
ok("Undo takes it back to the 20-point start and holds it", okc and "sl_drop" not in (E.knob_state()["groups"]["nba"].get("lv") or {}))
okc, msg = E.ap_undo(now + 20)
ok("...a second Undo does nothing", okc is False)
okf, _ = E.ap_freeze("knob:sl_drop", True)
ok("Freeze works on a loss guard's own key", okf)
E.ap_freeze("knob:sl_drop", False)

# ---- 8. the status view shows the unlock state
fresh()
V = E.ap_status_view(E.fa_state(), now)
LG = V.get("lossguards") or {}
ok("the status view has a loss-guards row", LG.get("state") in ("steady", "held", "frozen", "unknown") and LG.get("text") and "early" in LG)
ok("...it says the 35% floor in words", "35%" in LG.get("text", ""))
ok("...and says a loosening goes back if the bets after it lose", "goes back if the bets after it lose" in LG.get("text", ""))
marker(False)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("force-off shows as held, in words", LG["state"] == "held" and "turned loosening off" in LG["text"])
marker(raw="{not json")
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("a damaged file shows as unknown, never as 'steady'", LG["state"] == "unknown")
marker()
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.45))
ok("status: a fresh QUALIFIES names the league and its floor", "from 45%" in E.ap_status_view(E.fa_state(), time.time()).get("lossguards")["early"] or
   "from 45%" in E.ap_status_view(E.fa_state(), now).get("lossguards")["early"])
E.ECG_CACHE.update(at=time.time() - 7 * 3600, v=V_("QUALIFIES", nba=0.45))
LGs = E.ap_status_view(E.fa_state(), time.time()).get("lossguards")
ok("status: the same verdict 7 hours old is NOT shown as backing anything (the sell path ignores it too)", "from 45%" not in LGs["early"] and "no fresh look" in LGs["early"])
ok("status: the early-cut line is plain English, no 'not before' or would-cut jargon (#194)", "earliest point in a game" in LGs["early"] and "not before" not in LGs["early"] and "would-cut" not in LGs["early"])
E.ECG_CACHE.update(at=0.0, v=None)
fresh()
tune("sl_drop", 0.15)
LG = E.ap_status_view(E.fa_state(), now).get("lossguards")
ok("a league where a guard has loosened is listed in words", any("smaller fall" in x["text"] for x in LG["leagues"]))
ok("...and the plain status lines carry it", any("[Loss guards]" in x for x in E.ap_status_lines(E.ap_status_view(E.fa_state(), now))))
fresh()


# ---- 9. the live early-cut rule: stop_loss_leg and singles B below 50% of the game
BT = "KXNBAGAME-26NOV19LALBOS-LAL"
SPT = "KXNBASPREAD-26NOV19LALBOS-LAL5"
E.CFG.update(smart_sell=True, ride=2, take_profit=0, lock_trail=False, stop_loss=False, auto_hedge=False, auto_cap=50, stop_loss_mode="tune", auto_sell=True)
json.dump({"nba": {"n": 45, "floor": 1.5, "lam": 1.0, "loss": None, "n_": 1, "sl_n": 60}, "_at": now}, open(E.SMART_FILE, "w")); E.SMART_CACHE["at"] = 0
E.PREGAME = os.path.join(E.HERE, "pregame.json"); E.save_json(E.PREGAME, {BT: 0.6})
SCx = {"frac": 0.55}                                   # share LEFT: 0.55 left = 45% played
scn = lambda: {"state": "in", "frac": SCx["frac"], "detail": "Q3 5:00", "brk": False, "me": 20, "opp": 35, "wp": 0.1}
E.fresh_live_score = lambda tk, side, now=None, loose=False: (scn(), "")
E.leg_score = lambda l: scn()
E.SCORES_BY["nba"] = {"at": now, "by": {}}
E.leg_start = lambda l, s: E.dt.datetime.fromtimestamp(now - 3600, E.dt.timezone.utc)
E.hands_off = lambda t: False
MQ = {"v": 0.05}
real_model = E._ecs_model
E._ecs_model = lambda ticker, pre, sc: MQ["v"]
E.ECS["on"] = False                                    # (the shadow recorder is not what this section is about)

def sll(tk, left, mq=0.05, book=True, pr=None, bid=0.12, ask=0.14):
    SCx["frac"] = left; MQ["v"] = mq
    E.BOOK_DEPTH.clear()
    if book:
        E.BOOK_DEPTH[tk] = (now, {"bid": bid, "ask": ask, "spread": round(ask - bid, 4)})
    return E.stop_loss_leg(tk, "yes", 0.6, 0.13, pr or {"prog": 0.45, "drop": 0.2, "key": None, "early": True}, now)
EARLY = "too early in the game"
ok("stop_loss_leg at 45% played, early mark, model says cut and a fresh two-sided book: it may act", sll(BT, 0.55) == (True, ""))
ok("...the model chance too high for the bid (worth holding): held 'too early'", sll(BT, 0.55, mq=0.20) == (False, EARLY))
ok("...no fresh book copy in memory: held", sll(BT, 0.55, book=False) == (False, EARLY))
ok("...a one-sided book: held", sll(BT, 0.55, bid=0.12, ask=0.99) == (False, EARLY))
ok("...a book wider than LIVE_SPREAD: held", sll(BT, 0.55, bid=0.10, ask=0.20) == (False, EARLY))
ok("...no model chance for this pick (not a modelled win pick): held", sll(BT, 0.55, mq=None) == (False, EARLY))
E._ecs_model = real_model
ok("an unlocked bet kind that has NO model (a spread pick) stays held until 50%: the real model returns None and the cut waits",
   real_model(SPT, 0.6, scn()) is None and sll(SPT, 0.55, mq=None) == (False, EARLY) and E.early_cut_live(SPT, "yes", 0.6, scn(), now) is False)
E._ecs_model = lambda ticker, pre, sc: MQ["v"]
ok("under its own clock (44% played, clock 45%): held whatever the model says", sll(BT, 0.56) == (False, EARLY))
ok("at 50% played the normal cut applies with no model needed (the old behaviour)", sll(BT, 0.50, mq=None, book=False, pr={"prog": 0.50, "drop": 0.2, "key": None}) == (True, ""))
ok("with a clock of 45% but NO early mark the live rule is not asked (stoploss_params always sets the mark)",
   sll(BT, 0.55, mq=None, book=False, pr={"prog": 0.45, "drop": 0.2, "key": None}) == (True, ""))

# singles B end to end at 45% played: held unless this league's record QUALIFIES (fresh) AND the live model condition holds
E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lv": {"sl_prog": 0.45}, "lat": {"sl_prog": now - 90 * 86400}, "v": {}}}, "brake": {}, "settings": {}})
E.KNOB_STATE_CACHE["d"] = None
E.CFG["knobs_live"] = True; E.save_json(E.MAIN_SAVED, {"knobs_live": True}); E.KNOB_SWITCH["on"] = None

def b_would(left, mq=0.05, book=True, n=5, pre=0.6):
    SCx["frac"] = left; MQ["v"] = mq
    E.MINE.get("sl_streak", {}).clear()
    E.save_json(E.PREGAME, {BT: pre})
    x = {"t": BT, "side": "yes", "state": "live", "n": 10, "cost": 6.0, "label": "Lakers", "kind": "win", "sport": "nba", "chance": 0.12}
    m = {"yes_bid_dollars": "0.12", "yes_ask_dollars": "0.14"}
    out = []
    for i in range(n):
        base = now + i * 200
        E.SCORES_BY["nba"]["at"] = base
        E.SINGLES["mk_at"] = {BT: base - 1}
        E.BOOK_DEPTH.clear()
        if book:
            E.BOOK_DEPTH[BT] = (base, {"bid": 0.12, "ask": 0.14, "spread": 0.02})
        out.append(E.more_eval(x, m, base)["b"])
    return any(b["would"] for b in out), out[-1]["why"]

E.ECG_CACHE.update(at=0.0, v=None)
ok("control (the harness works): B cuts a sliding single at 60% played with no early-cut record at all", b_would(0.40, mq=None, book=False)[0])
ok("B at 45% played with NO verdict: held (it keeps its 50% start)", not b_would(0.55)[0])
for label, v, at in (("a verdict against it (a verdict against it)", V_("FAILS", nba=0.50), now), ("COLLECTING", V_("COLLECTING", nba=0.50), now),
                     ("an unreadable record", V_("UNREADABLE"), now), ("a STALE QUALIFIES (older than 6 h)", V_("QUALIFIES", nba=0.45), now - E.ECG["ttl"] - 600),
                     ("another league's QUALIFIES only", V_("QUALIFIES", nfl=0.45), now)):
    E.ECG_CACHE.update(at=at, v=v)
    ok(f"B at 45% played with {label}: held", not b_would(0.55)[0])
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.45))
ok("B at 45% played with a fresh QUALIFIES for its league AND the live model condition: allowed", b_would(0.55)[0])
ok("...the model chance too high for the bid: held", not b_would(0.55, mq=0.20)[0])
ok("...no model chance: held", not b_would(0.55, mq=None)[0])
ok("...no fresh two-sided book in memory: held", not b_would(0.55, book=False)[0])
ok("...before its own 45% clock (44% played): held even with everything else", not b_would(0.56)[0])
ok("...and the drop guard still applies below 50% (price barely under pregame): held", not b_would(0.55, pre=0.20)[0])
E.save_json(E.KNOBS_FILE, {"groups": {"nba": {"lv": {"sl_prog": 0.35, "sl_drop": 0.10}, "lat": {"sl_prog": now - 90 * 86400, "sl_drop": now - 90 * 86400}, "v": {}}},
                           "brake": {}, "settings": {}})
E.KNOB_STATE_CACHE["d"] = None
E.ECG_CACHE.update(at=now, v=V_("QUALIFIES", nba=0.35))
ok("B never takes a looser drop than the 20-pt start, whatever a league saved (10 pts saved, price only 12 pts under pregame: held)",
   not b_would(0.60, pre=0.25)[0])
ok("...and a fall of 47 pts is far enough", b_would(0.60)[0])
E.ECG_CACHE.update(at=0.0, v=None)
E.save_json(E.KNOBS_FILE, {}); E.KNOB_STATE_CACHE["d"] = None
E._ecs_model = real_model
E.BOOK_DEPTH.clear()

print("done")
