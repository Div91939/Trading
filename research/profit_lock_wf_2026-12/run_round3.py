"""Round 3: blind walk-forward repeated under 30 random same-day tie-break orders
(live priority kept: MOM > REV, Combined first; only the order within that is
shuffled). For each seed: every candidate is run; for each half-year test
period the rule best on the train view (entered before the period, open trades
marked at the cutoff) is picked, and its test result is compared to LIVE on the
same seed. Output: distribution of walk-forward gains + paired rule stats."""
import os, sys, zlib, time, itertools
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B
import run_wf as R
import run_round2 as R2
from run_wf import D, np, pd
ST = R.ST
SEED = [0]
ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2}
def rank(cands, priority):
    return sorted(cands, key=lambda x: (ORDER[x["signal"]], x["universe"] != "combined",
                                        zlib.crc32(f"{SEED[0]}|{x['universe']}|{x['name']}|{x['i']}".encode())))
RULES = {"LIVE H15→L9|T3": {}}
for lock, tk in itertools.product([5, 6, 7, 9], [3, 3.5, 4, 4.5, 5]):
    if (lock, tk) != (9, 3):
        RULES[f"H15→L{lock}|T{tk}"] = dict(lock=float(lock), trail_k=float(tk))
for arm, lock in [(17, 6), (20, 5), (20, 7)]:
    RULES[f"H{arm}→L{lock}|T4"] = dict(arm=float(arm), lock=float(lock), trail_k=4.0)
RULES["C15→L6|T4 (arm on close)"] = dict(arm_on="close", lock=6.0, trail_k=4.0)
RULES["no lock|T4"] = dict(lock=None, trail_k=4.0)
HALVES = [f"{y}H{h}" for y in (2023, 2024, 2025, 2026) for h in (1, 2)]

if __name__ == "__main__":
    seeds = range(int(sys.argv[1]) if len(sys.argv) > 1 else 30)
    rows = []; t0 = time.time()
    for seed in seeds:
        SEED[0] = seed if seed >= 0 else 0
        D._rank = rank if seed >= 0 else R2.D._rank
        for nm, p in RULES.items():
            o = R2.evaluate(p)
            rows.append(dict(seed=seed, rule=nm, **{f"{k}.{m}": v for k, d in o.items() for m, v in d.items()}))
        print("seed", seed, round(time.time() - t0), "s", flush=True)
    X = pd.DataFrame(rows); X.to_pickle(os.path.join(HERE, "round3.pkl"))
