"""Stage 13: DAY-2/3 REVIEW. At the close of day k (k = 2 or 3) every open trade
is re-evaluated; if it doesn't look worth keeping it is sold at that close.
Part A (every fire since 2022-07, no budget, live exit): for trades still open
at day k, facts known at that close vs  delta = (hold under live exit) - (sell
now). Quintile tables, year stability, and walk-forward rule choice: each test
year, the single rule 'sell if fact <=/>= threshold' (or 'sell if gain <= x AND
fact ...') with the best training sum of (sell - hold) is applied blind.
Part B: candidate rules through the whole system (main book Rs 10L + add-on
ladder, Rs 15L pot).
Run: python run_stage13.py -> results_stage13.txt"""
import os, sys, glob
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
from exit_lab import Exit, load_stocks, book, metrics, sim, trade, D, np, pd
from dataclasses import replace

pd.set_option("display.width", 250)
START, SIZE, CAP, POT = "2022-07-01", 20000.0, 50, 1500000
D.TRADE_SIZE = SIZE
ST = load_stocks()
BY = {(s["universe"], s["name"]): s for s in ST}
YEARS = [2022, 2023, 2024, 2025, 2026]
WF = [2023, 2024, 2025, 2026]
LIVE = replace(Exit(), on_close=True, cat_stop=("pct", 20), hold=45, arm=("pct", 15), breakeven=(15, 9),
               trail=("atr", 3.0), hold_armed=60, extend=(10.0, "always"))

paths = {}
for p in glob.glob(os.path.join(REPO, "Data", "*.csv")) + glob.glob(os.path.join(REPO, "Smallcap", "**", "*.csv"), recursive=True):
    paths.setdefault(os.path.splitext(os.path.basename(p))[0].lower(), p)
for s in ST:
    df = D._load_csv(paths[s["name"].lower()])
    m = pd.Series(df["Volume"].values.astype(float), index=df["Date"].values)
    s["v"] = m[~m.index.duplicated()].reindex(s["dates"]).values
IDX = {}
for u in ("combined", "smallcap"):
    R = pd.concat([pd.Series(s["c"], index=s["dates"]).pct_change() for s in ST if s["universe"] == u], axis=1)
    IDX[u] = (1 + R.mean(axis=1).fillna(0)).cumprod()
for s in ST:
    s["ix"] = IDX[s["universe"]].reindex(s["dates"]).values


def facts(s, e, j):
    c, h, l, v = s["c"], s["h"], s["l"], s["v"]
    vm = np.nanmean(v[max(0, e - 20):e])
    return dict(gain=(c[j] / c[e] - 1) * 100, best=(h[e + 1:j + 1].max() / c[e] - 1) * 100,
                worst=(l[e + 1:j + 1].min() / c[e] - 1) * 100,
                vs_mkt=((c[j] / c[e]) / (s["ix"][j] / s["ix"][e]) - 1) * 100,
                close_loc=(c[j] - l[j]) / (h[j] - l[j]) if h[j] > l[j] else 0.5,
                day_ret=(c[j] / c[j - 1] - 1) * 100,
                vol_x=np.nanmean(v[e + 1:j + 1]) / vm if vm and np.isfinite(vm) and vm > 0 else np.nan,
                vs_ma20=(c[j] / s["ma20"][j] - 1) * 100, atr=s["atr_pct"][e])


FEATS = ["gain", "best", "worst", "vs_mkt", "close_loc", "day_ret", "vol_x", "vs_ma20", "atr"]


def net(entry, px):
    sv = SIZE * px / entry
    return (sv - SIZE - D.charges_rs(SIZE, sv)) / SIZE * 100


RULES = {}
for K in (2, 3):
    rows = []
    for s in ST:
        i0 = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(START))))
        for e in range(max(252, i0), len(s["c"]) - K - 1):
            if s["fired"][e] is None or D._locked_up(s["o"], s["h"], s["l"], s["c"], e):
                continue
            r = sim(s, e, LIVE)
            if r is None or r[0] <= e + K:
                continue                                    # already exited by day K (or unresolved)
            j = e + K
            rows.append(dict(year=pd.Timestamp(s["dates"][e]).year, exit_date=pd.Timestamp(s["dates"][r[0]]),
                             hold=net(s["c"][e], r[1]), sell=net(s["c"][e], s["c"][j]),
                             stopped=(r[2] in ("stop", "catastrophe")) and r[1] < s["c"][e], **facts(s, e, j)))
    E = pd.DataFrame(rows); E["delta"] = E.hold - E.sell
    print(f"\n================ REVIEW AT DAY {K}: {len(E)} trades still open (every fire, no budget) ================")
    print(f"hold avg {E.hold.mean():.2f}% | sell-now avg {E.sell.mean():.2f}% | later stopped {E.stopped.mean() * 100:.1f}%")
    out_d, out_s = {}, {}
    for f in FEATS:
        x = E.dropna(subset=[f]); q = pd.qcut(x[f].rank(method="first"), 5, labels=False)
        out_d[f] = x.groupby(q).delta.mean().round(2).tolist()
        out_s[f] = (x.groupby(q).stopped.mean() * 100).round(0).tolist()
    print("hold minus sell-now (% points) by quintile Q1..Q5 (negative = selling would have been better):")
    print(pd.DataFrame(out_d, index=["Q1", "Q2", "Q3", "Q4", "Q5"]).T.to_string())
    print("later stopped-out % by quintile:")
    print(pd.DataFrame(out_s, index=["Q1", "Q2", "Q3", "Q4", "Q5"]).T.to_string())

    # candidate rules: sell if f <= t / f >= t, and sell if gain <= g AND f <= / >= t
    cands = []
    for f in FEATS:
        for qq in (0.05, 0.1, 0.15, 0.2, 0.3, 0.7, 0.8, 0.85, 0.9, 0.95):
            t = E[f].quantile(qq)
            cands.append((f"{f} <= {t:.2f}" if qq < 0.5 else f"{f} >= {t:.2f}",
                          (lambda d, f=f, t=t, lo=qq < 0.5: (d[f] <= t) if lo else (d[f] >= t))))
    for g in (-5, -3, -1, 0):
        for f in ("vs_mkt", "close_loc", "vs_ma20", "day_ret", "best"):
            for qq in (0.2, 0.3, 0.5):
                t = E[f].quantile(qq)
                cands.append((f"gain <= {g} AND {f} <= {t:.2f}",
                              (lambda d, g=g, f=f, t=t: (d.gain <= g) & (d[f] <= t))))
    print("\nWalk-forward: each test year the rule with the best training gain (sold trades: sell - hold) is applied blind")
    tot = dict(rule=0.0, hold=0.0, n=0, sold=0, stop_hold=0, stop_rule=0)
    picks = []
    for y in WF:
        tr = E[E.exit_date < pd.Timestamp(f"{y}-01-01")]; te = E[E.year == y]
        best = (None, 0.0, None)
        for name, fn in cands:
            m = fn(tr).fillna(False)
            if m.mean() < 0.03:
                continue
            g = (tr.sell[m] - tr.hold[m]).sum()
            if g > best[1]:
                best = (name, g, fn)
        if best[2] is None:
            mt = pd.Series(False, index=te.index); nm = "no review"
        else:
            mt = best[2](te).fillna(False); nm = best[0]
        picks.append(nm)
        res = np.where(mt, te.sell, te.hold)
        print(f"  {y}: '{nm}' -> sold {mt.mean() * 100:.0f}% of open trades; avg {res.mean():.2f}% vs hold-all {te.hold.mean():.2f}%; "
              f"later stop-outs {(te.stopped & ~mt).mean() * 100:.1f}% vs {te.stopped.mean() * 100:.1f}%")
        tot["rule"] += res.sum(); tot["hold"] += te.hold.sum(); tot["n"] += len(te)
    print(f"  pooled 2023-26: review {tot['rule'] / tot['n']:.2f}% vs hold-all {tot['hold'] / tot['n']:.2f}% per open trade")
    RULES[K] = picks

# ---------------- Part B: whole system ----------------
def system(P):
    T = book(ST, P, START, CAP, SIZE)
    T["stopped"] = T.reason.isin(["stop", "catastrophe"]) & (T.ret < 0)
    ev = []
    for t in T.itertuples():
        s = BY[(t.universe, t.stock)]; c = s["c"]
        e = int(np.searchsorted(s["dates"], np.datetime64(t.entry_date)))
        jx, px, _ = sim(s, e, P)
        level = 4
        for j in range(e + 1, jx):
            while c[j] >= c[e] * (1 + 0.05 * level):
                ev.append((pd.Timestamp(s["dates"][j]), level, s["name"], pd.Timestamp(s["dates"][jx]), net(c[j], px)))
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
    x = np.sort(T.ret.values)[::-1]; k = max(1, int(round(len(x) * 0.05)))
    r = dict(n=m["n"], stopped=T.stopped.mean() * 100, reviewed_out=int((T.reason == "review").sum()),
             review_avg=T[T.reason == "review"].ret.mean(), lose=(T.ret <= 0).mean() * 100, avg=m["avg"],
             core=x[k:].mean(), main_L=m["pnl_L"], add_L=A.pnl.sum() / 1e5)
    r["system_L"] = r["main_L"] + r["add_L"]
    for y in YEARS:
        r[f"sys{y}"] = (T[T.year == y].pnl.sum() + A[A.year == y].pnl.sum()) / 1e5
        r[f"stop{y}"] = T[T.year == y].stopped.mean() * 100
    return r


def rule_fn(K, expr):
    """Turn a rule string from Part A into fn(s, e, j)."""
    def fn(s, e, j, expr=expr):
        d = facts(s, e, j)
        ok = True
        for part in expr.split(" AND "):
            f, op, t = part.split(" ")
            v = d[f]; t = float(t)
            ok &= (v <= t) if op == "<=" else (v >= t)
        return bool(ok)
    return fn


print("\n================ PART B: whole system (main Rs 10L + add-ons Rs 15L pot), Jul 2022 -> Dec 2026 ================")
rows = [dict(rule="LIVE (no review)", **system(LIVE))]
seen = set()
for K, picks in RULES.items():
    for expr in picks:
        if expr == "no review" or (K, expr) in seen:
            continue
        seen.add((K, expr))
        rows.append(dict(rule=f"day {K}: sell if {expr}", **system(replace(LIVE, review=(K, rule_fn(K, expr))))))
for K, g in ((2, -5), (3, -5), (3, -3)):
    rows.append(dict(rule=f"day {K}: sell if gain <= {g} (price only)",
                     **system(replace(LIVE, review=(K, lambda s, e, j, g=g: s["c"][j] <= s["c"][e] * (1 + g / 100))))))
G = pd.DataFrame(rows).set_index("rule")
print(G[["n", "stopped", "reviewed_out", "review_avg", "lose", "avg", "core", "main_L", "add_L", "system_L"]].round(2).to_string())
print("\nBy entry year: stop-out % / system P&L (Rs L)")
print(G[[f"stop{y}" for y in YEARS] + [f"sys{y}" for y in YEARS]].round(2).to_string())
