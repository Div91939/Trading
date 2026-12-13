"""Stage 27: time cut -- if +X% isn't made by day Y, sell at day Y's close.
Two meanings of "made":
  NEVER = the best close from day 1 to day Y never reached +X%
  NOW   = day Y's close is below +X%
Applies only to trades not yet armed (+15% high); sold at day Y's close
(a lower-circuit-locked day waits for the next unlocked open). Everything else
live (ratchet exit, add-ons, Rs 10L book, MOM first), on the -10% stop and the
-15% stop (backstop -25%) from stage 26. Uses stage 24's validated book.
Run: python run_stage27.py -> results_stage27.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "run_stage24.py")).read()
src = src[:src.index("VARIANTS =")].replace("os.path.abspath(__file__)", repr(os.path.join(HERE, "run_stage24.py")))
exec(src)


def sim_cut(o, h, l, c, dates, ei, ep, trail_pct, rule):
    """simulate_ratchet + time cut. rule = (kind, X, Y) or None."""
    n = len(c); tw = trail_pct / 100
    stop = ep * (1 - D.HARD_STOP_PCT / 100)
    lock_lvl = ep * (1 + D.RATCHET_LOCK_PCT / 100)
    arm_lvl = ep * (1 + D.RATCHET_ARM_PCT / 100)
    backstop = ep * (1 - D.BACKSTOP_PCT / 100)
    armed, peak, pending, extended, best = False, ep, None, False, -np.inf
    k = 0
    while True:
        k += 1; j = ei + k
        if j >= n:
            last = n - 1
            return dict(status="open", days_held=last - ei, mark_date=dates[last], mark_price=c[last],
                        trailing_active=armed, peak=peak, stop_level=stop, exit_blocked=pending is not None)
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
        if c[j] <= max(stop, tlev):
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
        best = max(best, c[j])
        if rule and not armed and k == rule[2]:
            ref = best if rule[0] == "NEVER" else c[j]
            if ref < ep * (1 + rule[1] / 100):
                if locked:
                    pending = "time_cut"; continue
                return dict(status="closed", exit_day=k, exit_date=dates[j], exit_price=c[j],
                            exit_reason="time_cut", circuit_delayed=False)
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


sim = sim_cut      # the book (from stage 24) calls sim(..., early) -> rule here
c0, o0 = book("2022-07-01")
assert abs(sum(t["pnl_rs"] for t in c0) - sum(t["pnl_rs"] for t in lc)) < 1 and len(c0) == len(lc)


def stats2(closed, openp):
    r = stats(closed, openp)
    cut = [t for t in closed if t["exit_reason"] == "time_cut"]
    r.update(cut_pct=len(cut) / len(closed) * 100, cut_avg=np.mean([t["ret_pct"] for t in cut]) if cut else np.nan)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    A = pd.DataFrame([dict(k=(a["stock"], str(a["parent_entry_date"])[:10]), p=a["pnl_rs"]) for a in ac]
                     + [dict(k=(a["stock"], str(a["parent_entry_date"])[:10]), p=a["unrealized_pnl_rs"]) for a in ao])
    r["add_rest_L"] = A.groupby("k").p.sum().sort_values(ascending=False).iloc[10:].sum() / 1e5
    for y in range(2022, 2027):
        r[f"core{y}"] = core([t["ret_pct"] for t in closed if t["entry_date"].year == y] or [0])
        r[f"main{y}"] = sum(t["pnl_rs"] for t in closed if t["entry_date"].year == y) / 1e5
    return r


RULES = [None] + [(kind, x, y) for kind in ("NEVER", "NOW") for y in (5, 10, 15, 20, 30) for x in (0, 3, 5)]
rows = []
for stop in (10.0, 15.0):
    D.HARD_STOP_PCT, D.BACKSTOP_PCT = stop, stop + 10
    for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
        for rule in RULES:
            lab = "no time cut" if rule is None else f"{rule[0]:5s} +{rule[1]}% by day {rule[2]}"
            rows.append(dict(stop=f"-{stop:g}%", window=win, rule=lab, **stats2(*book(start, rule))))
D.HARD_STOP_PCT, D.BACKSTOP_PCT = 10.0, 20.0
G = pd.DataFrame(rows).set_index(["stop", "window", "rule"])
cols = ["buys", "stopped", "cut_pct", "cut_avg", "win", "avg", "median", "core", "hold", "main_L", "add_L",
        "add_rest_L", "system_L"]
out = [__doc__, "Validation passed: no time cut reproduces the live book.",
       "cut_pct/cut_avg = % of trades sold by the time cut and their avg net %; core = avg without the best 5%; "
       "add_rest_L = add-on P&L outside the top 10 parent trades; P&L Rs lakh incl. open"]
for stop in ("-10%", "-15%"):
    for win in ("2022-07 ->", "2026"):
        out += [f"\n=== stop {stop}, {win} ===", G.loc[(stop, win)][cols].round(2).to_string()]
out += ["\nCore by entry year (2022-07 window):",
        G.xs("2022-07 ->", level="window")[[f"core{y}" for y in range(2022, 2027)]].round(2).to_string(),
        "\nMain-book P&L by entry year, Rs L (2022-07 window):",
        G.xs("2022-07 ->", level="window")[[f"main{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out)
open(os.path.join(HERE, "results_stage27.txt"), "w").write(txt + "\n")
G.to_csv(os.path.join(HERE, "stage27_grid.csv"))
print(txt)
