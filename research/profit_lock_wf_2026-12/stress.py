"""Stress tests for the final rule (H15->L8|T6) vs LIVE."""
import os, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B, run_wf as R
from run_wf import D, np, pd
pd.set_option("display.width", 250)
FINAL = dict(lock=8.0, trail_k=6.0); RULES = {"LIVE": {}, "FINAL H15→L8|T6": FINAL}
ORIG_RANK = D._rank; ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2}; SEED = [0]
def rank(c, p): return sorted(c, key=lambda x: (ORDER[x["signal"]], x["universe"] != "combined", zlib.crc32(f"{SEED[0]}|{x['universe']}|{x['name']}|{x['i']}".encode())))
out = []
def main_stats(c, o):
    M = pd.DataFrame([dict(r=t["ret_pct"], p=t["pnl_rs"], y=t["entry_date"].year, u=t["universe"], s=t["signal"]) for t in c]
                     + [dict(r=t["unrealized_pct"], p=t["unrealized_pnl_rs"], y=pd.Timestamp(t["entry_date"]).year, u=t["universe"], s=t["signal"]) for t in o])
    return M
# 1. budgets, 20 seeds each
for slots in (25, 50, 100):
    rows = []
    for seed in range(20):
        SEED[0] = seed; D._rank = rank
        r = {}
        for nm, p in RULES.items():
            c, o, _ = B.run_book(R.ST, p, slots=slots); M = main_stats(c, o)
            r[nm] = (M.p.sum() / 1e5, R.core(M.r), M.r.mean())
        rows.append([r["FINAL H15→L8|T6"][i] - r["LIVE"][i] for i in range(3)] + [r["LIVE"][0]])
    A = np.array(rows)
    out.append(f"Budget {slots} slots (Rs {slots*0.2:.0f}L), 20 seeds: live main {A[:,3].mean():.2f}L; FINAL - LIVE main {A[:,0].mean():+.2f}L (P>0 {(A[:,0]>0).mean():.2f}), core {A[:,1].mean():+.2f} (P {(A[:,1]>0).mean():.2f}), avg {A[:,2].mean():+.2f}")
D._rank = ORIG_RANK
# 2. uncapped per-trade by year
for nm, p in RULES.items():
    c, o, _ = B.run_book(R.ST, p, slots=10**6); M = main_stats(c, o)
    g = M.groupby("y").r.agg(["size", "mean", lambda x: R.core(x), lambda x: (x > 0).mean() * 100])
    g.columns = ["n", "avg", "core", "win"]
    out.append(f"\nUNCAPPED {nm}: all avg {M.r.mean():.2f} core {R.core(M.r):.2f} win {(M.r>0).mean()*100:.1f}\n" + g.round(2).T.to_string())
# 3. production tie-break, full + 2026-only view, by universe/signal, risk
for start in ("2022-07-01", "2026-01-01"):
    for nm, p in RULES.items():
        c, o, sk = B.run_book(R.ST, p, start_date=start); ac, ao, _ = D.run_addons(R.ST, c, o)
        M = main_stats(c, o)
        addp = sum(a["pnl_rs"] for a in ac) + sum(a["unrealized_pnl_rs"] for a in ao)
        line = (f"\n[{start} ->] {nm}: trades {len(M)}, avg {M.r.mean():.2f}, core {R.core(M.r):.2f}, win {(M.r>0).mean()*100:.1f}, "
                f"main {M.p.sum()/1e5:.2f}L, add-ons {addp/1e5:.2f}L")
        if start == "2022-07-01":
            line += "\n" + M.groupby(["u", "s"]).agg(n=("r", "size"), avg=("r", "mean"), win=("r", lambda x: (x > 0).mean() * 100), main_L=("p", lambda x: x.sum() / 1e5)).round(2).to_string()
            # give-back: armed trades, best close vs exit
            BY = R.BY; gb = []
            for t in c:
                s = BY[(t["universe"], t["stock"])]
                e = int(np.searchsorted(s["dates"], np.datetime64(t["entry_date"]))); x = int(np.searchsorted(s["dates"], np.datetime64(t["exit_date"])))
                best = (s["c"][e+1:x+1].max() / t["entry_price"] - 1) * 100 if x > e else 0
                if best >= 15: gb.append((best, t["gross_ret_pct"], t["exit_reason"]))
            G = pd.DataFrame(gb, columns=["best", "exit", "why"]); G["give"] = G.best - G.exit
            line += (f"\n  armed (best close>=+15%): {len(G)}, exit avg {G.exit.mean():.1f}%, give-back median {G.give.median():.1f} pts, "
                     f"90th pct {G.give.quantile(.9):.1f}, max {G.give.max():.1f}; best>=+40% then exit <+20%: {((G.best>=40)&(G.exit<20)).sum()}")
        out.append(line)
txt = "\n".join(out); print(txt); open(os.path.join(HERE, "results_stress.txt"), "w").write(txt + "\n")
