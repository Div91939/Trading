import os, sys, pickle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qbook as Q
from qbook import D, np, pd
FS = pickle.load(open("/tmp/fires.pkl", "rb"))
YEARS = [2022, 2023, 2024, 2025, 2026]


def core(x):
    x = np.sort(np.asarray(x, float))[::-1]
    if len(x) < 10: return np.nan
    k = max(1, int(round(len(x) * 0.05))); return float(x[k:].mean())


def stats(Dl, tag=""):
    r = Dl.ret.values
    o = dict(deals=len(Dl), per_yr=len(Dl) / 4.45, avg=r.mean(), core=core(r), med=np.median(r), win=(r > 0).mean() * 100,
             days=Dl.days.mean(), legs=Dl.legs.mean(), pnl_L=Dl.pnl.sum() / 1e5,
             ret_per_100d=r.sum() / max(Dl.days.clip(lower=1).sum(), 1) * 100)
    for y in YEARS:
        g = Dl[Dl.year == y].ret
        o[f"avg{y}"] = g.mean(); o[f"core{y}"] = core(g); o[f"n{y}"] = len(g)
    for y in YEARS[1:]:
        t = Dl[(Dl.entry_date < pd.Timestamp(f"{y}-01-01")) & (~Dl.open) & (Dl.last_exit < pd.Timestamp(f"{y}-01-01"))].ret
        o[f"tr_avg{y}"] = t.mean(); o[f"tr_core{y}"] = core(t); o[f"tr_n{y}"] = len(t)
    return o


def evaluate(rule, P=None, slots=None, start="2022-07-01"):
    L, Dl = Q.run(FS, rule, P or {}, start=start, slots=slots)
    return stats(Dl), Dl, L
