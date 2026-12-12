"""Exit-rule alternatives + fair benchmarks, on the dry run's current model
(realistic fills, charges, Rs10k, no cap, split artifacts quarantined).

Exit variants keep the -10% hard stop and 30-day timeout fixed (user's
decision) and vary only the SUCCESS exit. Variants are compared on
2022-2025 entries (selection) and 2026 entries (holdout: not looked at when
choosing).

Benchmarks for the 2026 book:
  a) matched index: each trade's Rs10k put in the universe's equal-weight
     index for exactly the same days (entry close -> exit) instead
  b) random entry: same stocks, same exit rule, same charges, random days
     -> isolates the value of the SIGNAL's timing from the exit rule

Run from anywhere: python exits_and_benchmark.py  (~3 min)"""
import os, sys, warnings
warnings.filterwarnings("ignore")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(REPO)
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "dryrun"))
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 220)
D.TRADE_SIZE, D.MAX_OPEN_POSITIONS = 10000.0, None
D.COMBINED_REBOUND = True    # engine default changed after this study ran (exits set per variant)
D.EXIT_MODE = "legacy"        # engine default changed after this study ran
c_st, _ = D.collect_combined()
s_st, _ = D.collect_smallcap()
STOCKS = c_st + s_st
print("quarantined split artifacts:", [(a["stock"], a["date"], a["ratio"]) for a in D.ARTIFACTS])


def run(arm=7.0, mode="fixed", trail=2.0, mult=1.0, start="2022-01-01"):
    D.ARM_PCT, D.TRAIL_MODE, D.TRAIL_PCT, D.TRAIL_ATR_MULT = arm, mode, trail, mult
    closed, _, _, _ = D.run_book(STOCKS, start_date=start, max_open=None, priority="signal")
    T = pd.DataFrame(closed); T["year"] = T.entry_date.dt.year
    return T


def summ(T):
    cap_days = (T.exit_day * D.TRADE_SIZE).sum()                  # rupee-trading-days tied up
    return dict(n=len(T), avg=T.ret_pct.mean(), win=(T.ret_pct > 0).mean() * 100,
                hold=T.exit_day.mean(), pnl_k=T.pnl_rs.sum() / 1e3,
                # P&L per rupee per year actually tied up in positions
                ret_on_cap_yr=T.pnl_rs.sum() / cap_days * 252 * 100)


VARIANTS = [("CURRENT: arm +7%, trail 2%", dict())]
VARIANTS += [(f"arm +7%, trail {t}%", dict(trail=t)) for t in (3, 4, 5, 7, 10)]
VARIANTS += [(f"arm +5%, trail {t}%", dict(arm=5.0, trail=t)) for t in (3, 5)]
VARIANTS += [(f"arm +10%, trail {t}%", dict(arm=10.0, trail=t)) for t in (3, 5)]
VARIANTS += [(f"arm +7%, trail {m}x ATR (min 2%)", dict(mode="atr", mult=m)) for m in (0.75, 1.0, 1.5, 2.0)]
VARIANTS += [("arm +7%, then ride to day 30 (no trail)", dict(trail=99.0))]

print("\n=== 1. Success-exit variants (−10% stop and 30-day cap unchanged) ===")
rows, kept = [], {}
for name, kw in VARIANTS:
    T = run(**kw); kept[name] = T
    sel, hold = T[T.year <= 2025], T[T.year == 2026]
    r = dict(variant=name)
    r.update({f"sel_{k}": v for k, v in summ(sel).items() if k in ("avg", "win", "hold", "pnl_k", "ret_on_cap_yr")})
    r.update({f"26_{k}": v for k, v in summ(hold).items() if k in ("avg", "pnl_k", "ret_on_cap_yr")})
    for u in ("combined", "smallcap"):
        r[f"26_{u[:4]}_avg"] = hold[hold.universe == u].ret_pct.mean()
    r.update({f"y{y}": T[T.year == y].ret_pct.mean() for y in range(2022, 2027)})
    rows.append(r)
V = pd.DataFrame(rows).set_index("variant").round(2)
print("Selection period 2022-2025 | holdout 2026 (avg = net % per trade, pnl in Rs '000 at Rs10k/trade,"
      " ret_on_cap_yr = P&L per rupee-year actually in positions)")
print(V[[c for c in V.columns if c.startswith(("sel_", "26_"))]].to_string())
print("\nAvg net % per trade by entry year:")
print(V[[c for c in V.columns if c.startswith("y")]].to_string())
V.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "exit_variants.csv"))

print("\n=== 2. Per signal, 2026 holdout: current vs best candidates ===")
for name in ["CURRENT: arm +7%, trail 2%", "arm +7%, trail 5%", "arm +7%, trail 1.0x ATR (min 2%)",
             "arm +7%, trail 1.5x ATR (min 2%)"]:
    T = kept[name]; h = T[T.year == 2026]
    print(name, h.groupby(["universe", "signal"]).ret_pct.mean().round(2).to_dict())

# ── 3. Benchmarks for the 2026 book (current exit) ─────────────────────────
print("\n=== 3. Fair benchmarks, 2026 entries, CURRENT exit ===")
T = run(start="2026-01-01")
by = {(s["universe"], s["name"]): s for s in STOCKS}
tainted = {(a["universe"], a["stock"]) for a in D.ARTIFACTS}
idx = {}
for u in ("combined", "smallcap"):
    px = pd.DataFrame({s["name"]: pd.Series(s["c"], index=pd.DatetimeIndex(s["dates"]))
                       for s in STOCKS if s["universe"] == u and (u, s["name"]) not in tainted})
    px = px[~px.index.duplicated()].sort_index()
    idx[u] = (1 + px.pct_change(fill_method=None).mean(axis=1).fillna(0)).cumprod()

def idx_ret(u, a, b):
    s = idx[u]
    return (s.asof(b) / s.asof(a) - 1) * 100

T["idx_ret"] = [idx_ret(t.universe, t.entry_date, t.exit_date) for t in T.itertuples()]
T["idx_net"] = T.idx_ret - (T.gross_ret_pct - T.ret_pct)          # same charges
T["alpha"] = T.ret_pct - T.idx_net

rng = np.random.default_rng(0)
rand = []
for t in T.itertuples():
    s = by[(t.universe, t.stock)]
    ok = np.where((s["dates"] >= np.datetime64("2026-01-01")) &
                  (np.arange(len(s["c"])) < len(s["c"]) - D.MAX_HOLD - 1))[0]
    if not len(ok): continue
    vals = []
    for i in rng.choice(ok, size=min(20, len(ok)), replace=False):
        res = D.simulate_live(s["o"], s["h"], s["l"], s["c"], s["dates"], i, s["c"][i])
        if res["status"] != "closed": continue
        sv = D.TRADE_SIZE * res["exit_price"] / s["c"][i]
        vals.append((sv - D.TRADE_SIZE - D.charges_rs(D.TRADE_SIZE, sv)) / D.TRADE_SIZE * 100)
    if vals: rand.append(dict(universe=t.universe, signal=t.signal, rand=np.mean(vals), real=t.ret_pct))
R = pd.DataFrame(rand)

out = []
for u in ("combined", "smallcap", "all"):
    d = T if u == "all" else T[T.universe == u]; r = R if u == "all" else R[R.universe == u]
    out.append(dict(book=u, trades=len(d), strategy_avg=d.ret_pct.mean(),
                    matched_index_avg=d.idx_net.mean(), alpha_per_trade=d.alpha.mean(),
                    alpha_hit_rate=(d.alpha > 0).mean() * 100,
                    random_entry_avg=r.rand.mean(), signal_edge=r.real.mean() - r.rand.mean()))
print(pd.DataFrame(out).set_index("book").round(2).to_string())
print("\nBy signal (alpha per trade vs matched index; edge vs random entry):")
T2 = T.merge(R.groupby(["universe", "signal"]).rand.mean().rename("rand_avg"), left_on=["universe", "signal"], right_index=True)
print(T2.groupby(["universe", "signal"]).agg(n=("ret_pct", "size"), strat=("ret_pct", "mean"),
      index=("idx_net", "mean"), alpha=("alpha", "mean"), random=("rand_avg", "first")).round(2).to_string())
