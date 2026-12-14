"""REV deals under the new rule (standalone, no budget) + features known at the
fire close. -> /tmp/rev_deals.pkl"""
from common import *
import Combined as C, Smallcap as S
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
paths = {("combined", n): os.path.join(REPO, c["csv_path"]) for n, c in C.STOCKS.items()}
for n, c in S.load_universe().items():
    paths[("smallcap", n)] = c["csv_path"] if os.path.isabs(c["csv_path"]) else os.path.join(REPO, c["csv_path"])
# market-wide REV fire count per day (breadth of the selloff)
revcnt = pd.Series([d for s in FS for i, d in enumerate(s["dates"]) if "REV" in s["sig"][i]]).value_counts()
def feats(s, i, vol):
    c, h, l, o = s["c"], s["h"], s["l"], s["o"]
    S_ = pd.Series(c)
    def ret(k): return (c[i] / c[i - k] - 1) * 100
    r5 = pd.Series(c).pct_change(5).values * 100
    hist = r5[max(5, i - 252):i]; hist = hist[np.isfinite(hist)]
    ma = lambda k: c[i - k + 1:i + 1].mean()
    v20 = np.nanmean(vol[i - 20:i]) if vol is not None else np.nan
    ds = 0
    while ds < 20 and c[i - ds] < c[i - ds - 1]: ds += 1
    u = set()
    for j in range(i - 4, i + 1): u |= s["sig"][j]
    return dict(ret1=ret(1), ret5=ret(5), ret20=ret(20), ret60=ret(60), px_ma10=(c[i] / ma(10) - 1) * 100,
                px_ma20=(c[i] / ma(20) - 1) * 100, px_ma50=(c[i] / ma(50) - 1) * 100, px_ma200=(c[i] / ma(200) - 1) * 100,
                dd60=(c[i] / c[i - 59:i + 1].max() - 1) * 100, pct52h=c[i] / c[i - 251:i + 1].max() * 100,
                up_low252=(c[i] / c[i - 251:i + 1].min() - 1) * 100, z5=(r5[i] - hist.mean()) / hist.std() if len(hist) > 50 else np.nan,
                atr=s["atr_pct"][i], vol_ratio=vol[i] / v20 if vol is not None and v20 > 0 else np.nan,
                clv=(c[i] - l[i]) / (h[i] - l[i]) if h[i] > l[i] else 0.5, down_streak=ds,
                gap=(o[i] / c[i - 1] - 1) * 100, conf5=len(u), mkt_dd20=s["feat"]["mkt_dd20"][i], mkt_vol20=s["feat"]["mkt_vol20"][i],
                mkt_10d=s["feat"]["mkt_10d"][i], lc20=s["feat"]["lc20"][i], rev_breadth=revcnt.get(s["dates"][i], 0))
VOL = {}
for s in FS:
    df = pd.read_csv(paths[(s["universe"], s["name"])])
    df["Date"] = pd.to_datetime(df["Date"], format="%d-%m-%Y", errors="coerce")
    df = df.dropna(subset=["Date", "Open", "High", "Low", "Close"]).reset_index(drop=True)
    VOL[(s["universe"], s["name"])] = df["Volume"].values.astype(float) if "Volume" in df and len(df) == len(s["c"]) else None
BY = {(s["universe"], s["name"]): s for s in FS}
rev_only = lambda s, i: "REV" if "REV" in s["sig"][i] else None
out = {}
for tag, P, bs in [("final", dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1), 30.0),
                   ("final_nore", dict(Q.NEW_EXIT, hard=-25.0), 30.0)]:
    D.BACKSTOP_PCT = bs
    L, Dl = Q.run(FS, rev_only, P, slots=None)
    rows = []
    for k, r in Dl.iterrows():
        s = BY[(r.universe, r.stock)]; i = int(np.searchsorted(s["dates"], np.datetime64(r.entry_date)))
        rows.append(dict(deal=k, **feats(s, i, VOL[(r.universe, r.stock)])))
    out[tag] = Dl.join(pd.DataFrame(rows).set_index("deal"))
D.BACKSTOP_PCT = 20.0
pickle.dump(out, open("/tmp/rev_deals.pkl", "wb"))
R = out["final"]
print(len(R), "REV deals; avg", R.ret.mean().round(2), "core", round(core(R.ret), 2), "win", round((R.ret > 0).mean() * 100, 1), "| vol missing:", sum(v is None for v in VOL.values()))
print(R.groupby("year").ret.agg(["size", "mean", lambda x: core(x), lambda x: (x > 0).mean() * 100]).round(2))
