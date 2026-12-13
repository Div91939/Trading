"""Stage 20: tight stop. The live -10% close stop moved to -3% (also -5%, -7%
for context); everything else live (close-checked, -20% intraday backstop,
+15% -> +9% lock and ATR trail, 45/60-day rules, add-ons, Rs 10L book).
Run: python run_stage20.py -> results_stage20.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 260)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
STOPS = ("hard_stop_10pct", "backstop_20pct")
WIN = ("trail_stop", "profit_lock", "long_trail")


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def run(stop, start):
    D.HARD_STOP_PCT = stop
    closed, openp, _, skipped = D.run_book(ST, start_date=start)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    m = np.array([t["ret_pct"] for t in closed])
    st = [t for t in closed if t["exit_reason"] in STOPS]
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(trades=len(m), fires_skipped=sum(1 for s in skipped if s["reason"] == "book_full"),
             stopped=len(st) / len(m) * 100, stop_avg=np.mean([t["ret_pct"] for t in st]),
             stop_days=np.median([t["exit_day"] for t in st]),
             stop_loss_L=sum(t["pnl_rs"] for t in st) / 1e5,
             reached15=np.mean([t["exit_reason"] in WIN for t in closed]) * 100,
             win=(m > 0).mean() * 100, avg=m.mean(), median=np.median(m), core=core(m),
             charges_L=sum(t["charges_rs"] for t in closed) / 1e5,
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for stop in (10.0, 7.0, 5.0, 3.0):
        rows.append(dict(window=win, stop=f"-{stop:g}%" + (" (live)" if stop == 10 else ""), **run(stop, start)))
D.HARD_STOP_PCT = 10.0
G = pd.DataFrame(rows).set_index(["window", "stop"])
cols = ["trades", "fires_skipped", "stopped", "stop_avg", "stop_days", "stop_loss_L", "reached15", "win", "avg",
        "median", "core", "charges_L", "hold", "main_L", "add_L", "system_L"]
out = [__doc__,
       "stop_avg = avg net % of stopped trades; stop_days = median days to the stop; stop_loss_L = their total P&L; "
       "reached15 = % ending via the +15% lock/trail; charges_L = total charges paid (main book); P&L Rs lakh incl. open",
       G[cols].round(2).to_string(),
       "\nRealized system P&L by entry year (Rs L), Jul 2022 window:",
       G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage20.txt"), "w").write(txt + "\n")
