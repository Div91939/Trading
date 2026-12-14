from common import *
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200); pd.set_option("display.max_colwidth", 40)
X = pd.read_pickle("/tmp/gridE.pkl"); X["name"] = X.entry + " | " + X.hard.astype(str) + " | " + X.re + " | " + X.ratchet
live = X[(X.entry == "PROD") & (X.hard == -10) & (X.re == "no re-entry") & (X.ratchet == "L9|T3 (live)")].iloc[0]
out = [f"LIVE (prod entries, -10, L9|T3, no budget): deals {live.deals} avg {live.avg:.2f} core {live.core:.2f} med {live.med:.2f} win {live.win:.1f} per100d {live.ret_per_100d:.2f}"]
cols = ["entry", "hard", "re", "ratchet", "deals", "per_yr", "avg", "core", "med", "win", "days", "legs", "ret_per_100d", "pnl_L"] + [f"core{y}" for y in YEARS]
out.append(X.sort_values("core", ascending=False)[cols].head(30).round(2).to_string(index=False))
for f in ["entry", "hard", "re", "ratchet"]:
    out.append(f"factor {f}: " + "; ".join(f"{k}: avg {g.avg.mean():.2f} core {g.core.mean():.2f} win {g.win.mean():.1f} per100d {g.ret_per_100d.mean():.1f}" for k, g in X.groupby(f)))
for obj in ["avg", "core"]:
    rows = []
    for y in [2023, 2024, 2025, 2026]:
        p = X.loc[X[f"tr_{obj}{y}"].idxmax()]
        rows.append(dict(y=y, pick=p["name"], n=p[f"n{y}"], avg=p[f"avg{y}"], core=p[f"core{y}"], live_n=live[f"n{y}"], live_avg=live[f"avg{y}"], live_core=live[f"core{y}"]))
    R = pd.DataFrame(rows)
    out.append(f"\nBLIND WF on train {obj}:\n" + R.round(2).to_string(index=False) +
               f"\n  mean avg {R.avg.mean():.2f} vs live {R.live_avg.mean():.2f}; mean core {R.core.mean():.2f} vs {R.live_core.mean():.2f}; better avg {sum(R.avg>R.live_avg)}/4 core {sum(R.core>R.live_core)}/4")
txt = "\n".join(out); print(txt); open("results_E_joint.txt", "w").write(txt + "\n")
