"""Stage B: entry compositions (momentum set x REV treatment x REBOUND treatment),
no budget, new exit; per-deal metrics with yearly train views for walk-forward."""
from common import *
import itertools
F = lambda s, k, i: s["feat"][k][i]
def conf(s, i, w=5):
    u = set()
    for j in range(max(0, i - w + 1), i + 1): u |= s["sig"][j]
    return len(u)
REVT = {"REV all": lambda s, i: True, "REV off": lambda s, i: False,
        "REV conf>=2/5b": lambda s, i: conf(s, i) >= 2,
        "REV mkt dd20<=-2": lambda s, i: F(s, "mkt_dd20", i) <= -2,
        "REV mkt dd20<=-4": lambda s, i: F(s, "mkt_dd20", i) <= -4,
        "REV conf OR dd20<=-4": lambda s, i: conf(s, i) >= 2 or F(s, "mkt_dd20", i) <= -4,
        "REV grade AB*": lambda s, i: F(s, "grade", i) in ("A", "B"),
        "REV grade A*": lambda s, i: F(s, "grade", i) == "A"}
REBT = {"REB off": lambda s, i: False, "REB on": lambda s, i: True, "REB conf>=2/5b": lambda s, i: conf(s, i) >= 2}
MOMS = {"MOM": ("MOM",), "MOM+SURGE": ("MOM", "SURGE"), "MOM+SURGE+A5": ("MOM", "SURGE", "A5"), "MOM+A5": ("MOM", "A5")}
def make(mset, revf, rebf):
    def r(s, i):
        g = s["sig"][i]
        for x in ("SURGE", "MOM", "A5"):
            if x in mset and x in g: return x
        if "REV" in g and revf(s, i): return "REV"
        if "REBOUND" in g and rebf(s, i): return "REBOUND"
        return None
    return r
if __name__ == "__main__":
    rows = []
    for (mn, ms), (rn, rf), (bn, bf) in itertools.product(MOMS.items(), REVT.items(), REBT.items()):
        o, Dl, _ = evaluate(make(ms, rf, bf), Q.NEW_EXIT)
        rows.append(dict(mom=mn, rev=rn, reb=bn, **o))
    X = pd.DataFrame(rows); X.to_pickle("/tmp/gridB.pkl")
    pd.set_option("display.width", 260); pd.set_option("display.max_rows", 300)
    cols = ["mom", "rev", "reb", "deals", "per_yr", "avg", "core", "med", "win", "pnl_L"] + [f"core{y}" for y in YEARS]
    txt = X.sort_values("core", ascending=False)[cols].round(2).to_string(index=False)
    print(txt[:9000]); open("results_B_entry_grid.txt", "w").write("* grade = fitted Sept 2026 on these years: in-sample\n" + txt + "\n")
