from common import *
R = pickle.load(open("/tmp/rev_deals.pkl", "rb"))["final"]
FEATS = ["ret1", "ret5", "ret20", "ret60", "px_ma10", "px_ma20", "px_ma50", "px_ma200", "dd60", "pct52h", "up_low252", "z5", "atr",
         "vol_ratio", "clv", "down_streak", "gap", "conf5", "mkt_dd20", "mkt_vol20", "mkt_10d", "lc20", "rev_breadth"]
out = []; summ = []
for f in FEATS:
    x = R[[f, "ret", "year"]].dropna()
    try: x["q"] = pd.qcut(x[f], 5, labels=False, duplicates="drop")
    except Exception: continue
    t = x.groupby("q").agg(lo=(f, "min"), hi=(f, "max"), n=("ret", "size"), avg=("ret", "mean"), core=("ret", lambda r: core(r)), win=("ret", lambda r: (r > 0).mean() * 100))
    yq = x.groupby(["year", "q"]).ret.mean().unstack()
    # direction: top vs bottom quintile by year
    d = (yq[yq.columns.max()] - yq[yq.columns.min()])
    summ.append(dict(feat=f, spread_avg=t.avg.iloc[-1] - t.avg.iloc[0], spread_core=t.core.iloc[-1] - t.core.iloc[0],
                     yrs_top_better=int((d > 0).sum()), yrs=len(d), rank_corr=x[f].corr(x.ret, method="spearman")))
    out.append(f"\n{f}:\n" + t.round(2).to_string() + "\n  avg by year x quintile:\n" + yq.round(1).to_string())
S_ = pd.DataFrame(summ).sort_values("rank_corr")
txt = "Feature quintiles for REV deals (new exit, standalone). spread = top quintile - bottom quintile\n" + S_.round(3).to_string(index=False) + "\n" + "\n".join(out)
print(txt[:6000]); open("results_J_rev_quantiles.txt", "w").write(txt + "\n")
