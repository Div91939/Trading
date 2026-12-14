import pickle, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import qbook as Q
from qbook import D, np, pd
FS = pickle.load(open("/tmp/fires.pkl", "rb"))
ST = pickle.load(open("/tmp/stocks.pkl", "rb"))
a = D.run_book(ST, start_date="2022-07-01")
L, Dl = Q.run(FS, Q.prod_rule, {}, slots=50)
ka = sorted((t["stock"], str(t["entry_date"])[:10], t["exit_reason"], round(t["ret_pct"], 6)) for t in a[0])
kb = sorted((r.stock, str(r.entry_date)[:10], r.reason, round(r.ret, 6)) for r in L[L.status == "closed"].itertuples())
print("identical:", ka == kb, len(ka), len(kb), "| open", len(a[1]), (L.status == "open").sum())
if ka != kb:
    print(sorted(set(ka) - set(kb))[:5]); print(sorted(set(kb) - set(ka))[:5])
