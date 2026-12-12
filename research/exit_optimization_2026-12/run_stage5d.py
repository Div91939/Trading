"""Stage 5D: ratchet with the locked profit as a RESTING broker stop order
(fills intraday at the lock level, or the open if it gaps below), instead of
being checked on the close. Everything else as stage 5A.
Run: python run_stage5d.py -> results_stage5d.txt"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace
pd.set_option("display.width", 260)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45)

def evaluate(P):
    T = book(STOCKS, P, START, CAP, SIZE); m = metrics(T)
    srt = T.sort_values("ret", ascending=False); k = max(1, int(round(len(T) * 0.05)))
    mon = T.groupby(T.exit_date.dt.to_period("M")).pnl.sum()
    r = dict(n=m["n"], avg=m["avg"], core=srt.ret.iloc[k:].mean(), med=m["med"], win=m["win"],
             top5_share=srt.pnl.iloc[:k].sum() / T.pnl.sum() * 100, big20=(T.ret > 20).mean() * 100,
             win_avg=T[T.ret > 0].ret.mean(), loss_avg=T[T.ret <= 0].ret.mean(), pnl_L=m["pnl_L"], roc=m["roc"],
             hold=m["hold"], pos_months=(mon > 0).mean() * 100)
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"core{y}"], r[f"med{y}"], r[f"pnl{y}"] = t.ret.iloc[ky:].mean(), t.ret.median(), t.pnl.sum() / 1e5
    return r

rows = [dict(rule="CURRENT dry-run exit", **evaluate(Exit())),
        dict(rule="fixed target +12% (limit), d5 cut, 45d", **evaluate(replace(BASE, arm=None, trail=None, target=("pct", 12), cuts=((5, -5),))))]
for (T_, L_), tr, ho, cu, li in itertools.product(((12, 8), (12, 10), (12, 11), (15, 11), (15, 12), (15, 13)),
                                                 (2.5, 3.0), (60, 90), ("none", "d5<-5"), (False, True)):
    P = replace(BASE, arm=("pct", T_), breakeven=(T_, L_), trail=("atr", tr), hold_armed=ho, lock_intraday=li,
                cuts=((5, -5),) if cu == "d5<-5" else ())
    rows.append(dict(rule=f"+{T_}% -> lock +{L_}% {'BROKER-STOP' if li else 'on-close'} | {tr}xATR | {ho}d | cut {cu}",
                     T=T_, L=L_, trail=tr, hold_=ho, cut=cu, broker=li, **evaluate(P)))
G = pd.DataFrame(rows).set_index("rule"); G.to_csv(os.path.join(HERE, "stage5d_grid.csv"))
show = ["n", "avg", "core", "med", "win", "top5_share", "big20", "win_avg", "loss_avg", "pnl_L", "roc", "hold", "pos_months"]
ys = [f"core{y}" for y in YEARS] + [f"med{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]
REF, GR = G.iloc[:2], G.iloc[2:]
print("Rs 10L budget, 2022-07 -> 2026-12. core = avg excl. best 5% of trades; top5_share = % of P&L from best 5%")
print(REF[show].round(2).to_string()); print(REF[ys].round(2).to_string())
print("\n=== broker-stop lock vs on-close lock (mean over matching combos) ===")
print(GR.groupby("broker")[["avg", "core", "med", "win", "top5_share", "pnl_L"]].mean().round(2).to_string())
W = GR[GR.broker == True]
W = W.assign(min_core=W[[f"core{y}" for y in YEARS]].min(axis=1), pos_core_years=(W[[f"core{y}" for y in YEARS]] > 0).sum(axis=1))
print("\n=== broker-stop ratchets: ranked by worst-year typical trade (consistency), then avg ===")
B = W.sort_values(["pos_core_years", "min_core", "avg"], ascending=False).head(15)
print(B[show + ["min_core", "pos_core_years"]].round(2).to_string()); print(B[ys].round(2).to_string())
print("\n=== broker-stop ratchets: ranked by avg ===")
B2 = W.sort_values("avg", ascending=False).head(8)
print(B2[show + ["min_core", "pos_core_years"]].round(2).to_string())
print("\ncomponent effects (broker-stop only):")
for col in ("T", "L", "trail", "hold_", "cut"):
    print(W.groupby(col)[["avg", "core", "min_core", "med", "top5_share", "pnl_L"]].mean().round(2).to_string(), "\n")
