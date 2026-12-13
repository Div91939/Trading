"""Stage 17: what separates trades that hit the -10% stop from those that don't,
using only facts known at the buy (the fire-day close), and whether an entry
filter built on them helps.
A. Every fire (no budget), live exit, Jul 2022 -> now: per-feature quintiles of
   stop-out rate, avg net %, share of big winners (>= +15%).
B. Walk-forward entry filters: for each test year, the single-feature filter
   (drop trades below/above a training-quantile cut) that gained most on
   EARLIER years only is applied blind to that year.
C. Candidate filters inside the full system (Rs 10L book + add-ons).
Run: python run_stage17.py -> results_stage17.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D
C, S = D.C, D.S

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 500)
out = [__doc__]
p = out.append

cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss

# volume, aligned the same way as the engine's price arrays
paths = {("combined", n): os.path.join(REPO, cfg["csv_path"]) for n, cfg in C.STOCKS.items()}
for n, cfg in S.load_universe().items():
    pth = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
    paths[("smallcap", n)] = pth
for s in ST:
    df = D._load_csv(paths[(s["universe"], s["name"])])
    assert len(df) == len(s["c"])
    s["v"] = pd.to_numeric(df["Volume"], errors="coerce").values.astype(float)

# market: equal-weight index of every stock, and breadth (% above own 50-day MA)
rets, above = {}, {}
for s in ST:
    c = pd.Series(s["c"], index=pd.DatetimeIndex(s["dates"]))
    c = c[~c.index.duplicated()]
    rets[(s["universe"], s["name"])] = c.pct_change().clip(-0.5, 0.5)
    above[(s["universe"], s["name"])] = (c > c.rolling(50).mean()).where(c.rolling(50).count() == 50)
R = pd.DataFrame(rets).sort_index()
mkt = (1 + R.mean(axis=1, skipna=True).fillna(0)).cumprod()
breadth = pd.DataFrame(above).sort_index().mean(axis=1) * 100
mkt_ret5, mkt_ret20 = mkt.pct_change(5) * 100, mkt.pct_change(20) * 100
mkt_vs_ma50 = (mkt / mkt.rolling(50).mean() - 1) * 100
mkt_vol20 = R.mean(axis=1).rolling(20).std() * 100


def feats(s, i):
    o, h, l, c, v = s["o"], s["h"], s["l"], s["c"], s["v"]
    d = pd.Timestamp(s["dates"][i])
    def r(k): return (c[i] / c[i - k] - 1) * 100
    def ma(k): return (c[i] / c[i - k + 1:i + 1].mean() - 1) * 100
    lr = np.diff(np.log(c[i - 20:i + 1]))
    dl = np.diff(c[i - 14:i + 1]); up, dn = dl[dl > 0].sum(), -dl[dl < 0].sum()
    rng = h[i] - l[i]
    v20 = np.nanmean(v[i - 20:i])
    return dict(
        atr=s["atr_pct"][i], vol20=lr.std() * 100, range_pct=rng / c[i - 1] * 100,
        ret1=r(1), ret2=r(2), ret5=r(5), ret20=r(20), ret60=r(60), ret120=r(120),
        vs_ma10=ma(10), vs_ma20=ma(20), vs_ma50=ma(50), vs_ma200=ma(200),
        pct_52w_high=c[i] / h[i - 251:i + 1].max() * 100, above_52w_low=(c[i] / l[i - 251:i + 1].min() - 1) * 100,
        dd_20d_high=(c[i] / h[i - 19:i + 1].max() - 1) * 100,
        rsi14=100 * up / (up + dn) if up + dn > 0 else 50,
        up_days10=int((np.diff(c[i - 10:i + 1]) > 0).sum()),
        gap=(o[i] / c[i - 1] - 1) * 100, close_loc=(c[i] - l[i]) / rng if rng > 0 else 0.5,
        upper_wick=(h[i] - max(o[i], c[i])) / rng if rng > 0 else 0,
        vol_x=v[i] / v20 if v20 > 0 else np.nan,
        vol_x5=np.nanmean(v[i - 4:i + 1]) / v20 if v20 > 0 else np.nan,
        liq_cr=np.log10(np.nanmean(v[i - 19:i + 1] * c[i - 19:i + 1]) / 1e7 + 1e-9),
        log_price=np.log10(c[i]),
        mkt_ret5=mkt_ret5.get(d, np.nan), mkt_ret20=mkt_ret20.get(d, np.nan),
        mkt_vs_ma50=mkt_vs_ma50.get(d, np.nan), mkt_vol20=mkt_vol20.get(d, np.nan),
        breadth50=breadth.get(d, np.nan))


STOPS = ("hard_stop_10pct", "backstop_20pct")
by = {(s["universe"], s["name"]): s for s in ST}
closed, openp, _, _ = D.run_book(ST, start_date="2022-07-01", max_open=None)
fires_per_day = pd.Series([pd.Timestamp(t["fire_date"]) for t in closed + openp]).value_counts()
rows = []
for t in closed:
    s = by[(t["universe"], t["stock"])]
    i = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(t["fire_date"]))))
    f = feats(s, i)
    f.update(fires_today=fires_per_day.get(pd.Timestamp(t["fire_date"]), 0),
             signal=t["signal"], universe=t["universe"], year=pd.Timestamp(t["fire_date"]).year,
             stock=t["stock"], fire_date=pd.Timestamp(t["fire_date"]),
             stopped=t["exit_reason"] in STOPS, ret=t["ret_pct"], big=t["ret_pct"] >= 15)
    rows.append(f)
T = pd.DataFrame(rows)
FEATS = [k for k in T.columns if k not in ("signal", "universe", "year", "stock", "fire_date", "stopped", "ret", "big")]
T.to_pickle(os.path.join(HERE, "stage17_trades.pkl"))

p(f"PART A: {len(T)} closed trades (every fire, live exit), stopped {T.stopped.mean()*100:.1f}%, avg {T.ret.mean():.2f}%")
p("Stopped trades vs the rest (medians), and quintiles (Q1 = lowest values):")
summ = []
for k in FEATS:
    x = T[k]
    q = pd.qcut(x.rank(method="first"), 5, labels=False)
    g = T.groupby(q)
    st, av, bg = g.stopped.mean() * 100, g.ret.mean(), g.big.mean() * 100
    summ.append(dict(feature=k, med_stopped=x[T.stopped].median(), med_other=x[~T.stopped].median(),
                     **{f"stop_Q{j+1}": st[j] for j in range(5)}, stop_spread=st.max() - st.min(),
                     **{f"avg_Q{j+1}": av[j] for j in range(5)}, big_Q1=bg[0], big_Q5=bg[4]))
A = pd.DataFrame(summ).set_index("feature").sort_values("stop_spread", ascending=False)
p(A.round(2).to_string())
p("\nBy group:")
for k in ("signal", "universe", "year"):
    p(T.groupby(k).agg(n=("ret", "size"), stopped=("stopped", "mean"), avg=("ret", "mean"))
      .assign(stopped=lambda d: d.stopped * 100).round(2).to_string())

# PART B: walk-forward single-feature filters
QS = (0.1, 0.2, 0.3)
def candidates(train):
    for k in FEATS:
        for q in QS:
            lo, hi = train[k].quantile(q), train[k].quantile(1 - q)
            yield (k, "drop below", lo, q), (lambda d, k=k, lo=lo: d[k] < lo)
            yield (k, "drop above", hi, q), (lambda d, k=k, hi=hi: d[k] > hi)
p("\nPART B: walk-forward. Each test year: filter with the best training gain (sum of net % of the dropped "
  "trades, negated) on earlier years only, applied blind.")
wf = []
for y in (2023, 2024, 2025, 2026):
    train, test = T[T.year < y], T[T.year == y]
    best, bestg = None, 0.0
    for spec, fn in candidates(train):
        g = -train[fn(train).fillna(False)].ret.sum()
        if g > bestg:
            best, bestg = (spec, fn), g
    if best is None:
        p(f"  {y}: no filter helps on training"); continue
    (k, side, cut, q), fn = best
    m = fn(test).fillna(False)
    wf.append(dict(year=y, filter=f"{k} {side} {cut:.2f} (q{q})", dropped=int(m.sum()), dropped_pct=m.mean() * 100,
                   dropped_avg=test[m].ret.mean(), kept_avg=test[~m].ret.mean(), all_avg=test.ret.mean(),
                   stop_all=test.stopped.mean() * 100, stop_kept=test[~m].stopped.mean() * 100,
                   gain_pct_pts=-test[m].ret.sum()))
p(pd.DataFrame(wf).round(2).to_string(index=False))
p("gain_pct_pts = sum of net % of the trades dropped, negated (> 0 means the filter helped that year)")

# Stability: top filters by full-sample gain, and their gain each year
p("\nTop 15 single-feature filters on the FULL sample (in-sample!) and their gain by year (sum of %-pts):")
stab = []
for (k, side, cut, q), fn in candidates(T):
    m = fn(T).fillna(False)
    if m.sum() == 0:
        continue
    r = dict(filter=f"{k} {side} {cut:.2f} (q{q})", dropped_pct=m.mean() * 100, dropped_avg=T[m].ret.mean(),
             dropped_stop=T[m].stopped.mean() * 100, gain=-T[m].ret.sum())
    for y in range(2022, 2027):
        my = m & (T.year == y)
        r[f"g{y}"] = -T[my].ret.sum()
    r["years_pos"] = sum(r[f"g{y}"] > 0 for y in range(2022, 2027))
    stab.append(r)
SB = pd.DataFrame(stab).sort_values("gain", ascending=False)
p(SB.head(15).round(1).to_string(index=False))
p("\nFilters that drop the most stop-outs (by stopped % of the dropped trades), any size >= 10%:")
p(SB[SB.dropped_pct >= 9.5].sort_values("dropped_stop", ascending=False).head(10).round(1).to_string(index=False))

# PART C: inside the full system
def system(mask_fn=None, start="2022-07-01"):
    saved = [list(s["fired"]) for s in ST]
    if mask_fn is not None:
        for s in ST:
            for i, sig in enumerate(s["fired"]):
                if sig is not None and i >= 252 and pd.Timestamp(s["dates"][i]) >= pd.Timestamp("2022-06-01"):
                    f = feats(s, i)
                    if mask_fn(f):
                        s["fired"][i] = None
    cl, op, _, _ = D.run_book(ST, start_date=start)
    ac, ao, _ = D.run_addons(ST, cl, op)
    for s, f in zip(ST, saved):
        s["fired"] = f
    m = np.array([t["ret_pct"] for t in cl])
    main_L = (sum(t["pnl_rs"] for t in cl) + sum(t["unrealized_pnl_rs"] for t in op)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    r = dict(n=len(m), stopped=np.mean([t["exit_reason"] in STOPS for t in cl]) * 100, avg=m.mean(),
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    for y in range(2022, 2027):
        r[f"sys{y}"] = (sum(t["pnl_rs"] for t in cl if pd.Timestamp(t["entry_date"]).year == y)
                        + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y)) / 1e5
    return r

p("\nPART C: filters inside the full system (Jul 2022 -> now; P&L Rs lakh incl. open). Filters from the full-sample "
  "list above are IN-SAMPLE picks.")
sysrows = [dict(filter="LIVE (no filter)", **system())]
top = SB[(SB.years_pos >= 4)].head(6)
for _, row in top.iterrows():
    k, side, cut = row["filter"].split(" ")[0], " ".join(row["filter"].split(" ")[1:3]), float(row["filter"].split(" ")[3])
    fn = (lambda f, k=k, cut=cut: f[k] < cut) if side == "drop below" else (lambda f, k=k, cut=cut: f[k] > cut)
    sysrows.append(dict(filter=row["filter"], **system(fn)))
p(pd.DataFrame(sysrows).set_index("filter").round(2).to_string())
txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "results_stage17.txt"), "w").write(txt + "\n")
