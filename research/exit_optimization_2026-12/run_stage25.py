"""Stage 25: arm the lock + trail earlier (+10% / +12% instead of +15%).
Live rule: when the day's HIGH first reaches +ARM%, the stop jumps to +LOCK%
(checked on the close) and a 3x ATR trail on closes takes over. Live is
ARM 15 / LOCK 9. Everything else live (-10% close stop, -20% backstop,
45/60 days, 10% long trail, add-ons, Rs 10L book).
Part A measures the user's observation: stop-outs that were above the buy
price first (best close / best high between buy and stop).
Run: python run_stage25.py -> results_stage25.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import dryrun_update as D

pd.set_option("display.width", 260)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
BY = {(s["universe"], s["name"]): s for s in ST}
STOPS = ("hard_stop_10pct", "backstop_20pct")


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


def path_max(t):
    s = BY[(t["universe"], t["stock"])]
    e = int(np.searchsorted(s["dates"], np.datetime64(t["entry_date"])))
    x = int(np.searchsorted(s["dates"], np.datetime64(t["exit_date"])))
    if x <= e + 1:
        return 0.0, 0.0
    return ((s["c"][e + 1:x].max() / t["entry_price"] - 1) * 100,
            (s["h"][e + 1:x].max() / t["entry_price"] - 1) * 100)


def run(arm, lock, start):
    D.RATCHET_ARM_PCT, D.RATCHET_LOCK_PCT = arm, lock
    closed, openp, _, _ = D.run_book(ST, start_date=start)
    ac, ao, _ = D.run_addons(ST, closed, openp)
    D.RATCHET_ARM_PCT, D.RATCHET_LOCK_PCT = 15.0, 9.0
    m = np.array([t["ret_pct"] for t in closed])
    st = [t for t in closed if t["exit_reason"] in STOPS]
    pm = [path_max(t) for t in st]
    A = pd.DataFrame([dict(k=(a["stock"], str(a["parent_entry_date"])[:10]), p=a["pnl_rs"]) for a in ac]
                     + [dict(k=(a["stock"], str(a["parent_entry_date"])[:10]), p=a["unrealized_pnl_rs"]) for a in ao])
    g = A.groupby("k").p.sum().sort_values(ascending=False) if len(A) else pd.Series(dtype=float)
    main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
    add_L = g.sum() / 1e5
    lk = [t["ret_pct"] for t in closed if t["exit_reason"] == "profit_lock"]
    r = dict(trades=len(m), stopped=len(st) / len(m) * 100,
             stop_green_close=np.mean([p[0] > 0 for p in pm]) * 100 if pm else np.nan,
             stop_was_5=np.mean([p[1] >= 5 for p in pm]) * 100 if pm else np.nan,
             stop_loss_L=sum(t["pnl_rs"] for t in st) / 1e5,
             locked=len(lk) / len(m) * 100, lock_avg=np.mean(lk) if lk else np.nan,
             win=(m > 0).mean() * 100, avg=m.mean(), median=np.median(m), core=core(m),
             hold=np.mean([t["exit_day"] for t in closed]),
             main_L=main_L, add_L=add_L, add_rest_L=g.iloc[10:].sum() / 1e5, system_L=main_L + add_L)
    for y in range(2022, 2027):
        r[f"avg{y}"] = np.mean([t["ret_pct"] for t in closed if pd.Timestamp(t["entry_date"]).year == y] or [np.nan])
        r[f"core{y}"] = core([t["ret_pct"] for t in closed if pd.Timestamp(t["entry_date"]).year == y] or [0])
        r[f"main{y}"] = sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y) / 1e5
    return r, closed


# Part A: the live book's stop-outs, what they did before the stop
_, live = run(15.0, 9.0, "2022-07-01")
st = [t for t in live if t["exit_reason"] in STOPS]
P = pd.DataFrame([dict(zip(("best_close", "best_high"), path_max(t)), ret=t["ret_pct"], days=t["exit_day"]) for t in st])
bands = [(-100, 0, "never closed above the buy"), (0, 3, "best close 0-3%"), (3, 5, "best close 3-5%"),
         (5, 10, "best close 5-10%"), (10, 15, "best close 10-15%")]
partA = ["PART A: live stop-outs, Jul 2022 -> now: %d of %d trades (%.1f%%)" % (len(st), len(live), len(st) / len(live) * 100)]
for lo, hi, lab in bands:
    q = P[(P.best_close > lo) & (P.best_close <= hi)]
    partA.append(f"  {lab:28s} {len(q):4d} ({len(q) / len(P) * 100:4.1f}%)  avg loss {q.ret.mean():+.1f}%  "
                 f"median days to stop {q.days.median():.0f}  best HIGH median {q.best_high.median():+.1f}%")
partA.append(f"  best HIGH >= +10% before the stop: {(P.best_high >= 10).sum()}; >= +5%: {(P.best_high >= 5).sum()}")

GRID = [(15, 9, "LIVE  +15% -> lock +9%"), (12, 9, "+12% -> lock +9%"), (12, 5, "+12% -> lock +5%"),
        (10, 9, "+10% -> lock +9% (ASKED)"), (10, 5, "+10% -> lock +5%"), (10, 3, "+10% -> lock +3%"),
        (10, 0, "+10% -> lock 0% (break-even)")]
rows = []
for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
    for arm, lock, lab in GRID:
        r, _ = run(float(arm), float(lock), start)
        rows.append(dict(window=win, rule=lab, **r))
G = pd.DataFrame(rows).set_index(["window", "rule"])
cols = ["trades", "stopped", "stop_green_close", "stop_was_5", "stop_loss_L", "locked", "lock_avg", "win", "avg",
        "median", "core", "hold", "main_L", "add_L", "add_rest_L", "system_L"]
out = [__doc__, *partA,
       "\nPART B. stop_green_close = % of stop-outs that had closed above the buy first; stop_was_5 = % of stop-outs whose "
       "high reached +5% first; locked/lock_avg = % of trades sold at the lock and their avg net %; add_rest_L = add-on "
       "P&L outside the top 10 parent trades; P&L Rs lakh incl. open",
       G[cols].round(2).to_string(),
       "\nAvg net % per trade by entry year:", G[[f"avg{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nCore (avg without best 5%) by entry year:", G[[f"core{y}" for y in range(2022, 2027)]].round(2).to_string(),
       "\nMain-book P&L by entry year, Rs L:", G[[f"main{y}" for y in range(2022, 2027)]].round(2).to_string()]
txt = "\n".join(out); print(txt)
open(os.path.join(HERE, "results_stage25.txt"), "w").write(txt + "\n")
