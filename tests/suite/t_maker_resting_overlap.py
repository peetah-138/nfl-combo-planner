# CHECK: group=engine
# A standing buy order already resting is re-checked against the overlap line (issue #1404, from release 213's review): once its
# game reaches the line (counting the game WITHOUT the order itself) it is cancelled; when the open bets can't be read it is
# cancelled too (fails closed). Only ever cancels: never posts, buys or changes a size. Same Settings switch as #374 (switch off =
# nothing cancelled); watch (paper) orders are untouched. And maker_pass stops asking for the rest of the pass once a read of
# open bets failed (no re-reading per candidate). Fakes only: no network. Mutants (each must be caught) at the end.
import os, time, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
NOW = time.time()
SRC = open("wahome/engine.py", encoding="utf-8").read()
G4, G2 = "KXNBAGAME-26NOV23GGGHHH", "KXNBAGAME-26NOV23CCCDDD"
SHARP = {"parts": {"Hawks": {"sportsbook": 0.55, "polymarket": 0.56, "pinnacle": 0.555},
                   "Bulls": {"sportsbook": 0.55, "polymarket": 0.56, "pinnacle": 0.555}}}


def build(src, name):
    d = tempfile.mkdtemp()
    p = os.path.join(d, name + ".py")
    open(p, "w", encoding="utf-8").write(src)
    spec = importlib.util.spec_from_file_location(name, p)
    E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
    E.store_open(os.path.join(tempfile.mkdtemp(), "h.db")); E.HERE = tempfile.mkdtemp()
    E.MAIN_SAVED = os.path.join(E.HERE, "no_shared_settings.json")
    E.SIZING_FILE = os.path.join(E.HERE, "sizing.json")
    E.ORDER_LEDGER = os.path.join(E.HERE, "orders.json")
    E.store_x("create table if not exists killer(ts real, kind text, legs text, picks text, mode text, status text, "
              "stake real, pays real, pct real, why text, outcome text)")
    E.store_x("create table if not exists maker(ts real, ticker text, pick text, mode text, price real, n int, fair real, "
              "status text, order_id text, filled real, outcome text, updated real, kick real, why text)")
    E.SENT, E.POSTS, E.READS = [], [], [0]
    E.ACCT = {"bets": [], "bets_err": None}
    E.kalshi_send = lambda method, path, body=None, **k: E.SENT.append((method, path)) or {"order": {"order_id": "o1", "status": "resting"}}
    E._maker_status = lambda oid: ("resting", 0)
    E.injury_note = lambda code, *teams, hours=48: ([], False)
    E.started = lambda x: False
    E.trading_paused = lambda: False
    E.role_backup = lambda: False
    E.can_trade = lambda: True
    E.week_spend = lambda *a, **k: 0.0
    E.maker_fair = lambda x: x["fair"]
    E._maker_post = lambda t, n, price, exp: E.POSTS.append(t) or "oid-new"
    E.CFG.update(maker_mode="on", killer_mode="watch", budget=1000, overlap_guard=True, overlap_n=2, overlap_pct=8)
    E.LEAGUE["code"] = "nba"

    def cap_bets(now=None):
        E.READS[0] += 1
        if E.ACCT["bets_err"]:
            raise E.ACCT["bets_err"]
        return list(E.ACCT["bets"])
    E.cap_bets = cap_bets
    E.POSREADS = [0]
    E._positions_strict = lambda: E.POSREADS.__setitem__(0, E.POSREADS[0] + 1) or []
    return E


def combo(tickers, cost):
    return {"status": "pending", "cost": cost, "legs": [{"ticker": t, "event": t.rsplit("-", 1)[0]} for t in tickers]}


def reset(E, bets=(), err=None):
    E.ACCT.update(bets=list(bets), bets_err=err)
    E.ACCT_CACHE.update(at=NOW, value=(list(bets), 500.0, "test"))
    E._panel_table()
    E.store_x("delete from maker"); E.store_x("delete from killer")
    E.SENT.clear(); E.POSTS.clear(); E.READS[0] = 0; E.POSREADS[0] = 0
    E._CAP_LOGGED.pop("maker_overlap", None); E._CAP_LOGGED.pop("maker_overlap_cancel", None)


def rest(E, t, mode="on", fair=0.555, kick=None):
    E.store_x("insert into maker(ts,ticker,pick,mode,price,n,fair,status,order_id,filled,updated,kick) values(?,?,?,?,?,?,?,?,?,?,?,?)",
              (NOW, t, "Hawks" if t.startswith(G4) else "Bulls", mode, 0.50, 5, fair, "posted" if mode == "on" else "watching",
               "o-" + t[-3:] if mode == "on" else None, 0, NOW, NOW + 6 * 3600 if kick is None else kick))


def games():
    st = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW + 6 * 3600))
    out = {}
    for g, pick, code in ((G4, "Hawks", "GGG"), (G2, "Bulls", "CCC")):
        E_.KICKOFF[g] = st
        out[g] = [{"ticker": f"{g}-{code}", "event": g, "pick": pick, "game": f"{pick} vs Rivals", "p": 0.55, "fair": 0.555,
                   "src": "Pinnacle", "start": st, "edge": 0.0}]
    return out


def status_of(E, t):
    r = E.store_rows("select status, why from maker where ticker=?", (t,))
    return (r[0]["status"], r[0]["why"]) if r else (None, None)


def scenarios(E):
    global E_
    E_ = E
    r = {}
    T4, T2 = G4 + "-GGG", G2 + "-CCC"
    run = lambda logs=None: E.maker_pass(games(), SHARP, log=lambda *a: logs.append(" ".join(map(str, a))) if logs is not None else None)
    two = [combo([T4, "KXNBAGAME-26NOV23AAABBB-AAA"], 4.0), combo([G4 + "-HHH", "KXNBAGAME-26NOV23EEEFFF-EEE"], 3.0)]
    reset(E, two); rest(E, T4); logs = []; run(logs)
    r["line_cancel"] = status_of(E, T4)[0] == "cancelled" and "overlap line" in (status_of(E, T4)[1] or "") and any(m[0] == "DELETE" for m in E.SENT)
    r["line_log_names_game"] = any("Hawks vs Rivals" in x for x in logs if "cancelled" in x)
    r["line_no_repost"] = T4 not in E.POSTS
    reset(E, two[:1]); rest(E, T4); run()
    r["own_order_not_counted"] = status_of(E, T4)[0] == "posted" and not E.SENT and T4 not in E.POSTS
    reset(E, two); rest(E, T4); E.CFG["overlap_guard"] = False
    try:
        run(); r["switch_off"] = status_of(E, T4)[0] == "posted" and not E.SENT
    finally:
        E.CFG["overlap_guard"] = True
    reset(E, two); rest(E, T4, "watch"); E.CFG["maker_mode"] = "watch"
    try:
        run(); r["watch_untouched"] = status_of(E, T4)[0] == "watching" and not E.SENT
    finally:
        E.CFG["maker_mode"] = "on"
    reset(E, err=E.CapUnknown("no read")); rest(E, T4); rest(E, T2); logs = []; run(logs)
    r["unread_cancel"] = (status_of(E, T4)[0] == "cancelled" and status_of(E, T2)[0] == "cancelled" and not E.POSTS
                          and sum(1 for m in E.SENT if m[0] == "DELETE") == 2 and "check" in (status_of(E, T4)[1] or ""))
    r["unread_one_read"] = E.READS[0] == 1
    # a DELETE that fails (Kalshi unreachable) must not mark the order cancelled: it stays posted (counted), nothing replaces it
    reset(E, err=E.CapUnknown("no read")); rest(E, T4)
    keep = E.kalshi_send

    def boom(method, path, body=None, **k):
        raise RuntimeError("network down")
    E.kalshi_send = boom
    E._maker_status = lambda oid: (_ for _ in ()).throw(RuntimeError("network down"))
    try:
        run()
        r["failed_delete_stays_posted"] = status_of(E, T4)[0] == "posted" and not E.POSTS
        E._maker_status = lambda oid: ("canceled", 0)             # but a status read that confirms it is gone clears it
        run()
        r["gone_confirmed_clears"] = status_of(E, T4)[0] == "cancelled"
        E.store_x("delete from maker where ticker=?", (T4,)); rest(E, T4)
        # a status read that fails with only the TEXT "404" in it (not a structured 404) is not "gone"
        E._maker_status = lambda oid: (_ for _ in ()).throw(RuntimeError("proxy 404 page, order 4040 unknown, try later"))
        run()
        r["text_404_not_gone"] = status_of(E, T4)[0] == "posted"
        E._maker_status = lambda oid: (_ for _ in ()).throw(E.KalshiRefused("not found", 404, "not_found"))
        run()
        r["structured_404_gone"] = status_of(E, T4)[0] == "cancelled"
    finally:
        E.kalshi_send = keep
        E._maker_status = lambda oid: ("resting", 0)
    # it filled before the cancel got there: that fill is kept, not recorded as cancelled
    E.store_x("delete from maker where ticker=?", (T4,))
    reset(E, err=E.CapUnknown("no read")); rest(E, T4)
    E.kalshi_send = boom
    E._maker_status = lambda oid: ("executed", 5.0)
    try:
        run()
        row = E.store_rows("select status, filled from maker where ticker=?", (T4,))[0]
        r["filled_before_cancel_kept"] = row["status"] == "filled" and row["filled"] == 5
        E.store_x("delete from maker where ticker=?", (T4,)); rest(E, T4)
        E._maker_status = lambda oid: ("executed", 0)
        E.maker_cancel(E.maker_open()[0], "test", lambda *a: None)       # (maker_pass's own status branch reads first; go straight to the cancel)
        row = E.store_rows("select status, filled from maker where ticker=?", (T4,))[0]
        r["executed_no_count_is_filled"] = row["status"] == "filled" and row["filled"] > 0
    finally:
        E.kalshi_send = keep
        E._maker_status = lambda oid: ("resting", 0)
    # (hardening) fair moved + the DELETE fails + the status is unreadable + open bets readable: stays posted, nothing is posted for it
    E.store_x("delete from maker where ticker=?", (T4,))
    reset(E, two[:1]); rest(E, T4, fair=0.50)
    down = lambda oid: (_ for _ in ()).throw(RuntimeError("network down"))
    nf = lambda *a, **k: (_ for _ in ()).throw(E.KalshiRefused("not found", 404, "not_found"))
    E.kalshi_send = boom
    E._maker_status = down
    try:
        run()
        r["moved_delete_fails_no_post"] = status_of(E, T4)[0] == "posted" and T4 not in E.POSTS
        E.kalshi_send = nf                                       # DELETE says 404, but the status can't be read: not proof it is gone
        run()
        r["delete_404_status_unreadable_stays"] = status_of(E, T4)[0] == "posted" and T4 not in E.POSTS
        E.kalshi_send = lambda *a, **k: (_ for _ in ()).throw(E.KalshiRefused("gone", 404, ""))
        E._maker_status = lambda oid: (_ for _ in ()).throw(E.KalshiRefused("gone", 404, ""))
        run()
        r["bare_404_without_code_not_gone"] = status_of(E, T4)[0] == "posted"
        E.kalshi_send = nf
        E._maker_status = nf                                     # both say a structured not-found: it is gone
        run()
        r["delete_404_status_404_gone"] = status_of(E, T4)[0] == "cancelled"
    finally:
        E.kalshi_send = keep
        E._maker_status = lambda oid: ("resting", 0)
    # an executed order whose count is zero or missing is a fill (alert fires), never "cancelled"
    reset(E, two[:1]); rest(E, T4)
    told = []
    E._maker_status = lambda oid: ("executed", 0)
    try:
        E.maker_pass(games(), SHARP, alert=lambda *a, **k: told.append(a), log=lambda *a: None)
        row = E.store_rows("select status, filled from maker where ticker=?", (T4,))[0]
        r["executed_zero_count_filled"] = row["status"] == "filled" and row["filled"] == 5 and bool(told)
    finally:
        E._maker_status = lambda oid: ("resting", 0)
    # sweep: a posted order whose kick passed is read even when its ticker is no longer on screen
    OFF = "KXNBAGAME-26NOV23ZZZYYY-ZZZ"
    past = NOW - 600
    reset(E, two[:1]); rest(E, OFF, kick=past)
    E._maker_status = lambda oid: ("canceled", 0)
    run()
    r["sweep_canceled_recorded"] = status_of(E, OFF)[0] == "cancelled" and not any(m[0] == "DELETE" for m in E.SENT)
    reset(E, two[:1]); rest(E, OFF, kick=past)
    E._maker_status = lambda oid: ("executed", 3.0)
    run()
    row = E.store_rows("select status, filled from maker where ticker=?", (OFF,))[0]
    r["sweep_executed_recorded"] = row["status"] == "filled" and row["filled"] == 3
    reset(E, two[:1]); rest(E, OFF, kick=past)
    E._maker_status = lambda oid: ("resting", 0)
    run()
    r["sweep_still_resting_cancelled"] = status_of(E, OFF)[0] == "cancelled" and any(m[0] == "DELETE" for m in E.SENT)
    reset(E, two[:1]); rest(E, OFF, kick=past)
    E._maker_status = lambda oid: ("resting", 2.0)             # part-filled, then cancelled at game time: still a fill
    run()
    r["sweep_part_filled_stays_filled"] = status_of(E, OFF)[0] == "filled"
    reset(E, two[:1]); rest(E, OFF, kick=past)
    E.kalshi_send = boom
    E._maker_status = down
    try:
        run()
        r["sweep_unreadable_stays_posted"] = status_of(E, OFF)[0] == "posted"
    finally:
        E.kalshi_send = keep
    reset(E, two[:1]); rest(E, OFF, kick=NOW + 3600)
    E._maker_status = lambda oid: ("canceled", 0)
    run()
    r["sweep_leaves_future_kick"] = status_of(E, OFF)[0] == "posted"
    E._maker_status = lambda oid: ("resting", 0)
    # one read per pass: N resting orders = one read of the combos and one of the positions; the next pass reads again
    reset(E, two[:1]); rest(E, T4); rest(E, T2); run()
    r["one_read_for_n_orders"] = E.READS[0] == 1 and E.POSREADS[0] == 1 and status_of(E, T4)[0] == "posted" and status_of(E, T2)[0] == "posted"
    run()
    r["no_reuse_across_passes"] = E.READS[0] == 2 and E.POSREADS[0] == 2
    # ...and re-read after the pass places an order
    reset(E, two[:1]); run()
    r["reread_after_post"] = len(E.POSTS) == 2 and E.READS[0] == 2 and E.POSREADS[0] == 2
    # a remembered read older than POS_MEMO_SECS is read again
    memo = {"pos": (time.time() - 10 * E.POS_MEMO_SECS, ["old"])}
    r["stale_memo_reread"] = E._pass_read(memo, "pos", lambda: ["new"]) == ["new"] and E._pass_read(memo, "pos", lambda: ["x"]) == ["new"]
    r["no_memo_reads_every_time"] = E._pass_read(None, "pos", lambda: 1) == 1
    E.store_x("delete from maker where ticker=?", (T4,))
    reset(E, two[:1]); rest(E, T4); run()
    r["clear_stays"] = status_of(E, T4)[0] == "posted" and not E.SENT
    # (2) an unreadable read ends the pass: killer_overlap is asked once, not once per candidate
    calls = []
    real = E.killer_overlap
    E.killer_overlap = lambda legs, **k: calls.append(1) or E.KILLER_OVERLAP_UNREAD
    try:
        reset(E); run()
    finally:
        E.killer_overlap = real
    r["break_once"] = len(calls) == 1 and not E.POSTS
    reset(E, two); run()
    r["posting_at_line_skips_only_it"] = T4 not in E.POSTS and T2 in E.POSTS
    return r


E0 = build(SRC, "real")
res = scenarios(E0)
for k in sorted(res):
    ok(k, res[k])
failed = [k for k, v in res.items() if not v]
ok("every scenario passes on the real engine", not failed)


def mutant(label, old, new, catches):
    assert SRC.count(old) == 1, label
    M = build(SRC.replace(old, new), "m_" + label.replace(" ", "_"))
    got = scenarios(M)
    ok("MUT " + label + " is caught", any(not got[c] for c in catches))


mutant("resting order never re-checked", 'elif row["mode"] == "on" and row.get("status") == "posted":', "elif False:", ("line_cancel", "unread_cancel"))
mutant("own order counted against its game", 'who="standing order", memo=ov_memo, exclude_maker=row["ticker"])', 'who="standing order", memo=ov_memo)', ("own_order_not_counted",))
mutant("unreadable bets leave the order", "if over:                                   # #1404:", "if over and not over.startswith(KILLER_OVERLAP_UNREAD):   # #1404:", ("unread_cancel",))
mutant("no break on unreadable", "                    break                              # #1404", "                    continue                           # #1404", ("break_once",))
mutant("exposure ignores the exclusion", "if exclude_maker is None or r[\"ticker\"] != exclude_maker]", "]", ("own_order_not_counted",))
mutant("a failed DELETE still marks it cancelled", "            if not gone:", "            if False:", ("failed_delete_stays_posted",))
mutant("a 404 without the not-found code counts as gone", "            and str(getattr(e, \"code\", \"\") or \"\").lower() in NOT_FOUND_CODES)", "            )", ("bare_404_without_code_not_gone",))
mutant("a failed DELETE's own 404 counts as proof", "        return _is_404(err2), 0", "        return (_is_404(err2) or _is_404(err)), 0", ("delete_404_status_unreadable_stays",))
mutant("executed with no count is cancelled", "    got = filled or (float(row.get(\"n\") or 1) if st == \"executed\" else 0)", "    got = filled", ("executed_zero_count_filled",))
mutant("no sweep of rows off screen", "if row[\"mode\"] == \"on\" and row.get(\"status\") == \"posted\" and row.get(\"order_id\") and 0 < (row.get(\"kick\") or 0) < now:", "if False:", ("sweep_canceled_recorded", "sweep_executed_recorded", "sweep_still_resting_cancelled"))
mutant("the pass reads per order again", "    if hit and time.time() - hit[0] <= POS_MEMO_SECS:", "    if False:", ("one_read_for_n_orders",))
mutant("the memo never goes stale", "    if hit and time.time() - hit[0] <= POS_MEMO_SECS:", "    if hit:", ("stale_memo_reread",))
mutant("no re-read after a post", "                pass_reads_forget(ov_memo)              # an order went out", "                pass                                    # an order went out", ("reread_after_post",))
mutant("a filled order recorded as cancelled", "            if got and got > (row.get(\"filled\") or 0):", "            if False:", ("filled_before_cancel_kept", "executed_no_count_is_filled"))
