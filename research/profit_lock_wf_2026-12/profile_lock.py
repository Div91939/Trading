"""Profile the live ratchet's +15% arm / +9% lock on the live book (Jul 2022 ->)."""
import os, sys, time, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun")); os.chdir(REPO)
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
import dryrun_update as D
t0 = time.time()
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
print("collect", round(time.time() - t0, 1), "s;", len(ST), "stocks")
pickle.dump(ST, open("/tmp/stocks.pkl", "wb"))
t0 = time.time()
closed, openp, _, sk = D.run_book(ST, start_date="2022-07-01")
print("book", round(time.time() - t0, 1), "s;", len(closed), "closed", len(openp), "open", len(sk), "skipped")
BY = {(s["universe"], s["name"]): s for s in ST}
rows = []
for t in closed:
    s = BY[(t["universe"], t["stock"])]
    e = int(np.searchsorted(s["dates"], np.datetime64(t["entry_date"])))
    x = int(np.searchsorted(s["dates"], np.datetime64(t["exit_date"])))
    E = t["entry_price"]
    hi = s["h"][e+1:x+1]; cl = s["c"][e+1:x+1]
    arm_k = next((k for k, v in enumerate(hi, 1) if v >= E * 1.15), None)
    rows.append(dict(reason=t["exit_reason"], ret=t["ret_pct"], days=t["exit_day"], sig=t["signal"],
                     uni=t["universe"], yr=pd.Timestamp(t["entry_date"]).year,
                     mfe_c=(cl.max() / E - 1) * 100 if len(cl) else 0, mfe_h=(hi.max() / E - 1) * 100 if len(hi) else 0,
                     arm_k=arm_k, atr=s["atr_pct"][e],
                     armed_close=(cl[arm_k-1] / E - 1) * 100 if arm_k else np.nan,
                     closed15=bool((cl >= E * 1.15).any())))
T = pd.DataFrame(rows); T.to_pickle("/tmp/live_trades.pkl")
print(T.groupby("reason").agg(n=("ret", "size"), avg=("ret", "mean"), med=("ret", "median"),
      mfe_c=("mfe_c", "median"), mfe_h=("mfe_h", "median"), days=("days", "median")).round(2))
A = T[T.arm_k.notna()]
print("\nARMED trades:", len(A), f"({len(A)/len(T)*100:.1f}%) avg {A.ret.mean():.2f}")
print("armed via a close >= +15% at some point:", A.closed15.mean().round(3))
L = T[T.reason == "profit_lock"]
print("\nPROFIT_LOCK exits:", len(L))
print(" giveback (best close - exit) median %.1f pts, mean %.1f" % ((L.mfe_c - L.ret).median(), (L.mfe_c - L.ret).mean()))
print(" best close quantiles:", L.mfe_c.quantile([.1, .25, .5, .75, .9]).round(1).tolist())
print(" best high  quantiles:", L.mfe_h.quantile([.1, .25, .5, .75, .9]).round(1).tolist())
print(" never CLOSED at/above +15% (armed only on an intraday wick):", (~L.closed15).mean().round(3))
print(" exit ret quantiles:", L.ret.quantile([.05, .25, .5, .75, .95]).round(1).tolist())
print(" days from arm to exit median:", (L.days - L.arm_k).median())
print(" 3xATR trail width median among armed: %.1f%%" % (3 * A.atr).median())
print(" peak close needed before trail > lock (median ATR): +%.1f%%" % ((1.09 / (1 - 3 * A.atr.median() / 100) - 1) * 100))
for y, g in T.groupby("yr"):
    l = g[g.reason == "profit_lock"]
    print(y, "n", len(g), "armed %.1f%%" % (g.arm_k.notna().mean()*100), "lock exits %d avg %.2f" % (len(l), l.ret.mean()),
          "trail_stop avg %.2f" % g[g.reason=="trail_stop"].ret.mean())
