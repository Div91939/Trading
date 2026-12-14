import sys, pandas as pd, numpy as np
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 300); pd.set_option("display.max_colwidth", 70)
G = pd.read_pickle(sys.argv[1] if len(sys.argv) > 1 else "grid2.pkl")
live = G[G.fam == "live"].iloc[0]
H = [c[5:-4] for c in G.columns if c.startswith("htest") and c.endswith(".avg")]
Y = [2023, 2024, 2025, 2026]
for m in ["main_L", "core", "avg", "sys_L"]:
    G[f"hw_{m}"] = sum((G[f"htest{h}.{m}"] > live[f"htest{h}.{m}"]).astype(int) for h in H)
    G[f"yw_{m}"] = sum((G[f"test{y}.{m}"] > live[f"test{y}.{m}"]).astype(int) for y in Y)
    G[f"d_{m}"] = sum(G[f"test{y}.{m}"] - live[f"test{y}.{m}"] for y in Y)
cols = ["fam", "rule", "full.n", "full.avg", "full.core", "full.win", "full.main_L", "full.add_L", "full.sys_L", "full.sys_cap_L",
        "yw_main_L", "hw_main_L", "yw_core", "hw_core", "d_main_L", "d_sys_L"]
print(f"half-year folds: {len(H)}  ({H})")
print(G.sort_values("full.main_L", ascending=False)[cols].round(2).to_string(index=False))
print("\nBLIND PICKS")
for obj in ["main_L", "core", "avg", "sys_L"]:
    for fams in (list(G.fam.unique()),):
        rows = []
        for h in H:
            p = G.loc[G[f"htrain{h}.{obj}"].idxmax()]
            rows.append((h, p.rule, p[f"htest{h}.main_L"] - live[f"htest{h}.main_L"], p[f"htest{h}.core"] - live[f"htest{h}.core"], p[f"htest{h}.sys_L"] - live[f"htest{h}.sys_L"]))
        X = pd.DataFrame(rows, columns=["half", "pick", "dmain", "dcore", "dsys"])
        print(f"\nby {obj}: sum dmain {X.dmain.sum():+.2f}L  dcore wins {(X.dcore>0).sum()}/{len(X)}  dsys {X.dsys.sum():+.2f}L")
        print(X.round(2).to_string(index=False))
