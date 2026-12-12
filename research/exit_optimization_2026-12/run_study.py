"""Exit optimisation study. Run: python run_study.py  (~10 min)
Writes results.txt-style output to stdout, scenario table to scenarios.csv."""
import os, sys, pickle
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 230); pd.set_option("display.max_rows", 200)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
D.EXIT_MODE = "legacy"   # stage 1 validates the lab against the engine's pre-ratchet exit
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
BASE = Exit()                                   # = the dry run's current exit

# ── 0. validation against the live engine ─────────────────────────────────
print("=== 0. Validation: lab vs dryrun_update.run_book, current exit ===")
for cap in (None, CAP):
    eng, _, _, _ = D.run_book(STOCKS, start_date=START, max_open=cap)
    E = pd.DataFrame(eng)
    L = book(STOCKS, BASE, START, cap, SIZE)
    print(f"cap={cap}: engine n={len(E)} avg={E.ret_pct.mean():.4f}  |  lab n={len(L)} avg={L.ret.mean():.4f}")

# ── 1. scenario grid (uncapped: every fire, judged trade by trade) ─────────
S = {}
S["CURRENT: -10 stop, arm +7, trail 1.5xATR, 30d"] = BASE
for a in (5, 10, 15):
    S[f"arm +{a}%"] = replace(BASE, arm=("pct", a))
for k in (1.0, 2.0, 2.5, 3.0):
    S[f"trail {k}xATR"] = replace(BASE, trail=("atr", k))
for k in (1.0, 2.0):
    S[f"arm {k}xATR, trail 1.5xATR"] = replace(BASE, arm=("atr", k))
    S[f"arm {k}xATR, trail 2xATR"] = replace(BASE, arm=("atr", k), trail=("atr", 2.0))
S["arm +10, trail 2xATR"] = replace(BASE, arm=("pct", 10), trail=("atr", 2.0))
S["arm +15, trail 3xATR"] = replace(BASE, arm=("pct", 15), trail=("atr", 3.0))
for h in (15, 20, 45, 60):
    S[f"hold {h}d"] = replace(BASE, hold=h)
S["hold 45d, trail 2xATR"] = replace(BASE, hold=45, trail=("atr", 2.0))
S["hold 60d, arm +10, trail 2xATR"] = replace(BASE, hold=60, arm=("pct", 10), trail=("atr", 2.0))
for b in ((5, 0), (7, 0), (7, 1), (10, 2)):
    S[f"breakeven at +{b[0]} (lock +{b[1]})"] = replace(BASE, breakeven=b)
S["trail on CLOSE 1.5xATR"] = replace(BASE, on_close=True)
S["trail on CLOSE 2xATR"] = replace(BASE, on_close=True, trail=("atr", 2.0))
for t in (7, 10, 15, 20):
    S[f"take profit +{t}% (no trail)"] = replace(BASE, arm=None, trail=None, target=("pct", t))
S["take profit 2xATR (no trail)"] = replace(BASE, arm=None, trail=None, target=("atr", 2.0))
S["take profit 3xATR (no trail)"] = replace(BASE, arm=None, trail=None, target=("atr", 3.0))
S["half at +7, rest trail 1.5xATR"] = replace(BASE, partial=(0.5, ("pct", 7)))
S["half at +10, rest trail 2xATR"] = replace(BASE, partial=(0.5, ("pct", 10)), trail=("atr", 2.0))
S["exit at MA10 reversion"] = replace(BASE, ma_exit="ma10")
S["exit at MA20 reversion"] = replace(BASE, ma_exit="ma20")
S["stale: out day 5 if < -3%"] = replace(BASE, stale=(5, -3))
S["stale: out day 10 if < 0%"] = replace(BASE, stale=(10, 0))
S["stale: out day 15 if < +2%"] = replace(BASE, stale=(15, 2))
S["time only: hold 30d, -10 stop"] = replace(BASE, arm=None, trail=None)
# stop variants (the -10% stop is the user's standing choice; tested for information)
for sp in (7, 15, 20, 25):
    S[f"[stop] -{sp}%"] = replace(BASE, stop=("pct", sp))
S["[stop] 2xATR"] = replace(BASE, stop=("atr", 2.0))
S["[stop] 3xATR"] = replace(BASE, stop=("atr", 3.0))
S["[stop] none"] = replace(BASE, stop=None)

RES, rows = {}, []
for name, P in S.items():
    T = book(STOCKS, P, START, None, SIZE)
    RES[name] = T
    m = metrics(T)
    r = dict(scenario=name, **m)
    r.update({f"y{y}": T[T.year == y].ret.mean() for y in YEARS})
    r.update({f"{g}": T[T.signal == g].ret.mean() for g in ("MOM", "REV", "REBOUND")})
    rows.append(r)
G = pd.DataFrame(rows).set_index("scenario").round(2)
G.to_csv(os.path.join(HERE, "scenarios.csv"))
print("\n=== 1. All scenarios, every fire taken (no budget), 2022-07 -> 2026-12 ===")
print("avg/med = net % per trade; roc = P&L per rupee-year actually in positions; y20xx = avg net % by entry year")
print(G.sort_values("avg", ascending=False).to_string())

# ── 2. walk-forward: pick the best scenario on PAST years only ─────────────
def wf(results, metric, signal=None):
    picks, out = [], []
    for y in YEARS[1:]:
        def score(T):
            t = T[(T.exit_date < pd.Timestamp(f"{y}-01-01"))]
            if signal: t = t[t.signal == signal]
            m = metrics(t)
            return m.get(metric, -1e9) if m["n"] >= 30 else -1e9
        best = max(results, key=lambda k: score(results[k]))
        t = results[best]; t = t[t.year == y]
        if signal: t = t[t.signal == signal]
        cur = RES[list(S)[0]]; cur = cur[cur.year == y]
        if signal: cur = cur[cur.signal == signal]
        out.append(dict(year=y, picked=best, picked_avg=t.ret.mean(), current_avg=cur.ret.mean(),
                        picked_roc=metrics(t).get("roc"), current_roc=metrics(cur).get("roc")))
    return pd.DataFrame(out).set_index("year").round(2)

main = {k: v for k, v in RES.items() if not k.startswith("[stop]")}
print("\n=== 2. Walk-forward: each year, pick the scenario that was best on PRIOR years (stop fixed at -10%) ===")
for metric in ("avg", "roc"):
    print(f"\n-- picking by {metric} --"); print(wf(main, metric).to_string())
print("\n=== 2b. Same, separately per signal (picking by avg) ===")
for g in ("MOM", "REV", "REBOUND"):
    print(f"\n-- {g} --"); print(wf(main, "avg", g).to_string())

# per-signal leaderboard on the selection years 2022-2025 vs 2026 holdout
print("\n=== 2c. Per-signal leaderboards (top 6 by avg on 2022-25, with 2026 holdout) ===")
for g in ("MOM", "REV", "REBOUND"):
    lb = []
    for k, T in main.items():
        a = T[(T.signal == g) & (T.year <= 2025)]; b = T[(T.signal == g) & (T.year == 2026)]
        lb.append(dict(scenario=k, sel_avg=a.ret.mean(), sel_roc=metrics(a).get("roc"), sel_hold=a.days.mean(),
                       h26_avg=b.ret.mean(), h26_roc=metrics(b).get("roc"), n26=len(b)))
    lb = pd.DataFrame(lb).set_index("scenario").round(2).sort_values("sel_avg", ascending=False)
    cur = lb.loc[list(S)[0]]
    print(f"\n-- {g} (CURRENT: sel {cur.sel_avg} / 2026 {cur.h26_avg}) --"); print(lb.head(6).to_string())

with open(os.path.join(HERE, "scenario_trades.pkl"), "wb") as f:
    pickle.dump(RES, f)
