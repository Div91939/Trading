"""Stage 6A: which fires end at the stop loss? Every fire since 2022-07 (no
budget) traded with the ratchet exit; for each, facts known at the fire-day
close. Shows stop-out rate and avg net % by quintile of each fact, and whether
the pattern holds in every year. Then walk-forward: each test year, the single
skip-rule (skip fires with fact above/below a threshold, skipping 10-40% of
fires) that most improves avg net % on EARLIER years is applied blind.
Run: python run_stage6a.py -> results_stage6a.txt (+ stage6_events.pkl)"""
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, trade, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE = "2022-07-01", 20000.0
D.TRADE_SIZE = SIZE
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)
STOCKS = load_stocks()

paths = {}
for p in glob.glob(os.path.join(REPO, "Data", "*.csv")) + glob.glob(os.path.join(REPO, "Smallcap", "**", "*.csv"), recursive=True):
    paths.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), p)
for s in STOCKS:
    df = D._load_csv(paths[s["name"].lower()])
    m = pd.Series(df["Volume"].values.astype(float), index=df["Date"].values)
    s["v"] = m[~m.index.duplicated()].reindex(s["dates"]).values
    cs = pd.Series(s["c"])
    s["ma50"] = cs.rolling(50).mean().values
    s["ma200"] = cs.rolling(200).mean().values
    s["hi252"] = pd.Series(s["h"]).rolling(252, min_periods=120).max().values
    s["lockdn"] = np.array([D._locked_down(s["o"], s["h"], s["l"], s["c"], j) if j > 0 else False
                            for j in range(len(s["c"]))])
idx = {}
for u in ("combined", "smallcap"):
    R = pd.concat([pd.Series(s["c"], index=s["dates"]).pct_change() for s in STOCKS if s["universe"] == u], axis=1)
    ix = (1 + R.mean(axis=1).fillna(0)).cumprod()
    idx[u] = pd.DataFrame({"ix": ix, "ma50": ix.rolling(50).mean(), "r20": ix.pct_change(20) * 100})

rows = []
for s in STOCKS:
    i0 = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(START))))
    c, h, l, v = s["c"], s["h"], s["l"], s["v"]
    for i in range(max(252, i0), len(c)):
        sig = s["fired"][i]
        if sig is None or D._locked_up(s["o"], h, l, c, i):
            continue
        r = trade(s, i, RATCHET, SIZE)
        if r is None:
            continue
        d = pd.Timestamp(s["dates"][i]); M = idx[s["universe"]].loc[d]
        vm = np.nanmean(v[i - 20:i])
        rows.append(dict(stock=s["name"], universe=s["universe"], signal=sig, date=d, year=d.year,
                         exit_date=pd.Timestamp(s["dates"][r["exit_bar"]]), ret=r["ret"], reason=r["reason"],
                         stopped=(r["reason"] in ("stop", "catastrophe")) and r["ret"] < 0,
                         atr=s["atr_pct"][i], ret5=(c[i] / c[i - 5] - 1) * 100, ret20=(c[i] / c[i - 20] - 1) * 100,
                         ret60=(c[i] / c[i - 60] - 1) * 100, vs_ma20=(c[i] / s["ma20"][i] - 1) * 100,
                         vs_ma50=(c[i] / s["ma50"][i] - 1) * 100, vs_ma200=(c[i] / s["ma200"][i] - 1) * 100,
                         of_52wh=c[i] / s["hi252"][i] * 100, lc20=int(s["lockdn"][i - 19:i + 1].sum()),
                         day_ret=(c[i] / c[i - 1] - 1) * 100,
                         close_loc=(c[i] - l[i]) / (h[i] - l[i]) if h[i] > l[i] else 0.5,
                         vol_x=v[i] / vm if vm and np.isfinite(vm) and vm > 0 else np.nan,
                         mkt20=M.r20, mkt_vs50=(M.ix / M.ma50 - 1) * 100))
E = pd.DataFrame(rows)
E.to_pickle(os.path.join(HERE, "stage6_events.pkl"))
FEATS = ["atr", "ret5", "ret20", "ret60", "vs_ma20", "vs_ma50", "vs_ma200", "of_52wh", "lc20", "day_ret",
         "close_loc", "vol_x", "mkt20", "mkt_vs50"]

print(f"{len(E)} fires, ratchet exit, no budget. Stop-outs {E.stopped.mean() * 100:.1f}% "
      f"(avg {E[E.stopped].ret.mean():.2f}%), avg net {E.ret.mean():.2f}%")
print("\nby signal x universe: stop-out % / avg net % / n")
print(E.groupby(["universe", "signal"]).agg(stop_pct=("stopped", lambda x: x.mean() * 100), avg=("ret", "mean"),
                                            n=("ret", "size")).round(2).to_string())
print("\nby year:", E.groupby("year").agg(stop_pct=("stopped", lambda x: x.mean() * 100), avg=("ret", "mean")).round(2).to_dict("index"))

for metric, fn in (("STOP-OUT %", lambda g: g.stopped.mean() * 100), ("AVG NET %", lambda g: g.ret.mean())):
    print(f"\n=== {metric} by quintile (Q1 low .. Q5 high), all years ===")
    out = {}
    for f in FEATS:
        x = E.dropna(subset=[f]); q = pd.qcut(x[f].rank(method="first"), 5, labels=False)
        out[f] = [round(fn(g), 2) for _, g in x.groupby(q)]
    print(pd.DataFrame(out, index=["Q1", "Q2", "Q3", "Q4", "Q5"]).T.to_string())
print("\nlc20 (lower-circuit days in last 20) groups:",
      E.groupby(E.lc20.clip(upper=3)).agg(stop=("stopped", lambda x: round(x.mean() * 100, 1)), avg=("ret", "mean"), n=("ret", "size")).round(2).to_dict("index"))

print("\n=== Year stability: stop-out % top tercile minus bottom tercile, per year ===")
st = {}
for f in FEATS:
    rr = []
    for y, g in E.groupby("year"):
        g = g.dropna(subset=[f]); t = pd.qcut(g[f].rank(method="first"), 3, labels=False)
        rr.append(round((g[t == 2].stopped.mean() - g[t == 0].stopped.mean()) * 100, 1))
    st[f] = rr
print(pd.DataFrame(st, index=sorted(E.year.unique())).T.to_string())

print("\n=== Walk-forward skip rules (chosen on trades closed before the test year; skip 10-40% of fires) ===")
tot = dict(kept=[], all=[])
for y in (2023, 2024, 2025, 2026):
    tr = E[E.exit_date < pd.Timestamp(f"{y}-01-01")]; te = E[E.year == y]
    best = ("take all", tr.ret.mean(), None)
    for f in FEATS:
        for qq in (0.1, 0.2, 0.3, 0.4, 0.6, 0.7, 0.8, 0.9):
            t = tr[f].quantile(qq)
            for side in ("above", "below"):
                skip = (tr[f] > t) if side == "above" else (tr[f] < t)
                if not 0.10 <= skip.mean() <= 0.40:
                    continue
                kept = tr[~skip.fillna(False)]
                if kept.ret.mean() > best[1]:
                    best = (f"skip if {f} {side} {t:.2f}", kept.ret.mean(), (f, side, t))
    if best[2]:
        f, side, t = best[2]
        sk = ((te[f] > t) if side == "above" else (te[f] < t)).fillna(False)
    else:
        sk = pd.Series(False, index=te.index)
    k = te[~sk]
    print(f"  {y}: {best[0]:<34} -> kept {len(k)}/{len(te)}: avg {k.ret.mean():.2f}% (all {te.ret.mean():.2f}%), "
          f"stop-outs {k.stopped.mean() * 100:.1f}% (all {te.stopped.mean() * 100:.1f}%), skipped avg {te[sk].ret.mean():.2f}%")
