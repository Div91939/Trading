"""What does the +9% lock actually do to the trades it sells? Each live
profit_lock exit is replayed with the lock removed (same 3x ATR trail, same
-10% stop, same time rules). Split by year and by market regime at the arm day."""
import os, sys, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import lockwf as W
from lockwf import D, np, pd
from run_wf import ST, BY
# equal-weight market index over both universes (known at each close)
R = {}
for s in ST:
    r = pd.Series(s["c"], index=pd.to_datetime(s["dates"])).pct_change()
    R[s["name"] + s["universe"]] = r.clip(-0.5, 0.8)
idx = (1 + pd.DataFrame(R).mean(axis=1).fillna(0)).cumprod()
ma50 = idx.rolling(50).mean(); dd20 = idx / idx.rolling(20).max() - 1
W.install()
closed, openp, _, _ = W.run(ST, {})
rows = []
for t in closed:
    if t["exit_reason"] != "profit_lock":
        continue
    s = BY[(t["universe"], t["stock"])]
    e = int(np.searchsorted(s["dates"], np.datetime64(t["entry_date"])))
    E = t["entry_price"]
    arm_j = next(j for j in range(e + 1, len(s["c"])) if s["h"][j] >= E * 1.15)
    W.P.clear(); W.P.update(W.LIVE); W.P.update(lock=-10.0)
    r = W.sim(s["o"], s["h"], s["l"], s["c"], s["dates"], e, E, s["atr_pct"][e] if not np.isnan(s["atr_pct"][e]) else 4.0)
    px = r["exit_price"] if r["status"] == "closed" else r["mark_price"]
    sv = 20000 * px / E; alt = (sv - 20000 - D.charges_rs(20000, sv)) / 200
    d = pd.Timestamp(s["dates"][arm_j])
    rows.append(dict(yr=pd.Timestamp(t["entry_date"]).year, lock=t["ret_pct"], nolock=alt,
                     alt_reason=r.get("exit_reason", "open"), alt_days=r.get("exit_day", r.get("days_held")),
                     lock_days=t["exit_day"], wick=s["c"][arm_j] < E * 1.15,
                     bull=bool(idx.asof(d) > ma50.asof(d)), dd20=dd20.asof(d), sig=t["signal"], uni=t["universe"],
                     days_to_arm=arm_j - e))
X = pd.DataFrame(rows); X["gain"] = X.nolock - X.lock
pd.set_option("display.width", 200)
def tab(g):
    return pd.Series(dict(n=len(g), lock_avg=g.lock.mean(), nolock_avg=g.nolock.mean(), nolock_med=g.nolock.median(),
                          lock_better_pct=(g.gain < 0).mean() * 100, nolock_hit_stop=(g.alt_reason.isin(["hard_stop_10pct","backstop_20pct"])).mean()*100,
                          nolock_big=(g.nolock > 25).mean() * 100, extra_days=(g.alt_days - g.lock_days).mean()))
out = ["Live profit_lock exits replayed WITHOUT the lock (3x ATR trail, -10% stop, time rules unchanged)",
       tab(X).round(2).to_string(), "\nBy entry year:", X.groupby("yr").apply(tab).round(2).to_string(),
       "\nBy market at the arm day (equal-weight index of both universes vs its 50-day avg):",
       X.groupby("bull").apply(tab).round(2).to_string(),
       "\nYear x market:", X.groupby(["yr", "bull"]).apply(tab).round(2).to_string(),
       "\nArmed on an intraday wick (close < +15% on the arm day) vs a close:", X.groupby("wick").apply(tab).round(2).to_string(),
       "\nBy signal / universe:", X.groupby(["uni", "sig"]).apply(tab).round(2).to_string(),
       "\nDays to arm:", X.groupby(pd.cut(X.days_to_arm, [0, 3, 7, 15, 45])).apply(tab).round(2).to_string()]
txt = "\n".join(out); print(txt); open(os.path.join(HERE, "results_counterfactual.txt"), "w").write(txt + "\n")
X.to_pickle("/tmp/cf.pkl"); idx.to_pickle("/tmp/idx.pkl")
