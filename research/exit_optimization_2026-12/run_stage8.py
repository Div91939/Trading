"""Stage 8: ADD TO WINNERS. The live system (ratchet exit, Rs 20k/trade, Rs 10L
budget, MOM first) is run unchanged. When an open position CLOSES at or above
+X% (optionally only if within 10 trading days of entry), a second Rs 20k is
bought at that close, once per position, from SEPARATE capital (outside the
10L budget). The add-on exits:
  (a) with the original position (same day, same price), or
  (b) the same, but with its own -10% stop on its buy price (checked on close;
      a lower-circuit-locked day can't sell, exit at the next unlocked open).
Reports the add-on legs on their own: count, avg, core, win %, P&L by year,
peak and average extra capital, and return on that extra capital.
Run: python run_stage8.py -> results_stage8.txt, stage8_grid.csv"""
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
WF = [2023, 2024, 2025, 2026]
RATCHET = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
                  trail=("atr", 3.0), hold_armed=60)

T = book(STOCKS, RATCHET, START, CAP, SIZE)
POS = []
for t in T.itertuples():
    s = BY[(t.universe, t.stock)]
    e = int(np.searchsorted(s["dates"], np.datetime64(t.entry_date)))
    j, px, why = sim(s, e, RATCHET)
    POS.append((s, e, j, px, t.ret))
base_pnl = T.pnl.sum() / 1e5
print(f"Main book (unchanged): {len(T)} trades, avg {T.ret.mean():.2f}%, P&L Rs {base_pnl:.2f}L")


def net(buy, sell_px_ratio):
    sv = SIZE * sell_px_ratio
    return (sv - SIZE - D.charges_rs(SIZE, sv)) / SIZE * 100


def addons(X, within, own_stop):
    rows = []
    for s, e, jx, px, main_ret in POS:
        c, o = s["c"], s["o"]
        entry = c[e]
        trig = next((j for j in range(e + 1, jx) if c[j] >= entry * (1 + X / 100)
                     and (within is None or j - e <= within)), None)
        if trig is None:
            continue
        buy = c[trig]
        xj, xp = jx, px
        if own_stop:
            pending = False
            for k in range(trig + 1, jx + 1):
                locked = D._locked_down(o, s["h"], s["l"], c, k)
                if pending:
                    if locked:
                        continue
                    xj, xp = k, o[k]; break
                if c[k] <= buy * 0.90 and k < jx:
                    if locked:
                        pending = True; continue
                    xj, xp = k, c[k]; break
            else:
                if pending:            # still locked at the position's exit: assume position's exit
                    xj, xp = jx, px
        r = net(buy, xp / buy)
        rows.append(dict(stock=s["name"], buy_date=pd.Timestamp(s["dates"][trig]), exit_date=pd.Timestamp(s["dates"][xj]),
                         days=xj - trig, ret=r, pnl=r / 100 * SIZE, main_ret=main_ret,
                         year=pd.Timestamp(s["dates"][trig]).year))
    return pd.DataFrame(rows)


def capital(A):
    if not len(A):
        return 0.0, 0.0
    days = pd.date_range(A.buy_date.min(), A.exit_date.max(), freq="D")
    cnt = np.zeros(len(days))
    for b, x in zip(A.buy_date, A.exit_date):
        cnt[(days >= b) & (days < x)] += 1
    span = (pd.Timestamp("2026-12-11") - pd.Timestamp(START)).days
    return cnt.max() * SIZE / 1e5, cnt.sum() * SIZE / span / 1e5


rows = []
for X, within, own in itertools.product((5, 7, 10, 15, 20, 25), (None, 10), (False, True)):
    A = addons(X, within, own)
    srt = A.ret.sort_values(ascending=False); k = max(1, int(round(len(A) * 0.05)))
    peak_L, avg_L = capital(A)
    rupee_days = (A.days.clip(lower=1) * SIZE).sum()
    r = dict(rule=f"add at +{X}%{' within 10d' if within else ''} | {'own -10% stop' if own else 'exit with position'}",
             X=X, within=within or 0, own_stop=own, n=len(A), avg=A.ret.mean(), core=srt.iloc[k:].mean(),
             med=A.ret.median(), win=(A.ret > 0).mean() * 100, pnl_L=A.pnl.sum() / 1e5, peak_extra_L=peak_L,
             avg_extra_L=avg_L, roc=A.pnl.sum() / rupee_days * 252 * 100, hold=A.days.mean())
    for y in YEARS:
        a = A[A.year == y]; sa = a.ret.sort_values(ascending=False); ky = max(1, int(round(len(a) * 0.05)))
        r[f"avg{y}"], r[f"core{y}"], r[f"pnl{y}"] = a.ret.mean(), sa.iloc[ky:].mean(), a.pnl.sum() / 1e5
    for y in WF:
        a = A[A.exit_date < pd.Timestamp(f"{y}-01-01")]
        r[f"tr_pnl{y}"], r[f"tr_avg{y}"] = a.pnl.sum(), a.ret.mean()
    rows.append(r)
G = pd.DataFrame(rows).set_index("rule"); G.to_csv(os.path.join(HERE, "stage8_grid.csv"))
show = ["n", "avg", "core", "med", "win", "pnl_L", "peak_extra_L", "avg_extra_L", "roc", "hold"]
print("\nADD-ON LEGS ONLY (Rs 20k each, outside the 10L budget), 2022-07 -> 2026-12")
print("core = avg excl. best 5% of add-ons; peak/avg_extra_L = extra capital in add-ons (Rs lakh); roc = P&L per rupee-year in add-ons")
print(G[show].round(2).to_string())
print("\nBy year: avg % / core % / P&L Rs L")
print(G[[f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS] + [f"pnl{y}" for y in YEARS]].round(2).to_string())
print(f"\nFor reference, the main book: avg {T.ret.mean():.2f}%, P&L Rs {base_pnl:.2f}L, by year (Rs L):",
      {y: round(T[T.year == y].pnl.sum() / 1e5, 2) for y in YEARS})
print("\nWalk-forward (each year pick the add-on rule, or none, best by P&L on add-ons closed before it):")
out = []
for y in WF:
    b = G[f"tr_pnl{y}"].idxmax()
    pick = b if G.loc[b, f"tr_pnl{y}"] > 0 else None
    out.append(dict(year=y, picked=pick or "none", test_pnl=G.loc[b, f"pnl{y}"] if pick else 0.0,
                    test_avg=G.loc[b, f"avg{y}"] if pick else np.nan))
W = pd.DataFrame(out).set_index("year"); print(W.round(2).to_string())
print(f"   add-on P&L 2023-26 from blind picks: Rs {W.test_pnl.sum():.2f}L")
