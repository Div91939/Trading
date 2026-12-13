"""Per-trade comparison: ORIGINAL dry-run rules (first dry run, 12 Dec 2026,
commit adc6c0721) vs the CURRENT live rules, same data, same engine.

ORIGINAL: MOM without the ATR/gap filters; REBOUND taken in both universes;
entry at the next day's open; +7% (intraday high) arms a 2% trail below the
peak; -10% intraday stop; 30-trading-day timeout.
CURRENT: dryrun_update.py as committed (MOM with ATR/gap filters, no REBOUND,
entry at the fire-day close, ratchet exit with the 10% trail after day 60).
Split quarantine (a data fix) is on for both.
Run: python compare_original_vs_current.py -> results_compare_original.txt"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "dryrun"))
os.chdir(REPO)
import numpy as np, pandas as pd
import dryrun_update as D

pd.set_option("display.width", 250)
LIVE = {k: getattr(D, k) for k in ("EXIT_MODE", "TRAIL_MODE", "TRAIL_PCT", "ARM_PCT", "MAX_HOLD",
                                   "COMBINED_REBOUND", "SMALLCAP_REBOUND", "GAP_AWARE_STOPS",
                                   "CIRCUIT_LOCKS", "CHARGES_ON")}
new_check_mom = D.C.check_mom


def old_check_mom(ind, i, cfg=None):          # Combined MOM as of the first dry run
    if i < 1 or np.isnan(ind["ret1"][i]) or np.isnan(ind["ret1"][i - 1]) or np.isnan(ind["pct_of_250high"][i]):
        return False
    return ind["ret1"][i] >= 3.0 and ind["ret1"][i - 1] >= 3.0 and ind["pct_of_250high"][i] >= 90.0


def configure(original, realistic=True):
    for k, v in LIVE.items():
        setattr(D, k, v)
    if original:
        D.EXIT_MODE, D.TRAIL_MODE, D.TRAIL_PCT, D.ARM_PCT, D.MAX_HOLD = "legacy", "fixed", 2.0, 7.0, 30
        D.COMBINED_REBOUND = D.SMALLCAP_REBOUND = True
        D.C.check_mom = old_check_mom
    else:
        D.C.check_mom = new_check_mom
    if not realistic:
        D.GAP_AWARE_STOPS = D.CIRCUIT_LOCKS = D.CHARGES_ON = False


def core(x):
    x = np.sort(np.asarray(x))[::-1]; k = max(1, int(round(len(x) * 0.05)))
    return float(x[k:].mean())


STOPS = ("hard_stop_10pct", "backstop_20pct")


def stats(closed, openp):
    r = np.array([t["ret_pct"] for t in closed])
    days = np.array([t["exit_day"] for t in closed])
    return dict(trades=len(r), open_now=len(openp), avg=r.mean(), median=np.median(r), core=core(r),
                win=(r > 0).mean() * 100, avg_win=r[r > 0].mean(), avg_loss=r[r <= 0].mean(),
                stopped=np.mean([t["exit_reason"] in STOPS for t in closed]) * 100,
                hold=days.mean(), per_day=r.mean() / days.mean(),
                pnl_L=(sum(t["pnl_rs"] for t in closed) + sum(t["unrealized_pnl_rs"] for t in openp)) / 1e5)


rows, by_year, by_sig, books = [], {}, {}, {}
for label, original, realistic, cap in (
        ("ORIGINAL, as first run (no costs/fill realism), every fire", True, False, None),
        ("ORIGINAL, realistic fills + charges, every fire", True, True, None),
        ("CURRENT, every fire", False, True, None),
        ("ORIGINAL, realistic, Rs 10L budget", True, True, "default"),
        ("CURRENT, Rs 10L budget (the live dry run)", False, True, "default")):
    configure(original, realistic)
    cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap()
    for win, start in (("2022-07 ->", "2022-07-01"), ("2026", "2026-01-01")):
        closed, openp, _, _ = D.run_book(cs + ss, start_date=start, max_open=cap,
                                         entry_mode="next_open" if original else "close")
        rows.append(dict(window=win, rules=label, **stats(closed, openp)))
        if win == "2022-07 ->":
            books[label] = (closed, openp)
            df = pd.DataFrame(closed); df["year"] = pd.to_datetime(df["entry_date"]).dt.year
            by_year[label] = df.groupby("year")["ret_pct"].mean()
            by_sig[label] = df.groupby("signal")["ret_pct"].agg(["count", "mean"]).round(2)
configure(False)

out = []
p = out.append
p(__doc__)
p("ret = NET % per trade on Rs 20k (after charges where on); core = avg without the best 5% of trades;")
p("stopped = ended at the -10% stop or -20% backstop; per_day = avg / avg hold; P&L incl. open positions, Rs lakh.\n")
G = pd.DataFrame(rows).set_index(["window", "rules"])
p(G.round(2).to_string())
p("\nAvg net % per trade by entry year (Jul 2022 window):")
p(pd.DataFrame(by_year).T.round(2).to_string())
p("\nBy signal (count, avg net %), Jul 2022 window:")
for k, v in by_sig.items():
    p(f"  {k}:\n" + v.to_string())

# Current system's add-ons: per position including its add-ons
configure(False)
closed, openp = books["CURRENT, Rs 10L budget (the live dry run)"]
cs, _ = D.collect_combined(); ss, _ = D.collect_smallcap()
ac, ao, _ = D.run_addons(cs + ss, closed, openp)
r = [t["ret_pct"] for t in ac]
p(f"\nCURRENT add-on book (Jul 2022 window): {len(ac)} closed add-ons, avg {np.mean(r):.2f}%, "
  f"P&L incl. open Rs {(sum(t['pnl_rs'] for t in ac) + sum(t['unrealized_pnl_rs'] for t in ao)) / 1e5:.1f}L")
txt = "\n".join(out)
print(txt)
open(os.path.join(HERE, "results_compare_original.txt"), "w").write(txt + "\n")
