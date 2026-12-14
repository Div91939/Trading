from common import *
pd.set_option("display.width", 270); pd.set_option("display.max_rows", 300)
X = pd.read_pickle("/tmp/addons.pkl")
cur = X[(X.start == 20) & (X.step == 5) & (X.maxn == 99) & (X.own_stop == 0)].iloc[0]
cols = ["start", "step", "maxn", "own_stop", "n", "parents", "avg", "core", "med", "win", "pnl_L", "ex_top10_L", "top10_share", "cap_avg_L", "cap_max_L", "ret_on_avg_cap_pa"] + [f"avg{y}" for y in YEARS] + [f"ex3_{y}" for y in YEARS]
out = ["CURRENT add-on rule (+20%, every +5%, unlimited, exit with parent) on the new main book, no pot cap:\n" + cur[cols].to_frame().T.round(2).to_string(index=False)]
for f in ["start", "step", "maxn", "own_stop"]:
    out.append(f"factor {f}: " + "; ".join(f"{k}: avg {g.avg.mean():.2f} core {g.core.mean():.2f} win {g.win.mean():.0f} pnl {g.pnl_L.mean():.1f}L exTop10 {g.ex_top10_L.mean():.1f}L capmax {g.cap_max_L.mean():.1f}L" for k, g in X.groupby(f)))
out.append("\nTop 20 by avg per add-on:\n" + X.sort_values("avg", ascending=False)[cols].head(20).round(2).to_string(index=False))
out.append("\nTop 20 by profit OUTSIDE the 10 biggest parents:\n" + X.sort_values("ex_top10_L", ascending=False)[cols].head(20).round(2).to_string(index=False))
for obj in ["avg", "core", "ex"]:
    rr = []
    for y in [2023, 2024, 2025, 2026]:
        p = X.loc[X[f"tr_{obj}{y}"].idxmax()]
        rr.append(f"{y}: start {p.start} step {p.step} max {p.maxn} stop {p.own_stop} -> test avg {p[f'avg{y}']:.2f} (cur {cur[f'avg{y}']:.2f}), P&L {p[f'pnl{y}']:.2f}L (cur {cur[f'pnl{y}']:.2f}), ex-top3 {p[f'ex3_{y}']:.2f}L (cur {cur[f'ex3_{y}']:.2f})")
    out.append(f"\nBLIND WF on train {obj}:\n  " + "\n  ".join(rr))
txt = "\n".join(out); print(txt); open("results_K_addons.txt", "w").write(txt + "\n")
