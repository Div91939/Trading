from addons import *
pd.set_option("display.width", 270)
CANDS = {"CURRENT +20% every +5%, unlimited": (20, 5, None), "+40% every +5%, unlimited": (40, 5, None),
         "+20% every +5%, max 8": (20, 5, 8), "+20% every +5%, max 4": (20, 5, 4),
         "+15% every +5%, max 4": (15, 5, 4), "+10% every +5%, max 4": (10, 5, 4), "+15% every +5%, max 2": (15, 5, 2),
         "+20% every +10%, max 4": (20, 10, 4)}
rows = []
for nm, (st, sp, mx) in CANDS.items():
    for pot in (None, 1000000, 1500000, 2000000):
        A = run_addons(st, sp, mx, None, pot)
        par = A.groupby("deal").pnl.sum().sort_values(ascending=False); top = set(par.index[:10])
        B = A[~A.deal.isin(top)]
        s_ = summarize(A)
        rows.append(dict(rule=nm, pot="none" if pot is None else f"Rs {pot/1e5:.0f}L", n=len(A), avg=A.ret.mean(), med=A.ret.median(), win=(A.ret > 0).mean() * 100,
                         avg_ex_top10=B.ret.mean(), pnl_L=A.pnl.sum() / 1e5, ex_top10_L=B.pnl.sum() / 1e5, top10_share=s_["top10_share"],
                         cap_avg_L=s_["cap_avg_L"], cap_max_L=s_["cap_max_L"], **{f"pnl{y}": s_[f"pnl{y}"] for y in YEARS},
                         **{f"exT{y}": B[B.buy_date.dt.year == y].pnl.sum() / 1e5 for y in YEARS}))
X = pd.DataFrame(rows)
txt = ("Add-on candidates on the new main book (exit with parent). avg_ex_top10 = avg per add-on outside the 10 biggest parents;"
       " exT = add-on P&L outside the 10 biggest parents, by buy year (Rs L)\n" + X.round(2).to_string(index=False))
print(txt); open("results_K_addons.txt", "a").write("\n\n" + txt + "\n")
