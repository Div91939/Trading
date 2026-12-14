"""Stage E: joint grid, no budget: entry set x hard stop x re-entry x ratchet.
Blind walk-forward on per-deal avg and core (train = deals closed before the
test year; grades excluded)."""
from common import *
import itertools
from grid_entries import make, REVT, REBT
ENT = {"PROD": Q.prod_rule,
       "MOM+SURGE": make(("MOM", "SURGE"), REVT["REV off"], REBT["REB off"]),
       "MOM+SURGE+A5": make(("MOM", "SURGE", "A5"), REVT["REV off"], REBT["REB off"]),
       "MOM+A5 | REV dd20<=-4": make(("MOM", "A5"), REVT["REV mkt dd20<=-4"], REBT["REB off"]),
       "MOM+SURGE | REV conf": make(("MOM", "SURGE"), REVT["REV conf>=2/5b"], REBT["REB off"]),
       "MOM+SURGE | REV dd20<=-4": make(("MOM", "SURGE"), REVT["REV mkt dd20<=-4"], REBT["REB off"])}
RE = {"no re-entry": {}, "re after stop 10d >3% max2": dict(re_reasons=("hard_stop_10pct", "backstop_20pct"), re_days=10, re_pct=3.0, re_max=2),
      "re after loss exit 10d >0% max2": dict(re_reasons=("hard_stop_10pct", "backstop_20pct", "time_exit"), re_days=10, re_pct=0.0, re_max=2)}
RAT = {"L8|T6": Q.NEW_EXIT, "L9|T3 (live)": Q.LIVE_EXIT}
rows = []
for (en, rule), hard, (rn, rp), (an, ap) in itertools.product(ENT.items(), [-10.0, -15.0, -20.0, -25.0], RE.items(), RAT.items()):
    D.BACKSTOP_PCT = max(30.0, -hard + 10) if hard < -10 else 20.0
    o, Dl, L = evaluate(rule, dict(ap, hard=hard, **rp))
    rows.append(dict(entry=en, hard=hard, re=rn, ratchet=an, **o))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows); X.to_pickle("/tmp/gridE.pkl"); X.drop(columns=[]).to_csv("gridE.csv", index=False)
