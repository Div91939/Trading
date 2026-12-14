"""Round 4: extend the trail axis past 5x ATR (6x, 7x, none) and the lock 6-8,
arm 13/15/17, under the same 30 tie-break seeds + blind walk-forward."""
import os, sys, itertools, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import run_round3 as R3
from run_round3 import D, pd
RULES = {"LIVE H15→L9|T3": {}}
for lock, tk in itertools.product([6, 7, 8, 9], [5, 6, 7, 100]):
    RULES[f"H15→L{lock}|T{'none' if tk == 100 else tk}"] = dict(lock=float(lock), trail_k=float(tk))
for arm, tk in itertools.product([13, 17], [5, 100]):
    RULES[f"H{arm}→L7|T{'none' if tk == 100 else tk}"] = dict(arm=float(arm), lock=7.0, trail_k=float(tk))
R3.RULES = RULES
rows = []; t0 = time.time()
for seed in range(30):
    R3.SEED[0] = seed; D._rank = R3.rank
    for nm, p in RULES.items():
        o = R3.R2.evaluate(p)
        rows.append(dict(seed=seed, rule=nm, **{f"{k}.{m}": v for k, d in o.items() for m, v in d.items()}))
    print("seed", seed, round(time.time() - t0), "s", flush=True)
pd.DataFrame(rows).to_pickle(os.path.join(HERE, "round4.pkl"))
