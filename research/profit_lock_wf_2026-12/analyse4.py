import os, pandas as pd, numpy as np
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200)
X = pd.read_pickle("round4.pkl"); LIVE = "LIVE H15→L9|T3"
H = [f"{y}H{h}" for y in (2023, 2024, 2025, 2026) for h in (1, 2)]; Y = [2022, 2023, 2024, 2025, 2026]
L = X[X.rule == LIVE].set_index("seed")
out = [f"{X.seed.nunique()} seeds x {X.rule.nunique()} rules"]
pr = []
for nm, Q in X.groupby("rule"):
    Q = Q.set_index("seed")
    d = dict(rule=nm, main=Q["full.main_L"].mean(), main_sd=Q["full.main_L"].std(), core=Q["full.core"].mean(),
             avg=Q["full.avg"].mean(), win=Q["full.win"].mean(), sys_cap=Q["full.sys_cap_L"].mean())
    for m, lab in [("full.main_L", "main"), ("full.core", "core"), ("full.sys_cap_L", "syscap")]:
        dd = Q[m] - L[m]; d[f"d_{lab}"] = dd.mean(); d[f"P_{lab}"] = (dd > 0).mean()
    d["yrs_main>live(of 4, avg over seeds)"] = np.mean([sum((Q.loc[s, f"test{y}.main_L"] > L.loc[s, f"test{y}.main_L"]) for y in Y[1:]) for s in Q.index])
    d["halves_main>live(of 8)"] = np.mean([sum((Q.loc[s, f"htest{h}.main_L"] > L.loc[s, f"htest{h}.main_L"]) for h in H) for s in Q.index])
    d["halves_core>live(of 8)"] = np.mean([sum((Q.loc[s, f"htest{h}.core"] > L.loc[s, f"htest{h}.core"]) for h in H) for s in Q.index])
    pr.append(d)
P = pd.DataFrame(pr).sort_values("d_main", ascending=False)
out += ["\nPAIRED vs LIVE over seeds (P_ = share of seeds beating live):", P.round(2).to_string(index=False)]
# per-year paired main / core for top rules
top = P.rule.head(8).tolist()
for m in ["main_L", "core"]:
    rows = []
    for nm in top:
        Q = X[X.rule == nm].set_index("seed")
        rows.append(dict(rule=nm, **{f"{y}": (Q[f"test{y}.{m}"] - L[f"test{y}.{m}"]).mean() for y in Y},
                         **{f"P{y}": ((Q[f"test{y}.{m}"] - L[f"test{y}.{m}"]) > 0).mean() for y in Y}))
    out += [f"\nPaired diff vs live by entry year: {m} (mean over seeds; P = share of seeds better)", pd.DataFrame(rows).round(2).to_string(index=False)]
# walk-forward within each seed
for obj in ["main_L", "core", "avg"]:
    g_main, g_core, picks = [], [], []
    for s, S in X.groupby("seed"):
        S = S.set_index("rule"); gm = gc = 0
        for h in H:
            p = S[f"htrain{h}.{obj}"].idxmax(); picks.append(p)
            gm += S.at[p, f"htest{h}.main_L"] - S.at[LIVE, f"htest{h}.main_L"]
            gc += S.at[p, f"htest{h}.core"] - S.at[LIVE, f"htest{h}.core"]
        g_main.append(gm); g_core.append(gc / len(H))
    g_main, g_core = np.array(g_main), np.array(g_core)
    out += [f"\nBLIND WALK-FORWARD (half-year folds 2023H1-2026H2) picking on train {obj}, over {len(g_main)} seeds:",
            f"  main-book P&L gain vs live: mean {g_main.mean():+.2f}L, sd {g_main.std():.2f}, P(>0) {(g_main > 0).mean():.2f}",
            f"  core gain per half (pts): mean {g_core.mean():+.2f}, P(>0) {(g_core > 0).mean():.2f}",
            "  most-picked: " + ", ".join(f"{k} {v}" for k, v in pd.Series(picks).value_counts().head(6).items())]
txt = "\n".join(out); print(txt); open("results_round4.txt", "w").write(txt + "\n")
