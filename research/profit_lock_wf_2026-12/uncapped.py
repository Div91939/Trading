"""No budget cap (every fire taken, one position per stock): exit quality per
trade with no capacity path-noise. Per entry year: avg, core, win, and net
return per rupee-day held (the capital-efficiency view)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B, run_wf as R
from run_wf import D, np, pd
RULES = {"LIVE H15→L9|T3": {}, "H15→L5|T4": dict(lock=5.0, trail_k=4.0), "H15→L6|T4": dict(lock=6.0, trail_k=4.0),
         "H15→L7|T4": dict(lock=7.0, trail_k=4.0), "H15→L6|T3.5": dict(lock=6.0, trail_k=3.5),
         "H15→L6|T4.5": dict(lock=6.0, trail_k=4.5), "H20→L5|T4": dict(arm=20.0, lock=5.0, trail_k=4.0),
         "H15→L9|T4": dict(trail_k=4.0), "H15→L6|T3": dict(lock=6.0), "no lock|T4": dict(lock=None, trail_k=4.0)}
rows = []
for nm, p in RULES.items():
    c, o, _ = B.run_book(R.ST, p, slots=10**6)
    M = pd.DataFrame([dict(y=t["entry_date"].year, r=t["ret_pct"], d=t["exit_day"], reason=t["exit_reason"]) for t in c]
                     + [dict(y=pd.Timestamp(t["entry_date"]).year, r=t["unrealized_pct"], d=t["days_held"], reason="open") for t in o])
    for y, g in list(M.groupby("y")) + [("ALL", M)]:
        rows.append(dict(rule=nm, yr=y, n=len(g), avg=g.r.mean(), core=R.core(g.r), win=(g.r > 0).mean() * 100,
                         hold=g.d.mean(), ret_per_100_days=g.r.sum() / max(g.d.clip(lower=1).sum(), 1) * 100,
                         lock_share=(g.reason == "profit_lock").mean() * 100))
U = pd.DataFrame(rows)
pd.set_option("display.width", 250)
out = ["UNCAPPED (every fire, one position per stock), Jul 2022 -> now"]
for m in ["avg", "core", "win", "ret_per_100_days", "hold"]:
    out += [f"\n{m}:", U.pivot(index="rule", columns="yr", values=m).loc[list(RULES)].round(2).to_string()]
txt = "\n".join(out); print(txt); open(os.path.join(HERE, "results_uncapped.txt"), "w").write(txt + "\n")
