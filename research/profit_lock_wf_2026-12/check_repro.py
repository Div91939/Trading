import pickle, time, numpy as np, lockwf as W, dryrun_update as D
ST = pickle.load(open("/tmp/stocks.pkl", "rb"))
a = D.run_book(ST, start_date="2022-07-01"); aa = D.run_addons(ST, a[0], a[1])
W.install(); t = time.time(); b = W.run(ST, {}); print("run s", round(time.time() - t, 2))
key = lambda t: (t["stock"], str(t["entry_date"]), str(t["exit_date"]), t["exit_reason"], round(t["ret_pct"], 6))
print("closed identical:", [key(x) for x in a[0]] == [key(x) for x in b[0]], len(a[0]))
print("open identical:", [(x["stock"], round(x["unrealized_pct"], 6)) for x in a[1]] == [(x["stock"], round(x["unrealized_pct"], 6)) for x in b[1]])
print("addons identical:", [round(x["pnl_rs"], 4) for x in aa[0]] == [round(x["pnl_rs"], 4) for x in b[2]], len(aa[0]))
# confirm=2 path with lock as separate floor must equal live when confirm=1 semantics... sanity: confirm=1 vs lockv path
