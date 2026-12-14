"""Fire table: for every stock/bar of both universes, which production signals
fire (REV, MOM, SURGE, A1, A5, SPRED, REBOUND) plus quality features known at
that close. Saved to /tmp/fires.pkl with the per-stock price arrays (daybook
format) so experiments can rebuild `fired` with any entry rule."""
import os, sys, pickle, time
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "dryrun")); os.chdir(REPO)
import numpy as np, pandas as pd, warnings; warnings.filterwarnings("ignore")
import dryrun_update as D, Combined as C, Smallcap as S, grading as GR
t0 = time.time()
ctx = GR.build_market_context()
D.ARTIFACTS[:] = []
stocks = []
def finish(universe, name, df, sig, feats):
    probe = D._stock(universe, name, df, [True] * len(df))     # quarantine mask via the engine's own rule
    s = probe; s["quar"] = np.array([f is None for f in probe["fired"]])
    s["sig"] = sig; s["feat"] = feats; s["fired"] = [None] * len(df)
    stocks.append(s)
def common_feats(df, c, i_range, mk):
    h, l = df["High"].values.astype(float), df["Low"].values.astype(float)
    pc = np.r_[np.nan, c[:-1]]
    lc = (h == l) & (c < pc)                                     # locked lower circuit day
    lc20 = pd.Series(lc.astype(float)).rolling(20).sum().values
    uc = (h == l) & (c > pc)
    dates = pd.to_datetime(df["Date"].values)
    f = dict(lc20=lc20, uc=uc,
             mkt_dd20=np.array([GR._at(ctx["mkt_dd20"], d) for d in dates]),
             mkt_vol20=np.array([GR._at(ctx["mkt_vol20"], d) for d in dates]),
             mkt_10d=np.array([GR._at(ctx["mkt_10d"], d) for d in dates]))
    return f
for name, cfg in C.STOCKS.items():
    path = os.path.join(REPO, cfg["csv_path"])
    if not os.path.exists(path): continue
    df = D._load_csv(path)
    if len(df) < 280: continue
    ind = C.compute_indicators(df); n = len(df); c = df["Close"].values.astype(float)
    sigs = cfg.get("Signals", "BOTH")
    sig = [set() for _ in range(n)]; gradeA = np.full(n, "", object)
    revmask = np.zeros(n, bool)
    for i in range(252, n):
        if sigs in ("REV", "BOTH") and C.check_rev(ind, i): sig[i].add("REV"); revmask[i] = True
        if sigs in ("MOM", "BOTH") and C.check_mom(ind, i): sig[i].add("MOM")
        if C.check_surge(ind, i): sig[i].add("SURGE")
        reb, _ = C.check_rebound(ind, i)
        if not reb and np.isfinite(ind["dd_20d"][i]) and ind["dd_20d"][i] <= C.REBOUND_TRIGGER_DD20:
            p = C.rebound_probability(ind, i); reb = np.isfinite(p) and p >= C.REBOUND_THRESHOLD
        if reb: sig[i].add("REBOUND")
    for i in np.where(revmask)[0]:
        g, sc, _ = GR.grade("Combined", "REV", ind, i, pd.Timestamp(df["Date"].iloc[i]), ctx, revmask)
        gradeA[i] = g or ""
    f = common_feats(df, c, None, None); f["grade"] = gradeA
    f["atr"] = np.asarray(ind.get("atr_pct", np.full(n, np.nan)), float)
    finish("combined", name, df, sig, f)
print("combined", len(stocks), round(time.time() - t0), "s", flush=True)
for name, cfg in S.load_universe().items():
    if name in S.EXCLUDE: continue
    path = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
    if not os.path.exists(path): continue
    df = D._load_csv(path); ok, _ = S.data_quality_ok(df)
    if not ok or len(df) < 280: continue
    F = S.compute_indicators(df); n = len(df); c = df["Close"].values.astype(float)
    sig = [set() for _ in range(n)]; gradeA = np.full(n, "", object); revmask = np.zeros(n, bool)
    for i in range(252, n):
        if S.check_rev(F, i): sig[i].add("REV"); revmask[i] = True
        if S.check_mom(F, i): sig[i].add("MOM")
        if S.check_surge(F, i): sig[i].add("SURGE")
        if S.check_a1(F, i): sig[i].add("A1")
        if S.check_a5(F, i): sig[i].add("A5")
        if S.check_spred(F, i): sig[i].add("SPRED")
        reb, _ = S.check_rebound(F, i)
        if reb: sig[i].add("REBOUND")
    for i in np.where(revmask)[0]:
        g, sc, _ = GR.grade("Smallcap", "REV", F, i, pd.Timestamp(df["Date"].iloc[i]), ctx, revmask)
        gradeA[i] = g or ""
    f = common_feats(df, c, None, None); f["grade"] = gradeA; f["atr"] = np.asarray(F["atr_pct"], float)
    finish("smallcap", name, df, sig, f)
print("all", len(stocks), round(time.time() - t0), "s")
pickle.dump(stocks, open("/tmp/fires.pkl", "wb"))
cnt = pd.Series([x for s in stocks for i in range(len(s["sig"])) if not s["quar"][i] and pd.Timestamp(s["dates"][i]) >= pd.Timestamp("2022-07-01") for x in s["sig"][i]]).value_counts()
print(cnt)
