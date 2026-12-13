"""Stage 15: intermediate stop steps between the -10% stop and the +15% lock.
LADDER = [(trigger %, new stop %), ...]: the first time the trade reaches the
trigger, the stop moves up to that level (never down), checked on the close
like the live stop. Triggered by the day's HIGH (like the live +15% -> +9%
step) or by the CLOSE. The live +15% -> +9% lock, the ATR trail, the 45/60-day
rules, the 10% long trail and the -20% backstop are all unchanged.
Live engine: Rs 10L main book, Rs 15L add-on pot, charges, realistic fills.
Run: python run_stage15.py -> results_stage15.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 260)
LIVE_SIM = D.simulate_ratchet
LADDER, TRIG = [], "high"


def sim(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    n = len(c)
    tw = trail_pct / 100
    stop = entry_price * (1 - D.HARD_STOP_PCT / 100)
    lock_lvl = entry_price * (1 + D.RATCHET_LOCK_PCT / 100)
    arm_lvl = entry_price * (1 + D.RATCHET_ARM_PCT / 100)
    backstop = entry_price * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended, stepped = False, entry_price, None, False, False
    best = entry_price                      # max high (or close) so far, for the ladder
    k = 0
    while True:
        k += 1
        j = entry_idx + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - entry_idx, mark_date=dates[last],
                        mark_price=c[last], trailing_active=armed, peak=peak,
                        stop_level=max(stop, peak * (1 - tw)) if armed else stop,
                        exit_blocked=pending is not None)
        locked = D._locked_down(o, h, l, c, j)
        if pending is not None:
            if locked:
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=o[j],
                        exit_reason=pending, circuit_delayed=True)
        if l[j] <= backstop:
            if locked:
                pending = "backstop_20pct"; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j],
                        exit_price=min(backstop, o[j]), exit_reason="backstop_20pct", circuit_delayed=False)
        tlev = peak * (1 - tw) if armed else -np.inf
        if c[j] <= max(stop, tlev):
            if tlev > stop:
                reason = "long_trail" if extended else "trail_stop"
            elif stop >= lock_lvl:
                reason = "profit_lock"
            elif stepped:
                reason = "step_stop"
            else:
                reason = "hard_stop_10pct"
            if locked:
                pending = reason; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason=reason, circuit_delayed=False)
        best = max(best, h[j] if TRIG == "high" else c[j])
        for trig, lvl in LADDER:
            if best >= entry_price * (1 + trig / 100):
                new = entry_price * (1 + lvl / 100)
                if new > stop:
                    stop, stepped = new, True
        if not armed and h[j] >= arm_lvl:
            armed, peak = True, c[j]
        elif armed and c[j] > peak:
            peak = c[j]
        if h[j] >= arm_lvl:
            stop = max(stop, lock_lvl)
        if extended:
            continue
        if armed and k >= D.RATCHET_WINNER_DAYS and D.RATCHET_LONG_TRAIL_PCT is not None:
            extended, tw = True, D.RATCHET_LONG_TRAIL_PCT / 100
            continue
        if k >= (D.RATCHET_WINNER_DAYS if armed else D.RATCHET_MAX_DAYS):
            if locked:
                pending = "time_exit"; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason="time_exit", circuit_delayed=False)


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
STOPS = ("hard_stop_10pct", "backstop_20pct")


def run(start):
    closed, openp, _, _ = D.run_book(ST, start_date=start)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    step = [t["ret_pct"] for t in closed if t["exit_reason"] == "step_stop"]
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(n=len(m), stop10=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
             step=len(step) / len(m) * 100, step_avg=np.mean(step) if step else np.nan,
             loss_rs_L=sum(t["pnl_rs"] for t in closed if t["ret_pct"] <= 0) / 1e5,
             win=(m > 0).mean() * 100, avg=m.mean(), core=core(m),
             armed=np.mean([t["exit_reason"] in ("trail_stop", "profit_lock", "long_trail") for t in closed]) * 100,
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


LADDERS = {
    "+5 -> 0": [(5, 0)],
    "+7 -> 0": [(7, 0)],
    "+10 -> 0": [(10, 0)],
    "+5 -> -5": [(5, -5)],
    "+10 -> +3": [(10, 3)],
    "+5 -> -5, +10 -> 0": [(5, -5), (10, 0)],
    "+5 -> 0, +10 -> +5": [(5, 0), (10, 5)],
    "+3 -> -5, +7 -> 0, +10 -> +4": [(3, -5), (7, 0), (10, 4)],
    "+7 -> 0, +10 -> +3, +12 -> +6": [(7, 0), (10, 3), (12, 6)],
}
rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    D.simulate_ratchet = LIVE_SIM
    rows.append(dict(window=win, rule="LIVE (-10% until +15%)", **run(start)))
    D.simulate_ratchet = sim
    for trig in ("high", "close"):
        TRIG = trig
        for name, lad in LADDERS.items():
            LADDER = lad
            rows.append(dict(window=win, rule=f"[{trig}] {name}", **run(start)))
D.simulate_ratchet = LIVE_SIM
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["n", "stop10", "step", "step_avg", "armed", "loss_rs_L", "win", "avg", "core", "hold", "main_L", "add_L", "system_L"]
out = [__doc__,
       "[high]/[close] = what the step triggers on; stop10 = % ending at -10% stop/-20% backstop; step = % sold at a new step "
       "(step_avg = their avg net %); armed = % ending via the +15% trail/lock; loss_rs_L = sum of losing trades; "
       "P&L Rs lakh incl. open positions",
       G[cols].round(2).to_string(),
       "\nRealized system P&L by entry year (Rs L), Jul 2022 window:",
       G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "results_stage15.txt"), "w").write(txt + "\n")
