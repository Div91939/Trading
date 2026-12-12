"""Stage 5A: RATCHET exit: keep the +T% 'target' profit for the typical trade
AND let runners run, in one trailing stop:
  - no sale at +T%; the first time the high reaches +T% the stop jumps to +L%
    (L = T - G) and the trade arms a wide close-based ATR trail.
  - a trade that stalls after +T% exits near +L% (like a target);
    a trade that keeps rising is carried by the trail for up to `armed hold` days.
  - -10% stop on the close, -20% intraday backstop, unarmed trades max 45 days.
Judged on consistency (core avg = avg excluding the best 5% of trades; top-5%
share of P&L) AND average, inside the Rs 10L budget; walk-forward picks.
Run: python run_stage5.py  (~5 min) -> results_stage5.txt, stage5_grid.csv"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 80)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
WF_YEARS = [2023, 2024, 2025, 2026]
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45)


def evaluate(P):
    T = book(STOCKS, P, START, CAP, SIZE)
    m = metrics(T)
    srt = T.sort_values("ret", ascending=False)
    k = max(1, int(round(len(T) * 0.05)))
    mon = T.groupby(T.exit_date.dt.to_period("M")).pnl.sum()
    r = dict(n=m["n"], avg=m["avg"], core=srt.ret.iloc[k:].mean(), med=m["med"], win=m["win"],
             top5_share=srt.pnl.iloc[:k].sum() / T.pnl.sum() * 100 if T.pnl.sum() > 0 else np.nan,
             big20=(T.ret > 20).mean() * 100, win_avg=T[T.ret > 0].ret.mean(), loss_avg=T[T.ret <= 0].ret.mean(),
             pnl_L=m["pnl_L"], roc=m["roc"], hold=m["hold"], pos_months=(mon > 0).mean() * 100)
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"] = t.ret.mean(), t.ret.iloc[ky:].mean(), t.pnl.sum() / 1e5
    for y in WF_YEARS:
        t = T[T.exit_date < pd.Timestamp(f"{y}-01-01")].sort_values("ret", ascending=False)
        ky = max(1, int(round(len(t) * 0.05)))
        r[f"tr_core{y}"], r[f"tr_avg{y}"] = t.ret.iloc[ky:].mean(), t.ret.mean()
    return r


REFS = {
    "CURRENT dry-run exit": Exit(),
    "fixed target +12%, d5 cut, 45d": replace(BASE, arm=None, trail=None, target=("pct", 12), cuts=((5, -5),)),
    "stage-3 rec (3xATR, 90d winners, cuts)": replace(BASE, hold=30, cuts=((5, -5),), flat=(10, 5), trail=("atr", 3.0), hold_armed=90),
}
rows = [dict(rule=n, **evaluate(P)) for n, P in REFS.items()]
for T_, G_, tr, ho, cu in itertools.product((10, 12, 15), (2, 4, 6), (2.0, 2.5, 3.0), (45, 60, 90), ("none", "d5<-5")):
    P = replace(BASE, arm=("pct", T_), breakeven=(T_, T_ - G_), trail=("atr", tr), hold_armed=ho,
                cuts=((5, -5),) if cu == "d5<-5" else ())
    rows.append(dict(rule=f"at +{T_}% lock +{T_ - G_}% | trail {tr}xATR | winners {ho}d | cut {cu}",
                     T=T_, lock=T_ - G_, trail=tr, armed_hold=ho, cut=cu, **evaluate(P)))
G = pd.DataFrame(rows).set_index("rule")
G.to_csv(os.path.join(HERE, "stage5_grid.csv"))
REF, GRID = G.iloc[:len(REFS)], G.iloc[len(REFS):]
show = ["n", "avg", "core", "med", "win", "top5_share", "big20", "win_avg", "loss_avg", "pnl_L", "roc", "hold", "pos_months"]
ys = [f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]

print("=== 0. References (Rs 10L budget, 2022-07 -> 2026-12) ===")
print("core = avg net % per trade excluding the best 5% of trades; top5_share = % of P&L from best 5%; big20 = % of trades > +20%")
print(REF[show].round(2).to_string()); print(REF[ys].round(2).to_string())
print("\n=== 1. Ratchets ranked by core (typical trade) ===")
print(GRID.sort_values("core", ascending=False)[show].head(12).round(2).to_string())
print("\n=== 2. Ratchets ranked by avg ===")
print(GRID.sort_values("avg", ascending=False)[show].head(12).round(2).to_string())
print("\n=== 3. Balanced: rank by core-rank + avg-rank ===")
GRID = GRID.assign(bal=GRID.core.rank(ascending=False) + GRID.avg.rank(ascending=False))
B = GRID.sort_values("bal").head(12)
print(B[show].round(2).to_string()); print(B[ys].round(2).to_string())
print("\n=== 4. Component effects ===")
for col in ("T", "lock", "trail", "armed_hold", "cut"):
    print(GRID.groupby(col)[["avg", "core", "med", "win", "top5_share", "pnl_L"]].mean().round(2).to_string(), "\n")
print("=== 5. Walk-forward: each year pick best on trades closed before it ===")
for crit in ("tr_core", "tr_avg", "balanced"):
    out = []
    for y in WF_YEARS:
        if crit == "balanced":
            sc = GRID[f"tr_core{y}"].rank(ascending=False) + GRID[f"tr_avg{y}"].rank(ascending=False); best = sc.idxmin()
        else:
            best = GRID[f"{crit}{y}"].idxmax()
        out.append(dict(year=y, picked=best, t_avg=GRID.loc[best, f"avg{y}"], t_core=GRID.loc[best, f"core{y}"],
                        t_pnl=GRID.loc[best, f"pnl{y}"], cur_avg=REF.iloc[0][f"avg{y}"], cur_core=REF.iloc[0][f"core{y}"],
                        cur_pnl=REF.iloc[0][f"pnl{y}"], tgt_avg=REF.iloc[1][f"avg{y}"], tgt_core=REF.iloc[1][f"core{y}"],
                        tgt_pnl=REF.iloc[1][f"pnl{y}"]))
    W = pd.DataFrame(out).set_index("year")
    print(f"\n-- picking by {crit} --"); print(W.round(2).to_string())
    print(f"   means: picked avg {W.t_avg.mean():.2f} core {W.t_core.mean():.2f} P&L {W.t_pnl.sum():.2f}L | "
          f"current avg {W.cur_avg.mean():.2f} core {W.cur_core.mean():.2f} P&L {W.cur_pnl.sum():.2f}L | "
          f"+12% target avg {W.tgt_avg.mean():.2f} core {W.tgt_core.mean():.2f} P&L {W.tgt_pnl.sum():.2f}L")
