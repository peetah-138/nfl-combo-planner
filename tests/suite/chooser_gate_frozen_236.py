# ruff: noqa: F821
# A FROZEN copy of the chooser gate as it stood at change 236 (develop 339945b), kept only so t_chooser_holdout_by_day.py can prove the
# current gate is never looser than it was. Do not edit; do not "fix". Not a test (no CHECK header). exec'd into the engine's namespace.
FROZEN_FIXED = {"pct": 30, "salt": "chooser-fixed-holdout-v1"}


def frozen_fixed_bucket(ticker):
    """PURE. The bet's fixed bucket 0..99 from a stable hash of its id (sha256, so the same on every run, process and machine), or None when the
    bet has no usable id (an id-less bet is never assigned: it can be neither train nor holdout). Depends on nothing but the id, so a later
    row, a pruned row or a different window never moves a bet from one side to the other."""
    try:
        if not isinstance(ticker, str) or not ticker.strip():
            return None
        return int(hashlib.sha256((FROZEN_FIXED["salt"] + "|" + ticker).encode("utf-8")).hexdigest()[:12], 16) % 100
    except Exception:
        return None


def frozen_fixed_split(first):
    """PURE. `first` = {ticker: (ts, gain)}. Returns (train gains, holdout gains, unassigned count): a bet is holdout when its bucket is under
    FROZEN_FIXED["pct"], train otherwise; a bet with no id is left out of both."""
    train, hold, none = [], [], 0
    for tk, (_, g) in first.items():
        b = frozen_fixed_bucket(tk)
        if b is None:
            none += 1
        elif b < FROZEN_FIXED["pct"]:
            hold.append(g)
        else:
            train.append(g)
    return train, hold, none


def frozen_gate_rows(rows, group=None, since=0.0, action=None, t_bar=None, min_n=None, skip=None, loss_bars=None, min_days=0):
    """PURE. The shared evidence gate (as ecg_gate_rows) on scored chooser_shadow rows: does what the chooser WOULD do beat what the
    rules did, in cents per contract after fees? Only rows where the two DISAGREE count, and only the FIRST such row of each bet (one
    bet is one episode: ten-minute rows of the same bet are near copies and would inflate t). Oldest 70% train, newest 30% hold out.
    Verdict COLLECTING | QUALIFIES | FAILS, and anything unreadable is COLLECTING (fails closed: only QUALIFIES may ever unlock).
    (PR C) `action` counts only rows where the chooser said THAT action; `t_bar` and `min_n` raise the bar (HEDGE). None of the three = PR A/B exactly.
    (hardening) Three more, all off by default (= PR A/B/C exactly): `skip` = tickets that never count (full-slate and frozen tickets, which
    live action never touches); `loss_bars` = {league: the share at or under which the rules' own loss cut acts}, so a CUT row where the
    loss rule was already ready or triggered is dropped (the live CUT never acts there, so it must not be measured there; a CUT row with no
    chance recorded, or a league with no bar given, is dropped too; a REAL acted row is never dropped); `min_days` = the episodes must
    start on at least that many different local dates (twenty combos on one Sunday's games are one piece of evidence, not twenty)."""
    t_bar = CHOOSER["t_bar"] if t_bar is None else t_bar
    min_n = CHOOSER["min_n"] if min_n is None else min_n
    out = {"verdict": "COLLECTING", "n": 0, "train_n": 0, "hold_n": 0, "need": min_n, "group": group, "agree": 0,
           "mean": None, "train_mean": None, "hold_mean": None, "t": None, "boot_low": None, "days": 0, "need_days": min_days,
           "fx_train_n": 0, "fx_hold_n": 0, "fx_none": 0, "fx_train_mean": None, "fx_hold_mean": None, "fx_t": None}
    try:
        first, agree = {}, 0
        for r in sorted([r for r in rows if isinstance(r, dict)], key=lambda r: _chn(r.get("ts")) or 0.0):
            g, ts = _chn(r.get("gain_c")), _chn(r.get("ts"))
            if g is None or ts is None or ts < since or (group and group != "all" and (r.get("league") or "?") != group):
                continue
            if r.get("rules_did") not in CH_ACTIONS or (r.get("would_do") not in CH_ACTIONS and not (action == "DOUBLE_DOWN" and r.get("would_do") == "DOUBLE_DOWN")):
                continue                   # (PR D) a DOUBLE_DOWN row counts ONLY when its own action is asked for: no other gate ever sees one
            if action and r["would_do"] != action:
                continue
            if r["would_do"] == "DOUBLE_DOWN" and (_chn(r.get("rule_v")) or 0) < DD["rule_v"]:
                continue                   # (PR D) a double-down row recorded under an older rule (or with no version) is never evidence
            if r["would_do"] == "DOUBLE_DOWN" and not r.get("live"):
                continue                   # (PR D) only rows from a game IN PLAY ("live" = in play, not the live-money flag) count: the act never runs pre-game
            if skip and r.get("ticker") in skip:
                continue
            if loss_bars is not None and r["would_do"] == "CUT" and not r.get("acted"):
                bar, q = loss_bars.get(r.get("league") or "?"), _chn(r.get("q"))
                if bar is None or q is None or q <= bar:
                    continue
            if r["would_do"] == r["rules_did"]:
                agree += 1
                continue
            if r.get("acted"):             # (PR B) a real live sale replaces the bet's earlier model-valued row: real losses must reach the gate
                first[r.get("ticker")] = (ts, g)
            else:
                first.setdefault(r.get("ticker"), (ts, g))
        out["agree"] = agree
        xs = sorted(first.values())
        n = len(xs)
        out["days"] = len({dt.datetime.fromtimestamp(ts_).date() for ts_, _ in xs})
        cut = min(int(n * (1 - CHOOSER["holdout"])), max(n - 1, 0)) if n else 0
        train, hold = [g for _, g in xs[:cut]], [g for _, g in xs[cut:]]
        out.update(n=n, train_n=len(train), hold_n=len(hold), mean=(sum(xs and [g for _, g in xs]) / n) if n else None,
                   train_mean=(sum(train) / len(train)) if train else None, hold_mean=(sum(hold) / len(hold)) if hold else None)
        if len(train) >= 2:
            sd, m = statistics.stdev(train), sum(train) / len(train)
            out["t"] = (m / (sd / math.sqrt(len(train)))) if sd > 0 else (math.inf if m > 0 else -math.inf if m < 0 else 0.0)
        if n >= 2:
            out["boot_low"] = _ecg_boot_low([g for _, g in xs], f"chooser|{group}", CHOOSER["boot_pct"])
        if n < min_n or len(hold) < CHOOSER["hold_min"] or len(train) < CHOOSER["train_min"] or out["days"] < min_days:
            return out
        checks = (out["train_mean"] > 0, out["t"] is not None and out["t"] >= t_bar, out["hold_mean"] > 0,
                  out["boot_low"] is not None and out["boot_low"] > 0)
        if not all(checks):
            out["verdict"] = "FAILS"                 # the rolling-window rule is kept as it was, and is still necessary: the fixed rule only ADDS conditions
            return out
        out["verdict"] = "COLLECTING"                # (#236) from here a pass needs the fixed holdout too; anything short or unreadable stays COLLECTING
        ftr, fho, out["fx_none"] = frozen_fixed_split(first)
        out.update(fx_train_n=len(ftr), fx_hold_n=len(fho), fx_train_mean=(sum(ftr) / len(ftr)) if ftr else None,
                   fx_hold_mean=(sum(fho) / len(fho)) if fho else None)
        if len(ftr) >= 2:
            fsd, fm = statistics.stdev(ftr), sum(ftr) / len(ftr)
            out["fx_t"] = (fm / (fsd / math.sqrt(len(ftr)))) if fsd > 0 else (math.inf if fm > 0 else -math.inf if fm < 0 else 0.0)
        if len(fho) < CHOOSER["hold_min"] or len(ftr) < CHOOSER["train_min"]:
            return out                               # the fixed holdout is too small to say anything: fail closed
        fchecks = (out["fx_train_mean"] > 0, out["fx_t"] is not None and out["fx_t"] >= t_bar, out["fx_hold_mean"] > 0)
        out["verdict"] = "QUALIFIES" if all(fchecks) else "FAILS"
        return out
    except Exception:
        out["verdict"] = "COLLECTING"
        return out
