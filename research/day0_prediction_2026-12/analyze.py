"""Purged expanding-window walk-forward: train on trades CLOSED before Jan 1 of
the test year, test on trades ENTERED in that year. Retrain every fold."""
import os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import cross_val_predict
from sklearn.metrics import roc_auc_score

SP = os.path.dirname(os.path.abspath(__file__))
T = pd.read_pickle(os.path.join(SP, "trades.pkl"))
FAM = T.attrs["families"]
T["is_comb"] = (T.universe == "combined").astype(float)
for s in ("REV", "MOM", "REBOUND"): T[f"sig_{s}"] = (T.signal == s).astype(float)
BASE = ["is_comb", "sig_REV", "sig_MOM", "sig_REBOUND"]
T["year"] = T.entry_date.dt.year
YEARS = [2023, 2024, 2025, 2026]
T["stop"] = (T.exit_reason == "hard_stop_10pct").astype(int)
T["crash"] = (T.arch == "Fast Crash to Stop").astype(int)

def gbm(): return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.04, max_iter=250,
                                                 min_samples_leaf=60, l2_regularization=1.0, random_state=0)
def lr(): return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(C=0.3, max_iter=2000))

def walk(cols, target="win", model=gbm, keep=(1/3, 2/3)):
    """Returns OOS predictions + per-year AUC + filter economics where the
    cut threshold comes from TRAINING-set CV predictions (no test peeking)."""
    out = []; aucs = {}
    for y in YEARS:
        tr = T[T.exit_date < pd.Timestamp(f"{y}-01-01")]; te = T[T.year == y]
        if len(te) < 50: continue
        m = model().fit(tr[cols], tr[target])
        p_te = m.predict_proba(te[cols])[:, 1]
        p_tr = cross_val_predict(model(), tr[cols], tr[target], cv=5, method="predict_proba")[:, 1]
        cuts = {q: np.quantile(p_tr, q) for q in keep}
        aucs[y] = roc_auc_score(te[target], p_te)
        out.append(pd.DataFrame(dict(p=p_te, **{f"cut{q:.2f}": cuts[q] for q in keep}), index=te.index))
    return pd.concat(out), aucs

def econ(P, flip=False):
    """flip=True when the score predicts BAD (stop/crash): keep LOW scores."""
    d = T.loc[P.index].copy(); d["p"] = P.p
    rows = {"all": d}
    for c in [c for c in P.columns if c.startswith("cut")]:
        q = float(c[3:]); keepmask = (d.p < P[c]) if flip else (d.p >= P[c])
        lab = (f"skip worst {q:.0%}" if not flip else f"skip worst {1-q:.0%}") if True else ""
        rows[f"{'keep' if not flip else 'keep'} {'top' if not flip else 'safest'} (thr q{q:.2f})"] = d[keepmask]
    res = []
    for k, s in rows.items():
        res.append(dict(set=k, n=len(s), win=s.win.mean() * 100, avg=s.ret_pct.mean(), med=s.ret_pct.median(),
                        total=s.ret_pct.sum(), stop=s.stop.mean() * 100, crash=s.crash.mean() * 100))
    return pd.DataFrame(res).set_index("set").round(2)

pd.set_option("display.width", 200)
print("Trades per test year:", T[T.year.isin(YEARS)].groupby("year").size().to_dict())
print("OOS base rates: win %.1f%%  stop %.1f%%  avg %.2f%%" % (
    T[T.year.isin(YEARS)].win.mean()*100, T[T.year.isin(YEARS)].stop.mean()*100, T[T.year.isin(YEARS)].ret_pct.mean()))

# ── 1. univariate: which single day-0 features carry signal, consistently? ──
print("\n=== 1. Univariate OOS AUC vs win, per year (sign-aligned on training data) ===")
allf = sum(FAM.values(), [])
uni = []
for f in allf:
    r = {}
    for y in YEARS:
        tr = T[(T.exit_date < pd.Timestamp(f"{y}-01-01"))].dropna(subset=[f]); te = T[T.year == y].dropna(subset=[f])
        if len(te) < 50 or tr[f].nunique() < 2: continue
        sgn = 1 if roc_auc_score(tr.win, tr[f]) >= 0.5 else -1     # direction learned on train only
        r[y] = roc_auc_score(te.win, sgn * te[f])
    if r: uni.append(dict(feat=f, fam=[k for k, v in FAM.items() if f in v][0], mean=np.mean(list(r.values())),
                          min=np.min(list(r.values())), **{str(k): v for k, v in r.items()}))
U = pd.DataFrame(uni).sort_values("mean", ascending=False).set_index("feat").round(3)
print(U.head(20).to_string())

# ── 2. feature-family ladder ───────────────────────────────────────────────
print("\n=== 2. Feature-set ladder (GBM, target=win). OOS AUC per year ===")
SETS = {
    "A snapshot (old day-0)": FAM["SNAP"],
    "B lead-up only": FAM["LEAD"],
    "C market only": FAM["MKT"],
    "D own-stock memory only": FAM["MEM"],
    "E in-flight cohort only": FAM["COH"],
    "F analogs (kNN) only": FAM["AN"],
    "A+B": FAM["SNAP"] + FAM["LEAD"],
    "A+B+C": FAM["SNAP"] + FAM["LEAD"] + FAM["MKT"],
    "A+B+C+D+E": FAM["SNAP"] + FAM["LEAD"] + FAM["MKT"] + FAM["MEM"] + FAM["COH"],
    "ALL": allf,
}
ladder, preds = [], {}
for name, cols in SETS.items():
    P, a = walk(BASE + cols)
    preds[name] = P
    ladder.append(dict(set=name, n_feat=len(cols), pooled=roc_auc_score(T.loc[P.index, "win"], P.p),
                       **{str(k): v for k, v in a.items()}))
print(pd.DataFrame(ladder).set_index("set").round(3).to_string())

print("\n=== 2b. Same ladder with logistic regression (robustness check) ===")
lad2 = []
for name in ["A snapshot (old day-0)", "A+B+C", "A+B+C+D+E", "ALL"]:
    P, a = walk(BASE + SETS[name], model=lr)
    lad2.append(dict(set=name, pooled=roc_auc_score(T.loc[P.index, "win"], P.p), **{str(k): v for k, v in a.items()}))
print(pd.DataFrame(lad2).set_index("set").round(3).to_string())

# ── 3. targeted: predicting the hard stop / the fast crash specifically ────
print("\n=== 3. Predicting the BAD shapes (GBM, ALL features) ===")
for tgt in ("stop", "crash"):
    P, a = walk(BASE + allf, target=tgt)
    print(f"{tgt:6s} pooled AUC {roc_auc_score(T.loc[P.index, tgt], P.p):.3f}  per-year",
          {k: round(v, 3) for k, v in a.items()})

# ── 4. 6-class archetype ───────────────────────────────────────────────────
print("\n=== 4. 6-class archetype at day 0 (GBM) ===")
for name in ["A snapshot (old day-0)", "ALL"]:
    hits, base = [], []
    for y in YEARS:
        tr = T[T.exit_date < pd.Timestamp(f"{y}-01-01")]; te = T[T.year == y]
        m = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.04, max_iter=250, min_samples_leaf=60,
                                           random_state=0).fit(tr[BASE + SETS[name]], tr.arch)
        hits += list(m.predict(te[BASE + SETS[name]]) == te.arch)
        base += list(te.arch == tr.arch.mode()[0])
    print(f"{name:28s} acc {np.mean(hits)*100:.1f}%   majority-class baseline {np.mean(base)*100:.1f}%")

# ── 5. economics: does a stricter, model-filtered signal make more money? ──
print("\n=== 5. Filter economics, OOS 2023-2026 pooled (thresholds from TRAIN only) ===")
for name in ["A snapshot (old day-0)", "A+B+C", "ALL"]:
    print(f"\n-- {name} --"); print(econ(preds[name]).to_string())

# per-year / per-universe / per-signal stability of the best filter
best = "ALL"
P = preds[best]; d = T.loc[P.index].copy(); d["keep"] = d.index.isin(P.index[P.p >= P["cut0.33"]])
print(f"\n=== 6. Stability of '{best}' skip-bottom-third filter: avg ret kept vs skipped ===")
for g in ["year", "universe", "signal"]:
    s = d.groupby([g, "keep"]).ret_pct.agg(["size", "mean"]).unstack().round(2)
    s.columns = [f"{a}_{'kept' if b else 'skipped'}" for a, b in s.columns]
    print(s.to_string(), "\n")

# importance by permutation on pooled OOS? cheap proxy: drop-family AUC loss
print("=== 7. Drop-one-family test (ALL minus X), pooled OOS AUC ===")
full = roc_auc_score(T.loc[preds["ALL"].index, "win"], preds["ALL"].p)
for fam, cols in FAM.items():
    P, _ = walk(BASE + [c for c in allf if c not in cols])
    print(f"  without {fam:5s}: {roc_auc_score(T.loc[P.index, 'win'], P.p):.3f}  (full {full:.3f})")

T.loc[preds["ALL"].index, "p_all"] = preds["ALL"].p
T.to_pickle(os.path.join(SP, "trades_scored.pkl"))
