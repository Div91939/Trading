"""Profit-lock lab: generalised ratchet exit + purged, blind, expanding-window
walk-forward. Everything except the armed-phase exit is the live dry run
(dryrun/dryrun_update.py imported, not copied). With LIVE params the simulator
reproduces D.simulate_ratchet exactly (checked in run_wf.py)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun")); os.chdir(REPO)
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
import dryrun_update as D

LIVE = dict(arm=15.0, arm_on="high", arm_atr=None, lock=9.0, lock_atr=None, trail_k=3.0, trail_min=2.0,
            prog=None, prog_floor_gain=0.0, confirm=1, stale=None, give_atr=None)
P = dict(LIVE)
_ORIG = D.simulate_ratchet


def sim(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    """trail_pct arrives as the raw entry-day ATR% (D.RATCHET_TRAIL_ATR=1, MIN=0)."""
    atr = trail_pct
    n = len(c)
    tw = max(P["trail_min"], P["trail_k"] * atr) / 100
    stop = entry_price * (1 - D.HARD_STOP_PCT / 100)
    arm_g = P["arm"] if P["arm_atr"] is None else max(P["arm"], P["arm_atr"] * atr)
    lock_g = P["lock"] if P["lock_atr"] is None else arm_g - P["lock_atr"] * atr
    lock_lvl = entry_price * (1 + lock_g / 100)
    arm_lvl = entry_price * (1 + arm_g / 100)
    backstop = entry_price * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended = False, entry_price, None, False
    lockv = -np.inf            # profit-side floor (lock / progressive), confirm-able
    below, last_peak_k = 0, 0
    k = 0
    while True:
        k += 1
        j = entry_idx + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - entry_idx, mark_date=dates[last], mark_price=c[last],
                        trailing_active=armed, peak=peak, stop_level=max(stop, lockv, peak * (1 - tw) if armed else -np.inf),
                        exit_blocked=pending is not None)
        locked = D._locked_down(o, h, l, c, j)
        if pending is not None:
            if locked:
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=o[j], exit_reason=pending,
                        circuit_delayed=True)
        if l[j] <= backstop:
            if locked:
                pending = "backstop_20pct"; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=min(backstop, o[j]),
                        exit_reason="backstop_20pct", circuit_delayed=False)
        tlev = peak * (1 - tw) if armed else -np.inf
        reason = None
        if c[j] <= max(stop, tlev):
            reason = (("long_trail" if extended else "trail_stop") if tlev > max(stop, lockv) else
                      "profit_lock" if stop > entry_price else "hard_stop_10pct")
        elif c[j] <= lockv:
            below += 1
            if below >= P["confirm"]:
                reason = "profit_lock"
        else:
            below = 0
        if reason is None and armed and P["stale"] and not extended and k - last_peak_k >= P["stale"]:
            reason = "stale_winner"
        if reason:
            if locked:
                pending = reason; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j], exit_reason=reason,
                        circuit_delayed=False)
        trig = h[j] if P["arm_on"] == "high" else c[j]
        if not armed and trig >= arm_lvl:
            armed, peak, last_peak_k = True, c[j], k
        elif armed and c[j] > peak:
            peak, last_peak_k = c[j], k
        if armed:
            if P["confirm"] == 1:
                stop = max(stop, lock_lvl)      # live: the lock is part of the hard stop
            else:
                lockv = max(lockv, lock_lvl)
            if P["prog"] is not None:
                g = (peak / entry_price - 1) * 100
                if g >= P["prog_floor_gain"]:
                    kind, x = P["prog"]
                    dyn = (g - x if kind == "pts" else g * x if kind == "retain" else g - x * atr)
                    lv = entry_price * (1 + dyn / 100)
                    if P["confirm"] == 1:
                        stop = max(stop, lv)
                    else:
                        lockv = max(lockv, lv)
        if extended:
            continue
        if armed and k >= D.RATCHET_WINNER_DAYS and D.RATCHET_LONG_TRAIL_PCT is not None:
            extended, tw = True, D.RATCHET_LONG_TRAIL_PCT / 100
            continue
        if k >= (D.RATCHET_WINNER_DAYS if armed else D.RATCHET_MAX_DAYS):
            if locked:
                pending = "time_exit"; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j], exit_reason="time_exit",
                        circuit_delayed=False)


def install():
    D.simulate_ratchet = sim
    D.RATCHET_TRAIL_ATR, D.RATCHET_TRAIL_MIN = 1.0, 0.0


def uninstall():
    D.simulate_ratchet = _ORIG
    D.RATCHET_TRAIL_ATR, D.RATCHET_TRAIL_MIN = 3.0, 2.0


def run(stocks, params, start="2022-07-01"):
    P.clear(); P.update(LIVE); P.update(params)
    closed, openp, _, skipped = D.run_book(stocks, start_date=start)
    ac, ao, ask = D.run_addons(stocks, closed, openp)
    return closed, openp, ac, ao
