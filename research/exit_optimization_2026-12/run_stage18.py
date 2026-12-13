"""Stage 18: conviction sizing by market regime (same trades, different stake).
Regime facts at the fire-day close (known at the 15:15 scan):
  breadth = % of universe stocks above their own 50-day MA
  fires   = number of REV/MOM signals firing across both universes that day
Tiers (cuts are quantiles of fires in EARLIER years only, refreshed each Jan):
  HIGH  = washed out: breadth <= its 20th pct, or fires >= its 80th pct
  LOW   = lone signal in an ordinary market: fires <= its 40th pct and breadth
          between its 20th and 80th pct
  NORMAL = everything else
Stake = Rs 20k x multiplier for the tier. The book counts RUPEES: at most Rs 10L
open; a fire that doesn't fit is skipped (MOM first, as live). Add-ons unchanged
(Rs 20k each, Rs 15L pot). Live exit, charges, realistic fills.
Walk-forward window: entries from 1 Jan 2023 (2022 only supplies thresholds).
Run: python run_stage18.py -> results_stage18.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
from collections import defaultdict
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 250)
out = [__doc__]; p = out.append
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss

# regime series
above, firecount = {}, defaultdict(int)
for s in ST:
    c = pd.Series(s["c"], index=pd.DatetimeIndex(s["dates"])); c = c[~c.index.duplicated()]
    above[(s["universe"], s["name"])] = (c > c.rolling(50).mean()).where(c.rolling(50).count() == 50)
    for i, sig in enumerate(s["fired"]):
        if sig is not None and i >= 252:
            firecount[pd.Timestamp(s["dates"][i])] += 1
breadth = pd.DataFrame(above).sort_index().mean(axis=1) * 100
fires = pd.Series(firecount).sort_index()

# per-fire regime + tier thresholds from earlier years
fire_rows = [(pd.Timestamp(d), breadth.get(pd.Timestamp(d), np.nan), n) for d, n in fires.items()]
FR = pd.DataFrame(fire_rows, columns=["date", "breadth", "fires"])
# quantiles over FIRES (one row per fire, so a busy day counts as many fires)
FRw = FR.loc[FR.index.repeat(FR.fires)]
CUTS = {}
for y in range(2023, 2027):
    tr = FRw[FRw.date.dt.year < y]
    CUTS[y] = dict(b20=tr.breadth.quantile(0.2), b80=tr.breadth.quantile(0.8),
                   f40=tr.fires.quantile(0.4), f80=tr.fires.quantile(0.8))
p("Walk-forward cuts (from earlier years' fires):")
p(pd.DataFrame(CUTS).T.round(2).to_string())


def tier(d):
    d = pd.Timestamp(d)
    k = CUTS[min(max(d.year, 2023), 2026)]
    b, f = breadth.get(d, np.nan), fires.get(d, 0)
    if (not np.isnan(b) and b <= k["b20"]) or f >= k["f80"]:
        return "HIGH"
    if f <= k["f40"] and not np.isnan(b) and k["b20"] < b < k["b80"]:
        return "LOW"
    return "NORMAL"


def run_book_rs(start, mult, cap_rs=D.MAX_CAPITAL_RS):
    """run_book with a rupee budget and tiered stakes (logic otherwise identical)."""
    start = pd.Timestamp(start)
    by_date = defaultdict(list)
    for s in ST:
        si = int(np.searchsorted(s["dates"], np.datetime64(start)))
        for i in range(max(252, si), len(s["c"])):
            if s["fired"][i] is not None:
                by_date[s["dates"][i]].append(dict(stock=s, i=i, signal=s["fired"][i], universe=s["universe"],
                                                   name=s["name"], ret5=0.0))
    closed, openp, busy, active = [], [], {}, []      # active: (exit_date|None, size)
    skipped = 0
    for d in sorted(by_date):
        active = [x for x in active if x[0] is None or x[0] > d]
        elig = [c for c in by_date[d] if not ((c["universe"], c["name"]) in busy and
                                              (busy[(c["universe"], c["name"])] is None or busy[(c["universe"], c["name"])] >= d))]
        t = tier(d)
        size = D.TRADE_SIZE * mult[t]
        for cand in D._rank(elig, "mom_first"):
            s, i = cand["stock"], cand["i"]
            if size <= 0:
                continue
            if sum(x[1] for x in active) + size > cap_rs + 1e-6:
                skipped += 1; continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                continue
            ep = s["c"][i]
            res = D._cut_at_split(s, i, D.simulate_live(s["o"], s["h"], s["l"], s["c"], s["dates"], i, ep,
                                                         trail_pct=D.trail_pct_for(s["atr_pct"][i])))
            key = (s["universe"], s["name"])
            base = dict(universe=s["universe"], stock=s["name"], signal=cand["signal"], tier=t, size=size,
                        fire_date=pd.Timestamp(d), entry_date=pd.Timestamp(s["dates"][i]), entry_price=ep)
            if res["status"] == "closed":
                sv = size * res["exit_price"] / ep; ch = D.charges_rs(size, sv); pnl = sv - size - ch
                closed.append(dict(base, exit_date=pd.Timestamp(res["exit_date"]), exit_day=res["exit_day"],
                                   exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                                   ret_pct=pnl / size * 100, pnl_rs=pnl))
                busy[key] = pd.Timestamp(res["exit_date"]).to_datetime64(); active.append((busy[key], size))
            else:
                mv = size * res["mark_price"] / ep; ch = D.charges_rs(size, mv)
                openp.append(dict(base, days_held=res["days_held"], unrealized_pnl_rs=mv - size - ch,
                                  unrealized_pct=(mv - size - ch) / size * 100))
                busy[key] = None; active.append((None, size))
    return closed, openp, skipped


STOPS = ("hard_stop_10pct", "backstop_20pct")
START = "2023-01-01"

# 1. does the regime pattern hold every year? (live stake, live book)
cl, op, _ = run_book_rs(START, dict(HIGH=1, NORMAL=1, LOW=1))
# sanity: equal stakes must match the engine's own slot book
ref, ref_o, _, _ = D.run_book(ST, start_date=START)
assert len(ref) == len(cl) and abs(sum(t["pnl_rs"] for t in ref) - sum(t["pnl_rs"] for t in cl)) < 1, "book mismatch"
T = pd.DataFrame(cl); T["year"] = T.entry_date.dt.year; T["stopped"] = T.exit_reason.isin(STOPS)
p("\n1. Live book (equal stakes), by tier and year: n / stopped % / avg net %")
g = T.groupby(["tier", "year"]).agg(n=("ret_pct", "size"), stopped=("stopped", "mean"), avg=("ret_pct", "mean"))
g["stopped"] *= 100
p(g.round(1).unstack("year").to_string())
p(T.groupby("tier").agg(n=("ret_pct", "size"), stopped=("stopped", "mean"), avg=("ret_pct", "mean"),
                        median=("ret_pct", "median")).assign(stopped=lambda d: d.stopped * 100).round(2).to_string())

# 2. sizing variants
VARIANTS = {
    "LIVE (all 1x)": dict(HIGH=1, NORMAL=1, LOW=1),
    "HIGH 1.5x": dict(HIGH=1.5, NORMAL=1, LOW=1),
    "HIGH 2x": dict(HIGH=2, NORMAL=1, LOW=1),
    "LOW 0.5x": dict(HIGH=1, NORMAL=1, LOW=0.5),
    "LOW skipped": dict(HIGH=1, NORMAL=1, LOW=0),
    "HIGH 1.5x, LOW 0.5x": dict(HIGH=1.5, NORMAL=1, LOW=0.5),
    "HIGH 2x, LOW 0.5x": dict(HIGH=2, NORMAL=1, LOW=0.5),
}
end = max(pd.Timestamp(s["dates"][-1]) for s in ST)
ndays = len(pd.bdate_range(START, end))
rows = []
for name, mult in VARIANTS.items():
    cl, op, sk = run_book_rs(START, mult)
    slot_like = [dict(t, ret_pct=t["ret_pct"]) for t in cl]
    ac, ao, _ = D.run_addons(ST, slot_like, op)
    main_L = (sum(t["pnl_rs"] for t in cl) + sum(t["unrealized_pnl_rs"] for t in op)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    cap_days = sum(t["size"] * t["exit_day"] for t in cl) + sum(t["size"] * t["days_held"] for t in op)
    avg_cap = cap_days / ndays
    yrs = ndays / 252
    m = np.array([t["ret_pct"] for t in cl])
    r = dict(trades=len(cl), skipped=sk, stopped=np.mean([t["exit_reason"] in STOPS for t in cl]) * 100,
             avg=m.mean(), stop_loss_L=sum(t["pnl_rs"] for t in cl if t["exit_reason"] in STOPS) / 1e5,
             avg_capital_L=avg_cap / 1e5, ret_on_cap_pa=main_L * 1e5 / avg_cap / yrs * 100,
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    for y in range(2023, 2027):
        r[f"main{y}"] = sum(t["pnl_rs"] for t in cl if t["entry_date"].year == y) / 1e5
    rows.append(dict(variant=name, **r))
G = pd.DataFrame(rows).set_index("variant")
p("\n2. Sizing variants, entries 1 Jan 2023 -> now. P&L Rs lakh incl. open positions. stop_loss_L = P&L of "
  "stopped trades; avg_capital_L = time-weighted capital in the main book; ret_on_cap_pa = main-book P&L per "
  "rupee of that capital per year; main20xx = realized main-book P&L by entry year")
p(G.round(2).to_string())
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage18.txt"), "w").write(txt + "\n")
