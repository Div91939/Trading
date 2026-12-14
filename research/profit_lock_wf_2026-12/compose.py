"""Exit composition and risk for live vs finalists on the production tie-break."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import daybook as B, run_wf as R
from run_wf import D, np, pd
pd.set_option("display.width", 250)
RULES = dict(a for a in [(x.split("=")[0], eval(x.split("=", 1)[1])) for x in sys.argv[1:]]) if len(sys.argv) > 1 else {
    "LIVE": {}, "H15→L7|T5": dict(lock=7.0, trail_k=5.0), "H15→L6|T5": dict(lock=6.0, trail_k=5.0)}
out = []
for nm, p in RULES.items():
    c, o, sk = B.run_book(R.ST, p)
    ac, ao, _ = D.run_addons(R.ST, c, o)
    M = pd.DataFrame(c)
    g = M.groupby("exit_reason").agg(n=("ret_pct", "size"), avg=("ret_pct", "mean"), days=("exit_day", "median"))
    g["share%"] = g.n / len(M) * 100
    eq = M.sort_values("exit_date").set_index("exit_date").pnl_rs.cumsum()
    A = pd.DataFrame(ac); pa = A.groupby(["stock", "parent_entry_date"]).pnl_rs.sum().sort_values(ascending=False)
    out += [f"\n=== {nm}: closed {len(M)}, open {len(o)}, skipped(book full) {sum(1 for s in sk if s['reason']=='book_full')}",
            g.round(2).to_string(),
            f"realized main P&L {M.pnl_rs.sum()/1e5:.2f}L; worst realized drawdown {(eq - eq.cummax()).min()/1e5:.2f}L; "
            f"worst trade {M.ret_pct.min():.1f}%; 5th pct {M.ret_pct.quantile(.05):.1f}%",
            f"add-ons closed {len(A)}: P&L {A.pnl_rs.sum()/1e5:.2f}L, top-10 parents {pa.head(10).sum()/1e5:.2f}L, rest {pa.iloc[10:].sum()/1e5:.2f}L"]
txt = "\n".join(out); print(txt)
