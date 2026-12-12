"""Stage 8D: add-on ladder that STARTS higher: Rs 20k at +15% (or +20%) above
the first entry, then at every further +5%, max 4 add-ons per position, with a
Rs 5L / 10L / unlimited add-on pot (skip while full). Exit with the position.
Run: python run_stage8d.py -> results_stage8d.txt"""
import os, sys, itertools, contextlib, io
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
with contextlib.redirect_stdout(io.StringIO()):
    import run_stage8b as L
from exit_lab import np, pd
pd.set_option("display.width", 250)
YEARS = [2022, 2023, 2024, 2025, 2026]
rows = []
for start, ma, pot in itertools.product((1, 3, 4), (4, None), (5, 10, None)):
    A = L.ladder(None if ma is None else start - 1 + ma, False)
    A = A[A.level >= start].sort_values(["buy_date", "level", "stock"])
    if pot is not None:
        slots, act, kept = int(pot * 1e5 // L.SIZE), [], []
        for t in A.itertuples():
            act = [x for x in act if x > t.buy_date]
            if len(act) >= slots: continue
            act.append(t.exit_date); kept.append(t.Index)
        A = A.loc[kept]
    srt = A.ret.sort_values(ascending=False); k = max(1, int(round(len(A) * 0.05)))
    pk, av = L.capital(A)
    r = dict(rule=f"from +{5 * start}%, every +5%, max {ma or 'unlim'} | pot {('Rs %dL' % pot) if pot else 'unlimited'}",
             n=len(A), avg=A.ret.mean(), core=srt.iloc[k:].mean(), win=(A.ret > 0).mean() * 100, pnl_L=A.pnl.sum() / 1e5,
             peak_L=pk, avg_used_L=av, roc=A.pnl.sum() / (A.days.clip(lower=1) * L.SIZE).sum() * 252 * 100)
    for y in YEARS:
        a = A[A.year == y]; sa = a.ret.sort_values(ascending=False); ky = max(1, int(round(len(a) * 0.05)))
        r[f"core{y}"], r[f"pnl{y}"] = sa.iloc[ky:].mean(), a.pnl.sum() / 1e5
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule")
print(G[["n", "avg", "core", "win", "pnl_L", "peak_L", "avg_used_L", "roc"]].round(2).to_string())
print(G[[f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]].round(2).to_string())
