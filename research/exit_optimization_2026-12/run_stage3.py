"""Stage 3: ground-up exit, built from the user's goals:
  1. don't hold losers          -> early loser cuts at day 3/5/7/10 checkpoints
  2. don't tie up dead money     -> flat cut: no +X% by day N -> out
  3. let winners run             -> wide close-based trail, no day-30 cap once armed
                                    (60/90 days), optional profit floor, optional
                                    tightening after a big run
  4. profit per trade, not volume -> judged on avg net % per trade inside the Rs 10L
                                    budget, with total P&L and P&L per rupee-day as checks
All variants keep the -10% hard stop (checked on the close) and a -20% intraday
backstop. Grid = 1,008 combinations; honest estimate via walk-forward.
Run: python run_stage3.py  (~10 min) -> results_stage3.txt, stage3_grid.csv"""
import os, sys, itertools, pickle
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 90)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
WF_YEARS = [2023, 2024, 2025, 2026]

CURRENT = Exit()
PREV_REC = replace(Exit(), on_close=True, trail=("atr", 2.0), cat_stop=("pct", 20), breakeven=(10, 5))
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20))

CUTS = {"none": (), "d3<-5": ((3, -5),), "d5<-5": ((5, -5),), "d5<-3": ((5, -3),),
        "d7<0": ((7, 0),), "d10<0": ((10, 0),), "d5<-5,d10<0": ((5, -5), (10, 0))}
FLATS = {"none": None, "no+5 by d10": (10, 5), "no+5 by d15": (15, 5), "no+7 by d20": (20, 7)}
TRAILS = {"2xATR": ("atr", 2.0), "2.5xATR": ("atr", 2.5), "3xATR": ("atr", 3.0)}
HOLDS = {"30": None, "60": 60, "90": 90}
FLOORS = {"none": None, "+10->+5": (10, 5)}
TIGHT = {"none": None, "+25->1.5xATR": (25, ("atr", 1.5))}


def evaluate(P):
    T = book(STOCKS, P, START, CAP, SIZE)
    m = metrics(T)
    r = dict(n=m["n"], avg=m["avg"], med=m["med"], win=m["win"], hold=m["hold"], pnl_L=m["pnl_L"], roc=m["roc"],
             loser_days=T[T.ret <= 0].days.mean(), loss_avg=T[T.ret <= 0].ret.mean(), win_avg=T[T.ret > 0].ret.mean(),
             big_share=(T.ret > 20).mean() * 100)
    for y in YEARS:
        t = T[T.year == y]
        r[f"avg{y}"], r[f"pnl{y}"] = t.ret.mean(), t.pnl.sum() / 1e5
    for y in WF_YEARS:                      # training stats: trades CLOSED before the year starts
        t = T[T.exit_date < pd.Timestamp(f"{y}-01-01")]
        mt = metrics(t)
        r[f"tr_avg{y}"], r[f"tr_roc{y}"], r[f"tr_pnl{y}"] = mt["avg"], mt["roc"], mt["pnl_L"]
    return r, T


rows = []
for name, P in (("CURRENT dry-run exit", CURRENT), ("PREVIOUS rec: 2xATR close, floor +10->+5, 30d", PREV_REC)):
    r, _ = evaluate(P); rows.append(dict(rule=name, **r))
combos = list(itertools.product(CUTS, FLATS, TRAILS, HOLDS, FLOORS, TIGHT))
for i, (cu, fl, tr, ho, flo, ti) in enumerate(combos):
    P = replace(BASE, cuts=CUTS[cu], flat=FLATS[fl], trail=TRAILS[tr], hold_armed=HOLDS[ho],
                breakeven=FLOORS[flo], tighten=TIGHT[ti])
    r, _ = evaluate(P)
    rows.append(dict(rule=f"cut {cu} | flat {fl} | trail {tr} | armed hold {ho} | floor {flo} | tighten {ti}",
                     cut=cu, flat_=fl, trail=tr, armed_hold=ho, floor=flo, tighten=ti, **r))
    if i % 100 == 0:
        print(f"  {i}/{len(combos)}", file=sys.stderr, flush=True)
G = pd.DataFrame(rows).set_index("rule")
G.to_csv(os.path.join(HERE, "stage3_grid.csv"))
REF = G.iloc[:2]
GRID = G.iloc[2:]
show = ["n", "avg", "med", "win", "hold", "pnl_L", "roc", "loss_avg", "loser_days", "win_avg", "big_share"] + [f"avg{y}" for y in YEARS]

print("=== 0. Reference rules, Rs 10L budget, 2022-07 -> 2026-12 ===")
print(REF[show].round(2).to_string())

print("\n=== 1. Top 15 by avg net % per trade (full period - optimistic, in-sample) ===")
print(GRID.sort_values("avg", ascending=False)[show].head(15).round(2).to_string())

print("\n=== 2. Which components matter? Mean over all combos sharing each setting ===")
for col in ("cut", "flat_", "trail", "armed_hold", "floor", "tighten"):
    print(GRID.groupby(col)[["avg", "win", "hold", "pnl_L", "roc", "loser_days"]].mean().round(2).to_string(), "\n")

print("=== 3. Walk-forward: each year, pick the combo best on trades CLOSED before that year ===")
for crit in ("tr_avg", "tr_roc", "tr_pnl"):
    out = []
    for y in WF_YEARS:
        best = GRID[f"{crit}{y}"].idxmax()
        out.append(dict(year=y, picked=best, test_avg=GRID.loc[best, f"avg{y}"], test_pnl=GRID.loc[best, f"pnl{y}"],
                        cur_avg=REF.iloc[0][f"avg{y}"], cur_pnl=REF.iloc[0][f"pnl{y}"],
                        prev_avg=REF.iloc[1][f"avg{y}"], prev_pnl=REF.iloc[1][f"pnl{y}"]))
    W = pd.DataFrame(out).set_index("year")
    print(f"\n-- picking by {crit[3:]} --"); print(W.round(2).to_string())
    print(f"   total test P&L: picked {W.test_pnl.sum():.2f}L | current {W.cur_pnl.sum():.2f}L | previous rec {W.prev_pnl.sum():.2f}L;"
          f"  mean test avg: picked {W.test_avg.mean():.2f}% | current {W.cur_avg.mean():.2f}% | previous {W.prev_avg.mean():.2f}%")
