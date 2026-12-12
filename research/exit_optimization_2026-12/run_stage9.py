"""Stage 9: don't sell a still-rising winner at day 60. At an ARMED trade's
60-day limit, if it is 'still rising', switch to a trailing stop 10% below the
highest close (checked on the close, +9% lock kept, no time limit). Tested
conditions: always / close > 20-day avg / close > close 10 days earlier /
close within 5% of the peak. Judged on the whole system: main book (Rs 10L
budget) + add-on ladder (from +20%, every +5%, Rs 15L pot), Jul 2022 -> Dec 2026.
Run: python run_stage9.py -> results_stage9.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, sim, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE, CAP, POT = "2022-07-01", 20000.0, 50, 1500000
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
BY = {(s["universe"], s["name"]): s for s in STOCKS}
YEARS = [2022, 2023, 2024, 2025, 2026]
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)
VARIANTS = {"LIVE: sell at day 60": RATCHET}
for cond, lab in (("always", "always"), ("ma20", "close > 20-day avg"), ("up10", "close > 10 days ago"),
                  ("near_peak", "within 5% of peak")):
    VARIANTS[f"day 60: if {lab} -> 10% trail"] = replace(RATCHET, extend=(10.0, cond))


def net(ratio):
    sv = SIZE * ratio
    return (sv - SIZE - D.charges_rs(SIZE, sv)) / SIZE * 100


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return x[k:].mean() if len(x) > k else np.nan


def run(P):
    T = book(STOCKS, P, START, CAP, SIZE)
    ev = []
    for t in T.itertuples():
        s = BY[(t.universe, t.stock)]; c = s["c"]
        e = int(np.searchsorted(s["dates"], np.datetime64(t.entry_date)))
        jx, px, _ = sim(s, e, P)
        level = 4
        for j in range(e + 1, jx):
            while c[j] >= c[e] * (1 + 0.05 * level):
                ev.append((pd.Timestamp(s["dates"][j]), level, s["name"], pd.Timestamp(s["dates"][jx]),
                           net(px / c[j]), pd.Timestamp(s["dates"][j]).year))
                level += 1
    ev.sort(key=lambda x: (x[0], x[1], x[2]))
    slots, act, A = int(POT // SIZE), [], []
    for bd, lv, nm, xd, r, y in ev:
        act = [x for x in act if x > bd]
        if len(act) >= slots:
            continue
        act.append(xd); A.append(dict(ret=r, pnl=r / 100 * SIZE, year=y, days=(xd - bd).days))
    return T, pd.DataFrame(A)


rows = []
for name, P in VARIANTS.items():
    T, A = run(P)
    m = metrics(T)
    long_ = T[T.days > 60]
    r = dict(rule=name, n=m["n"], avg=m["avg"], core=core(T.ret), win=m["win"], hold=m["hold"], pnl_L=m["pnl_L"],
             n_past60=len(long_), avg_past60=long_.ret.mean() if len(long_) else np.nan,
             max_days=int(T.days.max()), roc=m["roc"],
             a_n=len(A), a_avg=A.ret.mean(), a_core=core(A.ret), a_pnl_L=A.pnl.sum() / 1e5)
    r["total_L"] = r["pnl_L"] + r["a_pnl_L"]
    for y in YEARS:
        t, a = T[T.year == y], A[A.year == y]
        r[f"main{y}"], r[f"add{y}"] = t.pnl.sum() / 1e5, a.pnl.sum() / 1e5
        r[f"tot{y}"] = r[f"main{y}"] + r[f"add{y}"]
        r[f"core{y}"] = core(t.ret)
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule")
print("MAIN BOOK (Rs 10L budget): n, avg %, core % (excl. best 5%), win %, avg hold (trading days), P&L Rs L,"
      " trades held past day 60 and their avg %, longest hold")
print(G[["n", "avg", "core", "win", "hold", "pnl_L", "n_past60", "avg_past60", "max_days", "roc"]].round(2).to_string())
print("\nADD-ON LADDER (from +20%, every +5%, Rs 15L pot) and SYSTEM TOTAL (Rs L)")
print(G[["a_n", "a_avg", "a_core", "a_pnl_L", "total_L"]].round(2).to_string())
print("\nBy year: system total P&L (Rs L) / main-book core %")
print(G[[f"tot{y}" for y in YEARS] + [f"core{y}" for y in YEARS]].round(2).to_string())
