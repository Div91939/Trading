"""Signals as seen at 9:15: on day i, the bar is replaced by its OPEN
(open = high = low = close = that day's open, volume 0); history before day i
is real. REV/MOM rules are the live ones (Combined.py / Smallcap.py),
evaluated at i on a trailing WIN-bar window. Cached to morning_fires.pkl.
mode "real" = same window but the real bar (validation: must reproduce the
dry run's own fires)."""
import os, sys, pickle
from multiprocessing import Pool
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd, warnings
warnings.filterwarnings("ignore")
import dryrun_update as D
C, S = D.C, D.S
WIN = 330
FROM = pd.Timestamp("2022-06-01")


def jobs():
    out = []
    for name, cfg in C.STOCKS.items():
        p = os.path.join(REPO, cfg["csv_path"])
        if os.path.exists(p):
            out.append(("combined", name, p, cfg.get("Signals", "BOTH")))
    for name, cfg in S.load_universe().items():
        if name in S.EXCLUDE:
            continue
        p = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
        if os.path.exists(p):
            out.append(("smallcap", name, p, "BOTH"))
    return out


def one(args):
    uni, name, path, sigs, mode = args
    df = D._load_csv(path)
    if len(df) < 280 or (uni == "smallcap" and not S.data_quality_ok(df)[0]):
        return (uni, name), None
    fired = {}
    start = max(252, int(np.searchsorted(df["Date"].values, np.datetime64(FROM))))
    for i in range(start, len(df)):
        w = df.iloc[max(0, i - WIN + 1): i + 1].copy().reset_index(drop=True)
        k = len(w) - 1
        if mode == "morning":
            o = w.at[k, "Open"]
            w.loc[k, ["High", "Low", "Close"]] = o
            w.loc[k, "Volume"] = 0
        if uni == "combined":
            ind = C.compute_indicators(w)
            if sigs in ("REV", "BOTH") and C.check_rev(ind, k):
                fired[i] = "REV"
            elif sigs in ("MOM", "BOTH") and C.check_mom(ind, k):
                fired[i] = "MOM"
        else:
            F = S.compute_indicators(w)
            if S.check_rev(F, k):
                fired[i] = "REV"
            elif S.check_mom(F, k):
                fired[i] = "MOM"
    return (uni, name), fired


if __name__ == "__main__":
    mode = sys.argv[1]
    js = [j + (mode,) for j in jobs()]
    if len(sys.argv) > 2:
        js = js[: int(sys.argv[2])]
    with Pool(8) as p:
        res = dict(p.map(one, js, chunksize=1))
    pickle.dump(res, open(os.path.join(HERE, f"fires_{mode}.pkl"), "wb"))
    print(mode, sum(len(v) for v in res.values() if v), "fires")
