"""Build the full historical trade set (production signal rules + user's exit
rule) with day-0 features from five families. Everything a feature uses is
known at the close of the entry day. Output: trades.pkl"""
import os, sys, warnings
warnings.filterwarnings("ignore")
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(REPO)   # Smallcap.py reads universe_manifest.csv relative to the repo root
sys.path.insert(0, REPO); sys.path.insert(0, os.path.join(REPO, "dryrun"))
import numpy as np, pandas as pd
import dryrun_update as D
import Combined as C, Smallcap as S

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trades.pkl")
# ── 1. trades, exactly as the dry-run engine would have taken them ──────────
# This study used the ORIGINAL frictionless engine: every fire taken (no
# capital cap), stops fill exactly at the stop, no circuit locks, no charges.
# The engine now models all of those (research/live_realism_2026-12/); switch
# them off here so this study reproduces exactly (5,517 trades, +2.87% avg).
D.GAP_AWARE_STOPS, D.CIRCUIT_LOCKS, D.CHARGES_ON = False, False, False
D.SPLIT_QUARANTINE = False   # added to the engine after this study ran
D.COMBINED_REBOUND = True                     # engine default changed after this study ran
D.TRAIL_MODE, D.TRAIL_PCT = "fixed", 2.0      # engine default changed after this study ran
D.EXIT_MODE = "legacy"                        # engine default changed after this study ran
closed, _, _, _, _, _ = D.run_all(start_date="1990-01-01", max_open=None)
T = pd.DataFrame(closed)
T["entry_date"] = pd.to_datetime(T["entry_date"]); T["exit_date"] = pd.to_datetime(T["exit_date"])
print("trades:", len(T), T.groupby(["universe", "signal"]).size().to_dict())

# ── 2. raw price series per stock (same files/filters as the engine) ───────
series = {}
for name, cfg in C.STOCKS.items():
    p = os.path.join(REPO, cfg["csv_path"])
    if os.path.exists(p): series[("combined", name)] = D._load_csv(p)
for name, cfg in S.load_universe().items():
    p = cfg["csv_path"] if os.path.isabs(cfg["csv_path"]) else os.path.join(REPO, cfg["csv_path"])
    if os.path.exists(p): series[("smallcap", name)] = D._load_csv(p)

def stock_feats(df):
    c, h, l, o, v = (df[k].values.astype(float) for k in ("Close", "High", "Low", "Open", "Volume"))
    s = pd.Series(c); n = len(c)
    r = lambda k: np.r_[np.full(k, np.nan), c[k:] / c[:-k] * 100 - 100]
    lr = np.r_[np.nan, np.diff(np.log(np.maximum(c, 1e-9)))]
    tr = np.maximum(h - l, np.maximum(abs(h - np.r_[np.nan, c[:-1]]), abs(l - np.r_[np.nan, c[:-1]])))
    F = pd.DataFrame(dict(
        # A. snapshot
        r1=r(1), r2=r(2), r3=r(3), r5=r(5), r10=r(10), r20=r(20),
        gap=np.r_[np.nan, o[1:] / c[:-1] * 100 - 100],
        clspos=np.where(h > l, (c - l) / (h - l), np.nan),
        atr=pd.Series(tr).rolling(14).mean().values / c * 100,
        volr=v / pd.Series(v).rolling(20).mean().values,
        px_ma20=c / s.rolling(20).mean().values * 100 - 100,
        px_ma50=c / s.rolling(50).mean().values * 100 - 100,
        # B. longer lead-up / where in its bigger cycle the stock is
        r60=r(60), r120=r(120), r250=r(250),
        of_hi252=c / pd.Series(h).rolling(252, min_periods=120).max().values * 100,
        up_lo252=c / pd.Series(l).rolling(252, min_periods=120).min().values * 100 - 100,
        rv20=pd.Series(lr).rolling(20).std().values * np.sqrt(252) * 100,
        rv120=pd.Series(lr).rolling(120).std().values * np.sqrt(252) * 100,
        dd60=c / s.rolling(60).max().values * 100 - 100,
        eff40=np.abs(r(40)) / (pd.Series(np.abs(lr)).rolling(40).sum().values * 100 + 1e-9),
        up_days20=pd.Series((lr > 0).astype(float)).rolling(20).mean().values,
        big_dn60=pd.Series((lr < -0.05).astype(float)).rolling(60).sum().values,
        ma_stack=((s.rolling(20).mean() > s.rolling(50).mean()) &
                  (s.rolling(50).mean() > s.rolling(200).mean())).astype(float).values,
    ))
    F["rv_ratio"] = F.rv20 / F.rv120
    F["date"] = df["Date"].values
    return F

FEATS = {k: stock_feats(df) for k, df in series.items()}
SNAP = ["r1", "r2", "r3", "r5", "r10", "r20", "gap", "clspos", "atr", "volr", "px_ma20", "px_ma50"]
LEAD = ["r60", "r120", "r250", "of_hi252", "up_lo252", "rv20", "rv120", "rv_ratio", "dd60",
        "eff40", "up_days20", "big_dn60", "ma_stack"]

# ── 3. per-trade: day-0 features + the path (for archetype labels) ─────────
rows = []
for t in T.itertuples():
    df = series[(t.universe, t.stock)]; F = FEATS[(t.universe, t.stock)]
    i = int(np.searchsorted(df["Date"].values, np.datetime64(t.entry_date)))
    e = t.entry_price; k = int(t.exit_day)
    hi = df["High"].values[i + 1:i + k + 1] / e * 100 - 100
    lo = df["Low"].values[i + 1:i + k + 1] / e * 100 - 100
    cl = df["Close"].values[i + 1:i + k + 1] / e * 100 - 100
    armed = np.where(hi >= 7)[0]
    arm_day = int(armed[0]) + 1 if len(armed) else np.nan
    pre = lo[:int(arm_day)] if len(armed) else lo
    d = dict(idx=t.Index, entry_i=i,
             arm_day=arm_day, mae_pre_arm=float(pre.min()) if len(pre) else 0.0,
             mfe=float(hi.max()) if len(hi) else 0.0,
             d1=cl[0] if len(cl) > 0 else np.nan, d3=cl[2] if len(cl) > 2 else cl[-1] if len(cl) else np.nan)
    d.update({c: F[c].iat[i] for c in SNAP + LEAD})
    rows.append(d)
X = pd.DataFrame(rows).set_index("idx")
T = T.join(X)

# archetype labels (rule-based reconstruction of the 6 clustered shapes)
def arche(t):
    if t.exit_reason == "trail_stop":
        if t.ret_pct >= 15: return "Explosive Runner"
        if t.mae_pre_arm <= -4: return "Dip-then-Climb"
        return "Fast Straight Climb"
    if t.exit_reason == "hard_stop_10pct":
        return "Fast Crash to Stop" if t.exit_day <= 5 else "Slow Bleed to Stop"
    return "Choppy/Long Grind"
T["arch"] = T.apply(arche, axis=1)
T["win"] = (T.ret_pct > 0).astype(int)

# ── 4. market / universe context, per universe, from all stocks' closes ────
for u in ("combined", "smallcap"):
    px = pd.DataFrame({n: df.set_index("Date")["Close"] for (uu, n), df in series.items() if uu == u}).sort_index()
    ret = px.pct_change(fill_method=None)
    idx = (1 + ret.mean(axis=1).fillna(0)).cumprod()
    ctx = pd.DataFrame(dict(
        m_r5=idx.pct_change(5) * 100, m_r20=idx.pct_change(20) * 100,
        m_dd60=(idx / idx.rolling(60).max() - 1) * 100,
        m_vol20=ret.mean(axis=1).rolling(20).std() * np.sqrt(252) * 100,
        m_breadth50=(px > px.rolling(50).mean()).sum(axis=1) / px.notna().sum(axis=1) * 100,
    ))
    m = T.universe == u
    T.loc[m, list(ctx.columns)] = ctx.reindex(T.loc[m, "entry_date"]).values
MKT = ["m_r5", "m_r20", "m_dd60", "m_vol20", "m_breadth50"]

# ── 5. memory features: only trades already CLOSED before this entry ───────
T = T.sort_values("entry_date").reset_index(drop=True)
mem = []
for t in T.itertuples():
    past = T[(T.exit_date < t.entry_date)]
    own = past[(past.stock == t.stock) & (past.universe == t.universe)]
    own_sig = own[own.signal == t.signal]
    uni = past[past.universe == t.universe]
    rec = uni[uni.exit_date >= t.entry_date - pd.Timedelta(days=60)]
    # in-flight cohort: same-universe trades entered in the last ~3 weeks,
    # marked to THIS day's close (or their realized exit if already closed)
    coh = T[(T.universe == t.universe) & (T.entry_date < t.entry_date) &
            (T.entry_date >= t.entry_date - pd.Timedelta(days=21))]
    marks = []
    for c in coh.itertuples():
        if c.exit_date <= t.entry_date: marks.append(c.ret_pct); continue
        df = series[(c.universe, c.stock)]
        j = int(np.searchsorted(df["Date"].values, np.datetime64(t.entry_date), side="right")) - 1
        marks.append(df["Close"].values[j] / c.entry_price * 100 - 100)
    fires_today = ((T.universe == t.universe) & (T.entry_date == t.entry_date)).sum()
    mem.append(dict(
        own_n=len(own), own_win=own.win.mean() if len(own) else np.nan,
        own_ret=own.ret_pct.mean() if len(own) else np.nan,
        own_last=own.ret_pct.iloc[-1] if len(own) else np.nan,
        own_sig_win=own_sig.win.mean() if len(own_sig) >= 2 else np.nan,
        own_sig_ret=own_sig.ret_pct.mean() if len(own_sig) >= 2 else np.nan,
        own_crash=(own.arch == "Fast Crash to Stop").mean() if len(own) else np.nan,
        days_since_own=(t.entry_date - own.exit_date.max()).days if len(own) else np.nan,
        rec_win=rec.win.mean() if len(rec) >= 5 else np.nan,
        rec_ret=rec.ret_pct.mean() if len(rec) >= 5 else np.nan,
        coh_n=len(coh), coh_mark=np.mean(marks) if marks else np.nan,
        coh_pos=np.mean(np.array(marks) > 0) if marks else np.nan,
        fires_today=fires_today,
    ))
T = T.join(pd.DataFrame(mem))
MEM = ["own_n", "own_win", "own_ret", "own_last", "own_sig_win", "own_sig_ret", "own_crash",
       "days_since_own", "rec_win", "rec_ret"]
COH = ["coh_n", "coh_mark", "coh_pos", "fires_today"]

# ── 6. analog features: k nearest PAST trades (closed before entry) by the
#    shape of the lead-up, standardized with past-pool stats only ──────────
AN_VARS = ["r1", "r3", "r5", "r10", "r20", "r60", "of_hi252", "atr", "rv_ratio", "px_ma20"]
K = 40
an = []
Z = T[AN_VARS].values.astype(float)
for j, t in enumerate(T.itertuples()):
    pool = np.where((T.exit_date < t.entry_date).values & (T.signal == t.signal).values)[0]
    pool = pool[~np.isnan(Z[pool]).any(axis=1)]
    if len(pool) < 100 or np.isnan(Z[j]).any():
        an.append(dict(an_win=np.nan, an_ret=np.nan, an_crash=np.nan, an_runner=np.nan)); continue
    mu, sd = Z[pool].mean(0), Z[pool].std(0) + 1e-9
    dist = (((Z[pool] - mu) / sd - (Z[j] - mu) / sd) ** 2).sum(1)
    nn = pool[np.argsort(dist)[:K]]
    sub = T.iloc[nn]
    an.append(dict(an_win=sub.win.mean(), an_ret=sub.ret_pct.mean(),
                   an_crash=(sub.arch == "Fast Crash to Stop").mean(),
                   an_runner=(sub.arch == "Explosive Runner").mean()))
T = T.join(pd.DataFrame(an))
AN = ["an_win", "an_ret", "an_crash", "an_runner"]

T.attrs["families"] = dict(SNAP=SNAP, LEAD=LEAD, MKT=MKT, MEM=MEM, COH=COH, AN=AN)
T.to_pickle(OUT)
print(T.groupby("arch").agg(n=("ret_pct", "size"), avg=("ret_pct", "mean"), win=("win", "mean")).round(3))
print("date range:", T.entry_date.min().date(), "->", T.entry_date.max().date())
