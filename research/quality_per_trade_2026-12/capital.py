"""Capital needed by the new rule (MOM+SURGE, -25%/-30%, L8|T6, 1 re-entry), Rs 20k per position.
Uncapped concurrency, then Rs 10/15/20L caps under 10 random tie-break orders."""
from common import *
import zlib
from grid_joint import ENT
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
RULE = ENT["MOM+SURGE"]; P = dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=1)
CAL = sorted({d for s in FS for d in s["dates"] if d >= np.datetime64("2022-07-01")})
CAL = pd.DatetimeIndex(CAL)
def daily_open(L):
    x = pd.Series(0, index=CAL)
    for r in L.itertuples():
        a = CAL.searchsorted(r.entry_date); b = CAL.searchsorted(r.exit_date) if pd.notna(r.exit_date) else len(CAL)
        x.iloc[a:b] += 1                                    # slot busy from entry close until the exit day
    return x
D.BACKSTOP_PCT = 30.0
out = []
L, Dl = Q.run(FS, RULE, P, slots=None)
o = daily_open(L)
out.append(f"UNCAPPED: {len(Dl)} deals, avg/deal {Dl.ret.mean():.2f}%, P&L Rs {Dl.pnl.sum()/1e5:.2f}L")
out.append(f"  positions open: mean {o.mean():.1f} (Rs {o.mean()*0.2:.1f}L), median {o.median():.0f}, p75 {o.quantile(.75):.0f}, p90 {o.quantile(.9):.0f}, "
           f"p95 {o.quantile(.95):.0f}, p99 {o.quantile(.99):.0f}, max {o.max()} (Rs {o.max()*0.2:.1f}L)")
yr = o.groupby(o.index.year).agg(["mean", "max"]); out.append("  by year (mean / max positions):\n" + yr.round(1).to_string())
for slots in (50, 75, 100):
    out.append(f"  share of days the uncapped book would exceed {slots} positions (Rs {slots*0.2:.0f}L): {(o > slots).mean()*100:.1f}%")
rows = []
for slots in (50, 75, 100, None):
    for seed in range(10):
        rk = lambda c, p, seed=seed: sorted(c, key=lambda x: (Q.SIG_ORDER[x["signal"]], x["universe"] != "combined", zlib.crc32(f"{seed}|{x['name']}|{x['i']}".encode())))
        L, Dl = Q.run(FS, RULE, P, slots=slots, rank=rk)
        o = daily_open(L); st = stats(Dl)
        cap = (slots or np.nan) * 0.2
        rows.append(dict(cap=f"Rs {slots*0.2:.0f}L" if slots else "no cap", seed=seed, deals=len(Dl), avg=st["avg"], core=st["core"], win=st["win"],
                         pnl_L=st["pnl_L"], avg_used_L=o.mean() * 0.2, peak_used_L=o.max() * 0.2,
                         util=o.mean() * 0.2 / cap * 100 if slots else np.nan, days_full=(o >= slots).mean() * 100 if slots else np.nan,
                         ret_on_used_pa=st["pnl_L"] / (o.mean() * 0.2) / 4.45 * 100, ret_on_cap_pa=st["pnl_L"] / cap / 4.45 * 100 if slots else np.nan))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows)
T = X.groupby("cap", sort=False).mean(numeric_only=True).drop(columns="seed")
pd.set_option("display.width", 250)
out.append("\nCAPPED BOOKS (mean of 10 tie-break orders; P&L Jul 2022 -> now incl. open, net of charges):\n" + T.round(2).to_string())
txt = "\n".join(out); print(txt); open("results_I_capital.txt", "w").write(txt + "\n")
