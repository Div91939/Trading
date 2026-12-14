"""Stage D: hard-stop sweep (with the intraday backstop 10 pts below, or fixed -20/-30)
and the 2-week re-entry watch (same deal), no budget."""
from common import *
import itertools
from grid_tiers import ENTRIES
rows = []
for (en, rule), hard, bs in itertools.product(ENTRIES.items(), [-10.0, -12.5, -15.0, -17.5, -20.0, -25.0, -35.0], ["10 below", "fixed 30"]):
    D.BACKSTOP_PCT = (-hard + 10) if bs == "10 below" else 30.0
    if D.BACKSTOP_PCT <= -hard: continue
    o, Dl, L = evaluate(rule, dict(Q.NEW_EXIT, hard=hard))
    rows.append(dict(stage="stop", entry=en, hard=hard, backstop=-D.BACKSTOP_PCT, re="none", **o))
REAS = {"after stops": ("hard_stop_10pct", "backstop_20pct"), "after any loss exit": ("hard_stop_10pct", "backstop_20pct", "time_exit"),
        "after profit exits": ("profit_lock", "trail_stop", "long_trail"), "after any exit": ("hard_stop_10pct", "backstop_20pct", "time_exit", "profit_lock", "trail_stop", "long_trail")}
for (en, rule), hard, (rn, rr), rd, rp, rm in itertools.product(ENTRIES.items(), [-10.0, -15.0], REAS.items(), [5, 10], [0.0, 3.0], [1, 2]):
    D.BACKSTOP_PCT = -hard + 10
    o, Dl, L = evaluate(rule, dict(Q.NEW_EXIT, hard=hard, re_reasons=rr, re_days=rd, re_pct=rp, re_max=rm))
    rows.append(dict(stage="reentry", entry=en, hard=hard, backstop=-D.BACKSTOP_PCT, re=f"{rn}, {rd}d, >{rp:g}% above sale, max {rm}", **o))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows); X.to_pickle("/tmp/gridD.pkl")
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 400); pd.set_option("display.max_colwidth", 60)
cols = ["entry", "hard", "backstop", "re", "deals", "avg", "core", "med", "win", "days", "legs", "pnl_L"] + [f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS]
out = []
for st, G in X.groupby("stage"):
    out.append(f"\n##### {st}\n" + G.sort_values(["entry", "core"], ascending=[True, False])[cols].round(2).to_string(index=False))
txt = "\n".join(out); print(txt[:16000]); open("results_D_stop_reentry.txt", "w").write(txt + "\n")
