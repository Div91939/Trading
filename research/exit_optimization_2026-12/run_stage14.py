"""Stage 14: add-on stop at the second-to-last add-on's buy price.
Once a position holds >= 2 add-ons, a stop sits at (buy price of the
second-to-last add-on) x (1 + X%), checked on the close (sold at that close;
a lower-circuit-locked day waits for the next unlocked open). It applies only
when it is higher than the position's existing stop/trail.
  A: the WHOLE position (main + add-ons) is sold at that stop.
  B: only the ADD-ONS are sold; the main position keeps the live exit, and no
     further add-ons are bought on that position.
Live engine otherwise (Rs 10L main book, Rs 15L add-on pot, charges, fills).
Run: python run_stage14.py -> results_stage14.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 250)
LIVE_SIM = D.simulate_ratchet
STEP, START = D.ADDON_STEP_PCT / 100, int(round(D.ADDON_START_PCT / D.ADDON_STEP_PCT))
X = None            # add-on stop offset (%), None = live


def sim_A(o, h, l, c, dates, entry_idx, entry_price, trail_pct):
    """Live ratchet + the add-on stop on the whole position."""
    n = len(c)
    tw = trail_pct / 100
    stop = entry_price * (1 - D.HARD_STOP_PCT / 100)
    lock_lvl = entry_price * (1 + D.RATCHET_LOCK_PCT / 100)
    arm_lvl = entry_price * (1 + D.RATCHET_ARM_PCT / 100)
    backstop = entry_price * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended = False, entry_price, None, False
    buys, level = [], START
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
        alev = buys[-2] * (1 + X / 100) if len(buys) >= 2 else -np.inf
        if c[j] <= max(stop, tlev, alev):
            if alev > max(stop, tlev):
                reason = "addon_stop"
            else:
                reason = (("long_trail" if extended else "trail_stop") if tlev > stop else
                          "profit_lock" if stop > entry_price else "hard_stop_10pct")
            if locked:
                pending = reason; continue
            return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                        exit_reason=reason, circuit_delayed=False)
        # add-ons bought at this close (same trigger as run_addons)
        if not D._locked_up(o, h, l, c, j):
            while c[j] >= entry_price * (1 + level * STEP):
                buys.append(c[j]); level += 1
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


def addons_B(stocks, closed, openp):
    """Add-on book where the add-ons have their own stop (variant B)."""
    by_key = {(s["universe"], s["name"]): s for s in stocks}
    events = []         # (buy_date, level, name, buy_px, exit_date|None, exit_px, mark info, reason)
    for pos, is_open in [(p, False) for p in closed] + [(p, True) for p in openp]:
        s = by_key[(pos["universe"], pos["stock"])]
        o, h, l, c, dates = s["o"], s["h"], s["l"], s["c"], s["dates"]
        e = int(np.searchsorted(dates, np.datetime64(pd.Timestamp(pos["entry_date"]))))
        end = len(c) if is_open else int(np.searchsorted(dates, np.datetime64(pd.Timestamp(pos["exit_date"]))))
        entry, level, held, done = pos["entry_price"], START, [], False
        a_exit = None                       # (date, price, reason)
        pending = False
        for j in range(e + 1, end):
            if held and not done:
                locked = D._locked_down(o, h, l, c, j)
                if pending:
                    if not locked:
                        a_exit = (dates[j], o[j], "addon_stop"); done = True
                    continue
                if len(held) >= 2 and c[j] <= held[-2][1] * (1 + X / 100):
                    if locked:
                        pending = True; continue
                    a_exit = (dates[j], c[j], "addon_stop"); done = True
                    continue
            if done:
                break
            if D._locked_up(o, h, l, c, j):
                continue
            while c[j] >= entry * (1 + level * STEP):
                held.append((dates[j], c[j], level)); level += 1
        for bd, bp, lv in held:
            events.append((pd.Timestamp(bd), lv, pos["stock"], bp, pos, is_open, s, a_exit))
    events.sort(key=lambda x: (x[0], x[1], x[2]))
    slots = int(D.ADDON_POT_RS // D.ADDON_SIZE)
    active, a_closed, a_open, skipped = [], [], [], 0
    for buy_date, level, _n, buy_px, pos, is_open, s, a_exit in events:
        active = [x for x in active if x is None or x > buy_date]
        if len(active) >= slots:
            skipped += 1; continue
        base = dict(stock=pos["stock"], buy_date=buy_date, buy_price=buy_px)
        if a_exit is not None:
            xd, xp, xr = pd.Timestamp(a_exit[0]), a_exit[1], a_exit[2]
        elif not is_open:
            xd, xp, xr = pd.Timestamp(pos["exit_date"]), pos["exit_price"], pos["exit_reason"]
        else:
            mark = s["c"][-1]; mv = D.ADDON_SIZE * mark / buy_px; ch = D.charges_rs(D.ADDON_SIZE, mv)
            a_open.append(dict(base, unrealized_pnl_rs=mv - D.ADDON_SIZE - ch)); active.append(None); continue
        sv = D.ADDON_SIZE * xp / buy_px; ch = D.charges_rs(D.ADDON_SIZE, sv); pnl = sv - D.ADDON_SIZE - ch
        a_closed.append(dict(base, exit_date=xd, exit_reason=xr, ret_pct=pnl / D.ADDON_SIZE * 100, pnl_rs=pnl))
        active.append(xd)
    return a_closed, a_open, skipped


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean()) if len(x) > k else np.nan


cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss


def run(variant, x, start):
    global X
    X = x
    D.simulate_ratchet = sim_A if (variant == "A" and x is not None) else LIVE_SIM
    closed, openp, _, _ = D.run_book(ST, start_date=start)
    if variant == "B" and x is not None:
        ac, ao, sk = addons_B(ST, closed, openp)
    else:
        ac, ao, sk = D.run_addons(ST, closed, openp)
    m = [t["ret_pct"] for t in closed]; a = [t["ret_pct"] for t in ac]
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(n=len(closed), main_avg=np.mean(m), main_core=core(m), hold=np.mean([t["exit_day"] for t in closed]),
             addon_stop_exits=sum(t["exit_reason"] == "addon_stop" for t in (closed if variant == "A" else ac)),
             a_n=len(ac), a_avg=np.mean(a), a_core=core(a), a_win=np.mean([v > 0 for v in a]) * 100,
             pot_full_skips=sk, main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    rows.append(dict(window=win, rule="LIVE (no add-on stop)", **run("A", None, start)))
    for variant in ("A", "B"):
        for x in (-5.0, -3.0, -2.0, 0.0, 2.0, 3.0):
            label = f"{variant}: {'whole position' if variant == 'A' else 'add-ons only'}, X={x:+g}%"
            rows.append(dict(window=win, rule=label, **run(variant, x, start)))
D.simulate_ratchet = LIVE_SIM
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["n", "main_avg", "main_core", "hold", "addon_stop_exits", "a_n", "a_avg", "a_core", "a_win",
        "pot_full_skips", "main_L", "add_L", "system_L"]
out = [__doc__,
       "main = main book trades (net %), a_ = add-ons (net %), core = avg without best 5%; "
       "addon_stop_exits = positions (A) / add-ons (B) sold by the new stop; P&L Rs lakh incl. open positions",
       G[cols].round(2).to_string(),
       "\nRealized system P&L by entry year (Rs L), Jul 2022 window:",
       G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "results_stage14.txt"), "w").write(txt + "\n")
