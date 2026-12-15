# CHECK: group=engine
# The measure-only 15-minute commodity SCALP study: engine c15_tob recorder (kill switch scalp15_record_off, cadence, bounds),
# tools/scalp15_report.py (fee, fill model, exits, events, search, guard, verdicts) and tools/scalp15_backfill.py. No network, no order code.
#  A recorder: sizes, cadence (gold 5 s, others 10 s, c15_snap still 15 s), kill switch, bounds
#  B fee maths   C taker round trip: touch vs through, no same-tick fill, stop / time / end exits, settle
#  D maker round trip   E events: first touch per level, early-window control, NO mirror, state tags
#  F planted edge is found, noise is not, verdicts, split, interval   G report end to end, read-only   H backfill rows
#  I isolation (no order or account path)   M break-and-run mutants (the tests must notice a broken fill model or fee)
import os, re, sys, json, io, tempfile, sqlite3, importlib.util, traceback, datetime as dt, random, contextlib, hashlib
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
DBP = os.path.join(tempfile.mkdtemp(), "h.db")
E.store_open(DBP); E.HERE = tempfile.mkdtemp()
ok = lambda n, c, *why: print(("PASS " if c else "FAIL ") + n + ("" if c or not why else f" {why}"))
REPO = os.environ.get("REPO") or os.path.abspath("../..")
NOW = 1_800_000_000.0
REAL = {k: getattr(E, k) for k in ("fetch_series_raw", "shadow_cooling", "shadow_jitter", "_shadow_sleep")}
sys.path.insert(0, os.path.join(REPO, "tools"))


def load_tool(name):
    sp = importlib.util.spec_from_file_location(name, os.path.join(REPO, "tools", name + ".py"))
    m = importlib.util.module_from_spec(sp); sys.modules[name] = m; sp.loader.exec_module(m)
    return m


R = load_tool("scalp15_report")
BF = load_tool("scalp15_backfill")


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).isoformat()


def mk(series="KXGOLD15M", yb=0.30, ya=0.32, open_in=-300, close_in=600, **kw):
    m = {"ticker": f"{series}-26DEC0810{int(NOW + close_in) % 1000}-15", "event_ticker": f"{series}-X", "status": "active",
         "open_time": iso(NOW + open_in), "close_time": iso(NOW + close_in), "floor_strike": 3787.3, "volume_fp": "123.50",
         "last_price_dollars": "0.3100", "yes_bid_dollars": f"{yb:.4f}", "yes_ask_dollars": f"{ya:.4f}",
         "no_ask_dollars": f"{1 - yb:.4f}", "no_bid_dollars": f"{1 - ya:.4f}", "yes_bid_size_fp": "1265.36", "yes_ask_size_fp": "786.99"}
    m.update(kw)
    return m


def saved(body):
    """Write the shared settings file the kill switch reads (None = remove it)."""
    if os.path.exists(E.MAIN_SAVED):
        os.remove(E.MAIN_SAVED)
    if body is not None:
        open(E.MAIN_SAVED, "w").write(body if isinstance(body, str) else json.dumps(body))


def reset(off=False):
    for k, v in REAL.items():
        setattr(E, k, v)
    saved(None)
    E.CFG["commodity15_shadow"] = True
    E.CFG["scalp15_record_off"] = off
    E.C15.update(series={"KXGOLD15M": {}, "KXSILVER15M": {}}, info={}, disc_at=NOW + 10 ** 9, pause_until=0.0, errs=0, pruned=0.0, tbl=None, tob_pruned=0.0)
    E.C15["last"].clear(); E.C15["snap_last"].clear()
    for t in ("c15_snap", "c15_result", "c15_tob"):
        E.store_x(f"drop table if exists {t}")
    E.shadow_jitter = lambda: 0.0
    E._shadow_sleep = lambda x: None
    E.shadow_cooling = lambda: False


def has(t):
    return bool(E.store_rows("select name from sqlite_master where name=?", (t,)))


def tobs():
    return E.store_rows("select * from c15_tob order by id") if has("c15_tob") else []


def snaps():
    return E.store_rows("select * from c15_snap order by id") if has("c15_snap") else []


def section(name, fn):
    try:
        fn()
    except Exception:
        print("FAIL " + name + " raised: " + traceback.format_exc().strip().splitlines()[-1])
    finally:
        for k, v in REAL.items():
            setattr(E, k, v)
        saved(None)


def a_recorder():
    reset()
    plan = E.c15_plan([mk()], "KXGOLD15M", NOW)
    ok("A plan carries the top-of-book sizes", plan[0]["yes_bid_sz"] == 1265.36 and plan[0]["yes_ask_sz"] == 786.99, plan)
    ok("A a missing or junk size is None, not an error", E.c15_plan([mk(yes_bid_size_fp="x", yes_ask_size_fp=None)], "KXGOLD15M", NOW)[0]["yes_bid_sz"] is None)
    ok("A tob rows are written with src live and no hi/lo", E.c15_tob_write(plan, NOW) == 1 and tobs()[0]["src"] == "live" and tobs()[0]["bid_hi"] is None
       and tobs()[0]["yes_bid"] == 0.30 and tobs()[0]["yes_ask_sz"] == 786.99 and tobs()[0]["tin"] == 300.0)
    reset()
    E.fetch_series_raw = lambda s, **k: [mk(s)]
    E.c15_run(NOW)
    ok("A first pass: a snapshot and a tob row per series", len(snaps()) == 2 and len(tobs()) == 2, (len(snaps()), len(tobs())))
    E.c15_run(NOW + 6)
    got = [r["series"] for r in tobs()]
    ok("A gold is read again after 5 s, silver is not (10 s)", got.count("KXGOLD15M") == 2 and got.count("KXSILVER15M") == 1, got)
    E.c15_run(NOW + 11)
    ok("A silver after 10 s", [r["series"] for r in tobs()].count("KXSILVER15M") == 2)
    ok("A the original c15_snap keeps its own 15 s clock", len(snaps()) == 2, len(snaps()))
    E.c15_run(NOW + 16)
    ok("A c15_snap rows again after 15 s", len(snaps()) >= 3, len(snaps()))
    for body, want, nm in ((None, True, "default on"), ({"scalp15_record_off": False}, True, "false"), ({"scalp15_record_off": True}, False, "true"),
                           ("{junk", False, "unreadable file"), ({"scalp15_record_off": "no"}, False, "junk value"), ({"scalp15_record_off": 0}, True, "0")):
        reset(); saved(body)
        E.fetch_series_raw = lambda s, **k: [mk(s)]
        E.c15_run(NOW)
        ok(f"A kill switch {nm}: tob rows {'written' if want else 'not written'}", (len(tobs()) > 0) == want and len(snaps()) == 2, (len(tobs()), body))
    reset(off=True)
    E.fetch_series_raw = lambda s, **k: [mk(s)]
    E.c15_run(NOW); E.c15_run(NOW + 6)
    ok("A switch off: legacy 15 s behaviour exactly (no tob rows, snapshots on the 15 s clock)", tobs() == [] and len(snaps()) == 2)
    reset()
    plan = E.c15_plan([mk()], "KXGOLD15M", NOW)
    E.C15["scalp_max_rows"] = 5
    for i in range(14):
        E.c15_tob_write(plan, NOW + i * 700)
    ok("A the row cap bounds c15_tob", len(tobs()) < 14 and len(tobs()) <= 7, len(tobs()))
    E.C15["scalp_max_rows"] = 600_000
    reset()
    E.c15_tob_write(plan, NOW - 8 * 86400); E.c15_tob_write(plan, NOW)
    ok("A rows older than 7 days are pruned", [r["ts"] for r in tobs()] == [NOW], [r["ts"] for r in tobs()])
    ok("A retention and cap constants", E.C15["scalp_keep_days"] == 7 and E.C15["scalp_max_rows"] == 600_000)
    src = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    ok("A the switch defaults to False (recording on)", re.search(r'"scalp15_record_off": False,', src) is not None)


def b_fee():
    f = R.fee_c
    ok("B 10 contracts at 50c: ceil(17.5)=18 cents = 1.8 each", abs(f(0.5, 10) - 1.8) < 1e-9, f(0.5, 10))
    ok("B 1 contract at 50c rounds UP to 2 cents", abs(f(0.5, 1) - 2.0) < 1e-9, f(0.5, 1))
    ok("B 10 at 20c: ceil(11.2)=12 -> 1.2", abs(f(0.2, 10) - 1.2) < 1e-9)
    ok("B exact cent boundary does not round up (100 at 50c = 175 exactly)", abs(f(0.5, 100) - 1.75) < 1e-9, f(0.5, 100))
    ok("B symmetric in p", abs(f(0.3, 10) - f(0.7, 10)) < 1e-9)
    ok("B the edges and junk cost nothing", f(0.0) == 0 and f(1.0) == 0 and f(None) == 0 and f(0.5, 0) == 0)
    ok("B the maker coefficient scales it (0.0175 at 50c x10 = ceil(4.375)=5 -> 0.5)", abs(f(0.5, 10, 0.0175) - 0.5) < 1e-9, f(0.5, 10, 0.0175))
    ok("B a coefficient of 0 is free", f(0.5, 10, 0.0) == 0)


def T(*rows):
    """Ticks (tin, tleft, bid, ask, bid_hi, ask_lo, bsz, asz) from (minute, bid, ask, bid_hi, ask_lo)."""
    return [(m * 60.0, 900.0 - m * 60.0, b, a, bh, al, None, None) for m, b, a, bh, al in rows]


def flat(bid, ask, ms):
    return [(m, bid, ask, bid, ask) for m in ms]


def stop_idx(v):
    return max(i for i, x in enumerate(v) if x[1] >= R.STOP_LEFT)


def c_taker():
    v = T((5, .49, .50, .49, .50), (6, .49, .50, .53, .50), (7, .45, .46, .46, .45), *flat(.45, .46, (8, 9)), *flat(.44, .45, (10,)), *flat(.43, .44, (11, 12, 13)), *flat(.42, .43, (14,)))
    s = stop_idx(v)
    f, net = R.trip(v, 0, .50, s, 3, 0.0)
    ok("C touch fill: the later tick's bid high reached +3c -> filled, net = 3 - entry fee", f == 1 and abs(net - (3 - R.fee_c(.50, 10))) < 1e-9, (f, net))
    f, net = R.trip(v, 0, .50, s, 3, R.THROUGH)
    ok("C through fill needs 1c more: the same tick does NOT fill conservatively", f == 0, (f, net))
    xb = v[s][2]
    ok("C an unfilled hold exits at the last bid and pays BOTH taker fees", abs(net - ((xb - .50) * 100 - R.fee_c(.50, 10) - R.fee_c(xb, 10))) < 1e-9, net)
    ok("C +2c through: bid high .53 >= .52 + .01 fills", R.trip(v, 0, .50, s, 2, R.THROUGH)[0] == 1)
    v2 = T((5, .49, .50, .60, .50), *flat(.45, .46, range(6, 10)), *flat(.44, .45, (10,)), *flat(.43, .44, (11, 12, 13)), *flat(.42, .43, (14,)))
    ok("C the ENTRY tick's own bid high never fills the sell (no look-ahead)", R.trip(v2, 0, .50, stop_idx(v2), 3, 0.0)[0] == 0)
    f, net = R.trip(v, 0, .50, s, 6, 0.0, exit_mode="settle", win=1)
    ok("C settle exit: a win pays +50c less the entry fee, no exit fee", f == 0 and abs(net - (50 - R.fee_c(.5, 10))) < 1e-9, net)
    ok("C settle exit: a loss pays -50c less the entry fee", abs(R.trip(v, 0, .50, s, 6, 0.0, exit_mode="settle", win=0)[1] - (-50 - R.fee_c(.5, 10))) < 1e-9)
    vh = T((5, .96, .97, .99, .96), *flat(.96, .97, range(6, 15)))
    ok("C a target above 99.5c cannot fill", R.trip(vh, 0, .97, stop_idx(vh), 3, 0.0)[0] == 0)
    # exits
    v3 = T((5, .49, .50, .49, .50), (6, .48, .49, .48, .49), (7, .46, .47, .60, .47), *flat(.46, .47, range(8, 15)))
    s3 = stop_idx(v3)
    f, net = R.trip(v3, 0, .50, s3, 5, 0.0, m=3)
    ok("C a 3c stop sells at the breaching tick's bid (.46 <= .47) with a taker fee", f == 0 and abs(net - ((.46 - .50) * 100 - R.fee_c(.5, 10) - R.fee_c(.46, 10))) < 1e-9, (f, net))
    ok("C a stop and a fill on the SAME tick: the stop wins (worst case)", f == 0)
    ok("C the same trade with no stop fills at +5 on that tick", R.trip(v3, 0, .50, s3, 5, 0.0)[0] == 1)
    ok("C a wide 10c stop is not breached, so the trade fills", R.trip(v3, 0, .50, s3, 5, 0.0, m=10)[0] == 1)
    v4 = T((5, .49, .50, .49, .50), (6, .49, .50, .49, .50), (7, .49, .50, .49, .50), (8, .49, .50, .59, .50), *flat(.49, .50, range(9, 15)))
    f, net = R.trip(v4, 0, .50, stop_idx(v4), 5, 0.0, hold=180.0)
    ok("C a time exit 3 minutes in: the fill ON the exit tick still counts", f == 1)
    ok("C a time exit before the fill sells at the bid", R.trip(v4, 0, .50, stop_idx(v4), 5, 0.0, hold=120.0)[0] == 0)
    ok("C exit_point: stop, time, end", R.exit_point(v3, 0, .50, s3, 3, None)[1] == "stop" and R.exit_point(v4, 0, .50, stop_idx(v4), None, 120.0)[1] == "time"
       and R.exit_point(v4, 0, .50, stop_idx(v4), None, None)[1] == "end")
    mf = R.excursion(v3, 0, s3)
    ok("C excursion: best bid high after entry minus the ask (+10c), adverse by sampled bid (4c)", abs(mf[2] - 10.0) < 1e-6 and abs(mf[3] - 4.0) < 1e-6, mf)


def d_maker():
    v = T((5, .40, .42, .40, .42), (6, .40, .42, .41, .40), (7, .40, .42, .46, .42), *flat(.38, .40, range(8, 15)))
    s = stop_idx(v)
    w = max(i for i, x in enumerate(v) if x[1] >= R.BUY_WAIT_LEFT)
    j = R.maker_buy(v, 0, w, s, 0.0)
    ok("D touch: the ask low reached our bid at minute 6 -> bought there", j == 1, j)
    ok("D through: the ask only TOUCHED our bid, so no conservative buy fill", R.maker_buy(v, 0, w, s, R.THROUGH) is None)
    f, net = R.trip(v, j, .40, s, 5, 0.0, fin=0.0)
    ok("D the sell (+5) fills on a LATER tick (minute 7), maker both ways: net +5", f == 1 and abs(net - 5) < 1e-9, (f, net))
    ok("D a maker fee sensitivity charges the resting sell", R.trip(v, j, .40, s, 5, 0.0, fin=0.0, mcoef=0.0175)[1] < 5)
    v2 = T((5, .40, .42, .40, .42), (6, .40, .42, .60, .39), *flat(.38, .40, range(7, 15)))
    j2 = R.maker_buy(v2, 0, 2, stop_idx(v2), 0.0)
    ok("D the sell cannot fill on the SAME tick the buy filled (order inside a minute unknown)", j2 == 1 and R.trip(v2, j2, .40, stop_idx(v2), 5, 0.0, fin=0.0)[0] == 0)
    ok("D a buy never fills after the cancel time", R.maker_buy(T((5, .40, .42, .40, .42), (6, .40, .42, .40, .42), (7, .40, .42, .46, .39), *flat(.38, .40, range(8, 15))), 0, 1, 12, 0.0) is None)


def win(day, ticks, result=1, tk=None):
    return {"ticker": tk or f"W{day}{random.random()}", "series": "KXGOLD15M", "day": day, "close_ts": 0, "result": result, "ticks": ticks}


def e_events():
    ticks = T((2, .30, .31, .30, .31), (4, .50, .52, .50, .52), (5, .50, .52, .50, .52), (6, .52, .54, .52, .54), *flat(.50, .52, range(7, 15)))
    ev = R.build_events(win("2026-12-01", ticks))
    t = [e for e in ev if e["mode"] == "T"]
    lv = [(e["side"], e["lvl"]) for e in t if not e["early"]]
    ok("E each level is entered once per side (first touch)", len(lv) == len(set(lv)) and ("YES", 52) in lv and ("YES", 54) in lv, lv)
    ok("E the minute-2 entry is the early CONTROL, flagged", any(e["early"] and e["lvl"] == 31 for e in t))
    ok("E the NO side is the mirror: YES bid .50 is NO ask .50", ("NO", 50) in lv, lv)
    ok("E nothing is entered with under 2 minutes left", all(e["tleft"] >= R.ENTRY_MIN_LEFT for e in ev))
    ok("E state tags exist", all(e["arr"] in ("down", "up", "flat", "na") and e["vol"] in ("calm", "choppy", "na") for e in ev))
    ok("E state tags: every event is in 'any' and a time and spread cell", all({"any"} <= set(R.tags(e)) and len(R.tags(e)) >= 3 for e in ev))
    ok("E maker events key on the BID level", any(e["lvl"] == 50 and e["side"] == "YES" for e in ev if e["mode"] == "M"))
    ok("E every event carries all combinations", all(len(e["net"]) == R.NC and len(e["sf"]) == R.NC for e in ev) and R.NC == 20 * 6 + 20)
    ok("E taker events know how far price ran after them, maker events do not", all(e["mfe"] is not None for e in t) and all(e["mfe"] is None for e in ev if e["mode"] == "M"))
    ok("E a window with no stop tick gives no events", R.build_events(win("d", T((14, .5, .52, .5, .52)))) == [])
    ok("E the conservative fill rate is never above the optimistic one (hold)", all(e["sf"][R.CI[("c", k, "hold")]] <= e["sf"][R.CI[("o", k, "hold")]] for e in ev for k in R.KS))


def planted(days, per_day, edge, seed=3):
    """edge: every window's level-50 buy is followed by a +8c bid high; otherwise a spread-2c noise walk."""
    rng = random.Random(seed)
    ws = []
    for d in range(days):
        day = f"2026-12-{d + 1:02d}"
        for _ in range(per_day):
            if edge:
                rows = [(4, .49, .50, .49, .50), (5, .49, .50, .58, .50)] + flat(.49, .50, range(6, 15))
            else:
                p = 0.50
                rows = []
                for m in range(4, 15):
                    p = min(.9, max(.1, p + rng.choice((-.04, -.02, .02, .04))))
                    b = round(p - .01, 2)
                    rows.append((m, b, round(b + .02, 2), round(b + rng.choice((0, 0, .01, .02)), 2), round(b + .02 - rng.choice((0, 0, .01, .02)), 2)))
            ws.append(win(day, T(*rows), result=rng.choice((0, 1))))
    return ws


def events_of(ws):
    out = []
    for w in ws:
        out += R.build_events(w)
    return out


def f_search():
    S = R.search(events_of(planted(12, 30, True)), boot=200)
    c = [r for r in S["sel"] if r["verdict"] == "CANDIDATE"]
    ok("F planted edge: it is found and judged CANDIDATE out of sample, at the planted level", c and any(r["mode"] == "T" and 48 <= r["lvl"] <= 52 for r in c), [(r["lvl"], r["k"], r["verdict"]) for r in S["sel"][:3]])
    ok("F planted edge: the test days are the last 30%", S["test"] == S["days"][-4:] and len(S["train"]) == 8, (S["train"], S["test"]))
    ok("F the bookkeeping counts the whole search (states x modes x k x exits x levels)", S["nominal"] == 10 * 2 * 20 * 6 * 99 and S["s_eff"] >= 1 and S["testable"] > 0)
    S = R.search(events_of(planted(12, 30, False)), boot=200)
    ok("F noise world: nothing is CANDIDATE", not any(r["verdict"] == "CANDIDATE" for r in S["sel"]), [(r["state"], r["mode"], r["lvl"], r["k"]) for r in S["sel"] if r["verdict"] == "CANDIDATE"][:3])
    ok("F noise world: the best-looking list is only ever 'not proven' material and is bounded", len(S["best"]) <= 60)
    ok("F verdict: COLLECTING when the test sample is small", R.verdict(30, 4, 2.0, 0.5, 3.0, 1.0, 1.0) == "COLLECTING")
    ok("F verdict: COLLECTING when the interval straddles zero", R.verdict(500, 4, 1.0, -0.5, 2.0, 1.0, 1.0) == "COLLECTING")
    ok("F verdict: NO EDGE when the mean is not positive", R.verdict(500, 4, -0.1, -1.0, 0.8, 0.5, 1.0) == "NO EDGE" and R.verdict(500, 4, 0.0, -1.0, 1.0, 0.5, 1.0) == "NO EDGE")
    ok("F verdict: NO EDGE when the whole interval is below zero", R.verdict(500, 4, 0.2, -2.0, -0.1, 0.5, 1.0) == "NO EDGE")
    ok("F verdict: CANDIDATE needs n, days, lower end, consistency and a positive centre", R.verdict(150, 4, 1.0, 0.2, 2.0, 0.8, 0.5) == "CANDIDATE"
       and R.verdict(99, 4, 1.0, 0.2, 2.0, 0.8, 0.5) == "COLLECTING" and R.verdict(150, 2, 1.0, 0.2, 2.0, 0.8, 0.5) == "COLLECTING"
       and R.verdict(150, 4, 1.0, 0.2, 2.0, 0.5, 0.5) == "COLLECTING" and R.verdict(150, 4, 1.0, 0.2, 2.0, 0.8, -0.5) == "COLLECTING"
       and R.verdict(150, 4, 1.0, 0.2, 2.0, 0.8, None) == "COLLECTING")
    d = {"a": [10.0, 10, 10, 5], "b": [10.0, 10, 10, 5], "c": [10.0, 10, 10, 5], "d": [10.0, 10, 10, 5]}
    lo, hi = R.boot_interval(d, list(d), 0.99, 200)
    ok("F the day bootstrap of a constant is that constant", abs(lo - 1.0) < 1e-9 and abs(hi - 1.0) < 1e-9)
    ok("F one day cannot make an interval", R.boot_interval({"a": [1.0, 1, 1, 1]}, ["a"])[0] == float("-inf"))
    days = ["d3", "d1", "d2", "d4", "d5", "d6", "d7", "d8", "d9", "d10"]
    ok("F day split: 70/30 in time order", R.split_days(days) == (sorted(days)[:7], sorted(days)[7:]))
    sw = [win("d", T((4, .40, .42, .40, .42), (5, .50, .52, .50, .52), (6, .40, .42, .40, .42), (7, .50, .52, .50, .52), (8, .41, .43, .41, .43)))]
    ok("F oscillation 41<->51 crosses the 46c edge 4 times = 2 round trips", abs(R.vol_profile(sw)[46]["cycles"] - 2.0) < 1e-9, R.vol_profile(sw).get(46))


def make_db(path, ws):
    con = sqlite3.connect(path)
    for s in BF.DDL:
        con.execute(s)
    for i, w in enumerate(ws):
        o = 1_700_000_000 + i * 1000
        w["ticker"] = f"KXGOLD15M-T{i}"
        close = o + 900 + int(w["day"][-2:]) * 86400
        for t in w["ticks"]:
            con.execute(BF.INS, (o + t[0], "KXGOLD15M", w["ticker"], o, close - 900 + 900, t[2], t[3], None, None, None, None, None, t[0], 900 - t[0], t[4], t[5], "candle"))
        con.execute("insert into c15_result values(?,?,?,?,?,?,?,?,?)", (w["ticker"], "KXGOLD15M", "e", o, close, None, None, w["result"], None))
    con.commit(); con.close()


def g_report():
    p = os.path.join(tempfile.mkdtemp(), "s.db")
    make_db(p, planted(10, 40, True))
    before = hashlib.sha1(open(p, "rb").read()).hexdigest()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = R.main(["--db", p, "--boot", "100"])
    out = buf.getvalue()
    ok("G the report runs and prints RESULT lines", rc == 0 and "RESULT scalp_verdict" in out and "RESULT scalp_data" in out and "RESULT scalp_search" in out, out[:300])
    ok("G it states the search size, bands and expected false positives", "cells_possible=237600" in out and "independent_bands=" in out and "expected_false_candidates_without_guard" in out)
    ok("G it prints the early-window CONTROL, the MFE distribution, the volatility profile and the not-proven list", "early_window_CONTROL" in out and "scalp_mfe" in out
       and "VOLATILITY PROFILE" in out and "NOT PROVEN" in out)
    ok("G it prints k up to 20 and the stop exits", "20:" in out and "exit=stop5" in out and "exit=time3m" in out)
    ok("G it states granularity and the missing underlying", "GRANULARITY" in out and "NO UNDERLYING PRICE" in out)
    ok("G the file is byte-identical afterwards (read-only)", hashlib.sha1(open(p, "rb").read()).hexdigest() == before)
    try:
        con = sqlite3.connect("file:" + p + "?mode=ro", uri=True); con.execute("insert into c15_result values('x','x','x',1,1,1,1,1,1)"); wrote = True
    except sqlite3.OperationalError:
        wrote = False
    ok("G the read-only open refuses a write", not wrote)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        R.main(["--db", p, "--boot", "50", "--src", "live"])
    ok("G a source with no rows says COLLECTING and does not crash", "COLLECTING" in buf.getvalue())
    q = os.path.join(tempfile.mkdtemp(), "e.db"); sqlite3.connect(q).close()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        R.main(["--db", q])
    ok("G a database with no tables is COLLECTING", "COLLECTING" in buf.getvalue())
    ok("G the planted-edge world ends with a CANDIDATE verdict", "CANDIDATE cells=" in out, [l[:160] for l in out.splitlines() if "scalp_verdict" in l])


def h_backfill():
    o = 1_800_000_000
    m = {"ticker": "KXGOLD15M-A", "open_time": iso(o), "close_time": iso(o + 900), "floor_strike": 3700.5}
    c = [{"end_period_ts": o + 60, "yes_bid": {"close_dollars": "0.4000", "high_dollars": "0.4500"}, "yes_ask": {"close_dollars": "0.4200", "low_dollars": "0.3900"},
          "price": {"close_dollars": "0.4100"}, "volume_fp": "5.00"},
         {"end_period_ts": o + 120, "yes_bid": {"close_dollars": "0.5000"}, "yes_ask": {"close_dollars": "0.4000"}},
         {"end_period_ts": o + 180, "yes_bid": {"close_dollars": None}, "yes_ask": {"close_dollars": "0.4000"}},
         {"end_period_ts": o + 960, "yes_bid": {"close_dollars": "0.4000"}, "yes_ask": {"close_dollars": "0.4200"}}]
    rows = BF.candle_tob_rows("KXGOLD15M", m, c)
    ok("H candle rows keep the minute's bid high and ask low", len(rows) == 1 and rows[0][14] == 0.45 and rows[0][15] == 0.39 and rows[0][16] == "candle", rows)
    ok("H crossed, one-sided and out-of-window candles are dropped", len(rows) == 1)
    odd = BF.candle_tob_rows("S", m, [{"end_period_ts": o + 60, "yes_bid": {"close_dollars": "0.4", "high_dollars": "0.3"}, "yes_ask": {"close_dollars": "0.42", "low_dollars": "0.5"}}])
    ok("H the high is never below the close, the low never above", odd[0][14:16] == (0.4, 0.42))
    E.store_x("drop table if exists c15_tob"); E.C15["tbl"] = None
    E._c15_tables()
    eng_cols = [r["name"] for r in E.store_rows("pragma table_info(c15_tob)")]
    con = sqlite3.connect(":memory:"); [con.execute(s) for s in BF.DDL]
    bf_cols = [r[1] for r in con.execute("pragma table_info(c15_tob)")]
    ok("H the engine table and the backfill table match column for column", eng_cols == bf_cols, (eng_cols, bf_cols))
    ok("H the backfill only uses the allowlisted public GET helper", BF.cb.allowed("/markets") and not BF.cb.allowed("/portfolio/orders"))


def i_isolation():
    eng = open(os.path.join(REPO, "nfl_combo_planner.py")).read()
    a = eng.index("def c15_tob_write"); b = eng.index("def c15_run")
    blk = eng[a:b] + eng[eng.index("def _scalp_on"):eng.index("def _c15_on")]
    for f in ("tools/scalp15_report.py", "tools/scalp15_backfill.py"):
        t = open(os.path.join(REPO, f)).read()
        ok(f"I {f} has no order or account path", not re.search(r"portfolio|place_order|create_order|kalshi_send|private_key|api_key|balance", t, re.I), f)
        ok(f"I {f} never imports the engine", "nfl_combo_planner" not in t)
    ok("I the recorder block has no order or account path", not re.search(r"portfolio|order|kalshi_send|balance", blk, re.I), re.findall(r"portfolio|order|kalshi_send|balance", blk, re.I)[:3])
    ok("I the report opens files read-only", "mode=ro" in open(os.path.join(REPO, "tools/scalp15_report.py")).read())
    outside = re.sub(r"# =+ History size guard.*?(?=\ndef _hours_to\()", "", eng.replace(eng[eng.index("# ================================================================ 15-minute commodity window shadow"):eng.index("# ================================================================ Polymarket price shadow (record only)")], ""), flags=re.S)   # (#1307) the history size guard block is hygiene shared by every recorder
    ok("I nothing outside the block reads c15_tob", "c15_tob" not in outside)


def mutant(name, patch, detect):
    """Break-and-run: with the real code `detect` must be True; with `patch` applied it must turn False (the tests notice the breakage)."""
    real = detect()
    undo = patch()
    try:
        broken = detect()
    except Exception:
        broken = False
    finally:
        undo()
    ok(f"M mutant killed: {name}", real is True and broken is False, (real, broken))


def patched(mod, name, new):
    old = getattr(mod, name)
    setattr(mod, name, new)
    return lambda: setattr(mod, name, old)


def m_mutants():
    import math
    R._fee0 = R.fee_c
    fee_ok = lambda: abs(R.fee_c(0.5, 1) - 2.0) < 1e-9 and abs(R.fee_c(0.5, 10) - 1.8) < 1e-9 and abs(R.fee_c(0.2, 10) - 1.2) < 1e-9
    mutant("fee rounds to nearest instead of UP", lambda: patched(R, "fee_c", lambda p, n=10, coef=R.FEE: round(coef * n * p * (1 - p) * 100) / n if 0 < p < 1 else 0.0), fee_ok)
    mutant("fee drops the contract count", lambda: patched(R, "fee_c", lambda p, n=10, coef=R.FEE: math.ceil(coef * p * (1 - p) * 100) if 0 < p < 1 else 0.0), fee_ok)
    mutant("fee coefficient wrong (0.07 -> 0.035)", lambda: patched(R, "fee_c", lambda p, n=10, coef=0.035: R.__dict__["_fee0"](p, n, coef)), lambda: abs(R.fee_c(0.5, 10) - 1.8) < 1e-9)
    v = T((5, .49, .50, .49, .50), (6, .49, .50, .53, .50), (7, .45, .46, .46, .45), *flat(.45, .46, (8, 9)), *flat(.44, .45, (10,)), *flat(.43, .44, (11, 12, 13)), *flat(.42, .43, (14,)))
    s = stop_idx(v)
    cons = lambda: R.build_events(win("d", v))[0]["sf"][R.CI[("c", 3, "hold")]] == 0 and R.build_events(win("d", v))[0]["sf"][R.CI[("o", 3, "hold")]] == 1
    mutant("conservative 'through' margin removed (THROUGH=0): conservative fills as easily as optimistic", lambda: patched(R, "THROUGH", 0.0), cons)
    v2 = T((5, .49, .50, .60, .50), *flat(.45, .46, range(6, 10)), *flat(.44, .45, (10,)), *flat(.43, .44, (11, 12, 13)), *flat(.42, .43, (14,)))
    mutant("the sell may fill on the entry tick (look-ahead)", lambda: patched(R, "cum_hi", lambda vv, p, ss: [max(x[4] for x in vv[p:q + 1]) for q in range(p, ss + 1)]),
           lambda: R.trip(v2, 0, .50, stop_idx(v2), 3, 0.0)[0] == 0)
    v3 = T((5, .49, .50, .49, .50), (6, .48, .49, .48, .49), (7, .46, .47, .60, .47), *flat(.46, .47, range(8, 15)))
    mutant("a fill beats a stop on the same tick (optimistic tie-break)", lambda: patched(R, "exit_point", lambda vv, p, cost, ss, m, hold: (ss, "end")),
           lambda: R.trip(v3, 0, .50, stop_idx(v3), 5, 0.0, m=3)[0] == 0)
    mutant("an unfilled exit forgets its exit fee", lambda: patched(R, "fee_c", lambda p, n=10, coef=R.FEE: (math.ceil(coef * n * p * (1 - p) * 100 - 1e-9) / n if 0 < p < 1 else 0.0) if abs(p - .42) > 1e-9 else 0.0),
           lambda: abs(R.trip(v, 0, .50, s, 3, R.THROUGH)[1] - ((v[s][2] - .50) * 100 - R.fee_c(.50, 10) - R.fee_c(v[s][2], 10))) < 1e-9 and R.fee_c(.42, 10) > 0)
    mv = T((5, .40, .42, .40, .42), (6, .40, .42, .41, .40), (7, .40, .42, .46, .42), *flat(.38, .40, range(8, 15)))
    ms = stop_idx(mv)
    mutant("a maker buy fills on a mere touch under the conservative model", lambda: patched(R, "THROUGH", 0.0),
           lambda: R.maker_buy(mv, 0, 3, ms, R.THROUGH) is None)
    mutant("the NO side is not mirrored", lambda: patched(R, "side_view", lambda ticks, side: list(ticks)),
           lambda: any(e["side"] == "NO" and e["mode"] == "T" and e["lvl"] == 50 for e in R.build_events(win("d", T((5, .50, .52, .50, .52), *flat(.50, .52, range(6, 15)))))))
    ew = lambda: [e["early"] for e in R.build_events(win("d", T((1, .30, .31, .30, .31), (5, .50, .52, .50, .52), *flat(.50, .52, range(6, 15)))))]
    mutant("early-window entries are no longer flagged as the control", lambda: patched(R, "ENTRY_MIN_TIN", 0.0), lambda: any(ew()))
    mutant("the guard is skipped (verdict always CANDIDATE)", lambda: patched(R, "verdict", lambda *a: "CANDIDATE"), lambda: R.verdict(500, 4, 1.0, -0.5, 2.0, 1.0, 1.0) == "COLLECTING")
    ds = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    mutant("train and test overlap (the test days leak into selection)", lambda: patched(R, "split_days", lambda days: (sorted(days), sorted(days))),
           lambda: set(R.split_days(ds)[0]).isdisjoint(R.split_days(ds)[1]))


for name, fn in (("a", a_recorder), ("b", b_fee), ("c", c_taker), ("d", d_maker), ("e", e_events), ("f", f_search), ("g", g_report),
                 ("h", h_backfill), ("i", i_isolation), ("m", m_mutants)):
    section(name, fn)
