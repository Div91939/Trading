"""Stage 4: CONSISTENCY. The user does not want a few trades carrying the bulk of
the profit. Judged on how the TYPICAL trade does, not the average:
  avg_ex_top5  avg net % per trade with the best 5% of trades removed
  top5_share   share of total P&L made by the best 5% of trades
  med, win     median trade, win rate
  pos_months   % of months (by exit date) with positive realized P&L; worst month
Grid leans to steady profit-taking: fixed targets, partial profits, floors,
the user's 5-point trail, early loser cuts, flat cuts. All inside the Rs 10L
budget, -10% stop on the close, -20% intraday backstop.
Run: python run_stage4.py  (~3 min) -> results_stage4.txt, stage4_grid.csv"""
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
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20))
NOTR = dict(arm=None, trail=None)

STYLES = {
    "target +7%": replace(BASE, **NOTR, target=("pct", 7)),
    "target +10%": replace(BASE, **NOTR, target=("pct", 10)),
    "target +12%": replace(BASE, **NOTR, target=("pct", 12)),
    "target +15%": replace(BASE, **NOTR, target=("pct", 15)),
    "target 2xATR": replace(BASE, **NOTR, target=("atr", 2.0)),
    "target 3xATR": replace(BASE, **NOTR, target=("atr", 3.0)),
    "trail 2xATR, floor +7->+3": replace(BASE, trail=("atr", 2.0), breakeven=(7, 3)),
    "trail 2xATR, floor +10->+5": replace(BASE, trail=("atr", 2.0), breakeven=(10, 5)),
    "trail 2xATR, floor +10->+7": replace(BASE, trail=("atr", 2.0), breakeven=(10, 7)),
    "half at +7, rest trail 2xATR floor +10->+5": replace(BASE, trail=("atr", 2.0), breakeven=(10, 5), partial=(0.5, ("pct", 7))),
    "half at +10, rest trail 2xATR floor +10->+5": replace(BASE, trail=("atr", 2.0), breakeven=(10, 5), partial=(0.5, ("pct", 10))),
    "5-pt trail after +7 (on close)": replace(BASE, trail=("pts", 5.0)),
}
CUTS = {"none": (), "d5<-5": ((5, -5),), "d5<-3": ((5, -3),), "d3<-3": ((3, -3),)}
FLATS = {"none": None, "no+5 by d10": (10, 5), "no+3 by d7": (7, 3)}
HOLDS = {"30": 30, "45": 45}


def evaluate(P):
    T = book(STOCKS, P, START, CAP, SIZE)
    m = metrics(T)
    srt = T.sort_values("ret", ascending=False)
    k = max(1, int(round(len(T) * 0.05)))
    mon = T.groupby(T.exit_date.dt.to_period("M")).pnl.sum()
    r = dict(n=m["n"], avg=m["avg"], avg_ex_top5=srt.ret.iloc[k:].mean(), med=m["med"], win=m["win"],
             top5_share=srt.pnl.iloc[:k].sum() / T.pnl.sum() * 100 if T.pnl.sum() > 0 else np.nan,
             pnl_L=m["pnl_L"], pnl_ex_top5_L=srt.pnl.iloc[k:].sum() / 1e5, roc=m["roc"], hold=m["hold"],
             pos_months=(mon > 0).mean() * 100, worst_month_L=mon.min() / 1e5,
             loss_avg=T[T.ret <= 0].ret.mean(), win_avg=T[T.ret > 0].ret.mean())
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"] = t.ret.mean(), t.ret.iloc[ky:].mean(), t.pnl.sum() / 1e5
    for y in WF_YEARS:
        t = T[T.exit_date < pd.Timestamp(f"{y}-01-01")].sort_values("ret", ascending=False)
        ky = max(1, int(round(len(t) * 0.05)))
        r[f"tr_core{y}"] = t.ret.iloc[ky:].mean() if len(t) >= 50 else np.nan
        r[f"tr_med{y}"] = t.ret.median() if len(t) >= 50 else np.nan
    return r


rows = []
REFS = {"CURRENT dry-run exit": Exit(),
        "stage-3 rec (3xATR, 90d winners, cuts)": replace(BASE, cuts=((5, -5),), flat=(10, 5), trail=("atr", 3.0), hold_armed=90),
        "stage-3 rec + floor +10->+5": replace(BASE, cuts=((5, -5),), flat=(10, 5), trail=("atr", 3.0), hold_armed=90, breakeven=(10, 5))}
for name, P in REFS.items():
    rows.append(dict(rule=name, **evaluate(P)))
for st, cu, fl, ho in itertools.product(STYLES, CUTS, FLATS, HOLDS):
    P = replace(STYLES[st], cuts=CUTS[cu], flat=FLATS[fl], hold=HOLDS[ho])
    rows.append(dict(rule=f"{st} | cut {cu} | flat {fl} | hold {ho}", style=st, cut=cu, flat_=fl, hold_=ho, **evaluate(P)))
G = pd.DataFrame(rows).set_index("rule")
G.to_csv(os.path.join(HERE, "stage4_grid.csv"))
REF, GRID = G.iloc[:len(REFS)], G.iloc[len(REFS):]
show = ["n", "avg", "avg_ex_top5", "med", "win", "top5_share", "pnl_L", "pnl_ex_top5_L", "roc", "hold",
        "pos_months", "worst_month_L", "win_avg", "loss_avg"]
ys = [f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]

print("=== 0. How concentrated is profit today? (Rs 10L budget, 2022-07 -> 2026-12) ===")
print("avg_ex_top5 = avg net % per trade with the best 5% of trades removed; top5_share = % of total P&L from the best 5% of trades")
print(REF[show].round(2).to_string())

print("\n=== 1. Best by typical-trade profit (avg excluding top 5%), in-sample ===")
print(GRID.sort_values("avg_ex_top5", ascending=False)[show].head(15).round(2).to_string())
print("\n   ...their typical-trade avg (core) and P&L (Rs L) by year:")
print(GRID.sort_values("avg_ex_top5", ascending=False)[ys].head(15).round(2).to_string())

print("\n=== 2. Component effects (mean over combos sharing each setting) ===")
for col in ("style", "cut", "flat_", "hold_"):
    print(GRID.groupby(col)[["avg", "avg_ex_top5", "med", "win", "top5_share", "pnl_L", "pos_months"]].mean().round(2).to_string(), "\n")

print("=== 3. Walk-forward: each year pick the combo with the best typical-trade avg on trades CLOSED before it ===")
for crit in ("tr_core", "tr_med"):
    out = []
    for y in WF_YEARS:
        best = GRID[f"{crit}{y}"].idxmax()
        out.append(dict(year=y, picked=best, test_core=GRID.loc[best, f"core{y}"], test_avg=GRID.loc[best, f"avg{y}"],
                        test_pnl=GRID.loc[best, f"pnl{y}"], cur_core=REF.iloc[0][f"core{y}"], cur_avg=REF.iloc[0][f"avg{y}"],
                        cur_pnl=REF.iloc[0][f"pnl{y}"]))
    W = pd.DataFrame(out).set_index("year")
    print(f"\n-- picking by {crit[3:]} --"); print(W.round(2).to_string())
    print(f"   test-year means: picked core {W.test_core.mean():.2f}% avg {W.test_avg.mean():.2f}% P&L {W.test_pnl.sum():.2f}L"
          f"  |  current core {W.cur_core.mean():.2f}% avg {W.cur_avg.mean():.2f}% P&L {W.cur_pnl.sum():.2f}L")
