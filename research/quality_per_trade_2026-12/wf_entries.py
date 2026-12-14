from common import *
X = pd.read_pickle("/tmp/gridB.pkl"); X["name"] = X.mom + " | " + X.rev + " | " + X.reb
X = X[~X.rev.str.contains(r"\*")]          # grades are fitted in-sample: excluded from blind selection
base = X[(X.mom == "MOM") & (X.rev == "REV all") & (X.reb == "REB off")].iloc[0]   # = production entries
out = []
for obj in ["avg", "core"]:
    for floor in [0, 100, 200]:
        rows = []
        for y in [2023, 2024, 2025, 2026]:
            ok = X[X[f"tr_n{y}"] / (y - 2022.5) >= floor] if floor else X
            p = ok.loc[ok[f"tr_{obj}{y}"].idxmax()]
            rows.append(dict(y=y, pick=p["name"], n=p[f"n{y}"], avg=p[f"avg{y}"], core=p[f"core{y}"],
                             prod_n=base[f"n{y}"], prod_avg=base[f"avg{y}"], prod_core=base[f"core{y}"]))
        R = pd.DataFrame(rows)
        out.append(f"\nWF pick on train {obj}, min {floor} deals/yr in train:\n" + R.round(2).to_string(index=False)
                   + f"\n  mean test avg {R.avg.mean():.2f} vs prod {R.prod_avg.mean():.2f}; core {R.core.mean():.2f} vs {R.prod_core.mean():.2f}; "
                     f"avg better {sum(R.avg > R.prod_avg)}/4, core better {sum(R.core > R.prod_core)}/4")
txt = "\n".join(out); print(txt); open("results_B_entry_wf.txt", "w").write(txt + "\n")
