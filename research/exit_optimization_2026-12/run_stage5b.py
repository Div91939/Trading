"""Stage 5B: TRADE-BY-TRADE decision at +T%. On the first day a trade's high
reaches +T%, decide at that day's close: BANK (sell at the close) or RUN
(ratchet: lock +L%, close-based ATR trail, winners up to N days).
Both outcomes are simulated for every such trade, giving delta = run - bank.
Question: do the facts known on that day (speed, close location, volume,
ATR, distance above MA20, signal, universe, market trend) say which trades
will keep running? Tested walk-forward: each test year, the single best rule
is chosen on earlier years' trades only.
Run: python run_stage5b.py -> results_stage5b.txt"""
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, sim, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE = "2022-07-01", 20000.0
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45)
SETUPS = {   # name: (T, runner exit)
    "T12 -> lock +6, 3xATR, 60d": (12, replace(BASE, arm=("pct", 12), breakeven=(12, 6), trail=("atr", 3.0), hold_armed=60)),
    "T15 -> lock +9, 3xATR, 60d": (15, replace(BASE, arm=("pct", 15), breakeven=(15, 9), trail=("atr", 3.0), hold_armed=60)),
}

# volume, from the CSVs
paths = {}
for p in glob.glob(os.path.join(REPO, "Data", "*.csv")) + glob.glob(os.path.join(REPO, "Smallcap", "**", "*.csv"), recursive=True):
    paths.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), p)
for s in STOCKS:
    p = paths.get(s["name"].lower())
    v = np.full(len(s["c"]), np.nan)
    if p:
        df = D._load_csv(p)
        m = pd.Series(df["Volume"].values.astype(float), index=df["Date"].values)
        m = m[~m.index.duplicated()]
        v = m.reindex(s["dates"]).values
    s["v"] = v
print("stocks with volume:", sum(np.isfinite(s["v"]).sum() > 0 for s in STOCKS), "/", len(STOCKS))

# universe equal-weight index, 20-day return
idx = {}
for u in ("combined", "smallcap"):
    R = pd.concat([pd.Series(s["c"], index=s["dates"]).pct_change() for s in STOCKS if s["universe"] == u], axis=1)
    idx[u] = (1 + R.mean(axis=1).fillna(0)).cumprod()


def net(entry, px):
    bv = SIZE; sv = bv * px / entry
    return (sv - bv - D.charges_rs(bv, sv)) / SIZE * 100


for name, (T, RUN) in SETUPS.items():
    rows = []
    for s in STOCKS:
        i0 = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(START))))
        for e in range(max(252, i0), len(s["c"])):
            sig = s["fired"][e]
            if sig is None or D._locked_up(s["o"], s["h"], s["l"], s["c"], e):
                continue
            r = sim(s, e, RUN)
            if r is None:
                continue
            entry = s["c"][e]
            hit = [j for j in range(e + 1, r[0] + 1) if s["h"][j] >= entry * (1 + T / 100)]
            if not hit:
                continue
            j = hit[0]
            c, h, l, v = s["c"], s["h"], s["l"], s["v"]
            vm = np.nanmean(v[max(0, j - 20):j])
            ix = idx[s["universe"]]
            d = pd.Timestamp(s["dates"][j])
            ixv = ix.asof(d); ix20 = ix.asof(d - pd.Timedelta(days=30))
            rows.append(dict(stock=s["name"], universe=s["universe"], signal=sig, hit_date=d,
                             exit_date=pd.Timestamp(s["dates"][r[0]]), year=d.year,
                             bank=net(entry, c[j]), run=net(entry, r[1]),
                             days_to_hit=j - e, close_gain=(c[j] / entry - 1) * 100,
                             close_loc=(c[j] - l[j]) / (h[j] - l[j]) if h[j] > l[j] else 1.0,
                             day_ret=(c[j] / c[j - 1] - 1) * 100, vol_x=v[j] / vm if vm and np.isfinite(vm) and vm > 0 else np.nan,
                             atr=s["atr_pct"][e], above_ma20=(c[j] / s["ma20"][j] - 1) * 100,
                             mkt20=(ixv / ix20 - 1) * 100))
    E = pd.DataFrame(rows); E["delta"] = E.run - E.bank
    print(f"\n================ {name}: {len(E)} trades reached +{T}% (every fire, no budget) ================")
    print(f"always BANK at that close: avg {E.bank.mean():.2f}%  |  always RUN: avg {E.run.mean():.2f}%  "
          f"(run better on {(E.delta > 0).mean() * 100:.0f}% of them; median delta {E.delta.median():.2f})")
    print("by year (bank avg / run avg / n):",
          {y: (round(g.bank.mean(), 2), round(g.run.mean(), 2), len(g)) for y, g in E.groupby("year")})
    feats = ["days_to_hit", "close_gain", "close_loc", "day_ret", "vol_x", "atr", "above_ma20", "mkt20"]
    print("\nAvg delta (run - bank, % points) by quintile of each feature (Q1 low .. Q5 high), all years:")
    out = {}
    for f in feats:
        q = pd.qcut(E[f].rank(method="first"), 5, labels=False)
        out[f] = E.groupby(q).delta.mean().round(2).tolist()
    print(pd.DataFrame(out, index=["Q1", "Q2", "Q3", "Q4", "Q5"]).T.to_string())
    print("\nby signal:", E.groupby("signal").delta.agg(["mean", "size"]).round(2).to_dict("index"))
    print("by universe:", E.groupby("universe").delta.agg(["mean", "size"]).round(2).to_dict("index"))
    # yearly stability of the sign of each feature's top-vs-bottom tercile spread
    print("\nTop-tercile minus bottom-tercile delta, per year (sign stability):")
    st = {}
    for f in feats:
        rr = []
        for y, g in E.groupby("year"):
            t = pd.qcut(g[f].rank(method="first"), 3, labels=False)
            rr.append(round(g[t == 2].delta.mean() - g[t == 0].delta.mean(), 2))
        st[f] = rr
    print(pd.DataFrame(st, index=sorted(E.year.unique())).T.to_string())

    # walk-forward single-feature rule: RUN if f >= t (or <= t); candidates include always-run / always-bank
    print("\nWalk-forward (rule chosen on trades whose run outcome closed before the test year):")
    tot = dict(rule=0.0, run=0.0, bank=0.0, n=0)
    for y in (2023, 2024, 2025, 2026):
        tr = E[E.exit_date < pd.Timestamp(f"{y}-01-01")]; te = E[E.year == y]
        best = ("always run", tr.delta.sum(), lambda g: np.ones(len(g), bool))
        if 0 > best[1]:
            best = ("always bank", 0.0, lambda g: np.zeros(len(g), bool))
        for f in feats:
            for qq in np.arange(0.1, 0.91, 0.1):
                t = tr[f].quantile(qq)
                for side in (">=", "<="):
                    m = (tr[f] >= t) if side == ">=" else (tr[f] <= t)
                    sc = tr.delta[m].sum()
                    if sc > best[1]:
                        best = (f"run if {f} {side} {t:.2f}", sc,
                                (lambda g, f=f, t=t, side=side: ((g[f] >= t) if side == ">=" else (g[f] <= t)).values))
        mask = best[2](te)
        res = np.where(mask, te.run, te.bank)
        print(f"  {y}: chose '{best[0]}' -> test avg {res.mean():.2f}% | always run {te.run.mean():.2f}% | "
              f"always bank {te.bank.mean():.2f}%  (n={len(te)}, ran {mask.mean() * 100:.0f}%)")
        tot["rule"] += res.sum(); tot["run"] += te.run.sum(); tot["bank"] += te.bank.sum(); tot["n"] += len(te)
    print(f"  2023-26 pooled avg per hit trade: rule {tot['rule'] / tot['n']:.2f}% | always run {tot['run'] / tot['n']:.2f}% | "
          f"always bank {tot['bank'] / tot['n']:.2f}%")
