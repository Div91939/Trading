"""Stage 22: buy at the NEXT day's open instead of the fire-day close.
The signal is only known at the fire-day close, so the earliest open you can
buy at is the next morning's (an AMO / pre-open order). Selling is unchanged:
the ratchet exit already sells at the close (stop, lock, trail, time limit);
only the -20% backstop is intraday. Stops/locks/add-on levels are measured
from the actual buy price. Rs 20k, Rs 10L book, MOM first, add-ons as live.
Run: python run_stage22.py -> results_stage22.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 260)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
BY = {(s["universe"], s["name"]): s for s in ST}
STOPS = ("hard_stop_10pct", "backstop_20pct")


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def run(mode, start):
    closed, openp, pending, skipped = D.run_book(ST, start_date=start, entry_mode=mode)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    # gap from fire-day close to the next open, for every trade taken
    gaps, eday_bad = [], 0
    for t in closed + openp:
        s = BY[(t["universe"], t["stock"])]
        f = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(t["fire_date"]))))
        if f + 1 < len(s["c"]):
            gaps.append((s["o"][f + 1] / s["c"][f] - 1) * 100)
        if mode == "next_open":
            e = f + 1     # the buy day's own close/high/low are not checked by the engine
            ep = t["entry_price"]
            if s["c"][e] <= ep * 0.9 or s["l"][e] <= ep * 0.8 or s["h"][e] >= ep * 1.15:
                eday_bad += 1
    r = dict(trades=len(m), skipped_full=sum(1 for x in skipped if x["reason"] == "book_full"),
             skipped_uc=sum(1 for x in skipped if x["reason"] == "upper_circuit"),
             next_gap_avg=np.mean(gaps), next_gap_med=np.median(gaps),
             stopped=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
             win=(m > 0).mean() * 100, avg=m.mean(), median=np.median(m), core=core(m),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L, buyday_events=eday_bad)
    for y in range(2022, 2027):
        r[f"avg{y}"] = np.mean([t["ret_pct"] for t in closed if pd.Timestamp(t["entry_date"]).year == y] or [np.nan])
        r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                        + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r, closed


rows, books = [], {}
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for mode, lab in (("close", "buy fire-day close (live)"), ("next_open", "buy next day's open")):
        r, closed = run(mode, start)
        rows.append(dict(window=win, entry=lab, **r)); books[(win, mode)] = closed
G = pd.DataFrame(rows).set_index(["window", "entry"])

# same fires in both books: how much did the open cost/gain per trade?
a = {(t["universe"], t["stock"], t["fire_date"]): t for t in books[("2022-07 ->", "close")]}
b = {(t["universe"], t["stock"], t["fire_date"]): t for t in books[("2022-07 ->", "next_open")]}
both = [k for k in a if k in b]
diff = np.array([b[k]["ret_pct"] - a[k]["ret_pct"] for k in both])
px = np.array([(b[k]["entry_price"] / a[k]["entry_price"] - 1) * 100 for k in both])
same_exit = np.mean([a[k]["exit_date"] == b[k]["exit_date"] for k in both]) * 100

out = [__doc__,
       "next_gap = fire-day close -> next open, % (avg / median, trades taken); skipped_uc = next-open bar locked at the upper "
       "circuit (can't buy); buyday_events = trades whose buy day itself hit -10% on the close / -20% low / +15% high "
       "(the engine only starts checking the day after the buy); P&L Rs lakh incl. open; core = avg without the best 5%",
       G[["trades", "skipped_full", "skipped_uc", "next_gap_avg", "next_gap_med", "stopped", "win", "avg", "median",
          "core", "main_L", "add_L", "system_L", "buyday_events"]].round(2).to_string(),
       "\nAvg net % per trade by entry year:",
       G[[f"avg{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nRealized system P&L (main + add-ons) by entry year, Rs L:",
       G[[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string(),
       f"\nSame fire taken in both books (2022-07 ->): {len(both)} trades. Buy price at the open vs the close: "
       f"avg {px.mean():+.2f}%, median {np.median(px):+.2f}%, open higher in {np.mean(px > 0) * 100:.0f}%. "
       f"Net return difference (open - close): avg {diff.mean():+.2f} pts, median {np.median(diff):+.2f}; "
       f"same exit day in {same_exit:.0f}%."]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage22.txt"), "w").write(txt + "\n")
