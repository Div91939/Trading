"""Robustness checks for the finalists: profit outside the top-10 parent trades,
P&L per rupee-day, realized drawdown, results by universe/signal and by year."""
import os, sys, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_wf as R
from run_wf import W, D, np, pd
pd.set_option("display.width", 250)
FIN = {"LIVE H15→L9|T3": {}, "H15→L7|T3": dict(lock=7.0), "H15→L5|T3": dict(lock=5.0),
       "H15→L5|T4": dict(lock=5.0, trail_k=4.0), "H20→L7|T2.5": dict(arm=20.0, lock=7.0, trail_k=2.5),
       "H20→L7|T3": dict(arm=20.0, lock=7.0), "H20→L5|T4": dict(arm=20.0, lock=5.0, trail_k=4.0),
       "C15→L5|T3": dict(arm_on="close", lock=5.0), "no lock T3": dict(lock=-10.0)}
rows, yrows = [], []
for nm, p in FIN.items():
    T = R.table(*W.run(R.ST, p)); T = T[T.parent >= "2022-07-01"]
    M = T[T.kind == "main"].copy(); A = T[T.kind == "add"].copy()
    M["pk"] = list(zip(M.key, M.entry)); A["pk"] = list(zip(A.key, A.parent))
    par = (M.groupby("pk").pnl.sum().add(A.groupby("pk").pnl.sum(), fill_value=0)).sort_values(ascending=False)
    rupee_days = (M.days.fillna(0) * M["size"]).sum() + 0
    ex = M.sort_values("exit")
    eq = ex.dropna(subset=["exit"]).pnl.cumsum(); dd = (eq - eq.cummax()).min() / 1e5
    rows.append(dict(rule=nm, trades=len(M), avg=M.ret.mean(), core=R.core(M.ret), win=(M.ret > 0).mean() * 100,
                     hold=M.days.mean(), main_L=M.pnl.sum() / 1e5, add_L=A.pnl.sum() / 1e5, sys_L=par.sum() / 1e5,
                     sys_ex_top10_L=par.iloc[10:].sum() / 1e5, top10_share=par.iloc[:10].sum() / par.sum() * 100,
                     main_ret_per_rupee_yr=M.pnl.sum() / rupee_days * 252 * 100, main_realized_dd_L=dd))
    for y in range(2022, 2027):
        m = M[M.entry.dt.year == y]; py = par[[k[1].year == y for k in par.index]]
        yrows.append(dict(rule=nm, yr=y, avg=m.ret.mean(), core=R.core(m.ret), main_L=m.pnl.sum() / 1e5,
                          sys_ex_top10_L=py.iloc[10:].sum() / 1e5, sys_L=py.sum() / 1e5))
S = pd.DataFrame(rows).set_index("rule"); Y = pd.DataFrame(yrows)
out = ["FINALISTS, Jul 2022 -> now (P&L incl. open positions at the latest close; Rs lakh)", S.round(2).to_string()]
for m in ["avg", "core", "main_L", "sys_ex_top10_L", "sys_L"]:
    out += [f"\n{m} by entry year:", Y.pivot(index="rule", columns="yr", values=m).loc[list(FIN)].round(2).to_string()]
txt = "\n".join(out); print(txt); open(os.path.join(HERE, "results_finalists.txt"), "w").write(txt + "\n")
