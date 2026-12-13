"""Stage 11: hard stop -10% (live) vs -20% / -25%, on the live engine.
The intraday backstop moves to 10 points below the hard stop (-30% / -35%),
otherwise it would fire first. Live -10% keeps its -20% backstop.
  Part 1, same trades: every live-book trade (Jul 2022 ->) that closed at the
    -10% stop or backstop is replayed from the same entry with the wider stop.
  Part 2, whole system: main book (Rs 10L) + add-on book (Rs 15L pot) re-run.
Run: python run_stage11.py -> results_stage11.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 250)
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap(); ST = cs + ss
BY = {(s["universe"], s["name"]): s for s in ST}
SETTINGS = {"-10% (live)": (10.0, 20.0), "-20%": (20.0, 30.0), "-25%": (25.0, 35.0)}


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean()) if len(x) > k else np.nan


def net_pct(entry, px):
    sv = D.TRADE_SIZE * px / entry
    return (sv - D.TRADE_SIZE - D.charges_rs(D.TRADE_SIZE, sv)) / D.TRADE_SIZE * 100


# ---------- Part 1: same trades ----------
D.HARD_STOP_PCT, D.BACKSTOP_PCT = SETTINGS["-10% (live)"]
live_closed, live_open, _, _ = D.run_book(ST, start_date="2022-07-01")
stopped = [t for t in live_closed if t["exit_reason"] in ("hard_stop_10pct", "backstop_20pct")]
print(f"Live book Jul 2022 -> now: {len(live_closed)} closed trades, {len(stopped)} ended at the -10% stop or -20% backstop "
      f"(avg {np.mean([t['ret_pct'] for t in stopped]):.2f}%, total Rs {sum(t['pnl_rs'] for t in stopped) / 1e5:.2f}L)")
for name in ("-20%", "-25%"):
    D.HARD_STOP_PCT, D.BACKSTOP_PCT = SETTINGS[name]
    rows = []
    for t in stopped:
        s = BY[(t["universe"], t["stock"])]
        e = int(np.searchsorted(s["dates"], np.datetime64(pd.Timestamp(t["entry_date"]))))
        res = D.simulate_live(s["o"], s["h"], s["l"], s["c"], s["dates"], e, t["entry_price"],
                              trail_pct=D.trail_pct_for(s["atr_pct"][e]))
        res = D._cut_at_split(s, e, res)
        if res["status"] == "closed":
            new, reason, days = net_pct(t["entry_price"], res["exit_price"]), res["exit_reason"], res["exit_day"]
        else:
            new, reason, days = net_pct(t["entry_price"], res["mark_price"]), "still open", res["days_held"]
        rows.append(dict(old=t["ret_pct"], new=new, reason=reason, days_old=t["exit_day"], days_new=days,
                         year=pd.Timestamp(t["entry_date"]).year))
    R = pd.DataFrame(rows)
    R["diff_rs"] = (R.new - R.old) / 100 * D.TRADE_SIZE
    prof = R[R.new > 0]
    print(f"\n=== Same {len(R)} trades with a {name} stop ===")
    print(f"  became PROFITABLE: {len(prof)} ({len(prof) / len(R) * 100:.1f}%), avg {prof.new.mean():+.2f}%")
    print(f"  still a loss but smaller than before: {((R.new <= 0) & (R.new > R.old)).sum()}")
    print(f"  lost MORE than before: {(R.new < R.old).sum()} (avg {R[R.new < R.old].new.mean():.2f}% vs {R[R.new < R.old].old.mean():.2f}% before)")
    print(f"  how they end now: {R.reason.value_counts().to_dict()}")
    print(f"  avg result {R.old.mean():.2f}% -> {R.new.mean():.2f}%; net on these trades Rs {R.diff_rs.sum() / 1e5:+.2f}L; "
          f"avg days held {R.days_old.mean():.1f} -> {R.days_new.mean():.1f}")
    print("  by entry year (became profitable / n, net Rs L):",
          {y: (int((g.new > 0).sum()), len(g), round(g.diff_rs.sum() / 1e5, 2)) for y, g in R.groupby("year")})

# ---------- Part 2: whole system ----------
print("\n=== Whole system re-run (main book Rs 10L + add-on book Rs 15L pot; P&L incl. open positions at latest close) ===")
rows = []
for name, (stop, back) in SETTINGS.items():
    D.HARD_STOP_PCT, D.BACKSTOP_PCT = stop, back
    for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
        closed, openp, _, _ = D.run_book(ST, start_date=start)
        ac, ao, _ = D.run_addons(ST, closed, openp)
        m = [t["ret_pct"] for t in closed]
        main_L = (sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5
        add_L = (sum(t["pnl_rs"] for t in ac) + sum(t["unrealized_pnl_rs"] for t in ao)) / 1e5
        r = dict(stop=name, window=win, trades=len(closed), win=np.mean([x > 0 for x in m]) * 100,
                 stopped=np.mean([t["exit_reason"] in ("hard_stop_10pct", "backstop_20pct") for t in closed]) * 100,
                 avg=np.mean(m), core=core(m), avg_loss=np.mean([x for x in m if x <= 0]),
                 worst=min(m), main_L=main_L, add_L=add_L, system_L=main_L + add_L)
        if win == "2022-07 ->":
            for y in range(2022, 2027):
                r[f"main{y}"] = sum(t["pnl_rs"] for t in closed if pd.Timestamp(t["entry_date"]).year == y) / 1e5
                r[f"sys{y}"] = r[f"main{y}"] + sum(t["pnl_rs"] for t in ac if pd.Timestamp(t["buy_date"]).year == y) / 1e5
        rows.append(r)
G = pd.DataFrame(rows).set_index(["window", "stop"])
print(G[["trades", "win", "stopped", "avg", "core", "avg_loss", "worst", "main_L", "add_L", "system_L"]].round(2).to_string())
print("\nRealized P&L by entry year (Rs L), Jul 2022 window: main book / system")
print(G.loc["2022-07 ->"][[f"main{y}" for y in range(2022, 2027)] + [f"sys{y}" for y in range(2022, 2027)]].round(2).to_string())
