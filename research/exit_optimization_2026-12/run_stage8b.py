"""Stage 8B: ADD-ON LADDER. The live system runs unchanged. For every position,
another Rs 20k is bought each time the CLOSE first reaches another +5% above
the first entry price (+5%, +10%, +15%, ...), each level once, from separate
capital outside the Rs 10L budget. Several levels can fill on the same close
after a gap. Each add-on exits with the position, or the same but with its own
-10% stop on its buy price (checked on close). Max add-ons per position:
2 / 4 / 6 / 8 / unlimited.
Run: python run_stage8b.py -> results_stage8b.txt, stage8b_grid.csv"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, sim, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
BY = {(s["universe"], s["name"]): s for s in STOCKS}
YEARS = [2022, 2023, 2024, 2025, 2026]
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)
T = book(STOCKS, RATCHET, START, CAP, SIZE)
POS = []
for t in T.itertuples():
    s = BY[(t.universe, t.stock)]
    e = int(np.searchsorted(s["dates"], np.datetime64(t.entry_date)))
    j, px, _ = sim(s, e, RATCHET)
    POS.append((s, e, j, px, t))
print(f"Main book (unchanged): {len(T)} trades, avg {T.ret.mean():.2f}%, P&L Rs {T.pnl.sum() / 1e5:.2f}L")


def net(ratio):
    sv = SIZE * ratio
    return (sv - SIZE - D.charges_rs(SIZE, sv)) / SIZE * 100


def ladder(max_adds, own_stop):
    rows = []
    for pid, (s, e, jx, px, t) in enumerate(POS):
        c, o = s["c"], s["o"]
        entry, level = c[e], 1
        for j in range(e + 1, jx):
            while c[j] >= entry * (1 + 0.05 * level) and (max_adds is None or level <= max_adds):
                buy = c[j]; xj, xp = jx, px
                if own_stop:
                    pend = False
                    for k in range(j + 1, jx + 1):
                        lk = D._locked_down(o, s["h"], s["l"], c, k)
                        if pend:
                            if lk: continue
                            xj, xp = k, o[k]; break
                        if k < jx and c[k] <= buy * 0.90:
                            if lk: pend = True; continue
                            xj, xp = k, c[k]; break
                r = net(xp / buy)
                rows.append(dict(pid=pid, stock=s["name"], level=level, buy_date=pd.Timestamp(s["dates"][j]),
                                 exit_date=pd.Timestamp(s["dates"][xj]), days=xj - j, ret=r, pnl=r / 100 * SIZE,
                                 year=pd.Timestamp(s["dates"][j]).year, main_ret=t.ret))
                level += 1
    return pd.DataFrame(rows)


def capital(A):
    days = pd.date_range(A.buy_date.min(), A.exit_date.max(), freq="D")
    cnt = np.zeros(len(days))
    for b, x in zip(A.buy_date, A.exit_date):
        cnt[(days >= b) & (days < x)] += 1
    span = (pd.Timestamp("2026-12-11") - pd.Timestamp(START)).days
    return cnt.max() * SIZE / 1e5, cnt.sum() * SIZE / span / 1e5


rows, keep = [], {}
for ma, own in itertools.product((2, 4, 6, 8, None), (False, True)):
    A = ladder(ma, own)
    keep[(ma, own)] = A
    srt = A.ret.sort_values(ascending=False); k = max(1, int(round(len(A) * 0.05)))
    pk, av = capital(A)
    per_pos = A.groupby("pid").size()
    r = dict(rule=f"every +5%, max {ma if ma else 'unlimited'} add-ons | {'own -10% stop' if own else 'exit with position'}",
             n=len(A), positions=len(per_pos), max_in_one=int(per_pos.max()), avg=A.ret.mean(), core=srt.iloc[k:].mean(),
             med=A.ret.median(), win=(A.ret > 0).mean() * 100, pnl_L=A.pnl.sum() / 1e5, peak_extra_L=pk, avg_extra_L=av,
             roc=A.pnl.sum() / (A.days.clip(lower=1) * SIZE).sum() * 252 * 100,
             worst_pos_L=A.groupby("pid").pnl.sum().min() / 1e5, worst_month_L=A.groupby(A.exit_date.dt.to_period("M")).pnl.sum().min() / 1e5)
    for y in YEARS:
        a = A[A.year == y]; sa = a.ret.sort_values(ascending=False); ky = max(1, int(round(len(a) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"] = a.ret.mean(), sa.iloc[ky:].mean(), a.pnl.sum() / 1e5
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule"); G.to_csv(os.path.join(HERE, "stage8b_grid.csv"))
print("\nADD-ON LADDER, add-on legs only, 2022-07 -> 2026-12 (core = avg excl. best 5% of add-ons)")
print(G[["n", "positions", "max_in_one", "avg", "core", "med", "win", "pnl_L", "peak_extra_L", "avg_extra_L", "roc",
         "worst_pos_L", "worst_month_L"]].round(2).to_string())
print("\nBy year: avg % / core % / P&L Rs L")
print(G[[f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]].round(2).to_string())
for key in ((None, True), (4, True)):
    A = keep[key]
    print(f"\nBy add-on level ({'unlimited' if key[0] is None else key[0]} max, own stop): n / avg % / win % / P&L Rs L")
    print(A.groupby(A.level.clip(upper=10)).agg(n=("ret", "size"), avg=("ret", "mean"), win=("ret", lambda x: (x > 0).mean() * 100),
                                                 pnl_L=("pnl", lambda x: x.sum() / 1e5)).round(2).to_string())
