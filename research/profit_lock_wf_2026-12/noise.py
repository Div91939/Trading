"""Noise floor: the book is capacity-bound (fires skipped most days), so which
same-day fire gets a slot (alphabetical tie-break today) shifts every later
trade. Re-run each finalist under 30 random tie-break orders (same signal
priority MOM > REV, only the order within a signal class is shuffled) and
compare rules on the SAME seeds (paired)."""
import os, sys, zlib, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B
import run_wf as R
from run_wf import D, np, pd
ST = R.ST
SEED = [0]
ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2}
def rank(cands, priority):
    return sorted(cands, key=lambda x: (ORDER[x["signal"]], zlib.crc32(f"{SEED[0]}|{x['universe']}|{x['name']}|{x['i']}".encode())))
D._rank = rank
RULES = {"LIVE H15→L9|T3": {}, "H15→L5|T4": dict(lock=5.0, trail_k=4.0), "H15→L6|T4": dict(lock=6.0, trail_k=4.0),
         "H15→L7|T4": dict(lock=7.0, trail_k=4.0), "H20→L5|T4": dict(arm=20.0, lock=5.0, trail_k=4.0),
         "H15→L7|T3": dict(lock=7.0), "H15→L9|T4": dict(trail_k=4.0), "no lock|T3": dict(lock=None),
         "BOOK0.9 lock9 else none": dict(lock_mode="book_frac", book_frac=0.9, off_lock=None)}
rows = []
t0 = time.time()
for seed in range(30):
    SEED[0] = seed
    for nm, p in RULES.items():
        T = R.table(*B.run(ST, p)); T = T[T.parent >= "2022-07-01"]
        M = T[T.kind == "main"]; A = T[T.kind == "add"]
        pa = A.groupby([A.key, A.parent]).pnl.sum()
        r = dict(seed=seed, rule=nm, main_L=M.pnl.sum() / 1e5, add_L=A.pnl.sum() / 1e5, add_cap_L=pa.clip(upper=1e5).sum() / 1e5,
                 avg=M.ret.mean(), core=R.core(M.ret), win=(M.ret > 0).mean() * 100, n=len(M))
        for y in range(2022, 2027):
            m = M[M.entry.dt.year == y]; r[f"main{y}"] = m.pnl.sum() / 1e5; r[f"core{y}"] = R.core(m.ret)
        rows.append(r)
X = pd.DataFrame(rows); X.to_pickle("/tmp/noise.pkl"); X.to_csv(os.path.join(HERE, "noise_runs.csv"), index=False)
print("runs", len(X), round(time.time() - t0), "s")
pd.set_option("display.width", 250)
L = X[X.rule == "LIVE H15→L9|T3"].set_index("seed")
out = ["Distribution over 30 tie-break seeds (mean / sd); paired differences vs LIVE on the same seed",
       X.groupby("rule")[["main_L", "add_L", "add_cap_L", "avg", "core", "win"]].agg(["mean", "std"]).round(2).to_string()]
pr = []
for nm in RULES:
    Q = X[X.rule == nm].set_index("seed")
    d = dict(rule=nm)
    for m in ["main_L", "add_cap_L", "core", "avg"]:
        dd = Q[m] - L[m]; d[f"d_{m}"] = dd.mean(); d[f"P(>live)_{m}"] = (dd > 0).mean()
    sysd = (Q.main_L + Q.add_cap_L) - (L.main_L + L.add_cap_L); d["d_sys_cap"] = sysd.mean(); d["P(>live)_sys_cap"] = (sysd > 0).mean()
    for y in range(2023, 2027):
        d[f"P(main{y}>live)"] = ((Q[f"main{y}"] - L[f"main{y}"]) > 0).mean()
        d[f"P(core{y}>live)"] = ((Q[f"core{y}"] - L[f"core{y}"]) > 0).mean()
    pr.append(d)
out += ["\nPaired vs LIVE (mean diff; share of seeds where the rule beats live):", pd.DataFrame(pr).round(2).to_string(index=False)]
txt = "\n".join(out); print(txt); open(os.path.join(HERE, "results_noise.txt"), "w").write(txt + "\n")
