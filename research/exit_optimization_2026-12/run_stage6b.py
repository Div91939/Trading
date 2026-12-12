"""Stage 6B: cut the losers, inside the Rs 10L budget. Base = the live ratchet
exit (-10% stop on close, -20% backstop, +15% -> lock +9% -> 3x ATR trail,
45d / 60d). Varied:
  early cut   : sell at that day's close if below the level (d3<-7 ... d10<-3)
  flat cut    : sell on day 10 if +5% was never reached
  unarmed max : 45 / 30 / 20 trading days for trades that never reached +15%
  cooldown    : a stock is barred N calendar days after a losing exit
  lc filter   : skip fires in stocks with >= 2 lower-circuit days in the last 20
Run: python run_stage6b.py -> results_stage6b.txt, stage6b_grid.csv"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 90)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
for s in STOCKS:
    s["lockdn"] = np.array([D._locked_down(s["o"], s["h"], s["l"], s["c"], j) if j > 0 else False
                            for j in range(len(s["c"]))])
LC_SKIP = lambda s, i, sig: s["lockdn"][max(0, i - 19):i + 1].sum() >= 2
YEARS = [2022, 2023, 2024, 2025, 2026]
WF = [2023, 2024, 2025, 2026]
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)


def evaluate(P, skip=None, cooldown=None):
    T = book(STOCKS, P, START, CAP, SIZE, skip=skip, cooldown=cooldown)
    m = metrics(T)
    T["stopped"] = T.reason.isin(["stop", "catastrophe"]) & (T.ret < 0)
    srt = T.sort_values("ret", ascending=False); k = max(1, int(round(len(T) * 0.05)))
    r = dict(n=m["n"], stop_n=int(T.stopped.sum()), stop_pct=T.stopped.mean() * 100,
             cut_n=int(T.reason.isin(["cut", "flat"]).sum()), lose_pct=(T.ret <= 0).mean() * 100,
             loss_avg=T[T.ret <= 0].ret.mean(), avg=m["avg"], core=srt.ret.iloc[k:].mean(), med=m["med"],
             pnl_L=m["pnl_L"], roc=m["roc"], hold=m["hold"])
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"], r[f"stop{y}"] = (t.ret.mean(), t.ret.iloc[ky:].mean(),
                                                                    t.pnl.sum() / 1e5, t.stopped.mean() * 100)
    for y in WF:
        t = T[T.exit_date < pd.Timestamp(f"{y}-01-01")].sort_values("ret", ascending=False)
        ky = max(1, int(round(len(t) * 0.05)))
        r[f"tr_avg{y}"], r[f"tr_core{y}"], r[f"tr_pnl{y}"] = t.ret.mean(), t.ret.iloc[ky:].mean(), t.pnl.sum()
    return r


CUTS = {"none": (), "d3<-7": ((3, -7),), "d5<-7": ((5, -7),), "d5<-5": ((5, -5),), "d7<-5": ((7, -5),),
        "d10<-5": ((10, -5),), "d10<-3": ((10, -3),)}
FLATS = {"none": None, "no+5 by d10": (10, 5)}
MAXD = {"45": 45, "30": 30, "20": 20}
COOL = {"none": None, "30d": 30, "60d": 60}
LC = {"off": None, "on": LC_SKIP}
rows = [dict(rule="LIVE ratchet (baseline)", **evaluate(RATCHET))]
for cu, fl, md, co, lc in itertools.product(CUTS, FLATS, MAXD, COOL, LC):
    P = replace(RATCHET, cuts=CUTS[cu], flat=FLATS[fl], hold=MAXD[md])
    rows.append(dict(rule=f"cut {cu} | flat {fl} | max {md}d | cooldown {co} | lc-filter {lc}",
                     cut=cu, flat_=fl, maxd=md, cool=co, lc=lc, **evaluate(P, LC[lc], COOL[co])))
G = pd.DataFrame(rows).set_index("rule"); G.to_csv(os.path.join(HERE, "stage6b_grid.csv"))
BASE, GR = G.iloc[0], G.iloc[1:]
show = ["n", "stop_n", "stop_pct", "cut_n", "lose_pct", "loss_avg", "avg", "core", "med", "pnl_L", "roc", "hold"]
ys = [f"stop{y}" for y in YEARS] + [f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]
print("Rs 10L budget, 2022-07 -> 2026-12. stop_n/stop_pct = trades ending at the -10% stop or -20% backstop;"
      " cut_n = early/flat cuts; lose_pct = all losing trades; core = avg excl. best 5%")
print(G.iloc[:1][show].round(2).to_string()); print(G.iloc[:1][ys].round(2).to_string())
print("\n=== Component effects (mean over combos) ===")
for col in ("cut", "flat_", "maxd", "cool", "lc"):
    print(GR.groupby(col)[["stop_pct", "lose_pct", "avg", "core", "pnl_L", "roc"]].mean().round(2).to_string(), "\n")
print("=== Single changes vs baseline ===")
one = [r for r in GR.index if sum(x not in r for x in ("cut none", "flat none", "max 45d", "cooldown none", "lc-filter off")) == 1]
print(GR.loc[one, show].round(2).to_string())
print("\n=== Best combos with fewer stop-outs AND avg, core, P&L all at least the baseline's ===")
ok = GR[(GR.stop_pct < BASE.stop_pct) & (GR.avg >= BASE.avg) & (GR.core >= BASE.core) & (GR.pnl_L >= BASE.pnl_L)]
print(f"{len(ok)} of {len(GR)} combos qualify")
if len(ok):
    B = ok.sort_values("stop_pct").head(12); print(B[show].round(2).to_string()); print(B[ys].round(2).to_string())
print("\n=== Walk-forward (each year pick on trades closed before it) ===")
for crit in ("tr_avg", "tr_core", "tr_pnl"):
    out = []
    for y in WF:
        b = GR[f"{crit}{y}"].idxmax()
        out.append(dict(year=y, picked=b, t_avg=GR.loc[b, f"avg{y}"], t_core=GR.loc[b, f"core{y}"],
                        t_stop=GR.loc[b, f"stop{y}"], t_pnl=GR.loc[b, f"pnl{y}"], b_avg=BASE[f"avg{y}"],
                        b_core=BASE[f"core{y}"], b_stop=BASE[f"stop{y}"], b_pnl=BASE[f"pnl{y}"]))
    W = pd.DataFrame(out).set_index("year")
    print(f"\n-- by {crit} --"); print(W.round(2).to_string())
    print(f"   picked: avg {W.t_avg.mean():.2f} core {W.t_core.mean():.2f} stop% {W.t_stop.mean():.1f} P&L {W.t_pnl.sum():.2f}L"
          f" | baseline: avg {W.b_avg.mean():.2f} core {W.b_core.mean():.2f} stop% {W.b_stop.mean():.1f} P&L {W.b_pnl.sum():.2f}L")
