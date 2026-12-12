"""Stage 5C: the trade-by-trade rule, inside the Rs 10L budget.
On the first day the high reaches +T%, judge the day at its close:
  STRONG = closed in the top 30% of the day's range AND still at/above +T%
           -> let it run (ratchet: stop locked at +L%, close-based ATR trail,
              up to N days)
  WEAK   -> bank it: sell at that close.
Compared with: current exit, fixed +12% target, always-run ratchet,
always-bank-at-close. Same yardsticks as stages 4-5.
Run: python run_stage5c.py -> results_stage5c.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import exit_lab as X
from exit_lab import Exit, load_stocks, book, metrics, sim, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 260)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
BASE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45)
_orig_trade = X.trade


def make_trade(T, mode, loc_min=0.7):
    """mode: 'run' (always ratchet), 'bank' (always sell at close of hit day), 'decide'."""
    def trade(s, e, P, size):
        r = sim(s, e, P)
        if r is None:
            return None
        entry, c, h, l = s["c"][e], s["c"], s["h"], s["l"]
        j_exit, px, why = r
        hit = next((j for j in range(e + 1, j_exit + 1) if h[j] >= entry * (1 + T / 100)), None)
        if hit is not None and mode != "run":
            strong = ((c[hit] - l[hit]) / (h[hit] - l[hit]) if h[hit] > l[hit] else 1.0) >= loc_min \
                     and c[hit] >= entry * (1 + T / 100)
            if mode == "bank" or not strong:
                j_exit, px, why = hit, c[hit], "bank"
        sv = size * px / entry
        pnl = sv - size - D.charges_rs(size, sv)
        return dict(exit_bar=j_exit, days=j_exit - e, ret=pnl / size * 100, pnl=pnl, reason=why)
    return trade


def evaluate(P, tradefn=None):
    X.trade = tradefn or _orig_trade
    try:
        T = book(STOCKS, P, START, CAP, SIZE)
    finally:
        X.trade = _orig_trade
    m = metrics(T)
    srt = T.sort_values("ret", ascending=False); k = max(1, int(round(len(T) * 0.05)))
    mon = T.groupby(T.exit_date.dt.to_period("M")).pnl.sum()
    r = dict(n=m["n"], avg=m["avg"], core=srt.ret.iloc[k:].mean(), med=m["med"], win=m["win"],
             top5_share=srt.pnl.iloc[:k].sum() / T.pnl.sum() * 100, big20=(T.ret > 20).mean() * 100,
             win_avg=T[T.ret > 0].ret.mean(), loss_avg=T[T.ret <= 0].ret.mean(), pnl_L=m["pnl_L"], roc=m["roc"],
             hold=m["hold"], pos_months=(mon > 0).mean() * 100)
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"med{y}"], r[f"pnl{y}"] = t.ret.mean(), t.ret.iloc[ky:].mean(), t.ret.median(), t.pnl.sum() / 1e5
    return r


rows = [dict(rule="CURRENT dry-run exit", **evaluate(Exit())),
        dict(rule="fixed target +12%, d5 cut, 45d", **evaluate(replace(BASE, arm=None, trail=None, target=("pct", 12), cuts=((5, -5),))))]
for T_, L_ in ((12, 6), (12, 8), (15, 9), (15, 11)):
    for tr in (2.5, 3.0):
        for ho in (60, 90):
            P = replace(BASE, arm=("pct", T_), breakeven=(T_, L_), trail=("atr", tr), hold_armed=ho)
            tag = f"+{T_}% -> lock +{L_}%, {tr}xATR, {ho}d"
            rows.append(dict(rule=f"always run   | {tag}", **evaluate(P, make_trade(T_, "run"))))
            rows.append(dict(rule=f"DECIDE       | {tag}", **evaluate(P, make_trade(T_, "decide"))))
    rows.append(dict(rule=f"always bank at close of +{T_}% day", **evaluate(
        replace(BASE, arm=("pct", T_), breakeven=(T_, T_ - 4), trail=("atr", 3.0), hold_armed=60), make_trade(T_, "bank"))))
G = pd.DataFrame(rows).set_index("rule")
G.to_csv(os.path.join(HERE, "stage5c_grid.csv"))
show = ["n", "avg", "core", "med", "win", "top5_share", "big20", "win_avg", "loss_avg", "pnl_L", "roc", "hold", "pos_months"]
print("core = avg excluding best 5% of trades; top5_share = % of P&L from best 5%; big20 = % trades > +20%  (Rs 10L budget, 2022-07 -> 2026-12)")
print(G[show].round(2).to_string())
print("\nBy year: core / median / P&L (Rs L)")
print(G[[f"core{y}" for y in YEARS] + [f"med{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]].round(2).to_string())
