"""Do re-entry legs earn money on their own? And what do they do to the tail?"""
from common import *
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit"); STOPS = ("hard_stop_10pct", "backstop_20pct")
V = {"none": {}, "after stops 10d >3% max1": dict(re_reasons=STOPS, re_days=10, re_pct=3.0, re_max=1),
     "after stops 10d >0% max1": dict(re_reasons=STOPS, re_days=10, re_pct=0.0, re_max=1),
     "after loss exits 10d >0% max1": dict(re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1),
     "after loss exits 10d >0% max2": dict(re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=2),
     "after loss exits 10d >3% max1": dict(re_reasons=LOSS, re_days=10, re_pct=3.0, re_max=1)}
rows = []
for hard in (-20.0, -25.0):
    D.BACKSTOP_PCT = 30.0
    for vn, v in V.items():
        o, Dl, L = evaluate(ENT["MOM+SURGE"], dict(Q.NEW_EXIT, hard=hard, **v))
        L = L.sort_values(["deal", "entry_date"]); L["leg"] = L.groupby("deal").cumcount() + 1
        re_l = L[L.leg > 1]
        rows.append(dict(hard=hard, reentry=vn, deals=len(Dl), legs=len(L), deal_avg=Dl.ret.mean(), deal_core=core(Dl.ret), deal_win=(Dl.ret > 0).mean() * 100,
                         leg_avg=L.ret.mean(), reentry_legs=len(re_l), reentry_leg_avg=re_l.ret.mean() if len(re_l) else np.nan,
                         reentry_leg_med=re_l.ret.median() if len(re_l) else np.nan, reentry_leg_win=(re_l.ret > 0).mean() * 100 if len(re_l) else np.nan,
                         reentry_pnl_L=re_l.pnl.sum() / 1e5, total_pnl_L=L.pnl.sum() / 1e5, p5=Dl.ret.quantile(.05), p1=Dl.ret.quantile(.01), worst=Dl.ret.min(),
                         **{f"re_leg_avg{y}": re_l[re_l.entry_date.dt.year == y].ret.mean() for y in YEARS}))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows); pd.set_option("display.width", 260)
txt = X.round(2).to_string(index=False); print(txt); open("results_F_reentry_legs.txt", "w").write(txt + "\n")
