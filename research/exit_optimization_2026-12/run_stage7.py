"""Stage 7: per-stock kill switch. After n LOSING trades in a row in a stock,
switch the stock off. Back on: never / after 90, 180 or 365 calendar days /
after a paper trade on its fires (tracked while off) would have WON.
Live ratchet exit, Rs 10L budget, 2022-07 -> 2026-12.
Run: python run_stage7.py -> results_stage7.txt, stage7_grid.csv"""
import os, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 260); pd.set_option("display.max_colwidth", 60)
START, SIZE, CAP = "2022-07-01", 20000.0, 50
D.TRADE_SIZE = SIZE
STOCKS = load_stocks()
YEARS = [2022, 2023, 2024, 2025, 2026]
WF = [2023, 2024, 2025, 2026]
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)


def evaluate(kill):
    T = book(STOCKS, RATCHET, START, CAP, SIZE, kill=kill)
    m = metrics(T)
    T["stopped"] = T.reason.isin(["stop", "catastrophe"]) & (T.ret < 0)
    srt = T.sort_values("ret", ascending=False); k = max(1, int(round(len(T) * 0.05)))
    r = dict(n=m["n"], stop_pct=T.stopped.mean() * 100, lose_pct=(T.ret <= 0).mean() * 100, avg=m["avg"],
             core=srt.ret.iloc[k:].mean(), med=m["med"], pnl_L=m["pnl_L"], roc=m["roc"],
             switch_offs=T.attrs["switch_offs"], fires_blocked=T.attrs["fires_blocked"],
             paper=T.attrs["paper_trades"], off_at_end=T.attrs["off_at_end"])
    for y in YEARS:
        t = T[T.year == y].sort_values("ret", ascending=False); ky = max(1, int(round(len(t) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"], r[f"stop{y}"], r[f"lose{y}"] = (
            t.ret.mean(), t.ret.iloc[ky:].mean(), t.pnl.sum() / 1e5, t.stopped.mean() * 100, (t.ret <= 0).mean() * 100)
    for y in WF:
        t = T[T.exit_date < pd.Timestamp(f"{y}-01-01")].sort_values("ret", ascending=False)
        ky = max(1, int(round(len(t) * 0.05)))
        r[f"tr_avg{y}"], r[f"tr_core{y}"], r[f"tr_pnl{y}"] = t.ret.mean(), t.ret.iloc[ky:].mean(), t.pnl.sum()
    return r, T


rows = []
r, T0 = evaluate(None); rows.append(dict(rule="LIVE ratchet, no kill switch", **r))
MODES = {"forever": ("forever", None), "90 days": ("days", 90), "180 days": ("days", 180),
         "365 days": ("days", 365), "paper winner": ("shadow", None)}
for n, mo in itertools.product((2, 3, 4, 5), MODES):
    r, _ = evaluate((n,) + MODES[mo])
    rows.append(dict(rule=f"{n} losses in a row -> off, back on: {mo}", n_loss=n, mode=mo, **r))
G = pd.DataFrame(rows).set_index("rule"); G.to_csv(os.path.join(HERE, "stage7_grid.csv"))
B, GR = G.iloc[0], G.iloc[1:]

# how often do losing streaks happen without a kill switch?
T0 = T0.sort_values(["universe", "stock", "entry_date"])
streaks = []
for _, g in T0.groupby(["universe", "stock"]):
    run = 0
    for x in g.ret:
        if x <= 0:
            run += 1
        else:
            if run: streaks.append(run)
            run = 0
    if run: streaks.append(run)
S = pd.Series(streaks)
print("Without a kill switch: losing streaks per stock (length: count):", S.value_counts().sort_index().to_dict())
# after k losses in a row, what did the NEXT trade in that stock do?
nxt = []
for _, g in T0.groupby(["universe", "stock"]):
    run = 0
    for x in g.ret:
        nxt.append(dict(prior=min(run, 5), ret=x))
        run = run + 1 if x <= 0 else 0
N = pd.DataFrame(nxt)
print("Next trade in a stock, by how many losses in a row came just before it:")
print(N.groupby("prior").agg(n=("ret", "size"), avg=("ret", "mean"), win=("ret", lambda x: (x > 0).mean() * 100)).round(2).to_string())

show = ["n", "stop_pct", "lose_pct", "avg", "core", "med", "pnl_L", "roc", "switch_offs", "fires_blocked", "paper", "off_at_end"]
print("\nRs 10L budget, 2022-07 -> 2026-12 (core = avg excl. best 5% of trades)")
print(G[show].round(2).to_string())
print("\nBy year: avg / core / P&L (Rs L) / losing %")
print(G[[f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS]].round(2).to_string())
print(G[[f"pnl{y}" for y in YEARS] + [f"lose{y}" for y in YEARS]].round(2).to_string())
print("\nWalk-forward (each year pick the kill-switch setting, or none, best on trades closed before it):")
for crit in ("tr_avg", "tr_core", "tr_pnl"):
    out = []
    for y in WF:
        b = G[f"{crit}{y}"].idxmax()
        out.append(dict(year=y, picked=b, t_avg=G.loc[b, f"avg{y}"], t_core=G.loc[b, f"core{y}"], t_pnl=G.loc[b, f"pnl{y}"],
                        b_avg=B[f"avg{y}"], b_core=B[f"core{y}"], b_pnl=B[f"pnl{y}"]))
    W = pd.DataFrame(out).set_index("year")
    print(f"\n-- by {crit} --"); print(W.round(2).to_string())
    print(f"   picked: avg {W.t_avg.mean():.2f} core {W.t_core.mean():.2f} P&L {W.t_pnl.sum():.2f}L | "
          f"no switch: avg {W.b_avg.mean():.2f} core {W.b_core.mean():.2f} P&L {W.b_pnl.sum():.2f}L")
