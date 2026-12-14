"""Stage G: the real Rs 10L book (50 slots) under 20 random same-day tie-break
orders (signal priority and Combined-first kept)."""
from common import *
import zlib
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
CFG = {"LIVE (prod entries, -10%, L9|T3)": (Q.prod_rule, dict(Q.LIVE_EXIT), 20.0),
       "Step 1: prod entries, -10%, L8|T6": (Q.prod_rule, dict(Q.NEW_EXIT), 20.0),
       "Step 2: prod entries, -25%, L8|T6": (Q.prod_rule, dict(Q.NEW_EXIT, hard=-25.0), 30.0),
       "Step 3: MOM+SURGE, -25%, L8|T6": (ENT["MOM+SURGE"], dict(Q.NEW_EXIT, hard=-25.0), 30.0),
       "FINAL: MOM+SURGE, -25%, L8|T6, re-entry x1": (ENT["MOM+SURGE"], dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1), 30.0)}
rows = []
for seed in range(20):
    rk = lambda c, p, seed=seed: sorted(c, key=lambda x: (Q.SIG_ORDER[x["signal"]], x["universe"] != "combined", zlib.crc32(f"{seed}|{x['name']}|{x['i']}".encode())))
    for nm, (rule, P, bs) in CFG.items():
        D.BACKSTOP_PCT = bs
        L, Dl = Q.run(FS, rule, P, slots=50, rank=rk)
        o = stats(Dl)
        # average capital in use: leg-days / calendar trading days
        days_total = L.days.clip(lower=1).sum()
        rows.append(dict(seed=seed, cfg=nm, deals=o["deals"], per_yr=o["per_yr"], avg=o["avg"], core=o["core"], med=o["med"], win=o["win"],
                         pnl_L=o["pnl_L"], avg_open=days_total / (4.45 * 250), charges_L=0, **{f"avg{y}": o[f"avg{y}"] for y in YEARS},
                         **{f"core{y}": o[f"core{y}"] for y in YEARS}))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows); X.to_pickle("/tmp/capped.pkl")
pd.set_option("display.width", 260)
g = X.groupby("cfg", sort=False)
T = g[["deals", "per_yr", "avg", "core", "med", "win", "pnl_L", "avg_open"]].mean()
T["avg_sd"] = g.avg.std(); T["pnl_sd"] = g.pnl_L.std()
L0 = X[X.cfg == list(CFG)[0]].set_index("seed")
for nm in CFG:
    Qd = X[X.cfg == nm].set_index("seed")
    T.loc[nm, "P(avg>live)"] = (Qd.avg > L0.avg).mean(); T.loc[nm, "P(core>live)"] = (Qd.core > L0.core).mean()
    T.loc[nm, "years avg>live"] = np.mean([sum(Qd.loc[s, f"avg{y}"] > L0.loc[s, f"avg{y}"] for y in YEARS) for s in Qd.index])
Y = g[[f"avg{y}" for y in YEARS] + [f"core{y}" for y in YEARS]].mean()
txt = "Rs 10L book, 50 slots x Rs 20k, 20 tie-break orders (means)\n" + T.round(2).to_string() + "\n\nBy entry year:\n" + Y.round(2).to_string()
print(txt); open("results_G_capped.txt", "w").write(txt + "\n")
