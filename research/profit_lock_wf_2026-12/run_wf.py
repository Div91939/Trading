"""Walk-forward (purged, blind, expanding window) over profit-lock designs.
Run: python run_wf.py -> grid.pkl, results_wf.txt"""
import os, sys, pickle, itertools, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lockwf as W
from lockwf import D, np, pd

ST = pickle.load(open("/tmp/stocks.pkl", "rb")) if os.environ.get("USE_CACHE") and os.path.exists("/tmp/stocks.pkl") else None
if ST is None:
    cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
BY = {(s["universe"], s["name"]): s for s in ST}
YEARS = [2022, 2023, 2024, 2025, 2026]; WF = [2023, 2024, 2025, 2026]
W.install()


def last_close_before(s, y):
    i = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(f"{y}-01-01")))) - 1
    return s["c"][i]


def table(closed, openp, ac, ao):
    rows = []
    for t in closed:
        rows.append(dict(kind="main", key=(t["universe"], t["stock"]), entry=pd.Timestamp(t["entry_date"]),
                         exit=pd.Timestamp(t["exit_date"]), px0=t["entry_price"], ret=t["ret_pct"], pnl=t["pnl_rs"],
                         reason=t["exit_reason"], days=t["exit_day"], size=D.TRADE_SIZE))
    for t in openp:
        rows.append(dict(kind="main", key=(t["universe"], t["stock"]), entry=pd.Timestamp(t["entry_date"]),
                         exit=pd.NaT, px0=t["entry_price"], ret=t["unrealized_pct"], pnl=t["unrealized_pnl_rs"],
                         reason="open", days=t["days_held"], size=D.TRADE_SIZE))
    for a in ac:
        rows.append(dict(kind="add", key=(a["universe"], a["stock"]), entry=pd.Timestamp(a["buy_date"]),
                         exit=pd.Timestamp(a["exit_date"]), px0=a["buy_price"], ret=a["ret_pct"], pnl=a["pnl_rs"],
                         reason=a["exit_reason"], days=np.nan, size=D.ADDON_SIZE,
                         parent=pd.Timestamp(a["parent_entry_date"])))
    for a in ao:
        rows.append(dict(kind="add", key=(a["universe"], a["stock"]), entry=pd.Timestamp(a["buy_date"]),
                         exit=pd.NaT, px0=a["buy_price"], ret=a["unrealized_pct"], pnl=a["unrealized_pnl_rs"],
                         reason="open", days=np.nan, size=D.ADDON_SIZE, parent=pd.Timestamp(a["parent_entry_date"])))
    T = pd.DataFrame(rows)
    T["parent"] = T["parent"].fillna(T["entry"])
    return T


def core(x):
    x = np.sort(np.asarray(x, float))[::-1]
    if len(x) < 5: return np.nan
    k = max(1, int(round(len(x) * 0.05))); return float(x[k:].mean())


def train_view(T, y):
    """Only information available on 31 Dec of y-1: trades entered before y; any
    still open then are marked at that day's close (net of estimated charges)."""
    cut = pd.Timestamp(f"{y}-01-01")
    R = T[T.entry < cut].copy()
    op = R.exit.isna() | (R.exit >= cut)
    for i in R.index[op]:
        s = BY[R.at[i, "key"]]; px = last_close_before(s, y)
        sz = R.at[i, "size"]; sv = sz * px / R.at[i, "px0"]
        R.at[i, "pnl"] = sv - sz - D.charges_rs(sz, sv); R.at[i, "ret"] = R.at[i, "pnl"] / sz * 100
    return R


def summarise(T, sel):
    M = T[(T.kind == "main") & sel(T, "entry")]; A = T[(T.kind == "add") & sel(T, "parent")]
    r = M.ret.values
    return dict(n=len(M), avg=r.mean() if len(r) else np.nan, core=core(r), med=np.median(r) if len(r) else np.nan,
                win=(r > 0).mean() * 100 if len(r) else np.nan, main_L=M.pnl.sum() / 1e5, add_L=A.pnl.sum() / 1e5,
                sys_L=(M.pnl.sum() + A.pnl.sum()) / 1e5,
                lock_n=(M.reason == "profit_lock").sum(), lock_avg=M[M.reason == "profit_lock"].ret.mean(),
                stop_pct=M.reason.isin(["hard_stop_10pct", "backstop_20pct"]).mean() * 100 if len(M) else np.nan,
                hold=M.days.mean())


def evaluate(params):
    T = table(*W.run(ST, params))
    out = dict(full=summarise(T, lambda X, c: X[c] >= "2022-07-01"))
    for y in YEARS:
        out[f"test{y}"] = summarise(T, lambda X, c, y=y: X[c].dt.year == y)
    for y in WF:
        R = train_view(T, y)
        out[f"train{y}"] = summarise(R, lambda X, c: X[c] >= "2022-07-01")
    return out, T


def name(p):
    q = {**W.LIVE, **p}
    s = f"{'C' if q['arm_on'] == 'close' else 'H'}{q['arm']:g}"
    if q["arm_atr"]: s += f"|armATR{q['arm_atr']:g}"
    s += f"→L{q['lock']:g}" if q["lock_atr"] is None else f"→L=arm-{q['lock_atr']:g}ATR"
    s += f"|T{q['trail_k']:g}xATR"
    if q["prog"]: s += f"|{q['prog'][0]}{q['prog'][1]:g}"
    if q["confirm"] > 1: s += f"|conf{q['confirm']}"
    if q["stale"]: s += f"|stale{q['stale']}"
    return s


GRID = []
add = lambda fam, **p: GRID.append((fam, p))
add("live")
for arm, lock, tk in itertools.product([12, 15, 18, 20], [5, 7, 9, 11, 13], [2, 2.5, 3, 4]):
    if lock < arm - 1 and not (arm == 15 and lock == 9 and tk == 3):
        add("flat", arm=float(arm), lock=float(lock), trail_k=tk)
for tk in [2, 3, 4]:
    add("nolock", lock=-10.0, trail_k=tk)
for arm, lock, G in itertools.product([12, 15, 20], [5, 9], [5, 7, 10, 12, 15]):
    if lock < arm: add("prog_pts", arm=float(arm), lock=float(lock), prog=("pts", float(G)))
for arm, lock, r in itertools.product([12, 15, 20], [5, 9], [0.5, 0.6, 0.7, 0.8]):
    if lock < arm: add("prog_retain", arm=float(arm), lock=float(lock), prog=("retain", r))
for x in [1.5, 2, 2.5, 3]:
    add("prog_atr", prog=("atr", float(x)))
for arm, lock in itertools.product([12, 15, 18], [5, 7, 9]):
    add("arm_close", arm_on="close", arm=float(arm), lock=float(lock))
for arm, r in itertools.product([12, 15], [0.6, 0.7]):
    add("arm_close", arm_on="close", arm=float(arm), lock=9.0 if arm > 9 else 5.0, prog=("retain", r))
for la in [1, 1.5, 2]:
    add("lock_atr", lock_atr=float(la))
for aa, la in itertools.product([2.5, 3], [1, 1.5]):
    add("lock_atr", arm_atr=aa, lock_atr=float(la))
for extra in [{}, dict(prog=("retain", 0.6)), dict(prog=("retain", 0.7)), dict(prog=("pts", 7.0)), dict(prog=("pts", 10.0))]:
    add("confirm2", confirm=2, **extra)
for n, extra in itertools.product([5, 8, 10, 15], [{}, dict(prog=("retain", 0.6))]):
    add("stale", stale=n, **extra)

if __name__ == "__main__":
    t0 = time.time(); res = []
    for fam, p in GRID:
        o, _ = evaluate(p)
        res.append(dict(fam=fam, rule=name(p), params=p, **{f"{k}.{m}": v for k, d in o.items() for m, v in d.items()}))
    G = pd.DataFrame(res)
    G.to_pickle(os.path.join(HERE, "grid.pkl"))
    print(len(G), "rules in", round(time.time() - t0), "s")
