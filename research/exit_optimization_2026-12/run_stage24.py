"""Stage 24: early trail + re-buy.
EARLY TRAIL: once a CLOSE reaches +ARM% above the buy, a trail sits TRAIL%
below the highest close since then (checked on the close, sold at that close).
If the day's HIGH later reaches +15% the live rules take over (+9% lock, 3x ATR
trail on closes, 60/long-trail rules) and the early trail is dropped. Below
+ARM% nothing changes (-10% close stop, -20% backstop, 45 days).
RE-BUY: after an early-trail sale the stock is watched for WATCH trading days;
the first close ABOVE the sale price buys it again at that close (new Rs 20k
position, same rules, can repeat). Re-buys need a free slot in the Rs 10L book
and go ahead of new fires that day; MOM first as live; add-ons as live, on
each position. A fresh REV/MOM fire on a watched stock is taken as a normal
entry. Validation: with both rules off this book reproduces the live book.
Run: python run_stage24.py -> results_stage24.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import dryrun_update as D

pd.set_option("display.width", 260)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
STOPS = ("hard_stop_10pct", "backstop_20pct")


def sim(o, h, l, c, dates, ei, ep, trail_pct, early):
    """simulate_ratchet (dryrun_update.py) plus the optional early trail."""
    n = len(c); tw = trail_pct / 100
    stop = ep * (1 - D.HARD_STOP_PCT / 100)
    lock_lvl = ep * (1 + D.RATCHET_LOCK_PCT / 100)
    arm_lvl = ep * (1 + D.RATCHET_ARM_PCT / 100)
    backstop = ep * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended = False, ep, None, False
    e_on, e_peak = False, ep
    k = 0
    while True:
        k += 1; j = ei + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - ei, mark_date=dates[last], mark_price=c[last],
                        trailing_active=armed or e_on, peak=peak, stop_level=stop, exit_blocked=pending is not None)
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
        elev = e_peak * (1 - early[1] / 100) if (early and e_on and not armed) else -np.inf
        if c[j] <= max(stop, tlev, elev):
            if elev > max(stop, tlev):
                reason = "early_trail"
            else:
                reason = (("long_trail" if extended else "trail_stop") if tlev > stop else
                          "profit_lock" if stop > ep else "hard_stop_10pct")
            if locked:
                pending = reason; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j], exit_reason=reason,
                        circuit_delayed=False)
        if not armed and h[j] >= arm_lvl:
            armed, peak = True, c[j]
        elif armed and c[j] > peak:
            peak = c[j]
        if h[j] >= arm_lvl:
            stop = max(stop, lock_lvl)
        if early and not armed:
            if not e_on and c[j] >= ep * (1 + early[0] / 100):
                e_on, e_peak = True, c[j]
            elif e_on and c[j] > e_peak:
                e_peak = c[j]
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


def book(start, early=None, watch=0):
    start = pd.Timestamp(start)
    idx = [{d: i for i, d in enumerate(s["dates"])} for s in ST]
    by_date = {}
    for si, s in enumerate(ST):
        i0 = int(np.searchsorted(s["dates"], np.datetime64(start)))
        for i in range(max(252, i0), len(s["c"])):
            if s["fired"][i] in ("REV", "MOM"):
                by_date.setdefault(s["dates"][i], []).append(dict(si=si, i=i, signal=s["fired"][i],
                                                                  universe=s["universe"], name=s["name"]))
    all_dates = sorted({d for s in ST for d in s["dates"] if d >= np.datetime64(start)})
    closed, openp = [], []
    busy = {}          # si -> exit date (None = open)
    active = []
    watching = {}      # si -> (sale_price, sale idx, last idx to watch, signal, chain)
    chain_n = 0
    for d in all_dates:
        active = [x for x in active if x is None or x > d]
        cands = []
        for si, (px, sold, until, sig, ch) in list(watching.items()):
            j = idx[si].get(d)
            if j is None or j <= sold:
                continue
            if j > until:
                del watching[si]; continue
            if ST[si]["c"][j] > px:
                cands.append(dict(si=si, i=j, signal=sig, rebuy=True, chain=ch))
                del watching[si]
        rb = {c_["si"] for c_ in cands}
        fires = [f for f in by_date.get(d, []) if f["si"] not in rb]
        for f in D._rank(fires, D.PRIORITY):
            cands.append(dict(f, rebuy=False, chain=None))
        for cd in cands:
            si, i = cd["si"], cd["i"]; s = ST[si]
            if si in busy and (busy[si] is None or busy[si] >= d):
                continue
            if len(active) >= D.MAX_OPEN_POSITIONS:
                continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                continue
            ep = s["c"][i]
            watching.pop(si, None)          # bought (fresh fire on a watched stock ends the watch)
            if cd["chain"] is None:
                chain_n += 1; cd["chain"] = chain_n
            res = sim(s["o"], s["h"], s["l"], s["c"], s["dates"], i, ep, D.trail_pct_for(s["atr_pct"][i]), early)
            res = D._cut_at_split(s, i, res)
            base = dict(universe=s["universe"], stock=s["name"], signal=cd["signal"], fire_date=pd.Timestamp(d),
                        entry_date=pd.Timestamp(d), entry_price=ep, rebuy=cd["rebuy"], chain=cd["chain"])
            if res["status"] == "closed":
                sv = D.TRADE_SIZE * res["exit_price"] / ep; ch = D.charges_rs(D.TRADE_SIZE, sv)
                pnl = sv - D.TRADE_SIZE - ch
                closed.append(dict(base, exit_date=pd.Timestamp(res["exit_date"]), exit_day=res["exit_day"],
                                   exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                                   ret_pct=pnl / D.TRADE_SIZE * 100, pnl_rs=pnl))
                busy[si] = np.datetime64(pd.Timestamp(res["exit_date"]))
                active.append(busy[si])
                if watch and res["exit_reason"] == "early_trail":
                    x = i + res["exit_day"]
                    watching[si] = (res["exit_price"], x, x + watch, cd["signal"], cd["chain"])
            else:
                mv = D.TRADE_SIZE * res["mark_price"] / ep; ch = D.charges_rs(D.TRADE_SIZE, mv)
                openp.append(dict(base, unrealized_pnl_rs=mv - D.TRADE_SIZE - ch,
                                  unrealized_pct=(mv - D.TRADE_SIZE - ch) / D.TRADE_SIZE * 100))
                busy[si] = None; active.append(None)
    return closed, openp


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def stats(closed, openp):
    ac, ao, _ = D.run_addons(ST, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    et = [t["ret_pct"] for t in closed if t["exit_reason"] == "early_trail"]
    rb = [t["ret_pct"] for t in closed if t["rebuy"]]
    ch = pd.Series({}, dtype=float)
    if closed:
        ch = pd.DataFrame(closed).groupby("chain").pnl_rs.sum() / D.TRADE_SIZE * 100
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(buys=len(m), rebuys=len(rb), signals=len(ch),
             stopped=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
             early_pct=len(et) / len(m) * 100, early_avg=np.mean(et) if et else np.nan,
             rebuy_avg=np.mean(rb) if rb else np.nan,
             win=(m > 0).mean() * 100, avg=m.mean(), median=np.median(m), core=core(m),
             per_signal=ch.mean(), per_signal_core=core(ch.values),
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    for y in range(2022, 2027):
        r[f"avg{y}"] = np.mean([t["ret_pct"] for t in closed if t["entry_date"].year == y] or [np.nan])
        r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if t["entry_date"].year == y)
                        + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


# validation: rules off == live book
lc, lo, _, _ = D.run_book(ST, start_date="2022-07-01")
bc, bo = book("2022-07-01")
assert len(lc) == len(bc) and len(lo) == len(bo), (len(lc), len(bc), len(lo), len(bo))
assert abs(sum(t["pnl_rs"] for t in lc) - sum(t["pnl_rs"] for t in bc)) < 1, "validation failed"

VARIANTS = [("LIVE", None, 0),
            ("+3% arms 2% trail, no re-buy", (3, 2), 0),
            ("+3% arms 2% trail, re-buy 5d (ASKED)", (3, 2), 5),
            ("+3% arms 2% trail, re-buy 10d", (3, 2), 10),
            ("+3% arms 3% trail, re-buy 5d", (3, 3), 5),
            ("+5% arms 2% trail, re-buy 5d", (5, 2), 5),
            ("+5% arms 3% trail, re-buy 5d", (5, 3), 5)]
rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for lab, early, watch in VARIANTS:
        rows.append(dict(window=win, rule=lab, **stats(*book(start, early, watch))))
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["buys", "rebuys", "signals", "stopped", "early_pct", "early_avg", "rebuy_avg", "win", "avg", "median", "core",
        "per_signal", "per_signal_core", "hold", "main_L", "add_L", "system_L"]
out = [__doc__, "Validation passed: rules off reproduces the live book (trades, open positions, P&L).",
       "buys = all buys incl. re-buys; signals = original fires taken; early_pct/early_avg = % of buys sold by the early "
       "trail and their avg net %; rebuy_avg = avg net % of re-buy positions; avg/core per buy; per_signal = total net "
       "% per original signal (its buy + all re-buys, Rs 20k each); P&L Rs lakh incl. open",
       G[cols].round(2).to_string(),
       "\nAvg net % per buy by entry year:", G[[f"avg{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nRealized system P&L (main + add-ons) by entry year, Rs L:",
       G[[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage24.txt"), "w").write(txt + "\n")
