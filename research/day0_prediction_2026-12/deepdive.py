import os, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
SP = os.path.dirname(os.path.abspath(__file__))
T = pd.read_pickle(os.path.join(SP, "trades_scored.pkl"))
YEARS = [2023, 2024, 2025, 2026]
T["year"] = T.entry_date.dt.year
O = T[T.year.isin(YEARS)].copy()
pd.set_option("display.width", 200)

def terc(f, df=O):
    """Tercile cut points from PRE-test-year trades only, applied per year."""
    out = []
    for y in YEARS:
        tr = T[T.exit_date < pd.Timestamp(f"{y}-01-01")][f].dropna(); te = df[df.year == y]
        q1, q2 = tr.quantile([1/3, 2/3])
        b = np.where(te[f].isna(), "na", np.where(te[f] < q1, "1 low", np.where(te[f] < q2, "2 mid", "3 high")))
        out.append(pd.Series(b, index=te.index))
    return pd.concat(out)

print("=== Avg trade return % by tercile of each robust feature (cuts from prior years), per test year ===")
for f in ["fires_today", "coh_mark", "coh_pos", "m_dd60", "m_r5", "rec_win", "own_last"]:
    O["b"] = terc(f)
    t = O.groupby(["b", "year"]).ret_pct.mean().unstack().round(2)
    t["ALL"] = O.groupby("b").ret_pct.mean().round(2); t["n"] = O.groupby("b").size()
    t["win%"] = (O.groupby("b").win.mean() * 100).round(1)
    t["crash%"] = (O.groupby("b").crash.mean() * 100).round(1) if "crash" in O else np.nan
    print(f"\n-- {f} --"); print(t.to_string())

O["crash"] = (O.arch == "Fast Crash to Stop").astype(int)
print("\n=== fires_today: what is it really? ===")
print(O.groupby(terc("fires_today"))[["m_r5", "m_dd60", "coh_mark", "r5"]].mean().round(2))
print("corr(fires_today, m_dd60) =", round(O.fires_today.corr(O.m_dd60), 3),
      " corr(fires_today, m_r5) =", round(O.fires_today.corr(O.m_r5), 3))
print("\nby signal x fires_today tercile (avg ret):")
O["b"] = terc("fires_today")
print(O.groupby(["signal", "b"]).ret_pct.agg(["size", "mean"]).unstack().round(2).to_string())
print(O.groupby(["universe", "b"]).ret_pct.agg(["size", "mean"]).unstack().round(2).to_string())

# ── simple transparent score: average of train-oriented percentile ranks ──
FE = ["fires_today", "coh_mark", "m_dd60"]
def score(df_te, tr):
    s = 0
    for f in FE:
        sgn = 1 if tr[[f, "win"]].dropna().corr(method="spearman").iloc[0, 1] >= 0 else -1
        ref = np.sort(tr[f].dropna().values)
        s = s + sgn * (np.searchsorted(ref, df_te[f].fillna(np.nanmedian(ref)).values) / len(ref) - 0.5)
    return s / len(FE)
O["score"] = np.nan; O["dir"] = ""
for y in YEARS:
    tr = T[T.exit_date < pd.Timestamp(f"{y}-01-01")]
    m = O.year == y
    O.loc[m, "score"] = score(O[m], tr)
    trs = score(tr, tr); q1, q2 = np.quantile(trs, [1/3, 2/3])
    O.loc[m, "sb"] = np.where(O.loc[m, "score"] < q1, "1 low", np.where(O.loc[m, "score"] < q2, "2 mid", "3 high"))
    O.loc[m, "dir"] = " ".join(f"{f}:{'+' if tr[[f,'win']].dropna().corr(method='spearman').iloc[0,1]>=0 else '-'}" for f in FE)
print("\n=== 3-feature transparent score, tercile buckets (cuts from training) ===")
print("directions learned per fold:", O.groupby("year").dir.first().to_dict())
t = O.groupby(["sb", "year"]).ret_pct.mean().unstack().round(2)
t["ALL"] = O.groupby("sb").ret_pct.mean().round(2); t["n"] = O.groupby("sb").size()
t["win%"] = (O.groupby("sb").win.mean()*100).round(1); t["stop%"] = (O.groupby("sb").exit_reason.apply(lambda s: (s=="hard_stop_10pct").mean())*100).round(1)
print(t.to_string())

print("\n=== Economics of using it: same trades, Rs20k base, OOS per year (P&L in Rs lakh) ===")
size = {"1 low": 0.5, "2 mid": 1.0, "3 high": 1.5}
rows = []
for y in YEARS + ["ALL"]:
    d = O if y == "ALL" else O[O.year == y]
    flat = (d.ret_pct / 100 * 20000).sum()
    sized = (d.ret_pct / 100 * 20000 * d.sb.map(size)).sum()
    strict = d[d.sb != "1 low"]; strict_pnl = (strict.ret_pct / 100 * 20000).sum()
    rows.append(dict(year=y, n=len(d), flat=flat/1e5, sized_05_1_15=sized/1e5,
                     sized_capital_vs_flat=(d.sb.map(size).sum() / len(d)),
                     skip_low_n=len(strict), skip_low_pnl=strict_pnl/1e5,
                     skip_low_avg=strict.ret_pct.mean(), flat_avg=d.ret_pct.mean()))
print(pd.DataFrame(rows).set_index("year").round(2).to_string())

print("\n=== Same-day ranking: on days with >=3 fires, does the model rank within the day? ===")
multi = O[O.groupby("entry_date").ret_pct.transform("size") >= 3].copy()
multi["rk"] = multi.groupby("entry_date").p_all.rank(pct=True)
multi["half"] = np.where(multi.rk > 0.5, "top half", "bottom half")
print(multi.groupby(["half", "year"]).ret_pct.mean().unstack().round(2).to_string())
