"""Does the new system catch the old system's big winners (>+20%)?
Both books run with NO budget cap and NO add-on pot cap."""
from common import *
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
D.ADDON_POT_RS = 1e12
SYS = {"OLD (live: REV+MOM, -10%, L9|T3)": (Q.prod_rule, dict(Q.LIVE_EXIT), 20.0),
       "NEW (MOM+SURGE, -25%, L8|T6, re-entry x1)": (ENT["MOM+SURGE"], dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1), 30.0)}
res = {}
for nm, (rule, P, bs) in SYS.items():
    D.BACKSTOP_PCT = bs
    L, Dl = Q.run(FS, rule, P, slots=None)
    closed = [dict(universe=r.universe, stock=r.stock, signal=r.signal, entry_date=r.entry_date, exit_date=r.exit_date,
                   entry_price=r.entry_price, exit_price=r.exit_price, exit_reason=r.reason) for r in L[L.status == "closed"].itertuples()]
    openp = [dict(universe=r.universe, stock=r.stock, signal=r.signal, entry_date=r.entry_date, entry_price=r.entry_price)
             for r in L[L.status == "open"].itertuples()]
    ac, ao, sk = D.run_addons(FS, closed, openp)
    A = pd.DataFrame([dict(stock=a["stock"], parent=a["parent_entry_date"], pnl=a["pnl_rs"]) for a in ac]
                     + [dict(stock=a["stock"], parent=a["parent_entry_date"], pnl=a["unrealized_pnl_rs"]) for a in ao])
    res[nm] = (L, Dl, A, sk)
D.BACKSTOP_PCT = 20.0
out = []
for nm, (L, Dl, A, sk) in res.items():
    top = A.groupby(["stock", "parent"]).pnl.sum().sort_values(ascending=False)
    out.append(f"{nm}: {len(Dl)} deals / {len(L)} legs, avg/deal {Dl.ret.mean():.2f}%, main P&L Rs {Dl.pnl.sum()/1e5:.2f}L | "
               f"add-ons {len(A)} (none skipped: {sk == 0}), add-on P&L Rs {A.pnl.sum()/1e5:.2f}L (top-10 parents {top.head(10).sum()/1e5:.2f}L) | "
               f"SYSTEM Rs {(Dl.pnl.sum() + A.pnl.sum())/1e5:.2f}L | deals > +20%: {(Dl.ret > 20).sum()}")
oldL, oldD, oldA, _ = res[list(SYS)[0]]; newL, newD, newA, _ = res[list(SYS)[1]]
end = pd.Timestamp("2026-12-15")
big = oldL[oldL.ret > 20].copy()
rows = []
for r in big.itertuples():
    x1 = r.exit_date if pd.notna(r.exit_date) else end
    m = newL[(newL.stock == r.stock) & (newL.universe == r.universe) & (newL.entry_date <= x1)
             & (newL.exit_date.fillna(end) >= r.entry_date)]
    if len(m):
        dd = newD.loc[m.deal.unique()]
        same = (m.entry_date - r.entry_date).abs().min().days
        rows.append(dict(stock=r.stock, sig=r.signal, entry=r.entry_date.date(), old_ret=r.ret, status="caught",
                         new_ret=dd.ret.sum(), new_entry_lag_days=int((m.entry_date.min() - r.entry_date).days), new_sig=dd.signal.iloc[0]))
    else:
        rows.append(dict(stock=r.stock, sig=r.signal, entry=r.entry_date.date(), old_ret=r.ret, status="missed", new_ret=np.nan,
                         new_entry_lag_days=np.nan, new_sig=""))
B = pd.DataFrame(rows)
oldA["key"] = list(zip(oldA.stock, oldA.parent))
addon_by_parent = oldA.groupby("key").pnl.sum()
B["old_addon_rs"] = [addon_by_parent.get((r.stock, pd.Timestamp(r.entry)), 0.0) for r in B.itertuples()]
B["old_total_rs"] = B.old_ret * 200 + B.old_addon_rs
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 400)
out.append(f"\nOLD-system trades above +20%: {len(B)} (old main P&L on them Rs {B.old_ret.sum()*200/1e5:.2f}L + their add-ons Rs {B.old_addon_rs.sum()/1e5:.2f}L)")
for (sg, st), g in B.groupby(["sig", "status"]):
    out.append(f"  {sg:4s} {st:6s}: {len(g):4d}  old avg {g.old_ret.mean():6.1f}%  old main+add-on Rs {g.old_total_rs.sum()/1e5:6.2f}L"
               + (f"  new deal avg {g.new_ret.mean():6.1f}%, new entry median {g.new_entry_lag_days.median():+.0f} days vs old" if st == "caught" else ""))
for lo, hi in [(20, 50), (50, 100), (100, 10000)]:
    g = B[(B.old_ret > lo) & (B.old_ret <= hi)]
    out.append(f"  old return {lo}-{hi if hi < 10000 else 'max'}%: {len(g)} trades, caught {(g.status=='caught').mean()*100:.0f}% "
               f"(REV {((g.sig=='REV')&(g.status=='caught')).sum()}/{(g.sig=='REV').sum()}, MOM {((g.sig=='MOM')&(g.status=='caught')).sum()}/{(g.sig=='MOM').sum()})")
out.append("\nTop 25 old winners by main + add-on rupees:\n" + B.sort_values("old_total_rs", ascending=False).head(25)[
    ["stock", "sig", "entry", "old_ret", "old_addon_rs", "status", "new_sig", "new_entry_lag_days", "new_ret"]].round(1).to_string(index=False))
newbig = newD[newD.ret > 20]
out.append(f"\nNEW-system deals above +20%: {len(newbig)}; of those, also an old >+20% trade in the same stock/window: "
           f"{sum(((oldL.stock == r.stock) & (oldL.ret > 20) & (oldL.entry_date <= (r.last_exit if pd.notna(r.last_exit) else end)) & (oldL.exit_date.fillna(end) >= r.entry_date)).any() for r in newbig.itertuples())}")
txt = "\n".join(out); print(txt); open("results_H_big_winners.txt", "w").write(txt + "\n")
