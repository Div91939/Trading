from common import *
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 300)
X = pd.read_pickle("/tmp/gridC.pkl")
out = []
cols = ["entry", "hard", "d0", "fb", "s1", "s3", "deals", "avg", "core", "med", "win", "days", "pnl_L", "ret_per_100d"] + [f"core{y}" for y in YEARS]
for en, G in X.groupby("entry"):
    b = G[(G.hard == -10) & (G.d0 == 0) & (G.fb == "fb none") & (G.s1 == -99) & (G.s3 == -99)].iloc[0]
    out.append(f"\n===== {en}: base (new exit, no tiers) avg {b.avg:.2f} core {b.core:.2f} med {b.med:.2f} win {b.win:.1f} deals {b.deals}")
    # marginal effect of each factor (mean over the rest)
    for f in ["hard", "d0", "fb", "s1", "s3"]:
        out.append(f"  factor {f}: " + "; ".join(f"{k}: avg {v.avg.mean():.2f} core {v.core.mean():.2f} win {v.win.mean():.1f}" for k, v in G.groupby(f)))
    out.append(G.sort_values("core", ascending=False)[cols].head(12).round(2).to_string(index=False))
    # walk-forward: pick on train core / avg
    for obj in ["avg", "core"]:
        rows = []
        for y in [2023, 2024, 2025, 2026]:
            p = G.loc[G[f"tr_{obj}{y}"].idxmax()]
            rows.append(f"{y}: pick hard{p.hard:g} d0={p.d0} {p.fb} s1={p.s1} s3={p.s3} -> avg {p[f'avg{y}']:.2f} core {p[f'core{y}']:.2f} (base {b[f'avg{y}']:.2f}/{b[f'core{y}']:.2f})")
        out.append(f"  WF by {obj}: " + " | ".join(rows))
txt = "\n".join(out); print(txt); open("results_C_tiers.txt", "w").write(txt + "\n")
