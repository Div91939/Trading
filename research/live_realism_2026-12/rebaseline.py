"""Step 1 of going live: re-baseline the dry run under realistic execution.

1. Refactor check: the new shared-book engine with every realism switch OFF
   and no cap must reproduce the old per-stock engine (5,517 trades, +2.87%).
2. Attribution: what each realism effect costs.
3. Capital cap x crowded-day priority rule, full realism, full history.

Run from anywhere: python rebaseline.py  (~3 min)"""
import os, sys, warnings
warnings.filterwarnings("ignore")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(REPO)
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "dryrun"))
import numpy as np, pandas as pd
import dryrun_update as D
D.SPLIT_QUARANTINE = False   # added to the engine after this study ran
D.COMBINED_REBOUND = True                     # engine default changed after this study ran
D.EXIT_MODE = "legacy"                        # engine default changed after this study ran
D.TRAIL_MODE, D.TRAIL_PCT = "fixed", 2.0      # engine default changed after this study ran
D.TRADE_SIZE = 20000.0   # this study ran at Rs 20k/trade; the live dry run has since moved to Rs 10k

pd.set_option("display.width", 220)
FULL = "1990-01-01"
c_st, _ = D.collect_combined()
s_st, _ = D.collect_smallcap()
STOCKS = c_st + s_st


def run(cap=None, priority="signal", entry="close", gap=True, circ=True, cost=True):
    D.GAP_AWARE_STOPS, D.CIRCUIT_LOCKS, D.CHARGES_ON = gap, circ, cost
    closed, openp, pending, skipped = D.run_book(STOCKS, start_date=FULL, max_open=cap,
                                                 priority=priority, entry_mode=entry)
    return pd.DataFrame(closed), openp, skipped


def stats(df, skipped=(), cap=None):
    yrs = (df.exit_date.max() - df.entry_date.min()).days / 365.25
    ev = pd.concat([pd.Series(1, df.entry_date), pd.Series(-1, df.exit_date)]).groupby(level=0).sum()
    peak_open = int(ev.sort_index().cumsum().max())
    cap_rs = (cap or peak_open) * D.TRADE_SIZE
    eq = df.groupby("exit_date").pnl_rs.sum().sort_index().cumsum()
    dd = (eq - eq.cummax()).min()
    by_y = df.groupby(df.entry_date.dt.year).pnl_rs.sum() / 1e5
    return dict(trades=len(df), skipped=sum(1 for x in skipped if x["reason"] == "book_full"),
                avg_net=df.ret_pct.mean(), win=(df.ret_pct > 0).mean() * 100,
                pnl_L=df.pnl_rs.sum() / 1e5, charges_L=df.charges_rs.sum() / 1e5,
                peak_open=peak_open, capital_L=cap_rs / 1e5,
                ann_ret_on_cap=df.pnl_rs.sum() / yrs / cap_rs * 100,
                max_dd_L=dd / 1e5, worst_year_L=by_y.min(),
                **{f"y{y}": v for y, v in by_y.items()})


print("=== 1. Refactor check (all realism OFF, no cap) ===")
df, _, _ = run(gap=False, circ=False, cost=False)
print(f"trades {len(df)}  avg {df.ret_pct.mean():.2f}%   (old engine: 5517 trades, +2.87%)")
print(df.groupby(["universe", "signal"]).size().to_dict())

print("\n=== 2. Attribution, no cap (each row adds one effect) ===")
ladder = [("frictionless (old dry run)", dict(gap=False, circ=False, cost=False)),
          ("+ gap-through stops fill at open", dict(gap=True, circ=False, cost=False)),
          ("+ circuit locks (can't sell/buy)", dict(gap=True, circ=True, cost=False)),
          ("+ charges = REALISTIC, close entry", dict(gap=True, circ=True, cost=True)),
          ("REALISTIC, next-open entry", dict(gap=True, circ=True, cost=True, entry="next_open"))]
rows = []
for name, kw in ladder:
    df, _, sk = run(**kw)
    st = stats(df, sk)
    rows.append(dict(model=name, **{k: st[k] for k in ("trades", "avg_net", "win", "pnl_L", "charges_L", "peak_open")},
                     circuit_delayed=int(df.circuit_delayed.sum()),
                     upper_circ_skips=sum(1 for x in sk if x["reason"] == "upper_circuit")))
print(pd.DataFrame(rows).set_index("model").round(2).to_string())

print("\n=== 3. Capital cap x priority rule (full realism, close entry) ===")
grid = []
for cap in [None, 80, 60, 40, 30, 20]:
    for pr in (["signal"] if cap is None else ["signal", "combined_first", "deepest_drop", "strongest_up", "alpha"]):
        df, _, sk = run(cap=cap, priority=pr)
        grid.append(dict(cap=cap or "none", priority=pr, **stats(df, sk, cap)))
G = pd.DataFrame(grid).set_index(["cap", "priority"]).round(2)
print(G[["trades", "skipped", "avg_net", "win", "pnl_L", "capital_L", "ann_ret_on_cap",
         "max_dd_L", "worst_year_L"]].to_string())
print("\nP&L by entry year (Rs lakh):")
print(G[[c for c in G.columns if c.startswith("y")]].to_string())
G.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cap_priority_grid.csv"))
