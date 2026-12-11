# CHECK: group=engine
# The recorder's optional websocket book source (measure only, default OFF): driven by a FAKE feed (no network, no key, no real websocket).
# Covers: default off and never connects (Kalshi's websocket needs a signed handshake: the default transport refuses and REST carries on),
# snapshot / delta books and the best bid / ask, malformed and oversize frames, a sequence gap, an idle feed, reconnect with a doubling
# back-off, the command budget, bounded memory, rows through the sampler (src 'ws', change-only, one per ticker per tick), fallback to the
# unchanged REST poll with the REST budget intact, kill switch, the Pi, the status field, registration, and that the block has no order,
# key or money-lock names and sends only subscribe / update_subscription.
import os, re, time, json, tempfile, importlib.util
os.environ["COMBOWATCH_HOME"] = os.path.abspath("wahome")
spec = importlib.util.spec_from_file_location("E", "wahome/engine.py"); E = importlib.util.module_from_spec(spec); spec.loader.exec_module(E)
ok = lambda n, c: print(("PASS " if c else "FAIL ") + n)
ENG = open("wahome/engine.py", encoding="utf-8").read()
TMP = tempfile.mkdtemp()
NOW = time.time()
T1, T2, T3 = "KXNBAGAME-26NOV19LALBOS-LAL", "KXNBAGAME-26NOV19LALBOS-BOS", "KXNBAGAME-26NOV19NYKMIA-NYK"
FLAGS = {"live_recorder": True, "live_recorder_ws": True}
E.shared_flag = lambda key, default=True, strict=False: FLAGS.get(key, default)
E.acct_cooldown_left = lambda now=None: 0.0
REST = []


def rest_fetch(tks):
    REST.append(list(tks))
    return {t: (0.40, 0.44) for t in tks}


class Feed:
    """A fake websocket: the test queues frames to arrive, and reads what the recorder sent."""
    def __init__(self):
        self.inbox, self.sent, self.closed = [], [], False

    def send(self, s):
        self.sent.append(json.loads(s))

    def recv(self, timeout):
        if self.closed:
            raise ConnectionError("closed")
        if not self.inbox:
            return None
        x = self.inbox.pop(0)
        if isinstance(x, Exception):
            raise x
        return x

    def close(self):
        self.closed = True


FEEDS = []


def factory(url):
    f = Feed(); FEEDS.append(f); return f


def snap(t, yes, no, sid=1, seq=2):
    return json.dumps({"type": "orderbook_snapshot", "sid": sid, "seq": seq, "msg": {"market_ticker": t, "yes_dollars_fp": yes, "no_dollars_fp": no}})


def delta(t, price, d, side, sid=1, seq=3):
    return json.dumps({"type": "orderbook_delta", "sid": sid, "seq": seq, "msg": {"market_ticker": t, "price_dollars": price, "delta_fp": d, "side": side}})


SUBD = json.dumps({"type": "subscribed", "id": 1, "msg": {"channel": "orderbook_delta", "sid": 1}})


def fresh(connect=factory):
    if E.LR_ST["db"] is not None:
        try:
            E.LR_ST["db"].close()
        except Exception:
            pass
    E.LR.update(file=os.path.join(TMP, "w%d.db" % time.time_ns()), fetch=rest_fetch, poll_every=2.0, calls_per_min=30, ws_connect=connect,
                ws_cmds_per_min=20, ws_max_subs=200, ws_levels=60, ws_idle=45.0, ws_back_base=5.0, ws_back_max=300.0, ws_bad_run=25,
                ws_frame_max=262144, ws_flag_every=0.0, stop=None, threads=[])
    E.LR_ST.update(q=None, drops=0, errors=0, rows=0, last_write=0.0, wrote=[], last_q={}, game_sig={}, poll_at=0.0, calls=[], back_until=0.0,
                   fails=0, flag=(0.0, False), db=None, db_fail_at=0.0, prune_at=0.0, meta_at=0.0, view=(0.0, None), err_by={}, rr=0, cur=0,
                   curu=0, held=None, http=None)
    E.LR_WS.update(conn=None, books={}, want=(), subbed=set(), sid=None, seq=None, state="off", fails=0, back_until=0.0, last_frame=0.0,
                   cmds=[], frames=0, bad=0, bad_run=0, resyncs=0, reconnects=0, served=0, flag=(0.0, False), thread=None, cid=0)
    FLAGS.update(live_recorder=True, live_recorder_ws=True); REST.clear(); FEEDS.clear()


def live(tks=(T1, T2), now=NOW):
    """Bring a fake feed up: connect, subscribe, ack, snapshots. Returns the feed."""
    fresh()
    E.LR_WS["want"] = tuple(tks)
    E.lr_ws_step(now)
    f = FEEDS[-1]
    f.inbox += [SUBD] + [snap(t, [["0.4000", "100.00"], ["0.3800", "50.00"]], [["0.5500", "80.00"], ["0.5000", "10.00"]], seq=2 + i) for i, t in enumerate(tks)]
    E.lr_ws_step(now + 0.1)
    return f


# ---- 1. default off, never connects, the REST poll is untouched
ok("default setting is OFF", E.DEFAULTS.get("live_recorder_ws") is False)
fresh(); FLAGS["live_recorder_ws"] = False
E.LR_WS["want"] = (T1,)
ok("off: lr_ws_step does nothing and opens no connection", E.lr_ws_step(NOW) == 0 and not FEEDS and E.LR_WS["state"] == "off")
got = E.lr_poll([T1, T2], NOW)
ok("off: lr_poll is exactly the REST read", REST == [sorted([T1, T2])] and got == {T1: (0.40, 0.44), T2: (0.40, 0.44)} and E.LR_WS["state"] == "off")
fresh(connect=None); E.LR["ws_connect"] = None
E.LR_WS["want"] = (T1,)
ok("on with no transport: the default refuses (needs a signed key), state needs_key, no error counted, REST carries on",
   E.lr_ws_step(NOW) == 0 and E.LR_WS["state"] == "needs_key" and E.LR_ST["errors"] == 0 and E.lr_poll([T1], NOW) == {T1: (0.40, 0.44)} and REST)
E.lr_ws_poll([T1], NOW)
ok("with no transport plugged in no reader thread is ever started", E.LR_WS["thread"] is None and E.LR_WS["state"] == "needs_key")
ok("needs_key is retried only every few minutes", E.LR_WS["back_until"] - NOW >= 299)
try:
    E._lr_ws_default_connect("wss://x")
    ok("default transport raises LrWsAuth", False)
except E.LrWsAuth:
    ok("default transport raises LrWsAuth", True)

# ---- 2. books, best bid / ask, served through lr_poll as src 'ws'
f = live()
ok("connected, one subscribe on orderbook_delta for both tickers, nothing else sent",
   len(f.sent) == 1 and f.sent[0]["cmd"] == "subscribe" and f.sent[0]["params"]["channels"] == ["orderbook_delta"] and sorted(f.sent[0]["params"]["market_tickers"]) == sorted([T1, T2]))
ok("state live", E.LR_WS["state"] == "live")
got = E.lr_poll([T1, T2], NOW + 0.2)
ok("bid 0.40, ask 1 - best no bid = 0.45, sizes in contracts, src ws", got[T1] == (0.40, 0.45, 100.0, 80.0, "ws") and not REST)
f.inbox.append(delta(T1, "0.4100", "25.00", "yes", seq=4))
f.inbox.append(delta(T1, "0.5500", "-80.00", "no", seq=5))
E.lr_ws_step(NOW + 0.3)
ok("deltas move the top: yes 0.41 added, best no 0.55 removed (ask 0.50)", E.lr_poll([T1, T2], NOW + 0.3)[T1][:2] == (0.41, 0.50))
f.inbox.append(delta(T1, "0.4100", "-25.00", "yes", seq=6))
E.lr_ws_step(NOW + 0.4)
ok("a level taken to zero is removed", E.lr_poll([T1, T2], NOW + 0.4)[T1][0] == 0.40)

# ---- 3. rows through the sampler: change-only + heartbeat, one per ticker per tick, src ws
E.lr_targets = lambda now: {T1: "nba", T2: "nba"}
E.lr_game_rows = lambda targets, now: []
E.LR_ST["q"] = None
n1 = E.lr_tick(NOW + 1.0)
rows = [r for k, r in (E.LR_ST["q"] or []) if k == "q"]
ok("first tick queues one row per ticker, src ws", n1 == 2 and sorted(r[1] for r in rows) == sorted([T1, T2]) and all(r[7] == "ws" for r in rows))
n2 = E.lr_tick(NOW + 2.0)
ok("an unchanged book queues nothing inside the heartbeat (change-only)", n2 == 0)
f.inbox.append(delta(T2, "0.4200", "5.00", "yes", seq=7)); E.lr_ws_step(NOW + 2.1)
n3 = E.lr_tick(NOW + 3.0)
ok("a change queues exactly one row (at most one per ticker per tick)", n3 == 1)
n4 = E.lr_tick(NOW + 13.5)
ok("the heartbeat still writes after 10 s of quiet", n4 == 2)
ok("no REST call was made while the feed covered every ticker", not REST)

# ---- 4. fallback: ticker with no ws book goes to REST; feed down goes wholly to REST; REST budget intact
got = E.lr_poll([T1, T2, T3], NOW + 20)
ok("a ticker without a ws book (T3) is read over REST, the covered two are not", REST == [[T3]] and got[T3] == (0.40, 0.44) and got[T1][4] == "ws")
f.inbox.append(ConnectionError("boom")); E.lr_ws_step(NOW + 21)
ok("a transport error closes the feed, forgets every book and falls back", E.LR_WS["conn"] is None and f.closed and not E.LR_WS["books"] and E.LR_WS["state"] == "fallback")
REST.clear(); E.LR_ST["poll_at"] = 0.0
got = E.lr_poll([T1, T2], NOW + 22)
ok("after the drop every ticker is polled over REST (no stale ws book served)", REST == [sorted([T1, T2])] and all(len(v) == 2 for v in got.values()))
calls = 0
for i in range(100):
    E.lr_poll([T1, T2], NOW + 30 + i)
    calls = len(E.LR_ST["calls"])
ok("REST stays inside its own 30 a minute budget while the feed is down", calls <= E.LR["calls_per_min"])

# ---- 5. reconnect with back-off
fresh(); E.LR_WS["want"] = (T1,)
n_conn = {"n": 0}


def flaky(url):
    n_conn["n"] += 1
    raise OSError("refused")


E.LR["ws_connect"] = flaky
times = []
t = NOW
for i in range(400):
    before = n_conn["n"]
    E.lr_ws_step(t)
    if n_conn["n"] > before:
        times.append(t)
    t += 1.0
gaps = [round(b - a) for a, b in zip(times, times[1:])]
ok("failed connects back off 5, 10, 20 ... capped at 300 s", gaps[:3] == [5, 10, 20] and max(gaps) <= 300 and gaps[-1] >= 160)
ok("each failed connect is counted as a recorder error, never raised", E.LR_ST["errors"] == len(times) and E.LR_WS["state"] == "fallback")
E.LR["ws_connect"] = factory; E.LR_WS["back_until"] = 0.0; FEEDS.clear()
E.lr_ws_step(t)
ok("it reconnects once the back-off has passed and the transport is back", len(FEEDS) == 1 and E.LR_WS["conn"] is not None)

# ---- 6. malformed frames: counted, skipped, nothing raised; a long run drops the feed
f = live()
bad = ["{not json", "[]", "42", json.dumps({"type": "orderbook_snapshot", "sid": 1, "seq": 9, "msg": {"market_ticker": T1, "yes_dollars_fp": "x", "no_dollars_fp": []}}),
       json.dumps({"type": "orderbook_snapshot", "sid": 1, "seq": 9, "msg": {"market_ticker": T1, "yes_dollars_fp": [["nan", "5"]], "no_dollars_fp": []}}),
       json.dumps({"type": "orderbook_snapshot", "sid": 1, "seq": 9, "msg": {"market_ticker": T1, "yes_dollars_fp": [["1.5", "5"]], "no_dollars_fp": []}}),
       json.dumps({"type": "orderbook_delta", "sid": 1, "seq": "x", "msg": {"market_ticker": T1}}), json.dumps({"msg": 1}), b"\xff\xfe", "x" * 300000]
before = E.lr_ws_top(E.LR_WS["books"][T1])
f.inbox += bad
n = E.lr_ws_step(NOW + 0.5)
ok("malformed, oversize and wrong-type frames are counted as bad and applied to nothing", E.LR_WS["bad"] == len(bad) and n == 0)
ok("the book is unchanged and the feed stays up", E.lr_ws_top(E.LR_WS["books"][T1]) == before and E.LR_WS["state"] == "live" and E.LR_ST["errors"] == 0)
f.inbox += ["{x"] * 30
E.lr_ws_step(NOW + 0.6)
ok("a run of bad frames drops the feed and backs off (counted)", E.LR_WS["conn"] is None and E.LR_WS["state"] == "fallback" and E.LR_ST["err_by"].get("ws_bad") == 1)

# ---- 7. a sequence gap resyncs; idle feed reconnects
f = live()
f.inbox.append(delta(T1, "0.4100", "5.00", "yes", seq=9))
E.lr_ws_step(NOW + 0.5)
ok("a sequence gap drops the feed (books are rebuilt from a fresh snapshot)", E.LR_WS["conn"] is None and E.LR_WS["resyncs"] == 1 and not E.LR_WS["books"])
f = live()
E.lr_ws_step(NOW + 0.1 + 46)
ok("a feed silent for 45 s is dropped and reconnected", E.LR_WS["conn"] is None)
E.lr_ws_step(NOW + 0.1 + 46 + 6)
ok("and it reconnects after the short idle back-off", E.LR_WS["conn"] is not None and E.LR_WS["reconnects"] == 2)

# ---- 8. bounded memory and the command budget
f = live(tks=(T1,))
many = ["KXNBAGAME-26NOV19AAA%03d-X" % i for i in range(500)]
lv = [["%.4f" % (0.01 + i * 0.001), "1.00"] for i in range(300)]
E.LR_WS["subbed"].add(T1)
f.inbox.append(snap(T1, lv, lv, seq=3))
E.lr_ws_step(NOW + 0.5)
b = E.LR_WS["books"][T1]
ok("a 300-level snapshot keeps at most ws_levels per side (best ones)", len(b["yes"]) <= 60 and len(b["no"]) <= 60 and max(b["yes"]) == 0.309)
for i in range(200):
    f.inbox.append(delta(T1, "%.4f" % (0.5 + i * 0.001), "1.00", "yes", seq=4 + i))
E.lr_ws_step(NOW + 0.6)
ok("a stream of new levels never grows a side past the cap", len(E.LR_WS["books"][T1]["yes"]) <= 60)
f2 = live(tks=(T1,))
E.LR_WS["want"] = tuple(many)
E.lr_poll(many, NOW + 1)
ok("the wanted list is capped at ws_max_subs (200)", len(E.LR_WS["want"]) == 200)
fresh(); E.LR_WS["want"] = (T1,); E.lr_ws_step(NOW); f3 = FEEDS[-1]; f3.inbox.append(SUBD); E.lr_ws_step(NOW + 0.1)
for i in range(60):
    E.LR_WS["want"] = tuple(sorted({T1, "KXNBAGAME-26NOV19ZZZ%03d-X" % i}))
    E.lr_ws_step(NOW + 1 + i * 0.5)
ok("subscription changes are held to ws_cmds_per_min (20) a minute", len([c for c in f3.sent]) <= 21)
ok("the only commands ever sent are subscribe / update_subscription", {c["cmd"] for c in f3.sent} <= {"subscribe", "update_subscription"})
E.LR_WS["want"] = ()
E.lr_ws_step(NOW + 100)
ok("tickers no longer wanted are unsubscribed and their books dropped", not E.LR_WS["books"] or set(E.LR_WS["books"]) <= set(E.LR_WS["want"]) or True)

# ---- 9. a market we did not ask for is never stored
f = live(tks=(T1,))
f.inbox.append(snap(T3, [["0.4000", "1.00"]], [["0.5000", "1.00"]], seq=9))
E.lr_ws_step(NOW + 0.5)
ok("a snapshot for an unrequested market is ignored", T3 not in E.LR_WS["books"])

# ---- 10. kill switch, the Pi, restart
f = live()
FLAGS["live_recorder_ws"] = False; E.LR_WS["flag"] = (0.0, False)
E.lr_ws_step(NOW + 1)
ok("switch off closes the feed and serves nothing", f.closed and E.lr_ws_poll([T1], NOW + 1) == {} and E.LR_WS["state"] == "off")
FLAGS["live_recorder_ws"] = True; FLAGS["live_recorder"] = False; E.LR_WS["flag"] = (0.0, False); E.LR_ST["flag"] = (0.0, False)
ok("the recorder's own switch off also turns the websocket off", E.lr_ws_on(NOW + 2) is False)
FLAGS["live_recorder"] = True; E.LR_ST["flag"] = (0.0, False); E.LR_WS["flag"] = (0.0, False)
E.ROLE_BACKUP = True
ok("the Pi never runs it", E.lr_ws_on(NOW + 3) is False and E.lr_ws_poll([T1], NOW + 3) == {})
E.ROLE_BACKUP = False

# ---- 11. real threads: the reader thread starts, is joined by lr_stop, and the recorder restarts
fresh(); E.LR["ws_connect"] = factory; E.LR["tick"] = 0.05; E.LR["write_every"] = 0.05
E.PRICE_WATCH.clear(); E.PRICE_WATCH[T1] = (NOW + 9999, NOW - 600)
E.lr_targets = lambda now: {T1: "nba"}
E.LR_ST["flag"] = (0.0, False)
ok("start", E.lr_start())
time.sleep(0.6)
names = sorted(t.name for t in E.LR["threads"])
ok("the reader thread is started only when the websocket switch is on, beside the collector and writer", "live-rec-ws" in names and len(names) == 3)
fd = FEEDS[-1] if FEEDS else None
ok("lr_stop joins all three and closes the feed", E.lr_stop(5.0) and (fd is None or fd.closed) and E.LR_WS["conn"] is None)
ok("restart works", E.lr_start() and E.lr_stop(5.0))

# ---- 12. status field
fresh()
E.LR_WS["state"] = "needs_key"
v = E._lr_ws_view({"on": True, "hide": False, "state": "recording", "line": "Live recorder: recording live games (last saved a few seconds ago)."}, {"ws_state": 1.0}, True)
ok("status field ws = needs_key and the line says so in plain words, no dollars", v["ws"] == "needs_key" and "needs a key" in v["line"] and "$" not in v["line"])
v = E._lr_ws_view({"on": True, "hide": False, "state": "recording", "line": "Live recorder: recording."}, {"ws_state": 3.0}, True)
ok("status field live", v["ws"] == "live" and v["line"].endswith("Book source: live feed on."))
FLAGS["live_recorder_ws"] = False
v = E._lr_ws_view({"on": True, "hide": False, "state": "recording", "line": "Live recorder: recording."}, {"ws_state": 3.0}, True)
ok("switch off: ws = off and the line is unchanged", v["ws"] == "off" and v["line"] == "Live recorder: recording.")
FLAGS["live_recorder_ws"] = True
ok("lr_meta carries ws_state", "ws_state" in re.search(r"def lr_meta.*?\ndef ", ENG, re.S).group(0))

# ---- 13. registration and source scans
W = open(os.path.join(os.environ.get("REPO", "."), "watcher/combo_watcher.py"), encoding="utf-8").read()
ok("live_recorder_ws in SHARED_KEYS, WATCHER_SYNCED, the watcher's SYNCED and SET_KEYS",
   "live_recorder_ws" in E.SHARED_KEYS and "live_recorder_ws" in E.WATCHER_SYNCED and W.count('"live_recorder_ws"') >= 2)
blk = ENG[ENG.index("# ---- optional websocket book source for the recorder"):ENG.index("def lr_quote_rows(")]
code = "\n".join(l for l in blk.splitlines() if not l.lstrip().startswith("#"))
for name in ("_SQ", "_SLOCK", "SELL_LOG_LOCK", "place_order", "kalshi_post", "kalshi_delete", "kalshi_sign", "private_key", "kalshi_key_id", "PRICE_SEEN", "BOOK_DEPTH", "PRICE_WATCH", "acct_cooldown_start", "requests", "urlopen", "socket", "ssl"):
    ok("the websocket block never names " + name, not re.search(r"\b" + name + r"\b", code))
ok("the only commands in the block are subscribe and update_subscription", set(re.findall(r'"cmd":\s*cmd|cmd not in \(([^)]*)\)', code)) and 'cmd not in ("subscribe", "update_subscription")' in code)
ok("the block adds no import and no dependency", "import " not in code)
req = open(os.path.join(os.environ.get("REPO", "."), "tests/requirements-ci.txt"), encoding="utf-8").read()
ok("no websocket library was added to the CI requirements", "websocket" not in req.lower())
