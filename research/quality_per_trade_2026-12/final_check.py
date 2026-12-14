"""Stage F: robustness of the walk-forward winner (no budget)."""
from common import *
import itertools
from grid_joint import ENT
pd.set_option("display.width", 260); pd.set_option("display.max_rows", 200); pd.set_option("display.max_colwidth", 50)
LOSS = ("hard_stop_10pct", "backstop_20pct", "time_exit")
out = []
rows = []
for en, hard, rd, rp, rm in itertools.product(["MOM+SURGE", "MOM+SURGE+A5"], [-20.0, -25.0, -30.0], [0, 5, 10, 15], [0.0, 3.0], [1, 2, 3]):
    if rd == 0 and (rp, rm) != (0.0, 1): continue
    D.BACKSTOP_PCT = max(30.0, -hard + 5)
    re = {} if rd == 0 else dict(re_reasons=LOSS, re_days=rd, re_pct=rp, re_max=rm)
    o, Dl, L = evaluate(ENT[en], dict(Q.NEW_EXIT, hard=hard, **re))
    rows.append(dict(entry=en, hard=hard, re=("none" if rd == 0 else f"{rd}d >{rp:g}% max{rm}"), worst=Dl.ret.min(), p5=Dl.ret.quantile(.05),
                     top5_share=Dl.sort_values("ret", ascending=False).pnl.iloc[:max(1, len(Dl) // 20)].sum() / Dl.pnl.sum() * 100, **o))
D.BACKSTOP_PCT = 20.0
X = pd.DataFrame(rows)
cols = ["entry", "hard", "re", "deals", "avg", "core", "med", "win", "days", "legs", "ret_per_100d", "worst", "p5", "top5_share"] + [f"core{y}" for y in YEARS]
out.append("NEIGHBOURHOOD (loss-exit re-entry; backstop = max(-30, stop-5)):\n" + X[cols].round(2).to_string(index=False))
# deep look at the candidate
D.BACKSTOP_PCT = 30.0
P = dict(Q.NEW_EXIT, hard=-25.0, re_reasons=LOSS, re_days=10, re_pct=0.0, re_max=2)
o, Dl, L = evaluate(ENT["MOM+SURGE"], P)
D.BACKSTOP_PCT = 20.0
out.append(f"\nCANDIDATE MOM+SURGE | -25% (backstop -30%) | re-entry after loss exits 10d > sale, max 2 | L8|T6: deals {len(Dl)}")
out.append("percentiles of deal return: " + ", ".join(f"p{q}: {Dl.ret.quantile(q/100):.1f}" for q in (1, 5, 10, 25, 50, 75, 90, 95, 99)))
out.append("worst 8 deals:\n" + Dl.sort_values("ret").head(8)[["stock", "signal", "entry_date", "legs", "days", "ret", "last_reason"]].round(1).to_string())
out.append("by universe/signal:\n" + Dl.groupby(["universe", "signal"]).ret.agg(["size", "mean", lambda x: core(x), "median", lambda x: (x > 0).mean() * 100]).round(2).to_string())
out.append("by legs:\n" + Dl.groupby("legs").ret.agg(["size", "mean", "median", lambda x: (x > 0).mean() * 100]).round(2).to_string())
out.append("by year:\n" + Dl.groupby("year").ret.agg(["size", "mean", lambda x: core(x), "median", lambda x: (x > 0).mean() * 100]).round(2).to_string())
out.append("leg exit reasons:\n" + L.groupby("reason").ret.agg(["size", "mean"]).round(2).to_string())
# concurrency: positions open per day (legs), to size the book
ev = []
for r in L.itertuples():
    ev.append((r.entry_date, 1)); ev.append((r.exit_date if pd.notna(r.exit_date) else pd.Timestamp("2026-12-15"), -1))
E = pd.DataFrame(ev, columns=["d", "x"]).sort_values(["d", "x"]); E["open"] = E.x.cumsum()
s = E.groupby("d").open.last()
out.append(f"open positions: mean {s.mean():.1f}, 90th pct {s.quantile(.9):.0f}, max {s.max():.0f} (Rs 20k each)")
txt = "\n".join(out); print(txt); open("results_F_robustness.txt", "w").write(txt + "\n")
Dl.to_pickle("/tmp/cand_deals.pkl")
