"""Add-on rules on the new main book (MOM+SURGE, -25%/-30%, L8|T6, 1 re-entry; no main cap).
Rung levels = start, start+step, ... % above the leg's entry price; buy Rs 20k at the first
close at/above each rung (not on an upper-circuit-locked day). Exit with the parent leg, or
earlier at the add-on's own close-based stop (x% below its buy price). Pot = max Rs open in add-ons."""
from common import *
import itertools
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
PF = dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1)
BY = {(s["universe"], s["name"]): s for s in FS}
D.BACKSTOP_PCT = 30.0
L, Dl = Q.run(FS, ENT["MOM+SURGE"], PF, slots=None)
D.BACKSTOP_PCT = 20.0
LEGS = []
for r in L.itertuples():
    s = BY[(r.universe, r.stock)]
    e = int(np.searchsorted(s["dates"], np.datetime64(r.entry_date)))
    x = int(np.searchsorted(s["dates"], np.datetime64(r.exit_date))) if pd.notna(r.exit_date) else None
    LEGS.append((s, e, x, r.entry_price, r.exit_price, r.deal))
SIZE = 20000.0
def run_addons(start, step, maxn=None, own_stop=None, pot=None, cond=None):
    ev = []
    for s, e, x, E, XP, deal in LEGS:
        c = s["c"]; end = x if x is not None else len(c); n = 0; lvl = start
        for j in range(e + 1, end):
            if D._locked_up(s["o"], s["h"], s["l"], c, j): continue
            while c[j] >= E * (1 + lvl / 100) and (maxn is None or n < maxn):
                if cond is None or cond(s, e, j):
                    ev.append((s["dates"][j], lvl, s, j, x, XP, deal, E))
                n += 1; lvl += step
    ev.sort(key=lambda t: (t[0], t[1], t[2]["name"]))
    out, active = [], []
    for d, lvl, s, j, x, XP, deal, E in ev:
        active = [a for a in active if a is None or a > d]
        if pot is not None and len(active) * SIZE >= pot: continue
        c = s["c"]; buy = c[j]; end = x if x is not None else len(c) - 1
        xp, xd, why, k = None, None, None, j
        if own_stop is not None:
            k = j + 1; pending = False
            while k <= (x if x is not None else len(c) - 1):
                if k == x: break
                lk = D._locked_down(s["o"], s["h"], s["l"], c, k)
                if pending and not lk: xp, xd, why = s["o"][k], s["dates"][k], "own_stop"; break
                if not pending and c[k] <= buy * (1 - own_stop / 100):
                    if lk: pending = True
                    else: xp, xd, why = c[k], s["dates"][k], "own_stop"; break
                k += 1
        if xp is None:
            if x is not None: xp, xd, why = XP, s["dates"][x], "with_parent"
            else: xp, xd, why = c[-1], None, "open"
        sv = SIZE * xp / buy; ch = D.charges_rs(SIZE, sv); pnl = sv - SIZE - ch
        out.append(dict(buy_date=pd.Timestamp(d), lvl=lvl, stock=s["name"], deal=deal, ret=pnl / SIZE * 100, pnl=pnl,
                        exit_date=pd.Timestamp(xd) if xd is not None else pd.NaT, why=why, days=(k - j) if why == "own_stop" else ((x if x is not None else len(c) - 1) - j)))
        active.append(pd.Timestamp(xd).to_datetime64() if xd is not None else None)
    return pd.DataFrame(out)
CAL = pd.DatetimeIndex(sorted({d for s in FS for d in s["dates"] if d >= np.datetime64("2022-07-01")}))
def summarize(A):
    if len(A) == 0: return dict(n=0)
    par = A.groupby("deal").pnl.sum().sort_values(ascending=False)
    o = pd.Series(0.0, index=CAL)
    for r in A.itertuples():
        a = CAL.searchsorted(r.buy_date); b = CAL.searchsorted(r.exit_date) if pd.notna(r.exit_date) else len(CAL)
        o.iloc[a:b] += SIZE
    y = A.buy_date.dt.year
    res = dict(n=len(A), parents=A.deal.nunique(), avg=A.ret.mean(), core=core(A.ret), med=A.ret.median(), win=(A.ret > 0).mean() * 100,
               pnl_L=A.pnl.sum() / 1e5, ex_top10_L=par.iloc[10:].sum() / 1e5, top10_share=par.iloc[:10].sum() / par.sum() * 100 if par.sum() > 0 else np.nan,
               cap_avg_L=o.mean() / 1e5, cap_p95_L=o.quantile(.95) / 1e5, cap_max_L=o.max() / 1e5,
               ret_on_avg_cap_pa=A.pnl.sum() / max(o.mean(), 1) / 4.45 * 100)
    for yy in YEARS:
        g = A[y == yy]; res[f"avg{yy}"] = g.ret.mean(); res[f"pnl{yy}"] = g.pnl.sum() / 1e5
        pr = g.groupby("deal").pnl.sum().sort_values(ascending=False); res[f"ex3_{yy}"] = pr.iloc[3:].sum() / 1e5
    for yy in YEARS[1:]:
        t = A[(A.buy_date < pd.Timestamp(f"{yy}-01-01")) & A.exit_date.notna() & (A.exit_date < pd.Timestamp(f"{yy}-01-01"))]
        tp = t.groupby("deal").pnl.sum().sort_values(ascending=False)
        res[f"tr_avg{yy}"] = t.ret.mean() if len(t) >= 30 else np.nan; res[f"tr_core{yy}"] = core(t.ret) if len(t) >= 30 else np.nan
        res[f"tr_ex{yy}"] = tp.iloc[5:].sum() / 1e5 if len(tp) > 5 else np.nan
    return res
if __name__ == "__main__":
    rows = []
    for start, step, maxn, stop in itertools.product([10, 15, 20, 25, 30, 40], [5, 10], [1, 2, 4, None], [None, 10, 15, 20]):
        A = run_addons(start, step, maxn, stop)
        rows.append(dict(start=start, step=step, maxn=maxn or 99, own_stop=stop or 0, **summarize(A)))
    X = pd.DataFrame(rows); X.to_pickle("/tmp/addons.pkl"); X.to_csv("grid_addons.csv", index=False)
    print(len(X))
