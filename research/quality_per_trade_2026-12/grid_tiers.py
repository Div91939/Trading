"""Stage C: tiered path-state exits on top of the new ratchet (L8|T6), no budget.
Tiers (closes): never above entry -> hard stop & optional day-d0 cut; been above ->
stop s1; fell back below -> stop s2 / exit after d2 days still below; recovered -> s3."""
from common import *
import itertools, sys
from grid_entries import make, REVT, REBT
ENTRIES = {"PROD": Q.prod_rule, "MOM+SURGE": make(("MOM", "SURGE"), REVT["REV off"], REBT["REB off"]),
           "MOM+A5 | REV dd20<=-4": make(("MOM", "A5"), REVT["REV mkt dd20<=-4"], REBT["REB off"])}
FB = {"fb none": {}, "fb stop -5": dict(s2=-5.0), "fb stop -3": dict(s2=-3.0), "fb out after 5d": dict(d2=5), "fb out after 10d": dict(d2=10)}
rows = []
for (en, rule), hard, d0, (fbn, fb), s1, s3 in itertools.product(ENTRIES.items(), [-10.0, -15.0], [None, 10, 15], FB.items(),
                                                                [None, -5.0, 0.0], [None, -3.0, 0.0]):
    P = dict(Q.NEW_EXIT, hard=hard, d0=d0, s1=s1, s3=s3, **fb)
    o, Dl, L = evaluate(rule, P)
    rows.append(dict(entry=en, hard=hard, d0=d0 or 0, fb=fbn, s1=s1 if s1 is not None else -99, s3=s3 if s3 is not None else -99, **o))
X = pd.DataFrame(rows); X.to_pickle("/tmp/gridC.pkl"); print(len(X))
