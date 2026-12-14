"""Stage A: entry screen, no budget, one position per stock, per-deal metrics."""
from common import *
import itertools
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 300)
PRI = ["MOM", "REV", "SURGE", "A5", "A1", "SPRED", "REBOUND"]
def first_of(allowed):
    def r(s, i):
        for x in PRI:
            if x in allowed and x in s["sig"][i]: return x
        return None
    return r
def filt(base, cond):
    def r(s, i):
        x = base(s, i)
        return x if x is not None and cond(s, i, x) else None
    return r
prod = first_of({"REV", "MOM"})
F = lambda s, k, i: s["feat"][k][i]
def conf_window(s, i, w):     # distinct signals over the last w bars incl. today
    u = set()
    for j in range(max(0, i - w + 1), i + 1): u |= s["sig"][j]
    return len(u)
RULES = {
    "PROD (REV, MOM)": prod,
    **{f"only {x}": first_of({x}) for x in PRI},
    "PROD + SURGE": first_of({"REV", "MOM", "SURGE"}),
    "PROD + A5": first_of({"REV", "MOM", "A5"}),
    "PROD + SPRED": first_of({"REV", "MOM", "SPRED"}),
    "PROD + A1": first_of({"REV", "MOM", "A1"}),
    "PROD + REBOUND": first_of({"REV", "MOM", "REBOUND"}),
    "ALL signals": first_of(set(PRI)),
    "PROD, confluence >=2 signals same bar": filt(prod, lambda s, i, x: len(s["sig"][i]) >= 2),
    "ALL, confluence >=2 same bar": filt(first_of(set(PRI)), lambda s, i, x: len(s["sig"][i]) >= 2),
    "ALL, confluence >=3 same bar": filt(first_of(set(PRI)), lambda s, i, x: len(s["sig"][i]) >= 3),
    "PROD, >=2 distinct signals in 3 bars": filt(prod, lambda s, i, x: conf_window(s, i, 3) >= 2),
    "PROD, >=2 distinct signals in 5 bars": filt(prod, lambda s, i, x: conf_window(s, i, 5) >= 2),
    "PROD, REV grade A/B (drop C, like alerts)": filt(prod, lambda s, i, x: x != "REV" or F(s, "grade", i) in ("A", "B")),
    "PROD, REV grade A only": filt(prod, lambda s, i, x: x != "REV" or F(s, "grade", i) == "A"),
    "PROD, skip >=2 lower-circuit days in 20": filt(prod, lambda s, i, x: not (F(s, "lc20", i) >= 2)),
    "PROD, REV only if mkt dd20 <= -2%": filt(prod, lambda s, i, x: x != "REV" or F(s, "mkt_dd20", i) <= -2),
    "PROD, REV only if mkt dd20 <= -4%": filt(prod, lambda s, i, x: x != "REV" or F(s, "mkt_dd20", i) <= -4),
    "PROD, REV only if mkt vol20 >= 15": filt(prod, lambda s, i, x: x != "REV" or F(s, "mkt_vol20", i) >= 15),
    "PROD, ATR >= 5": filt(prod, lambda s, i, x: F(s, "atr", i) >= 5),
    "PROD, ATR <= 6": filt(prod, lambda s, i, x: F(s, "atr", i) <= 6),
}
rows = []
for exn, P in [("live exit", Q.LIVE_EXIT), ("new exit L8|T6", Q.NEW_EXIT)]:
    for nm, rule in RULES.items():
        o, Dl, _ = evaluate(rule, P)
        rows.append(dict(exit=exn, entry=nm, **o))
X = pd.DataFrame(rows); X.to_pickle("/tmp/screenA.pkl")
cols = ["exit", "entry", "deals", "per_yr", "avg", "core", "med", "win", "days", "pnl_L", "ret_per_100d"] + [f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS]
txt = X[cols].round(2).to_string(index=False); print(txt); open("results_A_entries.txt", "w").write(txt + "\n")
