"""Stage 8C: the +5% add-on ladder with a FIXED add-on pot (separate from the
Rs 10L main budget). Add-ons are taken in date order (same-day: lower level
first, then stock name); while the pot is full, new add-ons are skipped.
Run: python run_stage8c.py -> results_stage8c.txt"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    import run_stage8b as L          # builds the main book and the ladder function (prints suppressed)
from exit_lab import np, pd
pd.set_option("display.width", 250)
YEARS = [2022, 2023, 2024, 2025, 2026]
rows = []
for ma, pot in itertools.product((2, 4, 8, None), (5, 10, 20)):
    A = L.ladder(ma, False).sort_values(["buy_date", "level", "stock"])
    slots, act, kept = int(pot * 1e5 // L.SIZE), [], []
    for t in A.itertuples():
        act = [x for x in act if x > t.buy_date]
        if len(act) >= slots:
            continue
        act.append(t.exit_date); kept.append(t.Index)
    K = A.loc[kept]
    srt = K.ret.sort_values(ascending=False); k = max(1, int(round(len(K) * 0.05)))
    r = dict(rule=f"max {ma if ma else 'unlimited'} add-ons/position, pot Rs {pot}L", n=len(K), skipped=len(A) - len(K),
             avg=K.ret.mean(), core=srt.iloc[k:].mean(), win=(K.ret > 0).mean() * 100, pnl_L=K.pnl.sum() / 1e5,
             avg_used_L=L.capital(K)[1], roc=K.pnl.sum() / (K.days.clip(lower=1) * L.SIZE).sum() * 252 * 100,
             worst_month_L=K.groupby(K.exit_date.dt.to_period("M")).pnl.sum().min() / 1e5)
    for y in YEARS:
        a = K[K.year == y]; sa = a.ret.sort_values(ascending=False); ky = max(1, int(round(len(a) * 0.05)))
        r[f"core{y}"], r[f"pnl{y}"] = sa.iloc[ky:].mean(), a.pnl.sum() / 1e5
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule")
print("Add-on ladder (exit with position) with a fixed add-on pot, 2022-07 -> 2026-12. Main book unchanged: Rs 21.82L")
print(G[["n", "skipped", "avg", "core", "win", "pnl_L", "avg_used_L", "roc", "worst_month_L"]].round(2).to_string())
print("\nBy year: core % / P&L Rs L")
print(G[[f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]].round(2).to_string())
