"""Day-by-day book engine: same rules as dryrun_update.run_book + the ratchet
exit, but every open position is stepped one bar at a time, so an exit may
depend on the book's state that day (open count, fires waiting).
With policy defaults (lock always active) it reproduces D.run_book exactly."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun")); os.chdir(REPO)
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
from collections import defaultdict
import dryrun_update as D

DEF = dict(arm=15.0, arm_on="high", lock=9.0, trail_k=3.0, trail_min=2.0,
           lock_mode="always",     # always | book_frac | skipping | regime
           book_frac=1.0,          # lock active when open >= frac * slots
           off_lock=None,          # lock level used while the main lock is inactive (None = no lock)
           regime=None,            # (series, mode) for lock_mode "regime"
           trail_k_off=None)       # trail multiple while lock inactive (None = same)


class Pos:
    __slots__ = ("s", "e", "E", "atr", "k", "armed", "peak", "stop", "pending", "extended", "tw",
                 "signal", "fire_date", "art", "lock_hit")

    def __init__(s_, s, e, signal, fire_date, P):
        s_.s, s_.e, s_.E = s, e, s["c"][e]
        a = s["atr_pct"][e]; s_.atr = a if not np.isnan(a) else D.RATCHET_ATR_FALLBACK
        s_.k, s_.armed, s_.peak, s_.pending, s_.extended = 0, False, s_.E, None, False
        s_.stop = s_.E * (1 - D.HARD_STOP_PCT / 100)
        s_.tw = max(P["trail_min"], P["trail_k"] * s_.atr) / 100
        s_.signal, s_.fire_date = signal, fire_date
        s_.lock_hit = False
        arts = [int(np.searchsorted(s["dates"], np.datetime64(d))) for d in s.get("artifact_dates", [])]
        s_.art = next((a for a in arts if a > e), None)


def step(p, P, lock_on):
    """Advance one bar. Returns (exit_price, reason, circuit_delayed) or None."""
    s = p.s; o, h, l, c = s["o"], s["h"], s["l"], s["c"]
    p.k += 1; j = p.e + p.k; k = p.k
    if p.art is not None and j == p.art - 1:
        res = _step_core(p, P, lock_on, o, h, l, c, j, k)
        if res is not None:
            return res
        return c[j], "split_cutoff", False
    return _step_core(p, P, lock_on, o, h, l, c, j, k)


def _step_core(p, P, lock_on, o, h, l, c, j, k):
    E = p.E
    locked = D._locked_down(o, h, l, c, j)
    if p.pending is not None:
        if locked:
            return None
        return o[j], p.pending, True
    backstop = E * (1 - D.BACKSTOP_PCT / 100)
    if l[j] <= backstop:
        if locked:
            p.pending = "backstop_20pct"; return None
        return min(backstop, o[j]), "backstop_20pct", False
    tw = p.tw
    if not lock_on and P["trail_k_off"] is not None and not p.extended:
        tw = max(P["trail_min"], P["trail_k_off"] * p.atr) / 100
    tlev = p.peak * (1 - tw) if p.armed else -np.inf
    stop = p.stop
    if p.armed and not p.extended:
        lk = P["lock"] if lock_on else P["off_lock"]
        if lk is not None:
            stop = max(stop, E * (1 + lk / 100))
    if c[j] <= max(stop, tlev):
        reason = (("long_trail" if p.extended else "trail_stop") if tlev > stop else
                  "profit_lock" if stop > E else "hard_stop_10pct")
        if locked:
            p.pending = reason; return None
        return c[j], reason, False
    trig = h[j] if P["arm_on"] == "high" else c[j]
    arm_lvl = E * (1 + P["arm"] / 100)
    if not p.armed and trig >= arm_lvl:
        p.armed, p.peak = True, c[j]
    elif p.armed and c[j] > p.peak:
        p.peak = c[j]
    if p.extended:
        return None
    if p.armed and k >= D.RATCHET_WINNER_DAYS and D.RATCHET_LONG_TRAIL_PCT is not None:
        p.extended, p.tw = True, D.RATCHET_LONG_TRAIL_PCT / 100
        # the +9% lock stays as a hard floor once extended (live behaviour)
        p.stop = max(p.stop, E * (1 + P["lock"] / 100)) if P["lock"] is not None else p.stop
        return None
    if k >= (D.RATCHET_WINNER_DAYS if p.armed else D.RATCHET_MAX_DAYS):
        if locked:
            p.pending = "time_exit"; return None
        return c[j], "time_exit", False
    return None


def run_book(stocks, P_over=None, start_date="2022-07-01", slots=None):
    P = dict(DEF); P.update(P_over or {})
    slots = D.MAX_OPEN_POSITIONS if slots is None else slots
    start = pd.Timestamp(start_date)
    by_date = defaultdict(list); all_dates = set()
    for s in stocks:
        si = int(np.searchsorted(s["dates"], np.datetime64(start)))
        s["_pos"] = {d: i for i, d in enumerate(s["dates"])} if "_pos" not in s else s["_pos"]
        for i in range(max(252, si), len(s["c"])):
            all_dates.add(s["dates"][i])
            if s["fired"][i] is not None:
                by_date[s["dates"][i]].append(dict(stock=s, i=i, signal=s["fired"][i], universe=s["universe"],
                                                   name=s["name"], ret5=0.0))
    openp, closed, skipped = {}, [], []
    exited_today = set()
    reg = P["regime"]
    for d in sorted(all_dates):
        cands = by_date.get(d, [])
        eligible = [c_ for c_ in cands if (c_["universe"], c_["name"]) not in openp]
        # book state known at this close, before decisions
        n_open = len(openp)
        if P["lock_mode"] == "always":
            lock_on = True
        elif P["lock_mode"] == "book_frac":
            lock_on = n_open >= P["book_frac"] * slots
        elif P["lock_mode"] == "skipping":
            lock_on = len(eligible) > slots - n_open
        elif P["lock_mode"] == "regime":
            lock_on = bool(reg.asof(pd.Timestamp(d))) if reg is not None else True
        else:
            raise ValueError(P["lock_mode"])
        exited_today.clear()
        for key in list(openp):
            p = openp[key]; s = p.s
            j_next = p.e + p.k + 1
            if j_next >= len(s["c"]) or s["dates"][j_next] != d:
                continue
            r = step(p, P, lock_on)
            if r is None:
                continue
            px, reason, cd = r
            j = p.e + p.k
            gross = (px / p.E - 1) * 100; sv = D.TRADE_SIZE * px / p.E; ch = D.charges_rs(D.TRADE_SIZE, sv)
            pnl = sv - D.TRADE_SIZE - ch
            closed.append(dict(universe=s["universe"], stock=s["name"], signal=p.signal, fire_date=p.fire_date,
                               entry_date=pd.Timestamp(s["dates"][p.e]), entry_price=p.E,
                               exit_date=pd.Timestamp(s["dates"][j]), exit_day=p.k, exit_reason=reason,
                               exit_price=px, circuit_delayed=cd, gross_ret_pct=gross, charges_rs=ch,
                               ret_pct=pnl / D.TRADE_SIZE * 100, pnl_rs=pnl))
            del openp[key]; exited_today.add(key)
        eligible = [c_ for c_ in eligible if (c_["universe"], c_["name"]) not in exited_today]
        for cand in D._rank(eligible, D.PRIORITY):
            s, i = cand["stock"], cand["i"]
            base = dict(universe=s["universe"], stock=s["name"], signal=cand["signal"], fire_date=pd.Timestamp(d))
            if len(openp) >= slots:
                skipped.append(dict(base, reason="book_full")); continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                skipped.append(dict(base, reason="upper_circuit")); continue
            if not s["c"][i] > 0:
                continue
            openp[(s["universe"], s["name"])] = Pos(s, i, cand["signal"], pd.Timestamp(d), P)
    op = []
    for p in openp.values():
        s = p.s; last = len(s["c"]) - 1
        mv = D.TRADE_SIZE * s["c"][last] / p.E; ch = D.charges_rs(D.TRADE_SIZE, mv); u = mv - D.TRADE_SIZE - ch
        op.append(dict(universe=s["universe"], stock=s["name"], signal=p.signal, fire_date=p.fire_date,
                       entry_date=pd.Timestamp(s["dates"][p.e]), entry_price=p.E, days_held=last - p.e,
                       mark_date=s["dates"][last], mark_price=s["c"][last], charges_rs=ch,
                       unrealized_pct=u / D.TRADE_SIZE * 100, unrealized_pnl_rs=u, trailing_active=p.armed,
                       peak=p.peak, stop_level=p.stop, exit_blocked=p.pending is not None))
    return closed, op, skipped


def run(stocks, P_over=None, start_date="2022-07-01"):
    closed, op, sk = run_book(stocks, P_over, start_date)
    ac, ao, _ = D.run_addons(stocks, closed, op)
    return closed, op, ac, ao
