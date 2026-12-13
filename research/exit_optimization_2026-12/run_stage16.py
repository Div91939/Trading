"""Stage 16: separate rules for trades that drop right after the buy.
A trade is a DROPPER if its close goes below a threshold within the first few
days (trigger definitions below; entry is the fire-day close = day 0). From the
day it is flagged, a DROPPER rule applies on top of the live exit. Trades that
are never flagged keep the live exit unchanged (-10% close stop until +15%,
then +9% lock and the ATR trail, etc.). All dropper exits are decided on the
close and sold at that close (lower-circuit-locked days wait for the next open).
Live engine: Rs 10L main book, Rs 15L add-on pot, charges, realistic fills.
Run: python run_stage16.py -> results_stage16.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 260)
LIVE_SIM = D.simulate_ratchet

TRIGGERS = {                      # name: (max day, close threshold % vs entry)
    "day-1 close < entry": (1, 0.0),
    "close < entry, days 1-3": (3, 0.0),
    "close <= -3%, days 1-3": (3, -3.0),
    "close <= -5%, days 1-3": (3, -5.0),
}
RULES = {
    "stop -5%": ("stop", 5.0),
    "stop -7%": ("stop", 7.0),
    "day 5: sell if below entry": ("cut", 5),
    "day 10: sell if below entry": ("cut", 10),
    "sell when back to entry": ("recover", 0.0),
    "sell when back to +3%": ("recover", 3.0),
    "time limit 20 days": ("time", 20),
}
TRIG, RULE = None, None
FLAGS = []                        # (flagged, reached +15% at some point) per simulated trade, for the live profile


def sim(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    n = len(c)
    tw = trail_pct / 100
    stop = entry_price * (1 - D.HARD_STOP_PCT / 100)
    lock_lvl = entry_price * (1 + D.RATCHET_LOCK_PCT / 100)
    arm_lvl = entry_price * (1 + D.RATCHET_ARM_PCT / 100)
    backstop = entry_price * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended = False, entry_price, None, False
    tday, tlvl = TRIG
    kind, val = RULE if RULE else (None, None)
    flagged, flag_day = False, None
    k = 0
    while True:
        k += 1
        j = entry_idx + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - entry_idx, mark_date=dates[last],
                        mark_price=c[last], trailing_active=armed, peak=peak,
                        stop_level=max(stop, peak * (1 - tw)) if armed else stop,
                        exit_blocked=pending is not None, flagged=flagged)
        locked = D._locked_down(o, h, l, c, j)
        if pending is not None:
            if locked:
                continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=o[j],
                        exit_reason=pending, circuit_delayed=True, flagged=flagged)
        if l[j] <= backstop:
            if locked:
                pending = "backstop_20pct"; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j],
                        exit_price=min(backstop, o[j]), exit_reason="backstop_20pct",
                        circuit_delayed=False, flagged=flagged)
        tlev = peak * (1 - tw) if armed else -np.inf
        reason = None
        if c[j] <= max(stop, tlev):
            reason = (("long_trail" if extended else "trail_stop") if tlev > stop else
                      "profit_lock" if stop > entry_price else "hard_stop_10pct")
        if not flagged and k <= tday and c[j] < entry_price * (1 + tlvl / 100) - 1e-12 and not armed:
            flagged, flag_day = True, k
        if reason is None and flagged and kind is not None and not armed:
            r = c[j] / entry_price * 100 - 100
            if (kind == "stop" and r <= -val) or (kind == "cut" and k == val and r < 0) or \
               (kind == "recover" and k > flag_day and r >= val) or (kind == "time" and k >= val):
                reason = "dropper_exit"
        if reason is not None:
            if locked:
                pending = reason; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason=reason, circuit_delayed=False, flagged=flagged)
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
                        exit_reason="time_exit", circuit_delayed=False, flagged=flagged)


# run_book drops unknown keys, so record the flag through a wrapper keyed by (entry date, price)
FLAGMAP = {}


def sim_rec(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    res = sim(o, h, l, c, dates, entry_idx, entry_price, trail_pct)
    FLAGMAP[(pd.Timestamp(dates[entry_idx]), float(entry_price))] = res["flagged"]
    return res


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
STOPS = ("hard_stop_10pct", "backstop_20pct")
WIN = ("trail_stop", "profit_lock", "long_trail")
D.simulate_ratchet = sim_rec


def run(start):
    FLAGMAP.clear()
    closed, openp, _, _ = D.run_book(ST, start_date=start)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    fl = np.array([FLAGMAP.get((pd.Timestamp(t["entry_date"]), float(t["entry_price"])), False) for t in closed])
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(n=len(m), flagged=fl.mean() * 100, drop_avg=m[fl].mean(), rest_avg=m[~fl].mean(),
             stop10=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
             loss_rs_L=m[m <= 0].sum() * D.TRADE_SIZE / 100 / 1e5,
             win=(m > 0).mean() * 100, avg=m.mean(), core=core(m),
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r, closed, fl


out = [__doc__]
p = out.append

# Part A: profile of droppers under the LIVE exit (live book, Jul 2022 ->)
p("PART A: how early droppers end under the LIVE exit (live book, Jul 2022 -> now)")
prof = []
for tname, trig in TRIGGERS.items():
    TRIG, RULE = trig, None
    _, closed, fl = run("2022-07-01")
    for grp, mask in (("dropper", fl), ("not flagged", ~fl)):
        ts = [t for t, f in zip(closed, mask) if f]
        rr = np.array([t["ret_pct"] for t in ts])
        prof.append(dict(trigger=tname, group=grp, n=len(ts), share=len(ts) / len(closed) * 100,
                         stopped=np.mean([t["exit_reason"] in STOPS for t in ts]) * 100,
                         reached15=np.mean([t["exit_reason"] in WIN for t in ts]) * 100,
                         avg=rr.mean(), median=np.median(rr), core=core(rr),
                         pnl_L=rr.sum() * D.TRADE_SIZE / 100 / 1e5))
p(pd.DataFrame(prof).set_index(["trigger", "group"]).round(2).to_string())
p("stopped = ended at -10% stop/backstop; reached15 = ended via the +15% lock/trail (became a winner)\n")

# Part B: dropper rules inside the full system
rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    TRIG, RULE = (0, 0.0), None
    rows.append(dict(window=win, rule="LIVE", **run(start)[0]))
    for tname, trig in TRIGGERS.items():
        for rname, rule in RULES.items():
            TRIG, RULE = trig, rule
            rows.append(dict(window=win, rule=f"{tname} | {rname}", **run(start)[0]))
D.simulate_ratchet = LIVE_SIM
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["n", "flagged", "drop_avg", "rest_avg", "stop10", "loss_rs_L", "win", "avg", "core", "hold",
        "main_L", "add_L", "system_L"]
p("PART B: dropper rule applied (live exit for everything else). flagged = % of trades flagged as droppers; "
  "drop_avg / rest_avg = avg net % of droppers / other trades; loss_rs_L = sum of losing trades; P&L Rs lakh incl. open")
p(G[cols].round(2).to_string())
p("\nRealized system P&L by entry year (Rs L), Jul 2022 window:")
p(G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string())
txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "results_stage16.txt"), "w").write(txt + "\n")
