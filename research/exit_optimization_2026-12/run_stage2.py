"""Stage 2: what exactly drives the close-based gain, how deep do losses get,
and how do the finalists do inside the real Rs 10L budget (50 x Rs 20k)?
Run: python run_stage2.py  (~2 min)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 230)
START, SIZE = "2022-07-01", 20000.0
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
B = Exit()

S = {
    "CURRENT (intraday stop + intraday trail 1.5xATR)": B,
    "intraday -10 stop, trail on CLOSE 1.5xATR": replace(B, trail_on_close=True),
    "intraday -10 stop, trail on CLOSE 2xATR": replace(B, trail_on_close=True, trail=("atr", 2.0)),
    "stop on CLOSE -10, intraday trail 1.5xATR": replace(B, stop_on_close=True),
    "stop on CLOSE -10, intraday trail 2xATR": replace(B, stop_on_close=True, trail=("atr", 2.0)),
    "both on CLOSE, trail 1.5xATR": replace(B, on_close=True),
    "both on CLOSE, trail 2xATR": replace(B, on_close=True, trail=("atr", 2.0)),
    "both on CLOSE, trail 2.5xATR": replace(B, on_close=True, trail=("atr", 2.5)),
    "both on CLOSE, trail 3xATR": replace(B, on_close=True, trail=("atr", 3.0)),
    "both on CLOSE, arm +10, trail 2xATR": replace(B, on_close=True, arm=("pct", 10), trail=("atr", 2.0)),
    "both on CLOSE 2xATR + intraday backstop -15%": replace(B, on_close=True, trail=("atr", 2.0), cat_stop=("pct", 15)),
    "both on CLOSE 2xATR + intraday backstop -20%": replace(B, on_close=True, trail=("atr", 2.0), cat_stop=("pct", 20)),
    "both on CLOSE 2xATR + intraday backstop -25%": replace(B, on_close=True, trail=("atr", 2.0), cat_stop=("pct", 25)),
    "both on CLOSE 1.5xATR + intraday backstop -20%": replace(B, on_close=True, cat_stop=("pct", 20)),
}


def tail(T):
    losers = T[T.reason.isin(["stop", "catastrophe"])]
    return dict(stop_n=len(losers), stop_avg=losers.ret.mean(), p5=T.ret.quantile(0.05),
                worst=T.ret.min(), below_15=(T.ret < -15).mean() * 100, below_20=(T.ret < -20).mean() * 100)


print("=== A. Decomposition, every fire taken (no budget) ===")
rows = []
for name, P in S.items():
    T = book(STOCKS, P, START, None, SIZE)
    m = metrics(T)
    r = dict(scenario=name, **{k: m[k] for k in ("n", "avg", "med", "win", "hold", "pnl_L", "roc")}, **tail(T))
    r.update({f"y{y}": T[T.year == y].ret.mean() for y in YEARS})
    rows.append(r)
A = pd.DataFrame(rows).set_index("scenario").round(2)
print(A[["n", "avg", "med", "win", "hold", "pnl_L", "roc"] + [f"y{y}" for y in YEARS]].to_string())
print("\nLoss depth (stop = exits by hard stop or backstop; % of ALL trades below -15% / -20%):")
print(A[["stop_n", "stop_avg", "p5", "worst", "below_15", "below_20"]].to_string())


def drawdown(T):
    eq = T.groupby("exit_date").pnl.sum().sort_index().cumsum()
    return (eq - eq.cummax()).min() / 1e5


for cap, label in ((50, "Rs 10L budget (50 slots)"), (25, "Rs 5L budget (25 slots)")):
    print(f"\n=== B. Inside the {label}, MOM-first, 2022-07 -> 2026-12 ===")
    rows = []
    for name, P in S.items():
        T = book(STOCKS, P, START, cap, SIZE)
        yrs = (T.exit_date.max() - T.entry_date.min()).days / 365.25
        r = dict(scenario=name, n=len(T), avg=T.ret.mean(), win=(T.ret > 0).mean() * 100, hold=T.days.mean(),
                 pnl_L=T.pnl.sum() / 1e5, ann_ret_on_budget=T.pnl.sum() / yrs / (cap * SIZE) * 100,
                 max_dd_L=drawdown(T), worst=T.ret.min())
        r.update({f"pnl{y}": T[T.year == y].pnl.sum() / 1e5 for y in YEARS})
        rows.append(r)
    Bk = pd.DataFrame(rows).set_index("scenario").round(2)
    print(Bk.to_string())
    Bk.to_csv(os.path.join(HERE, f"budget_{cap}.csv"))
