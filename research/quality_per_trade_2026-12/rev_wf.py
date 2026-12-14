"""REV filters (regime/capitulation features, consistent in 5/5 years) chosen blind
by walk-forward; then each filter's effect when REV is added to the MOM+SURGE book."""
from common import *
import itertools
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
PF = dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1)
R = pickle.load(open("/tmp/rev_deals.pkl", "rb"))["final"]
COND = {"all REV": lambda r: True}
for t in (-2, -3, -4, -5, -6, -8): COND[f"mkt dd20<={t}"] = (lambda t: lambda r: r.mkt_dd20 <= t)(t)
for t in (3, 5, 8, 12, 20): COND[f"breadth>={t}"] = (lambda t: lambda r: r.rev_breadth >= t)(t)
for t in (-2, -4, -6): COND[f"mkt 10d<={t}"] = (lambda t: lambda r: r.mkt_10d <= t)(t)
for t in (4.5, 5.5, 6.5): COND[f"atr>={t}"] = (lambda t: lambda r: r.atr >= t)(t)
for a, b in itertools.product((-3, -4, -5), (4.5, 5.5)): COND[f"dd20<={a} & atr>={b}"] = (lambda a, b: lambda r: r.mkt_dd20 <= a and r.atr >= b)(a, b)
for a, b in itertools.product((5, 8), (4.5, 5.5)): COND[f"breadth>={a} & atr>={b}"] = (lambda a, b: lambda r: r.rev_breadth >= a and r.atr >= b)(a, b)
for a, b in itertools.product((-3, -4), (5, 8)): COND[f"dd20<={a} & breadth>={b}"] = (lambda a, b: lambda r: r.mkt_dd20 <= a and r.rev_breadth >= b)(a, b)
COND["conf5>=2"] = lambda r: r.conf5 >= 2
rows = []
for nm, f in COND.items():
    m = R.apply(f, axis=1); x = R[m]
    o = dict(rule=nm, n=len(x), avg=x.ret.mean(), core=core(x.ret), med=x.ret.median(), win=(x.ret > 0).mean() * 100)
    for y in YEARS:
        g = x[x.year == y].ret; o[f"avg{y}"] = g.mean(); o[f"n{y}"] = len(g); o[f"core{y}"] = core(g)
    for y in YEARS[1:]:
        t = x[(x.entry_date < pd.Timestamp(f"{y}-01-01")) & (~x.open) & (x.last_exit < pd.Timestamp(f"{y}-01-01"))].ret
        o[f"tr{y}"] = t.mean() if len(t) >= 40 else np.nan; o[f"trc{y}"] = core(t) if len(t) >= 40 else np.nan
    rows.append(o)
X = pd.DataFrame(rows)
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 100)
out = ["REV subsets (standalone deals, new rule). MOM+SURGE book for reference: avg 19.0, core 9.7, win 76; by year avg 13.7/35.8/16.0/9.0/13.1",
       X[["rule", "n", "avg", "core", "med", "win"] + [f"avg{y}" for y in YEARS] + [f"n{y}" for y in YEARS]].round(2).to_string(index=False)]
for obj, pre in (("avg", "tr"), ("core", "trc")):
    rr = []
    for y in YEARS[1:]:
        p = X.loc[X[f"{pre}{y}"].idxmax()]
        rr.append(f"{y}: {p.rule} -> test n {p[f'n{y}']}, avg {p[f'avg{y}']:.2f}, core {p[f'core{y}']:.2f} (all REV {X.iloc[0][f'avg{y}']:.2f}/{X.iloc[0][f'core{y}']:.2f})")
    out.append(f"\nBLIND WF pick on train {obj} (min 40 train deals):\n  " + "\n  ".join(rr))
# book effect: MOM+SURGE + REV(filtered), interactions included
FS_ = FS
def featfn(s, i):
    return s["feat"]["mkt_dd20"][i]
revcnt = pd.Series([d for s in FS for i, d in enumerate(s["dates"]) if "REV" in s["sig"][i]]).value_counts()
def book_rule(cond):
    def r(s, i):
        g = s["sig"][i]
        if "MOM" in g: return "MOM"
        if "SURGE" in g: return "SURGE"
        if "REV" in g and cond(s, i): return "REV"
        return None
    return r
BOOKC = {"MOM+SURGE only": lambda s, i: False, "+ all REV": lambda s, i: True,
         "+ REV mkt dd20<=-4": lambda s, i: s["feat"]["mkt_dd20"][i] <= -4,
         "+ REV mkt dd20<=-6": lambda s, i: s["feat"]["mkt_dd20"][i] <= -6,
         "+ REV breadth>=8": lambda s, i: revcnt.get(s["dates"][i], 0) >= 8,
         "+ REV dd20<=-4 & atr>=5.5": lambda s, i: s["feat"]["mkt_dd20"][i] <= -4 and s["atr_pct"][i] >= 5.5,
         "+ REV breadth>=8 & atr>=5.5": lambda s, i: revcnt.get(s["dates"][i], 0) >= 8 and s["atr_pct"][i] >= 5.5}
D.BACKSTOP_PCT = 30.0
br = []
for nm, cond in BOOKC.items():
    for slots in (None, 50):
        L, Dl = Q.run(FS, book_rule(cond), PF, slots=slots); st = stats(Dl)
        rv = Dl[Dl.signal == "REV"]
        br.append(dict(book=nm, cap="none" if slots is None else "Rs 10L", deals=len(Dl), rev_deals=len(rv), avg=st["avg"], core=st["core"], med=st["med"],
                       win=st["win"], pnl_L=st["pnl_L"], rev_avg=rv.ret.mean(), **{f"avg{y}": st[f"avg{y}"] for y in YEARS}))
D.BACKSTOP_PCT = 20.0
out.append("\nBOOK: MOM+SURGE plus REV subsets (new rule):\n" + pd.DataFrame(br).round(2).to_string(index=False))
txt = "\n".join(out); print(txt); open("results_J_rev.txt", "w").write(txt + "\n")
