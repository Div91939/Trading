"""Is the production path (fixed alphabetical tie-break) special? Re-run LIVE and
FINAL under fixed (same every day) random name orders and reverse-alphabetical."""
import os, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B, run_wf as R
from run_wf import D, np, pd
ORDER = {"MOM": 0, "REV": 1, "REBOUND": 2}; ORIG = D._rank
RULES = {"LIVE": {}, "FINAL": dict(lock=8.0, trail_k=6.0)}
def go(rankf):
    D._rank = rankf; r = {}
    for nm, p in RULES.items():
        c, o, _ = B.run_book(R.ST, p)
        r[nm] = (sum(t["pnl_rs"] for t in c) + sum(t["unrealized_pnl_rs"] for t in o)) / 1e5
    return r
rows = [("alphabetical (production)", go(ORIG))]
rows.append(("reverse alphabetical", go(lambda c, p: sorted(c, key=lambda x: (ORDER[x["signal"]], x["universe"] != "combined", [-ord(ch) for ch in x["name"]])))))
for s in range(20):
    rows.append((f"fixed random order {s}", go(lambda c, p, s=s: sorted(c, key=lambda x: (ORDER[x["signal"]], x["universe"] != "combined", zlib.crc32(f"{s}|{x['name']}".encode()))))))
X = pd.DataFrame([dict(order=k, live=v["LIVE"], final=v["FINAL"], diff=v["FINAL"] - v["LIVE"]) for k, v in rows])
txt = X.round(2).to_string(index=False) + f"\n\nfixed random orders: live mean {X.live[2:].mean():.2f} sd {X.live[2:].std():.2f}; final mean {X.final[2:].mean():.2f}; diff mean {X['diff'][2:].mean():+.2f}, final better in {(X['diff'][2:]>0).mean()*100:.0f}%"
print(txt); open(os.path.join(HERE, "results_fixed_order.txt"), "w").write(txt + "\n")
