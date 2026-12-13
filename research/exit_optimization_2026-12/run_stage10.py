"""Stage 10: stop-loss sensitivity of the LIVE system (dry-run engine itself:
main book Rs 10L + add-on book Rs 15L pot, realistic fills, charges).
  A. the trail used after day 60 for winners: 5% / 10% (live) / 20%
  B. the hard stop: -5% / -10% (live) / -20%   (the -20% backstop stays)
Two windows: Jul 2022 -> now, and 2026 (the dashboard's 1 Jan view).
P&L = realized + open positions marked at the latest close (net of charges).
Run: python run_stage10.py -> results_stage10.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 250)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean()) if len(x) > k else np.nan


def run(start):
    closed, openp, _, _ = D.run_book(ST, start_date=start)
    ac, ao, sk = D.run_addons(ST, closed, openp)
    m = [t["ret_pct"] for t in closed]; a = [t["ret_pct"] for t in ac]
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    stopped = sum(1 for t in closed if t["exit_reason"] in ("hard_stop_10pct", "backstop_20pct"))
    r = dict(n=len(closed), stop_pct=stopped / len(closed) * 100, avg=np.mean(m), core=core(m),
             win=np.mean([x > 0 for x in m]) * 100, loss_avg=np.mean([x for x in m if x <= 0]),
             main_L=main_L, a_n=len(ac), a_avg=np.mean(a) if a else np.nan, a_core=core(a) if a else np.nan,
             add_L=add_L, system_L=main_L + add_L)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


rows = []
for label, trail, stop in (("LIVE: trail 10% after day 60, -10% stop", 10.0, 10.0),
                           ("trail 5% after day 60", 5.0, 10.0), ("trail 20% after day 60", 20.0, 10.0),
                           ("hard stop -5%", 10.0, 5.0), ("hard stop -20%", 10.0, 20.0)):
    D.RATCHET_LONG_TRAIL_PCT, D.HARD_STOP_PCT = trail, stop
    for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
        rows.append(dict(rule=label, window=win, **run(start)))
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["n", "stop_pct", "avg", "core", "win", "loss_avg", "main_L", "a_n", "a_avg", "a_core", "add_L", "system_L"]
print("main = main book (Rs 10L); add = add-on book (Rs 15L pot); P&L in Rs lakh incl. open positions at latest close")
print("stop_pct = trades ending at the hard stop or -20% backstop; core = avg excl. best 5%")
print(G[cols].round(2).to_string())
print("\nRealized system P&L by entry year (Rs L), Jul 2022 window:")
print(G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string())
