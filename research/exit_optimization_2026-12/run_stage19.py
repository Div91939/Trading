"""Stage 19: Rs 10k per trade (100 slots in the Rs 10L book) and/or add-ons
starting at +10% (then every +5%) instead of +20%. Add-on size Rs 10k or 20k;
add-on pot Rs 15L throughout. Live exit, charges (the fixed Rs 15.93 DP charge
per sell weighs twice as much on Rs 10k), realistic fills.
Run: python run_stage19.py -> results_stage19.txt"""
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


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def run(trade, addon_start, addon_size, start):
    D.TRADE_SIZE = trade
    D.MAX_OPEN_POSITIONS = int(D.MAX_CAPITAL_RS // trade)
    D.ADDON_START_PCT, D.ADDON_SIZE = addon_start, addon_size
    closed, openp, _, skipped = D.run_book(ST, start_date=start)
    ac, ao, ask = D.run_addons(ST, closed, openp)
    end = max(pd.Timestamp(s["dates"][-1]) for s in ST)
    nd = len(pd.bdate_range(start, end))
    m = np.array([t["ret_pct"] for t in closed]); a = np.array([t["ret_pct"] for t in ac])
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    main_cap = (sum(trade * t["exit_day"] for t in closed) + sum(trade * t["days_held"] for t in openp)) / nd
    add_days = [(t["exit_date"] - t["buy_date"]).days * 252 / 365 for t in ac] + \
               [(t["mark_date"] - t["buy_date"]).days * 252 / 365 for t in ao]
    add_cap = addon_size * sum(add_days) / nd
    r = dict(trades=len(m), fires_skipped=sum(1 for s in skipped if s["reason"] == "book_full"),
             stopped=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100, avg=m.mean(), core=core(m),
             stop_loss_L=sum(t["pnl_rs"] for t in closed if t["exit_reason"] in STOPS) / 1e5,
             main_cap_L=main_cap / 1e5, main_L=main_L,
             addons=len(a), add_skipped=ask, add_avg=a.mean() if len(a) else np.nan,
             add_core=core(a) if len(a) > 20 else np.nan, add_cap_L=add_cap / 1e5, add_L=add_L,
             system_L=main_L + add_L,
             ret_on_cap_pa=(main_L + add_L) * 1e5 / (main_cap + add_cap) / (nd / 252) * 100)
    if start < "2026":
        for y in range(2022, 2027):
            r[f"sys{y}"] = (sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y)
                            + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r


CONFIGS = [
    ("LIVE: Rs 20k trades, add-ons from +20% (Rs 20k)", 20000, 20.0, 20000),
    ("Rs 20k trades, add-ons from +10% (Rs 20k)", 20000, 10.0, 20000),
    ("Rs 10k trades, add-ons from +20% (Rs 10k)", 10000, 20.0, 10000),
    ("Rs 10k trades, add-ons from +20% (Rs 20k)", 10000, 20.0, 20000),
    ("Rs 10k trades, add-ons from +10% (Rs 10k)", 10000, 10.0, 10000),
    ("Rs 10k trades, add-ons from +10% (Rs 20k)", 10000, 10.0, 20000),
]
rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for label, tr, ast, asz in CONFIGS:
        rows.append(dict(window=win, config=label, **run(tr, ast, asz, start)))
G = pd.DataFrame(rows).set_index(["window", "config"])
cols = ["trades", "fires_skipped", "stopped", "avg", "core", "stop_loss_L", "main_cap_L", "main_L",
        "addons", "add_skipped", "add_avg", "add_core", "add_cap_L", "add_L", "system_L", "ret_on_cap_pa"]
out = [__doc__,
       "P&L Rs lakh incl. open positions. main_cap_L / add_cap_L = average capital actually in use; "
       "ret_on_cap_pa = system P&L per rupee in use per year; add_skipped = add-ons refused, pot full",
       G[cols].round(2).to_string(),
       "\nRealized system P&L by entry year (Rs L), Jul 2022 window:",
       G.loc["2022-07 ->"][[f"sys{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage19.txt"), "w").write(txt + "\n")
