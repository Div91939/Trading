"""Round 2: book-aware / regime-aware locks and a fine surface around the looser
lock, on the day-by-day engine. Blind walk-forward with yearly AND half-yearly
folds (train = everything entered before the test period, open trades marked at
the last close before it). Run: python run_round2.py -> grid2.pkl"""
import os, sys, pickle, itertools, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B
import run_wf as R
from run_wf import D, np, pd
ST = R.ST
# market regime, known at each close: equal-weight index of both universes
rets = {}
for s in ST:
    rets[s["universe"] + s["name"]] = pd.Series(s["c"], index=pd.to_datetime(s["dates"])).pct_change().clip(-0.5, 0.8)
IDX = (1 + pd.DataFrame(rets).mean(axis=1).fillna(0)).cumprod()
BULL = IDX > IDX.rolling(50).mean()
DD20 = IDX / IDX.rolling(20).max() - 1
PERIODS = [(pd.Timestamp(f"{y}-{m:02d}-01"), pd.Timestamp(f"{y + (m == 7)}-{1 if m == 7 else 7:02d}-01"))
           for y in (2023, 2024, 2025, 2026) for m in (1, 7)]


def train_view_at(T, cut):
    Rr = T[T.entry < cut].copy()
    op = Rr.exit.isna() | (Rr.exit >= cut)
    for i in Rr.index[op]:
        s = R.BY[Rr.at[i, "key"]]
        k = int(np.searchsorted(s["dates"], np.datetime64(cut))) - 1
        sz = Rr.at[i, "size"]; sv = sz * s["c"][k] / Rr.at[i, "px0"]
        Rr.at[i, "pnl"] = sv - sz - D.charges_rs(sz, sv); Rr.at[i, "ret"] = Rr.at[i, "pnl"] / sz * 100
    return Rr


def evaluate(p):
    T = R.table(*B.run(ST, p))
    out = dict(full=R.summarise(T, lambda X, c: X[c] >= "2022-07-01"))
    for y in [2022, 2023, 2024, 2025, 2026]:
        out[f"test{y}"] = R.summarise(T, lambda X, c, y=y: X[c].dt.year == y)
    for a, b in PERIODS:
        tag = f"{a.year}H{1 if a.month == 1 else 2}"
        out[f"htest{tag}"] = R.summarise(T, lambda X, c, a=a, b=b: (X[c] >= a) & (X[c] < b))
        out[f"htrain{tag}"] = R.summarise(train_view_at(T, a), lambda X, c: X[c] >= "2022-07-01")
        if a.month == 1:
            out[f"train{a.year}"] = out[f"htrain{tag}"]
    # robust system P&L: add-on P&L per parent capped at Rs 1L
    M = T[T.kind == "main"]; A = T[T.kind == "add"]
    pa = A.groupby([A.key, A.parent]).pnl.sum().clip(upper=1e5)
    out["full"]["sys_cap_L"] = (M.pnl.sum() + pa.sum()) / 1e5
    return out


GRID = []
add = lambda fam, name, **p: GRID.append((fam, name, p))
add("live", "LIVE H15→L9|T3")
for arm, lock, tk in itertools.product([15, 20], [5, 7, 9], [3, 4]):
    if (arm, lock, tk) != (15, 9, 3):
        add("flat", f"H{arm}→L{lock}|T{tk}", arm=float(arm), lock=float(lock), trail_k=float(tk))
for lock, tk in itertools.product([3, 4, 5, 6, 7], [3.5, 4, 4.5, 5]):
    if not (lock in (5, 7) and tk == 4):
        add("surface", f"H15→L{lock}|T{tk}", lock=float(lock), trail_k=float(tk))
for mode, frac in [("book_frac", 0.8), ("book_frac", 0.9), ("book_frac", 1.0), ("skipping", None)]:
    for off, tk, tko in [(None, 3.0, None), (5.0, 3.0, None), (None, 3.0, 4.0), (5.0, 4.0, None), (None, 4.0, None)]:
        nm = f"BOOK[{mode}{'' if frac is None else frac}] lock9 else {off if off is not None else 'none'} |T{tk}" + (f"/off T{tko}" if tko else "")
        add("book", nm, lock_mode=mode, book_frac=frac or 1.0, off_lock=off, trail_k=tk, trail_k_off=tko)
for lbl, ser in [("lock only when mkt < MA50", ~BULL), ("lock only when mkt > MA50", BULL),
                 ("lock only when mkt dd20 <= -3%", DD20 <= -0.03)]:
    for off in [None, 5.0]:
        add("regime", f"REG[{lbl}] else {off if off is not None else 'none'}", lock_mode="regime", regime=ser, off_lock=off)

if __name__ == "__main__":
    t0 = time.time(); res = []
    for fam, nm, p in GRID:
        o = evaluate(p)
        res.append(dict(fam=fam, rule=nm, **{f"{k}.{m}": v for k, d in o.items() for m, v in d.items()}))
    G = pd.DataFrame(res); G.to_pickle(os.path.join(HERE, "grid2.pkl"))
    print(len(G), "rules,", round(time.time() - t0), "s")
