import os, sys, pandas as pd, numpy as np
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 60); pd.set_option("display.max_rows", 200)
G = pd.read_pickle("grid.pkl"); WF = [2023, 2024, 2025, 2026]
live = G[G.fam == "live"].iloc[0]
def wf(G, obj):
    rows = []
    for y in WF:
        p = G.loc[G[f"train{y}.{obj}"].idxmax()]
        rows.append(dict(year=y, pick=p.rule, **{m: p[f"test{y}.{m}"] for m in ["n","avg","core","win","main_L","add_L","sys_L","lock_avg"]},
                         live_avg=live[f"test{y}.avg"], live_core=live[f"test{y}.core"], live_sys=live[f"test{y}.sys_L"]))
    return pd.DataFrame(rows)
out = []
out.append("LIVE rule, by entry year (test-year metrics are what the live rule earned; note it was itself chosen with 2022-26 hindsight):")
L = pd.DataFrame({y: {m: live[f"test{y}.{m}"] for m in ["n","avg","core","med","win","stop_pct","lock_n","lock_avg","main_L","add_L","sys_L"]} for y in [2022]+WF}).T
out.append(L.round(2).to_string())
out.append("Full period: " + ", ".join(f"{m} {live['full.'+m]:.2f}" for m in ["n","avg","core","win","main_L","add_L","sys_L"]))
for obj in ["avg", "core", "sys_L"]:
    R = wf(G, obj)
    out.append(f"\nBLIND PICK by train {obj}:")
    out.append(R.round(2).to_string(index=False))
    out.append(f"  sum test 2023-26: pick sys {R.sys_L.sum():.1f}L vs live {R.live_sys.sum():.1f}L | mean avg {R.avg.mean():.2f} vs {R.live_avg.mean():.2f} | mean core {R.core.mean():.2f} vs {R.live_core.mean():.2f}")
# family-level: blind pick restricted to live + one family
out.append("\nFAMILY BLIND PICKS (live + that family only), mean over 2023-26 test years; objective = core / avg / sys")
fam_rows = []
for fam in G.fam.unique():
    if fam == "live": continue
    H = G[G.fam.isin(["live", fam])]
    d = dict(family=fam, n_rules=len(H) - 1)
    for obj in ["avg", "core", "sys_L"]:
        R = wf(H, obj)
        d[f"{obj}:avg"] = R.avg.mean(); d[f"{obj}:core"] = R.core.mean(); d[f"{obj}:sys"] = R.sys_L.sum()
        d[f"{obj}:picks_live"] = (R.pick == live.rule).sum()
    fam_rows.append(d)
out.append(pd.DataFrame(fam_rows).round(2).to_string(index=False))
out.append(f"live: avg {np.mean([live[f'test{y}.avg'] for y in WF]):.2f} core {np.mean([live[f'test{y}.core'] for y in WF]):.2f} sys {sum(live[f'test{y}.sys_L'] for y in WF):.1f}")
# consistency table: rules that beat live on core in every test year AND sys sum
cols = []
for y in WF:
    G[f"dcore{y}"] = G[f"test{y}.core"] - live[f"test{y}.core"]
    G[f"dsys{y}"] = G[f"test{y}.sys_L"] - live[f"test{y}.sys_L"]
    G[f"davg{y}"] = G[f"test{y}.avg"] - live[f"test{y}.avg"]
G["core_wins"] = sum((G[f"dcore{y}"] > 0).astype(int) for y in WF)
G["sys_wins"] = sum((G[f"dsys{y}"] > 0).astype(int) for y in WF)
G["avg_wins"] = sum((G[f"davg{y}"] > 0).astype(int) for y in WF)
G["dsys_tot"] = sum(G[f"dsys{y}"] for y in WF)
show = ["fam","rule","full.n","full.avg","full.core","full.win","full.lock_n","full.lock_avg","full.main_L","full.add_L","full.sys_L","core_wins","avg_wins","sys_wins","dsys_tot"]
out.append("\nTOP 25 by full-period core (IN-SAMPLE, for orientation only):")
out.append(G.sort_values("full.core", ascending=False)[show].head(25).round(2).to_string(index=False))
out.append("\nTOP 25 by full-period system P&L (IN-SAMPLE):")
out.append(G.sort_values("full.sys_L", ascending=False)[show].head(25).round(2).to_string(index=False))
out.append("\nFamily medians (full period):")
out.append(G.groupby("fam")[["full.avg","full.core","full.win","full.main_L","full.add_L","full.sys_L","core_wins","sys_wins"]].median().round(2).to_string())
txt = "\n".join(out); print(txt); open("results_wf.txt", "w").write(txt + "\n")
