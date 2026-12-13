"""Stage 21: keep budget free for washed-out days.
Tiers as Stage 18 (walk-forward cuts from earlier years only):
  HIGH (washed out) = breadth <= 20th pct, or fires that day >= 80th pct
  LOW (lone signal, ordinary market), NORMAL = the rest.
Reserve: NORMAL/LOW fires may only be taken while open main-book capital stays
within a fraction of Rs 10L; HIGH fires may use all Rs 10L (+ an optional
extra pot only HIGH days can use). Stake Rs 20k, live exit, add-ons as live.
Entries from 1 Jan 2023. Run: python run_stage21.py -> results_stage21.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
from collections import defaultdict
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 260)
out = [__doc__]; p = out.append
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss

above, firecount = {}, defaultdict(int)
for s in ST:
    c = pd.Series(s["c"], index=pd.DatetimeIndex(s["dates"])); c = c[~c.index.duplicated()]
    above[(s["universe"], s["name"])] = (c > c.rolling(50).mean()).where(c.rolling(50).count() == 50)
    for i, sig in enumerate(s["fired"]):
        if sig is not None and i >= 252:
            firecount[pd.Timestamp(s["dates"][i])] += 1
breadth = pd.DataFrame(above).sort_index().mean(axis=1) * 100
fires = pd.Series(firecount).sort_index()
FR = pd.DataFrame([(d, breadth.get(d, np.nan), n) for d, n in fires.items()], columns=["date", "breadth", "fires"])
FRw = FR.loc[FR.index.repeat(FR.fires)]
CUTS = {y: dict(b20=FRw[FRw.date.dt.year < y].breadth.quantile(0.2), b80=FRw[FRw.date.dt.year < y].breadth.quantile(0.8),
                f40=FRw[FRw.date.dt.year < y].fires.quantile(0.4), f80=FRw[FRw.date.dt.year < y].fires.quantile(0.8))
        for y in range(2023, 2027)}


def tier(d):
    d = pd.Timestamp(d); k = CUTS[min(max(d.year, 2023), 2026)]
    b, f = breadth.get(d, np.nan), fires.get(d, 0)
    if (not np.isnan(b) and b <= k["b20"]) or f >= k["f80"]:
        return "HIGH"
    if f <= k["f40"] and not np.isnan(b) and k["b20"] < b < k["b80"]:
        return "LOW"
    return "NORMAL"


def run_book(start, limit, extra=0.0):
    """limit[tier] = max open main-book capital (Rs) at which that tier may still buy."""
    start = pd.Timestamp(start); size = D.TRADE_SIZE
    by_date = defaultdict(list)
    for s in ST:
        si = int(np.searchsorted(s["dates"], np.datetime64(start)))
        for i in range(max(252, si), len(s["c"])):
            if s["fired"][i] is not None:
                by_date[s["dates"][i]].append(dict(stock=s, i=i, signal=s["fired"][i], universe=s["universe"],
                                                   name=s["name"], ret5=0.0))
    closed, openp, busy, active, skipped = [], [], {}, [], defaultdict(int)
    for d in sorted(by_date):
        active = [x for x in active if x is None or x > d]
        elig = [c for c in by_date[d] if not ((c["universe"], c["name"]) in busy and
                (busy[(c["universe"], c["name"])] is None or busy[(c["universe"], c["name"])] >= d))]
        t = tier(d)
        lim = limit[t] + (extra if t == "HIGH" else 0)
        for cand in D._rank(elig, "mom_first"):
            s, i = cand["stock"], cand["i"]
            if (len(active) + 1) * size > lim + 1e-6:
                skipped[t] += 1; continue
            if D._locked_up(s["o"], s["h"], s["l"], s["c"], i):
                continue
            ep = s["c"][i]
            res = D._cut_at_split(s, i, D.simulate_live(s["o"], s["h"], s["l"], s["c"], s["dates"], i, ep,
                                                         trail_pct=D.trail_pct_for(s["atr_pct"][i])))
            key = (s["universe"], s["name"])
            base = dict(universe=s["universe"], stock=s["name"], signal=cand["signal"], tier=t,
                        fire_date=pd.Timestamp(d), entry_date=pd.Timestamp(s["dates"][i]), entry_price=ep)
            if res["status"] == "closed":
                sv = size * res["exit_price"] / ep; ch = D.charges_rs(size, sv); pnl = sv - size - ch
                closed.append(dict(base, exit_date=pd.Timestamp(res["exit_date"]), exit_day=res["exit_day"],
                                   exit_reason=res["exit_reason"], exit_price=res["exit_price"],
                                   ret_pct=pnl / size * 100, pnl_rs=pnl))
                busy[key] = pd.Timestamp(res["exit_date"]).to_datetime64(); active.append(busy[key])
            else:
                mv = size * res["mark_price"] / ep; ch = D.charges_rs(size, mv)
                openp.append(dict(base, days_held=res["days_held"], unrealized_pnl_rs=mv - size - ch,
                                  unrealized_pct=(mv - size - ch) / size * 100))
                busy[key] = None; active.append(None)
    return closed, openp, skipped


STOPS = ("hard_stop_10pct", "backstop_20pct")
START = "2023-01-01"
CAP = D.MAX_CAPITAL_RS
ref, _, _, _ = D.run_book(ST, start_date=START)
chk, _, _ = run_book(START, dict(HIGH=CAP, NORMAL=CAP, LOW=CAP))
assert len(ref) == len(chk) and abs(sum(t["pnl_rs"] for t in ref) - sum(t["pnl_rs"] for t in chk)) < 1

end = max(pd.Timestamp(s["dates"][-1]) for s in ST)
nd = len(pd.bdate_range(START, end)); yrs = nd / 252
VARIANTS = [("LIVE (no reserve)", dict(HIGH=CAP, NORMAL=CAP, LOW=CAP), 0)]
for f in (0.9, 0.8, 0.7, 0.6, 0.5):
    VARIANTS.append((f"others up to {f:.0%} of Rs 10L", dict(HIGH=CAP, NORMAL=CAP * f, LOW=CAP * f), 0))
for f in (0.7, 0.5):
    VARIANTS.append((f"NORMAL full, LOW up to {f:.0%}", dict(HIGH=CAP, NORMAL=CAP, LOW=CAP * f), 0))
for ex in (2e5, 5e5):
    VARIANTS.append((f"no reserve + extra Rs {ex/1e5:g}L for washed-out days only", dict(HIGH=CAP, NORMAL=CAP, LOW=CAP), ex))
VARIANTS.append(("others up to 80% + extra Rs 2L for washed-out days", dict(HIGH=CAP, NORMAL=CAP * 0.8, LOW=CAP * 0.8), 2e5))

rows = []
for name, lim, ex in VARIANTS:
    cl, op, sk = run_book(START, lim, ex)
    ac, ao, _ = D.run_addons(ST, cl, op)
    m = np.array([t["ret_pct"] for t in cl])
    main_L = (sum(t["pnl_rs"] for t in cl) + sum(t["unrealized_pnl_rs"] for t in op)) / 1e5
    add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
    cap_used = D.TRADE_SIZE * (sum(t["exit_day"] for t in cl) + sum(t["days_held"] for t in op)) / nd
    tiers = pd.Series([t["tier"] for t in cl]).value_counts()
    r = dict(trades=len(m), high_n=tiers.get("HIGH", 0), normal_n=tiers.get("NORMAL", 0), low_n=tiers.get("LOW", 0),
             high_skipped=sk["HIGH"], stopped=np.mean([t["exit_reason"] in STOPS for t in cl]) * 100,
             avg=m.mean(), stop_loss_L=sum(t["pnl_rs"] for t in cl if t["exit_reason"] in STOPS) / 1e5,
             cap_used_L=cap_used / 1e5, main_ret_on_cap_pa=main_L * 1e5 / cap_used / yrs * 100,
             main_L=main_L, add_L=add_L, system_L=main_L + add_L)
    for y in range(2023, 2027):
        r[f"main{y}"] = sum(t["pnl_rs"] for t in cl if t["entry_date"].year == y) / 1e5
    rows.append(dict(variant=name, **r))
G = pd.DataFrame(rows).set_index("variant")
p("Entries 1 Jan 2023 -> now. high/normal/low_n = trades taken per tier; high_skipped = washed-out fires refused; "
  "cap_used_L = avg main-book capital in use; main_ret_on_cap_pa = main-book P&L per rupee in use per year; "
  "main20xx = realized main-book P&L by entry year; P&L Rs lakh incl. open")
p(G.round(2).to_string())
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage21.txt"), "w").write(txt + "\n")
