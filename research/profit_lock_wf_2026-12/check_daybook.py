import pickle, time, os
import daybook as B
from daybook import D
ST = pickle.load(open("/tmp/stocks.pkl", "rb"))
a = D.run_book(ST, start_date="2022-07-01"); aa = D.run_addons(ST, a[0], a[1])
t = time.time(); b = B.run(ST, {}); print("day engine s", round(time.time() - t, 2))
key = lambda t: (t["stock"], str(t["entry_date"])[:10], str(t["exit_date"])[:10], t["exit_reason"], round(t["ret_pct"], 6))
A = sorted(map(key, a[0])); Bk = sorted(map(key, b[0]))
print("closed identical:", A == Bk, len(A), len(Bk))
if A != Bk:
    sa, sb = set(A), set(Bk); print("only live:", sorted(sa - sb)[:8]); print("only day:", sorted(sb - sa)[:8])
print("open identical:", sorted((x["stock"], round(x["unrealized_pct"], 6)) for x in a[1]) == sorted((x["stock"], round(x["unrealized_pct"], 6)) for x in b[1]))
print("addons identical:", sorted(round(x["pnl_rs"], 4) for x in aa[0]) == sorted(round(x["pnl_rs"], 4) for x in b[2]))
