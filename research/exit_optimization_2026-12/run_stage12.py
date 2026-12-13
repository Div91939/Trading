"""Stage 12: fewer stop-outs via CONFIRMATION ENTRIES. The exit is the live
one (ratchet, 10% trail after day 60 for winners). The fire is moved to the
day the entry condition is met (entry at that day's close); if not met in the
window, the fire is skipped.
  next-day up       : next day closes above the fire-day close
  next-day breakout : next day closes above the fire-day high
  breakout <= 3d    : first close above the fire-day high within 3 days
  dip <= 3d         : first close at least 3% below the fire-day close within 3 days
Judged on the main book (Rs 10L) + add-on ladder (+20% then every +5%, Rs 15L pot).
Run: python run_stage12.py -> results_stage12.txt"""
import os, sys, copy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, sim, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE, CAP, POT = "2022-07-01", 20000.0, 50, 1500000
D.TRADE_SIZE = SIZE
BASE_STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
LIVE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
               trail=("atr", 3.0), hold_armed=60, extend=(10.0, "always"))


def shifted(rule):
    out = []
    for s0 in BASE_STOCKS:
        s = dict(s0); c, h = s["c"], s["h"]; n = len(c)
        f2 = [None] * n
        for i, sig in enumerate(s0["fired"]):
            if sig is None:
                continue
            j = None
            if rule == "same day":
                j = i
            elif rule == "next-day up":
                j = i + 1 if i + 1 < n and c[i + 1] > c[i] else None
            elif rule == "next-day breakout":
                j = i + 1 if i + 1 < n and c[i + 1] > h[i] else None
            elif rule == "breakout <= 3d":
                j = next((k for k in range(i + 1, min(n, i + 4)) if c[k] > h[i]), None)
            elif rule == "dip <= 3d":
                j = next((k for k in range(i + 1, min(n, i + 4)) if c[k] <= c[i] * 0.97), None)
            if j is not None and f2[j] is None:
                f2[j] = sig
        s["fired"] = f2
        out.append(s)
    return out


def net(ratio):
    sv = SIZE * ratio
    return (sv - SIZE - D.charges_rs(SIZE, sv)) / SIZE * 100


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return x[k:].mean() if len(x) > k else np.nan


rows = []
for rule in ("same day", "next-day up", "next-day breakout", "breakout <= 3d", "dip <= 3d"):
    ST = shifted(rule)
    BY = {(s["universe"], s["name"]): s for s in ST}
    T = book(ST, LIVE, START, CAP, SIZE)
    T["stopped"] = T.reason.isin(["stop", "catastrophe"]) & (T.ret < 0)
    ev = []
    for t in T.itertuples():
        s = BY[(t.universe, t.stock)]; c = s["c"]
        e = int(np.searchsorted(s["dates"], np.datetime64(t.entry_date)))
        jx, px, _ = sim(s, e, LIVE)
        level = 4
        for j in range(e + 1, jx):
            while c[j] >= c[e] * (1 + 0.05 * level):
                ev.append((pd.Timestamp(s["dates"][j]), level, s["name"], pd.Timestamp(s["dates"][jx]), net(px / c[j])))
                level += 1
    ev.sort(key=lambda x: (x[0], x[1], x[2]))
    act, A = [], []
    for bd, lv, nm, xd, r in ev:
        act = [x for x in act if x > bd]
        if len(act) >= POT // SIZE:
            continue
        act.append(xd); A.append(dict(ret=r, pnl=r / 100 * SIZE, year=bd.year))
    A = pd.DataFrame(A)
    m = metrics(T)
    r = dict(rule=rule, fires=sum(f is not None for s in ST for f in s["fired"]), n=m["n"],
             stopped=T.stopped.mean() * 100, n_stopped=int(T.stopped.sum()), lose=(T.ret <= 0).mean() * 100,
             avg=m["avg"], core=core(T.ret), main_L=m["pnl_L"], stop_loss_L=T[T.stopped].pnl.sum() / 1e5,
             add_L=A.pnl.sum() / 1e5, add_avg=A.ret.mean())
    r["system_L"] = r["main_L"] + r["add_L"]
    for y in YEARS:
        t = T[T.year == y]
        r[f"stop{y}"] = t.stopped.mean() * 100
        r[f"sys{y}"] = (t.pnl.sum() + A[A.year == y].pnl.sum()) / 1e5
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule")
print("Live exit, Rs 10L main budget + Rs 15L add-on pot, Jul 2022 -> Dec 2026 (closed trades). Rs L = lakh")
print(G[["fires", "n", "n_stopped", "stopped", "lose", "avg", "core", "main_L", "stop_loss_L", "add_avg", "add_L", "system_L"]].round(2).to_string())
print("\nStop-out % by entry year / system P&L by year (Rs L)")
print(G[[f"stop{y}" for y in YEARS] + [f"sys{y}" for y in YEARS]].round(2).to_string())
